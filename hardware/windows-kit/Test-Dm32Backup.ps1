# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
<#
.SYNOPSIS
Checks the backups offline (step 5): SHA-256 of every file, read 1 against read 2, the stock build, the factory
calibration page, and the stock file if present. Needs no radio and opens no port.

.DESCRIPTION
Runs this project's tools\verify-dm32-backup.py (sizes, not blank, both reads equal, stock build by the SHA-256 of
its codec window, the calibration page with ID 2 and header 00 40 00 47 FF FF FF FF, the program flash against the
stock file) and extracts the calibration page to backup\cal_page.bin. Writes a SHA256SUMS.txt next to the backups.

.EXAMPLE
.\Test-Dm32Backup.ps1
#>
param([string]$Root = 'C:\dm32')
. "$PSScriptRoot\Dm32Kit.ps1"
$p = Get-Dm32Paths $Root
$log = New-Dm32Log 'verify-backup' $Root
$r1 = Join-Path $p.Backup 'read1'
$r2 = Join-Path $p.Backup 'read2'
foreach ($f in @("$r1\progmem.bin", "$r1\q128.bin", "$r2\progmem.bin", "$r2\q128.bin")) {
	if (-not (Test-Path $f)) { throw "missing ${f}: make two reads with Backup-Dm32.ps1 first" }
}

$sums = Join-Path $p.Backup 'SHA256SUMS.txt'
$lines = foreach ($f in Get-ChildItem -Recurse -File $p.Backup -Include *.bin) {
	'{0}  {1}' -f (Get-Dm32Sha256 $f.FullName).ToLower(), $f.FullName.Substring($p.Backup.Length + 1)
}
$lines | Set-Content -Encoding ascii $sums
$lines | ForEach-Object { Write-Dm32Log $log $_ }

$same = (Get-Dm32Sha256 "$r1\progmem.bin") -eq (Get-Dm32Sha256 "$r2\progmem.bin") -and
	(Get-Dm32Sha256 "$r1\q128.bin") -eq (Get-Dm32Sha256 "$r2\q128.bin")
Write-Dm32Log $log ($(if ($same) { '[PASS] read 1 and read 2 are identical' } else { '[FAIL] read 1 and read 2 differ: read again' }))

$cal = Join-Path $p.Backup 'cal_page.bin'
$pyArgs = @($p.Verify, '--progmem', "$r1\progmem.bin", '--q128', "$r1\q128.bin", '--second-progmem', "$r2\progmem.bin",
	'--second-q128', "$r2\q128.bin")
if (-not (Test-Path $cal)) { $pyArgs += @('--cal-out', $cal) }
$stock = Join-Path $p.Stock 'DM32_NRF_049_20251017.bin'
if (Test-Path $stock) { $pyArgs += @('--stock', $stock) }
$code = Invoke-Dm32Py $log $pyArgs
if (Test-Path $cal) {
	Write-Dm32Log $log ("calibration page {0}: SHA-256 {1}" -f $cal, (Get-Dm32Sha256 $cal))
}
Write-Dm32Log $log ''
Write-Dm32Log $log 'Copy the backup folder, SHA256SUMS.txt and this log to two other media, one off-site. Never into a Git repository.'
Write-Dm32Log $log "Log: $log"
exit [int](-not $same -or $code -ne 0)
