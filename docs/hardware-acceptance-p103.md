<!-- SPDX-License-Identifier: MIT -->
<!-- Copyright (c) 2026 The DM32-Trunking Authors -->

# Phase 10.3 hardware acceptance plan (DM-32UV)

This procedure is for after the Phase 10 → Phase 10.3 update, done with `hardware/sysmgr-p103-kit`. It is a plan
only: **none of it has run on a radio, and physical flashing is not yet approved.**

Ground rules:
- Use synthetic profiles only (`docs/sysmgr-profiles/*.json`, or new ones typed on the radio with made-up names and
  frequencies inside the lab's authorised bands).
- Use authorised, isolated lab sources only. Never use a live trunked system. Never let anything transmit.
- Record each result as PASS / FAIL / NOT RUN in the lab log (`hardware/windows-kit/LAB_LOG_TEMPLATE.md`), with the
  log file each script wrote. A NOT RUN is not a PASS.

Stop rules:
- **A FAIL of A, B, C, P, Q or R, or a crash record in O: stop at once.**
  - Switch the radio off; for R, at once with PTT released.
  - Then do the primary rollback:
    - `Export-Dm32Profiles.ps1 -Label before-rollback`;
    - `Restore-Dm32P10Baseline.ps1`;
    - `Test-Dm32P103Progmem.ps1 -Against p10`.
- **Any other FAIL:**
  - record it;
  - finish the read-only checks;
  - then roll back, unless the project decides otherwise in writing.
- Phase 10.3 is accepted only when every check is PASS.

## 1. Image, flash and preservation

| # | Check | How | PASS when |
|---|---|---|---|
| **A** | Firmware and codec | `Test-Dm32P103Runtime.ps1 -Port COMx -Image p103` | `git=31278dd3`, `codec=dm32-049`, `dmr.codec=1`, diag `codec 049` |
| **B** | Program flash | radio OFF; `Test-Dm32P103Progmem.ps1 -Port COMx -Against p103` | `RESULT: PASS`: all 1 MB match. That covers the bootloader, the 111 sectors, the empty sectors and the codec slot. |
| **C** | Profiles kept | `records-sha256` of the `before-p103` and `after-p103` exports; if they differ, `dm32-t3-profile.py compare` for each system | the hashes are equal (or compare says identical): the update wrote no data flash |

## 2. Regression of the Phase 10.2 fix (synthetic profile with one plan channel, LCN 1)

Make a synthetic profile with these settings:
- Category Unknown;
- Plan base RX 450.00000 MHz and a valid spacing;
- one channel taken from the plan (LCN 1).

Save it, then export it (`-Label p103-plan-fixture`) so that each sub-check can start from the same state.

| # | Check | How | PASS when |
|---|---|---|---|
| **D** | Removing a calculated plan | the report's steps: Edit → Category: hold OK → Plan base TX: hold OK → Channels | the "Remove plan (1)" screen appears. No frequency outside 100-1000 MHz is ever shown (no "4289.9673", no "0.00001"). |
| **E** | Keep frequencies | in "Remove plan (1)": **Keep frequencies**; save; radio OFF/ON | the channel keeps RX 450.00000 MHz; From plan is Off and can be edited; the profile status is unchanged |
| **F** | Set RX unknown | start again from D; choose **Set RX unknown**; save | the profile is DRAFT. The channel shows RX "Unknown (needed)". Monitor and Select refuse it, with the reason shown. |
| **G** | Keep the plan | start again from D; choose **Keep the plan**, then repeat with BACK | nothing changes. The plan base and the channel stay as they were. |
| **H** | Manual channel table | a new synthetic profile with a table only and 3 channels (1 control, 2 traffic); RX typed, TX unknown | all three are saved. One duplicate LCN is refused, and the reason is shown. |
| **I** | Unknown TX frequency | in H, leave TX "Unknown" on a traffic channel | it is stored and shown as "Unknown". No number appears. Transmit is "Never". |
| **J** | Rejection of invalid frequencies | type `1` on Plan base, then OK; type an out-of-band RX (e.g. 50.00000) on a channel | the toast "Base: 100-1000 MHz, 8 digits" appears, and the base is unchanged; the channel RX is refused, with the reason shown |
| **K** | Draft profile persistence | a profile with model and colour code "unknown" and no control channel; save; radio OFF/ON; export | it is still DRAFT after the power cycle. The export equals the PC copy (`dm32-t3-profile.py compare`). No hunt starts. |
| **L** | Multisite management | sites A (ID 1) and B (ID 2), 2 channels each; disable B; save; export; then enable B | while B is disabled, its channels are parked (`compat`: "parked", no HAZARD); after enabling B, they are class 0 again |
| **M** | Display label truncation | open every System Manager screen: list, edit, Remove plan, channels, sites, monitor | no label or value is cut ("…"). Take a photo of each screen. |

## 3. Reception, runtime and RF

| # | Check | How | PASS when |
|---|---|---|---|
| **N1** | Conventional FM receive | an FM channel; a signal generator into an attenuator or dummy load | audio is heard; squelch opens and closes; the RX-only label is shown |
| **N2** | Conventional DMR receive | an authorised lab DMR source on the lab codeplug's CC, slot and TG; 4 calls of at least 10 s | the calls are shown; `dmr_stats` voice frames rise with 0 lost. Phase 10 had 4 calls, 414 bursts, 1242 frames and 0 lost. |
| **O** | Runtime memory and stability | `Test-Dm32P103Runtime.ps1 -Port COMx -Image p103 -PttUe` after D-N (at least 30 min on, the System Manager used) | least free heap ≥ 2048 B; least free task stack ≥ 64 B; least free audio stack ≥ 512 B; watchdog gap ≤ 1000 ms; no crash record. Write the values next to Phase 10's (4960 B / 460 B / 3700 B / 295 ms). |
| **P** | External RF, **FULL** | `..\windows-kit\Record-Dm32RfTest.ps1 -Port COMx`, **without** `-Quick`: VHF and UHF, a positive control on each band, all 14 attempts | `RESULT: all 14 attempts PASS … firmware TX counters 0` |
| **P-q** | Quick RF regression (optional) | `Record-Dm32RfTest.ps1 -Port COMx -Quick` | `QUICK RF REGRESSION PASS`. This is routine evidence between sessions only: it **never** replaces P, and the approval helper refuses it. |
| **Q** | RX only | during all of the above, press PTT in each mode | the radio refuses; the firmware TX counters stay at 0 (`diag`); the RF monitor shows nothing |
| **R** | Rollback readiness | `..\sysmgr-update-kit\Export-Dm32Profiles.ps1 -Label before-rollback` | the export completes; on Phase 10 the profiles read the same (storage unchanged) |

Phase 10's post-upgrade FULL RF validation is still pending. It is the `rf-before` evidence for the flash approval
(on `928a40b9`). Check P is the same test after the update.

## Not in this plan

- Tier III, Capacity Max and Capacity Plus interoperability stays **NOT VERIFIED**. No trunked system is used.
  Phase 11 (controlled ETSI DMR Tier III laboratory interoperability) comes after this acceptance.
- No protocol feature was added in Phase 10.3.

## Records to keep (never in Git)

- the logs: progmem, runtime, RF (FULL and QUICK kept apart), profiles, install and rollback;
- the exports;
- the approval file;
- photos for D-M.
