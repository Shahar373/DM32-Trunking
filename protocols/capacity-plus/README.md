# Capacity Plus

Single-site MOTOTRBO trunking.

- **Known in outline** *(to confirm)*: no dedicated control channel. Idle radios watch a "rest channel" that the
  system moves between repeaters, and the system signals with Motorola-specific (non-FID-0) CSBKs.
- **Upstream:** nothing. Its engine ignores non-FID-0 CSBKs.
- **Sources to collect** (phase 1.4): Motorola's public system planner and brochures; published academic or hobbyist
  *descriptions* (not code) of the rest-channel signalling.
- **Legal:** proprietary protocol. Clean room only (docs/RESEARCH-RULES.md 3). Observation only on a system we own or
  have written permission to test.
- **Open:** everything. Feasibility is the first question.
