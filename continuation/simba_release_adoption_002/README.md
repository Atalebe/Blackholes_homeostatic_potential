# SIMBA exact-release recovery and scoped P2/P3 adoption

This bundle binds the accepted October 21–22, 2026 producer correspondence to
the three original `m100n1024/s50` BH_Bondi release products. It makes an explicit
applicability judgment under the existing authoritative-schema rule. It does
not require the authors to have personally attested the local SHA-256 values.

## Exact scope

| Product | Rows | Bytes |
|---|---:|---:|
| BH_Bondi_m100n1024_039.hdf5 | 8,652 | 2,365,632 |
| BH_Bondi_m100n1024_095.hdf5 | 36,725 | 10,001,488 |
| BH_Bondi_m100n1024_151.hdf5 | 55,609 | 15,137,936 |
| Total | 100,986 | 27,505,056 |

The accepted source interpretation is restricted to `/Mdot_bondi` (Bondi-mode
accretion, already in solar masses per year) and `/a` (the dimensionless
expansion factor of each individual BH record, retaining common snapshot
association). The rate conversion factor to the stated unit is one. No
scale-factor division, Hubble-factor correction, constant conversion of scale
factor to elapsed time, or replacement by a snapshot-header epoch is licensed.

When all bundle gates and independent review pass, P2 and P3/C2 are adopted for
these two fields and exact products; P3 combines that scoped C2 with the
previously accepted, source-bound run cosmology. The J3 identifier bridge, P4
population/host join, and P6 readiness remain HOLD. Units of BH mass, total
accretion, host properties, and an Eddington normalization remain outside this
adoption. There is no new non-Markovian memory result or admission of M.

## Custody recovery

The original files reside beneath:

`/mnt/f/BH_SIMBA/real_data_custody/BH_SIMBA_REAL_DATA_DIAGNOSTIC_001/acquisition_001/`

The earlier review used a shorter path that omitted the two final directories.
This bundle checks each complete file with both Python SHA-256 and GNU
`sha256sum`, the original acquisition URLs, the self-hashed custody receipt,
the exact parent-source digests, and the preserved correspondence manifest.

The original HDF5 schema inventory is carried forward **only after identical
complete bytes have been established**. The bundle also reads the HDF5 file
signature. It does not reopen HDF5 through a library or decode scientific or
identifier datasets. These are deliberately separate claims.

## Run and review

Python 3.12 or later and GNU `sha256sum` are sufficient. No research environment
is changed or additional Python package installed.

From the repository root:

```bash
bash continuation/simba_release_adoption_002/run_bundle_no_exit.sh \
  --mode verify \
  --output outputs/protocol/simba_release_adoption_002/my_review
```

Use a fresh output directory. The shell launcher waits at the end when attached
to an interactive terminal. `run_bundle_no_exit.cmd` provides a Windows launcher
with an additional `pause`. For the initial accepted execution only, `--mode
certify` creates one numbered provenance/engineering logbook entry after all
gates, independent review, and artifact-manifest verification pass. It does not
create scientific Entry 128. Further verification runs do not append entries.

Original data and private correspondence stay at their existing local paths.
The runner fails closed if those evidence sources are missing or changed.
The source manifest covers the contract, executable code, independent reviewer,
launchers, and this README. Raw correspondence is not part of this source bundle.

## Remaining executable boundary

The unchanged J3 plan requires all three complete snapshots and three complete
CAESAR catalogs to be hash-pinned before identifier decoding. The frozen
nine-object inventory is approximately 800.09 GB in total, including the small
Bondi files. The resource report separately records physical mounted-volume
free space; a WSL virtual filesystem's apparent capacity is not a substitute.

The next scientific admission step is an exact, identifier-only bridge from
released `/ID` through snapshot `PartType5/ParticleIDs` to CAESAR membership,
with serialized-membership reconciliation and unmatched-row retention. A
bounded-source alternative must be prospectively specified and must never be
represented as having verified unacquired whole-file hashes.
