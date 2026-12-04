<!-- SPDX-License-Identifier: MIT -->
<!-- Copyright (c) 2026 The DM32-Trunking Authors -->

# Phase 10 hardware acceptance plan (DM-32UV)

This is the procedure for after the Phase 10 update, with `hardware/sysmgr-update-kit`. It is a plan: **none of it has
run on a radio.**
- Use synthetic profiles and authorised, isolated lab sources only.
- Never use a live trunked system, and never let anything transmit.
- Record each result as PASS / FAIL / NOT RUN in the lab log (`hardware/windows-kit/LAB_LOG_TEMPLATE.md`), with the
  log file each script wrote.

Stop rules:
- **A FAIL of A, B, E, H or L, or a crash record in K: stop at once.** Switch the radio off (for L: at once, PTT
  released). Then roll back (`Export-Dm32Profiles.ps1 -Label before-rollback`, `Restore-Dm32SysmgrBaseline.ps1`,
  `Test-Dm32P10Progmem.ps1 -Against sysmgr`).
- A FAIL of C, D, F, G, I, J or M: record it, finish the read-only checks, then roll back unless the project says
  otherwise in writing.
- Phase 10 is accepted only when every check is PASS. NOT RUN is not a PASS.

| # | Check | How | PASS when |
|---|---|---|---|
| **A** | Firmware version and codec | `Test-Dm32P10Runtime.ps1 -Port COMx -Image p10` (debug link `version`, `diag`) | `git=928a40b9`, `codec=dm32-049`, `dmr.codec=1`, diag `codec 049` |
| **B** | Program flash | radio OFF; `Test-Dm32P10Progmem.ps1 -Port COMx -Against p10` | `RESULT: PASS program flash = p10`: all 1 MB identical (bootloader, 110 sectors, empty sectors, codec slot) |
| **C1** | Conventional FM receive | an FM channel; a signal generator or an authorised lab transmitter into a dummy load or attenuator | audio heard; squelch opens and closes; the RX-only label is shown |
| **C2** | Conventional DMR receive | a DMR channel; an authorised lab DMR source on CC/slot/TG of the lab codeplug | the call is shown (TG, source); the run-time check counts the call |
| **D** | AMBE audio | the DMR call of C2, 2 calls of at least 10 s | clear speech; `dmr_stats` voice frames rise; 0 lost (as Phase 9: 144 frames, 0 lost) |
| **E** | External RF (FULL) | `..\windows-kit\Record-Dm32RfTest.ps1 -Port COMx` **without** `-Quick`: an instrument on VHF and UHF, positive control each band, all 14 attempts | `RESULT: all 14 attempts PASS … firmware TX counters 0`. A QUICK RF REGRESSION is not E: use it only for routine checks between sessions |
| **F** | Explicit channel table UI | Tools → Trunked systems → a new synthetic profile: table only, 3 channels (1 control, 2 traffic), RX typed, TX unknown, one LCN duplicate refused, one out-of-band refused | the screens of `docs/sysmgr-screens/` with these values; the refusals show their reason; the profile is READY |
| **G** | Profile persistence | after F: radio OFF/ON; `Export-Dm32Profiles.ps1 -Label after-p10`, then `dm32-t3-profile.py compare` against the PC copy of the profile (`records` → `readback`) | the profile is unchanged after the power cycle; compare: identical |
| **H** | Profiles kept by the update | before any edit: the `records-sha256` of the `before-p10` and `after-p10` exports; if they differ, `dm32-t3-profile.py compare <before-p10> <after-p10> --system N` (N as the export's `system N` lines) | the two `records-sha256` are equal (or compare: identical for every system): the update wrote no data flash |
| **I** | Unknown fields and drafts | a synthetic profile with model and colour code "unknown", no control channel | stored as DRAFT; Monitor/Select refuse it with the reason; no hunt starts (`view --section t3` shows no activity) |
| **J** | Multisite editing | a synthetic profile, sites A (ID 1) and B (ID 2), 2 channels each; disable B; save; export | B's channels are parked: `dm32-t3-profile.py compat` says "parked", no HAZARD; enable B: they are class 0 again (export, `records`) |
| **K** | Runtime heap and stack | `Test-Dm32P10Runtime.ps1` after C-J (radio on for at least 30 min, the System Manager used) | heap least free ≥ 2048 B; least task stack free ≥ 64 B; audio stack ≥ 512 B; watchdog gap ≤ 1000 ms; no crash record. Record the values next to Phase 9's (4960 / 3700 B / 423 ms) |
| **L** | Transmit stays off | during all of the above: PTT pressed in each mode | the radio refuses; firmware TX counters 0 (`diag`); the RF monitor shows nothing |
| **M** | Rollback readiness | `Export-Dm32Profiles.ps1 -Label before-rollback` | `compat` exit 0 or 1, never 2 |

## Sources and fixtures

- **Profiles:** only synthetic ones, `docs/sysmgr-profiles/*.json`, with made-up names and frequencies in the lab's
  authorised bands.
- **Signals:** a calibrated signal generator, or the lab's own authorised transmitter, into an attenuator or a dummy
  load. No over-the-air signal of a live trunked network is a source.
- **Tier III:** interoperability stays **NOT VERIFIED**. No live system is used. This plan checks the editor, the
  storage and the receive regression, not trunking.

## Records to keep (never in Git)

- logs: progmem, runtime, RF, profiles, install and rollback;
- the exports;
- the approval file;
- photos of the screens for F, I and J.
