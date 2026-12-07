<!-- SPDX-License-Identifier: MIT -->
<!-- Copyright (c) 2026 The DM32-Trunking Authors -->
# Capacity Plus rest channel pilot (receive only)

Baseline: commit 27f4cb7 (Phase 10.15), overlay 29fce304 (Patch 0014) on pin a8941a69. Branch
`feature/capplus-rest-rx`. Everything here is offline: host builds, host tests, synthetic data, the production modem
driver against mocked registers, and a C-SKY compile. No equipment was operated, nothing was transmitted or flashed, no
codeplug was changed. The radio still runs what it ran before.

Evidence labels: **HOST_VERIFIED** (reproduced here from committed code and data), **KIT_REPORTED** (from the
research kit's handoff: measured on private recordings that are not in this repository and were not re-examined
here), **HARDWARE_NOT_VERIFIED** (only a receive test on an authorized carrier can settle it).

## 1. Goal and scope

On a DMR carrier picked by hand, receive Capacity Plus Site Status CSBKs and show the last Rest LSN announced, with
the carrier and slot it was heard on and its age. Receive only.

| In | Out |
|---|---|
| the Site Status decoder (the kit's, unchanged), the observer, its debug link view and op, tap ownership with Tier III, context resets, a lab image that cannot transmit | automatic tuning to the rest channel, call following, voice or data grants, Multi-Site (Linked Capacity Plus), NET1, Capacity Max, the LSN to frequency map |

`docs/RESEARCH-RULES.md` 1 ("no new protocol implementation") predates this: the owner asked for the pilot in writing
(the brief for this branch). Rule 2 still holds: receive only, and only a system the owner runs or may test.

## 2. Where the code is

| Item | Where |
|---|---|
| Patch | `firmware/patches/rx-only-capplus/0015-...patch`, a queue of its own: its `BASE` file names `rx-only-sysmgr` (0001-0014), applied first (`tools/overlay.sh`). The 0001-0014 queue and its images are unchanged (overlay still 29fce304) |
| Overlay | `tools/overlay.sh rx-only-capplus` → **c89758e1abe7e88abe54242aec12bcc60cac391e** on a8941a69, reproducible (fixed author and date) |
| Switch | `CONFIG_CAPPLUS_REST` (`config/features.mk`, `core/config.h`), default `n`; needs `CONFIG_DMR` only, not the Tier III engine. `capplus_obs.c` refuses to compile without `RFOUNDRY_LAB_NO_RF=1` |
| Lab configuration | `firmware/configs/rx-only-capplus.cfg`: profile B (`rx-only-diag.cfg`) + `CONFIG_CAPPLUS_REST=y` (§6: profile A + the pilot does not fit the update window) |
| Decoder | `core/dmr/capplus/capplus_rest.c/.h`: the kit's file byte for byte plus `capplus_rest_candidate()` (12 octets, `0xBE`, FID `0x10`); `tests/capplus/run.sh` checks this as text |
| Observer | `core/dmr/capplus/capplus_obs.c/.h`: state, context, rules, counters, a sequence-locked copy for the view |
| Radio core | `core/radio/radio_sm.c`: `RREQ_CAPPLUS`, the state (`off`/`wait`/`tier3`/`on`), the context, `rx_tap_sync()` |
| Call stack | `core/dmr/call/dmr_call.c`: with the switch on, each queued RX event carries a sequence number (`dmr_call_rx_seq`, `dmr_call_rx_queued`) |
| Debug link | section `capplus` (44), RADIO op 44 `capplus on|off`, `tools/rfoundry_debug.py radio capplus on|off`; `t3m.diag` 7 → 8 (the section list changed) |
| Spec | `docs/spec/capplus-rest.md` and `docs/spec/debuglink.md` in the overlay |
| Research kit | `tests/capplus/kit`: the decoder, the 21 synthetic vectors, `test_capplus_rest.py`, `verify_driver_path.py`. Not committed: the kit's log replay script and handoff note, which name the private recordings and the field carriers; no log, IQ file, field message or subscriber ID is in this repository |

## 3. Decoder contract (from the kit, enforced here)

| Rule | Where checked |
|---|---|
| `DMR_BURST_CSBK`, 12 octets, octet 0 `0xBE`, octet 1 FID `0x10` | `capplus_rest_candidate`, `capplus_rest_decode` |
| the modem's CRC flag **and** `dmr_crc_ccitt` over octets 0-9 XOR `0xA5A5` against octets 10-11 big-endian; the software check runs even when the modem flagged the burst; the two failures are counted apart (one burst can raise both) | `capplus_obs_burst` |
| octet 2 bit 7 F, bit 6 L; FL and F- update; a continuation (F clear) neither updates nor refreshes | decoder + observer |
| LSN = octet 2 & 0x1F, only 1-4 accepted | decoder |
| BS sync, the context's color code; TS 0 (unknown) accepted; the slot heard on is shown apart from the LSN | observer |
| a rejected burst changes nothing: LSN, carrier, slot, time | observer, tests |
| CRC counters only for Site Status candidates | observer (counted after the candidate check) |
| the `RAS:2` label of the recordings is not an input | nothing reads it |

The field width of the LSN beyond 1-4 is not verified (KIT_REPORTED: bits 3 and 4 did not separate a 3, 4 or 5 bit
mask in the recordings).

## 4. Tap ownership and context

The call stack has one RX tap. `rx_tap_sync()` picks its owner from state alone, at every change and every tick: a
running Tier III engine, else the observer while `on`, else none. Tier III's start and stop, the observer's request,
the DMR channel's start and end go through it, so neither leaves a stale callback or removes the other's. Turning
the observer off while Tier III runs leaves Tier III's tap. With the switch off none of it is compiled: Tier III sets
and clears the tap itself, as upstream does (the radio core compiles as without the patch).

The context is the RX frequency, the color code the stack filters on, and a key of the channel or VFO, the call slot
and the codeplug. A change of any of them, or leaving `on`, clears the observation. The call stack's queue is not
emptied on a retune, so a new context takes the next event number as its mark: an event queued before the change is
`stale`, never an observation of the new carrier.

## 5. Tests (HOST_VERIFIED)

`make test-capplus` (`tests/capplus/run.sh`), run 2026-12-07 on overlay c89758e1, pin a8941a69:

| Step | Result |
|---|---|
| kit `test_capplus_rest.py`, 21 vectors + 256 values of octet 2, pinned core | PASS, exhaustive {2: 128, 3: 112, 4: 16} |
| the same on the overlay core, and under ASan/UBSan | PASS, PASS |
| the overlay's decoder is the kit's plus the candidate test (text compare) | PASS |
| kit `verify_driver_path.py` on the overlay (production HR_C7000 driver, mocked registers) | PASS: seen 22, accepted 3, slot mask 0x7, sw_crc_bad 1, chip_bad 1, continuation 1, tx 0 |
| overlay unit tests: `capplusTest` (647 checks, plain and ASan/UBSan: the kit's 21 vectors incl. wrong FID, opcode, PF, LB, length, LSN 0 and 5+, and the observer's rules), `capplusViewTest` with the switch and without | PASS |
| `capplusRxTest`, `dmr_burst_t` boundary, Tier III TX on / off | 60 checks, 0 failures each |
| `capplusRxTestInteg`, register boundary, production driver, Tier III TX on / off, and under ASan/UBSan | 58 checks, 0 failures each |
| negative control: every driver burst dropped | fails as it must (21 failures) |
| `rxOnlyLab` with the pilot built in | 12 scenarios PASSED |
| switch off, same tree: receive corpus (4 builds), RX-only lab/control (4 builds), `t3ViewTest`, `t3ViewTestMgr`, `dmrRxViewTest` | all PASS |
| without Tier III (`CONFIG_DMR_TRUNK=0`): the pilot's sources, `-Werror` | PASS (`radio_task.c` needs FreeRTOS: covered by the firmware build) |
| upstream's whole host suite on the tree (switch off) | PASS (exit 0). One earlier run failed only `dmrSoftCombTest` (Patch 0014's own test), which fails in about 1 run in 5 on this tree **and on the untouched 29fce304 tree** (5/30 and 6/30): its noise generator is shared with a timer signal handler, so runs differ. Not touched here (the pilot does not reach soft combining) |
| `make check` | PASS |
| existing regressions: `make test-rxpath` (overlay 29fce304, unchanged), `tests/rxonly/run.sh --no-upstream` | PASS |
| `make test-tools` | 358 of 360 pass (4 skipped); the 2 failures (`test_codec_prep` keep-below, `test_sysmgr_prep` keep-from front ends) fail the same on the clean 27f4cb7: not from this branch |

What `capplusRxTest` covers through the real radio core, call stack and (Integ) driver: off by default; op argument
checked; TS1, TS2 and unknown accepted; another color code, chip CRC, software CRC and both, continuation, LSN 5
rejected with nothing changed (at the `dmr_burst_t` boundary also MS sync, 11 octets, PF set); age; a voice call on the carrier still heard; retune
with a burst of the old carrier still queued (not observed); call slot and color code changes with a stale burst;
leaving and coming back; Tier III start (state `tier3`, the engine's tap), observer off during Tier III (the engine
keeps its tap), on again, Tier III stop (back to `on` with the observer's tap); Tier III with the observer off; PTT
refused; zero transmit operations, keyings and TX bursts in every run.

Mutation check (run once, sources restored): without the stale check 4 checks fail; with Tier III and the observer
setting the tap directly (no arbitration) 6 fail, Tier III losing its tap among them.

## 6. Firmware build

`make fw-capplus` (`tools/fw-variants.sh --repro`): csky-elf-gcc 14.2.0 (`tools/fetch-csky-toolchain.sh`, the pinned
layer), board `dm32`, 2026-12-07. Each image built twice from fresh trees at different paths: `.bin` and stripped ELF
identical (the full ELF and the map hold the build path). 0 warnings, `check-no-rf` PASS, stack check run, each
checked against the 111-sector update window (0xC000..0x7B000, 454,656 B; research/29c).

| Image | Tree | Flash | RAM | Window left | `.bin` SHA-256 |
|---|---|---:|---:|---:|---|
| profile B (`rx-only-diag`) | 29fce304 | 450,160 B | 153,080 B | 4,496 B | `5fb80bbd43ddb2ce26012bd0bb2f6f6acb20b156cd77ad462af31c8f40e85a7b` (= Phase 10.14) |
| B, pilot switch off (`rx-only-capplus-off`) | c89758e1 | 450,244 B | 153,080 B | 4,412 B | `26448ffe7a8125aea76868c76644095acae635e8f1563c02df5de5863281cccd` |
| **B + pilot (`rx-only-capplus`)** | c89758e1 | **451,896 B** | **153,264 B** | **2,760 B** | `4ba88ad3d646fd397765d063b9e4c940dc40f1ae3a15267bb84087521d2cb69a` |

- The pilot costs 1,652 B flash and 184 B RAM (switch on against off). With the switch off the tree costs 84 B
  against profile B, all in the debug link: the `capplus` section answering `cp.built=0` and op 44 answering
  UNAVAILABLE, kept so the section numbers do not depend on the switch. The radio core compiles as without the patch.
- Profile A (`rx-only-sysmgr.cfg`, 454,568 B, 88 B left) + the pilot measured 456,304 B: **1,648 B over the window**.
  Hence profile B (ARS and LRRP off, the modem's receive counters on, which a hardware test of the pilot wants
  anyway). The window was not widened.
- Profile A on 29fce304 rebuilt in the same run: `214fc4ea…`, identical to Phase 10.13/10.14. The 0001-0014 queue is
  not changed by this branch.
- Reports: `build/fw-capplus/<image>/` (memory, sections, largest symbols, stack check, no-RF check, window, hashes;
  not committed: build output).

## 7. What is not known

| Item | Status |
|---|---|
| The decoder on real Site Status bursts through this radio's HR_C7000 | HARDWARE_NOT_VERIFIED. The kit's agreement with the recordings is KIT_REPORTED (SDRTrunk logs, not this radio) |
| Whether the HR_C7000 frames these CSBKs with a passing CRC at all. Phase 10.5-10.15 found every Tier III control burst failing its CRC on this radio, cause not determined | HARDWARE_NOT_VERIFIED. If it holds here too, `chip_crc_bad` will rise and no observation will be made; the pilot then measures that, nothing more |
| The slot the modem reports for a CSBK on this carrier (0 is accepted) | HARDWARE_NOT_VERIFIED |
| LSN → frequency and slot | not known to the radio; out of scope |

## 8. Hardware acceptance (open)

Hardware status stays **open** until a physical receive test passes. Conditions, all of them, decided by the owner:

1. Written go-ahead for flashing this image (`build/fw-capplus/rx-only-capplus/rfoundry_dm32.bin`, SHA-256
   `4ba88ad3…` in §6) with `--keep-from 0x7B000`, and a rollback image ready; nothing here flashes. The upgrade kits
   of research/29c pin other images: a kit for this one is separate work.
2. An authorized Capacity Plus test carrier (the owner's system or written permission), receive only: an antenna or
   an attenuated conducted feed into the radio, nothing keyed, PTT never pressed.
3. The radio on a DMR channel on that carrier, color code matching, no scan, no dual watch, no Tier III channel.
4. `rfoundry_debug.py radio capplus on`, then `rfoundry_debug.py view capplus` repeatedly.

Expected in the view while the site announces a rest channel:

```
cp.built=1
cp.state=on
cp.tap=capplus
cp.valid=1
cp.rest_lsn=<1-4, the site's rest channel>
cp.src_hz=<the carrier's RX frequency>
cp.src_ts=1|2|unknown
cp.age_ms=<small, refreshed at least every few seconds>
cp.ctx_hz=<same as src_hz>
cp.candidates, cp.observations rising; cp.chip_crc_bad and cp.sw_crc_bad near zero
```

Pass: `cp.rest_lsn` agrees with the site's rest channel as seen by an independent receiver at the same time, follows
a rest change within seconds, `cp.valid=0` right after a retune or a channel change, and the transmit counters stay
zero throughout (`tests/hil` RX-only checks or the RF verdict kit). `cp.state=tier3` when a Tier III channel is picked,
`wait` during a scan. Fail or inconclusive: `cp.chip_crc_bad` rising with no observation (the Phase 10 CRC failure
again; record the counters), or any transmit indication.
