<!-- SPDX-License-Identifier: MIT -->

# Phase 10.8: HR_C7000 deep receiver investigation

| Item | Value |
|---|---|
| Question | Why does the HR_C7000 on the DM-32UV find sync and the CC on a Tier III control channel, yet fail the CRC on almost every control burst (29e §15)? |
| Method | The pinned upstream's register record and driver (`docs/spec/modem-hrc7000.md`, `drivers/modem/hrc7000/`), the sibling boards' hardware pages (same SoC), size builds of diagnostic variants, and an independent 4FSK model and analyzer run on synthetic ETSI signals |
| Status | **No root cause claimed.** Source inspection and simulation only. The physical CRC failure is **not** resolved |
| Base | repository `74192ee` + this phase; upstream `a8941a69` (pinned, unmodified); overlay patches 0001-0010; installed on the radio: `31278dd3` (Phase 10.3) |

Nothing was flashed or transmitted. No network was captured. Only synthetic signals with invented identities were
used. Strict CRC, every RX-only protection and the 111-sector window are unchanged.

## 1. Summary

- The DM-32UV's HR_C7000 receives in **AF mode**: the FD6818's FM discriminator output goes into the modem's AF ADC.
  The datasheet says AF mode has **no frequency offset compensation**. A carrier error, an AF ADC bias error or a DC
  shift on the AF path reaches the 4FSK decision levels unchanged.
- DMR's sync words are all outer symbols (±3) and balanced. A correlator does not see a DC shift. The slot type has
  Golay(20,8) (3 errors corrected). The info bits have BPTC (about 1 error per row or column). A decision-level shift
  therefore breaks the CRC long before it breaks sync or the slot type.
- The synthetic model reproduces the radio's signature with a standard sender: a fixed-threshold slicer with a
  600 Hz center error gives sync 32/32, slot type 29/30, CRC 1/29, residuals scattered (class "other"). AF clipping
  at ±1500 Hz gives slot type 30/30, CRC 0/30. An adaptive decoder on the same signals passes 30/30.
- AC coupling turns a burst's own DC content into an offset. A C_ALOHA with zero fields carries a DC content of +0.40
  level steps (about +256 Hz) and a 20 Hz high-pass shifts it by -253 Hz. A balanced payload shifts by -14 Hz. CSBKs can
  therefore fail where voice bursts, closer to balanced, still pass.
- **DAC C** (the third SoC DAC) is written 1762 once at init on the DM-32UV and documented there as "unknown analog
  control". On the RT10, the same SoC, DAC C is the modem's AF ADC bias. There 1762 gave 0.83-0.86 AMBE bits corrected
  per frame and 1850 gave 0.05. The RT10 writes 1850 in DMR, the DB25-D 1780 at each receive set-up. The DM-32UV keeps
  1762. **Lead, not proof**: the DM-32UV's routing of DAC C is not confirmed.
- The DM-32UV already has a **Freq trim** setting (Settings > Advanced, ±10 ppm, 0.1 ppm steps). It programs the
  FD6818 at f × (1 + trim): about 45 Hz per step at 451 MHz. A trim sweep moves the receive center with the installed
  image: no new firmware, no flashing (matrix case P13).
- High RSSI and failed soft combining do **not** rule out the RF path. A displayed -41 dBm is the uncalibrated FD6818
  reading, and strong signals can overload. Combining cannot fix a systematic decision-level error, so its failure
  fits a center or level fault as well as a non-standard sender. H2a is reopened. H4 is no longer "the most
  consistent".
- The discriminator tap (`CONFIG_AIR_RAW`) does not fit the window as is (+30,276 B with NXDN). It fits with
  46,804 B to spare when ten non-receive features are switched off (407,852 B). Such an image is lab-only, needs its
  own review and approval, and is **not prepared**.

## 2. Receive architecture and data flow

```
antenna ─ LNA (band GPIO) ─ FD6818 (synthesizer at f×(1+trim), IF filters, FM discriminator, AFC reg 0x73, DC filter 0x7E)
        └─ discriminator AF ─► HR_C7000 AF ADC  P input
                                AF ADC  N input ◄─ bias: DAC C (DM-32UV 1762, routing unconfirmed) or SIG_CENTER b15:0 (0 on DM-32UV)
           AF gain RF_MODE b23:16 = 0x26 (2.375) ─ phase averaging (b25) ─ RX IQ invert (b15) ─► PHASE_OUT (0x128, never read)
           4FSK demodulator (no offset compensation in AF mode) ─ symbol timing (RF_RECV_DELAY 0x36B0)
           sync correlator (BS data/voice words, THRESHOLD 0x0978786F, dynamic threshold b12) ─ RECV_INFO_COUNT (0x164, never read)
           CACH Hamming(7,4) ─ slot type Golay(20,8) ─ BPTC(196,96) ─ CRC-16 with the type's mask (0x364-0x36C)
           RX_TYPE_INFO (0x390): data type 11:8, sync, slot, CRC16 b26, Golay b29 ─ RX RAM 0x00: 12 octets; soft values 0x48+
        └─ IRQ ─ hrc7000_dmr.c rx_burst() ─ event queue (24) ─ dmr_glue soft combining ─ dmr_call (CC filter) ─ t3_tap
           ─ t3_rx_diag (0009/0010) ─ t3_ms_rx: settle, standard CRC (TS 102 361-1 B.3.12), parse, HUNT → CAMPED
```

| Stage | Where | What decides it | Visible to the CPU | Verified on the DM-32UV |
|---|---|---|---|---|
| Synthesizer, LNA | FD6818, band GPIOs | channel, Freq trim | RSSI 0x67, noise 0x65 | tuning yes; RSSI uncalibrated (29e §6) |
| Discriminator, AFC, DC filter | FD6818 | set-up A (fd6818.c): 0x73 (AFC) never written; 0x7E = B03F (DC filters at 15 Hz, receive use inferred) | no | no |
| AF ADC bias | HR_C7000 + DAC C? | DAC C 1762 at init; SIG_CENTER RX bias 0 | RSSI_BIAS b15:0 (never read) | no |
| AF level | HR_C7000 | AF gain 2.375 | PHASE_OUT (never read) | no |
| 4FSK decisions, timing | HR_C7000 | not documented beyond the registers | FSK error in RECV_INFO_COUNT (never read) | no |
| Sync | HR_C7000 | THRESHOLD, dynamic threshold | `diag` counts | yes: bursts are deframed (29e §15) |
| Slot type, CACH | HR_C7000 | Golay, Hamming | data type, b29 | yes: CC filter passes; types classified |
| BPTC, CRC | HR_C7000 | standard masks | b26, 12 octets, soft values | **CRC fails on ≥ 98% of control bursts** |
| Software check | radio core | ETSI CRC again | `t3.crc_bad`, `t3rx.*` | yes: fails at the same rate as the chip |

## 3. HR_C6000 against HR_C7000

From the upstream records (`modem-hrc6000.md`, `modem-hrc7000.md`) and the sibling boards' hardware pages.

| Item | HR_C6000 boards | HR_C7000 (DM-32UV) | Consequence |
|---|---|---|---|
| Receive input | **IF** from the AT1846S (register 0x01 = 0xF0: IF RX) | **AF**: the FD6818's discriminator output into the AF ADC | the C6000 demodulates FM itself; the C7000 trusts the RF chip's audio |
| Frequency offset compensation | in the IF demodulator path (RX_IF_FREQ applies) | none in AF mode ("RX_IF_FREQ applies to IF mode only") | a carrier or DC error is a decision-level error on the C7000 |
| Spectrum inversion | register 0x01 b6 swaps I/Q, per band | RF_MODE b15 RX IQ invert, set | inverted 4FSK makes a data sync read as voice sync on both; DMR works, so polarity is right |
| AF bias | not applicable | AF ADC N input from a DAC output or SIG_CENTER | a bias error moves the PHASE_OUT center = an offset |
| Host | separate MCU, U_SPI | the same SoC (C-SKY core + modem), memory-mapped | modem registers readable in principle; the debug link window stops at 0x1100005F |
| CRC flag | per burst | RX_TYPE_INFO b26 (CRC-16), b29 (Golay) | identical meaning on both |
| Soft values | 6-bit, two's complement (5.8) | the C6000 format at RX RAM 0x48 | `soft_stage` does not check b18 |
| Discriminator copy | FM receive RAM (`air_tap`) | FM receive copy with the band-pass off (modem-hrc7000.md 10.1) | the C7000 tap shows what its demodulator gets |

## 4. Receive initialization against the documentation

| Register | DM-32UV value | Documentation | Siblings | Status |
|---|---|---|---|---|
| WORK_MODE 0x100 | 0x6E (Tier II, timeslot, L2, repeater bit, aligned) | documented bits | same | documented; the repeater bit's effect on CSBKs is not |
| RF_MODE 0x104 | 0x03269860 | documented bits | DB25-D and RT10 use AF gain **0x4C** | AF gain 2.375 against siblings' 4.75: level unverified |
| RF_MODE b12, b11 | dynamic sync threshold; dual PHY | documented; b11 effect open (open question 7) | | open |
| SIG_CENTER 0x108 | TX bias from calibration, RX bias 0 | "AF bias through SIG_CENTER" (document 1) vs "a DAC biases N" (document 2) | | the two documents disagree |
| THRESHOLD 0x120 | 0x0978786F | fields documented, value has no source | | undocumented origin |
| RSSI_BIAS 0x11C | 0x1381 written | read-only per datasheet | | the write has no expected effect |
| PHASE_OUT 0x128 | not read | ±1300 expected at -47 dBm | another board: +1216 / -1149 | never read on the DM-32UV |
| RECV_INFO_COUNT 0x164 | not read | sync errors, FSK error / EVM | | never read |
| 0x168 | 0x14 | undocumented ("REG_X06") | | undocumented |
| 0x370-0x37C | 0xF0, 0x1FF, 0x10F, 0 | undocumented | | undocumented |
| b31 sync enables (0x144, 0x148) | set | undocumented bit | | undocumented |
| RF_RECV_DELAY 0x1B4 | 0x36B0 (1.4 ms) | 2000 (0.2 ms) in AF mode | | contradicts the datasheet; voice works |
| Masks 0x364-0x36C | 0xA5A5 / 0xAAAA / 0xCCCC | standard; reset values wrong, overwritten | same | correct by source; the bench checks it (P2) |
| DAC C | 1762, once | DM-32UV: "unknown analog control" | RT10: AF ADC bias, 1850 in DMR; DB25-D: 1780 per receive set-up | **lead** |
| FD6818 0x73 (AFC) | set-up A never writes it | | set-up B writes 0x6681 (AFC on, about 550 Hz); siblings turn AFC off for DMR | the AFC state in DMR is undefined |
| FD6818 0x7E | B03F | DC filters at 15 Hz | | receive use inferred |

## 5. Sync, slot classification, FEC, RX RAM and error reporting

| Function | Finding | Basis |
|---|---|---|
| Sync | Correlation against the programmed words, thresholds in 0x120. DMR syncs are 24 symbols, all ±3, 12 positive and 12 negative: a DC shift adds the same amount to every product and cancels | standard (361-1 Table 9.2) + model |
| Sync, hard vs soft | Unknown inside the chip. In the model the hard-decision exact match fell to 1/32 at a 600 Hz center error while the sign match stayed 32/32 | model (S9) |
| Slot type | Golay(20,8), 3 errors corrected, in the chip; a failure sets b29 | documented |
| CACH | Hamming(7,4), AT/TC/LCSS in RX_TYPE_INFO | documented |
| BPTC(196,96) | in the chip, strength undocumented. The model's iterative row/column Hamming corrects 3 spread errors (corpus `fec_3bit_spread`) | documented + corpus |
| CRC | CRC-16 with the type's mask; b26 on failure. The software recomputes it (strict) | documented + host tests |
| RX RAM | 12 octets from 0x00 (10 + CRC 2); soft values from 0x48; octets 0-8 verified by voice LC on air, octets 10-11 never verified on this chip | 29e §4 |
| Error reporting | b26 / b29 per burst; RECV_INFO_COUNT sync errors and FSK error (never read); PHASE_OUT (never read) | documented |
| Soft combining | `soft_stage` keeps failed control bursts' soft values; 998 combined, 202 changed a payload, none passed (29e §15.3) | measured |

Soft combining helps only when the copies are the same message and their errors are independent. It cannot help when
the error is the same in every copy (a decision-level shift, clipping) **or** when the copies differ (a C_ALOHA or
C_BCAST whose fields change). Its failure supports "systematic", not "non-standard sender".

## 6. Confirmed assumptions and undocumented behavior

| Assumption | State | Basis |
|---|---|---|
| The chip fails the CRC itself (not the driver or the software) | **confirmed by measurement** | 29e §15: chip flag 20.2/s, software 18.8/s |
| Sync and the CC work on the control channel | confirmed by measurement | `C` 19.3/s deframed, CC filter passes |
| Spectrum polarity is right | confirmed indirectly | conventional DMR works; inverted 4FSK would read data syncs as voice syncs |
| The masks are the standard ones | confirmed by source | `hrc7000.c` writes 0xA5A5 / 0xAAAA / 0xCCCC |
| AF mode has no offset compensation | documented (datasheet), not measured | modem-hrc7000.md |
| DAC C is the AF ADC bias on the DM-32UV | **unconfirmed** | true on the RT10 (same SoC); the DM-32UV routing not traced |
| The FD6818 AFC is off in DMR | **unknown**: 0x73 is never written in set-up A | source |
| The 15 Hz DC filters act on receive | inferred | register value only |
| THRESHOLD, 0x168, 0x370-0x37C, b31 sync enables | undocumented | |
| RF_RECV_DELAY 0x36B0 against 2000 | contradicts the datasheet; works for voice | |
| The discriminator copy carries DMR 4FSK whole on the DM-32UV | not measured (modem-hrc7000.md 10.4) | P25/NXDN checked on one HR_C7000 radio |

## 7. Signal mechanisms (synthetic model)

`tools/dmr-tscc-synth.py` (standard TSCC from the ETSI texts) with impairments; `tools/dmr-4fsk-analyze.py` as the
independent receiver. Adaptive = levels from k-means on each capture; fixed = thresholds at 0 and ±1296 Hz, as a
receiver without offset compensation. Results from `hardware/lab-kit/results/verify-simulation-numpy.csv`.

| Case | Impairment | Slicer | Sync exact / sign | Slot type | CRC | Residual class |
|---|---|---|---|---|---|---|
| S1 | none | adaptive | 32 / 32 | 30/30 | 30/30 | |
| S8 | +600 Hz, C/N 20 dB | adaptive | 32 / 32 | 30/30 | 30/30 | |
| **S9** | +600 Hz, C/N 20 dB | **fixed** | **1 / 32** | **29/30** | **1/29** | other (28) |
| **S10** | AF clip ±1500 Hz (tap) | fixed | 0 / 32 | 30/30 | **0/30** | other (30) |
| S11 | 20 Hz HPF, MS address 0 | adaptive | 32 / 32 | 30/30 | 30/30, offset -253 Hz | |
| S12 | 20 Hz HPF, balanced MS address | adaptive | 32 / 32 | 30/30 | 30/30, offset -14 Hz | |
| S13 | ADC overdrive (+12 dB) | adaptive | 32 / 32 | 30/30 | 30/30, clipping flagged | |
| S14 | C/N 8 dB (noise) | adaptive | 6 / 24 | 19/22 | 5/17 | other |

Reading the table:
- A **center error** or **clipping** with fixed decisions gives the radio's signature: sync and slot type pass, the
  CRC fails, residuals scattered.
- **Noise** gives a different one: sync and slot type fail with the CRC. The radio's 62% deframed with ≥ 98% CRC
  failure is not a noise pattern.
- **AC coupling** depends on content. Alone it leaves 400 Hz of the 648 Hz margin. Added to a carrier or bias error,
  it decides which bursts fail.
- The non-standard sender (H4) predicts **one constant residual**. Center, level and clipping faults predict
  **scattered** residuals. The 0009/0010 counters (`t3rx.res_*`, `res_same`) separate the two on the radio.

## 8. The AIR_RAW discriminator path

| Item | Finding |
|---|---|
| What it reads | the HR_C7000's FM receive copy with the RF chip left in DMR: the band-pass off, 8000 samples/s, 16-bit, one channel, 0-3000 Hz, counts per kHz unknown (modem-hrc7000.md 10.1) |
| How | `rfoundry_debug.py air tap` (debug link `DL_AIR_OP_TAP_START/READ/STOP`); the slot engine halts while the tap runs |
| What it can separate | the signal at the demodulator input (center, deviation, clipping, AC coupling) against the chip's decisions. The PC decodes it with `dmr-4fsk-analyze.py --format s16 --rate 8000` (cases S10-S12, S15) |
| What it cannot | the chip's internal decisions, timing and thresholds; and whether the copy is complete for DMR on this radio is itself unmeasured |
| Transmit parts | the same command group has `OPEN`, `TX_DATA` and key commands. In the lab build `key_tx()` returns false and `tx()` is 4 bytes calling nothing; `check-no-rf.sh` passes on every diagnostic variant below |
| Build rule | upstream allows `CONFIG_AIR_RAW` only with an air-framed mode (P25 or NXDN) and the debug link |

## 9. Minimal diagnostic build size

Measured with the manual build of the sysmgr configuration (`dmr-minimal` + `rx-only-lab` + `rx-only-sysmgr`, overlay
at 0010). Window: 454,656 B (111 sectors). Every variant: 0 warnings; `check-no-rf.sh` PASS on base, NXDN + AIR_RAW
and the minimal NXDN + AIR_RAW.

| Variant | Switches added | Flash (B) | Against the window | RAM sections vs base |
|---|---|---|---|---|
| base (0010) | | 454,292 | 364 left | |
| NXDN + AIR_RAW | `NXDN=y NXDN_SCRAMBLER=n AIR_RAW=y` | 484,568 | **29,912 over** | +3,616 (ramfunc +2,108, bss +1,472) |
| P25 + AIR_RAW | `P25=y P25_TRUNK=n AIR_RAW=y` | 506,220 | 51,564 over | |
| minimal (no tap) | `GPS DMR_GPS DMR_LRRP DMR_ARS DMR_SMS ZONE_SHARE SCAN VOX DMR_PRIVACY CONTACT_EDIT =n` | 377,256 | 77,400 left | -14,152 |
| **minimal + NXDN + AIR_RAW** | both sets | **407,852** | **46,804 left** | -10,540 |

The NXDN + AIR_RAW increase by object (sizes before section garbage collection: 33,006 B against 30,276 B in the
image): `hrc7000_air.o` 3,758, `air_softmodem.o` 3,752, `air_framer.o` 3,266, `debuglink_air.o` 3,228, the NXDN and
FEC objects about 13.4 KB, the session, glue, menus and views about 5.6 KB. A tap without NXDN would need an
overlay patch to the feature rule (the tap itself does not use a framer). It is estimated well under 10 KB, still more
than the 364 B left without the minimal switches.

The switches the minimal variant turns off are services the receive test does not use. None is a safety check:
`RFOUNDRY_LAB_NO_RF`, `DMR_TRUNK_TX=n`, the watchdog, the crash log and the fault trace stay.

Cheaper diagnostics, not built:

| Option | Cost | What it gives | Status |
|---|---|---|---|
| Freq trim sweep (installed) | 0 B, no flashing | the CRC pass rate against the receive center, 45 Hz steps | **available now** (P13) |
| A read-only debug-link window on 0x1100011C-0x1100012B and 0x11000164-0x11000167 | two window entries, 24 B | PHASE_OUT max/min (center = their mean), the ADC bias, sync and FSK error counts | needs a patch and a check that the reads have no side effects (a peak hold may reset on read) |
| DAC C as a build constant (as `RT10_DMR_DAC_C`) | 0 B per image | the CRC pass rate against the AF bias | one image per value: each needs flashing and approval |
| Minimal + NXDN + AIR_RAW image | fits (46,804 B left) | the discriminator signal itself | needs review and approval; not prepared |

## 10. Offline 4FSK analysis tools

`tools/dmr-4fsk-analyze.py` (independent of the firmware's and SDRTrunk's code; ETSI texts only):

| Measurement | How |
|---|---|
| Symbol distribution | histogram of the four levels, centers, spread, outer/inner ratio (3.0 nominal), eye opening, MER |
| Frequency offset | mean of the four centers in Hz (IQ), or against the nominal deviation (tap) |
| Deviation | outer level against 1944 Hz |
| Timing error | symbol clock drift in ppm from the sync positions, tracked when over 20 ppm |
| Sync | both polarities, every 361-1 sync word, by sign (DC-blind, as a correlator) and exact; 144-symbol spacing |
| Per burst | TACT/TC alternation, slot type (Golay), BPTC with corrected-bit count, CRC class (`ok`, `no_mask`, `not_inverted`, `swapped`, `other_mask`, `other`) |
| BER against known vectors | `--expect synth` or a PDU: raw bit errors against the re-encoded expected burst |
| Slicer | adaptive (k-means) or fixed (a receiver without offset compensation) |
| Verdicts | families: saturation, modem configuration, noise, timing, sync, decoder or convention, signal |

Inputs: cs16, cu8, cf32 IQ (Pluto, RSP1B, SDRTrunk recordings) and s16, s8, f32, WAV real (the AIR tap). Outputs:
JSON and CSV with counts, levels and opcodes only, never a payload, a system code or a residual value. Runs without
numpy (slower). Tested: `tests/tools/test_4fsk_analyze.py` (13 tests), and through `tools/dm32-lab.py verify`.

## 11. Experiments that separate the hypotheses

| # | Experiment | Saturation (H2a/b) | Center/bias (H2c/e) | Level (H2d) | Modem config (H3) | Decoder/convention (H4) | Needs |
|---|---|---|---|---|---|---|---|
| E1 | `diag` line 5 sampled: b29 clear with b26 set | | | | | | installed image, read-only |
| E2 | Freq trim sweep ±1.5 ppm (P13) | flat | **peak away from 0** | flat or narrow | flat | flat at 0 | installed image, bench |
| E3 | level steps -110 to -30 dBm (P6) | **fails at the top** | | | | flat | bench |
| E4 | generator offset sweep ±900 Hz (P7) | | **margin asymmetric** | narrow margin | | | bench |
| E5 | deviation 0.8 / 1.0 / 1.2 and DC-content pair (P8) | | **ms_addr 0 fails first** | **deviation-dependent** | | | bench |
| E6 | valid / no_mask / flip on the same bench (P1, P2) | | | | **P1 fails: chip config** | P1 passes: the network differs | bench |
| E7 | residual classes and `res_same` (0009+) | scattered | scattered | scattered | scattered | **constant** | flashing 0009/0010 + approval |
| E8 | SDRTrunk on the RSP1B at the same time (P10) | | | | | both decode: the signal is standard | bench |
| E9 | PHASE_OUT / RSSI_BIAS read window | | **center ≠ 0** | **peaks clip or small** | | | new patch + flashing |
| E10 | DAC C images 1762 / 1800 / 1850 / 1900 | | **pass rate moves** | | | | new images + flashing |
| E11 | AIR tap on the bench signal | ADC clipping seen | offset measured | deviation measured | | | diagnostic image + flashing |

Order: E1 (now, read-only), then the bench without new firmware (E3-E6, E8, E2), then E7 with 0010, then E9-E11
only if the earlier ones point there.

## 12. SDRTrunk reference comparison

SDRTrunk demodulates in software with offset and balance tracking at each sync (29f §2). On the bench (P10) it runs
on the RSP1B at the splitter's monitor port while the DM-32UV receives the same signal. Strict comparison: SDRTrunk's
"Ignore CRC" off, and its learned-residual PASSED counted apart (29f §4). If SDRTrunk decodes a bench signal the
DM-32UV fails, the signal is standard and the fault is on the radio's receive path. Historical network figures
(98.32% PASSED) are not a simultaneous comparison.

## 13. What needs hardware, what source inspection gives

| Conclusion | Source / simulation | Needs hardware |
|---|---|---|
| The software CRC is correct | host tests, corpus | |
| The chip fails the CRC on the network | | measured (29e §15) |
| AF mode has no offset compensation | datasheet | the size of the center error |
| A center or level fault reproduces the signature | model | whether it is the cause |
| DAC C is the AF bias on the DM-32UV | RT10 page (other radio) | board trace or E10 |
| FD6818 AFC state in DMR | source: unset | register read (E9-like for the FD6818: `chip_reg` reads are allowed in the lab build) |
| The network's CRC convention | | E7 or E8 |
| The discriminator copy carries DMR whole | | E11 |

The FD6818's registers are readable now: `dm32_chip_reg` allows reads (writes refused in the lab build). The kit's
read-only guard does not list `chip` (`rfoundry_debug.py chip 0 REG`) among its commands; adding a read of 0x73 and 0x7E is a kit change for a
later phase, after review.

## 14. Updated hypotheses

| # | Hypothesis | Verdict | Change from 29e §15.4 |
|---|---|---|---|
| H1 | The engine's software check, the RX RAM layout or the driver's copy | **Not supported** | unchanged: the chip fails independently at the same rate |
| H2a | A weak or noisy signal | **Open, less likely** | was "Not supported". The -41 dBm is uncalibrated; failed combining does not prove a strong signal. The noise pattern (S14) fails sync and slot type too, which the radio does not show |
| H2b | Front-end overload, intermodulation, adjacent channel, multipath or simulcast delay spread | **Open** | unchanged; -41 dBm is high for a handheld front end (E3) |
| H2c | **new:** receive center error (carrier, reference, AF ADC bias DAC C) with no offset compensation | **Open, consistent with the data** | the model reproduces the signature (S9) |
| H2d | **new:** AF level or deviation scaling, clipping in the AF path (AF gain 2.375 vs siblings' 4.75) | **Open, consistent with the data** | the model reproduces it (S10) |
| H2e | **new:** DC filtering or AFC turning a CSBK's DC content into an offset | **Open** | explains CSBK-only failures with a sound chip set-up (S11/S12) |
| H3 | Chip configuration: undocumented registers, RF_RECV_DELAY, dynamic threshold, WORK_MODE | **Open** | unchanged; DAC C and AF gain moved to H2c/H2d |
| H4 | The sender is not a standard ETSI TSCC (CRC convention or mask, vendor variant) | **Open** | was "the most consistent with the data": a standard sender through a center-shifted slicer gives the same counters |
| H5 | RAS, authentication, access control | **Not a cause** | unchanged |
| H6 | The driver or the event queue loses or corrupts bursts | **Not supported** | `ov` 0; the chip's own flag rises |

No root cause is claimed. The next evidence is E1 (read-only, now) and the closed bench.

## 15. Regression results

See 29g §10: the same run covers this phase (host tests, tool tests, the overlay suite and the reproducible build).

## 16. GO / NO-GO

| Item | Verdict |
|---|---|
| Root cause | **not determined**; the physical CRC failure is not resolved |
| E1 `diag` line 5 sampling, read-only | **GO** |
| Closed-bench experiments with the installed image (P1-P8, P10, P12, P13) | **NO-GO** until the operator's written approval (29g §7) |
| Installing 0010 for E7 | **NO-GO** until the lab readiness review and a separate approval; no kit prepared |
| The minimal + NXDN + AIR_RAW diagnostic image | **NO-GO**: fits (407,852 B), but not reviewed and not prepared |
| The register-window patch (E9), DAC C images (E10) | **NO-GO**: design only; each needs a patch, its test and approval |
| Window expansion, CRC relaxation, RAS or access-control work | **NO-GO** (out of scope, not proposed) |
