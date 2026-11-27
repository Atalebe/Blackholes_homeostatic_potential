# Black-hole branch takeover and release admission

Date: 27 November 2026 (Europe/Prague). Stage: **BH-SIMBA-RELEASE-ADOPTION-002**.

## Outcome

The three original SIMBA `m100n1024/s50 BH_Bondi` products were recovered at their actual local custody paths, verified against their original whole-file SHA-256 digests, and bound to the accepted producer correspondence. **P2 and P3/C2 are now PASS within the exact two-field, three-product scope; combined P3 is PASS in that scope. J3, P4 and P6 remain HOLD.**

All **11 qualification gates** passed in the certifying execution and the Windows-launched verification. The runner passed **17 validation cases**, and the separately implemented reviewer passed **26 cases** and accepted the final receipt. Two hash implementations independently agreed on all three complete products. No new physical-memory or non-Markovian result is claimed.

This is a completed provenance admission. The correspondence was already available; the material change is establishing exact current custody and making the formal scoped adoption that the October review left pending.

## Repository audit

The audited checkout was `/home/satal/bh_stability_vector_space`, branch `main`, at `1d94e1dbe9ea6239fc0345435fe54ce323706ec1`. A fresh `git ls-remote` read agreed with that main-branch commit before the new work. The repository remote is `Atalebe/Blackholes_homeostatic_potential`.

The checkout contained two pre-existing tracked modifications, in `paper/manuscript_snapshot/main.tex` and `src/obs/29_extract_manga_maps_features.py`, and 1,339 untracked entries under Git's normal grouped display. That number counts status entries, not every underlying file. Both tracked changes were content-pinned and preserved; no reset, cleanup, or incorporation of unrelated unfinished work was performed. The source and result of this continuation are explicit new paths.

The latest earlier substantive SIMBA record was the 30 October follow-through. The 27 November scheduled audit carried its holds forward. The separate MaNGA C2-channel provenance concern remains outside this continuation.

## Recovery that changed the decision

Earlier applicability checks used the shorter path `/mnt/f/BH_SIMBA/real_data_custody/BH_Bondi_…`. The original products actually reside beneath:

```text
/mnt/f/BH_SIMBA/real_data_custody/
  BH_SIMBA_REAL_DATA_DIAGNOSTIC_001/acquisition_001/
```

The original acquisition manifest was present beside the files. Its complete bytes and its canonical internal custody receipt were verified. That manifest records the original official release URLs, product sizes, schema inventory, and product hashes.

| Snapshot | Rows in inherited schema | Complete bytes | Current SHA-256 matches original |
|---|---:|---:|---|
| 039 | 8,652 | 2,365,632 | Yes |
| 095 | 36,725 | 10,001,488 | Yes |
| 151 | 55,609 | 15,137,936 | Yes |
| **Total** | **100,986** | **27,505,056** | **3/3** |

Current bytes were hashed using Python `hashlib` and GNU `sha256sum`, then checked again before acceptance. The original HDF5 metadata inventory is inherited by exact whole-file identity; the HDF5 signature was also checked. **No new HDF5 dataset decode is claimed.** In particular, the row counts are the original schema counts carried forward through identical bytes, rather than counts from newly inspected scientific arrays.

## What the correspondence establishes

The complete six-message thread “SIMBA BH_Bondi: Mdot_bondi and /a,” dated 21–22 October 2026, was reviewed through Gmail. Romeel Davé identified `Mdot_bondi` as the Bondi contribution to accretion, with the torque-limited contribution making up the rest of the total. Koloina Rambeloson confirmed that the stored Bondi values are in solar masses per year and that `a` is the expansion factor at which each individual black hole was recorded, retaining common snapshot association. The user had already acknowledged their replies. No new email was sent.

The accepted evidence is specifically the named `m100n1024/s50 BH_Bondi` product family. The authors did not authenticate our local digests. This review makes the applicability inference by combining their family-level definitions with original acquisition provenance and the exact recovered file bytes.

The original P2 rule permits source/writer **or authoritative schema**. The registered fields are only `Mdot_bondi` and `a`. Requiring the writer implementation or another email enumerating all digests would add a requirement absent from that rule. The two-field correspondence is adequate once exact-object custody is established.

Raw emails, addresses, signatures, and full private correspondence captures are not included in this Git publication. Their existing local evidence manifest and claim map are integrity-checked by the runner.

## New gate state and its limits

| Gate | Previous state | State after this continuation | Scope or remaining condition |
|---|---|---|---|
| P1 current product custody | Historical PASS, current paths unverified | Revalidated PASS | Three Bondi release products only |
| P2 field identity/semantics | HOLD | **PASS** | `/Mdot_bondi` and `/a`, exact three products |
| P3/C1 cosmology | PASS | PASS retained | Previously accepted exact-run source authority |
| P3/C2 field units | HOLD | **PASS** | Bondi rate in solar masses/year; dimensionless record expansion factor |
| Combined P3 | HOLD | **PASS, scoped** | The two named fields plus inherited run cosmology |
| J3 identifier bridge | HOLD | HOLD | Exact release ID → snapshot BH index → CAESAR host unexecuted |
| P4 population/host join | HOLD | HOLD | Depends on J3 |
| P6 scientific readiness | HOLD | HOLD | Depends on complete prerequisites and test-specific semantic closure |

The conversion factor from stored `Mdot_bondi` to the stated solar-mass/year unit is **one**. No additional division by `a`, multiplication by `h`, or generic code-unit conversion follows from the evidence. The record expansion factor and snapshot association must remain separate. Scale factor is not a duration and has no fixed multiplier converting it to years.

This does not establish the units of `BH_Mass`, stored total `Mdot`, or host physical properties. It does not authorize an Eddington-normalized observable, certify released-ID semantics, or qualify a physical memory kernel. Those limits are carried in the machine-readable adoption decision.

## Qualification and logbook

The 11 gates cover the prospective scope contract, nine parent-source hashes, original custody receipt, complete product hashes, inherited schema and HDF5 signatures, the 25-entry correspondence manifest and five accepted claims, original acceptance rules and inherited cosmology, scoped adoption, negative controls, unchanged J3 boundary, and protected worktree preservation.

The runner's 17 cases exercise valid and invalid schema shapes/types, missing fields, duplicate entries, changed custody receipts, tampered or missing evidence, escaping/duplicate/empty manifest entries, duplicate JSON keys, and nonfinite JSON. The independent review's 26 cases additionally test altered product identities and row distributions, expanded scope, omitted gates, accidental hold promotion, false counters, and malformed JSON. These are qualification fixtures, not 43 scientific realizations.

A separate numbered continuation logbook entry was created only after the bundle, independent review, and artifact-manifest verification passed. It records what was tested, methods, results, failures, remaining limitations, and next steps. Verification runs do not add duplicate entries. This is a provenance/engineering entry, **not scientific Entry 128**.

The Linux launcher waits at the end in an interactive terminal. The Windows launcher includes `pause` and was executed successfully through Windows CMD into WSL. A copy for review is at `C:\\Users\\satal\\Downloads\\BH_SIMBA_Release_Adoption_002_Review_no_exit.cmd`.

## Governing next boundary

The unchanged J3 plan joins released `/ID` by exact equality to snapshot `/PartType5/ParticleIDs`, uses the resulting zero-based BH index to query CAESAR `/global_lists/galaxy_bhlist`, and checks the result against the serialized per-galaxy membership lists. Duplicate, ambiguous, unmatched, nonfinite, and no-host cases retain their original explicit treatment. There is no coordinate-based or approximate matching substitute.

Its frozen custody contract requires three full snapshots and three full CAESAR catalogs before any identifiers are decoded:

| Input group | Frozen complete-file byte budget |
|---|---:|
| Three full snapshots | 793,683,094,160 |
| Three CAESAR catalogs | 6,382,845,089 |
| Three recovered Bondi products | 27,505,056 |
| **All nine objects** | **800,093,444,305** |

These sizes come from the preserved source inventory; the remote service was not contacted again. During certification, the mounted physical volumes had approximately **100.83 GB free on C:**, **17.50 GB on F:**, and **44.94 GB on G:**. No listed physical volume could hold even the smallest complete snapshot. WSL's much larger virtual free-space figure is not the physical backing-volume capacity.

The next concrete task is to resolve a feasible custody route for that exact identifier bridge. Complete-file acquisition with sufficient storage would preserve the existing J3 contract. A compact, source-bounded identifier route is a possible alternative to design prospectively; it must have its own declared provenance guarantees and cannot be relabeled as having verified unacquired complete snapshots. This continuation does not change or execute that alternative.

No inference should be drawn from the host join remaining unexecuted. It is an outstanding data/provenance condition, not a negative scientific result about non-Markovian dynamics.

## Review files

- [Current continuation state](CURRENT_STATE.json)
- [Rolling continuation logbook](SIMBA_CONTINUATION_LOGBOOK.jsonl)
- [Source and no-exit launchers](simba_release_adoption_002/README.md)
- [Certifying result](../outputs/protocol/simba_release_adoption_002/certifying_20261127/RESULT.json)
- [Scoped adoption](../outputs/protocol/simba_release_adoption_002/certifying_20261127/ADOPTION.json)
- [Independent review](../outputs/protocol/simba_release_adoption_002/certifying_20261127/INDEPENDENT_REVIEW.json)
- [Resource boundary](../outputs/protocol/simba_release_adoption_002/certifying_20261127/J3_RESOURCE_ASSESSMENT.json)
