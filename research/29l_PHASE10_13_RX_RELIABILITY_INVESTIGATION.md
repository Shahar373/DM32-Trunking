<!-- SPDX-License-Identifier: MIT -->
<!-- Copyright (c) 2026 The DM32-Trunking Authors -->
# Phase 10.13: HR_C7000 receive reliability, root-cause isolation and the integrated receive harness

| Item | Revision |
|---|---|
| DM32-Trunking | branch `claude/wizardly-meitner-1e2y20` |
| RadioFoundry (upstream, pinned, unmodified) | `a8941a69a2bf0f6846bae4a0739b6e55ff9772f4` |
| Overlay `rx-only-sysmgr` | patches 0001–0014; 0014 = overlay commit `29fce304` |
| Installed on the radio | Phase 10.3 image (0001–0006). Nothing in this phase was flashed |
| Hardware | Baofeng DM-32UV, FD6818 RF IC, HR_C7000 modem |
| Briefs | Phase 10.13 "Deep RX Investigation" (tracks A–G) and "Extended RX Investigation" (F06–F09), one phase |

Everything here is offline: synthetic data, mocked registers and RAM, host builds. No RF, no flashing, no live
network, no change to CRC, RAS, authentication or acceptance policy, no change to an installation kit.

## 1. Summary

1. **Three production defects in soft combining, confirmed and fixed (Patch 0014).** Each failed a host test before
   the fix and passes after it (§9). None of them can explain the field failure (§13): they could only *add*
   wrongly attributed or lost bursts, and the field counters show they did not occur (`stale` 0).
   - D1: the sums outlived a receiver restart. After a retune, a CSBK the chip failed could be replaced by a
     CRC-valid decode of the *previous channel's* sums, so it would be taken as heard on the new channel.
   - D2: a stage overwritten while it was being taken had already been summed into the sets.
   - D3: the tag wrapped 255 → 1, onto the same stage as 255.
2. **The Phase 10.12 receive test did not exercise the driver (F06), ran a clock that drifted 8–17 % (F07), and its
   "duplicates" scenario was two bursts 30 ms apart (F08).** All three are confirmed and corrected in the test
   framework, not in firmware. With the exact clock the 32 original scenarios give the same outcomes: the drift
   changed no conclusion of Phase 10.12.
3. **New integrated receive harness**: the same corpus, the same expectations, now injected at the *register*
   boundary. The production HR_C7000 driver is fed mocked RX_TYPE_INFO and RX RAM. The glue's pop-to-callback task
   then passes events to the real call-layer queue, the radio core and the Tier III engine. Result: 40 scenarios,
   0 failed, 2 not expressible at that boundary. Its negative control (drop the driver's bursts) fails 34.
4. **Lifecycle (F09)**, checked through the driver: restarts with events pending, mid-stream restarts, a held
   consumer, duplicate interrupts. Four behaviors are characterized, none a defect that explains the field (§8).
5. **Root cause (§13).** The field counters cannot be produced by noise with the standard CRC, by systematic bit
   distortion, or by a 4FSK DC/decision-level shift (the 29h mechanism), as modeled. The only modeled class that
   reaches the field point is **"intact content, CRC check disagrees"**: a non-standard or access-controlled CRC
   convention, or a data-type/mask mismatch. It stays **PLAUSIBLE_HYPOTHESIS**, not confirmed, and even if
   confirmed it is NOT_SUPPORTED: no bypass is proposed.

## 2. Field facts used (Phase 10.12 capture, unchanged)

| Counter | Value | Layer |
|---|---|---|
| Driver integrity failures (`dmrrx.crc_bad` class) | 1235 | modem flag |
| Tier III CRC failures (`t3.crc_bad`) | 1203 | engine check |
| Control / data bursts | 1180 / 76 | driver classification |
| Soft combining: taken / combined / changed / stale | 1207 / 998 / 202 / 0 | combiner |
| Valid CSBKs | 0 | engine |
| Driver queue overflow / TX | 0 / 0 | driver |
| Engine state | HUNT | engine |
| Lab (synthetic standard TSCC) | 502–503 valid, 0–1 CRC errors | engine |

These are burst counts. No bit error rate is derived from them.

## 3. Receive architecture and ownership

```mermaid
flowchart LR
  RF[FD6818 RF + AF path<br/>HARDWARE] --> CHIP[HR_C7000 demod, sync,<br/>slot type, BPTC, CRC flag<br/>HARDWARE, not modeled]
  CHIP -->|RX_TYPE_INFO 0x390<br/>RX RAM 0x4B0, soft tap| ISR[hrc7000_dmr_isr_sys<br/>rx_burst, soft_stage<br/>PRODUCTION]
  ISR -->|evq 24, ev_alloc/commit<br/>rx_ctx, soft_tag| POP[dmr task: hrc7000_dmr_pop<br/>dmrSoftCombTake<br/>PRODUCTION]
  POP -->|on_event| CALLQ[dmr_call evq 8<br/>PRODUCTION]
  CALLQ -->|radio_sm_tick 10 ms| CORE[radio core<br/>PRODUCTION]
  CORE --> T3[Tier III t3_ms_rx<br/>settle 60 ms, CRC check<br/>PRODUCTION]
  T3 --> DIAG[t3 / t3rx / dmrrx counters]
```

| Object | Written by | Read by | Lifetime | Reset by |
|---|---|---|---|---|
| RX_TYPE_INFO, RX RAM payload | chip | ISR (`rx_burst`), live, volatile | until the next deframe | chip |
| Soft tap (RX RAM + 0x48 + 68) | chip | ISR (`soft_stage`) copies 196 values | until the next deframe | chip |
| Driver event slot (`evq[24]`) | ISR (`ev_alloc` … `ev_commit`) | dmr task (`pop`) | commit → pop | never flushed by restart (§8) |
| Soft stage (2 × 196) + tag | ISR (`dmrSoftCombStage`) | dmr task (`dmrSoftCombTake`) | stage → take; overwritten after 2 more | tag check (stale) |
| Soft sets (2 slots × 4) | dmr task only | dmr task only | while DMR runs (glue holds 2 KB) | **0014: dropped on a context change**; freed on DMR stop |
| `rx_ctx` (0014) | radio task via `run` / `rx_restart`, under the IRQ lock | ISR copies it into the event | per receiver context | — |
| dmr_call queue (8) | dmr task (`on_event`) | radio task (`radio_sm_tick`) | ≤ 10 ms normally | drops when full (`evq_drops`) |
| `t3` state, settle window | radio task | radio task | engine | each retune sets `tuned_ms` |

`lock()` masks only the modem interrupts. It does not stop task preemption: the radio task never dereferences the
combiner, and only the dmr task frees it (`dmrSoftHoldSet`).

## 4. Lifecycle matrix (Track A)

What each transition resets: source-verified from the driver, host-verified by the tests named.

| Transition | Chip mode, CC, voice/TC/CACH, `rx_any`, resync, EMB | Driver event queue | Soft stages | Soft sets | `rx_ctx` (0014) | Test |
|---|---|---|---|---|---|---|
| `hrc7000_dmr_run` (DMR start) | reset | kept | kept | kept (fresh after an alloc) | +1 → sets dropped at the next take | `hrc7000DmrTest` |
| `hrc7000_dmr_rx_restart` (`dmr_begin` on a new frequency, `t3_retune` → `tune`) | reset (`chip_rx_restart`) | **kept** | kept | before 0014: **kept** (D1); after: dropped | +1 | `test_soft_context`, `test_restart_queue` |
| `rx_resync` (loss or stale timing, same channel) | reset | kept | kept | kept (same channel: correct) | unchanged | `test_rx_resync`; integrated `restart_midstream` |
| `hrc7000_dmr_configure` (CC or framing change) | restart | kept | kept | kept | unchanged | `hrc7000DmrTest` |
| `hrc7000_dmr_halt` / DMR stop | stopped | kept | — | freed by the glue | — | `testHold` |

## 5. F06: coverage before and after

| Layer | Phase 10.12 `rxPathTest` | Phase 10.13 `rxPathTestInteg` | Notes |
|---|---|---|---|
| FD6818 RF, AF path, HR_C7000 demodulator, sync, slot type, BPTC, chip CRC | not run (reference receiver `dmr-rx-corpus.py`) | not run (same) | HARDWARE; the corpus says what the chip reports |
| HR_C7000 register interface (RX_TYPE_INFO, SYS_INTERP_LIST) | bypassed | **production** on mocked arrays | the mock clears SYS_INTERP_LIST on notify, as `hrc7000DmrTest` does |
| Interrupt handling (`isr_sys`, `isr_timeslot`) | bypassed | **production**; ticks on a 30 ms grid set by the harness | interrupt timing is the harness's |
| Burst classification (data type, sync, slot label from TC, CRC flag) | **set by the test** (`b.kind`, `b.sync=BS`, `b.ts`, `b.cc`, `b.crc_ok`, `b.in_step`) | **production** `hrc7000_dmr_decode`, `slot_ts` | 0 of 874 bursts labeled another slot than sent |
| RX RAM ownership (payload read in the ISR) | bypassed | **production** | the soft tap is not written: combining runs only in `hrc7000DmrTest` / `dmrSoftCombTest` |
| Driver event queue (24) | bypassed | **production** (overflow seen: 193 in `queue_pressure`) | |
| Deferred processing (glue task) | bypassed | **substitute**: the same three calls as `dmr_glue.c:333-344` (`pop` → `cb`, `short_lc` → `cb`) | no RTOS; the harness schedules it |
| Lifecycle calls (start, configure, rx_restart, halt) | sim modem counts them | the sim modem's records **forwarded** to the driver | the glue's own configure mapping is not run |
| Event slot counter (`ev.arg`) | **0** (`sim_rx`) | **production** (never 0) | the 10.12 path never exercised it |
| Call-layer queue (`dmr_call` evq 8) | production | production | |
| Radio core, Tier III engine, `t3_rx_diag` | production | production | |

Before: 32 scenarios, engine boundary only. After: 40 scenarios at the engine boundary (exact and legacy clocks) and
at the register boundary, with a negative control at each new boundary.

## 6. F07: deterministic clock

Source check: `radioCoreTest.c:1875` `run(ms)` steps 5 ms, so `run(1)` advances 5 ms. `Scenario.air()` appended
`T 30`. A burst therefore cost 35 ms, and a 60 ms TS1 interval became 65 ms.

Changes (test framework only):
- Injection takes no time. Only `T` lines move the clock, through `advance()`, which refuses a value that is not a
  whole 5 ms step.
- Each scenario checks the elapsed time against the corpus's own sum of `T` lines (the oracle is the corpus text,
  not the code under test).
- `--clock legacy` keeps the old behavior, for comparison.
- Arrival and processing are now distinct: the driver's task hands an event on at arrival; the call layer takes it at
  its next 10 ms tick. A scenario that ends at the arrival instant misses it (found by `dup_processing_delay`, §7).

Independent clock trace (`research/data/29l/clock-trace.tsv`, all 40 scenarios):

| Scenario | Corpus ms | Bursts | Legacy ms (+%) | Exact ms | Register boundary ms |
|---|---|---|---|---|---|
| valid_aloha_ts1 | 1200 | 20 | 1300 (+8.3) | 1200 | 1200 |
| valid_both_slots | 1200 | 40 | 1400 (+16.7) | 1200 | 1200 |
| duplicates | 900 | 30 | 1050 (+16.7) | 900 | 900 |
| intermittent | 12180 | 6 | 12210 (+0.2) | 12180 | 12180 |

Mismatches against the corpus: legacy 0 (once its +5 ms per burst is counted), exact 0, register boundary 0.
Outcome change from the corrected clock: **none** of the 32 original scenarios.

## 7. F08: duplicates

The old `duplicates` scenario put each Aloha twice, 30 ms apart. It is kept under its name and described as what it
does. New scenarios:

| Scenario | What | Burst boundary | Register boundary |
|---|---|---|---|
| `dup_same_time` | two identical observations at one time | 30/30 counted, camped | 30/30, camped |
| `dup_processing_delay` | the same, taken 90 ms later (dmr task held) | n/a | 20/20 after the scenario waits one slot; 18/20 before, a **test defect** (T5): it ended before the call layer's next tick |
| `repeat_different_times` | the same Aloha 60 ms, 120 ms, 1 s apart | 12/12 | 12/12 |
| `dup_interrupt` | the system interrupt reports one deframe twice | n/a | **2 events per burst**: 30 counted for 15 sent |
| `dup_queue_entry` | the event handed to the call layer twice | 30 counted for 15 | n/a (the glue's job) |

`crc_bad` 0 and `crc_taken` 0 in all of them; integrity is unchanged. Duplicates inflate the counts but are never
taken as anything else. The driver does not deduplicate a repeated system interrupt (§12, C4). Whether the HR_C7000
can raise one is HARDWARE_NOT_VERIFIED.

## 8. F09 and hardware-interface consistency

| Scenario (register boundary) | Result | Reading |
|---|---|---|
| `restart_midstream` | camped, 20/20 | a receiver restart the engine didn't ask for loses nothing |
| `restart_pending` | the 5 bursts queued before the restart are delivered after it, in order, `arg` from before | C1 (§12): the driver keeps them, the engine judges them by its own settle window, measured when it *handles* them |
| `queue_pressure` (task held 2.4 s) | 7 of 40 bursts delivered; overflow counted (`ev_overflow`) | C2: slot ticks share the 24-entry ring with bursts. The field showed overflow 0 |
| startup, loss, reacquisition (`signal_loss`, `loss_and_return`, `sync_lost`, `intermittent`) | as the corpus expects | 208 driver restarts (internal resyncs and requested restarts) across the run; every expectation met |
| Partial message expiry (MBC orphan) | engine boundary only: `t3MsTest` F04 cases (Phase 10.12) | not added at the register boundary |
| Context isolation (soft sums) | `test_soft_context`: fails before 0014, passes after | D1 |

Event consistency through the pipeline: driver interrupt count = bursts sent (874 = 874), slot label = TS sent
(874/874), and the IRQ lock depth is 0 at the end. The hardware status (`crc_ok`) is never changed by software: the
combiner may replace the payload but leaves `crc_ok` false, and the receivers check the CRC of what they take.
Diagnostics keep the two apart: `dmrrx.*` counts the chip's verdicts; `t3rx.chip_*` and `t3.crc_*` count the engine's.

## 9. Soft combining (tracks B and C) and Patch 0014

Preliminary findings, verified:

| # | Claim | Verdict |
|---|---|---|
| 1 | the payload changes after the chip's check | true, by design: `crc_ok` stays false and the engine re-checks the CRC. Not a defect |
| 2 | the hardware status is unchanged | true, by design (as 1) |
| 3 | per-slot history with no context | **D1, confirmed and fixed** |
| 4 | tag 255 → 1 writes one stage twice | **D3, confirmed and fixed** (a burst lost as `stale`, never mixed) |
| 5 | the stale check after the history changed | **D2, confirmed and fixed** |

| Test | Before 0014 | After |
|---|---|---|
| `hrc7000DmrTest` `test_soft_context` (production driver, mocked RX RAM and soft tap) | FAIL: B's burst became A's Aloha after `rx_restart` | pass |
| `dmrSoftCombTest` `testContext` (+ same-context negative control) | FAIL ×3 | pass |
| `testWrap` (768 pairs across the wrap) | FAIL: 3 stale, tags 255 then 1 | pass, 0 |
| `testConcurrent` (timer-signal producer, 20,000 bursts) | FAIL: 796 stale takes changed the sets | pass, 0 |
| ASan + UBSan (`dmrSoftCombTest`, `hrc7000DmrTest`, `rxPathTest`, `rxPathTestInteg`) | — | clean |

The before runs used the 0013 combiner through a shim; one "first context change" failure there is a shim artifact
(the old API has no context). Logs: `research/data/29l/before-0014-*.txt`, `after-0014-host.txt`.

The fix:
- each event carries the driver's `rx_ctx`, changed by `run` and `rx_restart` (both drivers: HR_C7000 and the
  HR_C6000 family);
- `dmrSoftCombTake(c, tag, ctx, slot, payload)` copies the stage, re-reads the tag after a compiler barrier, and
  only then drops the sets on a context change and joins;
- tags wrap to `DMR_SOFT_STAGES`, with a static assert that 256 is a multiple of the stage count.

Unchanged: `crc_ok`, acceptance, the accept-invalid-CRC rule, the diag line. Guard: `test_patch_0014_guard.py`
(files, driver lines, nothing that sets `crc_ok` or names TX or tune, the burst's own decode still refused).

Within one context a CSBK the chip failed can still be replaced by a neighbor message's sum when it is within the
join distance (`test_soft_context`, same channel). The output must pass the engine's CRC and was heard on that channel.
This is a documented design limit (C5), not changed here.

## 10. Timing and provenance (track E)

- The burst's receive slot travels with it (`ev.arg`, the slot counter at the deframe, plus one when the deframe is
  late in the slot). The engine does not use it. Tier III judges a burst by *processing* time: `t3_ms_rx` drops what
  it handles within `T3_SETTLE_MS` (60 ms) of its own retune (`t3_ms.c:2415`).
- Events from before a restart reach the engine after it (`test_restart_queue`, `restart_pending`). They are dropped
  only if the engine handles them within 60 ms of a retune it made. A radio task delayed more than 60 ms would take
  a burst from the previous channel as heard on the new one. Its CRC would still be checked. Classified C1:
  source- and host-verified behavior, a timing-provenance gap; INSUFFICIENT_EVIDENCE that it ever happens on the
  radio. It cannot make valid CSBKs zero.
- Timing errors and content errors are separate in the harness: the clock check fails on timing alone; the
  expectations fail on content.

## 11. History (track D) and references (track F)

RadioFoundry history (MIT, read from the pinned tree's `git log`; no source copied):

| Commit | Radios | Symptom | Cause | Fix | Relevance to DM32 | Limit |
|---|---|---|---|---|---|---|
| fd9176b1 (#818) | all DMR | control channels poorly followed | weak signal; "some Tier II, Tier III and P25 systems send every control message … with a check the standard rejects" | soft combining; per-channel accept-invalid-CRC (off by default); `t3.other_fid` | upstream authors' own field report of non-standard CRC conventions: supports H-A (§13). The accept option is **not** used here | a commit message, not a measurement on our system |
| 3d5940b7 (#929) | DM-32UV, HR_C7000 | receive deaf after an air session | a lost FM copy request; the engine's watchdog stopped with it | copy watchdog | the same chip family has lost-interrupt modes | P25/NXDN path, not DMR |
| 2093f64e (#933), e84258bc (#919) | HR_C7000, HR_C6000 | TS1 labeled TS2 without a CACH | TC read with no CACH | label only with a CACH or a TC lock | our harness: 0 mislabels on a repeater channel | direct mode only |
| e89121e9 (#642), 3d444b71 (#593) | HR_C6000 | late entry and CC changes lost | stale chip numbering; restart mid-call | any-CC deframing | restarts at the wrong time cost bursts | HR_C6000 |
| 4e53509a (#801) | HR_C6000 | voice at superframe edges | missed A sync | recovery rule | — | voice only |

DB25-D PRO, RT10, DM-1801 Pro, MD-380, UV380: no further receive-path fix touches CSBK reception in the pinned
history. The RT10 DAC C bias finding is in 29h.

Standards: TS 102 362-2 (TSS&TP, V1.1.1–V1.3.1, 2005–2007) covers the call control and data link layers. Its MS
test purposes predate TS 102 361-4 (Tier III). No Tier III TSCC receive test purpose exists to port. Its test
purposes were not read in full here (the PDFs were not fetched); this is a stated gap.
- [TS 102 362-2 V1.3.1](https://www.etsi.org/deliver/etsi_ts/102300_102399/10236202/01.03.01_60/ts_10236202v010301p.pdf)
- [TS 102 362-3 V1.2.1](https://etsi.org/deliver/etsi_TS/102300_102399/10236203/01.02.01_60/ts_10236203v010201p.pdf)
- [ETSI DMR test suite](https://ttcn-3.etsi.org/index.php/downloads/publicts/publicts-etsi/22-publicts-dmr)

The independent decoders (SDRTrunk, DSD-FME, dsd-neo, GopherTrunk, dmrgo) are in 29k §H at README level. Nothing new
was read; the clean-room rule holds.

## 12. Defect registers

Production code:

| ID | Defect | Evidence | Status | Explains zero valid? |
|---|---|---|---|---|
| D1 | soft sums cross a receiver restart | `test_soft_context`, `testContext` fail before | fixed, 0014 | no: could only add a wrongly attributed **valid** CSBK |
| D2 | a stale stage changed the sets | `testConcurrent` 796 / 20,000 | fixed, 0014 | no: field `stale` 0 |
| D3 | tag wrap 255 → 1 on one stage | `testWrap` 3 / 768 | fixed, 0014 | no: field `stale` 0 |
| C1 | events survive a restart; provenance by processing time | `test_restart_queue`, `restart_pending` | characterized, not changed | no |
| C2 | slot ticks and bursts share the 24-entry ring | `queue_pressure` 7 / 40 | characterized | no: field overflow 0 |
| C3 | `rx_crc_err` counts a burst before `ev_alloc`, which can then drop it | source | characterized (`ev_overflow` counts the drop) | no |
| C4 | a duplicate system interrupt makes two events | `dup_interrupt` | characterized; chip behavior HARDWARE_NOT_VERIFIED | no |
| C5 | within one context, join distance 50 lets a neighbor message's sum replace a failed burst | `test_soft_context` same channel | design limit | no |

Test framework:

| ID | Defect | Fixed by |
|---|---|---|
| T1 | `rxPathTest` set every chip and driver property itself (F06) | the register-boundary build, `hrcFix.c` |
| T2 | `run(1)` added 5 ms per burst (F07) | exact clock, per-scenario time check, `--clock legacy` kept |
| T3 | `duplicates` was not same-time (F08) | description corrected; `dup_*` scenarios |
| T4 | `sim_rx` delivers `arg` 0, which the production driver never does | the register boundary carries the driver's `arg` |
| T5 | `dup_processing_delay` first ended before the call layer's tick (found by the exact clock) | one slot of waiting |
| T6 | the first Phase 10.13 regression's `overlay-host` step failed with `getcwd() failed` | not a test failure: the next run rebuilt the overlay tree under it. Superseded by the final run (§14) |

## 13. Root-cause assessment (track G)

Discriminator: `research/data/29l/fieldDiscriminator.c`. The real `dmrSoftComb` and `dmrFec` (0014 tree) run over a
synthetic rotation with an independent CRC; 1250 bursts × 20 seeds per point. The model chip uses hard decisions, a
limitation: the real chip decodes better, which would only make "valid" larger under H-B/H-C. Full table:
`fieldDiscriminator.tsv`.

The decisive inference is independent of the model. The field has **998 combined decodes (BPTC-clean sums) and 0
valid CSBKs**. Under the standard CRC every clean combined decode that is the sent message passes the CRC. And
796 of the 998 combined decodes did not replace the chip's payload: equal to it, or scoring no better against the
sums. So the chip and an independent BPTC decode of the summed copies mostly agree on bytes that fail the standard
CSBK check.

| Hypothesis | Fit to the field point (combined 0.83, changed 0.17, valid 0) | Zero valid | Lab success | Persistent HUNT | Classification |
|---|---|---|---|---|---|
| H-A intact content, CRC disagrees (non-standard/RAS CRC, alternate init, data type or mask mismatch) | closest (distance 0.23; 0.64–0.99 combined, valid 0 at every noise level; a 10 % mix of one-off messages reaches 0.83) | yes | yes (standard generator) | yes | **PLAUSIBLE_HYPOTHESIS** (strongest); supported by upstream #818 and sdrtrunk 1787 |
| H-B noise, standard CRC | no: every clean combine is valid (998 combined ⇒ ~990 valid) | no | — | — | **DISPROVEN** (as modeled) |
| H-C systematic bit distortion | no: combined ≈ 0 | yes | yes | yes | **DISPROVEN** (as modeled) |
| H-D 4FSK DC shift (29h) | no: 0.6–0.9 levels recover valid bursts; ≥ 1.2 gives combined 0.07 | only when combined ≈ 0 | yes | yes | **DISPROVEN** as the sole cause (as modeled); a lesser offset on top of H-A is not excluded |
| H-E our CRC implementation | — | — | — | — | **DISPROVEN** (29e vectors, lab 502 valid) |
| H-F combiner and lifecycle defects D1–D3, C1–C5 | cannot reduce valid to zero | no | — | — | **CONFIRMED_UNRELATED_DEFECT** (D1–D3), characterized behavior (C1–C5) |

No finding here is classified CONFIRMED_ROOT_CAUSE: no physical evidence of the network's CRC convention exists. What
would settle H-A without any acceptance change:
1. Profile B's existing `t3rx.res_same` and `res_*` keys on the field signal (a constant residual means one fixed
   convention).
2. An offline SDR capture of the control channel, decoded by the lab toolkit, testing the standard ETSI masks per data
   type.

Both are read-only. Neither is run in this phase.

## 14. Regression

| Target | Result |
|---|---|
| fw-variants A/B/C `--repro` | see §15; `.bin` and stripped ELF identical across the two builds |
| make check | repo: ok |
| make test | passed |
| make test-tier2 | 24 tests, 0 failed |
| make test-rxonly | upstream suite on the overlay: PASSED |
| make test-rxpath (`run.sh`: 4 builds + legacy + negative control) | 40 scenarios, 0 failed (n/a: 5 at the burst boundary, 2 at the register boundary); negative control fails 34 |
| make test-simcore | every scenario PASS |
| make test-sysmgr | all passed |
| make test-tools | OK (1 skipped: Windows host) |
| make sim | all scenarios passed |
| overlay host suite (incl. `dmrSoftCombTest`, `hrc7000DmrTest*`) | passed |
| Sanitizers | ASan + UBSan clean: `dmrSoftCombTest`, `hrc7000DmrTest` (RX stats build), `rxPathTest`, `rxPathTestInteg` |

Final run (`build/p1013f-reg-*.log`, overlay 29fce304 on pin a8941a69): all 12 targets exit 0, the overlay host suite
included. The first attempt's overlay-host exit 2 was T6 (a concurrent rebuild of the tree), not a test failure.

## 15. Firmware resources (Patch 0014 against 0013)

| Profile | Flash | Δ | RAM | Δ | dmr task stack, deepest | Warnings | `check-no-rf` |
|---|---|---|---|---|---|---|---|
| A `rx-only-sysmgr` | 454,568 | +68 | 153,104 | +24 | 656 of 2048 (was 468) | 0 | PASS |
| B `rx-only-diag` | 450,160 | +68 | 153,080 | +32 | 656 of 2048 | 0 | PASS |
| C `rx-only-freqdiag` | 452,068 | +68 | 153,136 | +32 | 656 of 2048 | 0 | PASS |

The stack grows by the 196-byte copy in the take. The least free stack of any task is still the idle task's 120 B,
unchanged. Timing: one 196-byte copy per combined burst, in the dmr task, outside the interrupt. SHA-256 of each image (`.bin`, identical in both `--repro` builds):
A `214fc4eab9cf8cb88bb45535557d1836a5ab59b7390dc432fcefc61325b31dde`,
B `5fb80bbd43ddb2ce26012bd0bb2f6f6acb20b156cd77ad462af31c8f40e85a7b`,
C `9f2dad5011fd5083227d13a6577463a1d0cbc40e26565dfe758a2e2d833a4bcc`.
The unstripped ELF and the map differ between the two builds; the `.bin` and stripped ELF do not. The images are not committed.

## 16. Reassessment of earlier conclusions

| Phase | Conclusion | Now |
|---|---|---|
| 10.5 (29e) | the engine's CRC check is standard | HOST_VERIFIED (independent vectors) |
| 10.5 | counters cannot say where the CRC goes wrong | SOURCE_VERIFIED; partly superseded by the combiner inference (§13) |
| 10.5 | the signature suggests a systematic cause | MODEL_ONLY; now narrowed to "content intact, check disagrees" |
| 10.6 (29f) | SDRTrunk decodes our synthetic TSCC; it auto-detects alternate CSBK masks | HOST_VERIFIED (its unit tests and classes, JDK 21); the mask detection is a README/issue-level fact |
| 10.8 (29h) | AF mode, no offset compensation; a decision-level shift breaks the CRC before sync | SOURCE_VERIFIED (datasheet, driver) / MODEL_ONLY (shift); **as the sole field cause: DISPROVEN by the combiner counters (§13), as modeled** |
| 10.8 | DAC C 1762 vs 1850 | INSUFFICIENT_EVIDENCE (lead) |
| 10.9 (29i) | the zero-burst lab result against a reference failing its own CRC target proves nothing | stands (HOST/lab record) |
| 10.11 (29j) | the SDR and the DM32 both see the generator ~3.9 kHz low | MODEL_ONLY / INSUFFICIENT_EVIDENCE (no calibrated counter) |
| 10.12 (29k) | F01 counter fix; field failure not reproduced | HOST_VERIFIED; the 32-scenario corpus covered the engine boundary only (T1); its outcomes hold with the exact clock and through the driver |
| 10.12 | hypothesis 2 (non-standard CRC) weakened by "202 changes" | reversed: changes at that rate are expected under H-A with moderate noise (§13) |
| 10.13 | D1–D3 | HOST_VERIFIED defects, fixed; HARDWARE_NOT_VERIFIED |

No conclusion is HARDWARE_VERIFIED by this phase.

## 17. HOST_VERIFIED and HARDWARE_NOT_VERIFIED

| Item | HOST_VERIFIED | HARDWARE_NOT_VERIFIED |
|---|---|---|
| Patch 0014 combiner behavior | yes (before/after, sanitizers, concurrency by signal) | yes: never run on the radio |
| Driver classification, slot labels, queue, lifecycle through the register boundary | yes (mocked registers) | the chip's real RX_TYPE_INFO timing, duplicate interrupts, RX RAM timing |
| Exact clock, duplicate scenarios | yes | — |
| Soft tap values and scale on the HR_C7000 | — | yes (the scale 24 is the HR_C6000's, assumed) |
| H-A (CRC convention) | MODEL_ONLY | yes: needs `res_same` or a capture |
| Demodulator, AF path, DC offset | MODEL_ONLY | yes |

## 18. GO / NO-GO

| Decision | Verdict | Why |
|---|---|---|
| Merge Patch 0014 into the overlay queue | **GO** | three reproducible defects, failing-before/passing-after tests, guard test, +68 B flash, all regressions pass |
| Test framework changes (exact clock, register boundary, corpus) | **GO** | independent oracles, negative controls, no outcome change |
| Install any 10.13 image on the radio | **NO-GO** | not requested, no kit, HARDWARE_NOT_VERIFIED; the existing kit stays PROPOSED and untouched |
| Claim a root cause | **NO-GO** | H-A is the strongest hypothesis, not confirmed |
| Any acceptance, CRC or RAS change for H-A | **NO-GO** | forbidden; NOT_SUPPORTED even if confirmed |
| Next step | **GO (offline/read-only)** | profile B `t3rx.res_same` on the field signal, or an SDR capture decoded offline |
