# Reproducibility Guide

This repository is archived in Zenodo at:

DOI: 10.5281/zenodo.20635940

The archival manuscript-supporting snapshot corresponds to Git tag:

bh-homeostasis-manuscript-snapshot-2026-05-29-v2

## Active continuation

The 27 November 2026 [compact identifier continuation](continuation/J3R_COMPACT_ROUTE_REPORT_2026-11-27.md) qualifies J3R with 10 gates, 117 test methods and 600 randomized fabricated cross-checks. Real source admission remains HOLD after bounded metadata timeouts; original J3, P4 and P6 remain HOLD. The earlier scoped P2/P3 adoption remains in force. See the [current state and no-exit replay](continuation/README.md).

## Scope of the archived snapshot

The repository preserves the code, configurations, frozen manuscript-supporting tables, and figure files used for:

1. Reduced Tier 1 black hole HRSM time-domain analyses in simulation
2. Residence-based black hole ripeness and contextual maturity ranking
3. Source-driven GAMA observational black hole branches
4. Full MaNGA IFU extraction, state-vector construction, and robustness analyses
5. Manuscript-supporting LaTeX materials

## Repository structure

- `src/sim/`  
  Simulation-side scripts for time-domain black hole extraction, ripeness construction, variance scaling, robust dispersion tests, and ranking diagnostics

- `src/obs/`  
  Observational-side scripts for GAMA and MaNGA rebuilding, IFU extraction, robustness tests, and comparison analyses

- `configs/`  
  YAML configuration files controlling each run

- `outputs/tables/`  
  Frozen manuscript-facing summary tables retained in the archival snapshot

- `outputs/figures/`  
  Frozen manuscript-facing figures retained in the archival snapshot

- `paper/manuscript_snapshot/`  
  Manuscript-supporting LaTeX source snapshot

## Execution pattern

Runs are configuration-driven and are launched through:

python run_script.py <script_path> <config_path>

## Main manuscript-facing branches

### 1. Simulation time-domain HRSM branch
This branch provides the main simulation-level result:
- reduced Tier 1 black hole state-vector construction
- residence-based ripeness
- robust dispersion scaling
- contextual ripeness ranking
- anomaly and stable-core diagnostics

### 2. GAMA observational branch
This branch provides the main observational anchor:
- source-driven OIIIB plus D4000-offset branch
- source-driven OIIIB plus class-relative sigma-offset branch
- corrected null and stress tests
- leave-one-mass-bin-out sign-stability checks

### 3. Full MaNGA IFU branch
This branch serves as the main survey-scale robustness and portability test:
- near-full MAPS extraction
- age-conditioned and kinematic-conditioned IFU state vectors
- extraction failure audit
- clean-only verification
- host-mass sensitivity tests

## Notes on upstream data

The repository does not fully redistribute all upstream survey and simulation products where file size, licensing, or archival practicality make that inappropriate. Instead, it preserves:
- the code
- run configurations
- provenance paths
- frozen manuscript-supporting outputs
- reference links or local reference structure where applicable

This means the archival snapshot is intended as a reproducibility package for the manuscript-level analyses rather than as a complete mirror of every upstream raw dataset.

## Citation

If you use this repository, the archived reproducibility snapshot, or manuscript-supporting outputs, please cite:

**Stephen Atalebe.** *Blackholes Homeostatic Potential: reproducibility snapshot for reduced Tier 1 black hole HRSM, ripeness, GAMA observational anchor, and full MaNGA IFU robustness.* Zenodo. Version `bh-homeostasis-manuscript-snapshot-2026-05-29-v2`. DOI: **10.5281/zenodo.20635940**

### BibTeX

@software{atalebe_blackholes_homeostatic_potential_2026,
  author       = {Atalebe, Stephen},
  title        = {Blackholes Homeostatic Potential},
  version      = {bh-homeostasis-manuscript-snapshot-2026-05-29-v2},
  year         = {2026},
  publisher    = {Zenodo},
  doi          = {10.5281/zenodo.20635940},
  url          = {https://doi.org/10.5281/zenodo.20635940}
}
