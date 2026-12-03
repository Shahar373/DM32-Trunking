# Roadmap

Each milestone has an exit test. A milestone is done when its criteria are met **and** recorded in `research/notes/`
with the commands, the commit and the result. Phases 0-2 involve no transmission and nothing written to the radio.
Later phases need the owner's go-ahead in writing (see [docs/RESEARCH-RULES.md](docs/RESEARCH-RULES.md)).

## Phase 0: foundation

| # | Milestone | Success criteria | Status |
|---|---|---|---|
| 0.1 | Repository structure, documentation, `.gitignore`, `.gitattributes` | files exist, `tools/check-repo.sh` passes | done |
| 0.2 | RadioFoundry pinned as a submodule | `tools/check-upstream-pin.sh` passes: gitlink = `upstream/RadioFoundry.pin` = checkout, no local changes | done |
| 0.3 | License survey | [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) complete; no GPL or non-commercial code in what we build | done |
| 0.4 | Device profile | [hardware/DEVICE_PROFILE.md](hardware/DEVICE_PROFILE.md) with verified and expected values kept apart | done, with RF revision open |
| 0.5 | Host test baseline | upstream Tier III host tests pass from the pinned tree (`make test`) | done (see research/notes/0001) |
| 0.6 | Dev environment for Windows | [docs/DEV-ENVIRONMENT.md](docs/DEV-ENVIRONMENT.md), Docker image, dev container, CI | written. CI host job runs on push. Docker image, Windows/WSL2 and the CI firmware job **not run** |
| 0.7 | Firmware compile check, unmodified, receive only | `make upstream-fw-check` builds `rfoundry_dm32.bin` with `CONFIG_DMR_TRUNK_TX=n` and the pinned csky GCC 14.2.0 | **done locally** 2026-12-03: default and rxonly build, 0 warnings, `.bin` reproducible from a fresh clone ([research/02](research/02_FIRMWARE_BUILD_BASELINE.md)). CI firmware job not run (dispatch refused, HTTP 403) |
| 0.8 | Project license chosen | `LICENSE` committed | open (owner) |

## Phase 1: research, no radio

| # | Milestone | Tests | Success criteria | Status |
|---|---|---|---|---|
| 1.1 | Tier II baseline | upstream's whole host suite (`make test-all`), with the DMR voice, data and FEC tests listed | all pass at the pin; the list of Tier II tests recorded as our regression set | open: `test-all` not run in this phase |
| 1.2 | Tier III review against ETSI TS 102 361-4 | a traceability table: every PDU and procedure mapped to upstream code, test and status | each row labelled; upstream's "Not done yet" list reconciled | **done** as a code-and-host-test matrix ([research/04](research/04_ETSI_TIER3_TRACEABILITY.md)); the T3 host tests pass (2026-12-03). Not yet checked against the standard's own text; the TS version is UNKNOWN |
| 1.3 | Tier III receive-only path isolated | which code `CONFIG_DMR_TRUNK_TX=n` removes, and whether any path can still key the transmitter | written argument plus a host test | **partial**: argument written ([research/03](research/03_DMR_CORE_ARCHITECTURE.md) §6). Finding: TX=n is not radio-wide RX-only, and the data service may still key on a T3 channel. No TX=n host test exists yet |
| 1.4 | Capacity Plus / LCP / Capacity Max literature | per protocol: public sources, standard vs proprietary, legal notes | every fact sourced | **done** ([research/05](research/05_VENDOR_TRUNKING_GAP_ANALYSIS.md)); `protocols/*/README.md` still to be aligned |
| 1.5 | Capture plan | equipment list, legal basis, which system | approved by the owner | open |
| 1.6 | Resource budget | flash, RAM, sections, stacks, heap from the baseline build | numbers recorded | **done** for static numbers ([research/06](research/06_EMBEDDED_RESOURCE_BUDGET.md)); run-time heap and CPU UNKNOWN |
| 1.7 | RX-only test image design | `tx_inhibit`, `rx_only` channels, automatic data replies off, or a build-time TX kill; a host test built with TX=n | a written design and a host test in our tree, upstream untouched | open (new) |

## Phase 2: simulation and recordings

| # | Milestone | Tests | Success criteria |
|---|---|---|---|
| 2.1 | Simulation harness in our tree | builds upstream's `core/dmr/trunk` against our own test drivers, without editing upstream | runs in CI. Upstream's `t3SiteTest` and `t3ReplayTest` results reproduced |
| 2.2 | Recorded Tier III control channel replay | `RFOUNDRY_T3_RECORDINGS` with recordings of an authorised system | engine reaches *camped*, with CRC and FEC error counts recorded |
| 2.3 | Vendor CSBK survey (Cap+, LCP, Cap Max) in recordings | a passive classifier: FID, opcode, timing, slot use, never decoding content beyond headers | statistics per system; no transmit code |

## Phase 3: lab, receive only (needs the owner's go-ahead)

| # | Milestone | Success criteria |
|---|---|---|
| 3.1 | Full backups of program flash (1 MB) and data flash (16 MB) | two independent reads with matching SHA-256; factory calibration page located; stored off the repository. Procedure: [hardware/BACKUP_RESTORE_GUIDE.md](hardware/BACKUP_RESTORE_GUIDE.md) (written, not run); offline checker `tools/verify-dm32-backup.py` (tested on synthetic files only) |
| 3.2 | Restore path rehearsed on paper, then verified | the NRF-049 stock file on hand, its SHA-256 matching `aff6b4dc…`; recovery via update mode and the ROM path documented step by step |
| 3.3 | RF section (A/B) determined | recorded in DEVICE_PROFILE.md with the evidence. Options: [hardware/RF_REVISION_IDENTIFICATION.md](hardware/RF_REVISION_IDENTIFICATION.md) |
| 3.4 | First radio run of an unmodified, receive-only RadioFoundry build | Tier II receive works; the Tier III engine camps on a lab TSCC; **no RF output** measured on a spectrum analyser or SDR throughout |

## Phase 4 and later (not planned in detail)

Our own code for vendor trunking interoperability, receive first. It is planned only after phases 1-3 show what is
legally and technically possible. Transmit stays out of scope until a separate written decision.

## Risks

| Risk | Mitigation |
|---|---|
| Losing factory calibration | phase 3.1 before anything else; upstream's protected regions |
| Wrong stock file on restore (generic 049 on an NRF radio) | DEVICE_PROFILE.md 2.4; SHA-256 check |
| Capacity Plus / Max are proprietary | clean room, public sources and passive observation only; legal review before any release |
| `CONFIG_DMR_TRUNK_TX=n` mistaken for a receive-only radio | research/03 §6; milestone 1.7 before any lab run |
| No data-flash restore tool for the DM-32UV | backups are the record; nothing writes the protected ranges |
| Upstream moves fast (1377 commits) | pinned submodule; deliberate pin moves with the baseline re-run |
| AMBE+2 licensing | never in the repository; codec taken from the owner's own radio or file |
