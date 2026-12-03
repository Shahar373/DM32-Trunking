# 18 — Physical validation of the lab RX-only image on the DM-32UV

Run by the owner on 2026-12-03 on the project's DM-32UV, after the board-aware front end of research/17. Image
`rx-only-lab`, SHA-256 `d66e63a6…` (hardware/install-kit/MANIFEST.txt). The logs stay private. This page records
what was reported and **how each result is known**; the project container saw none of it directly.

## 1. Kinds of evidence

| Kind | Meaning | Label used |
|---|---|---|
| **T**: tool on the radio | a tool with a pass/fail rule ran against the radio (CRC, full-flash comparison, debug-link reply) | VERIFIED (owner, tool) |
| **F**: firmware's own reading | a value the running firmware measured about itself and reported over the debug link (counters, RSSI, its own TX timer) | VERIFIED (owner, firmware-reported) — says what the firmware saw, not what the air saw |
| **O**: observation | the owner looked or listened | VERIFIED (owner, observation) |
| **N**: not measured | no instrument and no run yet | NOT RUN / UNKNOWN |

## 2. Installation and start-up

| Item | Result | Kind |
|---|---|---|
| Install through `tools/dm32-stubtool.py` (route A, research/16–17) | 107/107 sectors written, each CRC read-back PASS, final CRC pass PASS | T |
| `Test-Dm32Progmem.ps1 -Against installed` (whole 1 MB vs `expected_progmem.bin`) | PASS: identical | T |
| The board-aware decision of research/17 on the real radio | worked: the vendor entry word was overwritten, nothing else outside 0xC000..0x77000 changed (shown by the full comparison) | T |
| The Baofeng bootloader starts an image that does not begin with `2C 11 01 C0` | yes: RadioFoundry booted (research/17 §7 open question closed for this radio) | T + O |
| RadioFoundry boot | PASS | O (screen) and T (the debug link answered) |
| Debug link (`rfoundry_debug.py version`) | PASS | T |
| Data flash init, Puya `852018` (research/14) | PASS (`diag`: `flash 852018`) | F |
| Factory calibration | PASS (`diag`: `cal factory`) | F |
| RF section | **A** (`diag`: `rf A`), as inferred in DEVICE_PROFILE §3 | F |
| UART overruns | `uo 0` | F |
| Display, buttons, menus, VFO | PASS | O |
| FM reception | PASS | O |

## 3. DMR receive, conventional (Tier II), VFO

The owner received a DMR signal on a VFO frequency. Values read from the firmware over the debug link:

| Counter | Value | Kind | Reading |
|---|---|---|---|
| RSSI during reception | −41 dBm | F | a strong, close signal; the firmware's estimate from the factory calibration, not an instrument reading |
| `tk` (sync / time-keeping counter) | 308 | F | the receiver tracked TDMA bursts |
| Voice headers | 8 | F | |
| Voice bursts | 139 | F | |
| Terminators | 1 | F | one call ended with a terminator; the other likely ended by loss of carrier or timeout (inferred) |
| Calls received | 2 | F | |
| Voice frames | 417 | F | = 139 × 3 AMBE frames per burst: consistent |
| Lost voice frames | 0 | F | |
| CRC errors | 0 | F | |
| TX duration | 0 ms | F | the firmware's own transmit timer; **not** proof that nothing was radiated (§5) |
| Codec | absent | F | as built: calls decoded and counted, audio silent |

So: the DM-32UV running the lab image receives conventional DMR on the air, with clean framing. Status of **DMR
Tier II receive (voice, VFO): VERIFIED (owner, firmware-reported)** for this signal. Not covered: data/SMS, CSBK,
repeater talk-around timing, a colour-code mismatch, weak signals.

## 4. What this does not show

| Claim | Status | Why |
|---|---|---|
| The radio emits nothing at any time (RX-only on air) | **NOT VERIFIED** | no external RF instrument was reported; the firmware's 0 ms is self-reported (plan: hardware/RF_MONITOR_PLAN.md) |
| PTT, SMS, emergency, radio check refused on air | NOT RUN with an instrument | |
| DMR Tier III (camping, grants, follow) | NOT RUN | needs an authorised Tier III system (hardware/TIER3_LAB_PLAN.md) |
| Capacity Max / Capacity Plus interoperability | NOT VERIFIED | no such system tested (research/13) |
| Endurance (1 h, 8 h) | NOT RUN | a short run-time baseline passed (§6); the long runs are research/19 R2-R3 |
| Return to stock after the install | NOT RUN | the way back is prepared (route A) but not exercised |
| AMBE+2 audio | **VERIFIED (owner: tool, firmware-reported, observation)** | §8: codec dm32-049 installed and running, clear audio |

## 5. Why the firmware's "TX 0 ms" is not the RF proof

The 0 ms comes from the same firmware whose behaviour is under test: a fault in the transmit gate would also be a
fault in what counts it. Research/09 removed the keying code from the image and checked the linked ELF
(`check-no-rf.sh`), which is strong static evidence; the remaining gap is physical — a PA bias, a stuck GPIO or a
spurious oscillation is only visible on an instrument. Gate G4.2 stays open until the external measurement of
hardware/RF_MONITOR_PLAN.md is recorded.

## 6. Run-time baseline and Tier III watch (owner, 2026-12-03, lab image without codec)

Read over the debug link with the kit's read-only scripts (`Measure-Dm32Runtime.ps1`, `Watch-Dm32Tier3.ps1`). All are
the firmware's own readings (kind F).

| Reading | Value | Threshold / note |
|---|---|---|
| Tasks | 11, untracked 0 | untracked 0: PASS |
| Least free stack, any task | 460 B | ≥ 64 B: PASS. The static check's worst paths (idle 120 B) include the overflow hook's crash capture, which did not run |
| Audio task free stack | 5,820 B | without a codec the audio task never enters it: the static 4,096 B codec allowance is unused here |
| RTOS heap least free | 4,960 B | ≥ 2,048 B: PASS |
| Watchdog: idle task's longest absence | 275 ms | the CPU-load proxy; far below the watchdog timeout |
| Crash record | `crash.valid 0` | PASS |
| DMR received calls / voice frames / lost | 5 / 648 / 0 | as §3 |
| Reported TX | 0 | firmware's own timer (§5) |
| UART overruns / line errors | `uo 0` / **`ue 7`** | see below |
| Tier III | `t3.built 1`, `t3.tx_built 0`; watcher: 45 snapshots, no TX indicator | the engine is in the image and cannot transmit; no system was staged (state off) |

**`ue 7`**: `ue` counts characters UART0 flagged (overrun, parity, framing, break; `platform/hrc7000/uart.c`). On the
DM-32UV the PTT key shares UART0's receive line on the K1 jack: a real press holds the line low and is read as a break
or framing error, "one flagged character" per 3 s press (upstream `docs/spec/hardware-dm32.md` 6.2). The owner pressed
PTT during the refusal tests, and plugging the programming cable can flag a character too. So 7 is most likely those
presses, not a link fault; `uo 0` and the clean debug-link traffic agree. **Status: explained by inference, to be
confirmed**: `Test-Dm32CodecRuntime.ps1 -PttUe` reads `ue`, asks for three PTT presses and reads it again (+3 expected).

Endurance (1 h, 8 h): still NOT RUN. External RF measurement: still NOT RUN.

## 7. Codec install, offline on the owner's Windows PC (owner, 2026-12-03, commit `7bb9443`)

Kind T (owner-reported, run on the owner's PC with the owner's files). **Nothing was written to the radio.**

| Step | Result |
|---|---|
| `Test-Dm32Tools.ps1` | PASS |
| Codec-merged image SHA-256 against CODEC_MANIFEST.txt | PASS |
| `Test-Dm32CodecReady.ps1`: every technical check | PASS; the only missing item is `FLASH-APPROVAL-CODEC.txt` (expected) |
| Rehearsals a-f (install, interrupted install + rerun, refusal over stock, RX-only recovery, return to stock, reinstall) | all six PASS |
| Expected program flash after the codec install, and after the RX-only recovery | generated |
| Sectors the codec install would write | 131, all at or above 0x77000 |
| Bootloader and application sectors | unchanged in every rehearsal |

131 = 107 sectors of stock leftovers made 0xFF (0x77000..0xE1FFF; the rest of the padding already 0xFF in this flash)
plus the 24 slot sectors: consistent with research/23 §2 (on the synthetic CI flash the count differs because its
padding is random). The run also found that `Test-Dm32CodecRuntime.ps1` expected `codec=none` where the radio reports
`codec=absent`: fixed with the review of research/23 §7. Next: the RF measurement (both bands) and the `-Expect none`
baseline with the corrected scripts, then the codec approval.

## 8. Codec image installed and running (owner, 2026-12-03)

The codec-merged image (SHA-256 `658c180f…3377b1`, CODEC_MANIFEST.txt) was installed with `Install-Dm32CodecImage.ps1`
under its own written approval (research/23). RX-only is unchanged: the application sectors are the lab image's.

| Item | Result | Kind |
|---|---|---|
| Codec install | 131/131 sectors written, 23 s (route A, `--keep-below 0x77000`) | T |
| `Test-Dm32Progmem.ps1 -Against codec` (whole 1 MB) | PASS: identical to `expected_codec_progmem.bin` (bootloader, application, padding, slot) | T |
| Firmware boot | PASS | T + O |
| `version codec=` | `dm32-049` (the slot carved from the NRF-049 stock file, as CODEC_MANIFEST's codec-id) | F |
| `dmr.codec` | 1 | F |
| DMR conventional receive | 5 calls, 198 voice bursts, 594 voice frames (= 198 × 3), 0 lost, 0 concealed, 0 CRC errors | F |
| Audio | clear, excellent DMR audio from the radio's own speaker | O |
| Audio task free stack | 3,700 B (5,820 B without the codec: the codec path used 2,120 B more) | F |
| RTOS heap least free | 4,960 B (unchanged from §6) | F |
| Watchdog: longest idle gap | 284 ms (275 ms without the codec) | F |
| Crash records | 0 | F |
| Transmit counters reported by the firmware | 0 | F |

So: **DMR voice decoding with the owner's NRF-049 AMBE+2 codec on the DM-32UV running RadioFoundry: VERIFIED (owner)**,
the first time this codec profile ran on a radio as far as this project knows (upstream had no NRF-049 run, research/20).

Still open: the **external RF measurement of the codec-enabled image** (research/23 §6 step 3; RF_MONITOR_PLAN.md,
both bands): the "0" transmit counters are the firmware's own and do not show what the air saw. Endurance with the
codec (1 h, 8 h). Tier III and Capacity Max are untouched by this result and stay **NOT VERIFIED**.

**Stable baseline.** This installed state is the project's working baseline: `hardware/install-kit/BASELINE.md` lists
the three images and their hashes; `tests/tools/test_baseline.py` fails if a manifest drifts from it.
