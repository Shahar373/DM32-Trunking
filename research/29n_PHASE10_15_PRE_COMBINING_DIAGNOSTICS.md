<!-- SPDX-License-Identifier: MIT -->
<!-- Copyright (c) 2026 The DM32-Trunking Authors -->
# Phase 10.15: can the radio measure what 10.14 left open? Per-burst diagnostics before soft combining

Baseline: commit 5b8aef0 (Phase 10.14), overlay 29fce304 (Patch 0014) on pin a8941a69. The radio still runs
31278dd3 (Phase 10.3). Everything here is offline: source reading, host builds, synthetic data, mocked registers and
RX RAM. No flashing, no RF transmission, no new reception. CRC checks and acceptance policy are unchanged: no
production file is modified and no patch is added.

Evidence labels: **HOST_VERIFIED** (reproduced here from committed code and data), **OWNER_REPORTED** (given in the
Phase 10.15 brief; the data is not in this repository and was not re-examined here), **HARDWARE_NOT_VERIFIED** (an
assumption about the HR_C7000 that only a measurement on the radio can settle).

## 1. Summary

1. **The two 10.14 hypotheses give the same observation whenever the difference on air is a valid BPTC codeword.**
   Proven here line for line: a non-standard CRC convention (`crcmis`) and a standard CRC with a constant BPTC
   codeword added on air (`cwoffcrc`, non-zero only in the CRC octets) give *identical* diagnostic output, every
   context, group and total; a codeword with data bits too (`cwoff`) gives the same classes (0 corrections, 100 %
   CRC failure, one constant residual per group) with the content wrong. Correction count and residual constancy
   together do **not** separate them. This agrees with the owner's independent control (500 messages, OWNER_REPORTED).
   What they do separate: a constant inversion that is **not** a codeword (`fixnc`: 42–99 % decode failures, median
   26 corrections, against 0 for a CRC convention at good SNR) and noise (scattered residuals).
2. **The receive tap is copied without reading `save_soft_finish` (RX_TYPE_INFO b18).** `soft_stage()`
   (`hrc7000_dmr.c`) copies RX RAM 0x48+68 at the deframe interrupt for every control burst whose CRC failed; nothing
   checks b18. The same code is in 31278dd3 (installed) and 29fce304. HOST_VERIFIED through the production driver on
   both trees (§5.4): with the tap left from the burst before (b18 clear), a new CSBK B is replaced by the earlier
   CSBK A, which passes the standard CRC. **Whether b18 is ever clear at that moment on a real HR_C7000 is
   HARDWARE_NOT_VERIFIED.**
3. **A stale tap cannot explain the field failure, but it can distort the counters 10.13 and 10.14 reasoned from.**
   Under a convention the radio does not hold, a stale tap never makes a valid payload (0 in every run) but raises
   `changed`. At sigma 14 a 20 % stale share alone moves the counters from 0.811/0.092 to 0.784/0.167, on the field
   point (0.827/0.167). Under the standard CRC the combiner produces valid payloads with or without a stale tap (0.73
   of those taken), so `valid 0` in the field is not a stale-tap effect. The chip's own CRC flag, which fails in the
   field at the engine's rate (10.5/10.6), does not read the tap at all. **NET1's failure is not attributed to the
   driver.**
4. **`t3rx.res_same` misses a constant residual when groups alternate.** It compares a failure with the failure
   before, from any group. Two FIDs alternating ABAB, each with its own constant residual: `res_same` 0 of 1199; the
   per-group count finds every repeat (595/596, 596/597). Two data types under one convention give two residuals
   (each type has its own mask): global `res_same` 600 of 1199. A frequency change with the same convention keeps one
   signature on both frequencies. HOST_VERIFIED.
5. **What the existing path gives.** The installed image (31278dd3) already prints the **last raw RX_TYPE_INFO** on
   diag line 5, read at the same interrupt where the tap is copied: b18 can be *sampled* read-only, without a new
   build (it needs a new reception: a separate decision). Profile B adds the residual classes, the global `res_same`
   and the chip's error bits; it has no correction count, no tap freshness, no per-group residual and no frequency
   split. `CONFIG_AIR_RAW` halts the DMR slot engine while it runs (the chip leaves DMR for the FM receive copy), so
   it cannot measure the same bursts the engine decodes.
6. **Prototype built**: `p1015_diag.c`, a per-burst diagnostic before combining (corrections, Hamming distance to the
   decoded codeword, decode failure, tap freshness by b18 and by agreement with the chip, residual consistency per
   frequency/slot/type/FID, counts only, no payload and no residual value). 1,328 B of C-SKY code at -Os, 1,536 B of RAM.
7. **Decision (§9).** The existing path is not enough to decide. A diagnostic build can verify the tap and the
   counters' basis and can exclude a non-codeword inversion, but **cannot** separate a CRC convention from a constant
   codeword offset on air: no receiver can. The minimal independent measurement is a **known-content anchor**: the
   same radio on a standard signal of known content at the field channel (bench), plus a check that the field's own
   announced, non-protected values (the control channel's LCN or frequency) decode to what the owner's profile already
   holds. GO to prepare the diagnostic build offline; NO-GO to flash it without a separate decision.
8. No root cause is claimed. No production change, no Patch 0015.

## 2. Evidence: what is here and what is not

| Item | Source | Status here |
|---|---|---|
| 10.14 counters, models, NOT_IDENTIFIABLE | research/29m, data/29m | HOST_VERIFIED (10.14) |
| Pre-combining BPTC distance: median 9–12 (selected CRC-mismatch runs), 27 (selected fixed inversion) | brief | OWNER_REPORTED; the analogue here: median corrections 5 / 11 / 18 at sigma 12 / 14 / 16, 26 for a weight-16 inversion (§5.2) |
| Independent control: a constant corruption moved 500 messages to other valid codewords, 0 corrections, content wrong, CRC failed, constant residual | brief | OWNER_REPORTED; reproduced in kind by `cwoff` (§5.1) |
| Driver replay: `save_soft_finish` off and an old tap gave the earlier CRC-passing message in place of the new one, on 10.3 and after 0014 | brief | HOST_VERIFIED here independently, both trees (§5.4) |
| NET1 archive: six residual signatures by site and FID; site 1's held when its control channel moved 469.350 → 469.150 MHz | brief | OWNER_REPORTED. The archive is not in this repository (captures stay out of Git, research/captures/README.md) |
| 469.150 MHz missing from the documented control candidates; adding it fixed hunt coverage in replay; NET1 still failed CRC | brief | OWNER_REPORTED; the profile check is in §8.3 |
| 10.11 bench: the radio decoded 502–503 of 516 standard CSBKs (generator +3911 Hz) | 29j | lab, owner's bench |

## 3. Track 1: the receive path, burst report to soft combining

Source: `drivers/modem/hrc7000/hrc7000_dmr.c`, `hrc7000_dmr.h`, `core/dmr/fec/dmrSoftComb.c`,
`platform/hrc7000/dmr_glue.c`, `docs/spec/modem-hrc7000.md` 2.7 and 5.4 (overlay 29fce304; the same lines in
31278dd3 unless noted).

| Step | Where | What is read | Freshness and association assumed |
|---|---|---|---|
| 1 Deframe | system interrupt bit 3 → `rx_burst()` | `RX_TYPE_INFO` (0x390) once: error bits 30:24, AT, TC, LCSS, b19 chip slot, **b18 save_soft_finish**, PI, voice burst, data type, CC, sync | the word describes the burst just deframed; stored in `st.last_rx_type_info` (diag line 5 prints it; profile B also counts bits 30:24) |
| 2 Slot | `track_tc`, `slot_ts` | TC lock, chip slot | TC through a repeater, chip slot otherwise; a burst on the other slot of a locked call is dropped before staging |
| 3 Payload | `rx_burst` | RX RAM 0x00, 12 octets (CSBK) | the chip's hard decode of this burst; the chip's own BPTC, not modeled anywhere here |
| 4 Tap | `soft_stage()` | RX RAM 0x48 + 68, 196 bytes, 6-bit values | **"RX 0x48 holds the burst of the report being read, on either slot"** (spec 5.4, measured on air, not a datasheet statement). b18 is not read. Only for CSBK, MBC header/continuation, data header, CRC flag set, not transmitting |
| 5 Stage | `dmrSoftCombStage` | 2 stages, tag | `stale` counts a stage overwritten before the task took it: a queue race, **not** tap freshness. The field's `stale 0` says nothing about step 4 |
| 6 Take | task, `hrc7000_dmr_pop` → `dmrSoftCombTake` | the staged values, the chip's payload, slot from `burst->ts` | 29fce304: sums dropped when the receive context changes (`rx_restart`, a retune). **31278dd3: no context: sums cross a retune** (29l D1) |
| 7 Engine | `radio_sm.c` `t3_rx_diag`, `t3_ms` | the payload after combining; `crc_ok` stays the chip's | the engine checks the CRC itself; a replaced payload that passes is taken |

What is assumed and where it can be tested:

| Assumption | Testable on host | On the radio |
|---|---|---|
| A1 the tap holds the burst being reported | no: the chip is not modeled | b18 sampled (diag line 5, installed); counted against chip agreement (diagnostic build); bench with known content |
| A2 b18 means "the tap of this burst is written" | no | the datasheet names it "soft information stored"; its timing against the deframe interrupt is unmeasured |
| A3 tap slot = report slot | no | spec 5.4 measured it on one radio; the area follows b19 |
| A4 no sum crosses a frequency change | yes (29l, Patch 0014) | 31278dd3 lacks 0014: the field counters (998/202) came from a build where sums crossed retunes, e.g. a hunt between candidates |
| A5 the chip's payload is its decode of the same samples | no | chip agreement test (§4) on the radio |

`CONFIG_AIR_RAW` (29h §8): the tap session takes the chip over. The glue halts the slot engine (`dmr_glue.c`
`hrc7000_dmr_halt` before the session; the session lives in the engine's queues), sets WORK_MODE 0x80 and the FM
receive copy (spec 10.1). While it runs there is no deframe, no RX_TYPE_INFO and no tap. So it stops the DMR engine
for the duration, and its samples cannot be matched to the engine's bursts. It also needs NXDN or P25 to build and
does not fit the 111-sector window except in the "minimal" configuration with 10 features off (29h §9).

What profile B and the installed image give, against what is needed:

| Measure | 31278dd3 (installed) | Profile B (built, not installed) | Needs a new build |
|---|---|---|---|
| chip CRC flag rate | diag line 3 `crc` (every burst kind) | `dmrrx.err_crc16`, `t3rx.chip_bad` | — |
| last RX_TYPE_INFO incl. b18 | **diag line 5, raw hex: one sample per read** | same | counts of b18 per burst |
| residual classes, global `res_same`, `rep_bad` | no (0009 not installed) | yes | per-group residual consistency |
| BPTC corrections per burst | no | no | yes |
| tap freshness (chip agreement) | no | no | yes |
| split by frequency, slot, data type, FID | no | slot only | yes |
| soft combining taken/combined/changed/stale | diag line | diag line | — |

## 4. Track 2: the prototype

`research/data/29n/p1015_diag.{h,c}`: one call per control burst with what the driver has at step 4 (RX_TYPE_INFO,
the chip's 12 octets, the 196 tap values) and the caller's frequency index and slot.

| Measure | Definition |
|---|---|
| `corrections` | the bits the overlay's BPTC decoder changed (its return value); -1 = decode failed |
| `cw_dist` | Hamming distance from the tap's hard word to the re-encoded decode (with its reserved bits). Not the same as `corrections`: the row/column decoder can flip a bit and flip it back, and counts both. Never below the distance; they differ on 0.3 % of clean decodes at sigma 8, 35 / 74 / 92 % at sigma 12 / 14 / 16 (median excess 0 / 2 / 6 bits) and 99.7 % for the weight-16 inversion (median excess 8). So the two are reported apart |
| `chip_dist` | distance from the tap's hard word to the chip payload's codeword: ≤ 48 = the tap holds the burst the chip reported; another message sits near 98 |
| verified fresh | b18 set **and** chip agreement. Without b18 nothing is verified: a stale tap holding the same message as the new burst agrees too |
| confident | verified, clean decode, at most `conf_max` corrections, and the decode is the chip's codeword |
| contexts (freq, slot, type) | every burst: CRC failures, b18 clear, chip disagreement, unverified, correction histogram (0, 1–2, 3–8, 9–20, 21+, failed; verified bursts only) |
| signature groups (freq, slot, type, FID) | confident failures only: dominant residual's count, distinct residuals, `res_same` within the group, and a label (1, 2, …) per dominant residual, the same label for the same residual in another group |
| global `res_same` | the radio's: the failure before, any group |

Privacy: the residual value and the payload are held in RAM only to compare. Output is counts and labels; the test
`test_no_residual_or_payload_in_output` checks the per-burst output too. Labels are ordinal, so they reveal no value
and are comparable only within one run.

Confident-only groups were needed: with every failure grouped, a noisy FID octet made a group of its own (16 groups
full, 124 failures overflowing, at sigma 16). The cost is that at field noise few bursts are confident (table 5.3).

Size: `p15_diag_t` 1,536 B; code 1,328 B for the C-SKY (csky-elf-gcc 14.2, `-mcpu=ck803s -Os`), the BPTC decoder not
counted (the image has it). A view and the driver hook would add a few hundred bytes more (not built).

## 5. Track 3: scenarios and results

Generator `p1015_gen.py` (standard ETSI primitives from data/29m; the "non-standard" conventions are arbitrary
constants, 0x1234 and 0x6E21, not taken from any system; FIDs 0x00 and 0x7F). The model chip is the overlay's software
decoder on the burst received (`p1015_chip.c`), as in 29l and 29m: the HR_C7000's own decoder is not modeled.
Soft values ±24 plus Gaussian noise sigma (29l's bit model). Tables: `scenarios.tsv` (seed 1, 1200 bursts),
`medians.tsv` (5 seeds, 6000 bursts), `threshold.tsv`, `stalecomb.tsv` (5 seeds), `driver.txt`.

### 5.1 The four required scenarios, and the alternation tests

| Scenario | CRC failures | corrections (median, p90) | decode failed | groups: signature, dominant share | global `res_same` | content right (truth) |
|---|---|---|---|---|---|---|
| `etsi`: standard, sigma 8 | 0 / 1200 | 0, 1 | 0 | none | — | 1200 |
| `crcmis`: other CRC convention, FEC clean | 1200 | 0, 1 | 0 | 1 per slot, 100 % | 1199 / 1199 | 1200 |
| `cwoff`: constant codeword added on air | 1200 | 0, 1 | 0 | 1 per slot, 100 % | 1199 / 1199 | **0** |
| `cwoffcrc`: the same, codeword in the CRC octets only | 1200 | 0, 1 | 0 | identical to `crcmis`, line for line | 1199 / 1199 | 0 |
| `fixnc`: constant weight-16 inversion, not a codeword | 4905 / 6000 | 26, 27 | 2492 / 6000 | none confident | 985 / 1199 | 0 |
| `stale`: 40 % of taps the burst before, b18 clear, sigma 16 | 530 | 18, 28 (verified only) | — | — | — | 670 |
| `alt`: two FIDs ABAB, a convention each | 1200 | 0, 1 | 0 | two signatures, 100 % each; in-group `res_same` 595/596, 596/597 | **0 / 1199** | 1200 |
| `altkind`: CSBK and MBC header, one convention | 1200 | 0, 1 | 0 | two signatures (one per type) | 600 / 1199 | 1200 |
| `retune`: one convention, frequency 0 then 1 | 1200 | 0, 1 | 0 | signature 1 on both frequencies | 1199 / 1199 | 1200 |

`cwoffcrc` is the identity the whole question turns on. CRC-CCITT is linear: for a payload error e (data part e_d,
CRC part e_c) the residual is `e_c xor CRC_lin(e_d)`, the same for every message. A sender that adds a fixed
codeword, and a sender that uses another CRC mask, are both "a constant codeword away from the standard". When e_d =
0 they are the same thing. When e_d ≠ 0 the content is changed, and only knowing the content tells it.

### 5.2 Corrections against noise (before combining)

| | sigma 8 | 12 | 14 | 16 | weight-16 inversion (sigma 8) |
|---|---|---|---|---|---|
| median corrections | 0 | 5 | 11 | 18 | 26 |
| decode failed | 0 | 0.2 % | 4 % | 23 % | 42 % (pattern dependent) |

The OWNER_REPORTED 9–12 for the selected mismatch runs sits at sigma 13–14 here, and 27 for the selected inversion
at the inversion row. A correction count separates a clean signal with another convention (≈ 0) from a non-codeword
inversion (≈ 26 or a failure) only at good SNR. At sigma 14–16 noise alone gives 11–18. Read on the radio, the
histogram must be taken at a level where `etsi` would give 0–2, or the bench signal must give the reference.

### 5.3 Confidence threshold at sigma 16 (`crcmis16`, 1200 bursts)

| conf_max | groups | confident failures | dominant share |
|---|---|---|---|
| 2 | 0 | 0 | — |
| 8 | 2 | 56 | 1.000 |
| 12 | 3 | 181 | 0.967 |
| 20 | 16 | 614 | 0.837 |

At field noise a threshold of 8–12 keeps a constant signature visible (56–181 failures, 97–100 %) without spurious
groups. 2 gives nothing.

### 5.4 Stale tap: the production driver, both trees

`staleTapDrv.c`, the production `hrc7000_dmr.c` with the soft combiner, registers and RX RAM as arrays. CSBK A heard
with a good CRC (tap = A, b18 set), then CSBK B three times with the chip's octets two bits off and its CRC flag set:

| Tree | Tap for B | B bursts handed up |
|---|---|---|
| 31278dd3 (installed) | fresh, b18 set | 1 as given, then 2 repaired to B |
| 31278dd3 | **stale, b18 clear** | 1 as given, then **2 as A, which passes the standard CRC** |
| 29fce304 (Patch 0014) | fresh | 1 as given, 2 repaired to B |
| 29fce304 | **stale** | 1 as given, **2 as A** |

Patch 0014 does not change it: it scopes sums to a receive context, and A and B are in one. Clean under ASan and UBSan.

### 5.5 Stale tap: the combiner counters (5 seeds × 1200 bursts, rotation 4, 10 % one-off)

| CRC on air | sigma | stale | combined / taken | changed / taken | valid | valid, not the burst sent |
|---|---|---|---|---|---|---|
| other convention | 14 | 0 | 0.811 | 0.092 | 0 | 0 |
| other convention | 14 | 0.2 | **0.784** | **0.167** | 0 | 0 |
| other convention | 14 | 0.4 | 0.778 | 0.239 | 0 | 0 |
| other convention | 16 | 0 | 0.811 | 0.366 | 0 | 0 |
| other convention | 14 | frozen tap | 0.599 | 0.478 | 0 | 0 |
| standard | 16 | 0 | 0.746 | 0.745 | 2023 | 0 |
| standard | 16 | 0.4 | 0.727 | 0.727 | 1947 | **468** |
| standard | 16 | 0.4, b18 guard (model) | 0.713 | 0.713 | 1125 | 0 |
| standard | 16 | frozen tap | 0.207 | 0.207 | 0 | 0 |

Field: 0.827 / 0.167, valid 0. A b18 guard is modeled here only, not added to the firmware.

## 6. Identifiability, restated with the per-burst measures

| Explanation | corrections at good SNR | decode failures | residual per group | content | radio-side counters |
|---|---|---|---|---|---|
| H-A: content intact, CRC convention not held | ≈ 0 | 0 | constant | right | — |
| H-C′a: constant codeword on air, e_d ≠ 0 | ≈ 0 | 0 | constant | wrong | **same as H-A** |
| H-C′b: constant codeword on air, e_d = 0 | ≈ 0 | 0 | constant | right | identical to H-A: it **is** a CRC convention |
| H-C′c: constant non-codeword inversion | 20–30 | frequent | near constant | wrong | separable |
| noise | grows with sigma | grows | scattered | mostly right | separable |
| stale tap (A1 false) | — | — | — | — | perturbs `changed`; `valid` stays 0 under H-A |

The diagnostic build can separate the rows below the second. The first two rows differ only in the content.

## 7. Track 4 inputs: what the NET1 evidence (OWNER_REPORTED) does and does not show

- Six residual signatures by site and FID: consistent with a per-site or per-FID convention, or a per-site constant
  offset; inconsistent with noise (scattered) and with the waveform impairments of 29m (none gave a constant residual).
- The site 1 signature held across 469.350 → 469.150 MHz: an RF or frequency-dependent impairment of the radio is
  unlikely to give the same constant at two frequencies; a transmitter-side convention would.
- `t3rx.res_same` would undercount it while FIDs or types alternate (§5.1, `alt` and `altkind`).
- Not shown: that the content is intact (H-A) rather than offset (H-C′a); the archive, as described, has no
  known-content anchor.
- Driver: nothing connects the NET1 failures to the stale-tap path. The failures are on the chip's own octets and
  CRC flag, which do not use the tap; the replacement in §5.4 needs a CRC-valid earlier message, and the field showed
  `valid 0`. The stale path can only have shifted `combined`/`changed` (§5.5), so those counters are
  HARDWARE_NOT_VERIFIED as evidence until A1 is measured.

## 8. Track 4: the decision

### 8.1 Is the existing path enough?

No, not to decide between H-A and H-C′. Partly, for A1: diag line 5 of the installed image gives b18 of the last
burst at each read. Sampling it a few hundred times on the control channel, keeping only samples whose data type is
CSBK (b11:8 = 3) with b26 set, estimates how often the tap was copied with b18 clear. A sample is the last burst at
the read, not every burst, so it gives a rate, not a per-burst check. It needs a new reception: a separate decision.
Profile B adds the residual classes and global `res_same` but nothing that separates the hypotheses.

### 8.2 Can a diagnostic build add evidence that discriminates?

Yes, for three questions; no, for the main one.

| Question | Diagnostic build (profile B + p1015 counters) |
|---|---|
| Is the tap fresh (A1)? Are `combined`/`changed` trustworthy? | **yes**: b18 clear count and chip agreement per context |
| Constant non-codeword inversion (H-C′c) vs convention? | **yes**: correction histogram and decode failures, read where `etsi` would give 0–2 |
| Constant residual per site/FID/frequency/type, with alternation? | **yes**: signature groups (`conf_max` 8–12 at field noise) |
| H-A vs a constant codeword offset on air (H-C′a)? | **no**: proven identical on every radio-side counter (§5.1) |

Fit: about 1.3 KB code plus view and hook (unbuilt) and 1.5 KB RAM. Profile B is 450,160 B against a 454,656 B window
(4,496 B left), so it is expected to fit; the real build must measure it.

### 8.3 The minimal independent measurement

What separates H-A from H-C′a is the transmitted content, so the measurement must bring a reference for the content
from outside this radio's receive chain:

1. **Known content at the field channel (bench).** A standard CSBK stream of known content from the signal generator,
   tuned to the field control frequency (469.150 MHz), received by the same radio and settings. 10.11 already showed
   502–503 of 516 correct at the lab frequency. At the field frequency it excludes any radio-internal constant
   offset, so that what remains is on air. It needs a written transmit approval on the closed bench.
2. **A known value in the field's own messages.** Of the field bursts with a clean decode, check only yes/no:
   does a non-protected field whose value the owner already knows, such as the control channel's LCN or frequency
   that a broadcast announces, decode to the profile's value? If it does across the site's signature, e_d = 0 in
   those bits: an intact message with another CRC convention (H-A, NOT_SUPPORTED by policy). If it never does, the
   content is offset (H-C′a). This needs no payload export and no access-control value. It can use bursts already
   received (the owner's existing SDRTrunk logs, 29f, decoded such fields) or a new reception (a separate decision).
   It bounds e_d only in the bits checked.

Before either: **check the stored profile** from the existing export, offline:
`python3 tools/dm32-t3-profile.py readback EXPORT` then `compat`. 469.150 must be a channel with the CONTROL flag (0x01,
not CAND 0x10: a draft's candidates are never hunted), within the first 8 entries, and among at most 4 control
channels. This bears on hunt coverage only; it cannot change a CRC result.

## 9. Hypothesis matrix after 10.15

| Hypothesis | 10.14 | 10.15 |
|---|---|---|
| H-A content intact, CRC convention not held | SUPPORTED_BY_MODEL | SUPPORTED_BY_MODEL; NOT_IDENTIFIABLE against H-C′a from any radio-side counter (proven, §5.1); OWNER_REPORTED signatures per site/FID consistent |
| H-C′a constant codeword offset on air, content changed | NOT_IDENTIFIABLE vs H-A | same; separable only with a content reference (§8.3) |
| H-C′c constant non-codeword inversion | (in H-C′) | separable by a correction histogram at good SNR; INSUFFICIENT_EVIDENCE until measured |
| H-B, H-D noise, distortion, DC (standard CRC) | DISPROVEN_WITHIN_MODEL | unchanged |
| H-E our CRC, masks, parser | DISPROVEN for standard input | unchanged |
| H-S stale tap as cause of the field failure | — | **DISPROVEN_WITHIN_MODEL** (valid 0 is not a stale effect; the chip's flag does not read the tap) |
| H-S′ stale tap distorting `combined`/`changed` | — | PLAUSIBLE; HARDWARE_NOT_VERIFIED (A1) |

## 10. Defect register additions

| ID | What | Evidence | Status |
|---|---|---|---|
| D15-1 | `soft_stage()` copies the tap without reading RX_TYPE_INFO b18; a stale tap lets the combiner hand up an earlier CRC-valid message for a new burst | §5.4 on 31278dd3 and 29fce304 | LATENT, HARDWARE_NOT_VERIFIED. Not fixed: it is a defect only if b18 is ever clear at the copy, and a guard on an unmeasured bit could disable combining. Not linked to NET1 |
| D15-2 | `t3rx.res_same` is global; it misses constant residuals when FIDs or data types alternate | §5.1 `alt` (0 of 1199), `altkind` (600 of 1199) | a diagnostic limitation; per-group counts in the prototype |
| D15-3 | the field counters (998/202) were taken on 31278dd3, without 0014's context scoping (sums crossed retunes) | 29l D1, §3 | caveat on the 10.13/10.14 inputs |
| T7 | `dmrSoftCombTest` "a wrong payload came out twice" is flaky | §11: 8 of 40 runs here (4 of 40 in 10.14) | known, unchanged; fix with the next queue change |

## 11. Regression

Logs in `build/p1015-reg/`. No production file changed, so the firmware images are those of 10.13/10.14 and were not
rebuilt.

| Target | Result |
|---|---|
| make check | repo: ok |
| make test-rxpath | 40 scenarios, 0 failed (both builds); negative control fails 34 |
| make test-tools | 361 OK, 3 skipped (347 before + 14 new); pyserial present |
| overlay host suite (`tests/host run`) | exit 0 on the first run |
| sanitizers (ASan + UBSan) on p1015_diag/cli/chip, staleComb, staleTapDrv on both trees | no report |
| `dmrSoftCombTest`, 40 runs | **8 failures, all the T7 check** (`dmrSoftCombTest.c:120`). Reported apart: not a new failure |
| `hrc7000DmrTest`, 40 runs | 0 failures |
| `test_p1015`, 5 runs | 0 failures |

## 12. HOST_VERIFIED and HARDWARE_NOT_VERIFIED

| HOST_VERIFIED | HARDWARE_NOT_VERIFIED |
|---|---|
| the trace of §3 (source) | that RX 0x48 holds the reported burst in every case (A1, A3) |
| identical diagnostic output for a CRC convention and a CRC-only codeword offset | b18's meaning and timing (A2) |
| the stale-tap replacement through the production driver, both trees | whether the HR_C7000's own decoder agrees with the software one on damaged bursts |
| stale tap effect on the counters (model) | the field counters' freshness, and so the 10.13/10.14 inputs |
| per-group consistency against global `res_same` | any NET1 statement (OWNER_REPORTED) |
| C-SKY size of the core | the size of a full diagnostic build |

## 13. GO / NO-GO

| Item | Decision | Why |
|---|---|---|
| Claim a root cause | **NO-GO** | H-A and H-C′a give the same radio-side observation |
| Attribute NET1 to the driver | **NO-GO** | no evidence links the stale-tap path to the field run |
| Patch 0015 (b18 guard) | **NO-GO** | D15-1 is unverified on hardware; a guard on an unmeasured bit could switch combining off |
| Read-only b18 sampling on the installed image (diag line 5) | **GO when the owner decides on a new reception** | no build; estimates A1 |
| Profile export check (`readback`, `compat`) | **GO** | offline, the existing export |
| Prepare a diagnostic build (profile B + p1015 counters) offline | **GO** | verifies A1 and the counters, separates H-C′c, fixes the `res_same` blind spot |
| Flash it | **NO-GO** now | a separate decision, review and approval |
| The diagnostic build as the test between H-A and H-C′a | **NO-GO** | it cannot separate them (§5.1) |
| Known-content anchor (bench at 469.150 MHz; announced-value check) | **GO, the owner's decision** | the minimal measurement that separates H-A from H-C′a; the bench part needs a transmit approval |

## 14. Reproduce

```
research/data/29n/run.sh            # builds against build/overlay/rx-only-sysmgr, writes every table here
python3 -m unittest tests.tools.test_p1015 -v
```
