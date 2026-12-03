# 16 — Install and restore paths: code review and the route we use

**Status: code review of upstream at `a8941a69` (read-only, both upstream self-tests passed offline). No route has
been run to write this radio: every write row below is IMPLEMENTED_NOT_TESTED on the owner's DM-32UV.** Written
2026-12-03. Line numbers are upstream's (`upstream/RadioFoundry/`).

## 1. The two routes

| | Route A: `stub/stubtool.py --write-app` | Route B: `tools/serial_loader.py` |
|---|---|---|
| Entry | boot ROM at power-on, stub loaded into SRAM (`start` :913) | Baofeng bootloader update mode (PTT + SK1 at power-on) |
| Needs the bootloader | no (the mask ROM answers before any flash code) | yes |
| Before writing | board profile CONFIG echoed (:1078–1116); `image_board_check` (:621); size, "looks like code", `check_write_range(app=True)`, flash ID (:1400–1426) | `check_image` (:165): not empty, fits, not all FF/00 |
| What it writes | only the 4 KB sectors of 0xC000..end-of-image whose CRC-32 differs, ascending | erases **all** of 0xC000..0x100000, then 1 KB blocks |
| Check | each sector read back by CRC-32, up to 3 rewrites; then a full CRC pass of the range | CRC-16 per block on the wire; **no read-back**, EOT reply ignored (:343) |
| Can it write 0x0000–0xBFFF? | no path for dm32: `check_write_range` (:1318) allows only 0xC000..0x100000 (and the 0xF0000 test range, and sector 0 only with a `rom_entry`, which dm32 lacks) | Baofeng's loader writes the app area only (**assumed**) |
| Cut mid-write | app area mixed; bootloader intact; boot ROM route still works; rerun **resumes** (matching sectors skipped) | app area partly erased; rerun from the start in update mode ("update mode still works" is **unverified** upstream) |
| Upstream evidence | DM-32UV writes measured with an FTDI cable (stub README :50–53, :66–69); the **power-on** entry for writes is "not yet run" in two upstream notes, `tested = true` in `board.toml` | protocol measured with the web flasher's port over FTDI; the Python tool "untested on a radio"; Windows/CH340 untested |
| Evidence on this radio | two full **reads** through the same power-on entry, CH340, COM4 (owner) | dry-run only (854 blocks stock; 426 the lab image) |

**Update (research/17):** on a stock DM-32UV, upstream's `stubtool.py --write-app` refuses the first install (its
DB25-D first-stage check matches the stock entry word). The kit's route-A writes therefore go through
`tools/dm32-stubtool.py`, which keeps every upstream guard and decides that check per board.

**Decision (gate G3.5): install with route A; restore with route A from the dump's own application area; route B
only as the fallback, always followed by a route-A read-only comparison.** Route A uses the entry already proven on
this radio, checks every sector by read-back, resumes after a cut and does not depend on the Baofeng bootloader.

## 2. Findings

| # | Severity | Finding | What the kit does |
|---|---|---|---|
| 1 | High | Route B verifies nothing after the write; duplicate-block handling of the real loader is unknown | route B is fallback only; `Test-Dm32Progmem.ps1 -Against backup` afterwards |
| 2 | Med-High | `--write-app` accepts a BFUV32-V2-wrapped file and would put the header at 0xC000 | `dm32-install-prep.py` FAILs a wrapped image; the kit only writes the prep-checked files |
| 3 | Medium | without `--board`, no board check | every kit write passes `--board dm32` (fixed in `Dm32Install.ps1`) |
| 4 | Medium | stubtool writes the entry sector (0xC000) first; a cut leaves a half-new image the bootloader will start | stop rules: never power on normally after a failed write; rerun or restore through the boot ROM |
| 5 | Medium | `--boot reset` on the DM-32 leaves the host link dead (`docs/testing/dm32-bringup.md` :241–243) | `--boot*` refused by the kit; power-cycle by hand |
| 6 | Medium | upstream's test status conflicts (see the table) | the first write is a lab experiment with the way back prepared and checked first |
| 7 | Medium | `check_image` does not identify the image | the kit checks the image SHA-256 against `MANIFEST.txt` (Git copy) three times: ready, install, package |
| 8 | Low | bootloader protection rests only on `check_write_range` | accepted: no other write path exists at the pin; the refused-flag list closes the rest |
| 9 | Low | raised baud is measured on CH340 for reads only | writes use `--baud off` (115200, about a minute) |
| 10 | Low | route B zero-pads the last block (sector 0xE1000 may differ after a stock restore) | `Test-Dm32Progmem.ps1` names that sector as the only acceptable difference |
| 11 | Low (ours) | `DATA_FLASH_RESTORE_LIMITS.md` cited a wrong web-flasher path | fixed |
| 12 | Low (ours) | `BACKUP_RESTORE_GUIDE.md` stated update mode as fact and omitted route A | fixed |
| 13 | Low (ours) | `Test-Dm32RestorePlan.ps1` dry-run without `--port` | fixed (`--port`) |

Checked by me against the code: 1 (:343–345), 2 (:1409 sanity check passes `BFUV…`), 3 (:3360), 5 (bring-up note),
13. The stock-restore file is the dump's application area; `image_board_check` does not judge an image without the
string "RadioFoundry", so no `--force` is needed — `dm32-install-prep.py` now also checks that, on the real file.

## 3. Mid-install failure, step by step (route A)

| Where it stops | State | What to do |
|---|---|---|
| ROM greeting not answered / stub load fails | nothing written | retry once; then another cable (FTDI). Do **not** switch to route B because of this |
| CONFIG not echoed, flash ID wrong, size or board refused | nothing written | stop and investigate; never `--force` |
| Plan (pre-verify) read fails | nothing written | as above |
| During sector writes (cut, timeout, "reads back wrong after 3 writes") | sectors below the stop are new, one may be blank, the rest old; bootloader intact | radio **off**; rerun the same script (it resumes); after two more failures: other cable, then `Restore-Dm32Stock.ps1` |
| Final CRC pass reports a difference | as above | as above |
| Written, verified | complete | power-cycle by hand; `Test-Dm32Progmem.ps1 -Against installed` must say identical before the first normal power-on |

The kit does not use upstream's `--attach` (continue with a stub still running): a cold rerun does the same with one
power cycle and keeps the refused-flag list simple.

## 4. What no route restores

No upstream tool writes the DM-32's data flash (`--write-q128` is STM32-only, :3365). Whatever the lab image writes
there — at most one 256-byte record at 0x711000 on a blank region, nothing on a foreign one (research/14 §3) — stays
after a return to stock. `DATA_FLASH_RESTORE_LIMITS.md`; gate G2.5.

## 5. Still not confirmed

- that the power-on stub route **writes** correctly on this radio (only reads are proven);
- the Baofeng loader's behaviour on duplicate blocks, padding and erase extent; the update-mode LED sign;
- what a half-written image does when the bootloader starts it (assume a hang; antenna or dummy load on regardless).
