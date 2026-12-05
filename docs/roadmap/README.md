<!-- SPDX-License-Identifier: MIT -->
<!-- Copyright (c) 2026 The DM32-Trunking Authors -->

# Roadmap after Phase 10.9

Plans only. Nothing here is implemented unless its own report says so. Status labels as in
[FEATURE_MATRIX.md](../FEATURE_MATRIX.md).

| Phase | Plan | Depends on |
|---|---|---|
| 11 | [ETSI Tier III completion](PHASE11_ETSI_TIER3_COMPLETION.md) | a radio that decodes control bursts (open: research/29i) |
| 12 | [Capacity Max Open Mode interoperability](PHASE12_CAPACITY_MAX_OPEN_MODE.md) | 11 |
| 13 | [Capacity Plus offline research](PHASE13_CAPACITY_PLUS_OFFLINE.md) | none (offline only) |
| 14 | [Stability and optimization](PHASE14_STABILITY_OPTIMIZATION.md) | 11 |
| 15 | [Universal Windows CPS](PHASE15_UNIVERSAL_WINDOWS_CPS.md) | the profile formats of Phase 10 |

Rules for every phase:
- No RF transmission, no physical flashing and no live network captures without a separate written approval.
- No bypass of access control, authentication, RAS or encryption; no extraction of access-control material.
- CRC validation stays strict (ETSI TS 102 361-1 B.3.12); a burst that fails it is never accepted.
- Capacity Max and Capacity Plus work only from public specifications, authorized synthetic fixtures and offline
  analysis. Protocol-specific code stays out of the shared modem driver and the System Manager core: it goes in its
  own module behind its own `CONFIG_` switch.
- No subscriber tracking, no private communications, no display of subscriber IDs beyond what a test needs.
- No GPL source copied; independent implementation from published standards.
