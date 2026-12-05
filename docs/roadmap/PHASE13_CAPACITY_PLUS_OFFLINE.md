<!-- SPDX-License-Identifier: MIT -->
<!-- Copyright (c) 2026 The DM32-Trunking Authors -->

# Phase 13: Capacity Plus offline research (plan)

## Scope

Offline study only: what public documents say about Capacity Plus (a single-site and multi-site vendor trunking
scheme built on conventional DMR slots), and how far a receive-only monitor could follow it without anything
access-controlled.

## Limits

- No firmware feature in this phase. Results are a report and, if useful, synthetic fixtures.
- Public documents and authorized synthetic data only. No live network captures. No reverse engineering of
  vendor firmware. No GPL code.
- No subscriber tracking or private communications; no access-control bypass or key extraction.
- Anything later implemented goes in its own module and switch, outside the shared modem and System Manager core.

## Questions

1. Which signaling uses standard ETSI DMR data types (and so passes the existing strict CRC checks)?
2. Which parts are vendor-defined and undocumented in public sources (out of scope)?
3. What would a receive-only "follow the rest channel" feature need, and does any of it touch access control?

## Done when

The report answers 1–3 with a source for each statement and marks every unknown as unknown.
