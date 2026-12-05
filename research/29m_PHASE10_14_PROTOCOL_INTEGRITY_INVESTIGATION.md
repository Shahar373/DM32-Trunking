<!-- SPDX-License-Identifier: MIT -->
<!-- Copyright (c) 2026 The DM32-Trunking Authors -->
# Phase 10.14: protocol integrity, independent model validation and hypothesis discrimination

| Item | Revision |
|---|---|
| DM32-Trunking | branch `claude/busy-goodall-mwtj3m`, started from `1d2c473` (the tip of `claude/wizardly-meitner-1e2y20`) |
| RadioFoundry (upstream, pinned, unmodified) | `a8941a69a2bf0f6846bae4a0739b6e55ff9772f4` |
| Overlay `rx-only-sysmgr` | patches 0001–0014, overlay commit `29fce304` (rebuilt here: same hash). **No Patch 0015** |
| Installed on the radio | Phase 10.3 image, firmware `31278dd3` (0001–0006). Nothing was flashed |
| Hardware | Baofeng DM-32UV, FD6818 RF IC, HR_C7000 modem |

Everything here is offline: synthetic data, host builds, public documents. No RF, no flashing, no live network, no
change to CRC, RAS, authentication, acceptance, AFC, trim or calibration. No production code changed.

## 1. Summary

1. **Phase 10.13's discriminator reproduces.** The unmodified model gives its committed table byte for byte. An
   independent re-implementation (another encoder, generator, noise source and harness) agrees within 0.02 on the
   noise and CRC-mismatch rows and within 0.04 on the DC-shift rows (§3).
2. **One step of Phase 10.13's inference does not hold.** 29l took "998 BPTC-clean combined decodes" as bytes that
   were recovered right. The software BPTC decoder returns a clean decode of the *wrong* codeword for 9–47 % of
   heavily damaged bursts (§5). A clean decode is not a correct decode.
3. **A hypothesis that 29l classed DISPROVEN reaches the field counters.** 29l tested one fixed bit-inversion pattern
   (`i % 7 == 3`). The decoder's outcome depends on the error pattern alone, so a fixed pattern is all-or-nothing:
   28 of 75 periodic patterns and 7–45 % of random ones give "combined high, no valid CSBK" under the **standard**
   CRC. With 10 % one-off messages three of them land 0.017 from the field point, closer than the best CRC-mismatch
   point (0.027). In that family every combined decode is wrong (§6.2).
4. **The ranking against physical channel impairments is robust.** Under the standard CRC, no setting of 15
   waveform impairment families, two receiver models and 800 random combinations comes closer than 0.47 with no
   valid CSBK (§6.3). Noise with the standard CRC stays excluded under every traffic model tried.
5. **The counters cannot name one cause.** They are met by (a) intact content whose integrity check disagrees and
   (b) a constant coded-bit difference that the decoder miscorrects the same way every time, and within (a) by
   several channel conditions and several traffic mixes. Classification:
   **NOT_IDENTIFIABLE_FROM_EXISTING_COUNTERS** (§7).
6. **The remaining uncertainty is one missing measurement:** the number of bits the BPTC decoder corrects per
   burst on the field signal, with the CRC residual's constancy. In the model it is 0.3 bits for (a) and about 29
   for (b) (§7.4). No counter on any built image records it.
7. **The regression baseline has one flaky check, there since Patch 0014's test** (`dmrSoftCombTest`, about 1 run
   in 10), and the behavior under it is real: the combiner can repeat a wrong payload. No effect on this build, which
   never takes a payload with a failed CRC (§13).
8. No root cause is claimed. No standard-conformance defect was reproduced. No firmware changed.

Success criteria met: the fourth (counters proven insufficient) and the fifth (uncertainty reduced to a defined
measurement); the first holds in part (robust against channel impairments, not against a fixed inversion).

## 2. What was built

All under `research/data/29m/`, rerun by `run.sh` (about 45 minutes on four cores).

| File | What |
|---|---|
| `p1014_synth.py` | ETSI primitives written from TS 102 361-1 (CRC-CCITT and masks, BPTC(196,96), Golay(20,8), BS data sync, 4FSK with RRC 0.2), labeled vectors, traffic models, and the impaired-signal corpus. Independent of `tools/dmr-tscc-synth.py`, of `dmrFec` and of 29l's model |
| `softRun.c` | the production `dmrSoftComb` and `dmrFec` (Patch 0014 tree) over that corpus, with ground truth: evaluated once with the sender's CRC convention and once with another |
| `bptcConfusion.c` | the software BPTC decoder and the engine's own `t3_crc_ok` / `t3_csbk_parse` against known vectors |
| `p1014_run.py` | the experiment sets: 10,231 runs, each 1250 bursts unless stated |
| `p1014_stats.py` | the comparison with the field counters: four metrics, seed bootstrap, intervals |
| `bptcConfusion.tsv`, `replication.tsv`, `ranking.tsv`, `points.tsv`, `summary.md` | results (one row per setting; raw per-seed runs are not committed) |
| `repeatWrong.c`, `repeatWrong.tsv` | fixed-seed reproduction of a wrong payload repeating (§13, C7) |
| `tests/tools/test_p1014.py` | 13 tests, in `make test-tools` |

Model chip, as in 29l: a hard decision on the soft values, the software BPTC decoder, the CRC. This is not the
HR_C7000. Its decoder strength, its soft decoding and its offset handling are not documented.

## 3. Track A: independent reproduction

| Check | Result |
|---|---|
| Build and run `research/data/29l/fieldDiscriminator.c` unmodified against overlay `29fce304` | output identical to the committed `fieldDiscriminator.tsv` (`cmp`) |
| Random seeds | `seed × 7919` into a 32-bit LCG; 20 seeds per point; deterministic |
| Ground truth | an independent CRC and the sent 12 octets, compared by the model itself: sound |
| Counter definitions | the combiner's own `taken / combined / changed / stale`; `valid` counts only CSBKs the *combiner* made valid. The chip-valid bursts are in another column (`chip_ok`) |
| Aggregation | sums over seeds, then ratios: sound |
| Normalization | by `taken`. The field's `taken` is control bursts *and* data headers; the model sends CSBKs only |
| Distance | **not in the tool.** The "0.23" of 29l §13 was worked by hand: Euclidean distance on (combined, changed) from the row `keyedmix`, sigma 16, to (0.827, 0.167), among rows with `valid` 0. Recomputed here: 0.225 |
| Independent replication (`replication.tsv`) | 80 points, 20 seeds each |

| Rows | Points | Largest difference, combined/taken | changed/taken |
|---|---|---|---|
| std (noise, standard CRC) | 10 | 0.015 | 0.015 |
| keyed (CRC mismatch) | 10 | 0.010 | 0.010 |
| keyedmix (20 % one-off) | 10 | 0.014 | 0.017 |
| distort (`i % 7 == 3`) | 10 | 0.004 | 0.004 |
| dc 0.6–1.5 | 40 | 0.044 | 0.043 |

The DC rows differ more (29l 0.068, here 0.112 at 1.2 steps) for a reason that matters later: under a deterministic
distortion each *message* either always decodes or never does. Twenty seeds of eight messages are 160 samples, not
25,000 bursts; the difference is 1.9 standard errors of a binomial on 160.

Two statements of 29l §13 that the reproduction corrects:
- "a 10 % mix of one-off messages reaches 0.83": true (0.813 here), but it was not in the committed table, which
  holds 20 % only.
- the `valid 0` filter ignored chip-valid bursts. This tool counts every valid CSBK, as `t3.csbk` does.

The reported *ranking* of 29l's own nine hypotheses reproduces. Whether the ranking is complete is §6.

## 4. Track B: the inference, assumption by assumption

| # | Assumption in 29l | Tested how | Finding | Impact on the inference |
|---|---|---|---|---|
| 1 | a clean BPTC decode is the sent message | `bptcConfusion.c`, 648,000 trials | clean-but-wrong in 9–47 % of heavily damaged bursts; in the fixed-inversion family 100 % of combined decodes are wrong | **breaks the "decisive inference"**: 998 combined decodes can be 998 wrong codewords |
| 2 | an unchanged payload means the chip and the combiner decoded the same bytes | `softRun.c` `kept_differs`, `same_as_chip` | holds mostly: unchanged and different in ≤ 0.7 % (noise), up to 10 % (DC shift), up to 16 % (fixed inversion with noise). But "the same" includes the same *wrong* codeword: `same_as_chip` is 0.79–0.82 in both rival families | agreement between the two decoders says nothing about correctness |
| 3 | 1207 bursts are 1207 observations | traffic sensitivity (§6.1), seed spread | the bursts repeat a few messages; under a deterministic cause the unit is the message. The 95 % interval of combined/taken is 0.804–0.847 for independent bursts, 0.713–0.902 at a design effect of 20 | intervals several times wider; "0 valid" bounds the valid rate at 0.25 % only if bursts are independent, 4.8 % at a design effect of 20 |
| 4 | repeated failure the same way points to one cause | §6, §7 | two families with different causes give the same three numbers; within one family several channel states do | no unique cause follows |
| 5 | the model chip stands for the HR_C7000 | two receiver models (`fixed`, `syncnorm`) | which impairment breaks reception changes with the receiver model (a DC shift does nothing to `syncnorm`); the chip's BPTC decoder is assumed to be ours | every "as modeled" verdict is MODEL_ONLY; none is a statement about the hardware |

## 5. Track C: BPTC correctness and miscorrection

Vectors: 2000 from `p1014_synth.py` (five classes), encoder cross-checked three ways (this one,
`tools/dmr-tscc-synth.py`, `dmrFec`: 0 mismatches in 300 payloads with reserved bits). No network frame was used.

Layers, undamaged vectors (400 per class), the production checks unchanged:

| Class | FEC right | CSBK CRC passes | MBC-header CRC passes | Parser takes it | Outcome |
|---|---|---|---|---|---|
| standard C_ALOHA-shaped CSBK | 400 | 400 | 0 | 400 | accepted |
| CRC not of the CSBK convention | 400 | **0** | 0 | — | valid FEC, integrity refused |
| MBC header mask on a CSBK | 400 | **0** | 400 | — | valid FEC, integrity refused as a CSBK |
| valid CRC, manufacturer FID | 400 | 400 | 0 | **0** | semantic rejection |
| valid CRC, reserved opcode | 400 | 400 | 0 | **0** | semantic rejection |

Decoder confusion against error weight (standard vectors, 8000 trials per row; full table in `bptcConfusion.tsv`):

| Errors in 196 bits | Random positions: right / wrong codeword / fail | A run: right / wrong / fail | Burst edges: right / wrong / fail |
|---|---|---|---|
| ≤ 3 | 100 % / 0 / 0 | 100 % / 0 / 0 | 100 % / 0 / 0 |
| 5 | 99.8 / 0.2 / 0 | 100 / 0 / 0 | 100 / 0 / 0 |
| 8 | 95.9 / 3.4 / 0.7 | 100 / 0 / 0 | 100 / 0 / 0 |
| 12 | 69.5 / 19.4 / 11.1 | 74.4 / 16.9 / 8.8 | 98.4 / 0 / 1.6 |
| 16 | 21.3 / **34.7** / 44.1 | 47.2 / 32.0 / 20.8 | 60.1 / 18.7 / 21.3 |
| 20 | 1.3 / 24.3 / 74.4 | 18.5 / **46.9** / 34.7 | 5.4 / 24.8 / 69.9 |
| 30 | 0 / 11.7 / 88.4 | 0 / 3.7 / 96.3 | 0 / 9.7 / 90.4 |
| 60 | 0 / **9.1** / 90.9 | 0 / 9.7 / 90.3 | 0 / 9.3 / 90.7 |

- The decoder guarantees 3 errors. From 4 it can return another codeword; near-random input (60 errors) still
  decodes "clean" 9 % of the time. It iterates rows and columns with no bound on the bits it changes.
- Of 68,704 clean-but-wrong decodes, **0** passed the CSBK CRC (expected about 1 at 2⁻¹⁶). The CRC is what keeps a
  miscorrection out. Nothing here weakens it.
- The outcome depends on the error pattern, not on the message (a linear code, a syndrome decoder). A pattern that
  is the same in every burst therefore gives the same outcome for every message
  (`test_fixed_inversion_is_all_or_nothing`).
- This is a characteristic of the decoder, recorded as C6 (§9). It is not changed: bounding the corrections would
  change what the combiner offers, and it cannot explain zero valid CSBKs.

The combiner's own confusion (its set decode against what was sent, `points.tsv` column `comb_wrong`): 0–4 % wrong
under noise, 100 % wrong under a fixed inversion, a DC shift of 1.2 steps or more, and every standard-CRC waveform
setting with no valid CSBK.

## 6. Tracks A, D, E: the comparison, widened

Field point: combined/taken 0.827, changed/taken 0.167, valid 0 of 1207. "Reaches" below means both ratios within
±0.05 and a valid rate within the 95 % zero-count bound. Distances are distances. **None is a probability.**

### 6.1 Traffic decides `combined`; noise decides `changed`

CRC mismatch, bit model, no noise unless stated (`points.tsv`):

| Traffic | combined/taken |
|---|---|
| cyclic rotation of 2 or 4 messages per slot | 0.99 |
| cyclic rotation of 6, 8, 12 or 16 | **0.00** (four sets per slot: a message never meets its earlier copy) |
| rotation 4 with 5 / 10 / 20 / 30 % one-off messages | 0.90 / 0.81 / 0.64 / 0.49 |
| one dominant message at 50 / 70 / 90 %, the rest from 8 | 0.70 / 0.82 / 0.94 |
| the same from 32 | 0.52 / 0.72 / 0.91 |
| mostly-zero ("sparse") payloads against random ones, rotation 4 | 0.96 against 0.99; the same (0.81) with 10 % one-off |
| 300 bursts against 1250 | within 0.02 |

`changed/taken` moves with noise: about 0.00 at sigma ≤ 12, 0.05–0.12 at 14, 0.25–0.44 at 16. So the field's 0.827 says
how the network's messages repeat, which is unknown, and little about the channel. A model with two free settings
(noise, traffic mix) fits two ratios exactly; the fit carries no weight of its own. The observation that carries
weight is "many clean combined decodes and no valid CSBK".

### 6.2 Fixed inversions under the standard CRC

The same bit positions inverted in every burst, standard sender, standard check (bit model, sigma 8, 400 bursts):

| Patterns | n | combined > 0.8 and no valid CSBK | changed/taken among those (mean, max) |
|---|---|---|---|
| periodic, `i % k == j`, k 3–12 | 75 | **28 (37 %)** | 0.112, 0.193 |
| random, 8 positions | 150 | 2 (1 %) | 0.005, 0.010 |
| random, 12 | 150 | 16 (11 %) | 0.056, 0.096 |
| random, 16 | 150 | **68 (45 %)** | 0.092, 0.152 |
| random, 20 | 150 | 35 (23 %) | 0.125, 0.172 |
| random, 28 | 150 | 23 (15 %) | 0.156, 0.210 |
| random, 40 | 150 | 10 (7 %) | 0.173, 0.198 |
| random, 60 | 150 | 16 (11 %) | 0.180, 0.217 |

29l's pattern is one of the 47 periodic ones that never decode. Its verdict "DISPROVEN (as modeled)" was a verdict on
one draw.

What such a pattern could be physically is a separate question. A constant difference on the *receive* side would
have hit the laboratory signal too, and the same radio decoded 502–503 of 516 standard CSBKs (29j). A constant
difference on the *sending* side is a coding convention of the network: like a CRC mismatch, a format this
receiver does not hold, and equally NOT_SUPPORTED.

### 6.3 Waveform impairments

Standard synthetic 4FSK (RRC 0.2, 10 samples per symbol), a full BS burst with CACH, sync and slot type; a burst
counts as deframed with at most 2 sync symbol errors and 3 slot type bit errors (an assumption: the chip's
thresholds are not documented). Two receivers: a fixed slicer, and one that takes offset and gain from each
burst's sync. 580 single-impairment settings × 4 seeds and 800 random combinations × 2 seeds, each evaluated with the
standard CRC and with a mismatch.

Closest setting with no valid CSBK, **standard CRC** (the 29l metric; `ranking.tsv`):

| Impairment | Fixed slicer | Sync-normalized | Best combined/taken | Its combined decodes |
|---|---|---|---|---|
| white noise | none without valid CSBKs | none | — | — |
| correlated noise (AR ρ 0.5–0.99, −0.5) | none | none | — | — |
| burst-correlated noise (Gilbert–Elliott) | none | none | — | — |
| adjacent-symbol interference (pre, post 0.1–0.6) | 0.712 | 0.705 | 0.12 | all wrong |
| low-pass (500–2400 Hz) | 0.679 | 0.696 | 0.15 | all wrong |
| deviation 0.5–1.6 | 0.736 | none | 0.10 | all wrong |
| amplitude imbalance 0.1–0.5 | none | none | — | — |
| timing offset 0.1–0.5 symbol | 0.703 | 0.702 | 0.13 | all wrong |
| timing jitter, timing drift | none | none | — | — |
| clipping, clipping with DC | none | none | — | — |
| two-ray multipath (0.25–1.5 symbols, 0.3–0.9, three phases) | 0.544 | 0.553 | 0.28 | all wrong |
| nonlinearity (square, cubic) | none | none | — | — |
| DC shift 0.3–2.0 steps | none | none | — | — |
| AF high-pass 50–600 Hz (random and sparse payloads) | 0.701 | 0.717 | 0.13 | all wrong |
| 800 random combinations | 0.472 | 0.628 | 0.44 | all wrong |
| *for comparison:* fixed inversion + noise + 10 % one-off | 0.017 | | 0.81 | all wrong |

"None" means every setting either left valid CSBKs or deframed nothing. A payload-dependent impairment makes a
different error pattern for each message; each message then lands in the right / wrong / fail classes of §5
separately, and "all messages wrong and clean" does not happen. The combined share stays at 0.10–0.44.

With a **CRC mismatch** the field point is reached by several different channels: noise with 10 % one-off (0.027),
a timing offset of 0.2 symbol (0.004 and 0.025), a 0.3 two-ray at 1.5 symbols (0.023), a 150 Hz high-pass (0.050),
two random combinations (0.024, 0.052). In those, 12–30 % of the combined decodes are wrong. So even inside the
mismatch family the counters do not say what the channel is.

### 6.4 Sensitivity of the ranking

| Varied | Effect on the ranking |
|---|---|
| Metric: Euclidean on two ratios (29l), on three with the valid rate, L1, multinomial G | the same two families lead under all four (`ranking.tsv`); G at their best points is 2 and 5, and 64 or more for every standard-CRC channel family |
| Feature weight of the valid rate | decides everything else: on the two ratios alone, standard-CRC settings (multipath, timing drift, amplitude imbalance) come within 0.09–0.22, with 61–99 % of their bursts valid |
| Seeds (bootstrap over seeds) | CRC mismatch + noise + one-off 0.020–0.035; wide for deterministic impairments (multipath 0.39–0.81): few messages per seed |
| Message distribution | moves `combined` over its whole range (§6.1); does not let noise under the standard CRC reach the field (closest 0.84 with no valid CSBK, or hundreds of valid CSBKs) |
| Sample size 300 / 1250 | within 0.02 |
| Receiver model | changes which impairments matter, not the order of the leading families |

## 7. Track E: identifiability

### 7.1 What the counters are

| Issue | Fact | Consequence |
|---|---|---|
| Scope | `crc` (1235): every deframed burst failing CRC-16 or Golay, every CC and kind. `t3.crc_bad` (1203): the engine's check, the profile's CC. `soft taken` (1207): failed control bursts **and data headers**, not while sending | the three are not one population |
| Windows | 61.1 s (`diag`) and 63.9 s (`t3`), read one after the other | rates compare, counts do not |
| Missing denominators | no count of control bursts the chip *passed* in that window; no count of slots offered (62 % deframed is an estimate) | the failure share is a bound (≥ 89 %, 29k), not a measurement |
| Firmware | the installed image runs the combiner *before* Patch 0014, hunting over three channels with a retune every 700 ms. Its sums carry across retunes (D1) | `combined` on the field includes joins across channels; the model keeps one context, which matches that image, not 0014 |
| Repeats | a control channel repeats few messages | effective sample far below 1207 (§4, row 3) |
| Stationarity | the window before (589 taken): combined 0.830, changed 0.178; z = +0.18 and +0.57 against the 61 s window | the two windows agree: the ratios are stable, which is all this shows |
| No per-burst data | no residual, no correction count, no reserved bits, no payload | three numbers for a model with at least four unknowns (convention, channel, traffic mix, the chip's decoder) |
| Selection | the hypotheses and the two-ratio metric were chosen after the counters were seen | a close fit is expected, not evidence |

### 7.2 Uncertainty of the field ratios

| Quantity | Value | 95 %, independent bursts | design effect 6 | design effect 20 |
|---|---|---|---|---|
| combined / taken | 0.827 | 0.804–0.847 | 0.769–0.873 | 0.713–0.902 |
| changed / taken | 0.167 | 0.147–0.189 | 0.122–0.225 | 0.094–0.281 |
| valid / taken, upper bound after 0 seen | 0 | ≤ 0.0025 | ≤ 0.0148 | ≤ 0.0484 |

Wilson intervals. The design effects are illustrations (6 is the combiner's halving length); the true one is unknown.

### 7.3 Indistinguishable explanations

| Explanation | Reaches the field point | Combined decodes right |
|---|---|---|
| A. intact content, integrity check disagrees; noise and about 10 % one-off messages | yes, 0.027 | all |
| A with a timing offset, a second ray, an AF high-pass, or a mixed impairment | yes, 0.004–0.052 | 70–88 % |
| A1 access-controlled check / A2 another fixed mask or initial value / A3 a data type read as another (its mask) | the same rows: these three give identical counters | all |
| C′. standard CRC, a constant coded-bit difference, consistently miscorrected; about 10 % one-off | yes, 0.017 | **none** |

**NOT_IDENTIFIABLE_FROM_EXISTING_COUNTERS.** The counters separate {A, C′} from noise and from channel distortion
under the standard CRC (within the model). They do not separate A from C′, A1 from A2 from A3, or one channel state
from another.

### 7.4 The missing measurement

| Measurement on the field signal | A1 keyed | A2 fixed mask / value | A3 data type | C′ fixed inversion | channel distortion |
|---|---|---|---|---|---|
| bits the BPTC decoder corrects per burst | ≈ 0 | ≈ 0 | ≈ 0 | **many, the same count every burst** | many, varying |
| CRC residual across different messages | varies | **constant** | **constant, the XOR of two ETSI masks** | constant | varies |
| reserved bits R(3)–R(0) | undetermined here | undetermined | 0 | undetermined | 0 mostly |

Model values for the first row: 0.33 bits per set decode in family A, 28.8 in family C′ (reach set, 240 and 324
runs). The first two rows together separate all five columns except A1 from "channel distortion with a clean
decode", which the correction count separates.

Where each can come from, read-only:
- the residual's constancy: profile B's `t3rx.res_same` / `res_*` (built in Phase 10.12, **not installed**);
- the correction count: **no counter exists on any image.** An authorized offline capture decoded by the lab
  toolkit gives it, with the residual and the reserved bits. A diagnostic counter would be a future patch with
  its own review; none is written here;
- neither is an acceptance change, and neither is run in this phase.

A third-party decoder's documentation describes non-zero reserved bits with a failing standard check as its sign of
an access-controlled system (§8, N2). That is recorded as a public claim, not verified and not used.

## 8. Track F: public standards and decoders

Sources read from etsi.org and the projects' own documentation. Clean room: no source code copied, nothing about
deriving or bypassing an access control recorded. VERIFIED = read in the source during this phase.

| Layer | What the standard says | Source | Our pipeline | Status |
|---|---|---|---|---|
| Burst classification: sync | BS data sync `DFF57D75DF5D`, 48 bits | TS 102 361-1 V2.6.1 9.1.1, table 9.2 | chip (programmed ETSI patterns) | VERIFIED text; chip HARDWARE |
| Burst classification: slot type | colour code 4 + data type 4, Golay(20,8); CSBK 3, MBC header 4, MBC continuation 5, data header 6, idle 9 | 9.1.3, 9.3.6 table 9.22, B.3.1 | chip decodes; driver maps (29k §E) | VERIFIED; HOST_VERIFIED |
| FEC validity | BPTC(196,96): rows Hamming(15,11,3), columns Hamming(13,9,3); R(0)–R(2) and R(3) "set to zero" | B.1.1 | chip on the live path; `dmrFec` for combining | VERIFIED; §5 |
| Integrity: CSBK | CRC-CCITT, initial 0, inverted, over 80 bits; 16 bits | 7.2, 9.1.8, B.3.8 | `t3_crc_ok`, strict | VERIFIED; HOST_VERIFIED |
| Integrity: data type masks | CSBK `A5A5`, MBC header `AAAA`, data header `CCCC`, USBD `3333`; **MBC continuation: none**; "use of different masks results in a receiver CRC failure" | B.3.12, table B.21 (unchanged in V2.7.1) | masks per type; a wrong type fails by design | VERIFIED |
| Integrity: complete message | MBC last-block CRC covers every block but the header | 7.4 | `t3_ms` (29k §B) | VERIFIED |
| Integrity: header | data header CRC over its first 10 octets | 8.2.1.0 | `dmrData` | VERIFIED |
| Unsupported standard messages | individually addressed, SFID, unsupported CSBKO: NACK (Feature Not Supported) | TS 102 361-2 V2.5.1 4.2, 4.3, 5.1.2 | listen-only: ignored, never answered | VERIFIED |
| Manufacturer extensions | FID 0 standard, 0x04–0x7F manufacturer; on a Tier III payload channel unknown manufacturer signalling "shall be ignored" | 361-1 9.3.13; TS 102 361-4 V1.12.1 6.6.1.6.2.0 | FID ≠ 0 ignored (§5, semantic rejection) | VERIFIED |
| Unknown CSBKO or MFID on the TSCC | no explicit rule found | 361-2, 361-4 (keyword search) | ignored | UNVERIFIED (not found) |
| Protect flag | reserved, "shall be set to 0" | 361-1 9.3.10 | not interpreted | VERIFIED |
| Tier III authentication | challenge and response on decoded PDUs; no text altering a CRC | 361-4 6.4.8 | not implemented (RX only) | VERIFIED by search |
| C_ALOHA Version 2 | V1.7.1–V1.9.2 | 361-4 7.2.32, table 7.93 | accepted, not gated | VERIFIED |
| Conformance tests | TS 102 362-1/-2/-3, latest V1.3.1 (2007), against 361-4 V1.2.1; CRC test purposes check what a unit *sends*; none for an MS rejecting a bad-CRC CSBK on a TSCC; "framing, interleaving and corresponding lower level DLL functions are not tested" | 362-2 V1.3.1 4.2.2, 5.3.2, 5.3.4.5 | no test purpose to port | VERIFIED (closes 29l's stated gap) |

Two corrections to earlier project text: MBC continuation blocks have no CRC mask (`3333` is USBD), and the slot type
is clause 9.1.3.

Publicly documented compatibility limits (statement level):

| Project | Statement | Source | Status |
|---|---|---|---|
| SDRTrunk | "Some DMR systems employ RAS to mask the message CRC checksums and render the CRC unusable" | issue 979 | VERIFIED |
| SDRTrunk | on a Capacity Max Tier III system: "employing RAS, or non-standard CRC initial fill values"; release 0.6.1 "Auto-Detect Alternate CRC Mask Values" | issue 1787, release notes | VERIFIED |
| DSD-FME | an option that relaxes the CSBK and data CRC pass/fail for such systems | its usage text | VERIFIED |
| dsd-neo | relaxed CRC is off by default; "RAS systems alter the standard CRC on purpose"; detection by a valid BPTC codeword, non-zero reserved bits and a failing standard check (N2) | `docs/cli.md` | VERIFIED as a claim |
| RadioFoundry | "Some systems send their control messages and call headers with a checksum the standard doesn't accept"; a per-channel accept option, off by default, **not used here** | `docs/user/09-dmr.md`, PR 818 | VERIFIED |
| RadioFoundry | the HR_C7000 holds the mask registers and reports a CRC-16 flag | `docs/spec/modem-hrc7000.md` 2.3 | VERIFIED |
| Motorola | RAS: a subscriber without it "is not able to transmit or receive RAS enabled transmission" | a System Planner copy on a third-party host, 2.3.5, 4.12 | VERIFIED text; that RAS acts on the CRC is **not** stated by Motorola there (UNVERIFIED) |

These make family A a documented kind of system. They are not a measurement of the field network. Whatever the field
system is, a protected or non-standard format stays **NOT_SUPPORTED**: no relaxed check, no accept option, no key
handling is proposed or built.

## 9. Track G: upstream after the pin

RadioFoundry `main` at `813adf8f` (2026-12-05) is 13 commits past the pin. None concerns receive reliability, burst
classification, event handling or DMR conformance.

| Commit | Change | Effect on this project |
|---|---|---|
| 813adf8f (#1491) | debug-link view sections get fixed numbers | **relevant on a pin update**: our added view sections (`t3_mgr`, `t3_rx_diag`, `dmr_rx`, `freq_diag`) and `tools/dm32-lab.py` would need numbers from the new table. No effect at the pin |
| 990df1e4 (#1442) | DMR glue: the soft modem's state overlays more of the TX block | touches `platform/hrc7000/dmr_glue.c`, which 0014 patches: a rebase conflict risk, no behavior change (0 B) |
| 72242ab0 (#1420) | HR_C7000 CTCSS, 1750 Hz and DTMF levels | FM transmit only; edits `hrc7000DmrTest.c`, which 0014 also edits |
| 81b2888c (#1452) | DM-32UV 500 mW from the radio's rows | transmit only; this build never transmits |
| 2e8d41eb, 33e07055, f8f2a0db, b33afb41, 352a320e, 03b6674a, 9bfebb64, b993e204, 95db89f9 | busy lockout, mic gain, USB FIFO, menus, another radio, tools, satellite | none |

No patch that relaxes integrity or access control exists in the range. The pin is not changed.

## 10. Track H: existing evidence

| Item | Where | Provenance | Limits | Answers |
|---|---|---|---|---|
| Field counters, 61 s and the window before | 29e §15.1 | owner's read-only reading on `31278dd3` | aggregate; pre-0014 combiner; hunting; uncalibrated RSSI | the field point; nothing per burst |
| SDRTrunk aggregate (852,109 records) | 29e §16 | owner's report; version and settings unknown | its PASSED is not a strict CRC (29f §4) | the channel is a DMR TSCC with C_ALOHA Version 2; not whether its CRC is standard |
| Lab: synthetic TSCC, generator +3911 Hz | 29j §2 | owner's bench, signed approval | one opcode, one signal, generator frequency not calibrated | the radio, chip and engine decode a standard CSBK stream: 502–503 valid, 0–1 errors |
| Lab: SDR reference capture | 29i §2.2 | owner's bench | 93.4 % CRC, below the 99 % target | none for the field |
| FD6818 registers | 29j §2.2 | debug link, read-only | meaning of the AFC bits unknown | programmed frequency exact |
| Synthetic IQ or soft-value recordings | **none in the repository** (`research/captures` holds only its README; files stay on the owner's PC) | — | — | — |
| Synthetic corpora | `research/data/p1012-rx-corpus`, `hardware/lab-kit/corpus`, `simulation/vectors`, now `research/data/29m` | generated | engine or model level | software conformance; model discrimination |
| Frequency model | `research/data/p1011-freqdiag-synthetic` | generated | model | none for integrity |
| Decoder versions | SDRTrunk `b6ecee05` (29f); dsd-neo `54c937b`, DSD-FME `cb57925` (documentation only, this phase) | public | — | §8 |

Missing: a field measurement of the residual, of the correction count, of the reserved bits; the field carrier's
frequency and deviation; the chip-passed denominator; any per-burst record. Questions answerable with what exists:
whether our software rejects standard input (no), whether the radio decodes a standard signal (yes, in the lab),
whether the counters identify a cause (no, §7). Not answerable: which convention the field network uses.

## 11. Track I: hypothesis matrix

"Within the model" and "on hardware" are separate columns on purpose.

| Hypothesis | For | Against | Model limits | Reproducible | Within the model | On hardware | Classification | Needs physical evidence |
|---|---|---|---|---|---|---|---|---|
| **H-A** intact content, the integrity check disagrees (A1 access-controlled, A2 another mask or initial value, A3 data type and mask) | reaches the field point with several channels and traffic mixes; lab success on a standard signal; public reports of such systems (§8) | none in the data; nothing measured on the field network | model chip; two free settings fit two ratios | yes, 2 implementations | fits | not tested | **SUPPORTED_BY_MODEL** (was PLAUSIBLE); A1/A2/A3 among themselves **NOT_IDENTIFIABLE** | yes: residual constancy |
| **H-C′** standard CRC, a constant coded-bit difference, miscorrected the same way | reaches the field point (0.017); 7–45 % of fixed patterns do | a receive-side constant would have broken the lab signal; no known mechanism on the sending side | bit model; the chip's decoder assumed to be ours | yes | fits | not tested | **SUPPORTED_BY_MODEL**; against H-A **NOT_IDENTIFIABLE** (reverses 29l's DISPROVEN) | yes: correction count |
| **H-B** noise, standard CRC | — | clean combines become valid; closest point without valid CSBKs 0.84 | bit and waveform noise, white, correlated, bursty; every traffic model | yes | does not fit | not tested | **DISPROVEN_WITHIN_MODEL** | to disprove on hardware: yes |
| **H-D** channel distortion, standard CRC (DC or center shift, deviation, ISI, timing, clipping, multipath, nonlinearity, AF high-pass, combinations) | sync and slot type survive while CRCs fail (29k) | closest 0.47; combined ≤ 0.44, all wrong | deframe thresholds assumed; 4- and 8-message traffic; two receiver models, neither the chip | yes | does not fit as the sole cause | not tested | **DISPROVEN_WITHIN_MODEL** as sole cause; **PLAUSIBLE** together with H-A (§6.3) | yes: carrier and deviation |
| **H-E** our CRC, masks, parser | — | vectors (§5, 29e); 502 valid CSBKs on the radio | — | yes | excluded | excluded for a standard signal (lab) | **DISPROVEN** for standard input | no |
| **H-F** combiner and lifecycle defects D1–D3, C1–C5 | — | cannot make valid zero (29l) | — | yes | unrelated | D1 active on the installed image (§7.1) | unrelated defect, fixed in 0014 | no |
| **H-G** the HR_C7000 soft tap is not what the combiner assumes | scale assumed from the HR_C6000 | a tap of noise would decode clean about 9 % (§5), not 83 %; an all-zero tap would give combined ≈ 1 and changed 0 (by reading `dmrSoftComb.c`) | not simulated | — | — | not tested | **INSUFFICIENT_EVIDENCE** | yes |

Ranking: H-A and H-C′ lead and cannot be ordered by the counters. H-A is the more plausible on outside grounds (a
documented kind of system, a working lab path). That is a judgment, not a result. H-D and H-B follow, excluded
within the model only.

## 12. Defect register additions

| ID | Finding | Evidence | Status |
|---|---|---|---|
| C6 | the software BPTC decoder has no bound on corrections: 9 % of near-random words decode clean | `bptcConfusion.tsv` | characterized, not changed (the CRC rejects them: 0 of 68,704) |
| C7 | within one context the combiner can give the same wrong payload twice (8.5 % of 2000-burst runs at sigma 26) | `repeatWrong.tsv`; upstream's own check, 4 of 40 runs | characterized. No effect here: accept-invalid-CRC is never used. To report upstream |
| T7 | `dmrSoftCombTest` is non-deterministic since 0014 (`testConcurrent` before `testRotation` on one generator) | §13 | known flaky check; fix deferred to the next queue change |
| T8 | `make test-tools` needs `pyserial` and fails two tests without it instead of skipping | §13 | environment; recorded |
| R1 | 29l: "clean combined decode ⇒ intact content" | §5, §6.2 | corrected here |
| R2 | 29l: fixed distortion DISPROVEN from one pattern | §6.2, `test_fixed_inversion_is_all_or_nothing` | corrected here |
| R3 | 29l: the 0.23 distance and the 10 % mix were not in the committed tool or table | §3 | now computed by `p1014_stats.py` |
| R4 | 29l: `valid` left out chip-valid bursts when rows were filtered | §3 | corrected in `p1014_stats.py` |
| R5 | earlier text: an MBC continuation mask `3333`; slot type clause 9.1.5 | §8 | corrected here |

No production defect was reproduced, so there is no Patch 0015.

## 13. Regression

Overlay `29fce304` on pin `a8941a69`, logs `build/p1014-reg/`. The twelve targets of 29l §14, run one after another.

| Target | Result |
|---|---|
| fw-variants A/B/C `--repro` | exit 0. `.bin` and stripped ELF identical across the two builds, and **identical to Phase 10.13's**: A 454,568 B `214fc4ea…`, B 450,160 B `5fb80bbd…`, C 452,068 B `9f2dad50…`; `check-no-rf` PASS. Not required (no production change); run to confirm the baseline in a fresh container |
| make check | repo: ok |
| make test | passed |
| make test-tier2 | passed |
| make test-rxonly | passed |
| make test-rxpath | 40 scenarios, 0 failed; negative control fails 34 |
| make test-simcore | passed |
| make test-sysmgr | passed |
| make test-tools | **first run: 2 failures**, both the stubtool front end against a fake radio: this container had no `pyserial`, which upstream's loader needs (an environment gap, T8). With it installed: 347 tests OK, 3 skipped (images not built here). 334 are the existing tests, 13 are new |
| make sim | passed |
| overlay host suite | **first run: exit 2**, one check in `dmrSoftCombTest`: "a wrong payload came out twice" (T7, below). Rerun: passed |
| Sanitizers (ASan + UBSan: `dmrSoftCombTest`, `hrc7000DmrTest`) | **first run: the same one check**; no sanitizer report in either run. Rerun: passed |

The baseline is preserved in the sense that nothing changed and every target passes. It is **not** a reliable 12/12:

- **T7, a flaky check that Patch 0014's test introduced.** `testConcurrent` (0014) runs before `testRotation` and
  draws a run-dependent number of values from the test's shared generator, so `testRotation` sees another random
  stream each run. Its check "a wrong payload never comes out twice" then fails now and then: 4 of 40 runs here.
  Phase 10.13's runs happened to pass.
- **C7, the behavior under it is real.** With fixed seeds (`repeatWrong.c`, 200 seeds of 2000 bursts, chip payload one
  bit off) the combiner gave the same wrong payload twice in 1, 5, 17, 42 and 9 of 200 runs at sigma 22, 24, 26, 28
  and 30. Upstream's statement that "a wrong decode doesn't repeat" does not hold at these noise levels. It follows
  from §5: a set's hard word can sit in a wrong codeword's region for more than one burst. Upstream's per-channel
  accept-invalid-CRC rule leans on that statement. **This build never uses that rule** (`t3.crc_taken` 0; the engine
  takes only a payload whose CRC passes), so nothing here is accepted that should not be. It is a matter to report
  upstream.
- T7 is not fixed here: the test lives in Patch 0014, and changing a patch changes the overlay commit and the hash
  of every image for a test-only edit. The fix is one line (reseed the generator after `testConcurrent`) and
  belongs with the next change to the queue. Until then a failure of that one check is known and is rerun.

## 14. HOST_VERIFIED and HARDWARE_NOT_VERIFIED

| Item | HOST_VERIFIED | HARDWARE_NOT_VERIFIED |
|---|---|---|
| 29l table reproduction, independent replication | yes | — |
| BPTC confusion of `dmrFec` | yes | the HR_C7000's own decoder: unknown |
| Layer separation (FEC / integrity / semantic) with the production checks | yes | — |
| Ranking of families, identifiability | MODEL_ONLY | every row of §11 |
| The missing measurement's model values | MODEL_ONLY | yes |

## 15. GO / NO-GO

| Decision | Verdict | Why |
|---|---|---|
| Keep Phase 10.13's ranking as stated | **NO-GO** | H-C′ is not disproven; the "decisive inference" fails (§5, §6.2) |
| Record the cause as NOT_IDENTIFIABLE from the existing counters | **GO** | §7 |
| Claim a root cause | **NO-GO** | two families fit; nothing measured on the field network |
| Patch 0015 | **NO-GO** | no production defect reproduced |
| Fix the flaky check T7 now | **NO-GO now, GO with the next queue change** | a test-only edit would change the overlay commit and every image hash |
| Report C6 and C7 upstream | **GO, the owner's decision** | upstream's accept-invalid-CRC rule assumes a wrong decode never repeats |
| Bound the BPTC decoder's corrections (C6) | **NO-GO now** | not a cause; it changes what the combiner offers; a matter for upstream |
| Any acceptance, CRC, RAS or authentication change | **NO-GO** | forbidden; NOT_SUPPORTED even if H-A is confirmed |
| Update the upstream pin | **NO-GO** | nothing receive-related upstream; #1491 would renumber our view sections |
| Install any image | **NO-GO** | not requested; the p109 kit stays PROPOSED |
| Merge the research tools and tests | **GO** | offline, synthetic, 13 tests, regression unchanged |
| Next step (read-only, each with its own approval) | **GO to plan** | 1. the correction count and residual from an authorized offline capture; or 2. profile B's `t3rx.res_same` on the field signal, which settles A2/A3/C′ against A1 but not A against C′ |
