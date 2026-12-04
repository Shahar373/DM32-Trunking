# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
<#
.SYNOPSIS
WRITES THE RADIO: rolls the Phase 10 update back to the installed Phase 9 System Manager image af98e843 (the primary
rollback target). Also the way out of an interrupted update (-Emergency).

.DESCRIPTION
Needs no new flash approval: it writes back the exact image the radio ran before the update, whose own approval and
checks stand (SYSMGR_MANIFEST.txt, Phase 9). Refuses to start unless:
  - C:\dm32\fw\rfoundry_dm32_rx-only-sysmgr_codec.bin has baseline-merged-sha256 (af98e843...) of
    SYSMGR_UPDATE_MANIFEST.txt, and expected_sysmgr_progmem.bin (1 MB) is there for the check after it;
  - PREP-SYSMGR-P10.txt passed (it rehearsed this rollback, plain and interrupted, from the updated state);
  - the PROFILE CHECK (docs/sysmgr-profile-migration.md): a profile export taken from the radio running Phase 10
    (Export-Dm32Profiles.ps1 -Label before-rollback, -ProfileExport FILE or the newest at most 24 hours old) and its
    rollback check, dm32-t3-profile.py compat:
        SAFE                go on
        SAFE WITH WARNINGS  only with -AcceptProfileWarnings (drafts never start on Phase 9; do not edit them there)
        HAZARD              refused: a disabled site's channel stored unparked would be hunted by Phase 9. Open each
                            such profile in Phase 10, save it (this parks the disabled site's channels), export again
    -Emergency skips the profile check (the radio does not run Phase 10: an interrupted update, a radio that does not
    start). The log says so. After it, delete or re-check on Phase 9 the profiles that had disabled sites.
  - the person types ROLLBACK and the first 8 characters of af98e843's SHA-256.
Then runs, and nothing else:
  dm32-stubtool.py --upstream C:\dm32\RadioFoundry PORT --board dm32 --slow-cable --baud off
      --write-app C:\dm32\fw\rfoundry_dm32_rx-only-sysmgr_codec.bin --keep-from 0x7A000
Only application sectors 0xC000..0x7A000 are rewritten; the codec slot is the same bytes. The data flash, and with it
every profile, is not written: the rollback never changes a profile. After it: radio OFF,
Test-Dm32P10Progmem.ps1 -Against sysmgr (= the state before the update, byte for byte).

.EXAMPLE
.\Restore-Dm32SysmgrBaseline.ps1 -Port COM4
.\Restore-Dm32SysmgrBaseline.ps1 -Port COM4 -AcceptProfileWarnings
.\Restore-Dm32SysmgrBaseline.ps1 -Port COM4 -Emergency
#>
param(
	[Parameter(Mandatory)][ValidatePattern('^COM\d+$')][string]$Port,
	[string]$ProfileExport = '',
	[switch]$AcceptProfileWarnings,
	[switch]$Emergency,
	[string]$Root = 'C:\dm32'
)
. "$PSScriptRoot\Dm32SysmgrUpdate.ps1"
$p = Get-Dm32UpdatePaths $Root
$log = New-Dm32Log 'p10-rollback' $Root

$why = @()
$rb = (Get-Dm32UpdateManifest $p 'baseline-merged-sha256').ToUpper()
if (-not (Test-Path $p.SysmgrCodecImage) -or (Get-Dm32Sha256 $p.SysmgrCodecImage) -ne $rb) {
	$why += "$($p.SysmgrCodecImage) is missing or not the installed Phase 9 image $rb"
}
if (-not (Test-Path $p.ExpectedSysmgr) -or (Get-Item $p.ExpectedSysmgr).Length -ne $Dm32ProgmemSize) {
	$why += "missing $($p.ExpectedSysmgr) (1 MB): needed for the check after the rollback"
}
if (-not (Get-Dm32P10PrepSha $p)) { $why += 'PREP-SYSMGR-P10.txt is missing or failed: the rollback was not rehearsed (New-Dm32P10Image.ps1)' }
foreach ($f in @($p.StubWrap, $p.Upstream)) { if (-not (Test-Path $f)) { $why += "missing $f" } }

if ($Emergency) {
	Write-Dm32Log $log '[WARN] -Emergency: the profile check is SKIPPED. After the rollback, profiles saved by Phase 10 with a disabled'
	Write-Dm32Log $log '       site whose channels were not parked may be hunted by Phase 9: check them (docs/sysmgr-profile-migration.md).'
} else {
	$export = if ($ProfileExport) { $ProfileExport } else { Get-Dm32RecentExport $p }
	if (-not $export) {
		$why += 'no profile export at most 24 hours old: Export-Dm32Profiles.ps1 -Port COMx -Label before-rollback (or -Emergency)'
	} else {
		Write-Dm32Log $log "profile check of ${export}:"
		$c = Test-Dm32ProfileCompat $p $log $export
		if ($c.Code -eq 1 -and -not $AcceptProfileWarnings) {
			$why += 'the profile check has WARNINGS (above): read them, then run again with -AcceptProfileWarnings'
		} elseif ($c.Code -eq 2) {
			$why += 'the profile check found a HAZARD (above): open each such profile in Phase 10 and save it, export again, then roll back'
		} elseif ($c.Code -gt 2) {
			$why += "the profile check gave no verdict on $export"
		}
	}
}
if ($why.Count -gt 0) {
	foreach ($w in $why) { Write-Dm32Log $log "[REFUSED] $w" }
	Write-Dm32Log $log 'Nothing was sent to the radio.'
	Write-Dm32Log $log "Log: $log"
	exit 1
}

$sha8 = $rb.Substring(0, 8)
Confirm-Dm32 @"
ROLL BACK the DM-32UV on $Port to the installed Phase 9 System Manager image (SHA-256 $rb).
This WRITES the radio's program flash, application sectors 0xC000..0x7A000 only; the codec slot, the bootloader and
the data flash (calibration, settings, channels, profiles) are not written.
Radio OFF; cable in; battery charged. When the tool says so, switch the radio ON and do not touch it until it ends.
"@ "ROLLBACK $sha8"

$outcome = Invoke-Dm32Write $log (Get-Dm32P10RollbackArgs $p $Port)
if ($outcome -eq 'not-written') {
	Write-Dm32Log $log '[STOPPED BEFORE WRITING]'
	Write-Dm32Log $log $Dm32NotWrittenText
	Write-Dm32Log $log 'A refusal by --keep-from: the radio holds neither image over this codec slot. Run Test-Dm32P10Progmem.ps1 -Against p10 and -Against sysmgr; then ..\sysmgr-kit\Restore-Dm32CodecBaseline.ps1 or ..\install-kit\Restore-Dm32Stock.ps1 (README.md).'
	Write-Dm32Log $log 'RESULT: NOT WRITTEN'
	exit 2
}
if ($outcome -ne 'ok') {
	Write-Dm32Log $log '[WRITE INTERRUPTED]'
	Write-Dm32Log $log $Dm32WriteFailedText
	Write-Dm32Log $log $Dm32P10InterruptedText
	Write-Dm32Log $log 'RESULT: INTERRUPTED'
	exit 3
}
Write-Dm32Log $log ''
Write-Dm32Log $log 'Written and verified by CRC. Now:'
Write-Dm32Log $log '  1. Switch the radio OFF with the knob. Leave it off.'
Write-Dm32Log $log "  2. .\Test-Dm32P10Progmem.ps1 -Port $Port -Against sysmgr   (reads only: must say identical)"
Write-Dm32Log $log "  3. Power on; .\Test-Dm32P10Runtime.ps1 -Port $Port -Image sysmgr (git=4dd4e9d4); do not edit draft profiles on Phase 9."
Write-Dm32Log $log 'RESULT: WRITTEN'
Write-Dm32Log $log "Log: $log"
exit 0
