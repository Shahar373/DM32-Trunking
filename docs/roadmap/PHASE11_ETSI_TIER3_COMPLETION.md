<!-- SPDX-License-Identifier: MIT -->
<!-- Copyright (c) 2026 The DM32-Trunking Authors -->

# Phase 11: ETSI Tier III completion (plan)

## Goal

Close the gaps of research/24 (Tier III ETSI gap review) for the receive side, then decide on the transmit side.
The receive path must first work on the radio: Phase 10.9 left the physical failure open (HUNT entered, no DMR
burst framed, cause not determined).

## Entry gate

| # | Gate | Evidence |
|---|---|---|
| E1 | The bench reference passes the AC0 gate (READY) | `dm32-lab.py reference` |
| E2 | Profile B on the radio frames bursts from that reference (`dmrrx.bursts` > 0) | `dm32-lab.py collect`, after an approved install |
| E3 | Strict-CRC CSBKs decoded on the radio at ≥ 99% | `t3rx.crc_ok / t3rx.bursts` |

If E2 fails with E1 READY, Phase 11 starts with the receive path (HR_C7000 configuration through documented
interfaces only), not with protocol work.

## Work (receive)

| Item | Spec | Test |
|---|---|---|
| Aloha and random access parameters parsed, not used to transmit | TS 102 361-4 | synthetic CSBK fixtures |
| Broadcast types complete (C_BCAST, all sub-types the network sends) | TS 102 361-4 | t3gen fixtures |
| Multi-block control (MBC) and UDT headers | TS 102 361-4 | t3gen fixtures |
| Hunt and registration-free camp | TS 102 361-4 | simcore |
| Site and neighbor lists | TS 102 361-4 | simcore |

## Transmit side

Out of scope until a separate review approves it. Transmit code, if ever written, goes behind its own switch,
stays out of the RX-only images (`check-no-rf.sh` must keep passing on them), and needs the external continuous TX
monitor and `--allow-rf` on every test run.

## Done when

Every receive item has a host test and a simcore scenario; the radio meets E1–E3 on an approved install.
