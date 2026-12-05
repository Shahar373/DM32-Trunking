<!-- SPDX-License-Identifier: MIT -->
<!-- Copyright (c) 2026 The DM32-Trunking Authors -->

# Diagnostic protocol (debug link, read-only views)

What a DM32-Trunking image reports over upstream's debug link, how a tool finds out which keys an image has, and
what each counter means. The authoritative key list is the overlay's `docs/spec/debuglink.md` (sections 0, 40, 41,
42, 43); this page adds versioning, reset epochs and interpretation for lab work (research/29i, 29j).

Everything here is **read-only**: `view` only. The lab tools (`tools/dm32-lab.py`, `hardware/lab-kit`) refuse any
other debug-link command, and `tools/check-repo.sh` checks that they call the debug tool in one place.

## 1. Sections

| # | Name | Switch | Without the switch | Content |
|---|---|---|---|---|
| 0 | `core` | always | — | radio state; `view`, `can_tx`, `lab_no_rf`, `rssi_dbm`, `noise` among many |
| 30 | `t3` | `CONFIG_DMR_TIER3` | `t3.built=0` | the Tier III engine: state, CSBK and CRC counts |
| 40 | `t3_mgr` | `CONFIG_T3_MGR` | `t3m.built=0` | System Manager Listen: starts, stops, why, `t3m.diag` |
| 41 | `t3_rx_diag` | `CONFIG_T3_MGR` | `t3rx.built=0` | control bursts given to the engine, CRC re-checked in the core |
| 42 | `dmr_rx` | `CONFIG_DMR_RX_STATS` (profile B) | `dmrrx.built=0` | the modem driver's own receive counters |
| 43 | `freq_diag` | `CONFIG_FREQ_DIAG` (profile C) | `freqdiag.built=0` | read-only AF phase range (HR_C7000 PHASE_OUT), FD6818 status and AFC words, a validity verdict; counts only, no Hz (research/29j) |
| 44 | `dmrip` | `CONFIG_DEBUGLINK_DMRIP` (off) | — | in no profile (43 before patch 0012) |

## 2. Versions

| Key | Where | Meaning |
|---|---|---|
| `view` | `core` | upstream's view layout version (6). Not changed by the overlay. |
| `t3m.diag` | `t3_mgr` | the overlay's diagnostic key version. **5** (patch 0011): `lab_no_rf` in `core`, section 42 exists (it may still say `built=0`). **6** (patch 0012): section 43 `freq_diag` exists (it may say `built=0`). **7** (patch 0013): with `CONFIG_DMR_RX_STATS`, `t3rx.pdu_mbc_hdr pdu_unknown pdu_rejected pdu_mbc_done pdu_mbc_orphan` and `dmrrx.usbd dt_reserved rc` (research/29k). |
| `freqdiag.built`, `freqdiag.have` | `freq_diag` | built with `CONFIG_FREQ_DIAG=y`; the board gives a sample (DM32: yes). |
| `dmrrx.built` | `dmr_rx` | 1 only in a build with `CONFIG_DMR_RX_STATS=y`. |
| `dmrrx.have` | `dmr_rx` | 1 when the board's modem driver keeps the counters (HR_C7000: yes). |

Images in the field and what they answer:

| Image | `t3m.diag` | Section 40 | Section 41 | Section 42 | Section 43 | `lab_no_rf` |
|---|---|---|---|---|---|---|
| Phase 10.3 (installed, `31278dd3`) | absent | absent | absent | absent | absent | absent |
| patch 0010 (`3d5acbda`) | absent | yes | yes | absent | absent | absent |
| Phase 10.9 profile A (`b8e4341c`) | 5 | yes | yes | `built=0` | absent (43 = `dmrip`, not built) | 1 |
| Phase 10.9 profile B (`b8e4341c`) | 5 | yes | yes | yes | absent | 1 |
| Phase 10.11 profile A (`2278f977`) | 6 | yes | yes | `built=0` | `built=0` | 1 |
| Phase 10.11 profile B (`2278f977`) | 6 | yes | yes | yes | `built=0` | 1 |
| Phase 10.11 profile C `rx-only-freqdiag` (`2278f977`) | 6 | yes | yes | yes | yes | 1 |
| Phase 10.12 profiles A/B/C (patch 0013) | 7 | yes | yes | as 10.11 | as 10.11 | 1 |

A tool must not infer "the receiver saw nothing" from a missing section. `dm32-lab.py collect` records each
section's availability as `section` (read by name), `walk` (taken from one full `view --json` walk because the
debug tool does not know the name, as upstream's `rfoundry_debug.py` does not), or `absent`.

## 3. Interpretation

| Key | Means | Does not mean |
|---|---|---|
| `core.can_tx` | the board's band table has a transmit band (hardware) | that this build can transmit |
| `core.lab_no_rf` | 1: receive-only lab build, every keying refused | — (0 on an RX-only image is a fault: `dm32-lab.py` AC7 fails) |
| `t3.tx_built` | 0: no Tier III transmit code linked | — |
| `rssi_dbm` | HR_C7000 register 0x67 as upstream reads it, no DM32-specific correction: reads high | a calibrated level |
| `noise` | register 0x65 + 25: the squelch's noise metric | a noise floor in dBm |
| `dmrrx.bursts` | bursts the modem framed (a sync was found) | valid bursts |
| `dmrrx.acquired` | the first usable burst after a receiver restart | every burst |
| `dmrrx.err_*` | a check the modem itself reports failed, per burst | the core's CRC (that is `t3rx.crc_*`) |
| `dmrrx.analog_init` | the analog control word written at modem set-up | a register read (there is no documented safe read) |
| `t3rx.chip_ok_crc_bad` | the modem passed it, the core's ETSI check failed it | — (the core never accepts it) |
| `diag` `crc` (modem line 3) | bursts of **every** kind with the modem's verdict failed: CSBK, MBC, data and PI headers, but also idle (Golay), voice LC (RS/Golay), voice B–F (QR) and data blocks (research/29k §4) | failed control bursts only; `crc` − `D` is not a lower bound on control failures |
| `diag` `C` | CSBK, MBC header **and continuation**, counted after the driver queue | CSBKs alone (`t3.csbk` counts good CSBKs and good MBC headers) |
| `t3.crc_bad` | the engine's software check failed: a CSBK, MBC header or single continuation once per burst; a data header only when its own CRC fails (patch 0013; before it, a good non-UDT header counted too); a UDT once per message; the middle block of an MBC longer than two blocks (other than the FID 0x08 grant), which is checked alone. Not counted (patch 0013): a header or continuation whose CRC passed but that the engine refuses (`t3rx.pdu_rejected`) | the modem's verdict; bursts inside the 60 ms settle window or of another CC; a refusal after a good CRC |
| `t3rx.pdu_*` | `t3m.diag` 7: what the engine made of bursts with a good CRC: MBC headers among `t3.csbk`, unknown opcodes or FIDs, refused (malformed or unsupported), MBCs whole, orphan continuations. Single CSBKs = `t3.csbk − pdu_mbc_hdr`; parsed = `t3.csbk − pdu_unknown` | messages acted on (a parsed CSBK for another system is still parsed) |
| `dmrrx.usbd`, `dt_reserved`, `rc` | `t3m.diag` 7: of `dmrrx.unusable`, data type 11 (USBD, a standard type the driver does not pass on), types 12–15, the reverse-channel sync | that USBD is received or decoded: the modem's handling of these types is not known (HARDWARE_NOT_VERIFIED) |
| `t3.ticks`, `t3rx.ticks` | the same value: slot ticks since the call layer started, cumulative | ticks since the engine started (not reset by a start; compare differences) |

Measured on hardware so far (research/29h, 29i): with the generator on, `rssi_dbm` about −54 dBm; off, about
−101 dBm; HUNT entered; zero DMR bursts, zero timing ticks, zero CSBK. Everything else in this table is from the
source and host tests, not from the radio.

`freq_diag` (profile C, research/29j) is read differently from the counters:

| Key | Means | Does not mean |
|---|---|---|
| `freqdiag.phase_center` | the midpoint of the modem's AF phase range, in counts | a frequency offset in Hz: the scale is not calibrated on the DM32 |
| `freqdiag.phase_clip` | which extreme sits at the inferred limit; `max` makes the center a lower bound | that the limit rule is verified on this radio |
| `freqdiag.valid`, `reason` | the sample passed every rule (state, race, settling, ordering, PLL, clipping, flat range, age) | that the receiver is on frequency |
| `freqdiag.afc_reg` | the RF chip's register 0x73, raw | that it controls or reports an AFC |
| `freqdiag.samples` | samples taken (monotonic until boot) | DMR traffic |

Sampling happens only when the section is viewed, at most every 250 ms, and only in digital receive. Nothing is
written.

## 4. Reset epochs

| Counters | Cleared by |
|---|---|
| `dmrrx.*` | boot, the driver's RESET_COUNTERS (each DMR start) |
| `t3.*`, `t3rx.*` | each engine start (Listen) |
| `t3m.*`, `freqdiag.samples invalid_samples rate_limited` | boot only |
| `core.*` | live values, not counters |

`dm32-lab.py evaluate` compares two snapshots by difference. If any counter went down, or `t3m.starts` changed,
the snapshots are in different epochs and `AC9_counter_epoch` makes the delta-based criteria INCONCLUSIVE instead
of reporting a false zero or a negative rate.

## 5. Privacy

No section reports a radio ID, talkgroup, address, payload, frequency or CRC residual. `dm32-lab.py` drops any key
not on its allowlist (`ALLOW`), so a newer image cannot leak a key the tool has not reviewed. Host tests
(`dmrRxViewTest`, `t3ViewTest`) check each key comes from its own counter.

## 6. Reference gate before a radio test

`dm32-lab.py reference ANALYSIS.json` reads a `dmr-4fsk-analyze.py` result of the signal generator and answers
READY (exit 0), NOT_READY (1) or INCONCLUSIVE (3):

| Check | Limit |
|---|---|
| bursts | at least 100 |
| CRC valid | at least 99% |
| offset | within 0.3 level steps (step 648 Hz) |
| deviation scale | 0.85–1.15 |
| outer/inner ratio | 2.7–3.3 |
| MER | at least 20 dB |

NOT_READY suggests the generator correction (`--offset-hz` = minus the measured offset). The recorded bench
reference (93.37% CRC, −3911.1 Hz, MER 15.01 dB) is NOT_READY. A radio test against it says nothing about the radio.
