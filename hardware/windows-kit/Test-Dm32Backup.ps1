# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
<#
.SYNOPSIS
Checks the existing backups offline (step 5): read 1 against read 2, the stock build (must be DM32.NRF.01.049 by its
codec window), exactly one factory calibration page, its extraction to cal_page.bin, and a SHA256SUMS.txt that lists
every dump AND cal_page.bin. Needs no radio and opens no port. Safe to run again: nothing is overwritten.

.DESCRIPTION
Runs this project's tools\verify-dm32-backup.py once with --cal-out and --sums, so the list is written after the
calibration page is extracted. The tool refuses to write either file inside a Git working tree, and if cal_page.bin is
already there it compares it instead of overwriting it. Every SHA-256 is then re-checked here with Get-FileHash, so
the list does not depend on Python alone.
Fails (exit 1) when: the two reads differ; the program flash is not DM32.NRF.01.049 (another build or none); there are
no or several calibration pages; the page's header is wrong; an existing cal_page.bin differs; the stock file (if
present) is not the DM32_NRF_049_20251017.bin one or does not match the dump.

.EXAMPLE
.\Test-Dm32Backup.ps1
#>
param(
	[string]$Root = 'C:\dm32',
	[string]$First = 'read1',
	[string]$Second = 'read2'
)
. "$PSScriptRoot\Dm32Kit.ps1"
$p = Get-Dm32Paths $Root
$log = New-Dm32Log 'verify-backup' $Root
$r1 = Join-Path $p.Backup $First
$r2 = Join-Path $p.Backup $Second
foreach ($f in @("$r1\progmem.bin", "$r1\q128.bin", "$r2\progmem.bin", "$r2\q128.bin")) {
	if (-not (Test-Path $f)) { throw "missing ${f}: the backups must be in $($p.Backup)\$First and \$Second" }
}
$cal = Join-Path $p.Backup 'cal_page.bin'
$sums = Join-Path $p.Backup 'SHA256SUMS.txt'
if (Test-Path $sums) {
	$old = Join-Path $p.Backup ("SHA256SUMS-{0}.txt" -f (Get-Date -Format 'yyyyMMdd-HHmmss'))
	Copy-Item $sums $old
	Write-Dm32Log $log "[INFO] previous list kept as $old"
}

$pyArgs = @($p.Verify, '--progmem', "$r1\progmem.bin", '--q128', "$r1\q128.bin", '--second-progmem', "$r2\progmem.bin",
	'--second-q128', "$r2\q128.bin", '--cal-out', $cal, '--sums', $sums, '--expect-build', 'nrf049')
$stock = Join-Path $p.Stock 'DM32_NRF_049_20251017.bin'
if (Test-Path $stock) { $pyArgs += @('--stock', $stock) } else { Write-Dm32Log $log "[INFO] no stock file at $stock yet: the dump-against-stock check is skipped" }
$code = Invoke-Dm32Py $log $pyArgs

# Independent re-check of the list with Windows' own SHA-256
$listOk = Test-Path $sums
if ($listOk) {
	$names = @()
	foreach ($line in Get-Content $sums) {
		$h, $rel = $line -split '  ', 2
		$names += $rel
		$f = Join-Path $p.Backup ($rel -replace '/', '\')
		$same = (Test-Path $f) -and ((Get-Dm32Sha256 $f).ToLower() -eq $h)
		if (-not $same) { $listOk = $false }
		Write-Dm32Log $log ("[{0}] Get-FileHash {1}" -f $(if ($same) { 'PASS' } else { 'FAIL' }), $rel)
	}
	$hasCal = $names -contains 'cal_page.bin'
	Write-Dm32Log $log ("[{0}] cal_page.bin is in SHA256SUMS.txt" -f $(if ($hasCal) { 'PASS' } else { 'FAIL' }))
	$listOk = $listOk -and $hasCal
} else {
	Write-Dm32Log $log '[FAIL] SHA256SUMS.txt was not written'
}
Write-Dm32Log $log ''
Write-Dm32Log $log 'Next: copy the backup folder (dumps, cal_page.bin, SHA256SUMS.txt) and this log to two other media, one off-site,'
Write-Dm32Log $log 'then on each copy run: .\Test-Dm32BackupCopy.ps1 -Path <copy folder>. Never into a Git repository.'
Write-Dm32Log $log "Log: $log"
exit [int]($code -ne 0 -or -not $listOk)
