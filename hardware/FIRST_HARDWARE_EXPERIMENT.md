# The first hardware experiment: lab RX-only image on the owner's DM-32UV

**Nothing here has been run on the radio. Every stage is NOT RUN until its log says otherwise.** Stage 0 writes
nothing; stage 1 is the only stage that writes the program flash, and only after the written approval
(`install-kit/README.md`, "Approval file") and every gate of [GO_NO_GO.md](windows-kit/GO_NO_GO.md) is Go.

Radio: DM-32UV, stock DM32.NRF.01.049, program flash `C84014`, data flash `852018` (Puya), calibration page 0xB3000
(owner-reported; [DEVICE_PROFILE.md](DEVICE_PROFILE.md)). Image: `rx-only-lab`, SHA-256 in
[install-kit/MANIFEST.txt](install-kit/MANIFEST.txt), no codec, cannot transmit (research/09).

Each stage has a pass rule and a stop rule. **A stop means: radio off, note it in the lab log, go to the "way back"
column.** The RF monitor (spectrum analyser, SDR or service monitor on the radio's TX frequencies, both bands) runs
from stage 2 to the end; any emission at any stage is a stop.

| Stage | What | Pass | Stop if | Way back |
|---|---|---|---|---|
| **0a** | `windows-kit\Probe-Dm32Flash.ps1 -Port COM4 -CalAddr 0xB3000` (boot ROM + stub, reads only; research/14 §4) | `RESULT: all checks passed` and `Probe PASSED`: data flash `852018`, 16 MB; no BP/CMP/WPS; SFDP 4 KB erase 20h, times within the driver's 20/1000 ms; the firmware's own scan finds exactly one page, at 0xB3000, identical to `cal_page.bin` | any FAIL | none needed: nothing written; power-cycle |
| **0b** | `py tools\dm32-cal-decode.py --page C:\dm32\backup\cal_page.bin --addr 0xB3000` (no radio) | `RESULT: the page decodes to plausible values`, no `[WARN]` (upstream's int32 overflow in `interp()`, research/10 §8); keep the printed `txc` and band tables for stage 5 | FAIL or a WARN: the page is not what the firmware expects | — |
| **0c** | `install-kit\Test-Dm32InstallReady.ps1 -Port COM4` (no radio) | READY except the approval line; note the first-boot prediction (blank / foreign / ours) | any other FAIL | — |
| **0d** | Paper rehearsal of the way back (G4.3) and the stop rules | done, signed in the log | — | — |
| **1** | `install-kit\Install-Dm32LabImage.ps1 -Port COM4` (route A, research/16), then radio off, then `Test-Dm32Progmem.ps1 -Port COM4 -Against installed` | "verified by CRC", then `[PASS] identical` | `[STOPPED BEFORE WRITING]`: nothing written, power-cycle, report the refusal; `[WRITE INTERRUPTED]` or a differing comparison: follow the printed rules | rerun (resumes); `Restore-Dm32Stock.ps1` |
| **2 Boot** | Normal power-on, antenna or dummy load, RF monitor on | power latch holds, backlight, Home screen within ~5 s; no reset loop | no boot, reset loop, emission | off; `Restore-Dm32Stock.ps1` (route A works whatever the app does) |
| **3 Display** | Look at Home, menus, status bar | text readable, no garbage, backlight steady | garbled or blank screen with a running radio (note it, the image may still be fine: continue only with the debug link answering) | as 2 |
| **4 Buttons** | Every key, the encoder, side keys; **PTT once** | menus react; PTT shows a refusal, nothing on the RF monitor | a key does nothing (note), any emission (**stop**) | as 2 |
| **5 Flash init + calibration** | `py C:\dm32\RadioFoundry\tools\rfoundry_debug.py --port COM4 version`, then `... diag` (reads) | `board=DM-32UV`; `flash 852018`; `cal factory`; `txc` equals stage 0b's | `cal none`, another flash ID, or `txc` differs | as 2; compare a new data-flash read with `read1` only if asked |
| **6 RF hardware ID** | the same `diag`: the `rf` field | `rf A` expected (an NRF-049 radio that received normally; inference, `hardware-dm32.md` 8.10); `rf B` is fine too, record it | `rf -` (no synthesizer lock: the image refuses TX anyway, but receive will not work): stop | as 2 |
| **7 RX-only** | `windows-kit\LAB_RX_ONLY_TEST_GUIDE.md` steps 5 and 8: FM receive on both bands; then PTT, SMS, emergency key, radio check once each | audio, RSSI, squelch; every transmit attempt refused, **nothing on the RF monitor** | any emission | as 2 |
| **8 DMR Tier II** | the guide's step 6: a conventional DMR signal from the lab | `tk` climbs, voice/data counters move; silent audio (no codec) | reset, crash record | as 2 |
| **9 DMR Tier III** | the guide's step 7, **only at the authorised site / lab system**, listen only | CAMPED, follows grants, returns to the TSCC; `sent 0`; nothing on the RF monitor | `sent` > 0, any emission | as 2 |
| **10 Endurance** | the guide's step 9 (1 h, then 8 h) | thresholds of the guide | reset, crash, a threshold | as 2 |
| **11 Back to stock** | `Restore-Dm32Stock.ps1 -Port COM4`, radio off, `Test-Dm32Progmem.ps1 -Port COM4 -Against backup` | `[PASS] identical`; stock boots and receives as before | differs | rerun; `-Fallback` (route B) only if route A cannot load |

## Attempt log

| Date | Stage | Result |
|---|---|---|
| 2026-12-03 | 1 (owner, plain upstream `stubtool --write-app`) | **stopped before writing**: upstream's first-stage check refused (research/17); boot ROM, stub, CONFIG dm32 and `C84014` all succeeded; nothing written. Fixed by `tools/dm32-stubtool.py`; stage 0c must be rerun |

| 2026-12-03 | 1 (owner, `Install-Dm32LabImage.ps1` through `dm32-stubtool.py`) | **PASS** (tool): 107/107 sectors, CRC; `Test-Dm32Progmem -Against installed` identical |
| 2026-12-03 | 2 Boot | **PASS** (observation + debug link answered) |
| 2026-12-03 | 3 Display, 4 Buttons | **PASS** (owner observation). PTT refusal under an RF monitor: not yet |
| 2026-12-03 | 5 Flash init + calibration | **PASS** (firmware-reported: `flash 852018`, `cal factory`; `uo 0`) |
| 2026-12-03 | 6 RF hardware ID | **`rf A`** (firmware-reported) |
| 2026-12-03 | 7 RX-only | FM receive PASS (observation); **the instrument part is NOT RUN** (RF_MONITOR_PLAN.md) |
| 2026-12-03 | 8 DMR Tier II | **PASS** for conventional voice on VFO (firmware-reported counters, research/18 §3) |
| — | 9 Tier III, 10 Endurance, 11 Back to stock | NOT RUN |

## After the experiment

- Copy the logs and the lab log to the private backup copies. **None of them goes into Git** (the README of
  `windows-kit`).
- What may be reported publicly: which stages passed, the `rf` letter, `flash 852018` init result, the image's
  SHA-256. Never the dumps, the calibration page, `txc` or the band tables.
- A stage that passed becomes VERIFIED in DEVICE_PROFILE.md and research/10 with the date and the log name; a stage
  not run stays NOT RUN.
