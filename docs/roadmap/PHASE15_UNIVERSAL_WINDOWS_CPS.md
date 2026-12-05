<!-- SPDX-License-Identifier: MIT -->
<!-- Copyright (c) 2026 The DM32-Trunking Authors -->

# Phase 15: Universal Windows CPS (plan)

## Goal

One Windows program for the owner's tasks that today are separate scripts: profiles (System Manager JSON and
CSV), codeplug channels, backup, compare, and the update kits' preparation and readiness checks.

## Limits

- It reuses the existing tools (`dm32-t3-profile.py`, the kits' guards); it does not add a second write path.
  Every radio write stays in the kit guard scripts, with their gates and the typed confirmation.
- It never writes calibration, codec, bootloader or protected flash regions.
- It never uploads anything; backups and codec files stay on the PC.
- It reads only radios over the documented programming and debug-link interfaces.

## Work

| Item | Notes |
|---|---|
| Profile editor | the Phase 10 profile format; validation as `dm32-t3-profile.py check` |
| Import and export | CSV/JSON as Phase 10.4 |
| Backup browser | read-only view of the owner's backups; SHA-256 shown |
| Update assistant | runs the kit's prepare and readiness scripts and shows their logs; the write step stays in the kit |
| Hebrew and English UI | RTL layout |

## Done when

Each function has a test against the emulated radio in Windows CI, and the program cannot reach a write the kits
would refuse.
