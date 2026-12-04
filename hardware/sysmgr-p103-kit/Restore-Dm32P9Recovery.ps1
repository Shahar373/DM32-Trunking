# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
<#
.SYNOPSIS
WRITES THE RADIO: the SECONDARY recovery: from Phase 10.3 (or Phase 10, or a mixed application area) to the Phase 9
System Manager image af98e843 (firmware 4dd4e9d4), with the same codec slot. Use it only when the primary rollback
(Restore-Dm32P10Baseline.ps1) is not possible or does not give a working radio.

.DESCRIPTION
Needs no new flash approval: it writes the exact Phase 9 image the radio ran before Phase 10, with its own approval
and checks (SYSMGR_MANIFEST.txt). Refuses to start unless:
  - C:\dm32\fw\rfoundry_dm32_rx-only-sysmgr_codec.bin has secondary-merged-sha256 (af98e843...) and
    expected_sysmgr_progmem.bin (1 MB) is there for the check after it;
  - PREP-SYSMGR-P103.txt passed (it rehearsed this recovery from the updated state, interrupted, and from an
    interrupted update or rollback);
  - the PROFILE CHECK (docs/sysmgr-profile-migration.md): a profile export from the radio and its Phase 9 check,
    dm32-t3-profile.py compat: SAFE goes on; SAFE WITH WARNINGS only with -AcceptProfileWarnings (drafts never start
    on Phase 9; do not edit them there); HAZARD is refused (a disabled site's channel stored unparked would be hunted
    by Phase 9: open each such profile in Phase 10 or 10.3, save it, export again). -Emergency skips it (the radio
    does not run: an interrupted write, a radio that does not start); the log says so;
  - the person types RECOVER and the first 8 characters of af98e843's SHA-256.
Then runs, and nothing else:
  dm32-stubtool.py --upstream C:\dm32\RadioFoundry PORT --board dm32 --slow-cable --baud off
      --write-app C:\dm32\fw\rfoundry_dm32_rx-only-sysmgr_codec.bin --keep-from 0x7B000
Only application sectors 0xC000..0x7B000 are rewritten; the codec slot is the same bytes; the data flash is not
written. After it: radio OFF, Test-Dm32P103Progmem.ps1 -Against sysmgr. From Phase 9, the primary rollback image
still brings back Phase 10 (rehearsal n).

.EXAMPLE
.\Restore-Dm32P9Recovery.ps1 -Port COM4 -AcceptProfileWarnings
.\Restore-Dm32P9Recovery.ps1 -Port COM4 -Emergency
#>
param(
	[Parameter(Mandatory)][ValidatePattern('^COM\d+$')][string]$Port,
	[string]$ProfileExport = '',
	[switch]$AcceptProfileWarnings,
	[switch]$Emergency,
	[string]$Root = 'C:\dm32'
)
. "$PSScriptRoot\Dm32SysmgrP103.ps1"
$p = Get-Dm32P103Paths $Root
$log = New-Dm32Log 'p103-recovery-p9' $Root

$why = @()
$sec = (Get-Dm32P103Manifest $p 'secondary-merged-sha256').ToUpper()
if ((Get-Dm32ShaOrMissing $p.SysmgrCodecImage) -ne $sec) {
	$why += "$($p.SysmgrCodecImage) is missing or not the Phase 9 image $sec"
}
if (-not (Test-Path $p.ExpectedSysmgr) -or (Get-Item $p.ExpectedSysmgr).Length -ne $Dm32ProgmemSize) {
	$why += "missing $($p.ExpectedSysmgr) (1 MB): needed for the check after the recovery"
}
if (-not (Get-Dm32P103PrepSha $p)) { $why += 'PREP-SYSMGR-P103.txt is missing or failed: the recovery was not rehearsed (New-Dm32P103Image.ps1)' }
foreach ($f in @($p.StubWrap, $p.Upstream)) { if (-not (Test-Path $f)) { $why += "missing $f" } }

if ($Emergency) {
	Write-Dm32Log $log '[WARN] -Emergency: the profile check is SKIPPED. After the recovery, profiles saved by Phase 10 or 10.3 with a disabled'
	Write-Dm32Log $log '       site whose channels were not parked may be hunted by Phase 9: check them (docs/sysmgr-profile-migration.md).'
} else {
	$export = if ($ProfileExport) { $ProfileExport } else { Get-Dm32RecentExport $p }
	if (-not $export) {
		$why += 'no profile export at most 24 hours old: ..\sysmgr-update-kit\Export-Dm32Profiles.ps1 -Port COMx -Label before-recovery (or -Emergency)'
	} else {
		Write-Dm32Log $log "profile check of ${export}:"
		$c = Test-Dm32ProfileCompat $p $log $export
		if ($c.Code -eq 1 -and -not $AcceptProfileWarnings) {
			$why += 'the profile check has WARNINGS (above): read them, then run again with -AcceptProfileWarnings'
		} elseif ($c.Code -eq 2) {
			$why += 'the profile check found a HAZARD (above): open each such profile in Phase 10.3 and save it, export again, then recover'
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

$sha8 = $sec.Substring(0, 8)
Confirm-Dm32 @"
RECOVER the DM-32UV on $Port to the Phase 9 System Manager image (SHA-256 $sec): the SECONDARY recovery.
This WRITES the radio's program flash, application sectors 0xC000..0x7B000 only; the codec slot, the bootloader and
the data flash (calibration, settings, channels, profiles) are not written.
Radio OFF; cable in; battery charged. When the tool says so, switch the radio ON and do not touch it until it ends.
"@ "RECOVER $sha8"

$outcome = Invoke-Dm32Write $log (Get-Dm32P103RecoveryArgs $p $Port)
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
Write-Dm32Log $log "  2. .\Test-Dm32P103Progmem.ps1 -Port $Port -Against sysmgr   (reads only: must say identical)"
Write-Dm32Log $log "  3. Power on; .\Test-Dm32P103Runtime.ps1 -Port $Port -Image sysmgr (git=$(Get-Dm32P103Manifest $p 'secondary-firmware-git')); do not edit draft profiles on Phase 9."
Write-Dm32Log $log 'RESULT: WRITTEN'
Write-Dm32Log $log "Log: $log"
exit 0
