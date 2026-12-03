# 08 — Memory analysis: full vs DMR-minimal vs lab RX-only

The same builds as doc 07 (RadioFoundry `a8941a69`, dm32, GCC 14.2.0, `-Os`, no LTO, 2026-12-03). The static numbers
come from the linker, `csky-elf-size -A`, `csky-elf-nm` and upstream's static stack checker (`make stack-check`). They are
VERIFIED. Run-time numbers (heap low-water mark, actual stack depth, CPU) need a running radio and are **UNKNOWN**.
Per-variant raw reports: `build/fw-variants/<variant>/` (`tools/fw-variants.sh`, not committed).

## 1. The RAM map (`platform/hrc7000/common.ld`, `boards/dm32/memory.ld`)

SRAM is 288 KB at 0x10000. RadioFoundry may use **0x10000-0x43A00 = 211,456 B** (`memory.ld:33`). Above that,
0x43A00-0x58000 is the codec's window, where the stock AMBE+2 code runs (`memory.ld:20-21`). The image never links
anything there. The order inside the RAM region (`common.ld`):

```
0x10000  .vectors  .ramfunc (code run from RAM)
         .ram_lo   (zeroed early state, then the 2 KB interrupt stack: __irq_stack_bottom/top, common.ld:79-81)
         .data  .bss
         .rtos_heap (configTOTAL_HEAP_SIZE = 33,280 B, freertos_board.h:15), last (common.ld:119-125)
         __stack_top = __rtos_heap_end - 8 (common.ld:129): the start-up stack is the heap's top, before the scheduler
         ... unallocated ...
0x43A00  codec window
```

Nothing is placed after `.rtos_heap`, so the bytes between `__rtos_heap_end` and 0x43A00 are not used by any section,
stack or heap. Upstream's code has no `sbrk`/`malloc` arena there: the C library's heap is not used, and FreeRTOS
`heap_4` lives in `ucHeap` inside `.rtos_heap`. The board's DMA does not write into this SRAM. The modem's 6 KB
`MODEM_BSS` is in the HR_C7000's own SRAM at 0x18004F90 and is not counted in RAM.

| Symbol | full | minimal | rx-only-lab |
|---|---|---|---|
| `__irq_stack_bottom` .. `top` | 0x189A0..0x191A0 | 0x14338..0x14B38 | 0x14270..0x14A70 |
| `__rtos_heap_start` | 0x37D18 | 0x2CAA8 | 0x2C798 |
| `__rtos_heap_end` | 0x3FF18 | 0x34CA8 | 0x34998 |
| `__stack_top` (start-up) | 0x3FF10 | 0x34CA0 | 0x34990 |
| **unallocated up to 0x43A00** | **15,080 B** | **60,760 B** | **61,544 B** |

## 2. Sections (bytes)

| Section | Memory | full | minimal | Δ | rx-only-lab |
|---|---|---:|---:|---:|---:|
| `.text` | flash | 604,800 | 368,372 | −236,428 | 346,232 |
| `.rodata` | flash | 161,140 | 81,828 | −79,312 | 80,828 |
| `.vectors` | RAM | 512 | 512 | 0 | 512 |
| `.ramfunc` | RAM (+ flash copy) | 13,196 | 8,272 | −4,924 | 8,144 |
| `.ram_lo` (incl. 2 KB IRQ stack) | RAM | 23,572 | 10,472 | −13,100 | 10,400 |
| `.data` | RAM (+ flash copy) | 824 | 564 | −260 | 564 |
| `.bss` | RAM | 124,992 | 97,592 | −27,400 | 97,004 |
| `.rtos_heap` (heap) | RAM | 33,280 | 33,280 | 0 | 33,280 |
| **RAM total** | | **196,376** | **150,696** | **−45,680** | **149,912** |
| `.modem_bss` | modem SRAM | 6,144 | 6,144 | 0 | 6,144 |

"Stack" is not a section of its own. The task stacks are allocated from the RTOS heap at start-up. The interrupt stack
is in `.ram_lo`, and the start-up stack is the heap's top, which is reused once the scheduler runs.

The largest RAM objects in the minimal image (`csky-elf-nm --size-sort`): the display frame buffer `fb_words`
34,100 B, `ucHeap` 33,280 B, a 7,168 B `state` block, the 4 KB modem-SRAM `buffer`, the radio state machine `sm`
3,536 B, and the Tier III engine `t3m` 2,228 B, plus its view and shared state (~2.2 KB).

## 3. The 920 B vs 15,080 B question

`boards/dm32/config.mk:3-6` says the image "keeps about 920 B" of RAM free. The linker says 15,080 B. Both were
checked:

1. **Is the linker number real?** Yes. §1 shows the layout. Nothing is placed after the heap, and the linker's "RAM
   used" is the sum of the six sections above (512 + 13,196 + 23,572 + 824 + 124,992 + 33,280 = 196,376 B). The
   15,080 B between 0x3FF18 and 0x43A00 is not used by any section, stack or the heap.
2. **Where did 920 B come from?** The sentence was written in upstream commit `e51c5e81` (2026-11-21, "Satellite TLE
   tracking"). That commit and two later ones were built with the same toolchain (scratch builds, not committed):

| Commit | Date | RAM used | Free | Note |
|---|---|---:|---:|---|
| `e51c5e81` | 2026-11-21 | 206,336 B | 5,120 B | wrote "about 920 B"; the heap was then inside `.bss` (163,796 B) and the start-up stack a separate section |
| `ddd061a7` | 2026-11-22 | 206,704 B | 4,752 B | parent of the RAM rework |
| `454a5b76` | 2026-11-22 | 200,032 B | 11,424 B | "RAM: one settings slot buffer, the start-up stack in the RTOS heap, a safe-area frame buffer" |
| `a8941a69` (pin) | | 196,376 B | 15,080 B | |

   None of these builds has 920 B free. The likely reading, not proven: 920 B was the figure under a stack or
   feature arrangement at the time of writing (before the start-up stack moved into the heap in `454a5b76`), and
   the sentence was not updated afterwards. **Conclusion:** the comment is stale. At the pin the link-time free RAM is
   15,080 B (full), and the minimal build adds 45,680 B to that.
3. **What the linker cannot see:** how much of the RTOS heap is used at run time. `freertos_board.h:9-10` budgets
   27.3 KB of the 32.5 KB heap for task stacks, queues and locks, "about 4.2 KB spare at the most". The real low-water
   mark (`tasks.heap_min_free` over the debug link) is **UNKNOWN** without a radio.

## 4. Stacks (static analysis, `make stack-check`)

Upstream's checker walks the call graph from each task's entry with GCC's `-fstack-usage` frame sizes and adds the
port overhead (68 B) and a 128 B margin. Bytes **free** at the deepest path:

| Task | Stack | full | minimal | rx-only-lab |
|---|---:|---:|---:|---:|
| start | 2,560 | 316 | 328 | 328 |
| host | 3,008 | 1,020 | 1,340 | 1,340 |
| input | 1,024 | 400 | 400 | 400 |
| radio | 3,104 | 620 | 676 | 684 |
| ui | 2,064 | 268 | 276 | 276 |
| audio | 6,144 | 1,608 | 1,616 | 1,616 |
| dmr | 2,048 | 480 | 1,384 | 1,384 |
| dmrrf | 1,024 | 452 | 452 | 524 |
| gps | 1,536 | 988 | 1,004 | 1,004 |
| timer | 1,024 | 532 | 532 | 532 |
| idle | 576 | 120 | 120 | 120 |
| start-up (before the scheduler) | 2,048 | 1,544 | 1,544 | 1,544 |
| irq (13 handlers, one at a time) | 2,048 | 1,172 | 1,496 | 1,496 |

All are "ok" in all three. The checker reports one unresolved pointer call (`dmrPrivacyApplyBurst`, the privacy scheme
table) and six recursive functions, counted once. So the numbers are a static estimate, not a proof. The deepest
paths of most tasks run into the crash handler (`vApplicationStackOverflowHook > crash_rtos > …`), which is the worst
case by design.

**No stack or heap size was changed.** The task request was not to reduce them without evidence. The evidence
that would justify a change is the run-time high-water marks (`tasks` over the debug link, `tests/hil/test_task_stacks.py`
upstream), and those need a radio.

## 5. What else could go, without touching the DMR engine

From the sweep (doc 07 §3), RAM saved in the full image:

| Candidate | RAM | Flash | Cost |
|---|---:|---:|---|
| Zone share | 4,800 B | 18,228 B | a UI convenience (sharing a zone over DMR data) |
| Privacy (basic/enhanced, AES) | 936 B | 7,564 B | a DMR feature, but not needed for trunking research |
| Debug link | 3,680 B | 99,880 B | **keep**: it is the only diagnostic path in a lab |
| DMR trunk TX / supplementary / gateways | 504 B | 14,012 B | the lab image removes them (doc 09) |

The heap and the frame buffer are the two largest objects. Shrinking either needs run-time measurement first:
heap high-water for the first, and a UI decision for the second.

## 6. Budget for development (minimal image)

| | Available |
|---|---|
| Flash | 442,084 B free (of 901,120) |
| RAM, link time | 60,760 B free (of 211,456) |
| RAM inside the heap | ≤ 4.2 KB by upstream's estimate; real value UNKNOWN |

New static state should go in `.bss` (link-time checked) rather than the heap, so the linker keeps counting it.

## 7. Status

| Item | Status |
|---|---|
| Section and region numbers, all three variants | VERIFIED (link) |
| 15,080 B free at the pin is unallocated RAM | VERIFIED (linker script + symbols) |
| The 920 B comment is stale | VERIFIED for the four builds above; its original basis UNKNOWN |
| Static stack check passes | VERIFIED (static, with the caveats in §4) |
| Heap low-water, stack high-water, CPU load on the radio | **UNKNOWN** |
