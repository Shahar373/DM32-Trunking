# Next steps after the backups (from 2026-12-03)

Where things stand: two full, identical backups exist in `C:\dm32\backup\read1` and `read2` (owner, lab PC). **Do not
read the radio again.** None of the steps below needs the radio except B4, which only reads. None writes to it.
**Nothing from `C:\dm32\backup` or the logs goes into any Git repository**, this one included (the verifier refuses to
write inside a Git tree; `.gitignore` and `make check` block `*.bin`).

## A. Update the kit on the lab PC

```powershell
git -C C:\dm32\DM32-Trunking pull
```
```powershell
cd C:\dm32\DM32-Trunking\hardware\windows-kit
```
```powershell
Set-ExecutionPolicy -Scope Process Bypass
```
```powershell
.\Test-Dm32Tools.ps1
```

The updated verifier (`tools\verify-dm32-backup.py`) requires the NRF-049 codec window, fails on zero or several
calibration pages, never overwrites `cal_page.bin`, and writes `SHA256SUMS.txt` after the extraction.

## B. Verify the backups (Go/No-Go G1)

| # | Do | Pass | If it fails |
|---|---|---|---|
| B1 | `.\Test-Dm32Backup.ps1` | `RESULT: all checks passed`; PASS for: both reads identical, codec window = DM32.NRF.01.049, exactly one calibration page and its header, every `Get-FileHash` line, "cal_page.bin is in SHA256SUMS.txt" | **Codec window**: stop; check the radio's *Versions* screen and send the log. **0 or ≥ 2 calibration pages**: stop; do not choose one; send the candidate lines (addresses, headers, SHA-256) |
| B2 | Note in the lab log: the SHA-256 of each dump and of `cal_page.bin`, and the page's address | written | — |
| B3 | Copy `C:\dm32\backup` (dumps, `cal_page.bin`, `SHA256SUMS.txt`) and `C:\dm32\logs` to two more media, one kept off-site; run `.\Test-Dm32BackupCopy.ps1 -Path <copy>` on each | PASS on every copy | copy again |
| B4 | Confirm in the log that after the reads the radio booted the stock firmware and receives as before (G1.5) | yes | stop; recovery paths in BACKUP_RESTORE_GUIDE.md 6 |

## C. The restore file (Go/No-Go G2)

| # | Do | Pass |
|---|---|---|
| C1 | Download `DM32_NRF_049_20251017.bin` from Baofeng's **official** site into `C:\dm32\stock\` (never the generic `DM32.01.01.049.bin`) | — |
| C2 | `.\Test-Dm32RestorePlan.ps1` | stock file SHA-256 `aff6b4dc…52dd`; the dump's application area equals the file's image (this proves the radio runs exactly that file); `serial_loader.py --dry-run` prints its plan |
| C3 | Run `.\Test-Dm32Backup.ps1` once more, now that the stock file is there | it adds the dump-against-stock check; all PASS |
| C4 | Copy the stock file next to the backups on every medium; add it to the log with its SHA-256 | — |
| C5 | In the log: the update mode was entered with **PTT + SK1** at power-on when the bootloader answered `BFUV32-V2` (G2.4) | written |
| C6 | Read DATA_FLASH_RESTORE_LIMITS.md and sign the acceptance line in the log (G2.5) | signed |

## D. Decisions before any flash (Go/No-Go G3-G4), in writing

| # | Decision | Recommendation |
|---|---|---|
| D1 | The authorised lab site (G0.2) | a licensed lab system or an operator's written agreement; receive only |
| D2 | Codec (G3.4) | first flash **without** a codec (NRF049_CODEC_COMPATIBILITY.md) |
| D3 | Installer route and what to do if it stops half way (G3.5) | to be proposed by the project once D1 is settled; every route is "untested on a radio" upstream except the web installer's measured port |
| D4 | RF monitor and stop criteria (G4.1, G4.2) | an SDR or spectrum analyser on the radio's TX frequencies; stop criteria as in GO_NO_GO.md G4.1, including `diag` showing `flash 852018` |
| D5 | Restore rehearsal on paper (G4.3) | who does each step of C2's plan, and how long it takes |
| D6 | The flash itself | a separate written approval by the owner. Only then does the project prepare the image and the flash procedure |

## E. What to send back to the project

The `RESULT` lines and the PASS/FAIL lines of B1, B3 and C2, and the answers to B4 and C5. **Send no dump, no
`cal_page.bin`, no codeplug content and no serial number.** SHA-256 values may be sent if you want them recorded; they
are not needed.

With B, C and D done, the Go/No-Go table in GO_NO_GO.md can be filled in completely.
