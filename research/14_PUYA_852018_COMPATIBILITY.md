# 14 — The Puya data flash (JEDEC 852018) and RadioFoundry

**Status: the code and datasheet analysis is IMPLEMENTED_NOT_TESTED. On the radio it is UNKNOWN until the read-only
probe (`tools/dm32-flash-probe.py`) and the first boot have run.** Upstream pin `a8941a69`. Written 2026-12-03.

The owner's radio reports program flash `C84014` (GigaDevice, 1 MB) and data flash `852018`: Puya PY25Q128HA, 16 MB
(owner-reported, from the backup step). Upstream measured its DM-32 driver only on GigaDevice and Boya parts; for Puya
its own table says "85 20 18 (unverified)" (`hardware-dm32.md` §10). This note checks, line by line, what the driver
sends against Puya's datasheet, and what can be checked on the radio **without writing**.

Source for the chip: PY25Q128HA datasheet rev 1.7 (2023-12-15), LCSC-hosted copies
(`atta.szlcsc.com/upload/public/pdf/source/20240605/426DEA271382561FCFC47B28E06984CB.pdf`; the 2025-01 upload
`…/20250117/E5397163A091235CFF3CDB19865BC1CE.pdf` gives the same typical timings). Not stored in Git (references policy).

## 1. What the driver does (`drivers/flash/spi_nor/spi_nor.c`, `platform/hrc7000/flash_spi0.c`)

| Step | Driver | Puya datasheet | Verdict |
|---|---|---|---|
| Bus set-up | SSI0 at APB/4 = 21 MHz, manual CS, then a 200 µs wait | 03h read up to fR = 80 MHz; tVSL (VCC min to first command) 2.5 ms | **OK**: 21 MHz is well inside. The 200 µs wait is shorter than tVSL, but the firmware starts long after power-up (the boot ROM and the Baofeng bootloader run first, and the bootloader reads this chip), so tVSL has passed |
| Identify | 9Fh, 3 bytes; refuses `00 00` and `FF FF`; **any** maker; size from the capacity byte (0x18 → 16 MB) | 9Fh → `85 20 18` | **OK**: Puya is accepted and sized 16 MB. No maker or device table on this platform |
| UID | 4Bh + 4 dummy bytes, 16 bytes read | 4Bh, 128-bit unique ID | **OK** (used only as the chip's serial in diagnostics) |
| Read | 03h + 24-bit address | 03h, 24-bit | **OK** |
| Write enable | 06h, then 05h and a check that WEL (SR1 bit 1) is set | 06h sets WEL, SR1 bit 1 | **OK**, and the WEL check catches a chip that ignores 06h |
| Program | 02h, ≤ 256 B inside one page, then polls 05h bit 0 (WIP) every 1 ms, **20 polls** | tPP typ 0.5 ms, **max 2.4 ms** | **OK**: about 8× margin |
| Sector erase | 20h (4 KB), then polls up to **1000** × 1 ms | tSE typ 50 ms, **max 240 ms** | **OK**: about 4× margin |
| Block / chip erase | never sent (52h, D8h, C7h/60h exist only in the doc's table) | tBE32 0.8 s, tBE64 1.2 s, tCE 120 s max | not used, so no timeout risk |
| Status writes | 01h/31h/11h never sent | — | the driver never changes protection |
| Deep power-down / reset | B9h, ABh, 66h/99h never sent | — | the chip is never put to sleep, so it never needs waking |

**JEDEC detection is not the problem upstream's trap list says.** Known trap #11 in `hardware-dm32.md` ("Data flash
accepts only JEDEC part 0x4018 — Puya-flash radios fail flash init") describes an older driver. The current HR_C7000
path (`flash_spi0.c` line 72 comment: "Any vendor whose capacity code the driver knows: GD25Q128 C8 40 18, Puya 85 20
18, Boya 68 40 18") has no device check; the 0x4018 check survives only in the STM32F4 path
(`platform/stm32f4/spi_flash/spi_flash.c`, `boards/uv380_family/flash_uvf.c`), which the DM-32 does not use. The DM-1801
Pro document says the same family of parts works there "with these commands at 24-bit addresses (GD25Q128, Puya
PY25Q128HA)" (`hardware-dm1801pro.md` line 377). So upstream's documents contradict each other; the code is what counts.

**Doc/code timing mismatch.** Upstream's driver documentation gives the busy limits as 10 ms (program) and 600 ms
(erase); the code has 20 and 1000 polls of ≥ 1 ms. Both are above Puya's maxima, so it changes nothing here, but the
table should not be trusted over the code.

## 2. The real risk: write protection, not detection

Puya ships the part with SR1 = SR2 = 00h (no block protected). Three things could still make writes fail silently or
loudly, and the driver can neither see nor fix them, because it never reads SR2/SR3 for protection and never writes
any status register:

| Bit | Where | Effect if set | Driver's behaviour |
|---|---|---|---|
| BP0–BP4 (SR1 b2–6), CMP (SR2 b6) | non-volatile | a range of blocks is read-only; program/erase are ignored, WIP clears at once | the write "succeeds", the read-back differs: the settings layer sees a bad record (settings-store.md §5: settings stay in RAM) |
| WPS (Configure Register 15h, bit 2) | non-volatile | **every** block is locked at power-up until a Global Unlock (98h), which the driver never sends | the same as above for the whole chip |
| SRP0/SRP1 | non-volatile | status registers locked | harmless: nothing writes them |

The stock firmware evidently writes this chip (its codeplug and settings are there, and the owner's dump shows them),
so the chip is not locked as a whole (WPS=0 is likely). Whether a BP range covers 0x700000+ cannot be inferred from
that: the stock firmware's own areas are elsewhere. Both are therefore UNKNOWN. The probe reads SR1, SR2 and the
15h register and FAILS if BP, CMP or WPS is set, before anything is installed.

EP_FAIL (SR2 b2, a failed program or erase) and SUS (suspend) are also reported by the probe; both must be 0.

## 3. What the first boot writes (and what it does not)

From `settings-store.md` §5 and `tools/dm32-install-prep.py` (`first_boot`):

- the core reads 0x711000..0x71B000 (settings ring and journal). If the area is **blank** (all FF), it writes **one**
  256-byte ownership record at 0x711000; that is the only write the firmware makes by itself;
- if the area holds **foreign** data (anything not blank and not ours), nothing is written and settings stay in RAM;
- codeplug start-up only indexes (reads) 0xF00000+;
- no erase, no write below 0x700000 (the driver's floor), never the calibration page (0xB3000 on this radio).

`dm32-install-prep.py --q128 read1\q128.bin` prints which case applies to this radio **before** the install.

## 4. Testing flash init without writing

| Check | How | Writes |
|---|---|---|
| JEDEC ID `852018`, size 16 MB | `Probe-Dm32Flash.ps1` (9Fh via the boot-ROM stub) | none |
| Protection: BP, CMP, WPS, SRP, EP_FAIL, SUS | the same run (05h, 35h, 15h) | none |
| Erase granularity and timings from SFDP | the same run (5Ah, JESD216 basic table: 4 KB erase opcode 20h, page size 256, typical and maximum times against the driver's 20/1000 ms) | none |
| Calibration page as the firmware will find it | the same run: the firmware's scan (first page with last byte 2 in 0x1000..0xC8FFF) on the live chip, compared with `cal_page.bin` | none |
| The firmware's own areas | the same run: blank / foreign / ours for 0x700000, 0x711000, 0x719000, 0x71E000, 0x720000, 0xF00000 | none |
| The driver itself, running | first boot of the lab image, `diag` → `flash 852018` | at most the one record of §3 |

The probe's link object refuses every opcode except 9F/05/35/15/5A/03 before anything reaches the stub, and opens the
stub in its GENERIC profile, under which the stub itself refuses writes (`tests/tools/test_flash_probe.py`, 16 tests,
including one through upstream's real `stubtool.Radio` that asserts no write, poke or call op is sent).

## 5. Conclusion

| Question | Answer | Status |
|---|---|---|
| Does the driver accept 852018? | yes, any maker with capacity byte 0x18 | IMPLEMENTED_NOT_TESTED (code read) |
| Are the commands compatible? | yes: 9F, 4B, 03, 06, 05, 02, 20 are all standard on the Puya part | IMPLEMENTED_NOT_TESTED (datasheet) |
| Are the timeouts enough? | yes, 8× (program) and 4× (erase) over Puya's maxima | IMPLEMENTED_NOT_TESTED (datasheet) |
| Can protection block writes? | only if BP/CMP/WPS are set; the probe checks | UNKNOWN until the probe runs |
| Can it be tested without writing? | everything but an actual program/erase, yes (§4) | tool VERIFIED on synthetic data; not run on the radio |
| Is upstream's trap #11 still true? | no, for the HR_C7000 path; a stale document | VERIFIED by reading the pinned code |
