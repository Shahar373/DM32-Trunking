<!-- SPDX-License-Identifier: MIT -->
<!-- Copyright (c) 2026 The DM32-Trunking Authors -->

# Phase 10.1: Windows upgrade kit and hardware readiness

Phase 10.1 prepares the update of the physical DM-32UV from the installed Phase 9 image to Phase 10. It adds no
protocol feature and enables no transmission. **Nothing was flashed. No radio and no live system was used.**

| Item | Value |
|---|---|
| Baseline on the radio (primary rollback target) | Phase 9 System Manager + codec, firmware `4dd4e9d4`, codec `dm32-049`, image `af98e84331065369982bf93d9dc2cf8bb7840b61745340d26c105302a9716b9e` |
| Phase 10 application (supersedes `d88f8bd5…e020` of research/29) | `4e1d0140dfb544cfe1e6bc9f5137fc26673726567447d9b5e7f195969b9f0765`, 449,576 B, firmware `928a40b9` (overlay patches 0001-0005) |
| Update window | 0xC000..0x7A000, 110 sectors; `--keep-from 0x7A000` |
| Kit | `hardware/sysmgr-update-kit` ([README](../hardware/sysmgr-update-kit/README.md), [Hebrew guide](../hardware/sysmgr-update-kit/INSTALL_GUIDE_HE.md)) |
| Profiles | [`docs/sysmgr-profile-migration.md`](../docs/sysmgr-profile-migration.md) |
| Acceptance plan | [`docs/hardware-acceptance-p10.md`](../docs/hardware-acceptance-p10.md) |

## 1. Installation safety

| Requirement | How it is enforced | Tested |
|---|---|---|
| Only the 110 application sectors can change | `dm32-stubtool.py --keep-from 0x7A000` refuses before the first sector write if any sector at or above 0x7A000 would change. The manifest pins `keep-from: 0x7A000` and `update-sectors-max: 110`; `dm32-sysmgr-update-prep.py` refuses another window. The kit (`Test-Dm32P10Files`) also compares `expected_p10_progmem.bin` with the radio now, sector by sector. | prep tests; Windows CI: every sector the fake radio wrote is in 0xC000..0x7A000; a radio with data at 0x7A000 is refused with nothing written |
| Codec slot byte-identical | the update image takes the slot from the **installed** image (no stock file); `dm32-codec-check`; `--keep-from` covers 0xE8000.. | prep tests; CI: 0xE8000..0x100000 identical after update, rollback, interrupted runs |
| Bootloader unchanged | upstream `check_write_range` (never below 0xC000); kit check | CI: 0x0000..0xBFFF identical in every state |
| Data flash and calibration untouched | the kit has no write to the data flash; `check-repo.sh` rejects write flags in the kit outside the guard and CPKV set/remove anywhere; the export tool can send only CPKV GET | CI: the fake radio's `q128.bin` (data flash) is byte-identical after all runs |
| Interrupted update | the same `Install-Dm32P10Image.ps1` again, or `Restore-Dm32SysmgrBaseline.ps1 -Emergency` | rehearsals b, c, f; CI: interrupted after 45 sectors, resumed; interrupted after 60, emergency rollback |
| Phase 9 rollback | `Restore-Dm32SysmgrBaseline.ps1` writes `af98e843` with `--keep-from 0x7A000` | rehearsals e, f, i; CI: whole program flash = `expected_sysmgr_progmem.bin`, interrupted rollback resumed |

## 2. Profile compatibility (Phase 10 → Phase 9)

Phase 9 reads class-0 channel entries in key order and ignores sites. Before 0005, a channel of a **disabled** site
was stored as class 0, so a rollback would have made Phase 9 hunt it: the hazard the request names.

Patch 0005 (`firmware/patches/rx-only-sysmgr/0005-…`) parks those channels as class `0x80`:
- that class belongs to the Tier III system type, and no loader reads it;
- enabling the site writes them back as class 0, at the same keys;
- parked entries whose site is gone are dropped on the next save.

`tools/dm32-t3-profile.py` packs the same bytes (`check_records.py --roundtrip`). Its new `compat` command reads an
export and reports what Phase 9 would load:

| Exit | Result | Found |
|---|---|---|
| 0 | SAFE | nothing differs |
| 1 | SAFE WITH WARNINGS | drafts, parked channels, sites, unknown entry classes, orphan entries |
| 2 | HAZARD | a disabled site's channel stored as class 0 (only a PC tool can write one now) |

`Restore-Dm32SysmgrBaseline.ps1` needs an export at most 24 hours old, refuses a HAZARD, and needs
`-AcceptProfileWarnings` for warnings. `-Emergency` skips the check only for a radio that cannot run Phase 10.

Tests:
- `t3mgrTest`: 7 "Rollback:" flows;
- `tests/tools/test_t3_profile.py`: compat on drafts, parked, legacy hazard, unknown classes, orphans;
- `tests/tools/test_t3_export.py`: 4 tests (GET only, never a system key, never overwrites);
- Windows CI: the export of a warn profile set, the HAZARD refusal, the re-save that parks, then the rollback.

Limits that stay (documented in the migration page and the Hebrew guide):
- Phase 9 shows coerced values for a draft's unknown fields: do not edit drafts there.
- A Phase 9 save of a profile with sites drops its sites.
- Restoring a profile is manual (`readback`, then the on-radio editor): writing records over the debug link is a
  write and is not part of this phase.

## 3. The approval helper

The Phase 9 approval file was typed in Notepad. Lines were joined, and the encoding was wrong, and the installer
refused it. `New-Dm32ApprovalFile.ps1` writes one `key: value` per line, ASCII, CRLF:
- it takes both SHA-256 values from `PREP-SYSMGR-P10.txt` and the manifest;
- it refuses an RF or runtime log that is missing or not PASS, and an export that is not one;
- it never writes `go-no-go` itself: the owner passes `-GoNoGo 'all gates GO'`;
- `-Check FILE` names the encoding, the line ends, joined lines, missing keys and the refusal.

It never makes evidence: every value comes from the owner's answers or from logs the kit wrote.

## 4. Windows CI (`windows-ps` job, Windows PowerShell 5.1)

`tests/windows/Invoke-SysmgrUpdateTests.ps1` builds a synthetic `C:\dm32` tree under `%TEMP%`
(`make_update_world.py`):
- random stand-in images and codec in the NRF-049 layout;
- the fake radio: upstream's FakeRadio with its flash kept in files (`tests/windows/fake/dm32-stubtool.py`);
- the typed confirmations come from a replaced `Read-Host` in a child PowerShell.

The RF and runtime evidence are logs the real `windows-kit` scripts write from the repository's fixtures, inside the
temporary tree only.

Paths covered:
- parse and ASCII checks of every kit script;
- prep: a wrong hash and a missing file refused; success with rehearsals a-i;
- approval: missing evidence, non-PASS logs, wrong `go-no-go`, Notepad-style UTF-16 and joined lines, `-Check`;
- readiness: READY; NOT READY on a malformed approval;
- install: wrong confirmation, malformed approval, data above 0x7A000 (refused, nothing written), success;
- interrupted update and resume; the 110-sector limit on the written-sector log;
- program flash checks against p10 and sysmgr, including a FAIL on the mixed flash;
- runtime: p10 PASS with heap and stack readings; the wrong firmware and an image without the codec FAIL;
- rollback: refused without an export, refused on a HAZARD, refused on warnings without `-AcceptProfileWarnings`,
  success, interrupted and resumed;
- emergency rollback from a mixed flash.

Results: see §6. The heap and stack values the CI runtime checks print (heap least free 4960 B, least free stack
460 B) come from the repository's Phase 9 fixture captures, not from a Phase 10 radio: they show the parsing and the
thresholds, not Phase 10's real use.

Three fixes came out of the CI runs:
- a test helper named `Py` called itself instead of `py` (PowerShell names are case-insensitive);
- a child script's refusal on stderr stopped the test under `$ErrorActionPreference = 'Stop'`;
- the `py` launcher ran the script's shebang Python, which had no pyserial: the fake stubtool now brings a stand-in
  `serial` module (it never opens a port).

The last run also showed the kit refusing an update whose approval names a deleted profile export, as designed.

## 5. What a radio still has to show

[`docs/hardware-acceptance-p10.md`](../docs/hardware-acceptance-p10.md), checks A-M:
- firmware and codec;
- program flash;
- FM and DMR receive;
- AMBE audio;
- external RF;
- explicit channel table;
- persistence;
- unknown fields and drafts;
- multisite;
- heap and stack;
- TX stays off;
- rollback readiness.

All NOT RUN.

## 6. Results

| Check | Result |
|---|---|
| `make test-tools` (host) | PASS |
| `make test-sysmgr` (`t3mgrTest`, Rollback flows included) | PASS |
| `tools/check-repo.sh` | ok |
| CI `host` job | PASS |
| CI `windows-ps` job, Windows PowerShell 5.1.20348.5773 (run 47329064461, commit `8e1d80a`) | **PASS**: `Invoke-PsKitTests.ps1` 78 of 78; unit tests 68 of 68; `Invoke-SysmgrUpdateTests.ps1` **91 of 91** |
| Pre-flight review (commit `d71e589`, run 47332043097) | **PASS**: `Invoke-SysmgrUpdateTests.ps1` **120 of 120**; kit 78 of 78; unit 68 of 68; host PASS |
| `make-sysmgr-package.sh --update` | `dm32-rx-only-sysmgr-p10-4e1d0140.zip`: image, manifest, layout, no-RF, stack, the kit and its documents, `kit-commit.txt`, `SHA256SUMS.txt` over every file |
| On a radio | **NOT RUN** |

Memory of `4e1d0140` (linker map, `stack-check.txt`): FLASH 449,576 B (49.89 %), RAM 152,752 B (72.24 %), MODEM_BSS
6 KB; 451,544 B (110 sectors) free below the codec slot. Static stack free: start 324, radio 680, ui 276, audio
1616 B: unchanged from research/29.

## 7. Status

| Item | Status |
|---|---|
| Patch 0005 (parking) | IMPLEMENTED_NOT_TESTED on a radio; host flows PASS |
| Profile export and `compat` | IMPLEMENTED_NOT_TESTED on a radio; host and CI PASS |
| Windows update kit | IMPLEMENTED_NOT_TESTED on a radio; Windows CI against the emulated radio |
| Approval helper | IMPLEMENTED_NOT_TESTED with real evidence (none exists yet) |
| Tool check (`Test-Dm32Tools.ps1`) in CI | skipped (`-SkipToolCheck`): it needs the lab PC's toolchain |
| Tier III interoperability | **NOT VERIFIED**; Capacity Max and Capacity Plus never claimed |

## 8. Pre-flight review (after `5755176`)

An independent review of the kit, patch 0005, the manifests, the package and CI found one gate bug, now fixed:
- **runtime-before evidence.** The approval accepted any PASS log of `Test-Dm32CodecRuntime.ps1`: a `-FromLog`
  re-evaluation of a capture, or a run on another image. CI's own evidence was the lab fixture (`git=a8941a69`).
  `Test-Dm32InstalledRuntimeLog` now requires the radio's own `version` answer in the log, `git=4dd4e9d4`
  (`baseline-firmware-git`). The helper and the installer share it.

Tests added (Windows CI, 91 → 120):
- the live (`-Port`) paths of the run-time checks, through a fake `rfoundry_debug.py` that answers from a capture;
- approval refusals: re-evaluated or other-image runtime logs, a non-export, future and malformed dates, NO-GO, a
  wrong rollback image, missing evidence files, an empty name; LF and UTF-8 BOM files are read as the installer
  reads them;
- install refusals: an update image changed after the prep, another `keep-from`, no PREP file, a bad port name;
- rollback refusals: a file that is not an export (no verdict), a changed rollback image even with `-Emergency`.

Documents corrected:
- the Hebrew guide and the acceptance plan compared profiles with `--system 0`, which is refused when slot 0 holds no
  profile: they now compare the exports' `records-sha256` (all systems) and use `--system N` as the export lists it;
- the acceptance plan now stops at once on a FAIL of A, B, E, H or L, or a crash record (L, transmit, was missing).

Checked and unchanged: the image `4e1d0140…` against the build and the manifest; patch hashes; the upstream pin
`a8941a69`; `--keep-from 0x7A000` sees the whole sector list in one call (upstream `write_image`); no boot ROM flag
write on the DM-32 (no `rom_entry`); the parked class read in key order and settled; RAM and stacks as §6.

