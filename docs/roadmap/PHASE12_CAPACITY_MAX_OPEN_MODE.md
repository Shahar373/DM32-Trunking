<!-- SPDX-License-Identifier: MIT -->
<!-- Copyright (c) 2026 The DM32-Trunking Authors -->

# Phase 12: Capacity Max Open Mode interoperability (plan)

## Scope

Receive-side interoperability with a Capacity Max system that runs **Open Mode** (no access-control
authentication), as far as the public ETSI Tier III specifications describe it. Background: research/13 and
research/26.

## Limits

- Public specifications, authorized synthetic fixtures and offline analysis only. No live network captures.
- No implementation or bypass of access-controlled functions; nothing that needs the vendor's keys, licenses or
  authentication material.
- **Full Capacity Max compatibility is not claimed** from source inspection or simulation. A claim needs a test on an
  authorized system, with written permission, receive only.
- Vendor-specific behavior lives in its own module (`core/dmr/cmax_*`, `CONFIG_DMR_CMAX_OPEN`), never in the shared
  modem driver or the System Manager core.

## Work

| Item | Source | Test |
|---|---|---|
| Map Open Mode control messages to their ETSI Tier III equivalents | TS 102 361-4, public vendor documents | table in the phase report |
| Flag messages outside ETSI as "unknown, not decoded" | — | fixtures |
| System Manager profile field "Open Mode" (read-only flag) | Phase 10 profile format | profile round-trip test |
| Simulated site with Open Mode parameters | simcore | scenario |

## Done when

The mapping table is reviewed, unknown messages are counted and never misread as ETSI ones, and simcore passes.
Status at the end: IMPLEMENTED_NOT_TESTED unless an authorized system test was run.
