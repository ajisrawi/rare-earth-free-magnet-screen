"""Permanent-magnet screening physics.

Derived quantities and the filter cascade. Kept in a module so the same code
runs on both the candidate pool and the benchmark magnets (no pipeline bias).
"""
import numpy as np
import pandas as pd

# 1 mu_B / A^3 in Tesla:  mu0 * muB / (1e-10 m)^3
#   = 4*pi*1e-7 * 9.2740100783e-24 / 1e-30 = 11.6540 T
MUB_PER_A3_TO_TESLA = 11.65404

# Crystal system by space-group number (International Tables ranges)
_SG_RANGES = [
    (1, 2, "triclinic"), (3, 15, "monoclinic"), (16, 74, "orthorhombic"),
    (75, 142, "tetragonal"), (143, 167, "trigonal"), (168, 194, "hexagonal"),
    (195, 230, "cubic"),
]
MAGNETIC_3D = {"Fe", "Co", "Ni", "Mn", "Cr", "V"}
# f-block elements whose supply is the reason to look for alternatives
RARE_EARTH = {"Sc", "Y", "La", "Ce", "Pr", "Nd", "Pm", "Sm", "Eu", "Gd", "Tb",
              "Dy", "Ho", "Er", "Tm", "Yb", "Lu"}
# expensive / supply-constrained beyond the rare earths
CRITICAL_OTHER = {"Co", "Pt", "Pd", "Au", "Ir", "Os", "Rh", "Ru", "Re", "Ga", "Ge", "In", "Te"}
# radioactive / not viable in a commercial magnet
RADIOACTIVE = {"Tc", "Pm", "Po", "At", "Rn", "Ra", "Ac", "Th", "Pa", "U", "Np", "Pu"}


def crystal_system(sg):
    if sg is None or (isinstance(sg, float) and np.isnan(sg)):
        return "unknown"
    sg = int(sg)
    for lo, hi, name in _SG_RANGES:
        if lo <= sg <= hi:
            return name
    return "unknown"


def lattice_params(lat):
    """Return (a, b, c, alpha, beta, gamma) from 3x3 lattice vectors."""
    m = np.asarray(lat, dtype=float).reshape(3, 3)
    L = np.linalg.norm(m, axis=1)
    def ang(i, j):
        c = np.dot(m[i], m[j]) / (L[i] * L[j])
        return float(np.degrees(np.arccos(np.clip(c, -1, 1))))
    return (*[float(x) for x in L], ang(1, 2), ang(0, 2), ang(0, 1))


def pseudocubic_score(lat):
    """0 = perfectly cubic geometry; larger = more anisotropic.

    A crystal needs a distinguishable axis to host uniaxial magnetocrystalline
    anisotropy. Space-group number alone is not enough: a monoclinic cell can
    be geometrically near-cubic (a distorted bcc), in which case its easy-axis
    anisotropy is negligible. This measures the actual metric distortion --
    spread in edge lengths plus deviation of the angles from 90 degrees.
    """
    try:
        a, b, c, al, be, ga = lattice_params(lat)
        edges = np.array([a, b, c])
        len_spread = float(edges.std() / edges.mean())
        ang_dev = float(np.abs(np.array([al, be, ga]) - 90.0).mean() / 90.0)
        return len_spread + ang_dev
    except Exception:
        return np.nan


def cell_volume(lat):
    """Volume in A^3 from 3x3 lattice vectors via the scalar triple product."""
    try:
        m = np.asarray(lat, dtype=float).reshape(3, 3)
        return abs(float(np.linalg.det(m)))
    except Exception:
        return np.nan


def build_frame(records):
    """records: iterable of Alexandria attribute dicts -> physics DataFrame."""
    rows = []
    for a in records:
        lat = a.get("lattice_vectors")
        vol = cell_volume(lat)
        mag = a.get("_alexandria_magnetization")
        mom = a.get("_alexandria_magnetic_moments") or []
        mom = np.asarray([m for m in mom if m is not None], dtype=float) if len(mom) else np.array([])
        els = a.get("elements") or []
        sites = a.get("species_at_sites") or []
        nsites = a.get("nsites") or (len(sites) or np.nan)

        abs_sum = float(np.abs(mom).sum()) if mom.size else np.nan
        net_sum = float(mom.sum()) if mom.size else np.nan
        # |net| / sum|m| : 1.0 = collinear ferromagnet, ~0 = compensated antiferromagnet
        net_frac = abs(net_sum) / abs_sum if (mom.size and abs_sum > 1e-9) else np.nan
        max_mom = float(np.abs(mom).max()) if mom.size else np.nan

        n_mag_sites = sum(1 for s in sites if s in MAGNETIC_3D)
        mag_moms = np.abs(mom[[i for i, s in enumerate(sites) if s in MAGNETIC_3D]]) \
            if (mom.size == len(sites) and n_mag_sites) else np.array([])

        rows.append(dict(
            id=a.get("id") or a.get("immutable_id"),
            formula=a.get("chemical_formula_reduced"),
            elements=",".join(els),
            nelements=a.get("nelements"),
            nsites=nsites,
            volume_A3=vol,
            magnetization_muB=mag,
            # saturation magnetization
            Ms_muB_per_A3=(mag / vol) if (mag is not None and vol and vol > 0) else np.nan,
            mu0Ms_T=(mag / vol * MUB_PER_A3_TO_TESLA) if (mag is not None and vol and vol > 0) else np.nan,
            net_moment_fraction=net_frac,
            abs_moment_sum_muB=abs_sum,
            max_site_moment_muB=max_mom,
            n_magnetic_sites=n_mag_sites,
            mag_site_fraction=(n_mag_sites / nsites) if nsites and nsites == nsites else np.nan,
            mean_moment_per_mag_atom=(float(mag_moms.mean()) if mag_moms.size else np.nan),
            pseudocubic_score=pseudocubic_score(lat),
            hull_distance_eV=a.get("_alexandria_hull_distance"),
            formation_energy_eV=a.get("_alexandria_formation_energy_per_atom"),
            space_group=a.get("_alexandria_space_group"),
            crystal_system=crystal_system(a.get("_alexandria_space_group")),
            band_gap_eV=a.get("_alexandria_band_gap"),
            has_rare_earth=bool(RARE_EARTH & set(els)),
            has_critical=bool(CRITICAL_OTHER & set(els)),
            has_radioactive=bool(RADIOACTIVE & set(els)),
            n_atoms_moment_list=int(mom.size),
        ))
    df = pd.DataFrame(rows)
    if len(df):
        df["uniaxial"] = ~df["crystal_system"].isin(["cubic", "unknown"])
    return df


# ---- filter cascade -------------------------------------------------------
# Physics of each gate is documented in magnet_report.md.
CASCADE = [
    ("moments resolved",  lambda d: d["n_atoms_moment_list"] > 0),
    ("thermodynamically stable (Ehull <= 0.05 eV/atom)", lambda d: d["hull_distance_eV"] <= 0.05),
    ("ferro/ferrimagnetic order (net moment fraction > 0.5)", lambda d: d["net_moment_fraction"] > 0.5),
    ("metallic (gap < 0.1 eV)", lambda d: d["band_gap_eV"] < 0.1),
    ("uniaxial symmetry (non-cubic)", lambda d: d["uniaxial"]),
    ("mu0*Ms >= 0.8 T", lambda d: d["mu0Ms_T"] >= 0.8),
    ("not radioactive", lambda d: ~d["has_radioactive"]),
]


def run_cascade(df, cascade=CASCADE):
    """Apply gates in order; return (survivors, attrition table)."""
    cur = df.copy()
    log = [dict(stage="input pool", kept=len(cur), removed=0, pct_kept=100.0)]
    for name, fn in cascade:
        before = len(cur)
        cur = cur[fn(cur).fillna(False)]
        log.append(dict(stage=name, kept=len(cur), removed=before - len(cur),
                        pct_kept=round(100.0 * len(cur) / max(len(df), 1), 3)))
    return cur, pd.DataFrame(log)
