<!-- SPDX-License-Identifier: MIT -->
<!-- Copyright (c) 2026 The DM32-Trunking Authors -->

# System Manager screens (host renders)

Rendered by `tests/host/t3mgrTest --shots` on the `rx-only-sysmgr` overlay (`make test-sysmgr` writes them to
`build/sysmgr/shots`). 240×320 with the big font and the 10 px bezel (`240x320i10x5`), as on the DM-32UV, rendered
at 2×. Since Phase 10.2 the tests fail on any cut text at this geometry. The systems and values are made up. These are host renders, not
photos. The Phase 9 screens ran on the owner's radio (Physical System Manager UI: PASS); the Phase 10 screens (channel
table, sites, drafts, the new monitor rows) have **not** run on a radio (research/29).

| File | Screen |
|---|---|
| `t3m-tools.png` | Tools menu with "Trunked systems" last |
| `t3m-systems-empty.png`, `t3m-systems.png` | the 8 slots, empty and with two systems |
| `t3m-system.png` | one system's actions |
| `t3m-edit-new.png`, `t3m-edit-typing.png`, `t3m-edit-transmit.png` | the editor: a new profile, typing a number, the fixed Transmit row |
| `t3m-saved.png` | after Save |
| `t3m-delete.png` | delete confirmation |
| `t3m-monitor-off.png`, `t3m-monitor.png`, `t3m-monitor-call.png`, `t3m-monitor-counters.png` | the monitor: off, on the control channel, following a call, scrolled to Stop listening |
| `t3m-edit-unknown.png`, `t3m-edit-draft.png` | Phase 10: hold OK marks a field unknown; a draft with its unknowns marked "(needed)" |
| `t3m-systems-draft.png` | Phase 10: a draft in the systems list |
| `t3m-edit-table.png`, `t3m-edit-invalid.png` | Phase 10: table only (no plan, plan rows "Not used"); a not-valid profile and why |
| `t3m-chans.png`, `t3m-chans-full.png` | Phase 10: the channel table; full at 8 |
| `t3m-chan.png`, `t3m-chan-typed.png`, `t3m-chan-delete.png`, `t3m-chan-saved.png` | Phase 10: one channel; a new one with RX typed and TX unknown; delete asks twice; saved |
| `t3m-sites.png`, `t3m-site.png`, `t3m-site-named.png`, `t3m-site-delete.png`, `t3m-site-saved.png` | Phase 10: sites (one disabled); the site editor; a name typed; delete asks twice; saved |
| `t3m-monitor-stats.png` | Phase 10: the monitor's counters (CSBK CRC ok/bad, grants/followed, unmapped, returns, hunts, other systems) |
| `t3m-p102-slip.png` | Phase 10.2: a Plan base of "1" is refused ("Base: 100-1000 MHz, 8 digits") |
| `t3m-noplan.png` | Phase 10.2: hold OK on Plan base with a channel from the plan asks: keep frequencies, set RX unknown, keep the plan |
| `t3m-edit-plan-removed.png`, `t3m-p102-chan-kept.png` | Phase 10.2: the plan removed; the channel kept its frequencies as a typed channel |
| `t3m-chan-unresolved.png` | Phase 10.2: a plan channel the plan cannot resolve: "Unresolved", never a number |
| `t3m-chan-plan-gone.png` | Phase 10.2: a stored profile whose plan was removed by another tool, loaded with the channel off the plan |
