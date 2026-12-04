# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
<#
.SYNOPSIS
Reads only: exports the System Manager profiles from the radio to C:\dm32\profiles\<time>-<label>.json and checks
them for the rollback to Phase 9 (docs/sysmgr-profile-migration.md). The backup of the profiles before an update and
before a rollback.

.DESCRIPTION
The radio must be ON, running the Phase 9 or Phase 10 image, the cable in. Over the debug link,
tools\dm32-t3-export.py sends only CPKV GET requests for the system records 0x0100-0x0107 and the system entries
0x0200-0x02FE; it never reads a system key (0x0300-0x03FF) and never sends a set, a remove or any other command. An
existing export is never overwritten. Then, offline, tools\dm32-t3-profile.py compat reports what the Phase 9 image
would hunt for each system against what Phase 10 does:
  SAFE                  exit 0
  SAFE WITH WARNINGS    exit 1  (drafts, parked channels, sites: Phase 9 shows them differently, starts nothing new)
  HAZARD                exit 2  (a disabled site's channel stored unparked: Phase 9 would hunt or map it)
The JSON file is the profile backup: keep it with the lab log. It holds no firmware, codec or calibration.

.EXAMPLE
.\Export-Dm32Profiles.ps1 -Port COM4 -Label before-p10
.\Export-Dm32Profiles.ps1 -Port COM4 -Label before-rollback
#>
param(
	[Parameter(Mandatory)][ValidatePattern('^COM\d+$')][string]$Port,
	[Parameter(Mandatory)][ValidatePattern('^[a-z0-9-]{1,32}$')][string]$Label,
	[string]$Root = 'C:\dm32'
)
. "$PSScriptRoot\Dm32SysmgrUpdate.ps1"
$p = Get-Dm32UpdatePaths $Root
$log = New-Dm32Log "profiles-$Label" $Root
New-Item -ItemType Directory -Force -Path $p.Profiles | Out-Null
$out = Join-Path $p.Profiles ("{0}-{1}.json" -f (Get-Date -Format 'yyyyMMdd-HHmmss'), $Label)
foreach ($f in @($p.ExportTool, $p.ProfileTool)) {
	if (-not (Test-Path $f)) { Write-Dm32Log $log "[FAIL] missing $f"; exit 2 }
}
$rc = Invoke-Dm32Py $log @($p.ExportTool, '--upstream', $p.Upstream, '--port', $Port, '--out', $out)
if ($rc -ne 0 -or -not (Test-Path $out)) {
	Write-Dm32Log $log '[FAIL] the export did not complete: nothing was written (see above). The radio was only read.'
	Write-Dm32Log $log "Log: $log"
	exit 2
}
Write-Dm32Log $log "[OK] export $out  SHA-256 $(Get-Dm32Sha256 $out)"
Write-Dm32Log $log ''
Write-Dm32Log $log 'Rollback check (Phase 9 view of these profiles):'
$c = Test-Dm32ProfileCompat $p $log $out
Write-Dm32Log $log "compat exit $($c.Code)"
Write-Dm32Log $log "EXPORT: $out"
Write-Dm32Log $log "Log: $log"
exit $c.Code
