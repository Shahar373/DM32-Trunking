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
| Endurance (1 h, 8 h), stack and heap at run time | NOT RUN | `Measure-Dm32Runtime.ps1` not yet run (research/19) |
| Return to stock after the install | NOT RUN | the way back is prepared (route A) but not exercised |
| AMBE+2 audio | NOT APPLICABLE yet | no codec installed (research/20) |

## 5. Why the firmware's "TX 0 ms" is not the RF proof

The 0 ms comes from the same firmware whose behaviour is under test: a fault in the transmit gate would also be a
fault in what counts it. Research/09 removed the keying code from the image and checked the linked ELF
(`check-no-rf.sh`), which is strong static evidence; the remaining gap is physical — a PA bias, a stuck GPIO or a
spurious oscillation is only visible on an instrument. Gate G4.2 stays open until the external measurement of
hardware/RF_MONITOR_PLAN.md is recorded.
