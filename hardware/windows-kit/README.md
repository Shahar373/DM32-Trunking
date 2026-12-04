# DM-32UV lab kit for Windows

Scripts and checklists to prepare a DM-32UV (stock DM32.NRF.01.049, RF revision unknown) for a lab test of the RX-only
image. **This kit never writes to the radio**: there is no flash, restore or erase script. Every upstream tool is run
through `Dm32Kit.ps1`, which refuses write, erase and firmware-load flags and allows only the debug link's read
commands. The flash itself is a later, separately approved step (GO_NO_GO.md).

Status on 2026-12-03, phase 4 (owner, lab PC; logs private): steps 1-6 are **done** and passed. Next: the no-write
stage 0 (`Probe-Dm32Flash.ps1`, then the install kit's readiness check), [NEXT_STEPS.md](NEXT_STEPS.md). The install
itself is a separate kit, [../install-kit](../install-kit/README.md), which writes.

Python 3.14, pyserial 3.5 on PowerShell 5.1, upstream at the pin; CH340 1A86:7523 on COM4; boot ROM, stub v7 and two
full reads at 300000 baud with 0 retries and identical SHA-256. **Do not repeat step 4.** This project's container has no PowerShell, so the scripts themselves were checked by review only; the verifier they
call (`tools/verify-dm32-backup.py`) has unit tests (`make test-tools`). Report any script error.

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
| 5 | `Test-Dm32Backup.ps1`: read 1 = read 2, codec window must be NRF-049, exactly one calibration page, `cal_page.bin` extracted and listed in `SHA256SUMS.txt`, every line re-checked | no |
| 5b | `Test-Dm32BackupCopy.ps1 -Path <copy>`: on each copy of the backup folder | no |
| 6 | `Test-Dm32RestorePlan.ps1`: stock file, dump against it, `serial_loader --dry-run` | no |
| 7 | GO_NO_GO.md: every gate, with its evidence, in a lab log made from LAB_LOG_TEMPLATE.md (kept outside Git) | — |
| 8 | `Probe-Dm32Flash.ps1 -Port COMn -CalAddr 0xB3000`: data flash ID, protection bits, SFDP timings, the firmware's own calibration scan on the live chip (research/14) | reads only (stub in RAM) |
| later | LAB_RX_ONLY_TEST_GUIDE.md and `Measure-Dm32Runtime.ps1`: only after an approved flash (research/19) | reads only |
| later | `Record-Dm32RfTest.ps1 -Port COMn`: the external RF measurement (..\RF_MONITOR_PLAN.md), VHF and UHF each with its own baselines and positive control, 14 attempts (FULL, the default and the only approval evidence), then `diag`; verdict `tools/dm32-rf-verdict.py`, fail closed; `-FromCsv -FromLog` re-judges. `-Quick`: the QUICK RF REGRESSION, the same set-up with 4 attempts (VHF/UHF FM and DMR PTT), a limited routine check that no approval accepts (RF_MONITOR_PLAN.md 3a; Hebrew: `RF_QUICK_REGRESSION_HE.md`) | reads only (`diag`); the attempts are pressed by hand |
| later | `Watch-Dm32Tier3.ps1 -Port COMn`: the Tier III engine's states, grants, errors and transmit indicators (`tools/dm32-t3-watch.py`, `view` only; ..\TIER3_LAB_PLAN.md). Exit 4 = TX alarm | reads only |
| later | `Test-Dm32CodecRuntime.ps1 -Port COMn -Expect none\|codec [-PttUe]`: codec (`absent` without, `dm32-049` with), `dmr.codec`, every TX indicator, stacks, heap, watchdog gap, crash, UART `uo`/`ue`; fail closed (`tools/dm32-codec-runtime.py`); `-FromLog` re-judges a saved run (research/23 §6-7) | reads only |

Background: DATA_FLASH_RESTORE_LIMITS.md (why the 16 MB dump is a record, not a restore image) and
NRF049_CODEC_COMPATIBILITY.md (the codec merge, and why the first flash has none).
