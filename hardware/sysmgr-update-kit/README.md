<!-- SPDX-License-Identifier: MIT -->
<!-- Copyright (c) 2026 The DM32-Trunking Authors -->

# Phase 10 update kit: from the installed Phase 9 image to Phase 10, and back

**This kit writes the radio's program flash.** It updates a DM-32UV that runs the installed Phase 9 System Manager
image (`af98e843…6b9e`: firmware `4dd4e9d4`, codec `dm32-049`) to the Phase 10 System Manager image with the **same**
codec slot. It also rolls the radio back to `af98e843`, the primary rollback target.

- Design and test results: [`research/29a`](../../research/29a_PHASE10_1_UPGRADE_KIT.md).
- Hebrew step-by-step guide with the exact commands: [`INSTALL_GUIDE_HE.md`](INSTALL_GUIDE_HE.md).
- Acceptance plan after the update: [`docs/hardware-acceptance-p10.md`](../../docs/hardware-acceptance-p10.md).
- Profiles: [`docs/sysmgr-profile-migration.md`](../../docs/sysmgr-profile-migration.md).

Status: **NEVER RUN ON A RADIO.** The kit ran end to end only under Windows PowerShell 5.1 in CI. It ran against
upstream's emulated radio (FakeRadio), with synthetic files (`tests/windows/Invoke-SysmgrUpdateTests.ps1`).

## What changes on the radio

| Area | Update | Rollback to `af98e843` |
|---|---|---|
| Bootloader 0x0000..0xBFFF | never written (stubtool `check_write_range`) | never written |
| Application 0xC000..0x7A000 | rewritten where it differs: 110 sectors | rewritten back |
| 0x7A000..0xE8000 (empty) | 0xFF in both images; `--keep-from 0x7A000` refuses any write | the same |
| Codec slot 0xE8000..0x100000 | byte-identical (the installed slot); `--keep-from 0x7A000` refuses any write | the same |
| Data flash: calibration, settings, channels, profiles | never written | never written |

`--keep-from 0x7A000` (`SYSMGR_UPDATE_MANIFEST.txt`: `keep-from`, `update-sectors-max: 110`) works like this:
- `dm32-stubtool.py` refuses the write, **before the first sector**, if any sector at or above 0x7A000 would change;
- so only the 110 application sectors can change;
- a radio that does not hold the expected empty sectors and codec slot is refused with nothing written.

The kit also checks `expected_p10_progmem.bin` against the radio now, sector by sector (`Test-Dm32P10Files`):
- the bootloader is identical;
- 0x7A000..0x100000 is identical;
- at most 110 sectors change.

## Files on the owner's PC (`C:\dm32`)

| File | From | In Git? |
|---|---|---|
| `DM32-Trunking\hardware\sysmgr-kit\SYSMGR_UPDATE_MANIFEST.txt` | the owner's Git clone | yes: the only accepted SHA-256 values |
| `fw\rfoundry_dm32_rx-only-sysmgr-p10.bin` | the package zip, or your own `make fw-variants-repro` | no (built, reproducible) |
| `fw\rfoundry_dm32_rx-only-sysmgr_codec.bin` | already there (Phase 9): `af98e843`, the rollback image | **never** (holds the codec) |
| `fw\expected_sysmgr_progmem.bin`, `fw\app_from_dump.bin` | already there (Phase 9) | **never** |
| `fw\rfoundry_dm32_rx-only-sysmgr-p10_codec.bin`, `fw\expected_p10_progmem.bin`, `fw\PREP-SYSMGR-P10.txt` | `New-Dm32P10Image.ps1` | **never** |
| `profiles\<time>-<label>.json` | `Export-Dm32Profiles.ps1` | never (your profiles) |
| `logs\FLASH-APPROVAL-P10.txt` | `New-Dm32ApprovalFile.ps1` | never |

## Scripts

| Script | Writes the radio? | What |
|---|---|---|
| `Dm32SysmgrUpdate.ps1` | builds the two write commands | the guard; dot-sources `..\sysmgr-kit\Dm32Sysmgr.ps1` |
| `New-Dm32P10Image.ps1` | no | SHA checks, then `dm32-sysmgr-update-prep.py`: derives the update image from the installed slot; rehearsals a-i |
| `Export-Dm32Profiles.ps1` | no (debug link CPKV GET only) | the profile backup, then its rollback check |
| `New-Dm32ApprovalFile.ps1` | no | writes the approval from your answers and PASS evidence; `-Check FILE` explains a refused file |
| `Test-Dm32P10Ready.ps1` | no | tool check, every file check, profile export, approval |
| `Install-Dm32P10Image.ps1` | **yes** | the update; typed `WRITE <sha8>` |
| `Test-Dm32P10Progmem.ps1` | no | the whole 1 MB program flash by CRC: `-Against p10` or `-Against sysmgr` |
| `Test-Dm32P10Runtime.ps1` | no | `Test-Dm32CodecRuntime.ps1 -Expect codec` + firmware `git=` + heap and stack readings |
| `Restore-Dm32SysmgrBaseline.ps1` | **yes** | the rollback to `af98e843`; profile check; typed `ROLLBACK <sha8>`; `-Emergency` |

Older fallbacks, unchanged:
- `..\sysmgr-kit\Restore-Dm32CodecBaseline.ps1` (to `658c180f`; rehearsal h with `--keep-from 0x7A000` from the
  updated state; the script itself uses `0xE8000` and works from `af98e843`);
- `..\install-kit\Restore-Dm32Stock.ps1` (rehearsal g).

## Order

1. `.\Test-Dm32P10Progmem.ps1 -Port COMx -Against sysmgr`: the radio holds exactly `af98e843` (PASS).
2. `.\Export-Dm32Profiles.ps1 -Port COMx -Label before-p10` (radio ON, Phase 9).
3. `.\New-Dm32P10Image.ps1`, offline.
4. Evidence: `..\windows-kit\Record-Dm32RfTest.ps1` (all PASS, both bands) and
   `..\windows-kit\Test-Dm32CodecRuntime.ps1 -Port COMx -Expect codec` (PASS), on the installed image.
5. `.\New-Dm32ApprovalFile.ps1 …` with those logs and the export, then `.\Test-Dm32P10Ready.ps1`: READY.
6. `.\Install-Dm32P10Image.ps1 -Port COMx`, then radio OFF, `.\Test-Dm32P10Progmem.ps1 -Port COMx -Against p10`.
7. `.\Test-Dm32P10Runtime.ps1 -Port COMx -Image p10 -PttUe`, then the acceptance plan.
8. To go back:
   - `.\Export-Dm32Profiles.ps1 -Port COMx -Label before-rollback`;
   - `.\Restore-Dm32SysmgrBaseline.ps1 -Port COMx`;
   - `.\Test-Dm32P10Progmem.ps1 -Port COMx -Against sysmgr`.

## Approval file

`C:\dm32\logs\FLASH-APPROVAL-P10.txt` has one `key: value` per line, in ASCII with CRLF line ends.
Write it with `New-Dm32ApprovalFile.ps1`, not by hand. The helper:
- takes `image-sha256` from `PREP-SYSMGR-P10.txt`;
- takes `rollback-image-sha256` from the manifest;
- refuses evidence that is missing or not PASS;
- never fills in `go-no-go`: you type `all gates GO`.

| Key | Value |
|---|---|
| `image-sha256` | the update image (`PREP-SYSMGR-P10.txt`, `p10-codec-image-sha256`) |
| `rollback-image-sha256` | `af98e84331065369982bf93d9dc2cf8bb7840b61745340d26c105302a9716b9e` |
| `approved-by`, `site`, `rf-monitor` | the owner's answers, ASCII |
| `date` | `yyyy-MM-dd`, at most 14 days old |
| `go-no-go` | exactly `all gates GO` |
| `rf-before` | an all-PASS FULL `Record-Dm32RfTest.ps1` log, without `-Quick` (all 14 attempts, both bands, positive controls, firmware TX counters 0); a QUICK RF REGRESSION log is refused |
| `runtime-before` | a PASS `Test-Dm32CodecRuntime.ps1 -Port COMx -Expect codec` log, run live on the radio: it must hold the radio's `version` answer `git=4dd4e9d4` (a `-FromLog` re-evaluation, or a run on another image, is refused) |
| `profile-export` | an `Export-Dm32Profiles.ps1` file |

`.\New-Dm32ApprovalFile.ps1 -Check C:\dm32\logs\FLASH-APPROVAL-P10.txt` shows what the installer sees:
- the encoding;
- the line ends;
- lines joined into one;
- missing keys;
- the reason for a refusal.

## Stop rules

| Event | Do |
|---|---|
| A check before the write fails | Nothing was written. Fix what the `[REFUSED]` line says. |
| `RESULT: NOT WRITTEN` (exit 2) | The tool stopped before the first sector. The flash is as it was. With a `--keep-from` refusal, the radio does not hold what the update was prepared from: run `Test-Dm32P10Progmem.ps1 -Against sysmgr`, do not retry. |
| `RESULT: INTERRUPTED` (exit 3) | Radio OFF. Do not power on normally. Run the **same** script again, or `Restore-Dm32SysmgrBaseline.ps1 -Port COMx -Emergency`. Both complete from a mixed application area (CI and rehearsals b, c, f). |
| `Test-Dm32P10Progmem.ps1` FAIL after a write | Run the same write again, then check again. |
| Post-update test FAIL | Export the profiles, roll back, `-Against sysmgr`. |
| Two failed attempts | Stop. Use another cable (FTDI FT232R). Then the older fallbacks above. |
