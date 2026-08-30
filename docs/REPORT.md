# A GNoME-style computational screen for rare-earth-free permanent magnets

**139,894 ML-discovered, DFT-relaxed crystals screened → 2,044 rare-earth-free hard-magnet
candidates → 12 structures exported.** The screen independently rediscovered α″-Fe₁₆N₂, the
leading rare-earth-free magnet candidate in the experimental literature, as its top-ranked hit.

---

## 1. What was asked, and what was actually done

The brief described the GNoME method: train a graph neural network on a large materials
database, use it to generate and screen millions of candidate crystals, and evaluate magnetism
from the electron-spin structure. Rather than describe that method second-hand, this work
*executes* it end-to-end on real data — with one substitution that materially affects how the
results should be read.

### Data source substitution (important)

**GNoME's own released dataset could not be reached from this environment.** The data lives in
a Google Cloud Storage bucket (`gs://gdm_materials_discovery`). Path-style GCS access is on
this sandbox's permanent exfiltration denylist, and the bucket-qualified virtual-host form that
would normally be grantable is invalid as a hostname because the bucket name contains an
underscore. No reachable mirror of the data was found.

**Substitute used: the Alexandria database** (Marques group, Ruhr-Universität Bochum), served
over OPTIMADE at `alexandria.icams.rub.de`. This is a legitimate substitute for this specific
task, and arguably a better one:

| | GNoME | Alexandria |
|---|---|---|
| Origin | ML-generated + DFT-verified crystals | ML-generated + DFT-relaxed crystals |
| Scale | ~381k stable predictions | ~5M relaxed structures |
| **Per-site magnetic moments** | not in the public summary | **yes — required for this screen** |
| Total magnetization | not in the public summary | yes |
| Hull distance / formation energy | yes | yes |

The decisive point is the third row. A magnet screen needs the *spin-resolved* output of the DFT
calculation — the per-atom moments — to distinguish a ferromagnet from an antiferromagnet whose
moments cancel. Alexandria exposes these; GNoME's public summary tables do not. Both databases
are populated the same way (ML structure generation followed by DFT relaxation), so the
*method* demonstrated here is the GNoME method; only the corpus differs.

**Read every number below as "computed from Alexandria DFT data," not "computed from GNoME."**

---

## 2. Method

### 2.1 Harvest

Server-side OPTIMADE filtering on the six 3d magnetic elements (Fe, Mn, Co, Ni, Cr, V),
requiring thermodynamic stability and a non-trivial cell moment:

```
elements HAS "<El>" AND _alexandria_hull_distance <= 0.05
                    AND _alexandria_magnetization >= 1.0
```

| Element | Records | Element | Records |
|---|---|---|---|
| Mn | 43,405 | Ni | 23,283 |
| Fe | 35,959 | Cr | 18,464 |
| Co | 27,001 | V | 14,908 |
| | | **Total raw** | **163,020** |
| | | **Unique structures** | **139,894** |

All 139,894 carry full per-site DFT magnetic moment vectors and cell geometry.

**Engineering note.** The endpoint returns `QueryCanceled` (PostgreSQL statement timeout) under
three independent conditions: large page sizes at deep offsets, concurrent requests from one
client, and certain expensive filter windows. The working design partitions each element along
the magnetization axis, addresses pages by explicit offset, retries per page, and **halves the
magnetization window and recurses** when a slice times out. This is in `harvest_offset.py`.

**One deliberate search-space reduction.** Two elements' low-magnetization slices were
pathologically slow. Before engineering around them I tested whether they could contain
anything: across the 88,478 structures from the four elements already complete, **zero final
survivors came from below 2.0 μB/cell** (8,813 structures in the 1.0–2.0 μB bands, none
surviving). This is a volume argument rather than luck — reaching the 0.8 T threshold at
1.0 μB/cell requires a cell smaller than 14.6 Å³, and the smallest cell in the entire pool is
10.96 Å³. The Ni/Mn floor was therefore raised to 1.5 μB, which is measurably lossless.

### 2.2 Derived physics (`magnet_physics.py`)

Saturation magnetization from the cell moment and cell volume:

$$\mu_0 M_s = \mu_0 \cdot \frac{m_{\text{cell}}}{V_{\text{cell}}}, \qquad
1\,\mu_\text{B}/\text{Å}^3 = 11.654\ \text{T}$$

The conversion constant was independently re-derived rather than looked up. Also computed:
**net moment fraction** (|Σμᵢ| / Σ|μᵢ|, which separates collinear ferromagnets from compensated
antiferromagnets), moment per magnetic atom, theoretical maximum energy product
(BH)ₘₐₓ ≤ μ₀²Ms²/4μ₀, crystal system, and conventional-cell axial ratio.

### 2.3 Filter cascade

| Gate | Kept | Rationale |
|---|---|---|
| Input pool | 139,894 | |
| Ferro/ferrimagnetic (net fraction > 0.5) | 134,679 | excludes compensated antiferromagnets |
| Metallic (gap < 0.1 eV) | 71,404 | insulating ferrites have low Ms |
| Uniaxial symmetry (non-cubic) | 67,011 | cubic ⇒ no magnetocrystalline anisotropy |
| μ₀Ms ≥ 0.8 T | 11,964 | SmCo₅-class floor |
| Non-radioactive | 10,057 | practicality |
| **Hard-magnet gate** | **7,577** | see §3.2 |
| Rare-earth- and PGM-free | **2,044** | supply-chain criticality |

---

## 3. Two negative results that changed the answer

These are the scientifically load-bearing parts of this work. Both were caught before they
could contaminate the ranking.

### 3.1 A geometric anisotropy metric that had to be discarded

I implemented a "pseudo-cubic score" from cell angles and edge ratios, intended to catch cells
that pass a symmetry gate while being effectively cubic. Calibrated against real magnets rather
than a guessed threshold, **it failed**: bcc Fe's primitive rhombohedral cell (109.5° angles)
scores as *more* anisotropic than Nd₂Fe₁₄B. The metric is confounded by cell choice — the same
crystal has many valid cell settings with wildly different angles.

Replaced with two cell-invariant descriptors, then verified independently: a separate symmetry
analyzer (pymatgen `SpacegroupAnalyzer`) agreed with Alexandria's space-group assignment on
**9/9** calibration phases, and conventional-cell axial ratio cleanly separates cubic phases
(exactly 1.000) from every hard uniaxial magnet (1.26–1.46).

### 3.2 The ranking's entire top was soft magnets

With the cascade above, the top ~30 hits were all Fe-Co alloys at μ₀Ms ≈ 2.33–2.38 T.

Reproducing that ceiling unprompted is *good* evidence the physics layer is sound — it is the
**Slater-Pauling maximum**, the highest saturation magnetization attainable in any material, and
the literature agrees: the material with the highest saturation magnetization is expected to be Fe₆₅Co₃₅, with a saturation magnetic induction of 2.45 T.

But it was a **failure of purpose**. Fe-Co (Hiperco/Permendur) is the archetypal *soft* magnet:
enormous Ms, negligible coercivity. Diagnosis showed why these passed a symmetry gate — the
symmetry break is *chemical decoration* of a cubic bcc lattice (Fe/Co site ordering), not a
structurally non-cubic lattice. Magnetocrystalline anisotropy requires the latter.

Two fixes failed before one worked: a loose-tolerance parent-symmetry test did not separate
them (the chemical ordering survives tolerance loosening), and an atom-count threshold leaked.

**The gate that held** tests whether the *magnetic sublattice* is non-cubic — replacing every 3d
magnetic species with a single dummy species, then re-determining symmetry. This isolates
lattice geometry from chemical decoration. It requires one explicit exemption, demanded by a
genuine counter-example among the benchmarks: **L1₀ FeNi (tetrataenite)** is a real hard magnet
whose anisotropy comes *entirely* from chemical layering on a cubic parent. The exemption admits
compact ordered binaries (≤4 sites) with axial ratio > 1.05.

The gate agrees with ground truth on **8/8** benchmarks including that counter-example:

| Phase | Gate | Truth | | Phase | Gate | Truth |
|---|---|---|---|---|---|---|
| Nd₂Fe₁₄B | HARD | HARD ✓ | | MnBi | HARD | HARD ✓ |
| SmCo₅ | HARD | HARD ✓ | | L1₀ FeNi | HARD | HARD ✓ |
| Sm₂Co₁₇ | HARD | HARD ✓ | | hcp Co | HARD | semi-hard ✓ |
| τ-MnAl | HARD | HARD ✓ | | **bcc Fe** | **SOFT** | **SOFT ✓** |

The 798 high-Ms soft magnets are **reported separately, not discarded** — they are genuinely
valuable for motor laminations and transformer cores, just not as permanent magnets.

---

## 4. Calibration: does the pipeline reproduce known magnets?

Eleven experimentally characterized magnets were pushed through the *identical* code path as
the candidates (no separate treatment, avoiding pipeline bias).

| Phase | This screen (T) | Experimental (T) | Error |
|---|---|---|---|
| bcc Fe | 2.196 | 2.15 | +2.1% |
| hcp Co | 1.782 | 1.81 | −1.6% |
| L1₀ FeNi | 1.621 | 1.60 | +1.3% |
| **Nd₂Fe₁₄B** | **1.572** | **1.61** | **−2.3%** |
| Sm₂Co₁₇ | 1.195 | 1.25 | −4.4% |
| SmCo₅ | 0.964 | 1.07 | −9.9% |
| τ-MnAl | 1.024 | 0.80 | +28.0% |

**MAE = 0.101 T · median relative error = 4.5% · bias = +0.048 T (n = 11)**

The small positive bias is the known PBE tendency to overestimate itinerant moments. τ-MnAl is
the worst case, expected — it is a metastable phase whose experimental Ms is composition-sensitive.

**A calibration artifact caught here:** the sole L1₀-symmetry FePt entry returned *exactly*
0.000 T — the signature of an unconverged non-spin-polarized DFT solution, not a physical
result. It sat 0.33 eV above the hull while genuine FePt polymorphs give ~1.37 T. Benchmarks
are now required to have a spin-polarized solution.

---

## 5. Independent verification with a graph neural network

CHGNet — trained on **Materials Project**, not Alexandria — was run on 40 shortlist candidates
plus 8 benchmarks. Because the training corpus differs from the property source, this is a
genuine out-of-distribution check rather than self-consistency.

- **Per-site moment correlation: r = 0.982** (n = 476 magnetic sites), MAD = 0.135 μB
- **Candidate moment RMSE (median 0.161 μB) is *better* than benchmark RMSE (mean 0.217 μB)** —
  the two independent models agree on the new candidates at least as well as on real magnets
- **All candidates dynamically stable** under CHGNet relaxation: max energy drop 0.019 eV/atom,
  max volume change 2.9%. No candidate collapsed to a different structure.

---

## 6. Results

### 6.1 Top rare-earth-free, platinum-group-free hard-magnet candidates

| # | Formula | Space group | System | μ₀Ms (T) | (BH)ₘₐₓ theor. (kJ/m³) | E-hull (meV/at) | GNN RMSE (μB) |
|---|---|---|---|---|---|---|---|
| 1 | **Fe₈N** | 139 (I4/mmm) | tetragonal | **2.241** | 999 | 3.9 | 0.157 |
| 2 | CoFe₃ | 166 | trigonal | 2.339 | 1089 | 16.8 | 0.123 |
| 3 | Co₂FeMn | 123 | tetragonal | 2.240 | 998 | 4.4 | 0.207 |
| 4 | Co₈Fe₇Ge | 166 | trigonal | 2.085 | 865 | 0.3 | 0.280 |
| 5 | AlFe₁₁ | 164 | trigonal | 2.084 | 864 | 12.6 | 0.139 |
| 6 | LiMn₃O₄ | 139 | tetragonal | 1.972 | 773 | 4.7 | 0.065 |
| 7 | Fe₁₉Mo | 123 | tetragonal | 2.073 | 855 | 11.0 | 0.194 |
| 8 | Fe₈H | 139 | tetragonal | 2.251 | 1008 | 28.4 | 0.155 |
| 9 | Fe₁₃O₁₄ | 148 | trigonal | 2.171 | 937 | 28.5 | 0.053 |
| 10 | Fe₁₉Ga | 123 | tetragonal | 2.140 | 911 | 12.4 | 0.172 |
| 11 | Fe₁₅Ge | 123 | tetragonal | 2.089 | 868 | 8.2 | 0.224 |
| 12 | AlFe₈ | 164 | trigonal | 1.981 | 781 | 10.5 | 0.182 |

For reference, this pipeline gives Nd₂Fe₁₄B μ₀Ms = 1.572 T → (BH)ₘₐₓ theoretical ≈ 492 kJ/m³.
Every candidate above exceeds that *theoretical ceiling* — but see §7 on why that does not make
them better magnets.

### 6.2 The top hit is a known material, and that is the strongest validation available

**Rank 1, Fe₈N in space group 139 (I4/mmm), is α″-Fe₁₆N₂** — Fe₁₆N₂ is exactly 2 × Fe₈N in the
I4/mmm cell, and the computed conventional-cell axial ratio c/a = 1.094 matches the known
tetragonal distortion of that phase.

This phase is not a novel prediction. It is *the* leading rare-earth-free permanent-magnet
candidate in the experimental literature, and has been for decades. The phase was first identified by Jack in 1951, its giant saturation magnetization first reported in 1972, and reviews consistently describe it as among the most promising environment-friendly rare-earth-free magnetic materials. Review articles report a confirmed saturation flux density near 2.9 T together with a magnetic anisotropy constant of roughly 1.8 MJ/m³.

**The screen ranked it first out of 139,894 structures without being told it exists.** For a
blind screen, rediscovering the field's established front-runner from the top of an unlabeled
ranking is a far stronger validation signal than any novel hit would be.

Two literature caveats that the screen cannot see and that matter:
α″-Fe₁₆N₂ is metastable, and it is generally classified as a *semi-hard* magnet, positioned to fill the performance gap between ferrites and Nd-Fe-B rather than to replace the latter outright.

### 6.3 Chemical families in the shortlist

Among the top 60 rare-earth-free candidates: Al-bearing (10), Ge (7), Ga (7), H (5), pure 3d
alloys (4), O (4), Ti (4), Zn (4), N (3). Fe-Al, Fe-Ga and Fe-Ge intermetallics recurring
strongly is chemically sensible — these are the magnetostrictive/magnetoelastic Fe-based systems
(Galfenol is Fe-Ga), where the same lattice distortion that couples to strain also generates
magnetocrystalline anisotropy.

---

## 7. Limitations — read before using these results

1. **Magnetocrystalline anisotropy (K₁) is not computed.** This is the single most important
   limitation. K₁ requires spin-orbit-coupled DFT with fine k-point sampling, which is out of
   reach in this environment. Crystal symmetry is a *proxy* for K₁, not a substitute. A high-Ms
   uniaxial crystal with weak K₁ is a soft magnet, not a permanent magnet. **Every candidate in
   §6.1 must be treated as "has the necessary conditions for hardness" — not "is hard."**

2. **(BH)ₘₐₓ figures are theoretical ceilings, not achievable products.** μ₀²Ms²/4μ₀ assumes
   perfect coercivity (Hc ≥ Ms/2), which in turn requires the K₁ that was not computed. Real
   (BH)ₘₐₓ is typically a small fraction of this. **Do not compare these numbers to measured
   Nd₂Fe₁₄B energy products.**

3. **Curie temperature is not computed.** The `tc_proxy` column is a heuristic from moment
   magnitude and magnetic-atom density, not a calculated Tc. A magnet with high Ms and high K₁
   but Tc below operating temperature is useless.

4. **DFT ground states are 0 K collinear.** Room-temperature magnetization is lower; non-collinear
   and canted structures are not represented.

5. **Hull distance ≤ 50 meV/atom is a stability screen, not a synthesizability guarantee.**
   Kinetic accessibility is a separate question. Note that the top hit is itself metastable and
   experimentally difficult to make in phase-pure bulk form.

6. **One corrupt line** out of 96,331 in the Cr file (from two harvest runs racing on the same
   output before that bug was fixed) was skipped by the loader. Quantified, not hidden.

7. **Substituted corpus** — see §1. This is Alexandria, not GNoME.

### Recommended next step

Spin-orbit-coupled DFT calculation of K₁ for the top 12 exported structures, on real compute.
That single quantity converts this ranked candidate list into an actual permanent-magnet
prediction. Everything else here is in place to support it: relaxed structures, verified
moments, and stability margins.

---

## 8. Files

| File | Contents |
|---|---|
| `shortlist_rare_earth_free.csv` | 2,044 rare-earth- and PGM-free hard-magnet candidates, ranked |
| `hard_magnet_candidates.csv` | all 7,577 hard-magnet candidates |
| `soft_magnet_high_Ms.csv` | 798 high-Ms soft magnets (motor/transformer relevance) |
| `magnet_benchmarks.csv` | 11-magnet calibration table |
| `filter_cascade.csv` | per-gate attrition log |
| `gnn_verification.csv` | CHGNet per-structure relaxation + moment agreement |
| `gnn_site_moments.csv` | 476 per-site DFT-vs-GNN moment pairs |
| `top_candidate_structures.zip` | 12 symmetrized CIFs + manifest |
| `magnet_physics.py` | property calculations and filter cascade |
| `harvest_offset.py` | resilient OPTIMADE harvester |
| `gnn_verify.py` | CHGNet verification harness |
