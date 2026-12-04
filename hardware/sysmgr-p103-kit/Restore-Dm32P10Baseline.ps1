# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
<#
.SYNOPSIS
WRITES THE RADIO: rolls the Phase 10.3 update back to the installed Phase 10 System Manager image (firmware 928a40b9,
4bbc68e9...), the PRIMARY rollback target. Also the way out of an interrupted update (-Emergency).

.DESCRIPTION
Needs no new flash approval: it writes back the exact image the radio ran before the update, verified on the radio
(SYSMGR_P103_MANIFEST.txt baseline-merged-sha256 and baseline-progmem-sha256). Refuses to start unless:
  - C:\dm32\fw\rfoundry_dm32_rx-only-sysmgr-p10_codec.bin has baseline-merged-sha256, and expected_p10_progmem.bin
    has baseline-progmem-sha256 (for the check after it);
  - PREP-SYSMGR-P103.txt passed (it rehearsed this rollback, plain and interrupted, from the updated state);
  - a PROFILE BACKUP: an export taken from the radio running Phase 10.3 (..\sysmgr-update-kit\Export-Dm32Profiles.ps1
    -Label before-rollback; -ProfileExport FILE or the newest at most 24 hours old) that the profile tool can read.
    Phase 10 and Phase 10.3 store the System Manager profiles the same way (patch 0006 changes no encoder or decoder),
    so the export is the backup, not a gate on what the profiles hold. -Emergency skips it (the radio does not run
    Phase 10.3: an interrupted update, a radio that does not start) and the log says so;
  - the person types ROLLBACK and the first 8 characters of the installed Phase 10 image's SHA-256.
Then runs, and nothing else:
  dm32-stubtool.py --upstream C:\dm32\RadioFoundry PORT --board dm32 --slow-cable --baud off
      --write-app C:\dm32\fw\rfoundry_dm32_rx-only-sysmgr-p10_codec.bin --keep-from 0x7B000
Only application sectors 0xC000..0x7B000 are rewritten (0x7A000 back to 0xFF); the codec slot is the same bytes. The
data flash, and with it every profile, is not written. After it: radio OFF, Test-Dm32P103Progmem.ps1 -Against p10 (=
the state before the update, byte for byte).

.EXAMPLE
.\Restore-Dm32P10Baseline.ps1 -Port COM4
.\Restore-Dm32P10Baseline.ps1 -Port COM4 -Emergency
#>
param(
	[Parameter(Mandatory)][ValidatePattern('^COM\d+$')][string]$Port,
	[string]$ProfileExport = '',
	[switch]$Emergency,
	[string]$Root = 'C:\dm32'
)
. "$PSScriptRoot\Dm32SysmgrP103.ps1"
$p = Get-Dm32P103Paths $Root
$log = New-Dm32Log 'p103-rollback' $Root

$why = @()
$rb = (Get-Dm32P103Manifest $p 'baseline-merged-sha256').ToUpper()
if ((Get-Dm32ShaOrMissing $p.P10CodecImage) -ne $rb) {
	$why += "$($p.P10CodecImage) is missing or not the installed Phase 10 image $rb"
}
$pm = (Get-Dm32P103Manifest $p 'baseline-progmem-sha256').ToUpper()
if ((Get-Dm32ShaOrMissing $p.ExpectedP10) -ne $pm) {
	$why += "$($p.ExpectedP10) is missing or not the verified Phase 10 program flash ${pm}: needed for the check after the rollback"
}
if (-not (Get-Dm32P103PrepSha $p)) { $why += 'PREP-SYSMGR-P103.txt is missing or failed: the rollback was not rehearsed (New-Dm32P103Image.ps1)' }
foreach ($f in @($p.StubWrap, $p.Upstream)) { if (-not (Test-Path $f)) { $why += "missing $f" } }

if ($Emergency) {
	Write-Dm32Log $log '[WARN] -Emergency: the profile backup check is SKIPPED (the profiles are not written by the rollback).'
} else {
	$export = if ($ProfileExport) { $ProfileExport } else { Get-Dm32RecentExport $p }
	if (-not $export) {
		$why += 'no profile export at most 24 hours old: ..\sysmgr-update-kit\Export-Dm32Profiles.ps1 -Port COMx -Label before-rollback (or -Emergency)'
	} else {
		Write-Dm32Log $log "profile backup ${export}:"
		$c = Test-Dm32ProfileCompat $p $log $export
		if ($c.Code -gt 2) { $why += "the profile tool gave no verdict on ${export}: not a profile export" }
		else { Write-Dm32Log $log '[OK] the profile backup reads (Phase 10 reads these profiles as Phase 10.3 stored them)' }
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
ROLL BACK the DM-32UV on $Port to the installed Phase 10 System Manager image (SHA-256 $rb).
This WRITES the radio's program flash, application sectors 0xC000..0x7B000 only; the codec slot, the bootloader and
the data flash (calibration, settings, channels, profiles) are not written.
Radio OFF; cable in; battery charged. When the tool says so, switch the radio ON and do not touch it until it ends.
"@ "ROLLBACK $sha8"

$outcome = Invoke-Dm32Write $log (Get-Dm32P103RollbackArgs $p $Port)
if ($outcome -eq 'not-written') {
	Write-Dm32Log $log '[STOPPED BEFORE WRITING]'
	Write-Dm32Log $log $Dm32NotWrittenText
	Write-Dm32Log $log 'A refusal by --keep-from: the radio holds none of the images over this codec slot. Run Test-Dm32P103Progmem.ps1 -Against p103, -Against p10 and -Against sysmgr; then the older fallbacks (README.md).'
	Write-Dm32Log $log 'RESULT: NOT WRITTEN'
	exit 2
}
if ($outcome -ne 'ok') {
	Write-Dm32Log $log '[WRITE INTERRUPTED]'
	Write-Dm32Log $log $Dm32WriteFailedText
	Write-Dm32Log $log $Dm32P103InterruptedText
	Write-Dm32Log $log 'RESULT: INTERRUPTED'
	exit 3
}
Write-Dm32Log $log ''
Write-Dm32Log $log 'Written and verified by CRC. Now:'
Write-Dm32Log $log '  1. Switch the radio OFF with the knob. Leave it off.'
Write-Dm32Log $log "  2. .\Test-Dm32P103Progmem.ps1 -Port $Port -Against p10   (reads only: must say identical)"
Write-Dm32Log $log "  3. Power on; .\Test-Dm32P103Runtime.ps1 -Port $Port -Image p10 (git=$(Get-Dm32P103Manifest $p 'baseline-firmware-git'))."
Write-Dm32Log $log 'RESULT: WRITTEN'
Write-Dm32Log $log "Log: $log"
exit 0
