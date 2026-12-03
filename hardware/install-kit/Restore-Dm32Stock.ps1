# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
<#
.SYNOPSIS
WRITES THE RADIO: puts the stock firmware back. Primary route A: the backup's own application area through the boot ROM
and the stub, so the program flash becomes byte-identical to the backup. -Fallback: route B, the official stock file
through the Baofeng update mode (PTT + SK1), for when the boot ROM route cannot be used.

.DESCRIPTION
Route A runs, and nothing else:
  dm32-stubtool.py --upstream C:\dm32\RadioFoundry PORT --board dm32 --slow-cable --baud off --write-app C:\dm32\fw\app_from_dump.bin
app_from_dump.bin is the backup's 0xC000..0x100000, written by dm32-install-prep.py and checked against the stock file;
its SHA-256 must be the one PREP.txt recorded. Only sectors that differ are rewritten, each read back by CRC. It needs
no flash approval: the way back must always be open. It still asks for a typed RESTORE.

Route B (-Fallback) runs:
  serial_loader.py --stock C:\dm32\stock\DM32_NRF_049_20251017.bin --port PORT
with the radio in update mode (OFF; hold PTT + SK1; switch ON; release). It erases the whole application area first,
sends 854 blocks with a CRC each, and reads nothing back: check afterwards with Test-Dm32Progmem.ps1 -Against backup
(only sector 0xE1000 may differ, research/16). Upstream has never run this route on Windows or with a CH340 cable.

Neither route writes the data flash. What the lab image wrote there (at most one 256-byte settings record at 0x711000
on a blank region; nothing on a foreign one) stays: DATA_FLASH_RESTORE_LIMITS.md.

.EXAMPLE
.\Restore-Dm32Stock.ps1 -Port COM4
.\Restore-Dm32Stock.ps1 -Port COM4 -Fallback
#>
param(
	[Parameter(Mandatory)][ValidatePattern('^COM\d+$')][string]$Port,
	[switch]$Fallback,
	[string]$Root = 'C:\dm32'
)
. "$PSScriptRoot\Dm32Install.ps1"
$p = Get-Dm32InstallPaths $Root
$log = New-Dm32Log $(if ($Fallback) { 'restore-fallback' } else { 'restore' }) $Root
$stock = Join-Path $p.Stock 'DM32_NRF_049_20251017.bin'

if ($Fallback) {
	if (-not (Test-Path $stock) -or (Get-Dm32Sha256 $stock) -ne $Dm32StockNrf049Sha256) {
		Write-Dm32Log $log "[REFUSED] $stock is missing or is not the official NRF-049 file (SHA-256 $Dm32StockNrf049Sha256)."
		exit 1
	}
	Confirm-Dm32 @"
RESTORE the stock firmware through the Baofeng update mode on $Port (route B, fallback).
This ERASES and rewrites the radio's application area. Put the radio in update mode now:
OFF; hold PTT and SK1; switch ON; release. Then type the phrase; the tool then asks for Enter once more before it
writes. Do not run --probe first: the loader answers its handshake once per power-on.
"@ 'RESTORE'
	$code = Invoke-Dm32WriteInteractive $log (Get-Dm32FallbackArgs $p $Port $stock)
	# route B erases at once and reads nothing back: any failure counts as interrupted
	$outcome = if ($code -eq 0) { 'ok' } else { 'interrupted' }
} else {
	$why = @()
	if (-not (Test-Path $p.AppFromDump)) { $why += "missing $($p.AppFromDump): run Test-Dm32InstallReady.ps1 (no radio needed)" }
	elseif (-not (Test-Path $p.Prep) -or -not (Select-String -Quiet -SimpleMatch (Get-Dm32Sha256 $p.AppFromDump).ToLower() $p.Prep)) {
		$why += 'app_from_dump.bin is not the file PREP.txt recorded'
	}
	if ($why.Count -gt 0) {
		foreach ($w in $why) { Write-Dm32Log $log "[REFUSED] $w" }
		Write-Dm32Log $log 'Nothing was sent. If the boot ROM route cannot be used, run with -Fallback.'
		exit 1
	}
	Confirm-Dm32 @"
RESTORE the stock firmware on $Port from the backup's application area (route A).
This WRITES the radio's program flash (application area only). Battery charged; radio OFF; cable in; antenna on.
When the tool says so, switch the radio ON, then do not touch it until the tool ends.
"@ 'RESTORE'
	$outcome = Invoke-Dm32Write $log (Get-Dm32RestoreArgs $p $Port)
}
if ($outcome -eq 'not-written') {
	Write-Dm32Log $log '[STOPPED BEFORE WRITING]'
	Write-Dm32Log $log $Dm32NotWrittenText
	exit 2
}
if ($outcome -ne 'ok') {
	Write-Dm32Log $log '[WRITE INTERRUPTED]'
	Write-Dm32Log $log $Dm32WriteFailedText
	if ($Fallback) { Write-Dm32Log $log 'Route B left the application area erased or partial: recover with route A (this script without -Fallback).' }
	exit 3
}
Write-Dm32Log $log ''
Write-Dm32Log $log 'Written. Switch the radio OFF with the knob, then:'
Write-Dm32Log $log "  .\Test-Dm32Progmem.ps1 -Port $Port -Against backup   (reads only)"
Write-Dm32Log $log 'Then switch it on normally: the stock firmware must start and receive as before.'
Write-Dm32Log $log "Log: $log"
exit 0
