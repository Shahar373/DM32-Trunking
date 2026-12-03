# 06 — Embedded resource budget: unmodified RadioFoundry on the DM-32UV

From the local baseline builds of 2026-12-03 (doc 02): pinned csky-elf GCC 14.2.0, RadioFoundry `a8941a69`,
BOARD=dm32, `-Os`, no LTO. Static (link-time) numbers are VERIFIED from the linker output. Run-time numbers (heap
low-water mark, CPU load) need a running radio and are UNKNOWN.

## 1. Memory regions

| Region | Size | default build | rxonly build (`CONFIG_DMR_TRUNK_TX=n`) |
|---|---|---|---|
| FLASH (application, before the codec slot) | 880 KB = 901,120 B | 779,960 B, 86.55 %, **121,160 B left** | 765,948 B, 85.00 %, 135,172 B left |
| RAM (below the codec's RAM window) | 211,456 B | 196,376 B, 92.87 %, **15,080 B left at link time** | 195,872 B, 92.63 % |
| MODEM_BSS (board's part of modem SRAM) | 12,128 B | 6,144 B, 50.66 % | 6,144 B |

Upstream says the image "keeps about 920 B" of RAM free (`boards/dm32/config.mk:3-6`). The linker shows 15,080 B
unallocated in the RAM region. Whether the rest is taken at run time (the interrupt and start-up stacks are linker-
script symbols, not sections) is **UNKNOWN**. Until it is checked against `memory.ld` and on a radio, plan with
upstream's figure: **RAM is the binding constraint**, not flash.

**Update (doc 08 §3):** checked against `common.ld`/`memory.ld` and three older upstream builds. The 15,080 B is real
unallocated RAM (nothing is placed after the RTOS heap, and the IRQ and start-up stacks are inside `.ram_lo` and the
heap). The "920 B" comment is stale. The DMR-minimal image (doc 07) has 60,760 B free.

## 2. Sections (default build)

| Section | Bytes | Where |
|---|---|---|
| `.text` | 604,800 | flash |
| `.rodata` | 161,140 | flash |
| `.vectors` | 512 | RAM |
| `.ramfunc` | 13,196 | RAM (code run from RAM) |
| `.ram_lo` | 23,572 | low SRAM below the codec window |
| `.data` | 824 | RAM (initial values in flash) |
| `.bss` | 124,992 | RAM |
| `.rtos_heap` | 33,280 | RAM (FreeRTOS heap: task stacks and queues) |
| `.modem_bss` | 6,144 | modem SRAM |

Rxonly differences: `.text` 591,316 (−13,484), `.rodata` 160,612 (−528), `.bss` 124,488 (−504).

## 3. Approximate flash and RAM per module (default build)

From the map file, grouped by source directory. Mergeable strings are counted before merging, so the columns add up to
more than the region totals. Treat them as relative sizes.

| Module | Flash B | RAM B |
|---|---|---|
| `core/ui` | 224,153 | 52,297 |
| `core/radio` | 76,000 | 14,696 |
| `core/debuglink` | 59,508 | 3,480 |
| `core/net` | 55,105 | 9,004 |
| `core/dmr/trunk` (Tier III engine) | 21,424 | 0 (its state lives in `core/radio`: `t3m`) |
| `platform/hrc7000` | 18,298 | 17,845 |
| `core/dmr/call` | 16,621 | 1,897 |
| `drivers/modem` | 14,441 | 1,424 |
| `dmrDataService` | 13,552 | 4,569 |
| FreeRTOS | 8,341 | 388 |

**Tier III state** (code review with a clang `sizeof` probe on a different target, approximate): `t3_ms_t` 2228 B,
`radio_t3_setup_t` 732 B, `radio_t3_view_t` 720 B (twice). About 4.4 KB of RAM with TX on, about 0.4 KB less with TX off.

**Effect of `CONFIG_DMR_TRUNK_TX=n`** (map difference): `core/dmr/trunk` −9,854 B flash; `core/radio` −3,165 B flash
and −504 B RAM; `core/debuglink` −489; `core/ui` −372; app −219; `dmrDataService` −108; `dmrData` −20; hostlink +30.

## 4. Task stacks (`make stack-check`, static call-graph analysis)

Free = stack − deepest path − 68 B port overhead − 128 B margin. All tasks pass.

| Task | Stack B | Deepest B | Free B |
|---|---|---|---|
| start | 2560 | 2048 | 316 |
| host (host link) | 3008 | 1792 | 1020 |
| input | 1024 | 428 | 400 |
| radio | 3104 | 2288 | 620 |
| ui | 2064 | 1600 | 268 |
| audio | 6144 | 4340 | 1608 |
| dmr | 2048 | 1372 | 480 |
| dmrrf | 1024 | 376 | 452 |
| gps | 1536 | 352 | 988 |
| prvTimerTask | 1024 | 296 | 532 |
| prvIdleTask | 576 | 260 | **120** (least) |
| start-up (before scheduler) | 2048 | 308 | 1544 |
| irq (14 handlers, one at a time) | 2048 | 748 | 1172 |

Limits of the analysis: 75 indirect calls reachable from a task are not resolved (mostly FreeRTOS critical-section
macros and callbacks); 15 functions (17 in rxonly) have no call-graph data. The deepest audio path ends in the codec
(`@hrc_codec`), which is not in the image and is counted from upstream's table. The deepest `dmr` path is P25
trunking's trellis decoder, not DMR.

## 5. Heap

| Item | Value | Status |
|---|---|---|
| RTOS heap | 33,280 B (32.5 KB) | VERIFIED (link) |
| Task stacks allocated from it | about 22.8 KB for ten tasks | from `boards/dm32/freertos_board.h` |
| Remaining for queues, timers, run-time allocations | about 10 KB | estimate |
| Heap low-water mark on a radio | `tasks.heap_min_free` via the debug link | UNKNOWN (needs a running radio) |

## 6. Timing and CPU

| Item | Value | Source |
|---|---|---|
| CPU | C-SKY CK803S, 168 MHz, no FPU | upstream `hardware-dm32.md` |
| RTOS tick | 1 kHz; 7 priorities | FreeRTOS config |
| Task periods | `radio` 10 ms tick / 25 ms poll; `dmr` 10 ms; `dmrrf` event-driven | code |
| DMR slot | 30 ms per slot, 60 ms frame | ETSI |
| Tier III catch-up | at most 8 slot ticks per radio tick; turnarounds over 90 ms are tracked | `radio_sm.c:4459, 3591-3594` |
| CPU load per task | **UNKNOWN**: no measurement in the repository | — |

## 7. What this means for later phases

1. **Flash is not the problem** (about 118 KB free). **RAM is**: by upstream's own estimate there is about 920 B to
   spare. Any new protocol state has to come from somewhere: dropping features from the dm32 build (P25 trunking,
   NXDN, IP networking and the debug link's views are large), or shrinking the heap after measuring it.
2. Tier III itself costs about 21 KB of flash and about 4.4 KB of RAM. A second trunking engine of similar size would
   not fit without removing something.
3. The least stack headroom is in the idle (120 B), ui (268 B) and start (316 B) tasks. New code in `radio` (620 B
   left) has to watch its stack frames.
4. Before any implementation: measure CPU load and heap low-water on a radio in an authorised lab. Both are UNKNOWN
   today.
