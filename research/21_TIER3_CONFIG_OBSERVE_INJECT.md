# 21 — Tier III on the installed lab image: configuration, observation, injection

Upstream pin `a8941a69`, read only (code and `docs/`); nothing here ran on the radio. 2026-12-03. **Tier III,
Capacity Max and Capacity Plus remain NOT VERIFIED on the radio** (research/13, 18).

## 1. How a Tier III system reaches the radio

**Records** (`docs/spec/dmr-trunking-codeplug.md`; parsed by `core/radio/radio_trunk_cp.c`, `radio_t3_load()` :70).
They are keys of the codeplug settings area (KV), not part of the channel layout (`dmr-trunking.md` :888-896):

| Key | Holds |
|---|---|
| 0x0100+n | system n (0-7): header (flag bit 0 needs its key; **bit 1 transmit side: clear = listen only**, mapped to `T3_OPT_LISTEN_ONLY`, `radio_trunk_cp.c:86-87`), own ID (0 = the radio's), network model, NET, category A/B, colour code, options, fallback hold, the fixed channel plan (MS TX of the first channel, first LCN, separation code, TX-low flag, duplex split), weak level, power save, up to 8 allowed sites |
| 0x0200+i | system channel entries (the hunt list): LCN, MS RX Hz, MS TX Hz, CC; flag bit 0 = control channel, hunted in entry order; the first 8 entries count |
| 0x0300+n | the system's key (only if flag bit 0) |
| 0x0400+c-1 | channel c's tag: which system, **bit 0 transmit allowed** ("clear … never registers, affiliates or transmits, and PTT is refused") |

Talkgroups are the trunked channel's ordinary contact (talk target) and RX group list (followed talkgroups). There is
no registration field: a radio registers only with the system's transmit flag, the tag's transmit flag **and** a site
asking for it (`dmr-trunking.md` :184-188).

**A DMR ID is required even to listen**: `radio_sm.c:4145-4146` marks the system unavailable when both the system's
own ID and the radio's ID are 0 (`dmr-trunking-codeplug.md:80`).

**Tools that write the records** (all write the radio's data flash, open-firmware image at +0x700000, settings area at
its +0xE000; `hardware-dm32.md:1702`, `codeplug-settings.md:14-18`):

| Path | How | State |
|---|---|---|
| Upstream's web Codeplug Editor (Chromium, WebSerial): Systems tab, then a trunked channel in a zone | Read from Radio / Write to Radio; the fast CPS protocol (debug link 0x1C) when the radio lists it — the lab image has `CONFIG_CPS_FAST=y` | `docs/user/04-programming.md` :107-130, `09-dmr.md` :431-452; `site/static/js/codeplug/mode_t3.js` |
| `tools/cps_client.py`, `tools/cps_fast.py` | a whole codeplug image | upstream tools |
| CPKV (debug link 0x23): one key, one journaled sector rewrite | Python API `DebugLink.cpkv_set`; encoders `t3_system_record`, `t3_chan_record`, `t3_tag_record` (`rfoundry_debug.py:1026-1052`) | no CLI |

The on-radio menus cannot pick a system (`ui.md:214`).

**Staging without a flash write** (debug link op 0x22 T3, "staged in RAM until the codeplug has keys for it";
`debuglink.md` :887-935): RESET, SYSTEM, CTRL, CHAN, TG, SITE, PLAN, START, STOP, LOAD. CLI:
`rfoundry_debug.py --port P t3 setup --model M --net N --par a|b --cc CC --ctrl LCN:RX_MHZ:TX_MHZ --chan … --tg TG
--own-id ID --opts 0x21 [--no-start]`; `t3 start|stop|show`. START "starts the engine on whatever channel the radio is
on". This changes the radio's RAM state (not its flash); it is **not** in the read-only kit.

**Fit with the lab image** (`CONFIG_DMR_TRUNK=y`, `CONFIG_DMR_TRUNK_TX=n`; `config.txt`):
- the engine's `may_send()` is `CONFIG_DMR_TRUNK_TX && !LISTEN_ONLY && !unverified` (`t3_ms.c:54-56`): constant false;
  registration, random access, call requests, ACKs, status, short data, ALS, divert are all behind it; registration
  state is `listen`;
- the radio core compiles out DEREG, REJECT, CANCEL, END, STATUS, SDATA, ALS, SDPOLL, INTERRUPT, DIVERT
  (`radio_sm.c:4233-4290`); the debug link still accepts those ops and the core ignores them; `t3.tx_built=0`;
- records and staging are parsed as in any build; the UI loses only "Poll short data".

So the lab radio can be configured either way; the safer order is staging first (RAM, gone at power-off), the
codeplug only for the longer runs.

## 2. Observation

View sections (`debuglink.md` :375-382, :937-993; `core/debuglink/debuglink_t3.c`): `t3` (state off/hunt/camped/follow,
reg, syscode, TSCC LCN and frequency, slot, CC, last Aloha, the followed call, access state, last CSBK heard/sent, and
counters ticks, csbk, crc_bad, grants, followed, unmapped, returns, hunts, foreign, learned, **sent, ra_tries,
send_fail**), `t3_svc`, `t3_roam` (level, adjacent sites, `sys`, `unavail`, fallback, `other`, `why`, `refused`),
`t3_msg`, `t3_ra` (send refusals). Transmit evidence elsewhere: `core` view `last_tx_ms`, `diag` `tx 0ms`.

There is **no event stream** for the engine (no `dlog` in `core/dmr/trunk` or `radio_trunk*`); the dlog ring carries
the DMR stack's CSBK receive trace. Polling the view is the only way.

**`tools/dm32-t3-watch.py`** (new) polls `view --section t3 --section t3_roam --section t3_ra --section core --json`,
logs state, registration, grant, follow, return, hunt, call, error and roaming events to CSV and every snapshot to
JSONL, and raises a **TX alarm** (exit 4) on `t3.tx_built=1`, `t3.sent>0`, `t3.ra_tries>0`, `t3.last_tx_age_ms≠-1`, a
change of `t3.last_tx` or `core last_tx_ms≠0`. Its only debug-link command is `view`. Windows wrapper:
`hardware/windows-kit/Watch-Dm32Tier3.ps1` (read-only guard). Tests: `tests/tools/test_t3_lab.py` (events, every alarm,
replay, every key it reads exists in upstream's view code). A grant shorter than the poll period shows only as a
counter step.

## 3. Injecting synthetic Tier III traffic

| Where | What exists | Usable for the lab radio? |
|---|---|---|
| On the radio | **Nothing** feeds synthetic bursts or CSBKs into the receive side: no debug-link command, test mode or replay (`debuglink.md` :87-122). AIR (0x24) needs a bench build (`CONFIG_AIR_RAW`) and its `tx` keys the transmitter; DETOUR is only in `CONFIG_DEBUGLINK_DMRIP` builds | **No.** Adding an injection hook would be a firmware change (new image, new approval) and would test the engine, not the receiver |
| Host, PDU level | `t3ReplayTest` (JSONL recordings + manifest), `t3MsTest`, `t3AccessTest`, `t3PduTest`, `t3CodeplugTest`, `t3ViewTest`, `radioCoreTest`; this project's `simulation/` (t3gen synthetic site, t3sim, scenarios, 24 h soak) and `tests/simcore` (the receive path through the radio core, lab build) | Yes, already in CI: the engine of the lab build follows synthetic sites with 0 sends (research/11, 12) |
| Host, burst level | `t3SiteTest` replays a TSCC through the real CACH/SLC/BPTC chain | Yes (upstream) |
| Over the air | an authorised Tier III source: a licensed system, or a test set / TSCC generator operated under authorisation, conducted into the radio through attenuation | The only way to exercise the radio's receiver, demodulator and timing (hardware/TIER3_LAB_PLAN.md) |

This repository does not generate a transmit waveform: building one (BPTC, slot type, sync, CACH, 4FSK at
4,800 sym/s, RRC α 0.2) would make an RF source out of the project, and on air it is only lawful from authorised
equipment. **Status: NOT_IMPLEMENTED by decision.** The lab plan names what the source must emit.

**`tools/dm32-t3-lab.py`** (new) keeps one lab profile consistent across the three views: the staging command
(listen only, `--no-start`), the Codeplug Editor values (transmit flags clear) and the host replay. Its default profile
is t3gen's synthetic site (a test checks the two agree, and that upstream's real `rfoundry_debug.main` turns the staging
command into exactly the expected debug-link calls). It refuses options without listen-only or with registration,
ambient listening, kill, stun or accept-bad-CRC, a DMR ID of 0, frequencies outside the receive bands, and — for the
radio outputs — a profile without an `authorisation` entry.

## 4. UI on the radio (upstream, as built)

A system is chosen by selecting a trunked channel in a zone; leaving the channel stops it. Home shows the system name
and its state (Ready, Registering, Searching, Other system, Reg. refused, Calling, In call, Refused, Fallback, System
not set up); the activity area "Heard: …" or "Incompatible system"; PTT refusals give a reason ("This channel is RX
only"). Missing: an on-radio system editor, a system list, a Tier III diagnostics page; zone scan skips trunked
channels. Upstream's feature matrix: `dmr_trunk` "not recorded" on the DM-32UV. Design proposal: research/22.
