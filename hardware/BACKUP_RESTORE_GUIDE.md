# DM-32UV backup and restore preparation (Windows)

For the project radio: Baofeng DM-32UV, stock `DM32.NRF.01.049`, RF revision UNKNOWN
([DEVICE_PROFILE.md](DEVICE_PROFILE.md)). Facts come from RadioFoundry at the pinned commit `a8941a69`, with the
section or file named.

> **Status on 2026-12-03 (owner, lab PC):** sections 1-3 are **done** on this radio. A CH340 cable (1A86:7523) on COM4
> carried the boot ROM load, stub v7 and two full reads of both flashes at 300000 baud with 0 retries and identical
> SHA-256 (`C:\dm32\backup\read1`, `read2`). **Do not read the radio again.** Sections 4-6 are next, offline, as in
> [windows-kit/NEXT_STEPS.md](windows-kit/NEXT_STEPS.md). The examples below say `COM5`; this radio's cable is `COM4`.
> Nothing in this guide writes to the radio. The restore part is preparation only: no restore is performed.

## 0. What each step does to the radio

| Step | Talks to the radio | Writes radio flash | Runs code on the radio | Owner go-ahead |
|---|---|---|---|---|
| 1 Cable identification | no | no | no | not needed |
| 2a Versions screen | keys only | no | no | not needed (done: `DM32.NRF.01.049`) |
| 2b `serial_loader.py --probe` (bootloader handshake, steps 1-3) | yes | no | no (the Baofeng bootloader answers) | **yes** |
| 2c `stubtool.py --probe` (boot ROM loads the stub into RAM) | yes | no | **yes, in RAM only** | **yes** |
| 3, 4 Backup with `stubtool.py` | yes | no | **yes, in RAM only** | **yes** |
| 5 Verification | no (files only) | no | no | not needed |
| 6 Restore preparation | no | no | no | not needed |

"Reads never write" is upstream's own statement for `stubtool.py` (its header). Only `--write-app` and `--write-test`
write flash. **Never pass either.**

## 1. Prepare the Windows computer and identify the cable

1. Install Python 3.11 or later from python.org (tick "Add python.exe to PATH"). Then:

   ```powershell
   py -m pip install pyserial
   ```

2. Get the pinned upstream tools. Either clone this repository and run `tools/bootstrap.sh` in WSL, or in PowerShell:

   ```powershell
   git clone https://github.com/RadioFoundry/RadioFoundry.git C:\dm32\RadioFoundry
   ```

   ```powershell
   git -C C:\dm32\RadioFoundry checkout a8941a69a2bf0f6846bae4a0739b6e55ff9772f4
   ```

   Serial ports are Windows devices: run the radio tools from **Windows Python**, not inside WSL (WSL2 sees no COM
   ports without usbipd).

3. Plug in the K1 programming cable **without the radio**, then list the ports:

   ```powershell
   py -m serial.tools.list_ports -v
   ```

   | Chip on the cable | USB VID:PID | Windows driver | Upstream notes |
   |---|---|---|---|
   | FTDI FT232R | 0403:6001 | FTDI VCP (Windows Update) | carried a full install and the ROM path, measured 2026-10-26 (`hardware-dm32.md` 13.2, 13.3) |
   | WCH CH340 | 1A86:7523 | WCH CH341SER | reaches the firmware. Some cables fail the boot ROM load (`hardware-dm32.md` 13.3) |
   | Prolific PL2303, SiLabs CP210x | 067B:2303, 10C4:EA60 | vendor driver | `serial_loader.py` accepts them. Not reported on this radio |

   Note the `COMn` name and VID:PID in the lab log. Unplug and replug once, so you know which port belongs to the
   cable.

4. FTDI only: the default USB latency timer on Windows is 16 ms, and the boot ROM answers in a window of about 48 ms
   (`hardware-dm32.md` 13.3). Always add `--slow-cable` (below). Lowering the latency timer to 1 ms is a computer
   setting: Device Manager > Ports > the port > Port Settings > Advanced. It does not touch the radio.

5. Checks that touch nothing:

   ```powershell
   py C:\dm32\RadioFoundry\stub\stubtool.py --self-test
   ```

   ```powershell
   py C:\dm32\RadioFoundry\tools\serial_loader.py --list-ports
   ```

   Both ran on 2026-12-03 in this project's Linux container: `stubtool self-test PASSED`,
   `serial_loader self-test PASSED`. Not yet run on Windows.

## 2. Identify the radio, read-only

**2a. Versions screen (done).** `DM32.NRF.01.049`, verified by the owner.

**2b. Bootloader identity (owner go-ahead).** Radio off, cable in. Hold **PTT + SK1** and switch on: the green LED
lights. Then:

```powershell
py C:\dm32\RadioFoundry\tools\serial_loader.py --probe --port COM5
```

Expected step 3 answer: `BFUV32-V2`. The loader answers steps 1-3 **once per power-on**, then waits for an erase
command until it is switched off (`hardware-dm32.md` 13.2). **Switch the radio off right after the probe.** No other
tool may be run in this session.

**2c. Chip identity (owner go-ahead).** Radio off, cable in:

```powershell
py C:\dm32\RadioFoundry\stub\stubtool.py COM5 --slow-cable --probe
```

Switch the radio on when asked. The boot ROM loads the stub into RAM, and the tool prints the JEDEC IDs of both
flashes and a few registers. Expected program flash: GD `C8 40 14` class. Expected data flash: `C8 40 18` (GD),
`68 40 18` (Boya) or `85 20 18` (Puya) (`hardware-dm32.md` 10, 8.10). Switch off and on afterwards: the radio starts
its own firmware.

**The RF section (A or B) cannot be read this way.** See [RF_REVISION_IDENTIFICATION.md](RF_REVISION_IDENTIFICATION.md).

## 3. Back up the program flash (1 MB) and the data flash (16 MB)

Owner go-ahead needed. Charged battery, radio off, cable in. Do not touch the cable or the battery while it runs.

```powershell
mkdir C:\dm32\backup\read1
```

```powershell
py C:\dm32\RadioFoundry\stub\stubtool.py COM5 --slow-cable --progmem C:\dm32\backup\read1\progmem.bin --q128 C:\dm32\backup\read1\q128.bin
```

- Or run `hardware\windows-kit\Backup-Dm32.ps1 -Port COM5 -Read 1`, which runs exactly this command, refuses any write
  flag, never overwrites a backup, and logs the SHA-256 of each file.
- Switch the radio on when asked. The screen stays blank while it reads. Without `--board` the LED does not blink
  (`stub/USER-GUIDE.md`).
- Upstream's timing: the program flash takes about 1 minute, the data flash a few minutes (`stub/USER-GUIDE.md`).
- Done means three green flashes and a SHA-256 printed for each file. Switch off, then on: the radio starts normally.
- **`--board` is left out on purpose.** Upstream: "`--board` names the radio … so the tool sets up the right pins and
  checks them before it writes anything. Without it a backup still works, but writing is refused"
  (`stub/USER-GUIDE.md:25-26`). (An earlier version of this guide said the opposite; corrected 2026-12-03.) Add
  `--board dm32` only to see the LED show progress.
- Upstream marks the boot-ROM stub route `tested = true` on this board (`boards/dm32/board.toml:87`), but
  `stub/README.md:187-189` and `hardware-dm32.md:1777-1778` say the power-on load of the universal stub "has not yet
  run". Two identical reads (below) are what show that it worked here.

**Second, independent read.** Power-cycle, then run the same command into `C:\dm32\backup\read2\`. Two reads that match
rule out a transfer error. Optional third check without moving data: `--verify-progmem FILE` and `--verify-q128 FILE`
compare the flash with a file by CRC.

## 4. Save the calibration data

The factory calibration exists only in this radio, and no upstream tool writes it back on a DM-32UV.
(`stubtool.py --write-q128` is "for the STM32 radios" only, `stub/stubtool.py:3366`.) Protect it by keeping copies.

| Where | What | Source |
|---|---|---|
| Data flash 0x001000..0x0C8FFF | the stock codeplug's 200 pages of 4 KB. The calibration is the **page whose last byte (+0xFFF) is 2** | `hardware-dm32.md` 10.1, 11.1 |
| Data flash 0x710000, 0x175 bytes | a decoded copy left by an earlier firmware, if any (header `00 40 00 47 FF FF FF FF`) | `hardware-dm32.md` 10.1 |

The page is extracted by the section 5 run (`--cal-out`). The verifier lists every candidate page (address, header,
SHA-256) and extracts only when there is **exactly one**; with none or several it fails and extracts nothing: do not
pick one by hand, send the candidate lines to the project. An existing `cal_page.bin` is compared, never overwritten,
and `--cal-out` and `--sums` are refused inside a Git working tree.

Keep `cal_page.bin` with the full dumps. Optional independent read of the page alone, once its address is known
(0x005000 here as an example):

```powershell
py C:\dm32\RadioFoundry\stub\stubtool.py COM5 --slow-cable --q128 C:\dm32\backup\cal_read.bin --q128-range 0x5000:0x6000
```

## 5. Verify the backups (offline)

`hardware\windows-kit\Test-Dm32Backup.ps1` runs this and then re-checks every `SHA256SUMS.txt` line with
`Get-FileHash`:

```powershell
py tools\verify-dm32-backup.py --progmem C:\dm32\backup\read1\progmem.bin --q128 C:\dm32\backup\read1\q128.bin --second-progmem C:\dm32\backup\read2\progmem.bin --second-q128 C:\dm32\backup\read2\q128.bin --stock C:\dm32\stock\DM32_NRF_049_20251017.bin --expect-build nrf049 --cal-out C:\dm32\backup\cal_page.bin --sums C:\dm32\backup\SHA256SUMS.txt
```

(`--stock` only once the file is on hand.)

| Check | Pass condition |
|---|---|
| Sizes | 1,048,576 and 16,777,216 bytes, neither blank |
| Two reads | identical SHA-256 |
| Stock build | **required**: the codec window matches the `DM32.NRF.01.049` profile (either known window offset; SHA-256 only, no codec bytes printed). NRFB-050 or an unknown window FAILS (`--expect-build any` only reports) |
| Stock file (if given) | header `BFUV32-V2`; the program flash from 0xC000 equals the file minus its 256-byte header |
| Calibration | **exactly one** page with ID 2, header `00 40 00 47 FF FF FF FF`; the 0x710000 copy is reported only |
| SHA256SUMS.txt | written **after** the extraction: both reads of both flashes and `cal_page.bin` |

The tool has 13 unit tests on synthetic files (`make test-tools`). Its first real run is on the owner's backups.

Record the SHA-256 sums in a private lab log. `Get-FileHash -Algorithm SHA256 <file>` gives the same values. Keep three
copies on two kinds of media, one of them off-site, and check each with `Test-Dm32BackupCopy.ps1 -Path <copy>`. **Never commit a dump**: it holds the codec, the codeplug, IDs and
the calibration. `.gitignore` and `tools/check-repo.sh` block `*.bin`.

## 6. Prepare the restore path (nothing is written)

| Item | Action now | Status |
|---|---|---|
| Stock file | download `DM32_NRF_049_20251017.bin` from Baofeng's official site; `Get-FileHash` must give `aff6b4dc09dcce45847173defba26e94157cc628af86826e21e5af227bdc52dd` | to do |
| Wrong file risk | do **not** plan a restore with the generic `DM32.01.01.049.bin` that upstream's manuals name: on an unknown RF section it may leave the receiver dead (`hardware-dm32.md` 8.10) | rule |
| Restore plan check | `py tools\serial_loader.py --stock C:\dm32\stock\DM32_NRF_049_20251017.bin --dry-run`: checks the file's **structure** (header, size, blank start) and prints the plan, touches nothing. It does **not** check the SHA-256 or which build it is (`serial_loader.py:148-180`): the generic 049 file would pass. `windows-kit\Test-Dm32RestorePlan.ps1` adds the SHA-256 check and the comparison with the dump | to do once the file is on hand |
| Program flash restore routes (decided in research/16, gate G3.5) | **primary, route A**: `stubtool.py --board dm32 --write-app` with the backup's own application area, through the boot ROM, each sector read back by CRC (`install-kit\Restore-Dm32Stock.ps1`); **fallback, route B**: `serial_loader.py --stock` through update mode, which upstream calls untested on a radio and which reads nothing back; (3) upstream's web installer **Restore** with a whole program-memory dump (not used by the kits) | documented, not run |
| Recovery if the application does not boot | the boot ROM path (13.3) is independent of the Baofeng bootloader and of the application (used for both backups on this radio). Update mode (PTT + SK1) should still work too, but upstream marks that **unverified** (13.2) | documented |
| Data flash | no restore tool for the DM-32UV (details: `windows-kit/DATA_FLASH_RESTORE_LIMITS.md`). Upstream's installers never write the protected ranges (`board.toml [[flash.protect]]`). The backup is the record | known limit |

The update loader erases the whole application area, codec slot included, before it writes (`hardware-dm32.md` 13.2).
A route-B restore therefore always writes the full stock image. Route A rewrites only the sectors that differ from the
backup, and checks each by read-back.
