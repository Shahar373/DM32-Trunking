<!-- SPDX-License-Identifier: MIT -->
<!-- Copyright (c) 2026 The DM32-Trunking Authors -->

# System Manager profiles across the Phase 10 update and the Phase 9 rollback

This page explains how System Manager profiles move between the installed Phase 9 image (`af98e843`, firmware
`4dd4e9d4`) and the Phase 10 image (firmware `928a40b9`), and how to back them up. The design and test results are in
[`research/29a`](../research/29a_PHASE10_1_UPGRADE_KIT.md).

Nothing here was run on a radio. The rules are checked on synthetic profiles by the host tests
(`t3mgrTest`, 7 "Rollback:" flows) and by `tests/tools/test_t3_profile.py`.

## Where profiles live

A profile is in the codeplug settings area, on the **data flash**:
- system record `0x0100+n`;
- channel, site and plan entries `0x0200..0x02FE`;
- a system key, if any, at `0x0300+n`.

Neither the update nor the rollback writes the data flash. Only program flash sectors `0xC000..0x7A000` change. So
no profile is changed, moved or deleted by flashing. What changes is **the firmware that reads them**.

## What each image reads

| Stored by Phase 10 | Phase 10 reads it as | Phase 9 reads it as |
|---|---|---|
| Ready profile, no sites | the same profile | the same profile |
| Draft: control channels stored as candidates (flag `0x10`, not `CONTROL`) | a draft; never started | no control channel: never started |
| Draft: unknown model, network, category or colour code (`0xFF`, `0xFFFF`, `0`, `0xFF`) | "unknown" | coerced (model `& 3`, colour code `& 0xF`, category 1): shown wrong, never started |
| Site entry (class 1) | a site | ignored |
| Channel of an **enabled** site (class 0) | that site's channel | a system-wide channel (sites are merged into one table) |
| Channel of a **disabled** site | parked: class `0x80` (patch 0005) | **ignored**: never hunted, never mapped |
| Channel of a disabled site stored as class 0 by an older PC tool | that site's channel (off) | a system-wide channel: **hunted** (the hazard) |
| An entry class no editor knows (for example `0x81`) | kept, counted | kept |

Patch 0005 is what makes the disabled-site row safe:
- Phase 10 stores a disabled site's channels as the Tier III type's own entry class `0x80`. Classes 128-255 belong to
  the system type (upstream `channel-modes.md` 7.2), and no loader reads `0x80`.
- Enabling the site writes them back as class 0, at the same entry numbers.
- A parked channel whose site is gone is dropped on the next save.

So a rollback cannot silently start a channel record the owner had disabled. The one exception is a record that
Phase 10 itself never wrote: class-0 channels of a disabled site written by a PC tool. The check below finds them.

## Limits on the Phase 9 side after a rollback

- **Do not edit or save drafts from the Phase 9 editor.**
  - Phase 9 shows coerced values for unknown fields.
  - A save would write them as real values.
  - It also turns the candidates into channels without the control flag.
- **A profile with sites, saved from the Phase 9 editor, loses its sites.**
  - Phase 9 rewrites classes 0, 1 and 2 only: the site entries go.
  - Parked entries stay as orphans: invisible to Phase 9, dropped by Phase 10's next save.
- Deleting a profile in Phase 9 leaves its parked entries. They use entry keys until Phase 10 saves that system again.
  This is harmless, but each such entry takes one of the 255 shared entry keys.

## Backup strategy

1. **Before the update**, with the radio on Phase 9:
   `.\Export-Dm32Profiles.ps1 -Port COMx -Label before-p10`.
   It writes `C:\dm32\profiles\<time>-before-p10.json`:
   - read only: debug-link CPKV GET of `0x0100..0x0107` and `0x0200..0x02FE`;
   - never a system key;
   - never a set or a remove.

   The approval file names it. Keep it with the lab log.
2. **After the update**, before editing anything: export again (`-Label after-p10`). Its `records-sha256` must equal
   the first export's: the update does not write the data flash. If they differ, compare each system:
   `py tools\dm32-t3-profile.py compare <before> <after> --system N`, with N as in the export's `system N` lines.
3. **Before a rollback**, with the radio on Phase 10: `.\Export-Dm32Profiles.ps1 -Port COMx -Label before-rollback`.
   Its rollback check (`dm32-t3-profile.py compat`) must be:

   | Result | Exit | Meaning | Then |
   |---|---|---|---|
   | SAFE | 0 | Phase 9 reads every profile as Phase 10 does | roll back |
   | SAFE WITH WARNINGS | 1 | drafts, parked channels or sites: Phase 9 shows them differently, starts nothing Phase 10 keeps off | read the warnings; `Restore-Dm32SysmgrBaseline.ps1 -AcceptProfileWarnings` |
   | HAZARD | 2 | a disabled site's channel stored as class 0: Phase 9 would hunt or map it | open that profile in Phase 10, save it (this parks the channels), export again |

   `Restore-Dm32SysmgrBaseline.ps1` enforces this. `-Emergency` skips it only when the radio cannot run Phase 10 (an
   interrupted update): then check the profiles on Phase 9 afterwards.
4. **Restore of a profile** is not automated. The export is a JSON read-back:
   - `dm32-t3-profile.py readback` turns it into a profile file;
   - the on-radio editor re-enters it.

   Writing records to the radio over the debug link is a write and is not part of this kit.

## Offline commands

```
py tools\dm32-t3-profile.py compat   C:\dm32\profiles\<file>.json             rollback check, exit 0/1/2
py tools\dm32-t3-profile.py readback C:\dm32\profiles\<file>.json --system 2  one system as a profile (JSON)
py tools\dm32-t3-profile.py compare  A.json B.json --system 2                 two exports or profiles
py tools\dm32-t3-profile.py validate PROFILE.json                             ready / draft / not valid
```
