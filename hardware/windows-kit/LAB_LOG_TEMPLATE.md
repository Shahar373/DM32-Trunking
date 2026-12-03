# Lab log template (copy it OUT of the repository, then fill it in)

Keep the filled-in log with the backups (`C:\dm32\logs` and every backup copy), **never in Git**: it will hold hashes
of personal data, the radio's serial number and the site. This file stays blank.

## Session

| Field | Value |
|---|---|
| Date, time, place | |
| People present | |
| Authorisation (G0.1, G0.2): document and date | |
| Radio: model, serial number (log only), *Versions* screen | |
| Cable: chip, VID:PID, COM port | |
| Lab PC: Windows, Python, pyserial, upstream commit | |

## Backups (G1)

| Field | Value |
|---|---|
| read1 / read2: date, command, baud, retries | |
| SHA-256 `read1\progmem.bin` = `read2\progmem.bin` | |
| SHA-256 `read1\q128.bin` = `read2\q128.bin` | |
| Codec window result (expected: DM32.NRF.01.049) | |
| Calibration page: address, header, SHA-256 of `cal_page.bin` | |
| Radio booted stock after the reads, receives normally (G1.5) | yes / no |
| Copies: medium, place, `Test-Dm32BackupCopy.ps1` result, date | 1. 2. 3. |

## Restore preparation (G2)

| Field | Value |
|---|---|
| Stock file name, source URL, download date, SHA-256 | |
| Dump application area equals the stock image | PASS / FAIL |
| `serial_loader.py --stock … --dry-run` result | |
| Update mode entered with PTT + SK1; bootloader answered `BFUV32-V2` (G2.4) | |
| Data flash restore limit read and accepted (G2.5): name, signature, date | |

## Decisions (G3, G4)

| Decision | Choice | By, date |
|---|---|---|
| Codec for the first flash | | |
| Installer route, and what to do if it stops half way | | |
| RF monitor (instrument, frequencies) | | |
| Stop criteria | | |
| Flash approved (G0.1, second approval) | | |
