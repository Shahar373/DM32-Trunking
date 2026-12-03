# 19 — Memory, stack, heap and stability of the lab image

Image `rx-only-lab`, SHA-256 `d66e63a6…` (hardware/install-kit/MANIFEST.txt), upstream pin `a8941a69`. 2026-12-03.
Static figures are from this repository's build (`build/fw-variants/rx-only-lab/`, reproduced bit for bit by
`make fw-variants-repro`). Run-time figures need the radio and are **NOT RUN** until the owner records them.

## 1. Static (VERIFIED, build)

| Region | Used | Size | Use |
|---|---|---|---|
| Program flash (application) | 435,768 B | 880 KB (0x0300C000..0x030E8000, the codec slot after it) | 48.4 % |
| RAM | 149,912 B | 211,456 B | 70.9 % |
| Modem SRAM | 6 KB | 12,128 B | 50.7 % (the codec's table window 0x18000E48..0x18003E38 is reserved with or without a codec) |
| RTOS heap (`configTOTAL_HEAP_SIZE`) | — | 33,280 B | task stacks are allocated from it at start-up (research/08) |

Stack check (`make BOARD=dm32 stack-check` on the lab tree; `stack-check.txt`): **every task fits**; port overhead
68 B and a margin of 128 B are already in "deepest".

| Task | Stack | Deepest | Free | Note |
|---|---|---|---|---|
| prvIdleTask | 576 | 260 | **120** | the least; its deepest path is the stack-overflow hook's crash capture, not normal idling |
| ui | 2,064 | 1,592 | 276 | contact lookup from the message list |
| start (startup_task) | 2,560 | 2,036 | 328 | radio_t3_load during start-up: reads the Tier III system records |
| input | 1,024 | 428 | 400 | |
| dmrrf | 1,024 | 304 | 524 | |
| prvTimerTask | 1,024 | 296 | 532 | |
| radio | 3,104 | 2,224 | 684 | scan → set_channel → radio_t3_load |
| gps | 1,536 | 336 | 1,004 | |
| host (debug link) | 3,008 | 1,472 | 1,340 | CPS fast path |
| dmr | 2,048 | 468 | 1,384 | |
| irq | 2,048 | 424 | 1,496 | 13 handlers, one at a time |
| audio | 6,144 | 4,332 | 1,616 | ends at `@hrc_codec`, counted as **4,096 B**: upstream's allowance (the STM32 codec's measured 4,046 B peak, rounded up; "not measured on this core", `tools/stack_check_edges.txt`) |
| start-up (before the scheduler) | 2,048 | 308 | 1,544 | |

Limits of the static check: one unresolved function-pointer call (`dmrPrivacyApplyBurst`, privacy schemes; no key is
configured on the lab radio), recursion in six functions counted once per cycle, 45 functions without a call graph
counted as 64 B each. So "fits" is strong but not a proof: the run-time high-water marks below are the check.

**Without a codec** (the installed image) the audio task never enters `@hrc_codec`: its real depth is far below 4,332.
**With a codec** (research/20) the 4,096 B allowance is the only figure, and it is not measured on C-SKY: the audio
task's run-time high-water mark with a codec is a required measurement before any TX discussion.

## 2. Run time (what the firmware reports; NOT RUN)

Upstream's debug link (`docs/spec/debuglink.md`, view sections `tasks`, `watchdog`, `reset`, `crash`; built in the
lab image: `CONFIG_TASK_STACKS=y`, `CONFIG_DEBUGLINK=y`):

| Key | Meaning | Threshold (upstream `tests/hil/test_task_stacks.py`) |
|---|---|---|
| `tasks.free.<name>`, `tasks.min_free`, `tasks.min_task` | each task's stack never used (FreeRTOS high-water mark) | ≥ 64 B every task |
| `tasks.untracked` | tasks the table does not know | 0 |
| `tasks.heap_free`, `tasks.heap_min_free` | RTOS heap now / least ever | least ≥ 2,048 B |
| `tasks.irq_free` | interrupt stack never used | ≥ 64 B |
| `watchdog.max_gap_ms`, `idle_age_ms`, `feeds` | longest time the idle task did not run: the CPU-load proxy (there is no CPU-load figure on this core) | below the watchdog timeout with margin; record it |
| `reset.*`, `crash` | reset cause, crash record | no unexpected reset, no record |

`hardware/windows-kit/Measure-Dm32Runtime.ps1` reads exactly these with read-only commands and writes a CSV.

**Baseline, lab image without codec (owner, 2026-12-03; research/18 §6): PASS.** 11 tasks, untracked 0; least free
stack 460 B (any task); audio task 5,820 B free; heap least free 4,960 B; watchdog max idle gap 275 ms; no crash
record. One short reading: the 1 h and 8 h runs (R2, R3) and the same with the codec are still to do. With the codec
the audio task's figure is the one to watch: its static allowance (4,096 B for the codec) is an estimate.

## 3. Plan

| Run | Conditions | Command | Pass |
|---|---|---|---|
| R1, 10 min | idle on an FM channel | `.\Measure-Dm32Runtime.ps1 -Port COM4` | thresholds of §2 |
| R2, 1 h | conventional DMR traffic on VFO (as research/18), menus used, debug link polled | `-Repeat 6 -IntervalSeconds 600` | same; `tasks.min_free` steady after the first 10 min |
| R3, 8 h | as R2, overnight; battery or bench supply logged | `-Repeat 48 -IntervalSeconds 600` | same; no reset, no crash; heap least free unchanged after the first hour (no leak) |
| R4, Tier III | on the authorised lab system, listen only, while `Watch-Dm32Tier3.ps1` runs | both scripts, one after the other on the same port | same; no TX alarm |

A falling `tasks.heap_min_free` over hours means a leak; a `min_free` under 64 B on any task means stop and report the
task name. The `ui` (276 B) and `start` (328 B) margins are the ones to watch.

## 4. With the codec (owner, 2026-12-03; research/18 §8)

| Reading | Without codec | With codec | Note |
|---|---|---|---|
| Audio task free stack (of 6,144 B) | 5,820 B | **3,700 B** | the codec path used **2,120 B** more; the static allowance of 4,096 B for `@hrc_codec` (§1) was an estimate, the measured need is about half. Audio task high-water about 2,444 B: 40 % of its stack |
| RTOS heap least free | 4,960 B | 4,960 B | the codec allocates nothing from the RTOS heap |
| Watchdog max idle gap | 275 ms | 284 ms | +9 ms with voice decoding: the CPU has headroom (a proxy; there is no load counter on this core) |
| Crash records | 0 | 0 | |

The 4,096 B allowance stays in the static check (it is upstream's and conservative); a measured 2,120 B on C-SKY is
now the figure for planning (research/25).
