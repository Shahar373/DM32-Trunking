<!-- SPDX-License-Identifier: MIT -->

# Phase 10.9: integrated RX firmware, modem diagnostics and next-phase readiness

| Item | Value |
|---|---|
| Question | Is there one consolidated RX-only image with the fixes of patches 0007–0010, versioned diagnostics that say what the modem framed, and a safe update route from the installed Phase 10.3 image? |
| Method | Review of patches 0007–0010, new patch 0011, two build profiles built twice from clean trees, host tests, synthetic replay and impairment tests, the lab tool and a PROPOSED Windows kit tested against an emulated radio |
| Status | **Physical Tier III acceptance is not claimed.** The physical receive failure is **not** resolved and its root cause is **not** determined. The update kit is **PROPOSED**, not approved for a radio |
| Base | upstream RadioFoundry `a8941a69` (pinned, unmodified); overlay patches 0001–0011, overlay commit `b8e4341c`; installed on the radio: Phase 10.3, `31278dd3` |

Nothing was flashed. Nothing transmitted. No network was captured. Only synthetic signals and invented identities
were used. Strict CRC, access controls, every RX-only protection and the 111-sector window are unchanged.

## 1. Summary

- **Lab findings recorded as measured** (§2). The RF reference capture failed its own 99% CRC target (93.37%), sat
  3911.1 Hz off the analyzer's center, and the absolute frequency accuracy of neither SDR was established. External
  continuous TX monitoring was unavailable. The radio's zero-burst result against that reference proves nothing
  about the radio.
- **Patch 0011** adds the HR_C7000 driver's own receive counters on the debug link (view `dmr_rx`, switch
  `CONFIG_DMR_RX_STATS`, off by default) and versions the overlay's diagnostics (`t3m.diag=5`, core `lab_no_rf`).
  It changes nothing the driver, the engine or the CRC check does.
- **Two profiles.** A: the standard RX-only System Manager (454,392 B). B: A + `dmr_rx`, with ARS and LRRP off
  (449,620 B). Both are reproducible (two clean builds, identical `.bin` and stripped ELF) and pass
  `check-no-rf.sh`.
- **Diagnostic inconsistencies resolved** (§5): missing sections are older images or upstream's debug tool, not an
  empty receiver; `can_tx=1` is the hardware band table, `lab_no_rf=1` is this build's policy; counters have stated
  reset epochs, and the lab tool now refuses to compare across one.
- **Lab tool**: `dm32-lab.py reference` is a gate on the signal generator before any radio test. The recorded
  reference is NOT_READY.
- **Update kit**: `hardware/sysmgr-p109-kit` (PROPOSED). Offline preparation and rehearsals work for both profiles.
  Install and rollback refuse while the manifest says PROPOSED; `check-repo.sh` keeps it that way in Git.
- **Readiness**: GO for offline review and for the next lab session with a corrected reference; NO-GO for physical
  installation (§12).

## 2. Lab findings (as reported; not reinterpreted)

### 2.1 Offline synthetic signal

| Measure | Value |
|---|---|
| Verification checks | 68 passed |
| CSBK | 78 of 78 valid |
| BER | 0% |
| MER | 34.87 dB |
| Offset | −3.4 Hz |

### 2.2 RF reference capture (signal generator → SDR)

| Measure | Value |
|---|---|
| CSBK decoded | 332 |
| CRC valid | 310 (93.37%) — **below the 99% target** |
| BER | 1.2562% |
| MER | 15.01 dB |
| Relative offset | −3911.1 Hz |
| Deviation scale | 0.9906 |
| Outer/inner ratio | 2.993 |
| Adaptive slicer | 310 valid |
| Fixed slicer | **0 bursts detected** |

The offset is relative to the SDR's own center. The absolute accuracy of the PLUTO Rev.C and the RSP1B was not
established, so which device, if either, sits on the nominal frequency is unknown.

### 2.3 DM32 physical test (installed Phase 10.3)

| Observation | Value |
|---|---|
| Engine state | HUNT entered |
| RSSI, generator on | about −54 dBm |
| RSSI, generator off | about −101 dBm |
| DMR bursts detected | none |
| Timing ticks | none |
| CSBK | none |
| CRC errors | none (nothing to check) |
| Transmission reported | none |

**Do not claim physical Tier III acceptance.** The RF reference did not meet the 99% CRC target, and the absolute
frequency accuracy of the individual SDRs was not established. External continuous TX monitoring was unavailable.

### 2.4 What the numbers allow

- The radio heard energy (a 47 dB RSSI step) and framed nothing. That is consistent with the receive chain never
  finding sync, which is earlier than the CRC failures of research/29e.
- −3911.1 Hz is about six 4FSK level steps (648 Hz each). A fixed slicer loses every burst at that offset; the
  synthetic test `test_bench_offset_and_precompensation` reproduces exactly that (adaptive decodes, fixed slicer 0
  valid, the compensated signal passes). The HR_C7000 in AF mode has no offset compensation (29h §1).
- This is a **hypothesis**, not a root cause: the offset was measured against an SDR whose own error is unknown,
  and the radio's own center was not measured. Profile B's `dmrrx.bursts`, `dmrrx.ticks` and `dmrrx.err_*` are the
  counters that would tell "no sync" from "sync but every check failed" on the radio.

## 3. Consolidated firmware: review of patches 0007–0010

| Area | Patch | Finding | Status |
|---|---|---|---|
| Listen startup | 0007 | a scan step, a dual-watch alternation or a codeplug reload stopped the engine Listen started; now each ends the scan or dual watch and the engine stays; `t3m.scan_ended`, `stop_why` count it | VERIFIED (host: radioCoreTest, t3mgrTest, sysmgr UI flows) |
| Missing radio ID | 0008 | the builtin codeplug has ID 0; the menu showed such a profile Ready. It now shows "No ID" and refuses with a message; the engine's ID requirement is unchanged, no ID is made up | VERIFIED (host) |
| `may_send` before the first start | 0008 | a guard for `cfg == NULL`: it can only make sending less possible | VERIFIED (host) |
| Scan / dual watch interaction | 0007 | as above; the conventional channel is restored when Listen ends | VERIFIED (host) |
| System Manager behavior | 0007–0008 | 440 UI flows, records 3/3, round trip 5/5 | VERIFIED (host) |
| Strict ETSI CRC | 0009 | the tap re-checks CRC-CCITT with the data type's mask (TS 102 361-1 B.3.12) **for counting only**; the engine's acceptance path (`t3_ms.c`) is unchanged by 0007–0011 except `may_send` | VERIFIED (diff review, host) |
| Residual privacy | 0010 | the residual value is no longer shown (a constant residual would be a mask); only its class and a repeat flag | VERIFIED (host, privacy test) |
| Diagnostic counter consistency | 0009–0011 | each key from its own field; reset semantics in §5.5 | VERIFIED (host: t3ViewTest, dmrRxViewTest) |
| Profile compatibility | 0007–0011 | no record encoder or decoder changed; Phase 10.3 profiles load unchanged | VERIFIED (host round trip); not on the radio |
| Conventional FM/DMR regression | all | upstream host suite and tier-2 regression pass | VERIFIED (host); not on the radio |
| Codec compatibility | all | codec slot, run window and table window untouched; the prep tool's `dm32-codec-check` passes on both profiles | VERIFIED (offline) |
| RX-only invariants | all | `check-no-rf.sh` PASS on A and B; `t3.tx_built=0`; `lab_no_rf=1` | VERIFIED (ELF check, host) |

## 4. HR_C7000 receive path and diagnostics

### 4.1 Path

| Stage | Component | What is known | Source | Counter (profile B) |
|---|---|---|---|---|
| RF front end | FD6818 | tunes f × (1 + Freq trim); RSSI uncalibrated | upstream spec, 29h | `rssi_dbm` (reg 0x67), `noise` (reg 0x65 + 25) |
| IF/AF | FD6818 discriminator → modem AF ADC | AF mode, **no offset compensation** | HR_C7000 datasheet | — (no safe read) |
| Modem | HR_C7000 | 4FSK slicer, sync correlator, slot timing | datasheet, driver | `dmrrx.ticks`, `dmrrx.in_sync` |
| Sync | HR_C7000 | burst framed when a sync word is found | driver | `dmrrx.bursts`, `acquired`, `lost`, `stale`, `restarts` |
| Burst validation | HR_C7000 FEC and checks | RX_TYPE_INFO bits 24..30 | driver, datasheet | `dmrrx.err_*`, `crc_bad`, `last_flags`, kinds |
| Driver queue | `hrc7000_dmr` | events to the DMR task | driver | `dmrrx.overflow` |
| Tier III tap | radio core | re-checks CRC per ETSI | overlay 0009 | `t3rx.*` |
| Tier III engine | `t3_ms` | hunt, camp | upstream | `t3.*` |

**Measured on hardware** (§2.3): RSSI values, HUNT entered, zero bursts and ticks. **Everything else in the table is
from source, datasheet and host tests.**

### 4.2 Read-only configuration inspection

No documented safe register read of the modem's analog configuration exists in the driver. The image therefore
reports `dmrrx.analog_init`: the analog control word the platform **wrote** at modem set-up (stored when written).
No undocumented register is read or written; no access-control path is touched.

### 4.3 Priority of the aggregate counters

1. `dmrrx.ticks` — is slot timing running at all?
2. `dmrrx.bursts`, `in_sync`, `acquired`, `lost` — is sync found?
3. `dmrrx.err_*`, `crc_bad`, kinds — what fails after sync?
4. `t3rx.chip_*`, `t3rx.crc_*` — does the core agree with the modem?
5. `dmrrx.overflow` — is anything lost in the driver?
6. `rssi_dbm`, `noise` — signal present?

## 5. Diagnostic inconsistencies

### 5.1 Missing `t3_mgr` / `t3_rx_diag`

The installed Phase 10.3 image predates sections 40 and 41 (patches 0009, 0010). Upstream's `rfoundry_debug.py`
does not know the overlay's section names and refuses them in argparse. Neither means "no data". Fix: the lab
tool reads by name, falls back to one full `view --json` walk, and records availability per section
(`section` / `walk` / `absent`); `t3m.diag` versions the overlay's keys (docs/diagnostic-protocol.md).

### 5.2 `rfoundry_debug.py` against the firmware

The overlay's copy names `t3_mgr`, `t3_rx_diag` and `dmr_rx`. Upstream's copy works through the walk. Tested both
ways (`test_upstream_debug_tool_falls_back_to_the_walk`, Windows CI).

### 5.3 `can_tx=1` with `t3.tx_built=0`

`can_tx` is the board's band table (the hardware can transmit on that band). `t3.tx_built=0` says no Tier III
transmit code is linked. Neither says what this build allows; the new core key `lab_no_rf=1` does. The lab tool's
AC7 fails an image that reports `lab_no_rf=0`. The HIL suite skips transmit tests on `lab_no_rf=1`.

### 5.4 RSSI and noise

`rssi_dbm` is register 0x67 as upstream converts it, with no DM32-specific calibration: it reads high. `noise` is
register 0x65 + 25, the squelch's metric, not a floor in dBm. Use both as relative values (on against off).

### 5.5 Reset semantics

| Counters | Cleared by |
|---|---|
| `dmrrx.*` | boot; the driver's RESET_COUNTERS at each DMR start |
| `t3.*`, `t3rx.*` | each engine start |
| `t3m.*` | boot |

`dm32-lab.py` AC9 (counter epoch): a counter going down, or `t3m.starts` changing, makes delta criteria
INCONCLUSIVE.

## 6. Size and memory

Built with `make fw-variants-repro` (csky-elf-gcc 14.2.0, gcc SHA-256 `bc2d15a1…5892`). Region sizes from the linker;
stack from `stack-check`.

| Image | Flash | RAM | Sectors | Least free stack | Warnings | no-RF |
|---|---|---|---|---|---|---|
| Phase 10.3 installed (`31278dd3`) | 451,196 B | 152,784 B | 111 | — | — | PASS |
| **Profile A** (`b8e4341c`) | 454,392 B (50.43%) | 153,080 B (72.39%) | 111 | idle 120 B | 0 | PASS |
| **Profile B** (`b8e4341c`) | 449,620 B (49.90%) | 152,904 B (72.31%) | 110 | idle 120 B | 0 | PASS |
| rx-only-lab | 435,768 B | 149,912 B | 107 | idle 120 B | 0 | PASS |
| minimal (upstream cfg) | 459,036 B | 150,696 B | — | idle 120 B | 0 | — |
| full (upstream) | 779,960 B | 196,376 B | — | idle 120 B | 0 | — |

- A against Phase 10.3: +3,196 B flash, +296 B RAM (patches 0007–0011; 0011 alone +24 B in A, its code is off).
- B against A: −4,772 B flash, −176 B RAM: `dmr_rx` costs about 1.5 KB, ARS and LRRP off save more.
- Modem SRAM 6 KB of 12,128 B; RTOS heap 33,280 B, unchanged.
- Update window 0xC000..0x7B000 (111 sectors): A fills it, B leaves one sector. **Not widened.**
- Codec region checks: the prep tool verifies on both profiles that the codec slot (0xE8000..0x100000), code
  (83,456 B) and tables (12,152 B) are byte-identical to the installed slot, the run window holds the code and the
  table address is in modem SRAM.
- Excluded from B to make room: `CONFIG_DMR_ARS`, `CONFIG_DMR_LRRP` (location and registration services a receive-only
  monitor does not use). No safety check, CRC check or RX-only guard was removed.
- Cross-board builds with the switch on (0 warnings): dm32 full 773,792 B, dm1801pro 737,688 B, rt10 505,068 B, db25d
  727,996 B. ARM boards not built (no ARM toolchain here).
- Reports per variant: `build/fw-variants/<variant>/{memory,sections,stack-check,largest-symbols,no-rf-check}.txt`
  and the linker map (not committed: build output).

### 6.1 SHA-256

| File | SHA-256 |
|---|---|
| Profile A `rfoundry_dm32.bin` | `3d36560d617429dc7bb0469d4947ffb6df3aad6840fe877d535724c352a7448d` |
| Profile A stripped ELF | `c4af7b0fffd175d530c3e3c06f64bbc646c253e2f033b1a95885f85b5908e487` |
| Profile B `rfoundry_dm32.bin` | `9267f3fd88c93d594d21715472ca8337e1cfcc07c81fe3f9ac3336e83bb5a3ea` |
| Profile B stripped ELF | `d0927b1712512265141424b7e5c7940b7cbe64c755a4f647be6d388ffaca996c` |
| Patch 0011 | `434f924fd4cab653f5515c40bff3593be7d2ccae75de15eb38c5f17cae67ea82` |

The full ELF and map differ between the two clean builds (debug paths); the image and the stripped ELF are
identical. The 0007–0010 patch hashes are in `SYSMGR_P109_MANIFEST.txt`.

## 7. Automated tests

| Area | Test | Result |
|---|---|---|
| Tier III synthetic replay | `make test` (t3MsTest), tier-2 regression, simcore | see §8 |
| Frequency-offset impairment | `test_4fsk_analyze.test_bench_offset_and_precompensation` (−3911.1 Hz) | PASS |
| Sync failure | `test_4fsk_analyze.test_sync_failure` (noise, CW) | PASS |
| Modem counters | `hrc7000DmrTest` (RxStats): per-check deltas, acquired, restart, lost, reset | PASS |
| Queue / overflow | `hrc7000DmrTest` `test_event_overflow` (upstream: a full event queue counted); `dmrRxViewTest`: `dmrrx.overflow` from its own field, at UINT32_MAX | PASS |
| Diagnostic protocol | `dmrRxViewTest` (on and off; widest reply 759 of 1002 B; privacy), `t3ViewTest` (`t3m.diag=5`) | PASS |
| Lab tool | `test_dm32_lab` (19): availability, walk fallback, epochs, AC7 guard, reference gate | PASS |
| Windows tooling | `Invoke-PsKitTests.ps1` (lab kit), `Invoke-SysmgrP109Tests.ps1` (PROPOSED kit) | PASS (Windows CI, §8) |
| UI regression | `tests/sysmgr/run.sh` (440 flows) | PASS |
| Profile persistence / rollback | `test_sysmgr_p109_prep` (6): both profiles, rehearsals a..n, refusals | PASS |
| RX-only negative controls | `check-no-rf.sh` on A and B; AC7 on `lab_no_rf=0`; kit refuses while PROPOSED; APPROVED without approval file still refuses | PASS (CI for the PowerShell part) |

## 8. Regression results

Run in this container on 2026-12-05 against overlay `b8e4341c`.

| Suite | Result |
|---|---|
| `make check` (pin, repository rules incl. the PROPOSED gate) | PASS |
| `make test` (upstream t3 host tests on the pin) | PASS (t3MsTest 34,398 checks, 0 failures) |
| `make test-tier2` | PASS (24 tests, 0 failed) |
| `make test-rxonly` (rxOnlyTest, control with the guard off, upstream suite on the overlay) | PASS |
| `make test-simcore` | PASS (followed every call, 0 false) |
| `make test-tools` | PASS (279 tests, 1 skipped: `test_real_images_sector_count` of the Phase 10.3 prep, because `build/fw-variants` now holds the 10.9 images) |
| `make sim` | PASS (all scenarios; 225 of 225 grants followed) |
| `tests/sysmgr/run.sh` (440 UI flows, records, round trip, rxOnly ×4, i18n, upstream suite) | PASS, run after patch 0011; the firmware has not changed since |
| Overlay host tests touched by 0011 (hrc7000DmrTest, RxStats, dmrRxViewTest on and off, t3ViewTest) | PASS, re-run at the end |
| `fw-variants --repro` (5 variants, twice) | PASS: `.bin` and stripped ELF identical |
| Cross-board builds with `CONFIG_DMR_RX_STATS=y` (dm32, dm1801pro, rt10, db25d) | PASS, 0 warnings |
| GitHub CI on `547f71e` (run 47549850959) | host PASS; `windows-ps` PASS: PowerShell kit 122/122, Phase 10 kit 120/120, Phase 10.3 kit 127/127, PROPOSED Phase 10.9 kit 30/30 |

Not run: ARM boards (no ARM toolchain here); PowerShell locally (no `pwsh`: Windows CI only); anything on the radio;
anything on air.

## 9. Update route (PROPOSED)

`hardware/sysmgr-p109-kit`, manifest `SYSMGR_P109_MANIFEST.txt`:

| Route | Image | Sectors |
|---|---|---|
| Update, profile A | A + installed codec slot | 111 |
| Update, profile B | B + installed codec slot | 111 |
| Primary rollback | installed Phase 10.3 (`0a261aa4…`) | 111 |
| Secondary recovery | Phase 10 (`4bbc68e9…`) | 110 |

All with `--keep-from 0x7B000`. Rehearsed on upstream's emulated radio: update, interrupted and resumed, rollback,
recovery, return to stock, refusals (no codec slot, stock flash, data above 0x7B000). Backup and rollback procedure:
kit README; acceptance checklist: `docs/hardware-acceptance-p109.md`.

## 10. Hypotheses for the physical failure (none confirmed)

| # | Hypothesis | For | Against / open | Next evidence |
|---|---|---|---|---|
| H-ref | The reference signal is off-center or impaired enough that no AF-mode receiver frames it | −3911 Hz relative; 93.37% CRC; MER 15 dB; fixed slicer 0 bursts | SDR accuracy unknown; radio center unmeasured | `dm32-lab.py reference` READY, then the radio test again |
| H2a | Receive center or AF level on the radio (DAC C, trim) | 29h; AF mode has no compensation | not measured | profile B counters across a Freq trim sweep |
| H-sync | The modem never acquires timing (configuration) | zero ticks | not separated from H-ref: the reference was not READY | `dmrrx.ticks` on a READY reference |

**No root cause is claimed.** If the corrected reference also gives zero bursts, the counters of profile B are the
next evidence; nothing in this phase supports a guess beyond that.

## 11. Next phases

Plans in `docs/roadmap/`: Phase 11 ETSI Tier III completion, 12 Capacity Max Open Mode interoperability, 13 Capacity
Plus offline research, 14 stability and optimization, 15 universal Windows CPS. Capacity Max and Capacity Plus work
is limited to public specifications, authorized synthetic fixtures and offline analysis, in modules separate from
the shared modem and System Manager code.

## 12. GO / NO-GO

| Decision | Verdict | Why |
|---|---|---|
| Consolidated source and patches for review | **GO** | 0011 applied, builds reproducible, host tests pass |
| Next lab session (generator, SDRs, installed 10.3) | **GO, conditional** | only after `dm32-lab.py reference` says READY and an external continuous TX monitor is present |
| Physical installation of profile A or B | **NO-GO** | kit PROPOSED; no review or approval; reference not READY; no TX monitor |
| Claim of Tier III physical acceptance | **NO-GO** | §2 |
| Claim the physical failure is resolved | **NO-GO** | no hardware evidence |
