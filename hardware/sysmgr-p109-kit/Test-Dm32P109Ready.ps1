# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
<#
.SYNOPSIS
PROPOSED kit. Checks, without the radio, everything for the Phase 10.9 update of profile A or B, its rollback to the
installed Phase 10.3 image and the recovery to Phase 10. Writes nothing, to the radio or to a file other than its log.

.DESCRIPTION
Each a PASS or a FAIL:
  1. the Git manifest's approval-status: PROPOSED is a FAIL (this phase: no physical installation without a separate
     review and approval);
  2. the files (Test-Dm32P109Files): the profile's image against SYSMGR_P109_MANIFEST.txt; the installed Phase 10.3
     image and the radio's verified program flash; the Phase 10 image; PREP-SYSMGR-P109<A|B>.txt; keep-from 0x7B000
     and 111 sectors; and, compared here sector by sector, the expected program flash after the update against the
     radio now: bootloader identical, 0x7B000..0x100000 identical, exactly update-sectors-expected sectors changed;
  3. the approval C:\dm32\logs\FLASH-APPROVAL-P109.txt (Test-Dm32P109Approval).
READY only when all pass. A NOT READY never changes anything.

.EXAMPLE
.\Test-Dm32P109Ready.ps1 -Profile B
#>
param(
	[Parameter(Mandatory)][ValidateSet('A', 'B')][Alias('Profile')][string]$Kp,
	[string]$Root = 'C:\dm32'
)
. "$PSScriptRoot\Dm32SysmgrP109.ps1"
$p = Get-Dm32P109Paths $Root $Kp
$log = New-Dm32Log "p109$($p.Profile.ToLower())-ready" $Root
$bad = 0
function Step([bool]$ok, [string]$what) {
	$tag = if ($ok) { 'PASS' } else { 'FAIL'; $script:bad++ }
	Write-Dm32Log $log "[$tag] $what"
}
$appr = Test-Dm32P109Approved $p
Step ($appr -eq '') $(if ($appr) { $appr } else { 'SYSMGR_P109_MANIFEST.txt approves this kit' })
foreach ($c in (Test-Dm32P109Files $p)) { Step $c.Ok $c.What }
$sha = Get-Dm32P109PrepSha $p
if ($sha) {
	$why = Test-Dm32P109Approval $p $sha
	Step ($why -eq '') $(if ($why) { "approval $($p.P109Approval): $why" } else { "approval $($p.P109Approval)" })
} else {
	Step $false 'approval: no passed preparation to approve'
}
Write-Dm32Log $log ''
if ($bad -gt 0) {
	Write-Dm32Log $log "RESULT: NOT READY ($bad check(s) failed). Nothing was changed."
	Write-Dm32Log $log "Log: $log"
	exit 1
}
Write-Dm32Log $log "RESULT: READY (profile $($p.Profile))"
Write-Dm32Log $log "Log: $log"
exit 0
