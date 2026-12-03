# Roadmap

Each milestone has an exit test. A milestone is done when its criteria are met **and** recorded in `research/notes/`
with the commands, the commit and the result. Phases 0-2 involve no transmission and nothing written to the radio.
Later phases need the owner's go-ahead in writing (see [docs/RESEARCH-RULES.md](docs/RESEARCH-RULES.md)).

## Phase 0: foundation (this commit)

| # | Milestone | Success criteria | Status |
|---|---|---|---|
| 0.1 | Repository structure, documentation, `.gitignore`, `.gitattributes` | files exist, `tools/check-repo.sh` passes | done |
| 0.2 | RadioFoundry pinned as a submodule | `tools/check-upstream-pin.sh` passes: gitlink = `upstream/RadioFoundry.pin` = checkout, no local changes | done |
| 0.3 | License survey | [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) complete; no GPL or non-commercial code in what we build | done |
| 0.4 | Device profile | [hardware/DEVICE_PROFILE.md](hardware/DEVICE_PROFILE.md) with verified and expected values kept apart | done, with RF revision open |
| 0.5 | Host test baseline | upstream Tier III host tests pass from the pinned tree (`make test`) | done (see research/notes/0001) |
| 0.6 | Dev environment for Windows | [docs/DEV-ENVIRONMENT.md](docs/DEV-ENVIRONMENT.md), Docker image, dev container, CI | written; Docker image and CI not run yet |
| 0.7 | Firmware compile check, unmodified, receive only | `make upstream-fw-check` builds `rfoundry_dm32.bin` with `CONFIG_DMR_TRUNK_TX=n` and the pinned csky GCC 14.2.0 | **open**: needs Docker or a csky toolchain |
| 0.8 | Project license chosen | `LICENSE` committed | open (owner) |

## Phase 1: research, no radio

| # | Milestone | Tests | Success criteria |
|---|---|---|---|
| 1.1 | Tier II baseline | upstream's whole host suite (`make test-all`), with the DMR voice, data and FEC tests listed | all pass at the pin; the list of Tier II tests recorded as our regression set |
| 1.2 | Tier III review against ETSI TS 102 361-4 | a traceability table: every PDU and procedure of TS 102 361-4 mapped to upstream code, test and status | each row marked covered, partial or missing, with a source section; upstream's own "Not done yet" list (dmr-trunking.md 10) reconciled |
| 1.3 | Tier III receive-only path isolated | the `CONFIG_DMR_TRUNK_TX=n` configuration studied: which code is compiled out, and whether any path can still key the transmitter | written argument plus a host test (upstream's `test_t3_never_keys` reviewed and extended in our tree if needed) |
| 1.4 | Capacity Plus / LCP / Capacity Max literature | per protocol: public sources, what is standard and what is proprietary, legal notes | `protocols/*/README.md` filled, every fact sourced |
| 1.5 | Capture plan | equipment list (SDR, attenuators), legal basis, which system (ideally the owner's own or a lab one) | approved by the owner |

## Phase 2: simulation and recordings

| # | Milestone | Tests | Success criteria |
|---|---|---|---|
| 2.1 | Simulation harness in our tree | builds upstream's `core/dmr/trunk` against our own test drivers, without editing upstream | runs in CI. Upstream's `t3SiteTest` and `t3ReplayTest` results reproduced |
| 2.2 | Recorded Tier III control channel replay | `RFOUNDRY_T3_RECORDINGS` with recordings of an authorised system | engine reaches *camped*, with CRC and FEC error counts recorded |
| 2.3 | Vendor CSBK survey (Cap+, LCP, Cap Max) in recordings | a passive classifier: FID, opcode, timing, slot use, never decoding content beyond headers | statistics per system; no transmit code |

## Phase 3: lab, receive only (needs the owner's go-ahead)

| # | Milestone | Success criteria |
|---|---|---|
| 3.1 | Full backups of program flash (1 MB) and data flash (16 MB) | two independent reads with matching SHA-256; factory calibration page located; stored off the repository |
| 3.2 | Restore path rehearsed on paper, then verified | the NRF-049 stock file on hand, its SHA-256 matching `aff6b4dc…`; recovery via update mode and the ROM path documented step by step |
| 3.3 | RF section (A/B) determined | recorded in DEVICE_PROFILE.md with the evidence |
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
| Upstream moves fast (1377 commits) | pinned submodule; deliberate pin moves with the baseline re-run |
| AMBE+2 licensing | never in the repository; codec taken from the owner's own radio or file |
