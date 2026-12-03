# DM-32UV lab kit for Windows

Scripts and checklists to prepare a DM-32UV (stock DM32.NRF.01.049, RF revision unknown) for a lab test of the RX-only
image. **This kit never writes to the radio**: there is no flash, restore or erase script. Every upstream tool is run
through `Dm32Kit.ps1`, which refuses write, erase and firmware-load flags and allows only the debug link's read
commands. The flash itself is a later, separately approved step (GO_NO_GO.md).

Status: written and reviewed, **not yet run**. This project's container has no PowerShell, so the scripts have not been
executed anywhere. Their first run is on the lab PC: run steps 1-2 (no radio) first and report any script error.

## Layout on the lab PC

```
C:\dm32\RadioFoundry     upstream, checked out at a8941a69a2bf0f6846bae4a0739b6e55ff9772f4
C:\dm32\DM32-Trunking    this repository (the kit is hardware\windows-kit)
C:\dm32\stock            DM32_NRF_049_20251017.bin from Baofeng's official site
C:\dm32\backup           read1\, read2\, SHA256SUMS.txt, cal_page.bin   (never in Git)
C:\dm32\logs             one log per script run                        (never in Git)
```

Every script takes `-Root` for another folder. PowerShell may need `Set-ExecutionPolicy -Scope Process Bypass` in the
window you run them from.

## Order

| Step | Script / document | Touches the radio |
|---|---|---|
| 1 | `Find-Dm32Port.ps1`: which COM port is the cable, which chip | no (cable only) |
| 2 | `Test-Dm32Tools.ps1`: Python, pyserial, upstream at the pin, self-tests, stock file SHA-256 | no |
| 3 | `..\BACKUP_RESTORE_GUIDE.md` sections 2a-2c: read-only probes | reads only |
| 4 | `Backup-Dm32.ps1 -Port COMn -Read 1`, power-cycle, `-Read 2` | reads only (stub in RAM) |
| 5 | `Test-Dm32Backup.ps1`: SHA-256 of everything, read 1 = read 2, stock build, calibration page | no |
| 6 | `Test-Dm32RestorePlan.ps1`: stock file, dump against it, `serial_loader --dry-run` | no |
| 7 | GO_NO_GO.md: every gate, with its evidence | — |
| later | LAB_RX_ONLY_TEST_GUIDE.md and `Measure-Dm32Runtime.ps1`: only after an approved flash | reads only |

Background: DATA_FLASH_RESTORE_LIMITS.md (why the 16 MB dump is a record, not a restore image) and
NRF049_CODEC_COMPATIBILITY.md (the codec merge, and why the first flash has none).
