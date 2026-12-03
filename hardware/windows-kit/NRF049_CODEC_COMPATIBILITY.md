# The DMR codec on a DM32.NRF.01.049 radio

RadioFoundry carries no AMBE codec. It is copied, on the owner's own PC, from the stock firmware file into the image's
codec slot. **No codec, stock firmware or merged image is ever committed to this repository.** Facts from upstream at
the pin `a8941a69`; V = read in the source, D = documented, U = unknown.

## What is known

| Fact | Status |
|---|---|
| A codec map for this exact build exists: `codec_maps/dm32/dm32-nrf-049.json`. Stock file SHA-256 `aff6b4dc…52dd`, code at 0x030C7914 (0x14600 bytes, code SHA-256 `cd0820a1…`), tables at run address 0x18000EB0 (12,152 bytes, SHA-256 `10684c33…`). The same profile is in `tools/hrc7000_codec.py:155-161` | V |
| The merge (`tools/hrc7000_codec.py --stock FILE`) checks: the whole file's SHA-256 (or a 1 MB program-flash dump found by content); the `BFUV32-V2` magic; the codec's signature words; that a codec map exists; that the table window fits the reserved modem-SRAM window; every relocated word; that the image does not run into the slot (0x030E8000..0x03100000); and that the output goes under `build/` (`hrc7000_codec.py:346-470`) | V |
| The updater erases the whole application area, codec slot included, so every firmware update needs the codec merged again | D (`hardware-dm32.md` 13.2; `board.toml:47`) |
| The NRF-049 codec has run on a radio | **U**: no upstream document says so |
| The closest evidence: its reachable code is byte-identical to the NRF build's except the table literals (+8 for NRF, +0x18 for NRFB); and the NRFB-050 codec did run on an NRFB radio, DMR both ways | D (`codec-dm32.md:133`; `hardware-dm32.md` 1162-1175) |
| `serial_loader.py --stock` checks only the header, size and blank start, not the SHA-256 or build, so it would accept the generic 049 file without a warning | V (`serial_loader.py:148-180`) |

## Without a codec

- `vocoder.c:11`: "Without a valid slot, present() is false: FM only" for audio. DMR PTT is refused (`TXDENY_NO_CODEC`,
  `radio_sm.c:2666`); the lab image cannot transmit anyway.
- `dmr_call_init` runs regardless (`radio_sm.c:8602-8604`). Upstream's user guide: "DMR calls show on the screen but
  there's no audio" (`docs/user/02-installing.md:313-315`).
- `core/dmr/trunk` has no reference to the codec or vocoder (grep), so hunting, camping, grants and following do not
  depend on it. This is static evidence. The radio-core host test (`tests/simcore`) runs the receive path with a
  codec present in the fake harness; a run without one is on the hardware test list.

## Recommendation for the first lab test

1. **First flash: no codec.** One unknown less: trunking reception is observed on the display and over the debug link
   (follows, talkgroup, CRC counters) with silent audio. A failure then cannot be the codec.
2. **Second flash, after a written decision: with the codec**, merged by `hrc7000_codec.py --stock` from the file that
   passed `Test-Dm32RestorePlan.ps1` (SHA-256 `aff6b4dc…`), never the generic 049 file. Success is `diag` showing
   `codec 049` and audio on a followed call (bring-up step 8). Until that, NRF-049 codec compatibility stays **UNKNOWN**.
