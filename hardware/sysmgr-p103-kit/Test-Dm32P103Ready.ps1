# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
<#
.SYNOPSIS
Checks, without the radio, that everything for the Phase 10.3 update, its rollback to the installed Phase 10 image,
the secondary recovery to Phase 9 and the way back to stock is in place. Writes nothing, to the radio or to a file
other than its log.

.DESCRIPTION
In order, each a PASS or a FAIL:
  1. the lab kit's tool check (..\windows-kit\Test-Dm32Tools.ps1). -SkipToolCheck skips it and says so;
  2. the files (Test-Dm32P103Files): the Phase 10.3 image against SYSMGR_P103_MANIFEST.txt; the installed Phase 10
     image and the radio's verified program flash; the Phase 9 image; expected_sysmgr_progmem.bin and
     app_from_dump.bin; PREP-SYSMGR-P103.txt passed for these images; keep-from 0x7B000 and 111 sectors; and,
     compared here sector by sector, expected_p103_progmem.bin against the radio now: bootloader identical,
     0x7B000..0x100000 identical, exactly update-sectors-expected application sectors changed;
  3. a profile export of the radio (..\sysmgr-update-kit\Export-Dm32Profiles.ps1) and its check for the secondary
     recovery to Phase 9 (dm32-t3-profile.py compat): a HAZARD is a FAIL;
  4. the approval C:\dm32\logs\FLASH-APPROVAL-P103.txt names the update image, the primary rollback image, a FULL
     PASS RF log, a live PASS run-time log of the installed Phase 10 image and the profile export, and is at most 14
     days old.
READY only when all pass. A NOT READY never changes anything.

.EXAMPLE
.\Test-Dm32P103Ready.ps1
#>
param(
	[switch]$SkipToolCheck,
	[string]$Root = 'C:\dm32'
)
. "$PSScriptRoot\Dm32SysmgrP103.ps1"
$p = Get-Dm32P103Paths $Root
$log = New-Dm32Log 'p103-ready' $Root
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

foreach ($c in (Test-Dm32P103Files $p)) { Step $c.Ok $c.What }

$kv = if (Test-Path $p.P103Approval) { Read-Dm32ApprovalKv $p.P103Approval } else { @{} }
$export = if ($kv.ContainsKey('profile-export')) { $kv['profile-export'] } else { Get-Dm32RecentExport $p }
if (-not $export) {
	Step $false 'a profile export of the radio (..\sysmgr-update-kit\Export-Dm32Profiles.ps1 -Label before-p103, at most 24 hours old)'
} else {
	Write-Dm32Log $log "profile export ${export}:"
	$c = Test-Dm32ProfileCompat $p $log $export
	Step ($c.Code -le 1) "profile export $export read and checked for the secondary recovery to Phase 9 (compat exit $($c.Code); 2 = a hazard, 3 = no verdict)"
}

$sha = Get-Dm32P103PrepSha $p
$appr = if ($sha) { Test-Dm32P103Approval $p $sha } else { 'no update image SHA-256 (PREP-SYSMGR-P103.txt)' }
Step ($appr -eq '') "update approval $($p.P103Approval)$(if ($appr) { ': ' + $appr })"

Write-Dm32Log $log ''
if ($bad -eq 0) {
	$skip = if ($SkipToolCheck) { ' (tool check SKIPPED: run it on the lab PC)' } else { '' }
	Write-Dm32Log $log "READY$skip. The update is Install-Dm32P103Image.ps1, at the lab site, RF monitor running (README.md)."
} else {
	Write-Dm32Log $log "NOT READY: $bad check(s) failed. Nothing was changed."
}
Write-Dm32Log $log "Log: $log"
exit [int]($bad -ne 0)
