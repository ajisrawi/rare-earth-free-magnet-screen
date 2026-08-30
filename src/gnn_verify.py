"""CHGNet verification of screened candidates.

CHGNet is a graph neural network trained on Materials Project relaxation
trajectories. It predicts energy, forces and per-site magnetic moments -- the
closest available analogue of the GNoME-class model in the project brief.

Because our candidate properties come from Alexandria (an independent DFT
database CHGNet was NOT trained on), comparing CHGNet's predicted site moments
against Alexandria's DFT moments is a genuine out-of-distribution check rather
than a self-consistency test.
"""
import numpy as np
import pandas as pd
from pymatgen.core import Structure, Lattice


def to_structure(rec):
    """Alexandria attribute dict -> pymatgen Structure."""
    return Structure(
        Lattice(np.asarray(rec["lattice_vectors"], dtype=float)),
        rec["species_at_sites"],
        np.asarray(rec["cartesian_site_positions"], dtype=float),
        coords_are_cartesian=True,
    )


def verify(records, model, relax=True, fmax=0.1, steps=60):
    """Run CHGNet on each record; compare moments and energetics against DFT.

    Returns a per-structure DataFrame and a per-site moment comparison frame.
    """
    from chgnet.model import StructOptimizer
    opt = StructOptimizer(model=model) if relax else None
    rows, site_rows = [], []

    for rec in records:
        rid = rec.get("id") or rec.get("immutable_id")
        try:
            s = to_structure(rec)
            pred = model.predict_structure(s)
            m_gnn = np.asarray(pred["m"]).flatten()
            m_dft = np.asarray([x for x in (rec.get("_alexandria_magnetic_moments") or [])],
                               dtype=float)
            f_max = float(np.abs(np.asarray(pred["f"])).max())

            rec_out = dict(
                id=rid, formula=rec.get("chemical_formula_reduced"),
                nsites=len(s), e_gnn_eV_per_atom=float(pred["e"]),
                max_force_eV_per_A=f_max,
                gnn_total_moment_muB=float(np.abs(m_gnn).sum()),
                dft_total_moment_muB=float(np.abs(m_dft).sum()) if m_dft.size else np.nan,
            )

            # per-site moment agreement (site order is preserved by construction)
            if m_dft.size == m_gnn.size and m_dft.size:
                rec_out["moment_rmse_muB"] = float(np.sqrt(np.mean((np.abs(m_gnn) - np.abs(m_dft))**2)))
                rec_out["moment_max_dev_muB"] = float(np.abs(np.abs(m_gnn) - np.abs(m_dft)).max())
                for sp, a, b in zip(rec["species_at_sites"], m_dft, m_gnn):
                    site_rows.append(dict(id=rid, formula=rec_out["formula"], species=sp,
                                          dft_moment_muB=float(a), gnn_moment_muB=float(b)))
            else:
                rec_out["moment_rmse_muB"] = np.nan
                rec_out["moment_max_dev_muB"] = np.nan

            if relax:
                r = opt.relax(s, fmax=fmax, steps=steps, verbose=False)
                fs = r["final_structure"]
                traj = r["trajectory"]
                e0, e1 = float(traj.energies[0]), float(traj.energies[-1])
                rec_out.update(
                    relax_energy_drop_eV=e0 - e1,
                    relax_energy_drop_eV_per_atom=(e0 - e1) / len(s),
                    volume_change_pct=100.0 * (fs.volume - s.volume) / s.volume,
                    final_max_force_eV_per_A=float(np.abs(np.asarray(traj.forces[-1])).max()),
                    relax_steps=len(traj.energies),
                )
            rows.append(rec_out)
        except Exception as e:
            rows.append(dict(id=rid, formula=rec.get("chemical_formula_reduced"),
                             error=str(e)[:150]))
    return pd.DataFrame(rows), pd.DataFrame(site_rows)
