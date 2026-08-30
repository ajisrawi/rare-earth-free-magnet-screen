# Rare-earth-free permanent magnet screen

A GNoME-style computational screen over **139,894 machine-learning-discovered, DFT-relaxed
crystals** for rare-earth-free permanent magnet candidates.

**Headline result:** the screen independently ranked **α″-Fe₁₆N₂** (as Fe₈N in space group 139)
first out of 139,894 structures — without being told it exists. That phase is the leading
rare-earth-free permanent-magnet candidate in the experimental literature, first identified by
Jack in 1951. Rediscovering the field's established front-runner from the top of an unlabeled
ranking is the strongest available validation of a blind screen.

![Screen overview](figures/fig1_screen_overview.png)

## Results at a glance

| | |
|---|---|
| Structures screened | 139,894 (unique, all with per-site DFT moments) |
| Hard-magnet candidates | 7,577 |
| Rare-earth- and PGM-free candidates | 2,044 |
| High-Ms soft magnets (reported separately) | 798 |
| Structures exported as CIFs | 12 |
| Calibration accuracy vs. 11 known magnets | **MAE 0.101 T, median error 4.5%** |
| Independent GNN moment correlation | **r = 0.982** (n = 476 sites) |

### Top rare-earth-free, platinum-group-free candidates

| # | Formula | Space group | μ₀Ms (T) | E-hull (meV/atom) |
|---|---|---|---|---|
| 1 | **Fe₈N** ≡ α″-Fe₁₆N₂ | 139 (I4/mmm) | 2.241 | 3.9 |
| 2 | CoFe₃ | 166 | 2.339 | 16.8 |
| 3 | Co₂FeMn | 123 | 2.240 | 4.4 |
| 4 | Co₈Fe₇Ge | 166 | 2.085 | 0.3 |
| 5 | AlFe₁₁ | 164 | 2.084 | 12.6 |
| 6 | LiMn₃O₄ | 139 | 1.972 | 4.7 |

![Calibration and shortlist](figures/fig2_calibration_shortlist.png)

## Read this before using the results

**Magnetocrystalline anisotropy K₁ is not computed.** It requires spin-orbit-coupled DFT with
fine k-point sampling. Crystal symmetry is used as a *proxy*, not a substitute. A high-Ms
uniaxial crystal with weak K₁ is a soft magnet, not a permanent magnet — so every candidate
above should be read as **"has the necessary conditions for hardness," not "is hard."**

Consequently the (BH)ₘₐₓ figures in the results tables are **theoretical ceilings**
(μ₀²Ms²/4μ₀, which assumes perfect coercivity), not achievable energy products. Do not compare
them to measured Nd₂Fe₁₄B values. Curie temperature is likewise a heuristic, not a calculation.

**Data source:** this screen uses the [Alexandria database](https://alexandria.icams.rub.de)
(Marques group, Ruhr-Universität Bochum) over OPTIMADE — **not** GNoME's own released dataset,
which was unreachable from the build environment. Alexandria is a defensible substitute here
because it exposes the *per-site* magnetic moments the screen depends on, which GNoME's public
summary tables do not; both are ML-generated then DFT-relaxed. See `docs/REPORT.md` §1.

Full limitations: `docs/REPORT.md` §7.

## Repository layout

```
src/         screening pipeline
  magnet_physics.py    Ms, net moment fraction, (BH)max, symmetry descriptors, filter cascade
  harvest_offset.py    resilient OPTIMADE harvester (adaptive slice subdivision)
  harvest_sliced.py    magnetization-sliced query partitioning
  gnn_verify.py        CHGNet verification harness
results/     ranked candidate tables, calibration, per-gate attrition, GNN agreement
structures/  12 symmetrized CIFs + MANIFEST.csv (Alexandria IDs, Ms, hull distance)
figures/     the two publication figures above
docs/        REPORT.md — full method, negative results, limitations
```

## Method

1. **Harvest** — server-side OPTIMADE filtering on the six 3d magnetic elements (Fe, Mn, Co, Ni,
   Cr, V), requiring hull distance ≤ 50 meV/atom and cell moment ≥ 1.0 μB. 163,020 raw records
   → 139,894 unique structures.
2. **Physics** — μ₀Ms from cell moment and volume (1 μB/Å³ = 11.654 T, constant independently
   re-derived); net moment fraction |Σμᵢ|/Σ|μᵢ| to separate ferromagnets from compensated
   antiferromagnets; theoretical (BH)ₘₐₓ; crystal system and conventional-cell axial ratio.
3. **Cascade** — ferro/ferrimagnetic → metallic → uniaxial → μ₀Ms ≥ 0.8 T → non-radioactive →
   hard-magnet gate → rare-earth/PGM-free.
4. **Calibrate** — 11 experimentally characterized magnets through the *identical* code path.
5. **Verify** — CHGNet (trained on Materials Project, not Alexandria — genuinely
   out-of-distribution) on 40 candidates + 8 benchmarks.

### Two negative results worth reading

Both are documented in full in `docs/REPORT.md` §3, because they changed the answer:

- **A geometric anisotropy metric that failed calibration and was discarded.** A "pseudo-cubic
  score" built from cell angles ranked bcc Fe's rhombohedral primitive cell as *more*
  anisotropic than Nd₂Fe₁₄B — the metric is confounded by cell choice. Replaced with
  cell-invariant descriptors.
- **The first ranking's entire top was soft magnets.** Fe-Co alloys at the Slater-Pauling
  ceiling (~2.4 T) dominated it. Good evidence the physics layer was right; a failure of
  purpose, since Fe-Co is the archetypal *soft* magnet. The fix that worked tests whether the
  **magnetic sublattice** is non-cubic (replacing 3d species with a dummy species to separate
  lattice geometry from chemical decoration), with an exemption demanded by a real
  counter-example — L1₀ FeNi, whose hardness comes entirely from chemical layering on a cubic
  parent. The gate agrees with ground truth on 8/8 benchmarks, including correctly rejecting
  bcc Fe.

## Reproducing

```bash
conda create -n matmag python=3.12
conda activate matmag
pip install pymatgen pandas pyarrow matplotlib ase requests torch chgnet

python src/harvest_offset.py      # ~40 min; writes data/raw_<El>.jsonl, resumable
python src/gnn_verify.py          # CHGNet verification
```

The harvester is resumable and rate-limit tolerant. Alexandria's endpoint returns
`QueryCanceled` (PostgreSQL statement timeouts) under large pages at deep offsets, concurrent
requests from one client, and certain expensive filter windows; the harvester partitions along
the magnetization axis, addresses pages by explicit offset, retries per page, and halves the
window and recurses on timeout.

## Next step

Spin-orbit-coupled DFT calculation of K₁ for the 12 exported structures. That single quantity
converts this ranked candidate list into an actual permanent-magnet prediction; everything
needed to feed it — relaxed structures, verified moments, stability margins — is in
`structures/`.

## Citation

If this pipeline is useful, please cite the underlying data and models:

- **Alexandria database** — Schmidt et al., *Machine-learning-assisted determination of the
  global zero-temperature phase diagram of materials*, Adv. Mater. 35, 2210788 (2023).
- **CHGNet** — Deng et al., *CHGNet as a pretrained universal neural network potential for
  charge-informed atomistic modelling*, Nat. Mach. Intell. 5, 1031 (2023).
- **pymatgen** — Ong et al., Comput. Mater. Sci. 68, 314 (2013).

## License

MIT for the code in `src/`. The Alexandria-derived data in `results/` and `structures/` is
subject to that database's terms (CC-BY 4.0).
