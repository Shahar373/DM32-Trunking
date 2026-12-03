# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
<#
.SYNOPSIS
Checks one copy of the backup folder (Go/No-Go G1.4) against its SHA256SUMS.txt: every listed file is there with the
same SHA-256, and cal_page.bin is listed. Reads files only; needs no radio and no Python.

.EXAMPLE
.\Test-Dm32BackupCopy.ps1 -Path E:\dm32-backup
#>
param(
	[Parameter(Mandatory)][string]$Path,
	[string]$Root = 'C:\dm32'
)
. "$PSScriptRoot\Dm32Kit.ps1"
$log = New-Dm32Log 'verify-copy' $Root
$sums = Join-Path $Path 'SHA256SUMS.txt'
if (-not (Test-Path $sums)) { throw "no SHA256SUMS.txt in ${Path}: copy the whole backup folder" }
$bad = 0
$names = @()
foreach ($line in Get-Content $sums) {
	$h, $rel = $line -split '  ', 2
	$names += $rel
	$f = Join-Path $Path ($rel -replace '/', '\')
	$same = (Test-Path $f) -and ((Get-Dm32Sha256 $f).ToLower() -eq $h)
	if (-not $same) { $bad++ }
	Write-Dm32Log $log ("[{0}] {1}" -f $(if ($same) { 'PASS' } else { 'FAIL' }), $f)
}
if ($names -notcontains 'cal_page.bin') { $bad++; Write-Dm32Log $log '[FAIL] cal_page.bin is not in the list' }
Write-Dm32Log $log ($(if ($bad) { "$bad problem(s): this copy is not good" } else { "This copy at $Path is complete and intact." }))
Write-Dm32Log $log "Log: $log"
exit [int]($bad -ne 0)
