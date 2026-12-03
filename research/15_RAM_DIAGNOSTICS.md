# 15 — Diagnostics from RAM through the boot ROM, without flashing

**Status: analysis; the read-only probe is IMPLEMENTED_NOT_TESTED on the radio (VERIFIED on synthetic data and through
upstream's real `stubtool.Radio` against a simulated ROM).** Upstream pin `a8941a69`. Written 2026-12-03.

Question: can a temporary diagnostic program run from RAM on the DM-32UV through the HR_C7000 boot ROM, leaving both
flashes untouched? What are the limits?

## 1. What the boot ROM gives (upstream `hardware-dm32.md` §13.3, measured upstream on a DM-32UV)

- After every power-on the ROM sends `02 24 00 03` once, 0.6–2.7 s in. A host answer `02 14 00 03` within about
  48 ms keeps it in its loader; otherwise it starts the firmware from flash. `--slow-cable` repeats the answer every
  30 ms so the window is met even with a CH340 or FTDI latency (the owner's two backups used this, on COM4).
- After that the ROM takes blocks into RAM and starts them (`0x1B`). Nothing in this route touches the program flash:
  the Baofeng bootloader at 0x0000–0xBFFF and the application stay as they are. A power cycle without the host's answer
  boots the installed firmware as before.

This is how both backups were taken. It is the safest diagnostic route the radio has, because the radio's own code
never runs and nothing is written.

## 2. Memory limits

| Region | Size | Notes |
|---|---|---|
| SRAM 0x00010000–0x00057FFF | 288 KB | the ROM loads the stub at `LOAD_ADDR` 0x10000 (`stubtool.py`) |
| Modem SRAM 0x18000000 | 32 KB | modem buffers; not used by the stub |
| Program flash (XIP) 0x03000000 | 1 MB | the firmware runs in place from here |
| The lab image | 435,768 B code (XIP) + 149,912 B RAM | `memory.txt` of the install package |

**The firmware itself cannot run from RAM.** The lab image is 435 KB of code linked to run in place at 0x0300C000,
and needs 147 KB of RAM besides: more than the 288 KB of SRAM in total, and linked to the wrong addresses. A "RAM build"
would need a new linker layout and a much smaller feature set (no display fonts, no codeplug, no DMR stack) — a
different program, not a test of the image we want to install. Not pursued.

## 3. What the universal stub (upstream, closed-source binary v7, 7,784 B) can do read-only

| Op | What | Used by us |
|---|---|---|
| 0x05 | raw SPI transfer on the data flash (any opcode) | yes, filtered to 9F/05/35/15/5A/03 by `ReadOnlyLink` |
| 0x0E | sector write with CRC | **never** (the probe refuses before the stub; the GENERIC profile refuses in the stub) |
| 0x02 / 0x03 | PEEK / POKE a word | POKE never; PEEK not needed |
| 0x04 | CALL an address | **never** |
| 0x0D | CONFIG (board profile) | `configure(None)`: GENERIC, writes refused by the stub |
| read / CRC | program flash and data flash reads, per-sector CRC | backups, `--verify-progmem` |

The watchdog does not interfere: a power-on reset clears its enable bit (`hardware-dm32.md` §3.5) and nothing on the
boot-ROM route arms it (only an installed RadioFoundry does, at 32 s), so a long read is not cut short. The host's
watchdog pokes in `stubtool.py` belong to its soft reset (`reset_chip`, `--boot reset`), which the kits never use.

## 4. A custom RAM program: possible, not recommended

The CALL op and the ROM's own block load would let a host start arbitrary code in SRAM. It would be the only way to
test, before an install, things such as the LCD controller, the keypad matrix, or the RF synthesizer lock (`rf A/B`).
We do not do it:

- it is new, untested code that drives GPIO, the PA bias and the RF chips without the firmware's guards (an RF chip
  wrongly set up in RAM could key the PA: the RX-only guarantee of research/09 would not cover it);
- it would need the C-SKY toolchain and a new linker script (no upstream example for the DM-32), and it cannot be
  tested in simulation;
- everything it would show, the installed lab image shows in `diag` after one install, and route A takes the radio
  back to stock in about a minute.

So: RAM-only diagnostics stop at what the upstream stub does read-only. That is enough for the flash questions
(research/14 §4) and the calibration page.

## 5. The no-write diagnostic set before an install

1. `Probe-Dm32Flash.ps1 -Port COM4 -CalAddr 0xB3000`: JEDEC, protection, SFDP, the firmware's calibration scan on the
   live chip compared with `cal_page.bin`, the firmware areas' state. Expected: `852018`, no protection, one page at
   0xB3000 identical to the backup.
2. `py tools\dm32-cal-decode.py --page C:\dm32\backup\cal_page.bin --addr 0xB3000` (no radio): what the firmware will
   compute from the page; must be PASS with no `[WARN]` overflow.
3. `Test-Dm32InstallReady.ps1 -Port COM4` (no radio): stock/dump/image agree, restore files ready, and the first-boot
   prediction (blank / foreign / ours).
