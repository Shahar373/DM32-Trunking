<!-- SPDX-License-Identifier: MIT -->

# Phase 10.12: DMR / Capacity Max receive-failure investigation

Date: 2026-12-05. Overlay: `rx-only-sysmgr` 0001–0013 on RadioFoundry `a8941a69` (unmodified), overlay HEAD
`c831a500`. Installed on the radio: Phase 10.3 (`31278dd3`). Nothing in this phase was flashed, transmitted, tuned,
configured or run against a live network. The Pluto and the AFC work are frozen.

Related: [29e](29e_PHASE10_5_CONTROL_CHANNEL_INVESTIGATION.md) §13–§16 (the field counters),
[29h](29h_PHASE10_8_HRC7000_DEEP_INVESTIGATION.md) (chip configuration), [29i](29i_PHASE10_9_INTEGRATED_DIAGNOSTICS.md),
[29j](29j_PHASE10_11_FREQUENCY_DIAGNOSTICS.md) (the lab result), [corpus](data/p1012-rx-corpus/README.md).

## 1. Summary

| Item | Result |
|---|---|
| Receive path audited end to end (FD6818 → HR_C7000 → driver → glue → call layer → tap → engine) | done, §3, every boundary with file:line |
| Every counter on the path, with its increment sites and scope | done, §4 |
| Independent synthetic corpus, expected result at 7 layers, 32 scenarios | `tools/dmr-rx-corpus.py`, `research/data/p1012-rx-corpus/`, VERIFIED (host) |
| Corpus replayed through the real radio core and Tier III engine (TX on and off) | `tests/rxpath/` (`make test-rxpath`): 32/32 after patch 0013; 31/32 before |
| Reproducible failures | **one, a counter defect** (F1, §6): a good non-UDT data header counted as `t3.crc_bad` |
| Patch 0013 | fixes F1 only (one line in the engine); does not change what is accepted. IMPLEMENTED_NOT_TESTED on hardware |
| Root cause of the field CRC failures | **not established**. The host reproduces no defect that explains them. Ranked hypotheses, §8 |
| Correction to an earlier inference | 29e §15.2 "the chip fails ≥ 98%" used a `crc` scope that was too narrow; the conclusion still holds through the engine's own count, §4.3 |

The negative result is the main result: with standard ETSI input, every software layer from the driver boundary to
the state machine does what the standard and the spec say, in both Tier III builds. What failed in the field failed
before the octets reached software, or the field signal was not what the standard describes.

## 2. Recovered research, Phases 10.3–10.11

The repository holds **no raw field logs**: `research/captures/` has only its README. Every field number below is an
owner-reported table transcribed into a report (29e §15, 29j §2), not a log. The counters in the request match
29e §15.1 exactly.

| # | Conclusion | Phase | Kind | Still holds? |
|---|---|---|---|---|
| R1 | Listen on Phase 10.3 hunts; `t3.csbk` 0, `t3.crc_bad` rising, `ov` 0, TX 0 | 10.5 (29e §15) | field reading, owner-reported | yes (no newer field reading) |
| R2 | Software CRC (H1) and event queue (H6) not the cause | 10.5 (29e §16) | inference from counters | yes; strengthened by the 10.11 lab and by this phase's corpus (§6) |
| R3 | The chip fails ≥ 98% of control bursts | 10.5 (29e §15.2) | inference | **corrected**: the `crc` counter also counts idle, LC and voice failures (§4.3). The engine's independent count gives ≥ 89% (lower bound); the conclusion "the CRC is already wrong when it reaches software" holds |
| R4 | The firmware CSBK encoder/decoder agrees with an independent ETSI generator | 10.5e (`tscc_ref.c`, `test_tscc_synth.py`) | host test | yes (re-run, §9) |
| R5 | SDRTrunk's 98.32% "PASSED" is not a strict CRC measure (1-bit repair, repeated residual) | 10.6 (29f §4) | source-documented behavior, clean-room summary | yes |
| R6 | HR_C7000 RX configuration reviewed; no gross misconfiguration found; RX RAM octet order assumed air order | 10.8 (29h) | source review | yes for configuration; the octet order is now indirectly supported by R8 |
| R7 | H2c/H2d/H2e (center offset, deviation, DC filtering) open; H4 (non-standard or keyed CRC) open, demoted | 10.8 (29h §14) | hypotheses | open; re-ranked §8 |
| R8 | With the generator corrected by +3911 Hz the same radio decoded 502–503 CSBK with 0–1 CRC errors, HUNT → CAMPED | 10.11 (29j §2) | lab reading, owner-reported, synthetic ETSI TSCC | yes. This is the strongest piece of evidence of the program |
| R9 | At the generator's nominal frequency: 0 ticks, no sync | 10.11 | lab reading | yes |
| R10 | The 10.9 SDR saw the same generator 3911 Hz low, so the generator is the prime suspect (29j H1) | 10.11 | hypothesis | yes; not yet measured with a counter |

## 3. Receive pipeline

```
 antenna ─▶ FD6818 (RF, synthesizer, IF) ─▶ HR_C7000 (4FSK demod, sync, slot type Golay, BPTC, CRC-16 flag)
                                                    │ RX_TYPE_INFO 0x390 (dt, cc, sync, error bits b24-b30)
                                                    │ RX RAM 0x4B0 (12 octets, copied as is)
   ── system interrupt (PIC 29) ───────────────────┼─────────────────────────────────────────────────────────
 hrc7000_dmr.c rx_burst:789  decode:84  [L4 verdict: crc_ok = !(b26|b29)]  rx_crc_err++ :845
        │ filters: TX without listen :804, unusable :808, lock_ts :828 (off under Tier III)
        ▼ ev_alloc :847 (ring 24, 23 usable; full → ev_overflow++ :182, burst lost)  rx_csbk++ :914 / rx_data++ :920
        ▼ soft_stage :774 (196 soft values if a combiner is held and the flag failed)
   ── dmr task (FreeRTOS, prio MAX-2) ──────────────────────────────────────────────────────────────────────
 hrc7000_dmr_pop :1133 → dmrSoftCombTake (dmrSoftComb.c:110; may replace octets, never crc_ok)
        ▼ dmr_call.c on_event :478 → call queue 8 (full → evq_drops++ :509)
   ── radio task ──────────────────────────────────────────────────────────────────────────────────────────
 dmr_call.c rx_burst :1141: transmitting → rx_in_tx; other CC → rx_cc_dropped; then the Tier III tap :1168
        ▼ radio_sm.c t3_tap :3703 → t3_rx_diag :3614 (counts before the engine's filters; recomputes the CRC)
        ▼ t3_ms_rx (t3_ms.c:2406) [L6/L7]: settle 60 ms, data type, CC, C_AHOY slot → UDT (data header)
        │        → MBC continuation (header within 130 ms) → software CRC :2459 (crc_ok is NOT passed in)
        ▼ t3_csbk_parse → vendor FID (other_fid) / unknown opcode (ignored) / deliver → on_tscc
        ▼ C_ALOHA, authorized syscode → confirm() :1716 → CAMPED; T_Nosig 5 s → enter_hunt :265 → HUNT
```

| Boundary | Representation | Owner | Context |
|---|---|---|---|
| chip → driver | `RX_TYPE_INFO` word + 12 octets of RX RAM | chip registers | system interrupt |
| driver → glue | `hrc7000_dmr_evslot_t` {event, `dmr_burst_t`, soft tag} in the driver's ring | static `eng` | interrupt produces, dmr task consumes |
| glue → call layer | `dmr_burst_t` copy on the dmr task's stack | dmr task | dmr task |
| call layer → tap | `evq_item_t` (whole burst copied) | `dmr_call` | dmr task produces, radio task consumes |
| tap → engine | kind, cc, slot, 12 octets (no chip verdict) | radio task | radio task |

Where each function happens:

| Function | Where |
|---|---|
| Sync, burst classification (data type), slot type Golay, BPTC, CRC-16 / Golay error bits | HR_C7000 (hardware) |
| Color-code filter | the chip (`LOCAL_CC`, `modem_cc_filter`) and again the call layer and the engine (`cc_ok`) |
| CRC acceptance | software only, the engine (`t3_crc_ok`); the chip flag is diagnostic for Tier III |
| Soft combining | dmr task; changes octets, never the verdict |
| Message filtering (FID, opcode, syscode) | engine (`t3_csbk_parse`, `on_tscc`, `authorized`) |
| State | engine (`confirm`, `enter_hunt`, `t3_ms_poll`) |

## 4. Counter semantics and rejection paths

### 4.1 Counters

| Shown as | Increment (file:line) | Scope / condition | Same failed CSBK? |
|---|---|---|---|
| `dmrrx.bursts` | hrc7000_dmr.c:796 | every deframe, before every filter (`CONFIG_DMR_RX_STATS`, profile B/C) | yes |
| `dmrrx.err_*` | :797-799 | raw error bits, any kind | yes (b26 and/or b29) |
| `diag` `u` / `dmrrx.unusable` | :809 | sync type ≠ 2 or dt > 0xA | no |
| **`diag` `crc`** / `dmrrx.crc_bad` | :845 | `!crc_ok` for **any** kind: voice B–F (QR), LC (RS/Golay), idle (Golay), data (block/Golay), PI/CSBK/MBC/data header (CRC-16/Golay); counted before the queue | yes |
| **`diag` `C`** / `dmrrx.csbk` | :914 | CSBK, MBC header **and continuation**, good or bad, after the queue | yes, unless the queue overflowed |
| `diag` `D` / `dmrrx.data` | :920 | PI header, data header, rate 1/2, 3/4, 1 data | no |
| `diag` `ov` | :182 | driver ring full | the burst is lost after `crc` counted |
| `soft t/c/x/s` | dmrSoftComb.c:121/137/145/117,125 | combiner input / combined / payload changed / stale | `t` yes |
| `call evq=` | dmr_call.c:509 | call queue full | lost after the chip counters |
| `rx_in_tx`, `rx_cc_dropped` | dmr_call.c:1144, 1159 | transmitting; other CC | dropped before the tap |
| `t3.ticks`, `t3rx.ticks` (same value) | dmr_call.c:492 | **cumulative slot ticks since `dmr_call_init`**, not reset by an engine start | n/a |
| `t3rx.bursts/csbk/…` | radio_sm.c:3617–3639 | at the tap, before the settle filter, reset at engine start (patch 0009, not on the installed image) | yes |
| `t3rx.chip_ok/chip_bad` | :3651/:3653 | the chip flag for CSBK, MBC header, data header | yes |
| `t3rx.crc_ok/crc_bad` | :3656/:3664 | the software check with the data type's mask | yes |
| `t3rx.res_*`, `res_same`, `rep_bad` | :3667, :3668, :3679 | one residual class per failure; repeat flags | yes, exactly one class |
| **`t3.crc_bad`** | t3_ms.c, 9 sites (§4.2) | after settle, CC and slot filters | yes, site 8 |
| `t3.csbk` | t3_ms.c:2477 | good CSBK **or good MBC header** | no |
| `t3.crc_taken` | t3_ms.c:2464 | failed but taken (Accept invalid CRC); off in every lab image | only with the option |

### 4.2 The nine `t3.crc_bad` sites

| Site | Line | Unit | Meaning |
|---|---|---|---|
| 1–5 | 1267, 2272, 2296, 2333, 2348 | one per UDT message | the UDT's block CRC failed |
| 6 | 2385 | per data header | before 0013: any header `t3_udt_parse` refused, **including good non-UDT headers** (F1). After 0013: only a failed CRC (mask 0xCCCC) |
| 7 | 2450 | per FID 0x08 PD grant | combined check over two continuations failed, or one missing |
| 8 | 2461 | per burst | **a failed CSBK, MBC header or single continuation** |
| 9 | 2471 | per MBC | continuation passed but `t3_cdef_parse` failed (a parse failure counted as CRC) |

Site 9 is a second place where `crc_bad` holds a non-CRC failure. The corpus does not reach it (a good MBC whose
channel definition does not parse); it is recorded, not fixed (§7).

### 4.3 Questions the request names

- **One failed CSBK increments several counters.** Yes: `crc`, `C`, `soft t`, and on profile B/C `dmrrx.bursts`,
  `dmrrx.err_crc16`, `t3rx.csbk/chip_bad/crc_bad` and one `res_*`, then `t3.crc_bad`. Exceptions: driver overflow
  (`crc` only), call-queue overflow, transmit or other CC (chip counters only), settle window (`t3rx` but not `t3`).
- **Double counting within one counter.** None found in the code. Not confirmed: whether the chip can raise
  `SYS_DEFRAME` twice for one burst (the corpus `duplicates` scenario shows the engine counts a repeated burst twice,
  as the spec says).
- **Hardware or software CRC.** Both, independently. `crc` is the chip's flag. `t3.crc_bad` and `t3rx.crc_bad` are
  the software check on the chip's octets; the engine never reads the flag. Both depend on the chip's FEC.
- **Denominators differ.** `crc` counts every kind; `C` counts continuations; `t3.csbk` counts MBC headers;
  `t3.crc_bad` mixes per-burst, per-UDT and (before 0013) non-CRC events.
- **Correction to 29e §15.2.** 29e took `crc` as covering CSBK, MBC, data header and PI only, and concluded
  "≥ 1159 of 1180 control bursts failed in the chip". Since `crc` also counts idle, LC and voice failures, `crc` − `D`
  is not a lower bound on control failures. The engine's own count is: `t3.crc_bad` 1203 over 63.9 s, of which at
  most 76 can be data-header events (F1 included), so ≥ 1127 control failures in the software check. Against `C`
  (1180 over 61.1 s, continuations included) that is ≥ 89% after rate normalization (17.6/s of 19.3/s). The chip's
  own verdict on control bursts alone was not counted on the installed image (`t3rx.chip_bad` needs patch 0009).
- **BER.** Not inferred. Aggregate counters give burst failure rates, not bit error rates.

## 5. Standards and interoperability

Sources: ETSI TS 102 361-1, -2, -4 (public), the CRC catalogue's CRC-16/GSM, and this project's own encoders. No GPL
code, other firmware or disassembly was read (clean room).

| Item | Standard | Firmware | Verified by |
|---|---|---|---|
| Burst structure 264 bits: 98 info, 10 slot type, 48 sync, 10 slot type, 98 info | 361-1 §4.2, §9.1 | the chip | corpus reference receiver; lab R8 |
| BS data sync 0xDFF57D75DF5D; every sync symbol ±3 | 361-1 Table 9.2 | the chip | corpus known answers |
| Slot type: CC(4) + DT(4), Golay(20,8), dmin 8 | 361-1 §9.3.3, B.3.1 | the chip, decoded fields in `RX_TYPE_INFO` | corpus known answer (dmin 8), `fec_*`, `slot_type_*` |
| BPTC(196,96), interleave, row/column Hamming | 361-1 B.1.1 | the chip | corpus (`dmr-4fsk-analyze.py` decoder), 10.5e |
| Bit and octet order of the 12 octets | 361-1 §9.1, MSB first | copied as is from RX RAM | lab R8; corpus `iface_*` proves a reversal, swap or shift would fail every CRC |
| CRC-CCITT, inverted, then XOR mask: CSBK 0xA5A5, MBC header 0xAAAA, data header 0xCCCC | 361-1 B.3.12, Table B.21 | `dmr_crc_ccitt` + `t3_crc_ok` | CRC-16/GSM check 0xCE3C; corpus `crc_*`; `tscc_ref.c` |
| MBC last block CRC: no mask, over the continuation | 361-1 B.3.12 (as read) | `cont ? 0` | **not verified against the standard text in this phase**; no field effect (headers fail first) |
| Timeslots 1 and 2 | 361-1 §5 | both slots on the TSCC (`both_slots`) | corpus `valid_aloha_ts2`, `valid_both_slots` |
| Color code | 361-1 §9.3.3 | chip `LOCAL_CC` + core + engine | corpus `other_cc` |
| C_ALOHA (CSBKO 25), syscode, versions | 361-4 §7.1.1 | `t3_csbk_parse`, `on_tscc` | corpus `valid_versions`, `foreign_system` |
| Unknown standard opcode | 361-4 | ignored after a good CRC | corpus `unknown_opcode` |
| Manufacturer FID (≠ 0) CSBK | 361-1 §9.3.13 | not parsed; two in a row name `other_fid` | corpus `vendor_fid`, `vendor_between_alohas` |
| Data header (DPF 2, unconfirmed) on the control channel | 361-1 §9.3.6, 361-3 | ignored; counted only if its CRC fails (0013) | corpus `data_header_mask`; `t3MsTest` |
| Vendor-proprietary CRC or access-controlled (RAS-like) messages | outside the standard | **not supported, by design**: rejected as CRC failures | corpus `crc_keyed_xor`: rejected at L4/L6, never camps |
| Integrity: Accept invalid CRC | per channel, default off | off; the harness checks `crc_taken == 0` in every scenario | `rxPathTest` |

No CRC, RAS or authentication bypass was added or tested as a path to acceptance.

## 6. Corpus and failure isolation

### 6.1 Corpus

`tools/dmr-rx-corpus.py` builds 32 scenarios with the expected result at every layer: L1 sync, L2 slot type, L3
BPTC, L4 chip CRC (its own reference receiver), L5 the driver event, L6 the software CRC, L7 the engine (from the
written rules in `docs/spec/dmr-trunking.md` §6, not from running the engine). Encoders: `dmr-tscc-synth.py`
(independent of the firmware). Everything is SYNTHETIC, seed 12, deterministic. The committed copy is checked
against the tool by `test_rx_corpus.py`.

| Group | Scenarios | First failing layer (reference) | Engine (L7) expected and observed |
|---|---|---|---|
| valid | `valid_aloha_ts1/ts2/both_slots/versions` | none | camps, `crc_bad` 0 |
| fec | `fec_correctable`, `slot_type_3_errors` | none (corrected) | camps |
| fec | `fec_uncorrectable` | L3 BPTC | hunts, `crc_bad` > 0 |
| fec | `slot_type_overload` | L2 (no event) | hunts, nothing counted |
| sync | `sync_4_errors` / `sync_lost` | none / L1 | camps / nothing reaches software |
| CRC convention | `crc_no_mask/not_inverted/swapped/mbc_mask/keyed_xor` | L4 | hunts; residual class as named |
| distortion | `payload_scattered/systematic` | L3 | hunts, `crc_bad` ≥ 10, `crc_taken` 0 |
| distortion | `field_signature_mix` (98 of 100 bursts distorted, 2 clean) | L3 for 98 | **camps**: one good Aloha is enough. The field's `t3.csbk` 0 means not a single burst in 61 s passed |
| interface | `iface_bit_reversed/byte_swapped_pairs/shift_one_octet` | **L6** (chip OK, software fails) | hunts; `t3rx.chip_ok_crc_bad` > 0 |
| interface | `iface_truncated` | L5 (`len` < 12) | `t3rx.short` > 0, engine untouched |
| messages | `unknown_opcode`, `vendor_fid`, `vendor_between_alohas`, `foreign_system`, `data_header_mask` | none | as §5 |
| color code | `other_cc` | none (filtered) | never camps |
| timing | `duplicates`, `intermittent`, `signal_loss`, `loss_and_return` | none | T_Nosig 5 s rules hold |

The `interface` group matters for the field: a fault between the chip and software would show `chip_ok` with a
software failure. The field showed the chip failing too (`crc`), which is the `distortion` signature, not the
`interface` one.

### 6.2 Reproducible failures

**F1 (confirmed, fixed by patch 0013).**

| | |
|---|---|
| Input | scenario `data_header_mask`: 20 data headers, DPF 2 (unconfirmed packet data), good CRC under 0xCCCC, TS1, CC 2 |
| Expected | `t3.crc_bad` 0 (t3_ms.h: "CSBKs / MBC headers with a bad CRC"); state HUNT |
| Actual | `t3.crc_bad` 18, while `t3rx.crc_ok` 20 (the other 2 reached the engine inside the hunt's 60 ms settle window) |
| First failing layer | L7, counter only; nothing was accepted wrongly |
| Source | t3_ms.c:2385 `udt_rx`: every header `t3_udt_parse` refuses counts, and it refuses good non-UDT headers |
| Regression tests | `rxPathTest` `data_header_mask` (both builds); `t3MsTest` `test_data_header_crc` (fails without the fix: negative control run) |
| Fix | patch 0013: `crc_bad += !t3_crc_ok(d, T3_CRC_MASK_DATA_HDR)` |
| Field effect | at most the data headers among `D` = 76 of 1203 (≤ 6%) in 29e §15. **It does not explain the field failure** |

**Simulated versus hardware.** F1 is a host-reproduced software defect. No other scenario failed. The field failure
is not reproduced on the host: every software layer accepts standard input and rejects corrupted input as the
standard requires. What the host cannot model: the FD6818 and HR_C7000 analog path (deviation, offset, DC,
multipath), the chip's sync threshold, and the field transmitter.

## 7. Patch 0013

| | |
|---|---|
| Files | `core/dmr/trunk/t3_ms.c` (1 line), `t3_ms.h` (comment), `docs/spec/dmr-trunking.md` §6.2, `tests/host/t3MsTest.c` |
| Behavior | the same bursts are accepted and rejected as before; only the count changes |
| Integrity | the CRC check is unchanged; no option, mask or acceptance path changed; `test_patch_0013_guard.py` fails if the patch names `ACCEPT_BAD_CRC`, `crc_taken`, `rx_seen`, `unverified`, a TX call or a tune |
| Not changed | site 9 (parse failure counted as CRC) and the `t3.ticks` scope: documented here, not reproduced as a defect against a written rule |
| Status | IMPLEMENTED_NOT_TESTED (on hardware); host VERIFIED |

## 8. Ranked root-cause hypotheses (none confirmed)

Evidence that rules things out: R8 (the same radio, the same software path, an independent ETSI TSCC at the same
level decodes 503 CSBK with 1 CRC error) and this phase's corpus (no software layer fails standard input).

| Rank | Hypothesis | For | Against | Test that decides |
|---|---|---|---|---|
| 1 | **Field signal off-center by about one symbol step** (transmitter or radio offset ~0.6–1.3 kHz, or deviation, 29h H2c/H2d): sync (all ±3) survives, inner symbols land wrong | sync and deframing work in the field while ~all CRCs fail; soft combining never helped; R8 shows the path works when centered; R9 shows a 3.9 kHz offset kills sync, so the field offset was smaller | no frequency measurement of the field transmitter | measure the TSCC carrier and deviation with a calibrated receiver (validation plan V1/V2, extended to the field transmitter, receive only) |
| 2 | **Non-standard or access-controlled CRC on the field system** (29e H4, keyed or vendor mask) | a constant residual would pass SDRTrunk's repeat heuristic (R5) | the chip's own `crc` flag also fails, and a keyed CRC would not make the chip's BPTC fail; soft combining changed 202 payloads, which a pure CRC convention would not need | profile B `t3rx.res_same` / `res_*` on the field signal: one constant class means a convention; `res_other` scattered means distortion. Supported? **No**: such a system would stay NOT_SUPPORTED |
| 3 | Multipath, simulcast or adjacent-channel interference at the field site | field-only; −41 dBm is strong, so noise alone is unlikely | none | a second receiver at the same spot; spectrum view |
| 4 | DC content of real payloads with an AF high-pass (29h H2e) | real Capacity Max traffic is not the generator's C_ALOHA stream | R8's generator stream decoded, so a DC effect would have to come from content the generator did not send | profile C `freq_diag` center versus time on the field signal |
| 5 | Chip-to-software interface fault | — | R8 and the `interface` corpus group: such a fault would show chip OK / software fail, while the field shows the chip failing | `t3rx.chip_ok_crc_bad` on profile B |
| 6 | Software CRC, masks, parser, queue, state machine | — | R2, R4, R8, this corpus (32/32), F1 too small | closed for standard input |

## 9. Regression

See §9.1 for the run of this phase (filled from `build/p1012-reg-*.log`).

## 10. Flash and RAM

`tools/fw-variants.sh --repro` (csky-elf GCC 14.2.0, `build/fw-variants-p1012`), against Phase 10.11
(`build/fw-variants-p1011`):

| Profile | Flash 10.11 | Flash 10.12 | Δ | RAM | Warnings | `check-no-rf` | Stack | Binary repro |
|---|---|---|---|---|---|---|---|---|
| A `rx-only-sysmgr` | 454,472 | 454,500 | +28 B | 153,080 (unchanged) | 0 | PASS | every task fits | identical (`9e9c3bd1…`) |
| B `rx-only-diag` | 449,700 | 449,728 | +28 B | 152,904 (unchanged) | 0 | PASS | every task fits | identical (`351e5c40…`) |
| C `rx-only-freqdiag` | 451,608 | 451,636 | +28 B | 152,960 (unchanged) | 0 | PASS | every task fits | identical (`66fd3fe9…`) |

The ELF and map files differ between the two repro builds as they did in 10.11 (build paths); the flashed `.bin`
and the stripped ELF are identical. The 28 bytes are the call to `t3_crc_ok` in `udt_rx`. No CONFIG switch: it is a
correction of a counter against its own definition, like patch 0006, not a feature. No image was installed and the
existing installation kits are unchanged.

## 11. HOST_VERIFIED and HARDWARE_NOT_VERIFIED

| HOST_VERIFIED | HARDWARE_NOT_VERIFIED |
|---|---|
| receive path and counter audit (source) | any claim about the field signal |
| corpus known answers and layer results | the chip's sync threshold and its b24–b30 semantics on every kind |
| 32/32 scenarios through the radio core and engine, TX on and off | patch 0013 on the radio |
| F1 reproduced, fixed, negative control | profiles A/B/C with 0013 on the radio |
| no TX: `sim.air_count` and `hw.tx_calls` unchanged; `crc_taken` 0 in every scenario | whether the chip can deframe one burst twice |
| builds A/B/C reproducible, `check-no-rf` | the MBC last-block CRC convention against the standard text |

## 12. GO / NO-GO

| Decision | Verdict |
|---|---|
| Merge patch 0013 into the overlay queue | **GO** (host verified, counter only) |
| Install any new image (A/B/C with 0013) | **NO-GO** in this phase: no reviewed kit; the 10.9 kit stays PROPOSED and untouched |
| Future hardware validation, receive only, calibrated lab (validation plan V1/V2) | **GO to plan**, with the preconditions of `docs/hardware-validation-freqdiag.md` §0 and a separate approval |
| Field measurement of the TSCC carrier and deviation (receive only, calibrated receiver, no radio change) | **GO to plan** as the first test of hypothesis 1 |
| Claiming the field CRC failure is resolved | **NO-GO**: not reproduced, not fixed |
| AFC, Pluto changes, TX, live-network testing | **NO-GO** (frozen) |
