# Identifying the DM-32UV RF section (A or B)

Project radio: stock `DM32.NRF.01.049`, RF revision **UNKNOWN**.

## 1. Why it matters

Upstream (`docs/spec/hardware-dm32.md` 8.10) documents two RF sections around the FD6818:

| | Set-up A (classic) | Set-up B (newer) |
|---|---|---|
| Factory firmware | 046-049 builds | `DM32.NRFB.01.050` |
| Older builds (046-049) on it | work | "leave their receiver dead"; transmit far off frequency (146.520 MHz set, 220.100 MHz out) |
| FD6818 0x0C bit 9 (synthesizer lock) with set-up A tables | set at 136-520 MHz | never set |
| HR_C7000 RF_MODE bit 15 (RX IQ invert) | set | clear |
| 0x3D reads | 0x2AAB | 0 (user report) |
| Data flash chip | not a distinguishing feature: a Puya part is fitted with both | |

So the revision decides which stock file restores the radio safely, and which FD6818 tables any firmware needs.

## 2. What the firmware version tells us

| Fact | Status |
|---|---|
| The radio runs `DM32.NRF.01.049` | VERIFIED (Versions screen) |
| Upstream knows the NRF build's file and code window | VERIFIED in upstream's data (`dm32-nrf-049.json`) |
| Which RF section the NRF build drives | **UNKNOWN**. Upstream never says what "NRF" means, and its "046 to 049" statement names build numbers, not the NRF variant |
| The NRF build is an earlier variant of the NRFB line, for the newer section | UNKNOWN (a hypothesis from the name only) |

**Conclusion:** the version does not settle it.

## 3. Ways to find out, least invasive first

| # | Method | Touches the radio | Settles it? | Status |
|---|---|---|---|---|
| 1 | Normal operation on stock NRF 049: FM and DMR receive on a known signal | receive only | No. It proves the NRF build drives *this* radio's section, not which one | possible now (owner) |
| 2 | Vendor information: label under the battery, box, serial-number range, purchase date against the NRFB 050 release, Baofeng support | no | maybe | to ask |
| 3 | Program flash backup (BACKUP_RESTORE_GUIDE 3) | stub in RAM, reads only | No. It identifies the firmware, not the RF part | planned |
| 4 | Ask upstream (RadioFoundry discussions): which section the NRF 049 build was observed on | no | maybe | to ask |
| 5 | Open the radio and read the RF section's markings, compared with photos of both sections | mechanical | yes, if reference photos exist | last resort, owner's decision |
| 6 | Run RadioFoundry: its start-up check (`rf_detect`, `boards/dm32/radio_dm32.c:390-405`) tries set-up A, then B, and reports `rf A` or `rf B` | **needs flashing** | yes | **out of scope**: no flashing in this phase |
| 7 | A read-only RF probe through the RAM stub (read FD6818 0x0C and 0x3D over its 3-wire bus without keying) | stub in RAM | likely | **NOT_IMPLEMENTED**: the stub has no FD6818 access. It needs new code and its own safety review |

`stubtool.py --peek` reads memory-mapped addresses only. The FD6818 sits on a bit-banged 3-wire bus
(`radio_dm32.c`, `rfbus_3w_attach`), so `--peek` cannot reach it.

## 4. Recommendation

Do 1, 2 and 4 now. Do 3 as part of the backup. Until one of them gives an answer, plan every restore with the radio's
own build (`DM32_NRF_049_20251017.bin`), which by observation drives this radio's section, and never with the generic
049 file.
