# 23 — Installing the NRF-049 codec on the running lab image: route, rehearsals, approval

**Status: IMPLEMENTED_NOT_TESTED on the radio. Nothing has been written.** The tools are tested offline on upstream's
emulated radio; the codec install needs its own written approval (below). Upstream pin `a8941a69`. 2026-12-03.

## 1. Inputs (owner-reported)

| Item | Value | Kind |
|---|---|---|
| Codec-merged image | 996,868 B, SHA-256 `658c180f…3377b1`, generated twice with the same SHA-256 (deterministic) | T (owner's PC) |
| `hrc7000_codec.py --self-test` | PASS | T |
| `dm32-codec-check.py` | PASS: application 435,768 B byte-identical to the installed lab image; code 83,456 B and tables 12,152 B with the codec map's SHA-256; slot CRC, bounds and relocations | T |
| Layout | application, 0xFF to 0x030E8000, slot 95,748 B = 128 header + 83,456 code + 12,152 tables + 3 × 4 relocations; ends at 0x030FF604 | arithmetic, checked in `test_codec_prep.py` |

These are in `hardware/install-kit/CODEC_MANIFEST.txt` (hashes and sizes only; the image never enters Git).

## 2. The two routes compared

What the radio holds now (`Test-Dm32Progmem -Against installed`, research/18): the backup with the lab image at
0xC000..0x77000; above 0x77000 the stock application's leftover bytes up to 0xE14EB (the stock image is 873,708 B), then 0xFF. Over this flash the codec install writes 131 sectors: 107 of leftovers made 0xFF and the 24 slot sectors (the owner's rehearsal, research/18 §7).

| | A. Whole merged image through `write_image` (chosen) | B. The slot alone (0xE8000..0x100000) |
|---|---|---|
| Tool path | upstream's `Radio.write_image`, the same as the verified lab install, through `tools/dm32-stubtool.py` | a raw sector write at 0xE8000: upstream's `--write-progmem`/`write_flash`, refused by the install kit's front end; or a new path |
| Sectors written over the installed lab image | 0x77000..0x100000 only: `write_image` compares every sector by CRC and skips the 107 application sectors, which are identical | the slot's 24 sectors |
| Application sectors | not written; **enforced** by `--keep-below 0x77000`: any sector below it to write → refused before the first write (exit 2) | not written |
| Result | exactly upstream's merged layout (0xFF between application and slot) | stock leftovers stay between application and slot: a layout upstream never produces |
| Verification | upstream's CRC pass over the whole 0xC000..0x100000, then `Test-Dm32Progmem -Against codec` on the whole 1 MB | CRC over the slot only, unless extra steps |
| Interrupted | application intact (it is not in the write); the slot header sector is the first slot sector written, so a partial slot fails its CRC and the firmware starts without a codec (`codec_slot_check`, "FM only" audio); rerunning resumes | the same |
| Already exercised on this radio | the same tool path wrote the lab image (107/107, research/18) | never |

**Decision: A.** It writes no more of the application than B (nothing), it is the path already verified on this radio,
it leaves the layout upstream defines and checks the whole application area. B would need a write path the kit refuses
today, for no gain in safety. The one thing A could do that B cannot — rewrite application sectors if the radio did
not hold the lab image — is what `--keep-below` refuses.

## 3. The ways back

| From the codec state | Tool | Writes | Result |
|---|---|---|---|
| RX-only without codec (preserved recovery) | `Restore-Dm32RxOnly.ps1`: `rx-only-recovery.bin` = lab image + 0xFF to 0x100000 (SHA-256 in CODEC_MANIFEST.txt; nothing proprietary), `--keep-below 0x77000` | 0x77000..0x100000: the slot erased (its header sector first) | `expected_recovery_progmem.bin`; no approval needed (a way back), typed RECOVER |
| Stock | `Restore-Dm32Stock.ps1` (unchanged): `app_from_dump.bin`, the backup's 0xC000..0x100000 | every sector that differs | byte-identical to the backup |
| Codec again | `Install-Dm32CodecImage.ps1` | as §2 | `expected_codec_progmem.bin` |

## 4. Offline rehearsals (`tools/dm32-codec-prep.py`, run by `Test-Dm32CodecReady.ps1`)

On the owner's real files, with upstream's `stubtool.Radio` and `FakeRadio` (universal stub, CONFIG dm32, sector writes
with CRC read-back) and the project's front end:

1. checks: both images against the manifests; `dm32-codec-check`; code/table hashes against the codec map; that
   `expected_progmem.bin` is the backup with the lab image (the radio's state now) and `app_from_dump.bin` the backup's
   application area; the recovery image's SHA-256;
2. the expected program flash after the codec install and after the recovery, **whole 1 MB**: bootloader
   0x0000..0xBFFF identical to the backup, application sectors identical to the lab image, 0xFF padding, slot magic;
3. rehearsals: (a) install over the installed lab image → exactly `expected_codec_progmem.bin`, no sector below
   0x77000 written; (b) the install interrupted after the first slot sector → bootloader and application intact, slot
   incomplete; rerun → exact; (c) the install over the stock flash → refused before any write; (d) RX-only recovery →
   exact, no slot magic, application not written; (e) return to stock → exactly the backup; (f) install again after
   the recovery → exact.

Only if all pass does it write `expected_codec_progmem.bin`, `rx-only-recovery.bin`, `expected_recovery_progmem.bin`
and `PREP-CODEC.txt` (outside Git). Tests: `tests/tools/test_codec_prep.py` runs all of this on a synthetic backup and
a synthetic codec merged by upstream's own `merge()`, and the front end's command line end to end through upstream's
real `main()` on a FakeRadio (refused over stock with exit 2 and nothing written; done over the lab image).

## 5. The approval (image-specific, separate)

`C:\dm32\logs\FLASH-APPROVAL-CODEC.txt`, checked by `Test-Dm32CodecApproval`. The lab approval never covers it (it names
another SHA-256 and another file). Lines:

```
image-sha256: 658c180f9d202866fa79b770952d4b52bcbe8c7f783f5b7d6589fb5dd43377b1
approved-by: <owner>
date: <yyyy-MM-dd, at most 14 days old>
site: <authorised lab site>
rf-monitor: <instrument, frequencies>
go-no-go: all gates GO
codec-source: own stock file DM32_NRF_049_20251017.bin, SHA-256 aff6b4dc...52dd, merged on <date>
rf-before: C:\dm32\logs\<time>-rf-test.log
runtime-before: C:\dm32\logs\<time>-codec-runtime-none.log
```

`rf-before` must be a log of the current `Record-Dm32RfTest.ps1` with the line "RESULT: all 14 attempts PASS against an
instrument (VHF and UHF; positive control VHF … dB, UHF … dB; firmware TX counters 0)": the external RF measurement of
the installed lab image (gate G4.2) with each band's own baselines and positive control, every attempt on both bands,
and the firmware's TX counters after the set, judged fail-closed by `tools/dm32-rf-verdict.py` (§7). An older one-band
log is refused. `runtime-before` must be a PASS log of `Test-Dm32CodecRuntime.ps1 -Expect none` ("RESULT: all checks
PASS (-Expect none, codec=absent; …").

## 6. After the install (the radio OFF first)

1. `Test-Dm32Progmem.ps1 -Against codec`: identical, whole 1 MB.
2. Power on with the RF monitor running. `Test-Dm32CodecRuntime.ps1 -Expect codec -PttUe` during a conventional DMR
   call: `codec=dm32-049` (CODEC_MANIFEST's `codec-id`), `dmr.codec=1`, diag `codec 049`, a call received and voice
   frames counted; voice heard; every transmit indicator 0 (diag `tx 0ms`, `tx0 rf0`, `ok0`; `call.tx_calls`,
   `voice.tx_frames`, `t3.sent`);
   every task ≥ 64 B, audio task ≥ 512 B, heap least free ≥ 2,048 B, watchdog gap ≤ 1,000 ms, `crash.valid 0`, `uo 0`;
   `ue` explained by the PTT presses.
3. `Record-Dm32RfTest.ps1` again, all attempts (with the codec present, DMR PTT is no longer refused for "no codec"
   but by the absent transmit path: research/20 §2).
4. `Measure-Dm32Runtime.ps1 -Repeat 6 -IntervalSeconds 600` with DMR voice (1 h), then 8 h.

Stop at any FAIL: radio off; `Restore-Dm32RxOnly.ps1` (or `Restore-Dm32Stock.ps1`).

## 7. Corrections after the owner's Windows run (2026-12-03, commit `7bb9443`)

The owner's Windows run passed every offline step (research/18 §7). It showed one defect, and the review that followed
found more. All are fixed in the scripts and in two Python verdict tools with tests:

| Defect | Fix |
|---|---|
| `Test-Dm32CodecRuntime -Expect none` wanted `codec=none`; the lab image reports **`codec=absent`**. Upstream (debuglink.md 3.1): `absent` = the board has a vocoder and the slot check failed (no codec); `none` = built without DMR | no codec: only `absent` passes (`none` fails: not the lab image). Codec: only the exact `codec-id` `dm32-049` passes; `absent`, `none`, `present`, `dm32-unknown`, another tag or a missing value fail. diag `codec none` / `codec 049` (the board's own slot tag) must agree |
| a missing reading could pass (`-not $codecId`, `t3.sent` absent) | `tools/dm32-codec-runtime.py`: 22 required readings, each FAIL when missing; a missing command output FAILs |
| transmit indicators: only the radio timer and `call.tx_calls` | also diag `tx<N> rf<N>` (DMR bursts sent, RF TX interrupts) and `ok<N>` (TX done), `voice.tx_frames`, `call.tx_alias_lcs`, `call.tx_gps_lcs`, `t3.tx_built`, `t3.sent`, `t3.ra_tries`, `t3.last_tx_age_ms`; with the codec a received call is required (the audio test) |
| the `ue` check only printed the change | PASS only for +1..+6 over three presses, every transmit indicator 0 after them |
| RF: one baseline A, one positive control, one baseline B for both spans (the plan wants each span) | per band: baseline A, positive control (≥ 30 dB above A), baseline B (below the control) |
| RF: SMS, emergency, radio check, talk-back, power cycle on one band only | every attempt on VHF and on UHF: 14 |
| RF: `-Infinity` was accepted and passed; `NaN` and blanks were not checked by the verdict | levels must be finite, -200..+30 dBm, in the script and again in `tools/dm32-rf-verdict.py`; a missing level, set-up row, attempt or band FAILs |
| RF: the firmware's diag after the set was logged, never judged | radio timer, `tx`, `rf`, `ok` must be present and 0 |
| the codec approval accepted any "all N attempts PASS" line and any runtime file | it needs the complete two-band RF line above and the PASS `-Expect none` baseline line |

Both scripts gained an offline mode (`-FromLog`; `-FromCsv -FromLog`) that re-judges a saved run without a radio.
Tests: `tests/tools/test_codec_runtime.py`, `test_rf_verdict.py` on fixtures in the device's output format (the
firmware's own format strings with the owner-reported values, `codec=absent` included; not a verbatim capture), and
`tests/windows/Invoke-PsKitTests.ps1`, run under Windows PowerShell 5.1 by the CI job `windows-ps`.
