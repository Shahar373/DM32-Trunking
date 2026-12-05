<!-- SPDX-License-Identifier: MIT -->
<!-- Copyright (c) 2026 The DM32-Trunking Authors -->

# Phase 14: Stability and optimization (plan)

## Goal

Long-run stability of the RX-only System Manager images and room in flash and RAM for Phases 11–12, without
removing safety checks.

## Starting point (Phase 10.9, measured)

| Image | Flash | RAM | Least free stack |
|---|---|---|---|
| Profile A | 454,392 B (50.4% of 880 KB) | 153,080 B (72.4%) | idle task 120 B |
| Profile B | 449,620 B (49.9%) | 152,904 B (72.3%) | idle task 120 B |

The update window is 111 sectors (0xC000..0x7B000) and must not grow without a separate review.

## Work

| Item | How | Never |
|---|---|---|
| Soak tests (24 h simcore, then radio after approval) | `make sim-soak`, lab log | — |
| Queue and memory stress | host tests with full queues; heap high-water marks | — |
| Idle-task stack margin (120 B) | measure on the radio, then decide | shrink other stacks below their measured need |
| Flash: features a receive-only image never uses | switches off in the cfg, one per change, host tests per change | remove CRC checks, RX-only guards or safety checks |
| Diagnostic cost | keep `CONFIG_DMR_RX_STATS` profile B only | — |

## Done when

24 h soak with no crash record, stack and heap margins measured on the radio, and every size change in the
manifest with its reason.
