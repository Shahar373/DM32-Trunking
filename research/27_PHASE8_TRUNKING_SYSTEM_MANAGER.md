<!-- SPDX-License-Identifier: MIT -->
<!-- Copyright (c) 2026 The DM32-Trunking Authors -->

# 27 — Phase 8: the Tier III engine end to end, the replay converter and the System Manager on the radio

**Status: host only.** Nothing in this phase was flashed, run on the radio or tested on air. The installed baseline
(lab `d66e63a6…`, codec `658c180f…`, recovery `b6a58567…`, codec-id `dm32-049`) is unchanged and is still the image
to run. The external RF re-verification is **NOT RUN**. Tier III, Capacity Max and Capacity Plus are **not
verified**. Upstream pin `a8941a69`, unmodified. 2026-12-03.

| Part | Where | Status |
|---|---|---|
| The soak's one missed call | §1; `simulation/t3gen.c`, `t3sim.c` | explained (host) |
| End-to-end receive path: TSCC, grant, retune, voice, return | §2; `tests/simcore/` | IMPLEMENTED, host tests pass |
| Offline replay converter | §3; `tools/dm32-t3-convert.py` | IMPLEMENTED, host tests pass |
| System Manager on the radio (8 profiles, editor, monitor) | §4; `firmware/patches/rx-only-sysmgr/`, variant `rx-only-sysmgr` | IMPLEMENTED_NOT_TESTED on the radio (host UI tests pass) |
| Capacity Max Open Mode gap review | research/26 §9, research/24 §5 | review + 2 synthetic scenarios; NOT VERIFIED |
| Memory budget | §5 | static, VERIFIED by build |
| Regression | §6; research/10 Phase 8 | see there |

## 1. The 24-hour soak's missed call

Phase 7's soak followed 9,884 of 9,885 calls. The miss was a 3.0 s late-entry call (`late=10`): its first two grants
are withheld by design and the call ended before a third repeat, so only one grant was scheduled. The 1 % record loss
(`loss=10`) dropped that one grant. Nothing about the call reached the air, so no radio could have followed it.

t3gen now writes, per call, how many grants went out intact (column 11 of `calls.tsv`). t3sim reports calls with no
intact grant apart and also gives the recall over the rest. The random streams are unchanged, so every scenario's
calls and impairments are the same as before. On the soak: 1 call with no intact grant, 0 followed anyway, and the
recall over the calls that had a grant on air is 1.0000.

## 2. End to end through the radio core (`tests/simcore`)

simCoreTest drives the radio core's receive path (the same code the image runs, built for the host) with a synthetic
site from t3gen: the TSCC recording, then the payload channel when the engine retunes. Phases checked for each of 6
sites, in the lab build and the default build:

| Phase | Check |
|---|---|
| Control channel acquisition | hunt, confirm the TSCC (C_SYS_Parms, Aloha), camp |
| Channel selection | each grant for a followed talkgroup maps to an LCN on the plan |
| Simulated retune | a visit away from the TSCC within 10 ms of the grant (longer only when a lost grant forces late entry: up to 1,030 / 2,050 ms) |
| Voice delivery | the payload channel's bursts reach the DMR call layer; the fake vocoder counts decoded frames; ratio ≥ 0.85 |
| Return | back on the TSCC within 10 ms of P_CLEAR or TV_Inactive; no visit stuck |
| RX only | 0 sends in every run |

All 12 runs pass: 92-97 % of the voice frames decoded. **Limitation:** t3gen's payload bursts carry no link control.
The test injects one voice LC header per call per slot from the ground truth, so the DMR call layer opens the call.
On air the header comes from the system. `SIMCORE_VISITS=1` dumps every visit.

## 3. Offline replay converter (`tools/dm32-t3-convert.py`)

It turns a capture into the replay format the engine tests read (one JSON object per burst, research/11):

- **Input:** CSV or text, one burst per line (time, slot, colour code, data type, 12 octets), with `# key: value`
  metadata on top. `source` must be `synthetic` or `lab`. A `lab` capture must also name the `authorisation`, who
  `captured` it and the `receiver`, and must come with `--profile` (the lab system's plan). Without those it is
  refused (exit 3).
- **Output:** `tscc.jsonl`, `payload.jsonl`, `manifest.txt`, `convert.json`. Lab output is refused inside the
  repository except under `build/` (ignored), so a real capture is never committed.
- **CRC:** `--add-crc` appends the CSBK / MBC CRC (CCITT, inverted, masked: 0xA5A5 / 0xAAAA). Bad CRCs are kept and
  counted, never fixed, so the engine sees what the receiver saw.
- **Channels:** the TSCC is the channel with the Alohas; the payload channel is the one with the most voice.
- `--to-csv` writes a t3gen manifest back as CSV. The round trip (t3gen seed 6 → CSV → converter) is byte-identical
  and gives the same t3sim verdict (`tests/tools/test_t3_convert.py`, 12 tests).

The lab fixture in `tests/tools/fixtures/t3-convert/` is a stand-in made here, not a recording. No recording of a real
system exists in this project.

## 4. The System Manager on the radio

### 4.1 Build

A new firmware variant, `rx-only-sysmgr`: the lab image (`rx-only-lab.cfg`, with the no-RF patch) plus
`CONFIG_T3_MGR=y`. Its patch queue is `firmware/patches/rx-only-sysmgr/`: 0001 is byte-identical to rx-only's no-RF
patch (`fw-variants.sh` refuses to build if it differs), 0002 adds the System Manager. `CONFIG_T3_MGR` needs
`CONFIG_DMR_TRUNK`; it builds with 0 warnings on, off, and with trunking off. The variant is **not installed** and
needs its own flash approval. The installed lab and codec images do not contain it.

### 4.2 How it works on the radio

Menu → **Tools** → **Trunked systems** (the last tool). Keys: arrows move, OK selects, BACK goes back, digits type.

| Screen | What it shows | Keys |
|---|---|---|
| Trunked systems | 8 slots, numbered 1-8: the name and a state (Ready, Listening, Not usable, TX record, or "(empty) New"); then Monitor | OK opens a slot; 1-8 jumps to it |
| System (one slot) | Listen / Stop listening, Edit, Delete, Monitor | OK does it |
| Edit | 19 rows: Name, Control LCN (with its frequency), Plan base TX, First LCN, Spacing, Split, TX below RX, Model, Network, Category, Color code, Own ID ("Radio's ID" for 0), All talkgroups, Private calls, Emergency any TG, All-call, No roaming, Transmit ("Never (listen only)", fixed), Save | OK changes a choice or opens the name entry; digits type a number, OK keeps it, BACK or an arrow drops it |
| Delete system? | Delete / Keep | OK |
| Trunking monitor | State (Off, Hunting, On control channel, Following a call), System (name and system code), Control ch (LCN and CC), Tuned (MHz and slot), Call (TG or ID, and the source), Signal (dBm), CSBK / CRC bad, Grants / followed, Hunts / returns, Foreign / unmapped, TX sent ("0 / 0 no TX"), Stop listening | refreshed fast while open |

Screens rendered by the host tests are in `docs/sysmgr-screens/` (240×320).

- **Create:** OK on an empty slot opens the editor with the lab defaults (made-up frequencies, monitor and private
  on). Save checks the profile first (`t3p_check`); a problem is a toast ("Give it a name first", "Network too big
  for the model", "Color code is 0-15", "Control LCN below the plan", "Control channel outside the radio's bands"…)
  and nothing is written.
- **Edit:** the slot's record is read back into the editor. Saving replaces the system's record and its channel
  entries in one journaled codeplug write.
- **Delete:** removes the system's record, its entries and its key in one write. A system being listened to is
  stopped first.
- **Select (Listen):** the record is loaded as the staged system (the debug link's path) and started, listen only.
  "Listen" is dimmed for a slot that has no control channel, or whose record has the transmit flag (written by
  another tool): "Its record may transmit: not started here".
- Writes and starts run as storage jobs on the housekeeping task, never on the UI task (its stack is short and a
  flash erase would stall it). One job at a time: "Busy: try again".

### 4.3 RX-only guarantees kept

- Patch 0001 (no RF keying code linked) is the same as the installed lab image's; `check-no-rf` passes on the sysmgr
  image.
- Every record written is listen only: the transmit flag is never set, no key is needed, and only all-call, emergency
  on any TG, monitor, private and no-roaming can be stored (`T3P_OPTS_ALLOWED`). Registration, transmit, ambient
  listening, kill and accept-bad-CRC are refused by `t3p_check`. The start path adds `T3_OPT_LISTEN_ONLY` again.
- The Transmit row is fixed to "Never (listen only)"; OK on it says "This radio only listens".
- The monitor's "TX sent" row shows the engine's send and random-access counters, which stay 0, and "no TX" because
  `CONFIG_DMR_TRUNK_TX` is not built.
- `tests/sysmgr/check_records.py` compares the bytes written against `tools/dm32-t3-records.py` and
  `dm32-t3-lab.py`, and checks that no transmit bit is set.

### 4.4 Tests (`make test-sysmgr`)

`t3mgrTest` (81 checks: every screen on 240×320 and on the small 160×120 layout, create / edit / delete / select /
stop, digit entry, every `t3p_check` refusal), the records check, upstream's `uiFlowTest` with the new screens, the
four RX-only tests, the i18n check and upstream's host suite on the overlay tree.

**Not done:** translations. 75 new strings are English only in es, fr, it and zh (`i18n --check --allow-pending`).
On the radio, untranslated text shows in English.

## 5. Memory budget (static, from the linker map and the stack check)

| | rx-only-lab (installed) | rx-only-sysmgr | Change |
|---|---|---|---|
| Program flash | 435,768 B (48.36 %) | 442,168 B (49.07 %) | +6,400 B |
| RAM (static) | 149,912 B (70.90 %) | 150,584 B (71.21 %) | +672 B |
| Modem SRAM | 6 KB | 6 KB | 0 |
| `ui` task stack, least free | 276 B | 276 B | 0 |
| `start` task stack, least free | 328 B | 328 B | 0 |

The research/25 estimate was 3-5 KB of flash and about 600 B of RAM; the build is a little over that on flash and in line
on RAM. Flash left before the codec slot: 458,952 B. The `rx-only-sysmgr` image (`cf172d6c…`, not installed) rebuilds byte-identical, 0 warnings, and `check-no-rf` passes on it. The largest new stack frame is 80 B (the job-failure notice,
on the housekeeping task), and the deepest paths of the `ui` and `start` tasks are unchanged. The codec slot is not
touched. Run-time figures (heap, watchdog, CPU) need the radio: **NOT RUN**.

## 6. What remains unverified

| Item | Status |
|---|---|
| The System Manager on the radio (any screen, any write) | **NOT RUN**: the variant was never flashed |
| Tier III on an authorised system (hunting, following, audio) | **NOT RUN**; NOT VERIFIED |
| Capacity Max Open System Mode, listen only | **NOT VERIFIED**; CRC masks (G01) and the channel plan (G15) can stop it, only a recording answers them |
| Capacity Max Advantage Mode, Capacity Plus | NOT_SUPPORTED (proprietary) |
| External RF re-verification (RX-only on air) | **NOT RUN**; a prerequisite for INTEROP_LAB_PLAN's physical stages |
| A real capture through the converter | NOT RUN: no authorised recording exists |
| Multisite (Adjacent_Site, Vote Now) in simulation | not generated (research/26 §9) |
| Translations of the new screens | pending (es, fr, it, zh) |
| Endurance 1 h / 8 h with the sysmgr image | NOT RUN |
