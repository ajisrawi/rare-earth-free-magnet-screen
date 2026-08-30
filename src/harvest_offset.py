"""Harvest by explicit (slice, offset) pages with per-page retry.

The Alexandria endpoint returns intermittent 500s under load on ANY page,
including offset 0, while neighbouring pages succeed. Explicit offset paging
makes every page independently addressable and retryable, so a transient
failure costs one page instead of aborting the element. Progress is recorded
per (slice, offset) so a rerun resumes exactly where it stopped.
"""
import json, os, sys, time, urllib.parse, urllib.request

BASE = "https://alexandria.icams.rub.de/pbe/v1/structures"
FIELDS = ",".join([
    "chemical_formula_reduced", "elements", "nsites", "nelements",
    "lattice_vectors", "species_at_sites", "cartesian_site_positions",
    "_alexandria_magnetization", "_alexandria_magnetic_moments",
    "_alexandria_hull_distance", "_alexandria_formation_energy_per_atom",
    "_alexandria_space_group", "_alexandria_band_gap", "immutable_id",
])
HULL_MAX = 0.05
EDGES = [1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 4.5, 5.0, 6.0, 7.0, 8.0,
         10.0, 12.0, 15.0, 20.0, 30.0, 50.0, 1e6]
PAGE = 200


def url_for(el, lo, hi, offset, limit=PAGE, fields=FIELDS):
    f = (f'_alexandria_hull_distance <= {HULL_MAX} AND '
         f'_alexandria_magnetization >= {lo} AND _alexandria_magnetization < {hi} AND '
         f'elements HAS "{el}"')
    return (f"{BASE}?filter={urllib.parse.quote(f)}&page_limit={limit}"
            f"&page_offset={offset}&response_fields={fields}")


def fetch(url, tries=10):
    """Retry the SAME page; 500s here are transient load, not bad queries."""
    for k in range(tries):
        try:
            req = urllib.request.Request(url, headers={"Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=180) as r:
                d = json.loads(r.read().decode())
            if d.get("errors"):
                raise RuntimeError(str(d["errors"])[:120])
            return d
        except Exception:
            if k == tries - 1:
                raise
            time.sleep(min(3 + 3 * k, 20))
    return None


def count(el, lo, hi):
    d = fetch(url_for(el, lo, hi, 0, limit=1, fields="immutable_id"))
    return d["meta"].get("data_returned") or 0


def pull_slice(el, lo, hi, fh, prog, prog_p, state, depth=0):
    """Fetch one magnetization slice, subdividing it if the server times out.

    Alexandria's backend raises QueryCanceled (statement timeout) when a
    filter+page combination is too expensive to plan. Both a narrower
    magnetization window and a smaller page size make the query cheap enough,
    so on failure we halve the window (and shrink the page) and recurse.
    """
    try:
        n = count(el, lo, hi)
    except Exception as e:
        n = None
        if depth >= 6:
            print(f"[{el}] GIVE UP count {lo}-{hi}: {str(e)[:80]}", flush=True)
            return
    if n == 0:
        return
    limit = PAGE if depth == 0 else max(25, PAGE >> depth)
    off = 0
    while n is None or off < n:
        key = f"{lo}-{hi}@{off}"
        if prog.get(key) is not None:
            off += limit
            continue
        try:
            d = fetch(url_for(el, lo, hi, off, limit=limit), tries=4)
        except Exception as e:
            if depth >= 6 or (hi - lo) < 1e-3:
                print(f"[{el}] GIVE UP {lo}-{hi}@{off}: {str(e)[:70]}", flush=True)
                return
            mid = lo + (hi - lo) / 2.0
            print(f"[{el}] subdividing {lo}-{hi} -> {lo}-{mid}, {mid}-{hi}", flush=True)
            pull_slice(el, lo, mid, fh, prog, prog_p, state, depth + 1)
            pull_slice(el, mid, hi, fh, prog, prog_p, state, depth + 1)
            return
        got = 0
        for rec in d["data"]:
            a = rec["attributes"]; a["id"] = rec["id"]; a["query_element"] = el
            fh.write(json.dumps(a) + "\n"); got += 1; state["total"] += 1
        fh.flush()
        prog[key] = got
        json.dump(prog, open(prog_p, "w"))
        if n is None:
            n = d["meta"].get("data_returned")
        if got == 0:
            break
        off += limit
        time.sleep(0.3)


def harvest(el):
    out_p, prog_p = f"data/raw_{el}.jsonl", f"data/prog_{el}.json"
    prog = json.load(open(prog_p)) if os.path.exists(prog_p) else {}
    fh = open(out_p, "a")
    state = {"total": sum(1 for _ in open(out_p)) if os.path.exists(out_p) else 0}
    for lo, hi in zip(EDGES[:-1], EDGES[1:]):
        pull_slice(el, lo, hi, fh, prog, prog_p, state)
        print(f"[{el}] through mag {hi}: {state['total']} rows", flush=True)
    fh.close()
    print(f"[{el}] COMPLETE {state['total']} rows", flush=True)
    return state["total"]


if __name__ == "__main__":
    for el in sys.argv[1:]:
        harvest(el)
