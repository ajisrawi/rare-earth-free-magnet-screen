"""Harvest remaining elements using magnetization slices.

Alexandria paginates by page_offset, and deep offsets trigger server-side
statement timeouts. Slicing the magnetization axis keeps every sub-query
shallow (a handful of pages), so no request ever reaches a deep offset.
"""
import json, os, re, sys, time, urllib.parse, urllib.request

BASE = "https://alexandria.icams.rub.de/pbe/v1/structures"
FIELDS = ",".join([
    "chemical_formula_reduced", "elements", "nsites", "nelements",
    "lattice_vectors", "species_at_sites", "cartesian_site_positions",
    "_alexandria_magnetization", "_alexandria_magnetic_moments",
    "_alexandria_hull_distance", "_alexandria_formation_energy_per_atom",
    "_alexandria_space_group", "_alexandria_band_gap", "immutable_id",
])
HULL_MAX = 0.05
# magnetization slice edges (mu_B/cell); last bin is open-ended
EDGES = [1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 4.5, 5.0, 6.0, 7.0, 8.0,
         10.0, 12.0, 15.0, 20.0, 30.0, 50.0, 1e6]
PAGE = 200


def get(url, tries=7):
    sizes = [None, None, 100, 100, 50, 50, 25]
    for k in range(tries):
        u = re.sub(r"page_limit=\d+", f"page_limit={sizes[k]}", url) if (k < len(sizes) and sizes[k]) else url
        try:
            req = urllib.request.Request(u, headers={"Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=180) as r:
                d = json.loads(r.read().decode())
            if d.get("errors"):
                raise RuntimeError(str(d["errors"])[:150])
            return d
        except Exception as e:
            if k == tries - 1:
                raise
            time.sleep(3 * (k + 1))
    return None


def slice_url(el, lo, hi):
    f = (f'_alexandria_hull_distance <= {HULL_MAX} AND '
         f'_alexandria_magnetization >= {lo} AND _alexandria_magnetization < {hi} AND '
         f'elements HAS "{el}"')
    return f"{BASE}?filter={urllib.parse.quote(f)}&page_limit={PAGE}&response_fields={FIELDS}"


def harvest(el):
    out_p, done_p = f"data/raw_{el}.jsonl", f"data/slices_{el}.json"
    done = json.load(open(done_p)) if os.path.exists(done_p) else {}
    # restarting cleanly: previous partial file is discarded unless slices tracked
    fh = open(out_p, "a" if done else "w")
    n = sum(1 for _ in open(out_p)) if done else 0
    for lo, hi in zip(EDGES[:-1], EDGES[1:]):
        key = f"{lo}-{hi}"
        if done.get(key):
            continue
        url, got = slice_url(el, lo, hi), 0
        while url:
            d = get(url)
            for rec in d["data"]:
                a = rec["attributes"]; a["id"] = rec["id"]; a["query_element"] = el
                fh.write(json.dumps(a) + "\n"); got += 1; n += 1
            nxt = (d.get("links") or {}).get("next")
            url = nxt.get("href") if isinstance(nxt, dict) else nxt
            time.sleep(0.35)   # pace: this endpoint 500s under concurrent load
        fh.flush()
        done[key] = got
        json.dump(done, open(done_p, "w"))
        print(f"[{el}] mag {key}: {got} rows (total {n})", flush=True)
    fh.close()
    print(f"[{el}] COMPLETE {n} rows", flush=True)
    return n


if __name__ == "__main__":
    t0 = time.time()
    for el in sys.argv[1:]:
        harvest(el)
    print(f"elapsed {time.time()-t0:.0f}s", flush=True)
