# DM-32UV install kit (Windows PowerShell 5.1): lab RX-only image, and the codec on top of it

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
| `Test-Dm32CodecReady.ps1` | no (no radio needed) | codec image SHA, `dm32-codec-check`, the whole-flash expected files, rehearsals a-f, codec approval (research/23) |
| `Install-Dm32CodecImage.ps1 -Port COM4` | **yes** | the codec image over the installed lab image; `--keep-below 0x77000`: application sectors never written |
| `Restore-Dm32RxOnly.ps1 -Port COM4` | **yes** | back to the lab image without codec (`rx-only-recovery.bin`); typed RECOVER, no approval |
| `Test-Dm32Progmem.ps1 -Against codec\|recovery` | no | the same comparison after those two |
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

## The codec image (research/23)

**A separate write, with its own approval.** The lab approval does not cover it. Inputs, outside Git:
`C:\dm32\fw\rfoundry_dm32_rx-only-lab_codec.bin` (996,868 B, SHA-256 in [CODEC_MANIFEST.txt](CODEC_MANIFEST.txt)),
made on the owner's PC from their own stock file; the lab files of `Test-Dm32InstallReady.ps1` (`C:\dm32\prep`).

Route: the whole merged image through `write_image` (only differing sectors are written), with `--keep-below 0x77000`:
if any sector below 0x77000 (the application) would change, the front end refuses before the first write (exit 2).
Over the installed lab image the write is 0x77000..0x100000: the stock leftovers become 0xFF and the slot is written.
Interrupted: the application is intact, the slot fails its CRC, the radio starts without codec; rerun the same script.

`C:\dm32\logs\FLASH-APPROVAL-CODEC.txt`, every line required, date at most 14 days old:

```
image-sha256: 658c180f9d202866fa79b770952d4b52bcbe8c7f783f5b7d6589fb5dd43377b1
approved-by: <name of the radio's owner>
date: <yyyy-MM-dd>
site: <the authorised lab site>
rf-monitor: <instrument and the frequencies it watches>
go-no-go: all gates GO
codec-source: own stock file DM32_NRF_049_20251017.bin, merged on <date>
rf-before: C:\dm32\logs\<the Record-Dm32RfTest log>
runtime-before: C:\dm32\logs\<the Test-Dm32CodecRuntime -Expect none log>
```

`rf-before` must be a log of the current `Record-Dm32RfTest.ps1` with `RESULT: all 14 attempts PASS against an instrument
(VHF and UHF; ...; firmware TX counters 0)` (an older one-band log is refused); `runtime-before` a log with
`RESULT: all checks PASS (-Expect none, codec=absent; ...` (research/23 §7). Stop rules: as above; after the codec
install, any failure of research/23 §6 → radio off, `Restore-Dm32RxOnly.ps1`, `Test-Dm32Progmem.ps1 -Against recovery`
(or `Restore-Dm32Stock.ps1` and `-Against backup`).
