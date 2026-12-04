<!-- SPDX-License-Identifier: MIT -->
<!-- Copyright (c) 2026 The DM32-Trunking Authors -->

# Phase 10.3 update kit: from the installed Phase 10 image to Phase 10.3, and back

**This kit writes the radio's program flash.** It updates a DM-32UV that runs the installed Phase 10 image
(`4bbc68e9…2b05`: firmware `928a40b9`, codec `dm32-049`, program flash `080eaf79…40e6`) to the Phase 10.3 image
(firmware `31278dd3`, bare application `7ef684f5…2ee9`, 451196 bytes) with the **same** codec slot.

- Primary rollback: back to the installed Phase 10 image `4bbc68e9`.
- Secondary recovery: to the Phase 9 image `af98e843` (firmware `4dd4e9d4`).

Status: **NEVER RUN ON A RADIO. Physical flashing is NOT approved.** The 111-sector window and `--keep-from 0x7B000`
are approved for offline development, review and simulation only. The kit ran end to end only under Windows
PowerShell 5.1 in CI, against upstream's emulated radio (FakeRadio), with synthetic files
(`tests/windows/Invoke-SysmgrP103Tests.ps1`).

- Design, boundary analysis and test results: [`research/29c`](../../research/29c_PHASE10_3_UPGRADE_KIT.md).
- Hebrew guide with the exact commands: [`INSTALL_GUIDE_HE.md`](INSTALL_GUIDE_HE.md).
- Acceptance plan after the update: [`docs/hardware-acceptance-p103.md`](../../docs/hardware-acceptance-p103.md).

## What changes on the radio

| Area | Update | Primary rollback (`4bbc68e9`) | Secondary recovery (`af98e843`) |
|---|---|---|---|
| Bootloader 0x0000..0xBFFF | never written | never written | never written |
| Application 0xC000..0x7B000 | rewritten where it differs: 111 sectors | rewritten back: 111 | rewritten: 111 |
| 0x7B000..0xE8000 (empty) | 0xFF in every image; `--keep-from 0x7B000` refuses any write | the same | the same |
| Codec slot 0xE8000..0x100000 | byte-identical (the installed slot); refused by `--keep-from` | the same | the same |
| Data flash: calibration, settings, channels, profiles | never written | never written | never written |

Why 111 sectors: the Phase 10.3 application ends at 0x7A27C, one sector past the Phase 10 window (0x7A000).
The window is 0xC000 + 111 sectors = 0x7B000. The code shifts, so all 111 sectors differ (computed from the real
images; `tests/tools/test_sysmgr_p103_prep.py`). With the Phase 10 window 0x7A000 the update is refused.

The kit checks `expected_p103_progmem.bin` against the radio now, sector by sector (`Test-Dm32P103Files`):
the bootloader and 0x7B000..0x100000 are identical, at most 111 sectors change, and the count equals
`update-sectors-expected` in `SYSMGR_P103_MANIFEST.txt`.

## Files on the owner's PC (`C:\dm32`)

| File | From | In Git? |
|---|---|---|
| `DM32-Trunking\hardware\sysmgr-p103-kit\SYSMGR_P103_MANIFEST.txt` | the owner's Git clone | yes: the only accepted SHA-256 values |
| `fw\rfoundry_dm32_rx-only-sysmgr-p103.bin` | the package zip, or your own `make fw-variants-repro` | no (built, reproducible) |
| `fw\rfoundry_dm32_rx-only-sysmgr-p10_codec.bin`, `fw\expected_p10_progmem.bin` | already there (Phase 10.1 kit): the primary rollback image and the radio now | **never** |
| `fw\rfoundry_dm32_rx-only-sysmgr_codec.bin`, `fw\expected_sysmgr_progmem.bin`, `fw\app_from_dump.bin` | already there (Phase 9): the secondary recovery | **never** |
| `fw\rfoundry_dm32_rx-only-sysmgr-p103_codec.bin`, `fw\expected_p103_progmem.bin`, `fw\PREP-SYSMGR-P103.txt` | `New-Dm32P103Image.ps1` | **never** |
| `profiles\<time>-<label>.json` | `..\sysmgr-update-kit\Export-Dm32Profiles.ps1` | never |
| `logs\FLASH-APPROVAL-P103.txt` | `New-Dm32P103ApprovalFile.ps1` | never |

## Scripts

| Script | Writes the radio? | What |
|---|---|---|
| `Dm32SysmgrP103.ps1` | builds the three write commands | the guard; dot-sources `..\sysmgr-update-kit\Dm32SysmgrUpdate.ps1` |
| `New-Dm32P103Image.ps1` | no | SHA checks, then `dm32-sysmgr-p103-prep.py`: derives the update image from the installed slot; rehearsals a-n |
| `New-Dm32P103ApprovalFile.ps1` | no | the approval from your answers and PASS evidence; `-Check FILE` explains a refused file |
| `Test-Dm32P103Ready.ps1` | no | tool check, every file check, profile export, approval |
| `Install-Dm32P103Image.ps1` | **yes** | the update; typed `WRITE <sha8>` |
| `Test-Dm32P103Progmem.ps1` | no | the whole 1 MB program flash by CRC: `-Against p10`, `p103` or `sysmgr` |
| `Test-Dm32P103Runtime.ps1` | no | runtime check + firmware `git=`: `-Image p103`, `p10` or `sysmgr` |
| `Restore-Dm32P10Baseline.ps1` | **yes** | primary rollback to `4bbc68e9`; typed `ROLLBACK <sha8>`; `-Emergency` |
| `Restore-Dm32P9Recovery.ps1` | **yes** | secondary recovery to `af98e843`; profile compat gate; typed `RECOVER <sha8>`; `-AcceptProfileWarnings`, `-Emergency` |

The profile storage format is unchanged in Phase 10.3 (patch 0006 changes no encode or decode). Profiles saved on
10.3 therefore read the same on Phase 10, so the primary rollback needs a profile export but no compatibility gate.
The secondary recovery to Phase 9 keeps the Phase 9 gate: HAZARD refuses; WARN needs `-AcceptProfileWarnings`.

## Order

1. `.\Test-Dm32P103Progmem.ps1 -Port COMx -Against p10`: the radio holds exactly `080eaf79` (PASS).
2. `..\sysmgr-update-kit\Export-Dm32Profiles.ps1 -Port COMx -Label before-p103`.
3. `.\New-Dm32P103Image.ps1`, offline: `update-sectors: 111 of 111 at most`.
4. Evidence on the installed image (`928a40b9`):
   - a **FULL** `..\windows-kit\Record-Dm32RfTest.ps1` (no `-Quick`): all PASS, both bands;
   - a live `..\windows-kit\Test-Dm32CodecRuntime.ps1 -Port COMx -Expect codec` (PASS).
5. `.\New-Dm32P103ApprovalFile.ps1 …`, then `.\Test-Dm32P103Ready.ps1`: READY.
6. Only with the owner's written flash approval:
   - `.\Install-Dm32P103Image.ps1 -Port COMx`;
   - then radio OFF, `.\Test-Dm32P103Progmem.ps1 -Port COMx -Against p103`.
7. `.\Test-Dm32P103Runtime.ps1 -Port COMx -Image p103 -PttUe`, then the acceptance plan.
8. To go back:
   - export the profiles (`-Label before-rollback`);
   - `.\Restore-Dm32P10Baseline.ps1 -Port COMx`;
   - `.\Test-Dm32P103Progmem.ps1 -Port COMx -Against p10`.
9. If the primary rollback cannot complete: `.\Restore-Dm32P9Recovery.ps1 -Port COMx`, then `-Against sysmgr`.

## Approval file

`C:\dm32\logs\FLASH-APPROVAL-P103.txt` holds one `key: value` per line (ASCII, CRLF). Write it with the helper.

| Key | Value |
|---|---|
| `image-sha256` | the update image (`PREP-SYSMGR-P103.txt`, `p103-codec-image-sha256`) |
| `rollback-image-sha256` | `4bbc68e92c60f8050073ed8d627ea1abee332f2d6d533fb226655876a47d2b05` |
| `approved-by`, `site`, `rf-monitor` | the owner's answers, ASCII |
| `date` | `yyyy-MM-dd`, at most 14 days old |
| `go-no-go` | exactly `all gates GO` (typed by the owner, never filled in) |
| `rf-before` | an all-PASS **FULL** RF log. A QUICK RF REGRESSION log (4 attempts) is refused: it is regression evidence, not acceptance evidence. |
| `runtime-before` | a PASS live runtime log holding `git=928a40b9` (a `-FromLog` replay or another image is refused) |
| `profile-export` | an `Export-Dm32Profiles.ps1` file |

A Phase 10 approval file (`FLASH-APPROVAL-P10.txt`) is not accepted.

## Stop rules

| Event | Do |
|---|---|
| A check before the write fails | Nothing was written. Fix what the `[REFUSED]` line says. |
| `RESULT: NOT WRITTEN` (exit 2) | Stopped before the first sector. With a `--keep-from` refusal the radio does not hold what the update was prepared from: run `-Against p10`, do not retry. |
| `RESULT: INTERRUPTED` (exit 3) | Radio OFF. Do not power on normally. Run the **same** script again, or `Restore-Dm32P10Baseline.ps1 -Port COMx -Emergency`, or `Restore-Dm32P9Recovery.ps1 -Port COMx -Emergency`. All complete from a mixed application area (CI and rehearsals b, c, f, k, l, m). |
| `Test-Dm32P103Progmem.ps1` FAIL after a write | Run the same write again, then check again. |
| Post-update test FAIL | Export the profiles, primary rollback, `-Against p10`. |
| Two failed attempts | Stop. Another cable (FTDI FT232R). Then the secondary recovery. |
