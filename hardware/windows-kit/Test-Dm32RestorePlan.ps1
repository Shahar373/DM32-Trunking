# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
<#
.SYNOPSIS
Prepares the path back to the stock firmware without writing anything (step 6): checks the stock file's SHA-256 and
the backup's match with it, and asks upstream's serial_loader.py for its plan with --dry-run. Needs no radio.

.DESCRIPTION
serial_loader.py --stock checks only the file's header, size and blank start, not which build it is (upstream
tools/serial_loader.py:148-180), so it would accept the generic DM32.01.01.049 file, which on an unknown RF section may
leave the receiver dead (upstream docs/spec/hardware-dm32.md 8.10). This script refuses to plan with any file but the
DM32.NRF.01.049 one (SHA-256 below) and checks that the radio's own program flash holds that build.

.EXAMPLE
.\Test-Dm32RestorePlan.ps1 -Port COM4
#>
param(
	[ValidatePattern('^COM\d+$')][string]$Port = 'COM4',   # only named in the dry run's plan: no port is opened
	[string]$Root = 'C:\dm32'
)
. "$PSScriptRoot\Dm32Kit.ps1"
$p = Get-Dm32Paths $Root
$log = New-Dm32Log 'restore-plan' $Root
$stock = Join-Path $p.Stock 'DM32_NRF_049_20251017.bin'
if (-not (Test-Path $stock)) {
	throw "no stock file at ${stock}: download DM32_NRF_049_20251017.bin from Baofeng's official site first"
}
$h = Get-Dm32Sha256 $stock
if ($h -ne $Dm32StockNrf049Sha256) {
	Write-Dm32Log $log "[FAIL] $stock has SHA-256 $h, not the DM32.NRF.01.049 file ($Dm32StockNrf049Sha256). Do not plan a restore with it."
	exit 1
}
Write-Dm32Log $log "[PASS] stock file is DM32.NRF.01.049 (SHA-256 $h)"

$prog = Join-Path $p.Backup 'read1\progmem.bin'
if (Test-Path $prog) {
	$code = Invoke-Dm32Py $log @($p.Verify, '--progmem', $prog, '--stock', $stock)
	Write-Dm32Log $log ($(if ($code -eq 0) { '[PASS] the radio''s program flash holds this stock build' }
		else { '[FAIL] the program flash does not match this stock file: stop, the restore image would differ from what the radio runs' }))
} else {
	Write-Dm32Log $log '[INFO] no backup yet: run this again after the backups to compare'
	$code = 0
}

# upstream's plan: checks the file and prints what it would do; "touch nothing" (serial_loader.py --dry-run)
$plan = Invoke-Dm32Py $log @($p.Loader, '--stock', $stock, '--port', $Port, '--dry-run')
Write-Dm32Log $log ($(if ($plan -eq 0) { '[PASS] serial_loader.py --dry-run accepted the file and printed its plan' }
	else { '[FAIL] serial_loader.py --dry-run refused the file' }))
Write-Dm32Log $log ''
Write-Dm32Log $log 'Data flash: no tool restores it on a DM-32UV. See DATA_FLASH_RESTORE_LIMITS.md.'
Write-Dm32Log $log "Log: $log"
exit [int]($code -ne 0 -or $plan -ne 0)
