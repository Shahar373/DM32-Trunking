<!-- SPDX-License-Identifier: MIT -->
<!-- Copyright (c) 2026 The DM32-Trunking Authors -->

# Phase 10.9 hardware acceptance checklist (DM-32UV), PROPOSED

For after a Phase 10.3 → Phase 10.9 update with `hardware/sysmgr-p109-kit`, profile A or B. **The kit is PROPOSED:
it refuses to write a radio, and none of this has run on one.** A separate review must first change
`approval-status` in `SYSMGR_P109_MANIFEST.txt` to APPROVED in Git and write `FLASH-APPROVAL-P109.txt`.

Ground rules:
- Synthetic profiles only. Authorised, isolated lab sources only. No live trunked system. Nothing transmits.
- Record PASS / FAIL / NOT RUN for each check with the log the script wrote. NOT RUN is not PASS.
- Do not claim Tier III acceptance from this list. It checks the update and the diagnostics, not trunking.

## 0. Before the update (gates)

| # | Check | PASS when |
|---|---|---|
| G1 | Backup and rollback files | `Test-Dm32P109Ready.ps1 -Profile X`: every file check PASS (the approval lines aside until approved) |
| G2 | Profile export | `Export-Dm32Profiles.ps1 -Label before-p109` saved |
| G3 | FULL RF measurement of the installed image | `Record-Dm32RfTest.ps1` (not `-Quick`), all PASS, firmware TX counters 0 |
| G4 | Live run-time check of Phase 10.3 | `Test-Dm32CodecRuntime.ps1 -Expect codec`, `git=31278dd3` |
| G5 | Reference gate | `dm32-lab.py reference` on the generator's capture: READY (CRC ≥ 99%, offset within 0.3 steps, MER ≥ 20 dB) |
| G6 | External continuous TX monitor | running for the whole session; absent → NO-GO |

## 1. Image and preservation

| # | Check | PASS when |
|---|---|---|
| A | Firmware | `version` says `git=b8e4341c`; `codec=dm32-049` |
| B | Program flash | full 1 MB read equals `expected_p109<a\|b>_progmem.bin` |
| C | Profiles kept | `records-sha256` of `before-p109` and `after-p109` equal |
| D | RX-only | `core.lab_no_rf=1`, `t3.tx_built=0`, `t3m.sent=0`, no TX seen by the external monitor |
| E | Diagnostic version | `t3m.diag=5`; profile A `dmrrx.built=0`; profile B `dmrrx.built=1`, `dmrrx.have=1` |

## 2. Regression

| # | Check | PASS when |
|---|---|---|
| F | Conventional FM receive | audio on a lab FM carrier; squelch opens and closes |
| G | Conventional DMR receive (lab source, synthetic IDs) | voice decodes with the dm32-049 codec |
| H | Scan and dual watch with Listen | Listen ends the scan; `t3m.scan_ended` counts it; back to the channel afterwards (patch 0007) |
| I | Listen without a radio ID | refused with the message; `t3m.no_id` counts it (patch 0008) |
| J | System Manager screens | open every screen; nothing cut, no crash record |

## 3. Diagnostics (profile B)

| # | Check | PASS when |
|---|---|---|
| K | Collect | `dm32-lab.py collect` on generator off and on: availability `section` for 40, 41, 42 |
| L | Counter consistency | `dmrrx.bursts ≥ dmrrx.csbk`; `t3rx.crc_ok ≤ t3rx.bursts`; no counter goes down inside one epoch (AC9) |
| M | Reset | after a new Listen, `t3rx.*` restart from zero; `dmrrx.*` cleared by the DMR start |

Outcome of K–M is recorded as measured. Zero bursts with the reference READY is a finding about the radio's receive
path, not a failure of this checklist.

## Stop rules

- A FAIL of A, B, C or D: radio off, then the primary rollback `Restore-Dm32P103Baseline.ps1` (once approved) and a
  full program-flash check against `expected_p103_progmem.bin`.
- Any other FAIL: record, finish the read-only checks, then decide in writing.
