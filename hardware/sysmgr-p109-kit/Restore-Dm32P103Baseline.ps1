# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
<#
.SYNOPSIS
PROPOSED, REFUSES WHILE SYSMGR_P109_MANIFEST.txt SAYS PROPOSED. The primary rollback of the Phase 10.9 update: writes
back the installed Phase 10.3 image (rfoundry_dm32_rx-only-sysmgr-p103_codec.bin, baseline-merged-sha256 0a261aa4...).

.DESCRIPTION
While this kit is PROPOSED nothing of it can have been written to a radio, so there is nothing to roll back: the
script refuses first (exit 1) and opens no port. A radio still on Phase 10.3 needs nothing; a radio in any other state
uses the APPROVED Phase 10.3 kit (..\sysmgr-p103-kit\README.md, its rollback and recovery scripts).
Once approved it would check the rollback image against the Git manifest and the person's typed confirmation, then
run only:
  dm32-stubtool.py --upstream C:\dm32\RadioFoundry PORT --board dm32 --slow-cable --baud off
      --write-app C:\dm32\fw\rfoundry_dm32_rx-only-sysmgr-p103_codec.bin --keep-from 0x7B000
It works from a mixed application area (an interrupted update) because the codec slot is never part of the write.

.EXAMPLE
.\Restore-Dm32P103Baseline.ps1 -Profile A -Port COM4
#>
param(
	[Parameter(Mandatory)][ValidateSet('A', 'B')][Alias('Profile')][string]$Kp,
	[Parameter(Mandatory)][ValidatePattern('^COM\d+$')][string]$Port,
	[string]$Root = 'C:\dm32'
)
. "$PSScriptRoot\Dm32SysmgrP109.ps1"
$p = Get-Dm32P109Paths $Root $Kp
$log = New-Dm32Log "p109$($p.Profile.ToLower())-rollback" $Root

$gate = Test-Dm32P109Approved $p
if ($gate) {
	Write-Dm32Log $log "[REFUSED] $gate"
	Write-Dm32Log $log 'Nothing was sent to the radio. No port was opened. A radio in another state: the approved Phase 10.3 kit.'
	Write-Dm32Log $log 'RESULT: REFUSED (PROPOSED)'
	Write-Dm32Log $log "Log: $log"
	exit 1
}
$rb = (Get-Dm32P109Manifest $p 'baseline-merged-sha256').ToUpper()
$have = Get-Dm32ShaOrMissing $p.P103CodecImage
if ($have -ne $rb) {
	Write-Dm32Log $log "[REFUSED] $($p.P103CodecImage) SHA-256 $have is not the installed Phase 10.3 image $rb"
	Write-Dm32Log $log 'Nothing was sent to the radio.'
	exit 1
}
Confirm-Dm32 @"
ROLL BACK the DM-32UV on $Port to the installed Phase 10.3 image (SHA-256 $rb).
This WRITES application sectors 0xC000..0x7B000 only. Radio OFF, cable in, battery charged.
"@ "ROLLBACK $($rb.Substring(0, 8))"
$outcome = Invoke-Dm32Write $log (Get-Dm32P109RollbackArgs $p $Port)
if ($outcome -eq 'not-written') { Write-Dm32Log $log $Dm32NotWrittenText; Write-Dm32Log $log 'RESULT: NOT WRITTEN'; exit 2 }
if ($outcome -ne 'ok') { Write-Dm32Log $log $Dm32WriteFailedText; Write-Dm32Log $log 'Radio OFF; run this script again.'; Write-Dm32Log $log 'RESULT: INTERRUPTED'; exit 3 }
Write-Dm32Log $log 'RESULT: WRITTEN (Phase 10.3)'
Write-Dm32Log $log "Log: $log"
exit 0
