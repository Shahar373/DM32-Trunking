# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
<#
.SYNOPSIS
Checks, without the radio, that everything for the Phase 10 update, its rollback to the installed Phase 9 image
(af98e843) and the way back to stock is in place. Writes nothing, to the radio or to a file other than its log.

.DESCRIPTION
In order, each a PASS or a FAIL:
  1. the lab kit's tool check (..\windows-kit\Test-Dm32Tools.ps1: Python, pyserial, the upstream checkout at the pinned
     commit, its self-tests). -SkipToolCheck skips it and says so (READY then says it was skipped);
  2. the files (Test-Dm32P10Files): the Phase 10 image against SYSMGR_UPDATE_MANIFEST.txt; the rollback image
     af98e843; expected_sysmgr_progmem.bin and app_from_dump.bin; PREP-SYSMGR-P10.txt passed for these images; the
     update image is the one it checked; keep-from 0x7A000 and at most 110 sectors; and, compared here sector by sector,
     expected_p10_progmem.bin against the radio now: bootloader identical, 0x7A000..0x100000 (empty sectors and the
     codec slot) identical, at most 110 application sectors changed;
  3. a profile export of the radio (Export-Dm32Profiles.ps1, at most 24 hours old, or the one the approval names) and
     its rollback check (dm32-t3-profile.py compat): a HAZARD is a FAIL;
  4. the update approval C:\dm32\logs\FLASH-APPROVAL-P10.txt (README.md, "Approval file") names the update image, the
     rollback image, PASS RF and run-time logs and the profile export, and is at most 14 days old.
READY only when all pass. A NOT READY never changes anything.

.EXAMPLE
.\Test-Dm32P10Ready.ps1
#>
param(
	[switch]$SkipToolCheck,
	[string]$Root = 'C:\dm32'
)
. "$PSScriptRoot\Dm32SysmgrUpdate.ps1"
$p = Get-Dm32UpdatePaths $Root
$log = New-Dm32Log 'p10-ready' $Root
$bad = 0
function Step([bool]$ok, [string]$what) {
	$tag = if ($ok) { 'PASS' } else { 'FAIL'; $script:bad++ }
	Write-Dm32Log $log "[$tag] $what"
}

if ($SkipToolCheck) {
	Write-Dm32Log $log '[SKIP] Test-Dm32Tools.ps1 (-SkipToolCheck)'
} else {
	& (Join-Path $p.Project 'hardware\windows-kit\Test-Dm32Tools.ps1') -Root $Root | Out-Null
	Step ($LASTEXITCODE -eq 0) 'Test-Dm32Tools.ps1 (see its own log)'
}

foreach ($c in (Test-Dm32P10Files $p)) { Step $c.Ok $c.What }

$kv = if (Test-Path $p.P10Approval) { Read-Dm32ApprovalKv $p.P10Approval } else { @{} }
$export = if ($kv.ContainsKey('profile-export')) { $kv['profile-export'] } else { Get-Dm32RecentExport $p }
if (-not $export) {
	Step $false 'a profile export of the radio (Export-Dm32Profiles.ps1 -Label before-p10, at most 24 hours old)'
} else {
	Write-Dm32Log $log "profile export ${export}:"
	$c = Test-Dm32ProfileCompat $p $log $export
	Step ($c.Code -le 1) "profile export $export read and checked for the rollback (compat exit $($c.Code); 2 = a hazard, 3 = no verdict)"
}

$sha = Get-Dm32P10PrepSha $p
$appr = if ($sha) { Test-Dm32P10Approval $p $sha } else { 'no update image SHA-256 (PREP-SYSMGR-P10.txt)' }
Step ($appr -eq '') "update approval $($p.P10Approval)$(if ($appr) { ': ' + $appr })"

Write-Dm32Log $log ''
if ($bad -eq 0) {
	$skip = if ($SkipToolCheck) { ' (tool check SKIPPED: run it on the lab PC)' } else { '' }
	Write-Dm32Log $log "READY$skip. The update is Install-Dm32P10Image.ps1, at the lab site, RF monitor running (README.md)."
} else {
	Write-Dm32Log $log "NOT READY: $bad check(s) failed. Nothing was changed."
}
Write-Dm32Log $log "Log: $log"
exit [int]($bad -ne 0)
