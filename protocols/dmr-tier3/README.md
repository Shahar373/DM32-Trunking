# DMR Tier III: verify the existing implementation

- **Standard:** ETSI TS 102 361-4 (trunking protocol), with -1 and -2.
- **Upstream spec:** `upstream/RadioFoundry/docs/spec/dmr-trunking.md` (MS side), `dmr-trunking-codeplug.md`,
  `ham-trunking.md`.
- **Upstream code:** `core/dmr/trunk/t3_pdu.c`, `t3_sys.c`, `t3_plan.c`, `t3_ms.c`; radio glue in
  `core/radio/radio_trunk.c` and `radio_trunk_cp.c`.
- **Build switches** (`config/features.mk`): `CONFIG_DMR_TRUNK` (receive engine), `CONFIG_DMR_TRUNK_TX` (access:
  registration, call requests, answers), and `CONFIG_DMR_TRUNK_SUPL` and `CONFIG_DMR_TRUNK_GW` below it. With
  `CONFIG_DMR_TRUNK_TX=n` the DM-32UV build is "a listen-only trunking receiver"; checked with `make upstream-config`
  on 2026-12-03: `DMR_TRUNK=y DMR_TRUNK_TX=n DMR_TRUNK_SUPL=n DMR_TRUNK_GW=n`.
- **Upstream tests:** `t3PduTest`, `t3MsTest`, `t3AccessTest`, `t3SiteTest`, `t3ReplayTest` (needs recordings),
  `t3CodeplugTest`, `t3ViewTest`; `radioCoreTest` has `test_t3_never_keys`. Baseline:
  [research/notes/0001](../../research/notes/0001-upstream-baseline.md).
- **Upstream's own gaps** (`dmr-trunking.md` 10): CACH short LC on some modems, late random-access veto, duplex calls
  (not planned), power save without `rx_sleep_dmr`, the interrupted talker on split channels, and a missed P_CLEAR
  while talking.
- **Our verification plan:** ROADMAP 1.2 (traceability against TS 102 361-4), 1.3 (receive-only proof), 2.2
  (recorded control channels), 3.4 (lab, receive only).
