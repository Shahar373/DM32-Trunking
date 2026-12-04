# Next steps (updated 2026-12-04, phase 9: the System Manager upgrade kit is prepared offline; the installed image is unchanged)

Where things stand (owner-reported, logs private): the tools, both backups, their offline checks, the stock file and
the restore dry run all PASS (GO_NO_GO.md status table). **Nothing has been written to the radio.** The next work is
the no-write stage 0 of [../FIRST_HARDWARE_EXPERIMENT.md](../FIRST_HARDWARE_EXPERIMENT.md), then the remaining
decisions. **Nothing from `C:\dm32\backup`, `C:\dm32\fw` or the logs goes into any Git repository.**

## Phase 9 (prepared offline; no flash without a new approval)

Phase 9 prepared the upgrade from the installed codec image to the RX-only System Manager image with the same codec
([../sysmgr-kit/README.md](../sysmgr-kit/README.md), Hebrew guide
[../sysmgr-kit/INSTALL_GUIDE_HE.md](../sysmgr-kit/INSTALL_GUIDE_HE.md), research/28). **Keep running the installed
codec image.** Offline steps the owner can do now, with no radio:

1. Copy `rfoundry_dm32_rx-only-sysmgr.bin` from the package to `C:\dm32\fw` and check its SHA-256 (`bbcce04a…`).
2. `.\New-Dm32SysmgrCodecImage.ps1`, then `.\Test-Dm32SysmgrReady.ps1` (everything but the approval should PASS).

The upgrade itself stays blocked: its approval needs the external RF measurement (step 2 below, **NOT RUN**) and a PASS
codec run-time check of the installed image. The Phase 8 notes below still hold.

## Phase 8 (offline, nothing to do on the radio)

Phase 8 built the System Manager on the radio as a separate image, `rx-only-sysmgr` (research/27). It is **not
installed** and is **not** part of any kit yet. Keep running the installed codec image. Nothing below needs it, and
nothing in phase 8 changes the steps that follow.

- The external RF re-verification (step 2 below) is **NOT RUN** and is still deferred. It does not block offline
  work, but it must pass before any physical interop test, and before the sysmgr image is proposed for a flash.
- Installing the sysmgr image would need a new written approval, a new install package and the same checks as the
  codec install. None of that has been prepared.
- Optional, offline: `py C:\dm32\DM32-Trunking\tools\dm32-t3-convert.py --self-test` (no radio, no capture).

## Still next (from phase 7): the codec image is installed; verify it on air, then the interop lab

The codec image runs (research/18 §8): 131/131 sectors, whole-flash PASS, `codec=dm32-049`, clear audio, TX counters 0.
No flash is needed for anything below. Each step in its own session, logs private; stop at any FAIL (radio off,
`Restore-Dm32RxOnly.ps1`).

1. `git -C C:\dm32\DM32-Trunking pull`, then `cd C:\dm32\DM32-Trunking\hardware\windows-kit; .\Test-Dm32Tools.ps1`.
2. External RF of the codec image (pending): `.\Record-Dm32RfTest.ps1 -Port COM4`, both bands, 14 attempts (RF_MONITOR_PLAN.md).
3. `.\Test-Dm32CodecRuntime.ps1 -Port COM4 -Expect codec -PttUe` during a conventional DMR call.
4. Endurance with the codec: `.\Measure-Dm32Runtime.ps1 -Port COM4 -Repeat 6 -IntervalSeconds 600` (1 h), later
   `-Repeat 48` (8 h); pass criteria in research/25 §4.
5. Interop: only with an authorised system, [../INTEROP_LAB_PLAN.md](../INTEROP_LAB_PLAN.md). Offline first:
   `py C:\dm32\DM32-Trunking\tools\dm32-sysmgr.py check C:\dm32\lab\lab-plan.json` (no radio needed).

## Phase 6 (done: the codec was installed, research/18 §8)

The run-time baseline passed (research/18 §6). Each step in its own session, logs private; stop at any FAIL.
Steps 1-5 write nothing; step 7 writes and needs the codec approval (GO_NO_GO.md G5).

1. `git -C C:\dm32\DM32-Trunking pull`, then `cd C:\dm32\DM32-Trunking\hardware\windows-kit; .\Test-Dm32Tools.ps1`.
2. RF before (G4.2 / G5.3): `.\Record-Dm32RfTest.ps1 -Port COM4` (RF_MONITOR_PLAN.md set-up): baselines and positive
   control for VHF and for UHF, 14 attempts. RESULT line with `(VHF and UHF; ...)`.
3. Baseline and `ue`: `.\Test-Dm32CodecRuntime.ps1 -Port COM4 -Expect none -PttUe` (press PTT three times when asked):
   `codec=absent` passes now (research/23 §7). An earlier log can be re-judged without the radio: `-FromLog <log>`.
4. Copy the merged image: `Copy-Item <your merge output> C:\dm32\fw\rfoundry_dm32_rx-only-lab_codec.bin`, then
   `(Get-FileHash C:\dm32\fw\rfoundry_dm32_rx-only-lab_codec.bin -Algorithm SHA256).Hash` = CODEC_MANIFEST's.
5. `cd ..\install-kit; .\Test-Dm32CodecReady.ps1`: READY except the approval.
6. Write `C:\dm32\logs\FLASH-APPROVAL-CODEC.txt` (install-kit README), naming the logs of steps 2 and 3; step 5 again: READY.
7. At the site, RF monitor on: `.\Install-Dm32CodecImage.ps1 -Port COM4`; radio off; `.\Test-Dm32Progmem.ps1 -Port COM4 -Against codec`.
8. Power on; a conventional DMR call: `..\windows-kit\Test-Dm32CodecRuntime.ps1 -Port COM4 -Expect codec -PttUe`; voice heard.
9. RF after: `..\windows-kit\Record-Dm32RfTest.ps1 -Port COM4`. Then `Measure-Dm32Runtime.ps1 -Port COM4 -Repeat 6 -IntervalSeconds 600`.
10. Way back: `.\Restore-Dm32RxOnly.ps1 -Port COM4` then `-Against recovery`; or `.\Restore-Dm32Stock.ps1 -Port COM4` then `-Against backup`.

## Phase 5 (done: the lab image is installed and running; baseline research/18 §6)

No further flash without a new approval. In this order, each in its own session, logs private:

1. `git -C C:\dm32\DM32-Trunking pull`, then `.\Test-Dm32Tools.ps1` (A below).
2. **RF measurement** (gate G4.2): set up as ..\RF_MONITOR_PLAN.md (dummy load, ≥ 40 dB before the instrument, positive
   control), then `.\Record-Dm32RfTest.ps1 -Port COM4`. Pass: every attempt PASS. Any FAIL: radio off at once.
3. **Run time, 10 min then 1 h**: `.\Measure-Dm32Runtime.ps1 -Port COM4`, then
   `.\Measure-Dm32Runtime.ps1 -Port COM4 -Repeat 6 -IntervalSeconds 600` with DMR traffic as before (research/19).
4. **8 h**: `-Repeat 48 -IntervalSeconds 600`, bench supply or full battery.
5. **Tier III**, only with an authorised source: ..\TIER3_LAB_PLAN.md (`tools\dm32-t3-lab.py`, `Watch-Dm32Tier3.ps1`).
6. **Back to stock and again**: `..\install-kit\Restore-Dm32Stock.ps1 -Port COM4`, `Test-Dm32Progmem.ps1 -Against backup`;
   reinstalling the lab image afterwards is a new write: it needs the approval file again.
7. Optional, offline: the codec merge check of research/20 steps 1-3 (no radio).

## 0. After the first install attempt (2026-12-03, closed: the install then PASSED, research/18)

The attempt with plain upstream `stubtool.py --write-app` **stopped before writing**: upstream's first-stage check
matches the stock application's first word `2C 11 01 C0` (research/17). The radio is unchanged; switch it off and on
once and check that it starts stock. Then:

1. `git pull` (A below): the kit now writes through `tools\dm32-stubtool.py`.
2. Optional, no radio: confirm the root cause on your own files. In PowerShell:
   `$b = [IO.File]::ReadAllBytes('C:\dm32\backup\read1\progmem.bin'); ($b[0xC000..0xC003] | % { $_.ToString('X2') }) -join ' '`
   must print `2C 11 01 C0`.
3. Rerun `..\install-kit\Test-Dm32InstallReady.ps1 -Port COM4`. Its prep step now rehearses the install and the restore
   offline and must show: `plain upstream stubtool --write-app on this flash: REFUSED before writing`, then
   `[PASS] rehearsal: install through tools/dm32-stubtool.py leaves exactly expected_progmem.bin` and
   `[PASS] rehearsal: restore ... leaves exactly the backup`. The install script refuses a `PREP.txt` without these lines.
4. Only then, with the approval still valid, `Install-Dm32LabImage.ps1` again. Never run stubtool directly with
   `--force` or `--replace-stage`.

## A. Update the kits on the lab PC

```powershell
git -C C:\dm32\DM32-Trunking pull
```
```powershell
Set-ExecutionPolicy -Scope Process Bypass
```
```powershell
cd C:\dm32\DM32-Trunking\hardware\windows-kit; .\Test-Dm32Tools.ps1
```

## B. Still open from the backup step

| # | Do | Pass |
|---|---|---|
| B1 | In the lab log: after the reads the radio booted stock and **receives as before**, FM on both bands (G1.5) | yes (this is also the evidence for RF section A) |
| B2 | In the log: update mode was entered by hand with **PTT + SK1** at power-on (G2.4); switch off again, write nothing | the update screen / LED seen |
| B3 | Read DATA_FLASH_RESTORE_LIMITS.md and sign the acceptance line (G2.5) | signed |

## C. Stage 0: diagnostics without writing

| # | Do | Touches the radio | Pass |
|---|---|---|---|
| C1 | `.\Probe-Dm32Flash.ps1 -Port COM4 -CalAddr 0xB3000` (radio off, switch on when told; type READ ONLY) | reads only (boot ROM + stub in RAM) | `RESULT: all checks passed`; `852018`; no protection bits; the firmware's scan finds the one page at 0xB3000, equal to `cal_page.bin` |
| C2 | `cd C:\dm32\DM32-Trunking; py tools\dm32-cal-decode.py --page C:\dm32\backup\cal_page.bin --addr 0xB3000` | no | `RESULT: the page decodes to plausible values`, no `[WARN]` |
| C3 | Get the image (`..\install-kit\README.md`, "Getting the image") into `C:\dm32\fw` and compare its SHA-256 with `MANIFEST.txt` | no | equal |
| C4 | `cd ..\install-kit; .\Test-Dm32InstallReady.ps1 -Port COM4` | no | every line PASS except the approval; note the first-boot line (blank / foreign / ours) |

## D. Decisions before the install, in writing

| # | Decision | Status / recommendation |
|---|---|---|
| D1 | The authorised lab site (G0.2) | open: a licensed lab system or an operator's written agreement; receive only |
| D2 | Codec (G3.4) | **decided by the project: none** for the first install; the owner confirms in the log |
| D3 | Installer route (G3.5) | **decided: route A** install and restore, route B fallback (research/16); the owner confirms |
| D4 | RF monitor and stop criteria (G4.1, G4.2) | open: instrument and frequencies; stop criteria as in FIRST_HARDWARE_EXPERIMENT.md |
| D5 | Restore rehearsal on paper (G4.3) | open: walk `install-kit\README.md` "Stop rules" and "Restore" |
| D6 | The flash itself | open: `C:\dm32\logs\FLASH-APPROVAL.txt` (`install-kit\README.md`, "Approval file") |

## E. What to send back to the project

The `RESULT` and PASS/FAIL lines of C1, C2 and C4, the first-boot line of C4, and the answers to B1-B3. **Send no
dump, no `cal_page.bin`, no decoded calibration values (txc, tables, power points), no codeplug content and no serial
number.**
