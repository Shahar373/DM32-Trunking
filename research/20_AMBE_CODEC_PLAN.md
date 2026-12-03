# 20 — Plan: DMR voice (AMBE+2) from the owner's NRF-049 stock file, RX-only kept

**Status: PLAN. NOT_IMPLEMENTED on the radio. Any flash needs a new written approval.** Upstream pin `a8941a69`.
2026-12-03. Background: hardware/windows-kit/NRF049_CODEC_COMPATIBILITY.md.

## 1. What upstream provides (read in its code and documents)

| Item | Where |
|---|---|
| A codec map for the owner's exact file: `DM32_NRF_049_20251017.bin`, SHA-256 `aff6b4dc…bdc52dd`, code at 0x030C7914 (83,456 B, stock run address 0x16CDC), tables at 0x03072E80 run at 0x18000EB0 (0x2F78 B) | `tools/rfoundry/rfoundry/codec_maps/dm32/dm32-nrf-049.json`; `tools/hrc7000_codec.py` profile "DM32.01.01.049 NRF build" (873,964 B) |
| The merge: `python3 tools/hrc7000_codec.py --stock FILE --board dm32 --image IMAGE -o build/OUT.bin`. Checks the file's SHA-256, the `BFUV32-V2` magic, the codec signature words, the map, the table window, every relocated word; refuses an output outside `build/` | `hrc7000_codec.py` :346-470, :454-459, :690-729 |
| Output: the application from 0x0300C000, 0xFF, then the codec slot at 0x030E8000: a 128-byte header ("DDRC", version 2), the stock code and tables unchanged, the list of 3 self-referencing words | `merge()` :442-447; `platform/hrc7000/codec_slot.h` |
| Run time: on first use the code is copied to SRAM 0x43A00..0x58000 and relocated, the tables to modem SRAM 0x18000EB0; one 0x1C00-byte state block; no new task, it runs on the audio task's stack; no valid slot → "FM only" | `platform/hrc7000/vocoder.c` :1-50; `boards/dm32/memory.ld` |
| Visible: `dmr.codec` in the view, `codec=<profile>` in `version` | `debuglink_view_dmr.c:69`, `debuglink.c:232` |
| NRF-049 codec run on a radio | **not recorded upstream**; the NRFB-050 codec ran on an NRFB radio (DMR both ways); NRF code is byte-identical to the plain 049 except table literals (+8) |

## 2. Why RX-only is kept

- The merge adds bytes only in the codec slot. **`tools/dm32-codec-check.py`** (new, offline) proves it on the owner's
  merged file: application part byte-identical to the lab image whose SHA-256 is in MANIFEST.txt, 0xFF up to the slot,
  slot header, bounds, CRC and stock tag checked; prints hashes only. Tested on merges made by upstream's own
  `merge()` with a synthetic codec in the NRF-049 layout and on tampered copies (`tests/tools/test_codec_check.py`).
- The application code is unchanged, so research/09's no-RF checks on its ELF (`check-no-rf.sh`: no keying path linked,
  `CONFIG_DMR_TRUNK_TX=n`, `RFOUNDRY_LAB_NO_RF=1`) still hold. The codec's encoder (entry +0x260) is only reached from
  the transmit voice path, which is not linked.
- With a codec present, DMR PTT is no longer refused with "no codec" (`TXDENY_NO_CODEC`): it is refused by the lab
  image's absent transmit path instead. That is one gate fewer in the firmware's logic, so the RF measurement
  (hardware/RF_MONITOR_PLAN.md) must be **repeated with the codec image** before it is called RX-only on air.

## 3. Steps (owner's PC; nothing committed)

1. Offline, no radio: `py C:\dm32\RadioFoundry\tools\hrc7000_codec.py --self-test`.
2. Offline: `py C:\dm32\RadioFoundry\tools\hrc7000_codec.py --stock C:\dm32\stock\DM32_NRF_049_20251017.bin --board dm32
   --image <the lab image from the install package> -o C:\dm32\RadioFoundry\build\dm32\rx-only-lab_codec.bin`.
   Run it twice: the two SHA-256 values must match (deterministic).
3. Offline: `py C:\dm32\DM32-Trunking\tools\dm32-codec-check.py --merged …\rx-only-lab_codec.bin --lab <lab image>
   --manifest C:\dm32\DM32-Trunking\hardware\install-kit\MANIFEST.txt --upstream C:\dm32\RadioFoundry` →
   `RESULT: PASS`. The printed code and table
   SHA-256 values must equal those in `dm32-nrf-049.json`.
4. Report the merged SHA-256 and the check's output (no file) for review. **Stop here until a new written approval.**
5. After approval only — to be implemented first (NOT_IMPLEMENTED): the install kit accepts a codec image whose SHA-256
   the owner wrote into the approval file and that passed step 3; `dm32-install-prep.py` rehearses it (expected
   program flash = backup with 0xC000..0x100000 replaced) and the route-A restore; the write goes through
   `tools/dm32-stubtool.py` (its range 0xC000..0x100000 covers the slot; upstream's `serial_loader.py` is not used).
6. On the radio: `version` shows `codec=`; conventional DMR receive with audio; `Measure-Dm32Runtime.ps1` for the audio
   task's stack (research/19: the 4,096 B allowance is unmeasured on C-SKY); then the RF measurement again.

## 4. Risks and unknowns

| Risk | Status | Mitigation |
|---|---|---|
| NRF-049 codec never run upstream on a radio | UNKNOWN | the radio falls back to FM-only audio if the slot is refused; restore route A unchanged |
| Codec stack depth on C-SKY | UNKNOWN (4,096 B allowance, 1,616 B left) | run-time high-water mark (step 6) |
| A stock-file mix-up (plain 049 vs NRF) | `hrc7000_codec.py` checks the SHA-256 and refuses unknown files; `serial_loader.py --stock` would not (it is not used) | step 3's code/table hashes |
| Codec or stock bytes reaching Git | — | merged output only under `build/` (ignored); check-repo; never attach the file anywhere |
