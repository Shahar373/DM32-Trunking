<!-- SPDX-License-Identifier: MIT -->
<!-- Copyright (c) 2026 The DM32-Trunking Authors -->

# System Manager update kit, Phase 10.3 to Phase 10.9 (PROPOSED)

**Status: PROPOSED. Not approved for a radio.** `SYSMGR_P109_MANIFEST.txt` says `approval-status: PROPOSED`.
While it does, `Install-Dm32P109Image.ps1` and `Restore-Dm32P103Baseline.ps1` refuse before they open a port, and
the write builder in `Dm32SysmgrP109.ps1` throws. `tools/check-repo.sh` fails if the Git manifest stops saying
PROPOSED. Physical installation needs a separate review and approval ([research/29i](../../research/29i_PHASE10_9_INTEGRATED_DIAGNOSTICS.md)).

## What it would install

| Profile | Config | Image SHA-256 | Size | Sectors |
|---|---|---|---|---|
| A, standard | `firmware/configs/rx-only-sysmgr.cfg` | `3d36560d…c243` | 454,392 B | 111 |
| B, diagnostic | `firmware/configs/rx-only-diag.cfg` (A + `CONFIG_DMR_RX_STATS=y`, ARS and LRRP off) | `9267f3fd…b3ea` | 449,620 B | 110 |

Both: firmware `b8e4341c` (overlay patches 0001..0011), RX-only (`check-no-rf.sh` PASS), the same codec slot as the
radio now (`dm32-049`), update window `0xC000..0x7B000` (111 sectors, `--keep-from 0x7B000`: the Phase 10.3
window, not widened). Bootloader, codec slot and data flash (calibration, settings, channels, profiles) are never
written. Profile B adds the debug-link view `dmr_rx` ([docs/diagnostic-protocol.md](../../docs/diagnostic-protocol.md)).

## Ways back

| Route | Image | Script |
|---|---|---|
| Primary rollback | installed Phase 10.3 (`0a261aa4…`, app `7ef684f5`) | `Restore-Dm32P103Baseline.ps1` (refuses while PROPOSED) |
| Secondary recovery | Phase 10 (`4bbc68e9…`, app `4e1d0140`) | the approved Phase 10.3 kit's `Restore-Dm32P10Baseline.ps1` |
| Stock | `app_from_dump.bin` | the install kit |

`tools/dm32-sysmgr-p109-prep.py` rehearses all of them, interrupted and resumed, on upstream's emulated radio.

## Scripts

| Script | Writes | Use now |
|---|---|---|
| `New-Dm32P109Image.ps1 -Profile A\|B` | files in `C:\dm32\fw` only | yes, offline |
| `Test-Dm32P109Ready.ps1 -Profile A\|B` | its log only | yes; says NOT READY while PROPOSED |
| `Install-Dm32P109Image.ps1 -Profile A\|B -Port COMx` | the radio, once approved | no: refuses |
| `Restore-Dm32P103Baseline.ps1 -Profile A\|B -Port COMx` | the radio, once approved | no: refuses |

## Files on the PC (never in Git)

| File | What |
|---|---|
| `rfoundry_dm32_rx-only-sysmgr-p109a.bin` / `p109b.bin` | the profile's application image, from a reviewed package |
| `rfoundry_dm32_rx-only-sysmgr-p103_codec.bin` | the installed Phase 10.3 image (primary rollback) |
| `expected_p103_progmem.bin` | the radio's program flash now, verified on the radio |
| `rfoundry_dm32_rx-only-sysmgr-p10_codec.bin`, `expected_p10_progmem.bin` | Phase 10 (secondary recovery) |
| `app_from_dump.bin`, `backup\read1\progmem.bin` | stock and the verified backup |

Outputs of the preparation hold the owner's codec: never commit, upload or share them.

## Tests

- `tests/tools/test_sysmgr_p109_prep.py`: both profiles, the window, rehearsals a..n, the refusals.
- `tests/windows/Invoke-SysmgrP109Tests.ps1` (Windows CI): preparation of A and B, readiness, and the negative
  controls (no write while PROPOSED; with APPROVED in a temporary tree only, still no write without the approval file).

Acceptance checklist for a later approved installation: [docs/hardware-acceptance-p109.md](../../docs/hardware-acceptance-p109.md).
