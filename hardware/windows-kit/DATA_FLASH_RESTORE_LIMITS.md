# The data flash restore limit (DM-32UV)

Facts from upstream at the pin `a8941a69` (paths relative to `upstream/RadioFoundry/`). **V** = read in the source,
**D** = upstream's documentation says so, **U** = unknown. Collected 2026-12-03; nothing was run on a radio.

## What can be restored and what cannot

| Memory | Backup | Restore | Status |
|---|---|---|---|
| Program flash (1 MB, firmware) | `stubtool.py --progmem` via the boot ROM | yes: the stock file through Baofeng's updater, or `serial_loader.py --stock` (untested on a radio upstream), or the web installer's Restore of a whole program-memory dump | D |
| Data flash (16 MB: codeplug, calibration, IDs, the stock firmware's own areas) | `stubtool.py --q128` via the boot ROM | **no tool writes it back on a DM-32UV**: `stubtool --write-q128` raises "for the STM32 radios" (`stub/stubtool.py:3366`); the web installer's restore "does not write the data memory back" (`site/i18n/en.json:1364`, shown by `site/static/js/flasher/c7000ui.js:1564`) | V |

So the 16 MB dump is a **record**, not a restore image. What protects the data flash is that nothing writes below
0x700000:

- **The firmware itself cannot.** `boards/dm32/board.c:266` sets `write_floor = 0x700000`, and the flash driver refuses
  any write or erase below it, "whatever the caller asks" (`platform/hrc7000/flash_spi0.c:100,111`). V.
- **The host tools are a second guard.** `[[flash.protect]]` in `board.toml` is checked by `stubtool.py`,
  `serial_loader.py` and the web installer (`rfoundry/protect.py`). The firmware never sees it. V.

## What RadioFoundry writes in the data flash (V, `boards/dm32/board.c:250-262`)

| Range | Use |
|---|---|
| 0x700000..0x70FFFF | open-firmware EEPROM image |
| 0x711000 (8 sectors) | settings ring; on first boot a single marker slot is written if the area is blank |
| 0x719000 (2 sectors) | journal |
| 0x71B000..0x71DFFF | satellite snapshots (only with `CONFIG_SATELLITE_TLE`; off in the lab image) |
| 0x71E000..0x71FFFF | write-test sectors of the stub |
| 0x720000..0xEFFFFF | open-firmware flash image and the ID database |
| 0xF00000..0xFFFFFF | native codeplug |

If 0x711000..0x71AFFF holds data that is not RadioFoundry's, it is classed FOREIGN and every write is refused until
`storage claim` erases it (`storage.c:415-449`). The kit never sends `storage claim`.

## The consequence

- **Calibration** (a page in 0x1000..0xC8FFF) and the **stock codeplug** stay untouched. V by the write floor; D in
  `docs/user/19-moving-from-stock-dm32.md`.
- **0x6DC000..0xFFFFFF** is, per upstream, the stock firmware's "voice recordings / extended contacts (unverified)" area
  (`docs/spec/hardware-dm32.md`). RadioFoundry overwrites part of it from 0x700000. Whether the stock firmware keeps
  anything there, and how it behaves with RadioFoundry's bytes there after a return to stock, is **U**
  (`dm32-migration.md` open item). The dump is the only record of the original bytes.
- **Going back to stock** restores the program flash only. The data flash keeps RadioFoundry's areas above 0x700000.
  The only route named to rewrite the stock codeplug is qdmr's `dmrconf write --radio dm32uv` with a stock `.dfu`, an
  external tool. Whether it touches the calibration page is **U**. Do not use it without a separate decision.

## What this means for the Go/No-Go

G2.5: the owner accepts in writing that after a flash and a return to stock the data flash from 0x700000 up will
differ from the dump, and that no tool restores it. G1.3: the calibration page is saved separately. G1.4: three copies
of the dump.
