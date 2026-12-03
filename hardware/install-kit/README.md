# DM-32UV install kit (Windows PowerShell 5.1): lab RX-only image

**This kit WRITES the radio's program flash.** It is kept apart from the read-only lab kit (`..\windows-kit`), whose
paths, logs and guard it reuses. Nothing here has been run on a radio, and this project's container has no PowerShell:
the scripts are checked by review, by `tools/check-repo.sh` (no write outside the guard; ASCII only) and through the
Python tools they call, which have unit tests (`make test-tools`). Report any script error before going on.

| Item | Value |
|---|---|
| Image | `rfoundry_dm32_rx-only-lab.bin`, 435,768 B, raw (not BFUV32-V2), linked at 0x0300C000 |
| SHA-256 | `d66e63a6e986a276be690c563fe36a6a960fb95d634a0bc7d090fa87fb3c868f` ([MANIFEST.txt](MANIFEST.txt): the only copy the scripts trust) |
| Built from | upstream RadioFoundry `a8941a69` unmodified + the RX-only patch (research/09), csky-elf-gcc 14.2.0, reproducible |
| Codec | none: DMR voice is silent, receive and trunking need none |
| Transmit | impossible by construction (research/09; `check-no-rf` PASS; `test-rxonly` 12 attempts, 0 sent) |
| Install route | A: boot ROM + upstream stub, `--write-app` through `tools/dm32-stubtool.py`, sector CRC read-back (research/16, 17) |
| Restore | A: the backup's own application area; fallback B: the official stock file through update mode |

## Files

| Script | Writes the radio | What |
|---|---|---|
| `..\windows-kit\Probe-Dm32Flash.ps1 -Port COM4 -CalAddr 0xB3000` | no | data flash ID, protection bits, SFDP timings, the firmware's calibration scan on the live chip (research/14) |
| `Test-Dm32InstallReady.ps1 -Port COM4` | no (no radio needed) | tools, backup copy, image SHA, stock/dump/image agreement, restore files, dry run, approval |
| `Install-Dm32LabImage.ps1 -Port COM4` | **yes** | the install (route A) |
| `Test-Dm32Progmem.ps1 -Port COM4 -Against installed\|backup` | no | 1 MB program flash compared by CRC with the expected file |
| `Restore-Dm32Stock.ps1 -Port COM4 [-Fallback]` | **yes** | back to stock: route A, or route B with `-Fallback` |
| `Dm32Install.ps1` | — | the guard: the only place a write command is built (three fixed argument lists) |
| `..\..\tools\dm32-stubtool.py` | (called) | the board-aware front end to upstream's `stubtool.py` both route-A writes run through (research/17); exit 2 = nothing written, 3 = write interrupted |

Refused in every command: `--force`, `--replace-stage`, `--boot*`, `--attach`, `--rfoundry-enter`, `--write-test`,
`--write-q128`, `--yes`, `--stub`, `--load-base`, `--legacy-stub`.

## Getting the image

Either the zip `dm32-rx-only-lab-d66e63a6.zip` (from this project's CI firmware job artifact, or handed over), or a
build: `make bootstrap && tools/bootstrap.sh --firmware && make fw-variants-repro && make install-package` on Linux.
Then on the lab PC:

```powershell
cd C:\dm32\DM32-Trunking; git pull
Expand-Archive .\dm32-rx-only-lab-d66e63a6.zip -DestinationPath C:\dm32\pkg
New-Item -ItemType Directory -Force C:\dm32\fw | Out-Null
Copy-Item C:\dm32\pkg\dm32-rx-only-lab-d66e63a6\rfoundry_dm32_rx-only-lab.bin C:\dm32\fw\
(Get-FileHash C:\dm32\fw\rfoundry_dm32_rx-only-lab.bin -Algorithm SHA256).Hash
Select-String image-sha256 C:\dm32\DM32-Trunking\hardware\install-kit\MANIFEST.txt
```

The two must be equal. The zip's own `SHA256SUMS.txt` is a convenience; the scripts compare with the Git copy.

## Order

1. Stage 0 of [../FIRST_HARDWARE_EXPERIMENT.md](../FIRST_HARDWARE_EXPERIMENT.md): the probe, the calibration decode,
   `Test-Dm32InstallReady.ps1` (NOT READY only for the approval is expected at this point), the paper rehearsal.
2. Every gate of [../windows-kit/GO_NO_GO.md](../windows-kit/GO_NO_GO.md) Go, recorded in the lab log.
3. The approval file (below); `Test-Dm32InstallReady.ps1` again: READY.
4. At the authorised site, RF monitor running: `Install-Dm32LabImage.ps1`, then radio off,
   `Test-Dm32Progmem.ps1 -Against installed`.
5. Stage 2 onward of the experiment.

## Approval file

`C:\dm32\logs\FLASH-APPROVAL.txt`, written by the owner, never in Git. Every line is required; the date may be at most
14 days old; `go-no-go` must read exactly `all gates GO`.

```
image-sha256: d66e63a6e986a276be690c563fe36a6a960fb95d634a0bc7d090fa87fb3c868f
approved-by: <name of the radio's owner>
date: 2026-12-10
site: <the authorised lab site>
rf-monitor: <instrument and the frequencies it watches>
go-no-go: all gates GO
```

## Stop rules

Every write ends in one of three lines, and the rules differ:

| Line | Meaning | Do |
|---|---|---|
| `Written and verified by CRC` | done | radio off, `Test-Dm32Progmem.ps1` |
| `[STOPPED BEFORE WRITING]` (exit 2) | refused or failed before the first sector write: the program flash is as it was | power-cycle (it boots what it had); read the refusal; send it to the project; no retry with other flags |
| `[WRITE INTERRUPTED]` (exit 3) | sector writes began and did not finish | as below: radio off, rerun the same script |

The first attempt on 2026-12-03 ended in the first kind (upstream's first-stage refusal, research/17): nothing was
written.

- **Refused before writing** (board check, flash ID, size, unconfirmed CONFIG, a missing file): nothing was written.
  Investigate. Never add `--force`.
- **The boot ROM load fails** (no greeting answered, stub not loaded): nothing was written; the radio boots as before.
  Retry once; then another cable (FTDI FT232R). Do not switch to route B for this.
- **The write stops** ("reads back wrong after 3 writes", no clean reply, cable or power cut, a final CRC difference):
  do not power the radio on normally and do not enter update mode. Radio off, then run the **same script** again: it
  skips the sectors already right. After two more failures: stop, another cable, then `Restore-Dm32Stock.ps1`.
- **`Test-Dm32Progmem.ps1 -Against installed` differs**: do not power on normally; install again or restore.
- **After the first power-on, any stop of the experiment** (no boot, reset loop, `cal none`, a flash ID other than
  `852018`, `rf -`, **any emission**): radio off, `Restore-Dm32Stock.ps1`.
- **Route B fails** at the erase or later: the application area is erased. Recover with route A
  (`Restore-Dm32Stock.ps1` without `-Fallback`). Do not loop route B.
- Never use `--boot reset` (upstream: the host link stays dead on the DM-32); always switch off with the knob.

## Restore

- Route A (primary): `Restore-Dm32Stock.ps1 -Port COM4`, then radio off, `Test-Dm32Progmem.ps1 -Against backup`:
  identical to the backup over the whole 1 MB.
- Route B (fallback): `Restore-Dm32Stock.ps1 -Port COM4 -Fallback` with the radio in update mode (off; hold PTT + SK1;
  on; release). Then the same comparison; only sector 0xE1000 may differ (research/16, finding 10).
- Neither route writes the data flash: [../windows-kit/DATA_FLASH_RESTORE_LIMITS.md](../windows-kit/DATA_FLASH_RESTORE_LIMITS.md).
