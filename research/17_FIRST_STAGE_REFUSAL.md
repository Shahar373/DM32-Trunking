# 17 — The first install refused: upstream's first-stage check on a stock DM-32UV

**Status: root cause VERIFIED in upstream's code and documents, and reproduced on upstream's own emulated radio. The
fix is IMPLEMENTED_NOT_TESTED on the radio: no write has been made to it.** Upstream pin `a8941a69`. 2026-12-03.

## 1. What happened (owner-reported)

The first install attempt (`stubtool.py COM4 --board dm32 --slow-cable --baud off --write-app …rx-only-lab.bin`):
boot ROM answered, universal stub loaded, CONFIG for the DM-32UV echoed, program flash `C84014`. Then:

```
stubtool: this radio has RadioFoundry's first stage at 0xC000 and the image does not start with it: write the
install image (rfoundry_<board>_install.bin), not the application alone.
```

Exit 1. The refusal comes before `verify()` and `write_sectors()` in `write_image()` (stubtool.py :1415–1419), so
**nothing was written**: the radio still holds its stock firmware.

## 2. Root cause

`write_image()`:

```
if not replace_stage and self.read_flash(mem, APP_START, 4) == STAGE_MAGIC and image[:4] != STAGE_MAGIC:
    raise DumpError("this radio has RadioFoundry's first stage at 0x%X ...")
```

with `STAGE_MAGIC = 2c1101c0` (:441). Two facts make it fire on a stock DM-32UV:

| Fact | Evidence |
|---|---|
| `2C 11 01 C0` is not RadioFoundry's own marker: it is the **HR_C7000 vendor application's entry word**. The DB25-D first stage starts with "the 6 bytes of the stock entry (`2C 11 01 C0 20 64`)" only because the DB25-D's vendor loader starts an application only if its first 4 bytes are those | upstream `boot/README.md` §DB25-D step 1; `docs/spec/hardware-db25d.md` 42; `boards/db25d/board.mk` `BOOT_SIGNATURE := 2c1101c0`; the web flasher's `APP_SIG` (`usmart.js` :34) |
| The DM-32UV's stock DM32.NRF.01.049 application starts with the same word | the refusal itself: stubtool read those 4 bytes at 0xC000 of a radio whose application area equals the official stock image over all 873,708 bytes (owner-verified). The owner can confirm offline: bytes 0x100–0x103 of `DM32_NRF_049_20251017.bin`, or 0xC000–0xC003 of `progmem.bin`, read `2C 11 01 C0` |

The check never asks whether the selected board has a first stage. Upstream's board registry knows
(`tools/rfoundry/rfoundry/registry.json`, `boards.py` `first_stage`): **DB25-D `[4096, "2c1101c0"]`, every other board,
DM-32UV included, `null`**. The web flasher already decides per board (`site/static/js/flasher/app.js` :1502,
`S.radio?.flash.first_stage`); `stubtool.py` does not. Its self-test runs the stage check only for boards with a first
stage (:2919) and its synthetic DM-32 images do not start with the vendor word, so the case was never exercised.
Upstream's measured DM-32UV stub writes do not say they went over stock (most likely over RadioFoundry, entered by
`--rfoundry-enter`: an assumption, `stub/README.md` does not name the route), and the power-on route for a first install
is "not yet run" in two upstream notes (research/16 finding 6): a first install over stock through this route hits it.

## 3. DM-32UV and DB25-D compared

| | DM-32UV (`boards/dm32`) | DB25-D (`boards/db25d`) |
|---|---|---|
| Vendor loader | Baofeng `BFUV32-V2`, 0x03000000–0x0300BFFF; jumps to 0x0300C000 | vendor IAP, 0x03000000–0x0300BFFF; jumps to 0x0300C000 **only if** its first word is `2C 11 01 C0` |
| `APP_BASE` (board.mk) | 0x0300C000 | 0x0300C000 |
| First stage | none (`BOOT_STAGE` unset; registry `first_stage: null`) | `boot/db25d`, one 4 KB sector at 0x0300C000 (`BOOT_STAGE`, `BOOT_SIZE 0x1000`, `BOOT_SIGNATURE 2c1101c0`) |
| Application linked at (`__app_start`) | 0x0300C000 (`memory.ld`) | 0x0300D000 (`APP_BASE + BOOT_SIZE`, `fm_only.ld`, `memory.ld`) |
| What is written at 0xC000 | the application itself (`rfoundry_dm32.bin`) | the install image (`rfoundry_db25d_install.bin`: stage, then application) |
| First word of the RadioFoundry image | `80 C0 20 70` (`crt0.S` `Reset_Handler`: `psrclr ie`; the lab image starts so) | `2C 11 01 C0` (the stage keeps the vendor word) |
| First word of the stock application | `2C 11 01 C0` (§2) | `2C 11 01 C0` |
| Boot ROM serial route | UART0 on the K1 jack (used for both backups) | not reachable; the stage offers the stub load instead |
| `[flash.stub]` | `id 1`, `tested = true` | `id 3`, `tested = false` |

On the DB25-D the check is right: after RadioFoundry is installed, 0xC000 holds the stage, and writing the bare
application there would leave the loader in update mode. On the DM-32UV, `2c1101c0` at 0xC000 can only be the stock
application (RadioFoundry never builds a stage for it), and writing RadioFoundry over it is the intended install.

## 4. The fix (project side, upstream unmodified)

`tools/dm32-stubtool.py` imports upstream's `stubtool.py` as it is and wraps `Radio.write_image`. For the board the
stub **confirmed** by its HELLO echo it looks up `first_stage` in upstream's registry:

| Case | Decision |
|---|---|
| no confirmed board (GENERIC) | upstream's check, unchanged |
| board with a first stage (DB25-D) | upstream's check, unchanged: the application alone over a stage is refused |
| 0xC000 is not `2c1101c0`, or the image starts with it (a stock restore) | the check does not apply, as upstream |
| board without a first stage, 0xC000 = `2c1101c0`, image a RadioFoundry build for that board (`image_board_check` and the `RadioFoundry` string) | written; the decision is printed |
| the same, image anything else | refused before writing |

Upstream's other guards run unchanged in every case: the CONFIG echo (`check_writable`), `check_write_range`
(0xC000..0x100000; the bootloader is out of reach), the flash ID, the image sanity check, CRC read-back per sector, the
final CRC pass. The front end refuses `--force`, `--replace-stage`, `--boot*`, `--attach` and the kit's other refused
flags, needs `--board` with `--write-app`, and never passes `replace_stage` from the command line. The install kit's
SHA-256 check against `MANIFEST.txt` and the RX-only image itself (research/09) are untouched.

Exit codes tell the two failures apart: **2** = stopped before the first sector write (the program flash is as it
was), **3** = sector writes began (`WRITE BEGINS` was printed) and did not finish. The install kit maps them to
`[STOPPED BEFORE WRITING]` (power-cycle, read the refusal, no retry with other flags) and `[WRITE INTERRUPTED]` (radio
off, rerun the same script, it resumes). Any other non-zero code counts as interrupted.

## 5. Preflight

`tools/dm32-install-prep.py` (run by `Test-Dm32InstallReady.ps1`) now rehearses the write before the radio is
touched, with upstream's real `stubtool.Radio` against its `FakeRadio` emulation (universal stub, CONFIG dm32, sector
writes with CRC read-back) and the real dump and image:

1. reports the word at 0xC000 and whether it is `STAGE_MAGIC`;
2. runs **plain upstream**: on the owner's dump this must reproduce the refusal, with nothing written;
3. runs the install **through the front end**: the emulated flash must equal `expected_progmem.bin`;
4. runs the route-A restore of `app_from_dump.bin`: the emulated flash must equal the dump.

Any FAIL: `PREP.txt` is not written, and the install script refuses.

## 6. Tests (`make test-tools`)

`tests/tools/test_dm32_stubtool.py`: the exact upstream message reproduced on a synthetic DM-32UV stock image
(vendor entry `2C 11 01 C0 20 64`) with nothing written; the root cause (registry `first_stage` null for dm32, set for
db25d; `STAGE_MAGIC` = vendor word; a RadioFoundry DM-32 image never starts with it); the install written exactly,
bootloader untouched; restore over the lab image and again (no-op); DB25-D protection kept; GENERIC unchanged; a
non-RadioFoundry or another board's image over the vendor word refused; `replace_stage` refused; the write range still
enforced; the real lab image, when built; exit codes 0/2/3 and the refused flags. `tests/tools/test_install_prep.py`
`Rehearse`: the refusal found and handled, the rehearsal FAILs without the front end, and passes without the vendor
word.

## 7. What is still not known

- That the board-aware write succeeds on the real radio: IMPLEMENTED_NOT_TESTED until the next approved attempt.
- The Baofeng bootloader's start condition: whether it, like the DB25-D's loader, starts an application only if its
  first word is `2C 11 01 C0`. Upstream's DM-32UV radios run RadioFoundry images that start with `80 C0 20 70` after a
  stub install (`board.toml` `tested = true`, stub README measured installs), which says it does not check; that is
  upstream's measurement on other radios, not on this one. FIRST_HARDWARE_EXPERIMENT.md stage 2 is where it shows; if
  the radio stays in the bootloader, the way back is route A (the boot ROM does not depend on the bootloader).

## 8. Outcome on the radio (2026-12-03, owner)

The install through `tools/dm32-stubtool.py` wrote 107/107 sectors with CRC read-back, and the full 1 MB comparison
with `expected_progmem.bin` was identical: the board-aware write is **VERIFIED (owner, tool)** on this radio. The
Baofeng bootloader started the RadioFoundry image, whose first word is `80 C0 20 70`: on this radio the bootloader does
not require `2C 11 01 C0` (§7, closed). research/18.
