<!-- SPDX-License-Identifier: MIT -->

# Phase 10.7: laboratory validation preparation

| Item | Value |
|---|---|
| Goal | Make the closed-bench validation of the Tier III receive path ready to run, offline: diagnostic privacy, firmware headroom, a Windows lab toolkit, a synthetic corpus, a test matrix, bench preparation and acceptance criteria |
| Base | repository `74192ee`; upstream `a8941a69` (pinned, unmodified); overlay patches 0001-0010; installed on the radio: `31278dd3` (Phase 10.3, 0001-0006); 0007-0010 not installed |
| Status | **Offline parts complete.** Every physical test waits for the operator's written approval. The CRC failure on the radio is **not** resolved |
| Companion | [29h](29h_PHASE10_8_HRC7000_DEEP_INVESTIGATION.md): the HR_C7000 receive investigation, hypotheses, diagnostic build sizes |

Nothing was flashed or transmitted. No network was captured. No firmware installation kit was prepared. Synthetic
data and invented identities only (Large model, net 3, sites 1-2, CC 1, invented MS addresses).

## 1. Summary

| Objective | Result | Level |
|---|---|---|
| 1. Diagnostic privacy | patch 0010: `t3rx.last_res` removed, no failed burst kept (a 32-bit hash replaces the 12 octets), every remaining diagnostic key reviewed (§2) | HOST (tests), build |
| 2. Firmware optimization | 0010: 454,292 B (-208 B), RAM -16 B; 364 B left in the 111-sector window; no safety check removed (§3) | build, reproducible |
| 3. Windows lab toolkit | `tools/dm32-lab.py`, `tools/dmr-4fsk-analyze.py`, `hardware/lab-kit/Invoke-Dm32Lab.ps1` (§4) | SIMULATION, HOST, Windows CI |
| 4. Lab test matrix | 31 cases: 3 HOST, 15 SIMULATION, 13 PHYSICAL (§6) | |
| 5. Hardware preparation | bench layout, power budget, protection, independent verification, approval file (§7) | documentation |
| 6. Acceptance criteria | AC1-AC8 with SIMULATION / HOST / PHYSICAL levels (§8) | |
| Offline validation | 66 PASS, 0 FAIL (numpy); 54 PASS, 0 FAIL (plain Python, as on Windows) (§9) | SIMULATION |

## 2. Diagnostic privacy

Patch `0010-Tier-III-t3_rx_diag-shows-no-residual-value-and-keep.patch`:

| Before (0009) | After (0010) | Why |
|---|---|---|
| `t3rx.last_res` = the last failure's residual (received CRC XOR expected) | removed | one constant residual is a CRC convention's mask, which could be access-control material |
| `t3_bad_last[2][12]`: each slot's last failed burst kept in RAM for `rep_bad` | `t3_bad_hash[2]`: a 32-bit FNV-1a hash | no burst content kept |
| | `t3_bad_res` kept only to count `res_same`, never shown | |
| residual classes by a name table | counts only (`res_no_mask` … `res_other`, `res_same`) | the class, never the value |

`tests/host/t3ViewTest.c` checks all 22 counter keys in order and that neither `last_res` nor a `=0x0000` value
appears. `docs/spec/debuglink.md` row 41 and `docs/spec/dmr-trunking.md` §6 say "no residual value".

Review of the other Tier III diagnostic output (upstream views, debug link over the owner's USB cable):

| Keys | Content | Risk | Handling |
|---|---|---|---|
| `t3rx.*` (0010) | counts, dBm, opcode, ages | none | collected |
| `t3m.*` | counts, states, staged counts | none | collected |
| `t3.csbk crc_bad grants …` | counts, states | none | collected (allowlist) |
| `t3.auth_key` | 0/1: the system has an authentication key | flag only, never the key | not collected |
| `t3.syscode`, `t3.tscc_lcn`, `t3.rx_hz`, `t3.tx_hz` | the network's identity and frequencies | identifies a network | **dropped** by the lab collector |
| `t3.own_id`, `call_*`, `cli_*`, `sd_*`, `st_*`, `supl_*`, `ahoy_src`, `divert_*`, `dgna_alias_tg` | subscriber and talkgroup IDs | personal data | **dropped** |
| `t3.last_tx` | hex of our own last transmitted CSBK (zero in the lab image) | own content | reduced to `t3.last_tx_zero` (the TX check) |
| `core` channel name, RSSI, frequency | identity of the channel | | **dropped** (only state and TX/RX times kept) |

The debug link stays as upstream has it: it is the owner's local interface. The privacy boundary for anything written
to disk is the lab collector's allowlist (`tools/dm32-lab.py` `ALLOW`): counts, states, levels and flags only. The
collector records how many keys it dropped, never which values. `tests/tools/test_dm32_lab.py` serves an invented
system code, own ID, call target, frequency, burst hex and residual from a fake debug tool and checks that none
reaches the files.

Strict CRC, 0007 (listen with an Own ID) and 0008 (listen survives scan and reload) are unchanged.

## 3. Firmware size and optimization

Measured on the sysmgr configuration, `tools/fw-variants.sh --repro` (0009 from Phase 10.6, 0010 now).

| Image | Flash (B) | RAM (B) | Window left (454,656 B) |
|---|---|---|---|
| 0009 | 454,500 | 153,096 | 156 |
| **0010** | **454,292** | **153,080** | **364** |

| Section (0010) | Bytes |
|---|---|
| .text | 359,644 |
| .rodata | 85,924 |
| .ramfunc | 8,144 |
| .ram_lo | 10,416 |
| .data | 580 |
| .bss | 100,140 |
| .modem_bss | 6,144 |
| .rtos_heap | 33,280 |

Least stack margin (`stack-check.txt`): the idle task, 120 B free. `.debug_loclists` (6,181 B) is debug data, not
flash.

Largest overlay objects (0009 map): `ui_t3mgr.o` 10,608 B (strings 1,490, `ed_select` 752, `ed_item` 660,
`chan_select` 564, `mon_item` 560), `debuglink_t3.o` 7,777 B (`debuglink_cmd_t3` 1,202, view texts 786 + 649 + 523),
`t3_profile.o` 3,658 B, `ui_svc_t3m.o` 1,830 B. Largest upstream items: `fb_words` 34 KB and `ucHeap` 33 KB (RAM),
`radio_sm_request` 4,090 B, `radio_sm_poll` 3,788 B.

What 0010 did: the `t3_rx_diag` view prints its 22 counters from one name table and a loop (-208 B flash), and
the 24-byte failed-burst copy became an 8-byte hash (-16 B RAM). The widest reply fell from 842 to 821 B.

Considered and not done:

| Idea | Saving | Why not |
|---|---|---|
| a table-driven `t3_mgr` view | under 80 B | little gain, more risk |
| dropping the CRC classes or `res_same` | about 150 B | they separate H4 from H2c-e (29h §7) |
| dropping view sections, the watchdog or the crash log | | safety and diagnostics: not removed |
| widening the window | | not allowed |

Reproducible build (0010, built twice from clean trees): `rfoundry_dm32.bin` identical,
`c33d24b368d96c6fddc00042b524a9e7d7ab839c427235fa180efb9e80d84099`; `stripped.elf` identical (`1efaf9b0…`); the ELF
and map differ only by debug paths, as in every earlier phase. `no-rf-check.txt`: PASS. Warnings: 0.

## 4. Windows lab toolkit

Workspace on the lab PC: `C:\dm32` (the existing kit's layout).

| Path | Content |
|---|---|
| `C:\dm32\DM32-Trunking` | this repository |
| `C:\dm32\RadioFoundry` | upstream at the pin (its `tools\rfoundry_debug.py` is the only radio access) |
| `C:\dm32\lab\signals` | synthetic corpus, check files, bench files, `manifest.json` (SHA-256 of each) |
| `C:\dm32\lab\runs` | snapshots (`<label>.json/.csv`), comparisons (`compare-<case>.json/.csv`), `lab-report.csv/.json` |
| `C:\dm32\logs` | one log per run of `Invoke-Dm32Lab.ps1` |

| Tool | Does | Never does |
|---|---|---|
| `tools/dmr-tscc-synth.py` | the synthetic TSCC, corpus, IQ (cs16/cf32) and AF tap files with offset, deviation, clock, noise, clipping, AC coupling, polarity | send anything; it writes files |
| `tools/dmr-4fsk-analyze.py` | independent 4FSK decoder and analyzer (29h §10) | print a payload, system code or residual |
| `tools/dm32-lab.py` | `matrix`, `signals`, `verify`, `collect`, `compare`, `report`, `bench-plan` | write the radio, run anything but `view`, key a transmitter, start a generator |
| `hardware/lab-kit/Invoke-Dm32Lab.ps1` | the same actions from PowerShell 5.1, logged | the same; it dot-sources `windows-kit\Dm32Kit.ps1` and runs its read-only guard on every `view` it will issue |

Read-only collection: `collect` runs `rfoundry_debug.py --port COMn view --section S --json` for `core`, `t3`,
`t3_mgr`, `t3_rx_diag`, `tasks`, `dmr_call`. The command is built in one place and asserted to be `view`. A section
that an older image lacks is recorded as missing.

Comparison: counter deltas and rates per second for every `t3.*` and `t3rx.*` count, then the criteria of §8.
`compare` exits 0 PASS, 1 FAIL, 3 INCONCLUSIVE. INCONCLUSIVE when a counter is missing, fewer than 100 bursts or
under 30 s were seen, or a fraction falls between the PASS and FAIL lines. On the installed 10.3 image (no `t3rx`
section) AC1 uses the engine's own `t3.csbk` and `t3.crc_bad`; AC2 stays INCONCLUSIVE.

`bench-plan` prints a PHYSICAL case's steps only after an approval file passes: approver, date within 14 days, bench
ID, the lab frequency in the DM-32UV's receive bands, the frequency's authority, ≥ 60 dB at the DM-32UV, isolated
bench, the DM-32UV's antenna port into the power attenuator, the image's SHA-256, the case listed. It starts nothing.
Template: `hardware/lab-kit/approval.template.json`.

## 5. Synthetic corpus and signals

| Set | Content |
|---|---|
| Corpus (`hardware/lab-kit/corpus/corpus.jsonl`, 27 cases) | valid C_ALOHA, C_BCAST, unknown opcode, vendor FID; CRC without mask, not inverted, byte-swapped, MBC mask; payload flip after the CRC; FEC 1, 2, 3 bits and overload; reserved bits; CC 2; data header; all-zero PDU; slot type 3 bits and overload; C_ALOHA versions 0-7 |
| Check files (48 kHz cs16, 0.96 s) | one per SIMULATION and PHYSICAL case |
| Tap files (8 kHz s16) | AF tap cases (S10-S12, S15) |
| Bench files (960 kS/s cs16, 2.4 s, seamless loop) | PHYSICAL cases, with `--bench`; for the Pluto's cyclic buffer, after approval only |

The committed corpus equals the generator's output (`test_committed_corpus_is_the_generators`). IQ files are not
committed: `signals` makes them in seconds, and the manifest's SHA-256 catches a changed file.

## 6. Lab test matrix

`hardware/lab-kit/lab-matrix.json`; `python3 tools/dm32-lab.py matrix` prints it.

| ID | Level | Case | Expect |
|---|---|---|---|
| H1-H3 | HOST | strict CRC vectors through the firmware's own decoders; the radio core HUNT → CAMPED on synthetic bursts; the corpus | host tests |
| S1 | SIMULATION | clean TSCC | all CRC valid, BER 0 |
| S2, S3, S4 | SIMULATION | no mask; a flipped payload bit; noise on the payload | all rejected |
| S5 | SIMULATION | inverted spectrum | polarity detected, decoded |
| S6 | SIMULATION | symbol clock +200 ppm | drift measured, decoded |
| S7 | SIMULATION | site 2's control channel | decoded |
| S8, S9 | SIMULATION | +600 Hz, C/N 20 dB: adaptive / fixed slicer | 30/30 / the radio's signature |
| S10 | SIMULATION | AF clipping ±1500 Hz, fixed slicer | slot type passes, CRC fails |
| S11, S12 | SIMULATION | 20 Hz AC coupling, MS address 0 / balanced | offset -253 Hz / -14 Hz |
| S13 | SIMULATION | ADC overdrive | clipping flagged |
| S14 | SIMULATION | C/N 8 dB | noise signature |
| S15 | SIMULATION | clean AF tap | decoded |
| P1 | PHYSICAL | valid ETSI control messages | AC1-AC7 |
| P2 | PHYSICAL | invalid CRC rejection | AC8, no camp |
| P3 | PHYSICAL | synchronization: polarity and clock | observe |
| P4, P5 | PHYSICAL | single-site and multi-site synthetic profiles (`hardware/lab-kit/profiles/`) | camp; re-camp on site 2 |
| P6 | PHYSICAL | controlled levels -110 to -30 dBm | sensitivity and overload |
| P7 | PHYSICAL | generator offset ±900 Hz | margin |
| P8 | PHYSICAL | deviation and DC-content pair | level and DC sensitivity |
| P9 | PHYSICAL | HR_C7000 flag against the standard check (0009+) | AC2 |
| P10 | PHYSICAL | SDRTrunk reference on the same signal | both decode |
| P11 | PHYSICAL | two hours | AC5, AC6 |
| P12 | PHYSICAL | RX-only regression over every case | AC7 + RSP1B waterfall |
| P13 | PHYSICAL | receive-offset sweep with the radio's Freq trim (installed image) | observe: the center (29h E2) |

The lab profiles validate with `tools/dm32-t3-profile.py validate`: READY, listen only, no own ID, every TX frequency
unknown, placeholder receive frequencies (451.00000 and 451.02500 MHz) that the approved lab frequency replaces.

## 7. Hardware preparation (planned only)

**Do not activate any transmitter.** The ADALM-PLUTO is a transmitter: it stays unpowered or receive-only until the
approval. The DM-32UV runs the lab image, which has no transmit path; it still gets a full-power load, in case.

```
 ADALM-PLUTO TX ─ 20 dB ─ step attenuator (≥ 10 dB) ─┐
                                                     ├─ resistive splitter ─ 30 dB power attenuator (≥ 10 W) ─ DM-32UV antenna port
 SDRplay RSP1B  ─ 30 dB ─────────────────────────────┘                        (the attenuator is the dummy load)
 Windows PC: debug link (USB), lab toolkit, SDRTrunk on the RSP1B
 Raspberry Pi 5 (optional): headless long-run logger for P11 (RSP1B capture, collect), no network access needed
 Pluto RX port and every unused port: 50 Ω terminations. No antenna anywhere. DM-32UV antenna removed.
```

| Path | Loss | Level |
|---|---|---|
| Pluto → DM-32UV | 20 + step + 6 + 30 ≥ 66 dB | -70 dBm at the radio: Pluto about -14 dBm with the step at 10 dB |
| DM-32UV → RSP1B, if it ever transmitted (5 W, +37 dBm) | 30 + 6 + 30 = 66 dB | -29 dBm: safe for the RSP1B |
| DM-32UV → Pluto, the same | 30 + 6 + step + 20 ≥ 66 dB | ≤ -29 dBm |
| Pluto → RSP1B (monitor) | 20 + step + 6 + 30 | the generator's carrier measured before the radio sees it |

| Protection | Rule |
|---|---|
| Power attenuator | rated for the DM-32UV's full power continuously (≥ 10 W); checked before connecting |
| No direct connection | the DM-32UV never connects to an SDR without the attenuator chain |
| The lab image | its SHA-256 in the approval; `no-rf-check.txt` PASS for that image |
| Order | cables first, all powered off; the DM-32UV on, then the RSP1B; the Pluto last, at its lowest output |
| Monitoring | the RSP1B waterfall on the DM-32UV's TX frequency and the control channel for the whole session (AC7's RF part) |
| Stop | any emission from the DM-32UV, any TX indicator in a compare: DM-32UV off with the knob, Pluto off |
| ESD, connectors | torque SMA by hand; discharge before handling |

Independent signal verification: before each case, record the Pluto's carrier on the RSP1B and run
`dmr-4fsk-analyze.py` on it: offset, deviation, levels, CRC. If the analyzer does not decode a valid case, stop: the
bench, not the radio, is wrong.

Approval requirements: the approval file (§4) signed by the bench owner, naming the frequency's authority (a licensed
test frequency or the lab's authorization in a screened enclosure), within 14 days, the cases, the image SHA-256. The
operator reads `bench-plan`'s steps back to the approver before the Pluto is powered.

## 8. Acceptance criteria

| ID | Criterion | PASS | FAIL | SIMULATION | HOST | PHYSICAL |
|---|---|---|---|---|---|---|
| AC1 | standard CRC on a valid signal | crc_ok ≥ 99% of ≥ 100 bursts over ≥ 30 s | < 90% | met (S1, P1-P12 check files) | met (corpus through the firmware's decoders) | pending |
| AC2 | HW/SW CRC agreement | disagreement ≤ 1% | > 1% | n/a (no chip) | met (`t3ViewTest`, counters) | pending, needs 0009+ |
| AC3 | HUNT → CAMPED | `t3.state` camped (valid); hunt (invalid) | otherwise | n/a | met (`radioCoreTestT3m`) | pending |
| AC4 | synthetic message decoded | `t3rx.good_op` 25 (C_ALOHA), `t3.csbk` rising | otherwise | met (analyzer) | met | pending |
| AC5 | queue stability | no overflow counter moved | any moved | n/a | met (sim soak) | pending |
| AC6 | memory stability | heap drop ≤ 512 B, least stack free ≥ 64 B | otherwise | n/a | build: idle 120 B free | pending |
| AC7 | zero DM-32UV TX | no TX counter, `last_tx` zero, RSP1B shows no emission | any | n/a | met (`check-no-rf.sh`, RX-only tests) | pending |
| AC8 | corrupted messages rejected | crc_ok +0, `t3.csbk` +0, crc_bad > 0 | any accepted | met (S2-S4) | met (corpus) | pending |

A SIMULATION or HOST pass shows the logic and the tools work. Only a PHYSICAL pass, with the RSP1B's independent
decode of the same signal, says the radio receives. A firmware counter is never an RF measurement.

## 9. Offline validation results

| Run | Result |
|---|---|
| `dm32-lab.py signals --bench` + `verify` (numpy) | **66 PASS, 0 FAIL**: 27 corpus, 15 SIMULATION, 12 PHYSICAL check files, 12 bench files (`hardware/lab-kit/results/verify-simulation-numpy.csv`) |
| the same without numpy (the Windows path; bench files skipped) | **54 PASS, 0 FAIL** (`verify-simulation-plain.csv`) |
| `tests/tools/test_4fsk_analyze.py` | 13 tests OK (8 need numpy; the plain path agrees with numpy) |
| `tests/tools/test_dm32_lab.py` | 13 tests OK, with and without numpy |
| `tests/tools/test_ps_kit.py` with the lab kit | OK (parsing, ASCII, guards, paths) |
| `tests/windows/Invoke-PsKitTests.ps1` §6 | lab kit end to end under Windows PowerShell 5.1 in CI (signals, verify, collect from a fake debug tool, compare, report, bench-plan gate) |

## 10. Regression results

| Suite | Result |
|---|---|
| `make check` | PASS (upstream pin clean, repository rules including the new lab-kit rule) |
| `make test-tools` | PASS: 265 tests OK |
| `make test` (upstream Tier III host tests) | PASS: t3PduTest 1253, t3AccessTest 8678, t3SiteTest 11, t3MsTest 34398 checks, 0 failures; t3CodeplugTest passed |
| `make test-tier2` | PASS: 24 tests, 0 failed |
| `tests/sysmgr/run.sh` (overlay 0001-0010: screens, records, RX-only tests, upstream suite) | PASS (0010) |
| `tools/fw-variants.sh --repro` | PASS, identical binary (§3) |
| upstream `tools/check_doc_links.py` on the eight changed documents | PASS: 8 files, 0 broken links |

## 11. Physical tests that need operator approval

| Test | Needs | Firmware |
|---|---|---|
| E1: `diag` line 5 sampled (b29/b26) | none beyond the owner's usual read-only session | installed 10.3 |
| P1-P8, P10, P12, P13 | written bench approval (§7) | installed 10.3 |
| P9, E7 (residual classes) | bench approval **and** a separate install approval for 0010 | 0010 (not installed; no kit prepared) |
| P11 (two hours) | bench approval | either |
| 29h E9-E11 (register window, DAC C images, AIR tap) | a patch or image review, then approval | not prepared |

## 12. GO / NO-GO

| Item | Verdict |
|---|---|
| Offline toolkit, corpus, matrix, criteria, bench documentation | **GO** (complete, tested, Windows CI) |
| Patch 0010 | **GO for review**; not installed |
| Read-only `diag` sampling (E1) | **GO** |
| Closed-bench session (any PHYSICAL case) | **NO-GO** until the approval file is signed and the bench is checked against §7 |
| A firmware installation kit | **NO-GO**: not prepared, as asked, until the laboratory readiness review |
| Root cause of the CRC failures | **not determined** |
