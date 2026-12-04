# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
<#
.SYNOPSIS
WRITES THE RADIO: updates the installed Phase 10 System Manager image (firmware 928a40b9) to the corrected Phase 10.3
image (firmware 31278dd3) with the same NRF-049 codec slot. Only with the Phase 10.3 approval, at the authorised site,
RF monitor running.

.DESCRIPTION
Refuses to start unless every file check of Test-Dm32P103Ready.ps1 passes (Test-Dm32P103Files: the images and their
SHA-256, the radio's verified program flash, PREP-SYSMGR-P103.txt, the two ways back, exactly 111 sectors,
bootloader and 0x7B000..0x100000 unchanged in the expected program flash), the approval
C:\dm32\logs\FLASH-APPROVAL-P103.txt is complete, names the update image and is at most 14 days old, its profile
export's rollback check is not a HAZARD, and the person types WRITE and the first 8 characters of the update image's
SHA-256.
Then runs, and nothing else:
  dm32-stubtool.py --upstream C:\dm32\RadioFoundry PORT --board dm32 --slow-cable --baud off
      --write-app C:\dm32\fw\rfoundry_dm32_rx-only-sysmgr-p103_codec.bin --keep-from 0x7B000
Upstream's write_image rewrites only the 4 KB sectors whose CRC differs: application sectors 0xC000..0x7B000. Any
sector at or above 0x7B000 to change (empty sectors, codec slot) is refused before the first write (the radio does
not hold what the update was prepared from). The bootloader 0x0000..0xBFFF and the data flash (calibration,
settings, channels, profiles) are never written. If power is lost mid-way: radio OFF, run this script again, or roll
back with Restore-Dm32P10Baseline.ps1 -Emergency.
After it: radio OFF, Test-Dm32P103Progmem.ps1 -Against p103, then Test-Dm32P103Runtime.ps1 and the acceptance plan.

.EXAMPLE
.\Install-Dm32P103Image.ps1 -Port COM4
#>
param(
	[Parameter(Mandatory)][ValidatePattern('^COM\d+$')][string]$Port,
	[string]$Root = 'C:\dm32'
)
. "$PSScriptRoot\Dm32SysmgrP103.ps1"
$p = Get-Dm32P103Paths $Root
$log = New-Dm32Log 'p103-install' $Root

$why = @()
foreach ($c in (Test-Dm32P103Files $p)) { if (-not $c.Ok) { $why += $c.What } }
$sha = Get-Dm32P103PrepSha $p
if ($sha) {
	$appr = Test-Dm32P103Approval $p $sha
	if ($appr) {
		$why += "update approval $($p.P103Approval): $appr"
	} else {
		$export = (Read-Dm32ApprovalKv $p.P103Approval)['profile-export']
		$c = Test-Dm32ProfileCompat $p $log $export
		if ($c.Code -gt 1) { $why += "profile export ${export}: rollback check exit $($c.Code) (a hazard or no verdict)" }
	}
}
if ($why.Count -gt 0) {
	foreach ($w in $why) { Write-Dm32Log $log "[REFUSED] $w" }
	Write-Dm32Log $log 'Nothing was sent to the radio.'
	Write-Dm32Log $log "Log: $log"
	exit 1
}

$sha8 = $sha.Substring(0, 8)
Confirm-Dm32 @"
UPDATE the DM-32UV on $Port to the Phase 10.3 RX-only System Manager image with the installed codec slot
(update image SHA-256 $sha).
This WRITES the radio's program flash, application sectors 0xC000..0x7B000 only (111); the empty sectors, the codec
slot, the bootloader and the data flash (calibration, settings, channels, profiles) are not written.
Before you go on:
  - at the authorised lab site; the RF monitor is running; antenna or dummy load on;
  - battery charged; radio OFF; cable in; nobody presses PTT;
  - the profile export named in the approval is saved; Restore-Dm32P10Baseline.ps1 is the way back.
When the tool says so, switch the radio ON, then do not touch it, the cable or the battery until the tool ends.
"@ "WRITE $sha8"

$outcome = Invoke-Dm32Write $log (Get-Dm32P103UpdateArgs $p $Port)
if ($outcome -eq 'not-written') {
	Write-Dm32Log $log '[STOPPED BEFORE WRITING]'
	Write-Dm32Log $log $Dm32NotWrittenText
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
Write-Dm32Log $log '  1. Switch the radio OFF with the knob (no soft reset). Leave it off.'
Write-Dm32Log $log "  2. .\Test-Dm32P103Progmem.ps1 -Port $Port -Against p103   (reads only: must say identical)"
Write-Dm32Log $log "  3. Power on with the RF monitor running; .\Test-Dm32P103Runtime.ps1 -Port $Port -Image p103; then the acceptance plan."
Write-Dm32Log $log 'RESULT: WRITTEN'
Write-Dm32Log $log "Log: $log"
exit 0
