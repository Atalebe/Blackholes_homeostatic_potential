# SIMBA compact identifier route: J3R-003

This is a prospective, identifier-only continuation of the black-hole branch. It qualifies a compact source reader and exact identity-to-host join for the three registered snapshots (39, 95, 151). It does not change the original J3 complete-file custody contract. Original J3, P4 and P6 remain HOLD.

## Scope and claims

The six remote source files are the exact snapshot and ordinary CAESAR URLs in the retained nine-object inventory. The three local BH_Bondi products retain their original complete-file SHA256 custody. The seven selected paths per snapshot, or 21 dataset instances across nine files, are defined by `hdf5_guard.FIELDS`:

| Source | Complete logical dataset paths |
| --- | --- |
| BH_Bondi release | `/ID` |
| Snapshot | `/PartType5/ParticleIDs` |
| Ordinary CAESAR | `/galaxy_data/GroupID`, `/global_lists/galaxy_bhlist`, `/galaxy_data/lists/bhlist`, `/galaxy_data/bhlist_start`, `/galaxy_data/bhlist_end` |

No rate, mass, position or record-epoch dataset is decoded. HDF5 metadata and neighboring raw bytes may share a fetched page; only allowlisted logical datasets are decoded. This stage performs no model fit and supplies no result about non-Markovian cosmological memory or H, R, S, M.

J3R proves, when real admission eventually succeeds, a different custody claim from original J3: exact source URL and historical strong-validator tuple, checksums of the acquired byte ranges, complete extracted-array hashes, and cache-only replay. It cannot supply a SHA256 for the unacquired complete remote file. Original registered HTTP transport is unauthenticated; locally generated hashes do not turn it into authenticated transport. The prospective scope and HTTP supplement retain these limits explicitly.

## Admission and acquisition

All six remote files must first return the historical ETag, byte length and Last-Modified tuple. Every range request uses `If-Match` and `Range`. The reader accepts only the exact 206 response, range and total length; it rejects a full-file 200 response before body acquisition, redirects, changed or weak validators, unexpected encoding, oversized bodies and truncated bodies. There are no automatic retries or alternate-source fallbacks.

Each source is limited to 512 requests, 64 KiB pages and a 64 MiB byte budget, with a 384 MiB aggregate byte cap. The request/page combination is stricter than the byte cap: at most 32 MiB of complete 64 KiB pages per source. The no-exit launcher bounds a bundle to 600 seconds. A layout needing more resources fails closed and requires a separately declared continuation; the code does not expand the limits automatically.

Each acquired page is stored with its source tuple, offset, length and SHA256. Offline replay never contacts the source, never invents missing bytes, and must reproduce both schema receipts and complete array bytes. HDF5 selection rejects soft or external links, virtual or external storage, nonvector or ambiguous dtypes and unqualified filter IDs. Files close before their underlying range readers.

The exact join retains original row order. It converts only safe, integral finite release IDs; keeps nonfinite release rows explicitly; requires unique exact snapshot IDs; and reconciles the complete global and serialized CAESAR membership arrays. An independent sorted-search implementation must agree with the dictionary implementation. No nearest-neighbor, tolerance-based or property-based matching is permitted.

## Run the bundled qualification

The isolated environment is `/home/satal/.venvs/bh-j3r-custody`, pinned in `contract.json`. Launch from the repository:

```bash
bash continuation/simba_j3r_compact_003/run_bundle_no_exit.sh \
  --mode qualify \
  --output /home/satal/bh_j3r_work/003/review_UNIQUE_LABEL
```

The output directory must be new. The default qualification uses fabricated loopback HTTP/HDF5 fixtures and whole-file hashes of the local releases. It makes no public-provider requests and decodes no real identifier arrays. `run_bundle_no_exit.cmd` provides a Windows double-click launcher with a pause after success or failure; the shell launcher also waits for review in an interactive terminal.

Qualification bundles transport attacks, HDF5 guards, identity/membership checks, independent joins, compact extraction and offline replay with source/parent custody and worktree-preservation gates. Every required group must run without failures, errors or skips. Failed attempts retain diagnostics and produce no accepted logbook entry. `--mode certify` adds one numbered **engineering** entry only after all qualification gates pass; an existing entry for this stage is never duplicated.

The two bounded metadata attempts on 27 November 2026, one HTTPS and one original HTTP, both timed out before body acquisition. Those observations establish a source-admission hold for this run, not a general diagnosis of the provider. Qualification neither retries them nor treats them as a successful real crosswalk.

## A subsequent real attempt

Use the same frozen source bundle and its successful qualification result. Choose a new private work directory:

```bash
bash continuation/simba_j3r_compact_003/run_bundle_no_exit.sh \
  --mode execute \
  --qualification-result outputs/protocol/simba_j3r_compact_003/certifying_20261127/RESULT.json \
  --output /home/satal/bh_j3r_work/003/real_UNIQUE_LABEL
```

This is a new admission attempt, not an automatic retry. All six source versions must be admitted before identifier decoding begins. Real source layout compatibility and the resource budget remain unproven until that succeeds. Successful range capture, complete-array extraction, cache replay, source revalidation and exact joins are all required for a real J3R PASS. A technically valid negative crosswalk remains a recorded HOLD; identifiers or sample rules must not be changed to make it pass.

Raw real ranges and crosswalks belong in the private working directory. Publish only reviewed code, counts, sanitized metadata and integrity receipts. A real J3R result still requires separate adjudication before P4 can advance; P6 and the non-Markovian analysis remain downstream.

## Sources for transport and file handling

- [HTTP semantics, RFC 9110](https://www.rfc-editor.org/rfc/rfc9110.html): conditional requests, strong validators and partial content.
- [h5py file objects](https://docs.h5py.org/en/stable/high/file.html): Python file-like drivers and close order.
- [h5py groups](https://docs.h5py.org/en/stable/high/group.html): explicit link inspection.
- [h5py datasets](https://docs.h5py.org/en/stable/high/dataset.html): dataset layout, filters, external storage and virtual datasets.

Project-specific acceptance comes from the preserved preregistrations and the exact source pins in `contract.json`, not from these general API references.
