<!-- SPDX-License-Identifier: MIT -->
<!-- Copyright (c) 2026 The DM32-Trunking Authors -->

# Phase 10.3: the corrected firmware upgrade kit (Phase 10 → Phase 10.3)

Phase 10.3 prepares the update of the physical DM-32UV from the installed Phase 10 image to the image with the
Phase 10.2 fix (patch 0006, research/29b).
- No protocol feature is added. No transmission is enabled.
- **Nothing was flashed. No radio and no live system was used.**
- The 111-sector window and `--keep-from 0x7B000` are approved for offline development, review and simulation
  only. **Physical flashing is not approved.**

| Item | Value |
|---|---|
| Installed on the radio (owner's report) | firmware `928a40b9`, codec `dm32-049`, merged image `4bbc68e92c60f8050073ed8d627ea1abee332f2d6d533fb226655876a47d2b05`, program flash `080eaf79d64356dcbfabe069c1f8a3fd07ed7980fb4e6cf52988c3b2c28240e6` |
| Target application | `7ef684f5eaabdcef1feae4ee6510b2266ff12569151add1a6ffc47c90e612ee9`, 451,196 B, firmware `31278dd3` (patches 0001-0006) |
| Primary rollback | the installed Phase 10 image `4bbc68e9` (`fw\rfoundry_dm32_rx-only-sysmgr-p10_codec.bin`) |
| Secondary recovery | the Phase 9 image `af98e843…6b9e` (firmware `4dd4e9d4`) |
| Update window | 0xC000..0x7B000, 111 sectors; `--keep-from 0x7B000` |
| Kit | `hardware/sysmgr-p103-kit` ([README](../hardware/sysmgr-p103-kit/README.md), [Hebrew guide](../hardware/sysmgr-p103-kit/INSTALL_GUIDE_HE.md)) |
| Acceptance plan | [`docs/hardware-acceptance-p103.md`](../docs/hardware-acceptance-p103.md) |

## 1. Hardware baseline (owner's report, not re-measured here)

| Item | Result |
|---|---|
| Full program flash verification on `928a40b9` | PASS |
| Profile preservation | PASS |
| Runtime | PASS: 4 conventional DMR calls, 414 bursts, 1242 voice frames, 0 lost |
| Heap least free / audio stack / least task stack / watchdog gap | 4960 B / 3700 B / 460 B / 295 ms |
| Quick RF regression | 4/4 PASS (regression evidence, not FULL) |
| Full post-upgrade RF validation | **pending**. It is the `rf-before` the approval needs. |
| Physical UI bug | reproduced, then fixed offline (0006) |

## 2. Update boundary (independent check)

The sector counts below were computed from the real bare images (`build/`, reproducible):
- each sector is compared byte for byte, with the area to the codec slot padded with 0xFF;
- `tests/tools/test_sysmgr_p103_prep.py`, `test_real_images_sector_count`.

| Image | Size | Ends at | Sectors | Sectors to |
|---|---|---|---|---|
| Phase 9 `bbcce04a` | 442,532 B | 0x780A4 | 109 | 0x79000 |
| Phase 10 `4e1d0140` | 449,576 B | 0x79C28 | 110 | 0x7A000 |
| Phase 10.3 `7ef684f5` | 451,196 B | 0x7A27C | 111 | 0x7B000 |

| Transition | Sectors changed |
|---|---|
| Phase 10 → 10.3 (update) | **111 of 111**: the code shifts, so every sector differs |
| Phase 10.3 → 10 (primary rollback) | 111 |
| Phase 10.3 → 9 (secondary recovery) | 111 |
| Phase 10 → 9 | 110 |

- The window is 0xC000 + max(sectors) = **0x7B000**: one sector more than the Phase 10.1 kit's 0x7A000.
  - Sector 0x7A000 was empty on Phase 10 and becomes the end of the application.
  - 0x7B000..0xE8000 stays 0xFF: 109 sectors, 446,464 B.
- With the old `--keep-from 0x7A000` the update is refused before the first write (test
  `test_old_window_would_refuse`).
- The manifest pins `keep-from: 0x7B000`, `update-sectors-max: 111` and `update-sectors-expected: 111`.
- Four places check the boundary independently:
  - the prep tool (window = keep-from, diff count = expected);
  - the PowerShell guard (`Get-Dm32P103KeepFrom` refuses another value);
  - `Test-Dm32P103Files`, which compares `expected_p103_progmem.bin` with the radio now, sector by sector, with its
    own code;
  - the stubtool, which refuses at write time.

## 3. Installation safety

| Requirement | How | Tested |
|---|---|---|
| Only 111 application sectors can change | `--keep-from 0x7B000` in every write (update, rollback, recovery), and only the guard builds a write (`check-repo.sh`) | prep tests; CI: every written sector in 0xC000..0x7B000; a radio with data at 0x7B000 gives NOT WRITTEN |
| Bootloader, codec slot | upstream `check_write_range`; the update image takes the slot from the **installed** image; `dm32-codec-check` | CI: 0x0000..0xBFFF and 0xE8000.. identical in every state |
| Calibration, data flash, profiles | no data-flash write in any kit; the export sends CPKV GET only | CI: `q128.bin` byte-identical after all runs |
| Starting state | progmem `-Against p10` must equal `baseline-progmem-sha256` (`080eaf79`); the prep checks `expected_p10_progmem.bin` = bootloader + `4bbc68e9` | CI refusals: tampered expected file, tampered image, manifest edits (0x7A000, 0xE8000, 112) |
| Approval | `FLASH-APPROVAL-P103.txt`: FULL RF only (a QUICK RF log never matches); a live runtime with `git=928a40b9`; `rollback-image-sha256` = `4bbc68e9`; the update image hash from PREP; at most 14 days old; `all gates GO` typed | CI: QUICK, one band, replayed runtime, P9 runtime, garbage, old date and P10 approval file are all refused |
| Typed confirmation | `WRITE`, `ROLLBACK`, `RECOVER` + sha8; a wrong word is refused | CI |

## 4. Profiles

Patch 0006 changes no stored format: t3p encode and decode are unchanged. The profiles also survive the update
itself, since no data flash is written.

| Direction | Gate |
|---|---|
| Update | an export (`before-p103`) is required by the approval |
| Primary rollback to Phase 10 | an export at most 24 hours old (`compat` exit ≤ 2: a readable export). Phase 10 reads 10.3 profiles identically, so a Phase 9 HAZARD does not block it. |
| Secondary recovery to Phase 9 | the Phase 9 gate as in the 10.1 kit: HAZARD refused, WARN needs `-AcceptProfileWarnings` |
| `-Emergency` | skips the export, only for a radio that cannot run its firmware |

Note: a Phase 10.3 draft with RX "Unknown" (from "Set RX unknown") is stored with RX 0. It stays a draft on
Phase 10, and `compat` reports it as a warning for Phase 9.

## 5. Rehearsals (`tools/dm32-sysmgr-p103-prep.py`, Python, synthetic codec)

| # | Rehearsal | Result |
|---|---|---|
| a | update | PASS: progmem = expected_p103 |
| b | update interrupted, then resumed | PASS |
| c | update interrupted, then primary rollback | PASS: = now |
| d | three refusals (a radio without the codec slot, the stock flash, data in the empty sectors above 0x7B000) | PASS: nothing written |
| e | primary rollback | PASS |
| f | primary rollback interrupted, then rerun | PASS |
| g | return to stock (fallback) | PASS |
| h | older codec-image fallback | PASS |
| i | update, rollback, update | PASS |
| j | secondary recovery | PASS: = Phase 9 state |
| k | secondary recovery interrupted, then rerun | PASS |
| l | update interrupted, then secondary recovery | PASS |
| m | rollback interrupted, then secondary recovery | PASS |
| n | from the Phase 9 state, the primary rollback | PASS: = now |

## 6. Tests

| Suite | Result |
|---|---|
| `tests/tools` (`make test-tools`), with the real images in `build/` | 232 PASS locally (real images); CI: 232 OK, 4 skipped (stand-ins, no build) |
| `tests/tools/test_sysmgr_p103_prep.py` | 8 PASS (real images); stand-ins only: PASS, real-image count skipped |
| `tests/tools/test_ps_kit.py` (static checks of all five kits, `test_p103_builders`, `test_no_variable_colon`) | 10 PASS |
| `tools/check-repo.sh` | ok |
| Windows PowerShell 5.1 CI (`windows-ps`, PowerShell 5.1.20348) | PASS at `2a54d3b8` (run 47373934343): kit tests 102, Python on Windows 81, Phase 10 kit 120, **Phase 10.3 kit 127 of 127** |

`Invoke-SysmgrP103Tests.ps1` runs against upstream's FakeRadio with synthetic files:
- refusals and evidence: approval refusals (QUICK RF among them), install refusals;
- the update, interrupted after 45 sectors and resumed;
- the primary rollback, interrupted after 30 and resumed;
- the secondary recovery, interrupted after 50 and resumed;
- recovery from the Phase 9 state;
- an emergency path: the update interrupted at 60, the exports deleted, then an emergency recovery, then an
  emergency rollback interrupted at 40 and rerun.

The first CI run (`79a1612`) failed 12 of 127: two strings in `Restore-Dm32P10Baseline.ps1` wrote `"$pm:"` and
`"$export:"`, a PowerShell parse error, so every primary rollback step failed. They now read `"${pm}:"` and
`"${export}:"`. A new static check, `test_no_variable_colon`, catches this in every kit on Linux.

Two older tests read `build/fw-variants/rx-only-sysmgr`, which now holds 10.3. They are now pinned to the Phase 10
package image. CI was not affected (stand-ins).

The Phase 10.2 report said that 223 `tests/tools` tests passed. That run overlapped the 10.3 rebuild, and in a run
after the rebuild these two tests failed locally. Both are fixed here.

## 7. Package

`tools/make-sysmgr-package.sh --p103` builds `build/install-package/dm32-rx-only-sysmgr-p103-7ef684f5.zip`. It holds:
- the bare image;
- the manifest;
- the layout, no-RF, stack and memory checks;
- the kit and its documents;
- `kit-commit.txt` and `SHA256SUMS.txt`.

It holds no codec and no stock bytes. The owner derives the update image on their own PC (`New-Dm32P103Image.ps1`).

## 8. GO / NO-GO

| Gate | Status |
|---|---|
| Firmware 0006 host regression | VERIFIED (research/29b) |
| Boundary and sector count (111) | VERIFIED offline (real images) |
| Rehearsals a-n | VERIFIED in simulation |
| Windows kit under PowerShell 5.1 | VERIFIED in CI (emulated radio, synthetic files) |
| Kit for offline review | **GO** |
| FULL RF on `928a40b9` | NOT RUN (pending) |
| `FLASH-APPROVAL-P103.txt` and the owner's written flash approval | not given |
| **Physical flash** | **NO-GO** until the FULL RF on `928a40b9` passes, the approval file is READY and the owner approves in writing |
| Fix on the radio, label fit on the radio | IMPLEMENTED_NOT_TESTED |
| Tier III, Capacity Max, Capacity Plus | not verified; Phase 11 (controlled ETSI DMR Tier III lab interoperability) comes after the 10.3 acceptance |
