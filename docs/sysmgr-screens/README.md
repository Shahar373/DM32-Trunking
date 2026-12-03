<!-- SPDX-License-Identifier: MIT -->
<!-- Copyright (c) 2026 The DM32-Trunking Authors -->

# System Manager screens (host renders)

Rendered by `tests/host/t3mgrTest --shots` on the `rx-only-sysmgr` overlay (`make test-sysmgr` writes them to
`build/sysmgr/shots`). 240×320, the DM-32UV's display. The systems and values are made up. These are host renders, not
photos: the variant has **not** run on a radio (research/27 §4).

| File | Screen |
|---|---|
| `t3m-tools.png` | Tools menu with "Trunked systems" last |
| `t3m-systems-empty.png`, `t3m-systems.png` | the 8 slots, empty and with two systems |
| `t3m-system.png` | one system's actions |
| `t3m-edit-new.png`, `t3m-edit-typing.png`, `t3m-edit-transmit.png` | the editor: a new profile, typing a number, the fixed Transmit row |
| `t3m-saved.png` | after Save |
| `t3m-delete.png` | delete confirmation |
| `t3m-monitor-off.png`, `t3m-monitor.png`, `t3m-monitor-call.png`, `t3m-monitor-counters.png` | the monitor: off, on the control channel, following a call, scrolled to Stop listening |
