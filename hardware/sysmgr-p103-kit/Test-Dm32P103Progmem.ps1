# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
<#
.SYNOPSIS
Reads only: compares the radio's whole 1 MB program flash with the expected file, sector by sector by CRC (no flash
data crosses the cable). Before the Phase 10.3 update (-Against p10), after it (-Against p103), after the rollback
(-Against p10) and after the secondary recovery (-Against sysmgr).

.DESCRIPTION
Runs tools\dm32-stubtool.py --upstream C:\dm32\RadioFoundry PORT --board dm32 --slow-cable --verify-progmem FILE
(upstream's verify through the project's front end; no write flag, checked by both guards).
  -Against p10      C:\dm32\fw\expected_p10_progmem.bin: the installed Phase 10 image (the radio now, and after
                    Restore-Dm32P10Baseline.ps1). Its SHA-256 must be baseline-progmem-sha256 (080eaf79...)
  -Against p103     C:\dm32\fw\expected_p103_progmem.bin: after Install-Dm32P103Image.ps1 (dm32-sysmgr-p103-prep.py)
  -Against sysmgr   C:\dm32\fw\expected_sysmgr_progmem.bin: Phase 9, after Restore-Dm32P9Recovery.ps1
Every byte of the 1 MB is covered: bootloader 0x0000..0xBFFF, application, empty sectors, codec slot. PASS only when
the tool reports the whole program flash identical. Radio OFF, cable in; switch it on when the tool says so.

.EXAMPLE
.\Test-Dm32P103Progmem.ps1 -Port COM4 -Against p10
#>
param(
	[Parameter(Mandatory)][ValidatePattern('^COM\d+$')][string]$Port,
	[Parameter(Mandatory)][ValidateSet('p10', 'p103', 'sysmgr')][string]$Against,
	[string]$Root = 'C:\dm32'
)
. "$PSScriptRoot\Dm32SysmgrP103.ps1"
$p = Get-Dm32P103Paths $Root
$file = switch ($Against) { 'p10' { $p.ExpectedP10 } 'p103' { $p.ExpectedP103 } default { $p.ExpectedSysmgr } }
$log = New-Dm32Log "p103-progmem-vs-$Against" $Root
if (-not (Test-Path $file)) {
	Write-Dm32Log $log "[FAIL] missing $file"
	exit 1
}
if ((Get-Item $file).Length -ne $Dm32ProgmemSize) {
	Write-Dm32Log $log "[FAIL] $file is not 1 MB: not a whole program flash"
	exit 1
}
if ($Against -eq 'p10') {
	$pm = (Get-Dm32P103Manifest $p 'baseline-progmem-sha256').ToUpper()
	if ((Get-Dm32Sha256 $file) -ne $pm) {
		Write-Dm32Log $log "[FAIL] $file is not the verified Phase 10 program flash $pm"
		exit 1
	}
}
Write-Host 'Radio OFF, cable in. Switch the radio ON when the tool says so. Nothing is written.' -ForegroundColor Yellow
Write-Dm32Log $log "expected: $file  SHA-256 $(Get-Dm32Sha256 $file)"
$code = Invoke-Dm32Py $log (Get-Dm32P10VerifyArgs $p $Port $file)
$same = Select-String -Quiet -Pattern 'program flash vs .*: identical' $log
Write-Dm32Log $log ''
if ($code -eq 0 -and $same) {
	Write-Dm32Log $log "[PASS] the whole program flash (1 MB) is identical to $file"
	Write-Dm32Log $log "RESULT: PASS program flash = $Against"
} else {
	Write-Dm32Log $log "[FAIL] the program flash differs from $file (or the read failed): see the sector list above."
	Write-Dm32Log $log '       Do not power the radio on normally: run the same update, rollback or recovery script again (README.md, Stop rules).'
	Write-Dm32Log $log "RESULT: FAIL program flash is not $Against"
}
Write-Dm32Log $log 'Switch the radio OFF and ON.'
Write-Dm32Log $log "Log: $log"
exit [int](-not ($code -eq 0 -and $same))
