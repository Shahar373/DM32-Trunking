# Device profile: the project's DM-32UV

The one radio this project targets. Every row says how it is known. **Verified** means it was read off the radio
itself. **Expected** means it is assumed from the model, the firmware build or upstream's documentation, and has not
been checked on this radio.

Last updated: 2026-12-03.

## 1. Identity

| Item | Value | Status | Source |
|---|---|---|---|
| Model | Baofeng DM-32UV | Verified | the radio |
| Stock firmware | `DM32.NRF.01.049` | **Verified** on the radio's *Versions* screen | the owner, 2026-12-03 |
| RadioFoundry board | `dm32` | Expected | upstream `boards/dm32` covers every DM-32UV |
| SoC | Hongruan HR_C7000 (Dahua DH4570), C-SKY CK803S core | Expected | upstream `docs/spec/hardware-dm32.md` 1 |
| RF transceiver | FD6818 | Expected | upstream `hardware-dm32.md` 8 |
| RF section revision | **UNKNOWN** (A = classic set-up, or B = newer section) | UNKNOWN | see [RF_REVISION_IDENTIFICATION.md](RF_REVISION_IDENTIFICATION.md) |
| Program flash | 1 MB SPI NOR, XIP at 0x03000000 (GD25Q80 class) | Expected | `hardware-dm32.md` 2, 13 |
| Data flash | 16 MB SPI NOR, JEDEC 0x4018 class (GD25Q128 or Boya) | Expected | `hardware-dm32.md` 10 |
| Programming port | K1 two-pin jack, UART0, 115200 8N1. The USB-C socket on the battery only charges | Expected | upstream `docs/spec/dm32-stock-cps.md` 1 |
| Serial number, DMR ID, codeplug | not recorded here | n/a | personal data stays out of the repository |

## 2. What the firmware build `DM32.NRF.01.049` means for this project

Upstream RadioFoundry knows this exact build (pinned commit `a8941a69`):

| Fact | Upstream source |
|---|---|
| Stock file `DM32_NRF_049_20251017.bin`, 873,964 bytes, SHA-256 `aff6b4dc09dcce45847173defba26e94157cc628af86826e21e5af227bdc52dd` | `tools/hrc7000_codec.py`, `tools/rfoundry/rfoundry/codec_maps/dm32/dm32-nrf-049.json` |
| The NRF build and the "fanti" 049 build have byte-identical code windows: one codec map, `dm32-nrf-049` | `codec_maps/README.md` |
| It is a different file from the generic `DM32.01.01.049.bin` (869,688 bytes, SHA-256 `03107b6f…a97a`), which most of upstream's manuals and tools name | `docs/spec/codec-dm32.md`, `docs/user/19-moving-from-stock-dm32.md` |

### 2.1 AMBE+2 codec

- The AMBE+2 codec is DVSI's and proprietary. It is never committed here and never in any image this project
  publishes. Upstream's rule is the same (`codec-dm32.md`, `docs/CLEANROOM.md`).
- In the NRF 049 build the codec is the same code as in every DM-32UV build from 032 to 049. It has the same length
  (0x14600), the same run address (0x16CDC), the same entry points and byte-identical tables (SHA-256 `10684c33…`). The
  one difference is the table pointers, which sit **8 bytes higher** (modem RAM 0x18000EB0 instead of 0x18000EA8). The
  code is at flash 0x030C7914 and the tables at 0x03072E80 (`codec-dm32.md`, "Vendor firmware versions").
- The pinned upstream DM-32UV linker script reserves modem SRAM up to 0x18003E38, which covers the NRF window.
  `tools/hrc7000_codec.py` recognises the NRF file by SHA-256.
- Gap: `boards/dm32/board.toml` lists `stock_versions = ["DM32.01.01.049", "DM32.00.01.046"]` and `[codec] sources`
  names only those two files and the `dm32-049` profile. Upstream's on-radio codec measurement (2026-10-19) was
  made with the 049 codec. **No upstream document says the NRF build's codec was run on a radio.** The tools support it
  from static analysis, not from a measured run. This project treats NRF-049 codec hosting as *unverified* until
  observed.
- If an image is ever built for this radio, its codec is taken from **this radio's own build**: the user's own copy of
  `DM32_NRF_049_20251017.bin`, checked against the SHA-256 above, or a read of this radio's program flash. Don't use
  another build's file.

### 2.2 Bootloader and update mode

| Item | Value | Upstream status |
|---|---|---|
| Entry | hold **PTT + SK1** while powering on; the green LED lights | `board.toml [flash.bootloader]`; "(unverified)" in `hardware-dm32.md` 13.2 |
| Identity string | `BFUV32-V2` | measured |
| Protocol | XMODEM-like, 1 KB blocks, CRC-16/XMODEM, 115200 8N1 (`hardware-dm32.md` 13.2) | measured 2026-10-26 on another radio, with a generic-049 image |
| Erase behaviour | the loader erases the **whole application area, codec slot included**, before writing. The codec can't be kept across an update and must be merged again every time | `hardware-dm32.md` 13.2, `keep_codec = false` |
| One session per power-on | after steps 1-3 the loader ignores a new handshake until the radio is power-cycled. A probe-then-write sequence fails | measured |
| Independent recovery | the HR_C7000 boot ROM listens on the serial port after reset, before the Baofeng bootloader (`hardware-dm32.md` 13.3). Its answer window is about 48 ms and cable-sensitive | measured |

The Baofeng bootloader region is never written by upstream tools. This project adds no tool that writes it.

### 2.3 Backup (required before any future write; **not done yet**; step by step in [BACKUP_RESTORE_GUIDE.md](BACKUP_RESTORE_GUIDE.md))

Upstream's rule (`docs/testing/dm32-bringup.md` 0.1) is to back up **both** flashes before flashing anything:

| Region | Size | Why | Route upstream names |
|---|---|---|---|
| Program flash | 1 MB | stock firmware, NRF codec, and whatever the radio's own build holds | the ROM-loaded stub (`stub/stubtool.py --progmem`) or the web installer's backup step. Upstream calls it "unverified" through the bootloader |
| Data flash | 16 MB | stock codeplug, **factory calibration** (a 4 KB page in 0x1000..0xC9000), voice recordings at 0x700000 and up | the same stub route, or the stock CPS `PROGRAM` mode read (`dm32-stock-cps.md` 3) |

- The factory calibration exists only in this radio. Losing it cannot be undone. Upstream marks 0x1000..0xC9000 and
  0x710000..0x711000 as protected (`board.toml [[flash.protect]]`).
- A ROM-stub backup runs code in the radio's RAM, even though it writes nothing to flash. In this project that counts
  as a device operation and needs the owner's explicit go-ahead (see [../docs/RESEARCH-RULES.md](../docs/RESEARCH-RULES.md)).
- Backups are kept **outside** this repository (`.gitignore` blocks `dumps/`, `backups/`, `*.bin`), with SHA-256 sums
  recorded in a private log.

### 2.4 Restore

- The way back to stock is the Baofeng updater or `tools/serial_loader.py --stock <file>`. **For this radio the
  file is `DM32_NRF_049_20251017.bin`, not the generic `DM32.01.01.049.bin` that upstream's manuals name.** The
  reason is in section 3: an NRF radio may have the newer RF section, and upstream reports that the older builds leave
  that section's receiver dead.
- Obtain the NRF file from Baofeng's official download and check its SHA-256 before relying on it: `aff6b4dc09dcce45847173defba26e94157cc628af86826e21e5af227bdc52dd` (see the correction note in section 4). Keep it
  outside the repository.
- Upstream says `serial_loader.py` is "untested on a radio". Its web flasher port was measured on one radio.

## 3. Open question: which RF section is fitted

Upstream (`hardware-dm32.md` 8.10) documents **two DM-32UV RF sections**. Set-up A is the classic one. The newer
set-up B ships with `DM32.NRFB.01.050`, and on it "the older builds (046 to 049) leave their receiver dead". RadioFoundry
detects A or B at boot.

The build name on this radio is **NRF** 049, not the generic 01.01.049. Upstream does not say whether "NRF" marks a
change of RF section, and does not list which section the NRF build drives. The revision is therefore **UNKNOWN** (the owner's earlier
expectation of A is not evidence). Ways to settle it without writing to the radio, in order of preference:

1. **Observation:** the radio receives and transmits normally on stock NRF 049 (FM and DMR, on a dummy load or a
   licensed test frequency). This shows the NRF build drives this radio's section. It does not show which section it
   is.
2. **Vendor documentation or label:** packaging, the label under the battery, or the purchase date against the NRFB
   050 release.
3. **Stock CPS `SYSINFO` read** (`dm32-stock-cps.md` 2): read-only, but it still sends commands to the radio. It
   needs the owner's go-ahead.
4. Opening the radio to read the RF part markings: last resort, owner's decision.

Until this is settled, every plan for this radio carries both A and B.

## 4. Change log

| Date | Change |
|---|---|
| 2026-12-03 | Created. Firmware build verified on the radio. Chips and revision expected, not verified |
| 2026-12-03 | **Correction:** section 2.4 gave the NRF-049 file's SHA-256 as `aff6b4dc…0f8f`. That was an error in this document: `…0f8f` is the end of a different file's hash (`DM32.01.L01.048.bin`, `fda860fe…700f8f`, upstream `tools/hrc7000_codec.py:140`). The correct value, the same in both upstream sources (`tools/hrc7000_codec.py:156` and `tools/rfoundry/rfoundry/codec_maps/dm32/dm32-nrf-049.json:9`), is `aff6b4dc09dcce45847173defba26e94157cc628af86826e21e5af227bdc52dd`. RF revision set to UNKNOWN |
