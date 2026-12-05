# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
<#
.SYNOPSIS
PROPOSED, REFUSES WHILE SYSMGR_P109_MANIFEST.txt SAYS PROPOSED. Would update the installed Phase 10.3 System Manager
image (firmware 31278dd3) to the Phase 10.9 image of profile A or B (firmware b8e4341c) with the same codec slot.

.DESCRIPTION
First, before anything else: the Git manifest's approval-status must be APPROVED. In this phase it is PROPOSED, so
the script stops here, opens no port and sends nothing (exit 1). Physical installation needs a separate review and
approval, which changes that line in Git.
Once approved it would refuse unless every check of Test-Dm32P109Ready.ps1 passes and the person types WRITE and the
first 8 characters of the update image's SHA-256, then run only:
  dm32-stubtool.py --upstream C:\dm32\RadioFoundry PORT --board dm32 --slow-cable --baud off
      --write-app C:\dm32\fw\rfoundry_dm32_rx-only-sysmgr-p109<a|b>_codec.bin --keep-from 0x7B000
Only application sectors 0xC000..0x7B000 can change. The bootloader, the codec slot and the data flash (calibration,
settings, channels, profiles) are never written. The way back is Restore-Dm32P103Baseline.ps1.

.EXAMPLE
.\Install-Dm32P109Image.ps1 -Profile A -Port COM4
#>
param(
	[Parameter(Mandatory)][ValidateSet('A', 'B')][Alias('Profile')][string]$Kp,
	[Parameter(Mandatory)][ValidatePattern('^COM\d+$')][string]$Port,
	[string]$Root = 'C:\dm32'
)
. "$PSScriptRoot\Dm32SysmgrP109.ps1"
$p = Get-Dm32P109Paths $Root $Kp
$log = New-Dm32Log "p109$($p.Profile.ToLower())-install" $Root

$gate = Test-Dm32P109Approved $p
if ($gate) {
	Write-Dm32Log $log "[REFUSED] $gate"
	Write-Dm32Log $log 'Nothing was sent to the radio. No port was opened.'
	Write-Dm32Log $log 'RESULT: REFUSED (PROPOSED)'
	Write-Dm32Log $log "Log: $log"
	exit 1
}
$why = @()
foreach ($c in (Test-Dm32P109Files $p)) { if (-not $c.Ok) { $why += $c.What } }
$sha = Get-Dm32P109PrepSha $p
if ($sha) {
	$appr = Test-Dm32P109Approval $p $sha
	if ($appr) { $why += "update approval $($p.P109Approval): $appr" }
} else {
	$why += 'no passed preparation (New-Dm32P109Image.ps1)'
}
if ($why.Count -gt 0) {
	foreach ($w in $why) { Write-Dm32Log $log "[REFUSED] $w" }
	Write-Dm32Log $log 'Nothing was sent to the radio.'
	Write-Dm32Log $log "Log: $log"
	exit 1
}

$sha8 = $sha.Substring(0, 8)
Confirm-Dm32 @"
UPDATE the DM-32UV on $Port to the Phase 10.9 profile $($p.Profile) RX-only System Manager image with the installed
codec slot (update image SHA-256 $sha).
This WRITES the radio's program flash, application sectors 0xC000..0x7B000 only; the empty sectors, the codec slot,
the bootloader and the data flash (calibration, settings, channels, profiles) are not written.
At the authorised lab site, RF monitor running, battery charged, radio OFF, cable in, nobody presses PTT.
Restore-Dm32P103Baseline.ps1 is the way back.
"@ "WRITE $sha8"

$outcome = Invoke-Dm32Write $log (Get-Dm32P109UpdateArgs $p $Port)
if ($outcome -eq 'not-written') {
	Write-Dm32Log $log $Dm32NotWrittenText
	Write-Dm32Log $log 'RESULT: NOT WRITTEN'
	exit 2
}
if ($outcome -ne 'ok') {
	Write-Dm32Log $log $Dm32WriteFailedText
	Write-Dm32Log $log 'Radio OFF. Run the same script again (it resumes), or Restore-Dm32P103Baseline.ps1. Nothing at or above 0x7B000 was part of this write.'
	Write-Dm32Log $log 'RESULT: INTERRUPTED'
	exit 3
}
Write-Dm32Log $log 'Written and verified by CRC. Radio OFF with the knob, then the program flash check and docs\hardware-acceptance-p109.md.'
Write-Dm32Log $log 'RESULT: WRITTEN'
Write-Dm32Log $log "Log: $log"
exit 0
