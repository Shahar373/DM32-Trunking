# 22 — Design: a Tier III System Manager on the radio and on the PC

**Status: DESIGN; the PC plan manager is IMPLEMENTED offline (§5).** Nothing here changes the installed image; an on-radio part needs a new image and
a new flash approval. It builds on upstream's records and debug link as they are (research/21), so a system set up by
either side is the same bytes in the codeplug settings area. Upstream pin `a8941a69`. 2026-12-03.

## 1. Goals and limits

- See, choose and check a Tier III system without the web editor; show what the engine is doing.
- Listen-only first: nothing here adds a transmit path. In the lab build every transmit control is shown disabled with
  the reason ("transmit not built"); the system header and tag transmit flags are read-only there.
- No new on-air behaviour, no vendor protocol (Capacity Max / Plus) claims.
- Small: the `ui` task has 276 B of stack left and the image 454 KB of flash left before the codec slot (research/19);
  every screen reuses upstream's list and form widgets and adds no task.

## 2. On the radio

Entry: Menu → DMR → **Trunked systems** (absent from upstream today, `ui.md:214`).

| Screen | Content | Data source | Writes? |
|---|---|---|---|
| Systems list | up to 8 systems: name, model/net, state chip of the active one, "listen only" badge | codeplug KV 0x0100+n | no |
| System detail | the header fields of research/21 §1 (model, net, category, CC, options as words, plan, own ID or "radio's ID"), its channels (LCN, RX MHz, control flag), the trunked channels that use it | KV 0x0100+n, 0x0200+i, 0x0400+c | no |
| Status | state (Off / Hunting / Camped / Following), syscode heard vs configured, TSCC LCN and frequency, level dBm, last Aloha (registration asked?), the followed call (dst, src, group) | `radio_t3_view_t`, the same struct the `t3`/`t3_roam` view sections print | no |
| Counters | csbk, crc_bad, grants, followed, unmapped, returns, hunts, foreign, learned; **sent and ra_tries in their own line** (always 0 in the lab build); "Reset counters" | as above | counters only |
| Event log | the last 32 events (state change, grant, follow, return, hunt, refusal), ring in RAM, newest first | new: a 32-entry ring filled where the radio core already updates the view (no engine change) | no |
| Edit (non-lab builds only) | name, colour code, options (listen only, follow every talkgroup, private calls), add/remove a channel entry, own ID | journaled CPKV writes, the same as the debug link's CPKV (one sector rewrite each) | yes, with a confirm screen |

Rules: the edit screens are compiled out when `CONFIG_DMR_TRUNK_TX=n` or a new `CONFIG_T3_UI_EDIT=n`; nothing on the
radio can set the transmit flags in a lab build; strings go through upstream's `TR()` tables.

Cost estimate (to be measured by a build): about 3-5 KB flash, about 600 B RAM for the event ring (32 × 16 B) and the
screens' state; stack: the screens run in the `ui` task, whose deepest path today is the message list (1,592 B), so the
new screens must stay below it — checked by `stack-check` in CI.

## 3. On the PC

Two parts, both over the existing USB cable and the existing debug link:

| Part | What | Writes? |
|---|---|---|
| **Monitor** (exists now) | `tools/dm32-t3-watch.py` / `Watch-Dm32Tier3.ps1`: events CSV, snapshots, TX alarm. Next: a live text dashboard (state, counters, last 20 events) in the same script, `--dashboard` | no |
| **Records** (exists now) | `tools/dm32-t3-records.py`: the profile → system / channel / tag records, byte-identical to upstream's encoders; decode; listen-only audit | no (prints only) |
| **Lab profile** (exists now) | `tools/dm32-t3-lab.py`: one JSON profile → staging command, Codeplug Editor values, host replay | no (prints only) |
| **Configurator** (proposed) | `tools/dm32-t3-config.py`: reads the radio's systems (`cps_fast.py read`, then decodes KV 0x0100-0x04FF with upstream's record layouts), shows a diff against a profile, and writes changes with CPKV (`DebugLink.cpkv_set`). Refuses a transmit flag on a radio whose `t3.tx_built` is 0 (no use) and in lab mode always; makes a codeplug backup first; reads back and compares after each key | yes, gated |

The Configurator is a writer of the data flash's settings area: it would go into the install kit's class of tools
(an approval file, a backup before, a read-back after), never into the read-only lab kit. Until then the owner uses
upstream's web Codeplug Editor with the values `dm32-t3-lab.py --codeplug` prints.

## 4. Tests that would come with it

Host: the radio screens against `t3ViewTest`-style views (states, counters, the event ring wrap); the Configurator's
decode and encode against upstream's `t3CodeplugTest` vectors and `t3_system_record` / `t3_chan_record` /
`t3_tag_record`; refusal of transmit flags in lab mode. Build: `stack-check`, flash/RAM budget in CI. Radio: only after
an approved image.

## 5. Implemented in phase 7: the offline plan manager (2026-12-03)

`tools/dm32-sysmgr.py`, tested by `tests/tools/test_sysmgr.py`. **IMPLEMENTED, host only; no radio access, no write.**

| Command | Does |
|---|---|
| `check PLAN` | every system through the lab profile's guards (listen only, refused options, own ID, receive bands); the plan as a whole: at most 8 systems, unique numbers 0-7 and names, at most 32 talkgroups each (`T3_TG_MAX`), at most 256 channel entries, an LCN not both control and payload; channels 1-1024 naming a system of the plan, never with transmit. Warnings: two systems with the same system and colour code (indistinguishable on air), a shared control frequency, a reserved talkgroup (FFFEC0-FFFFFF), a system no channel uses |
| `records PLAN` | the settings-area records of every system, with the channel entries numbered across systems; each system's are byte-identical to `dm32-t3-records.py`'s (and so to upstream's encoders); the listen-only audit |
| `diff PLAN --readback FILE` | the plan against records read back (a key → hex JSON): missing, extra and changed keys with field-level differences; secret keys 0x0300.. ignored and never printed; the read-back's own listen-only audit |
| `summary PLAN` | one line per system and channel |

Still design only: the radio screens (§2) and the Configurator's writer (§3). The read-back JSON has to come from a
codeplug read the owner already makes (upstream's tools); producing it from the radio is the Configurator's job.
