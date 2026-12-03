# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
<#
.SYNOPSIS
WRITES THE RADIO: takes the codec out again and leaves the lab RX-only image alone (the recovery of research/23).

.DESCRIPTION
Runs, and nothing else:
  dm32-stubtool.py --upstream C:\dm32\RadioFoundry PORT --board dm32 --slow-cable --baud off
      --write-app C:\dm32\fw\rx-only-recovery.bin --keep-below 0x77000
rx-only-recovery.bin is the lab image of MANIFEST.txt padded with 0xFF to 0x100000 (made by dm32-codec-prep.py, its
SHA-256 in CODEC_MANIFEST.txt; nothing proprietary in it). Only the sectors that differ are rewritten: the codec slot is
erased; the application sectors are not written (--keep-below). Like the return to stock, it needs no flash approval:
the way back must always be open. It still asks for a typed RECOVER. For the stock firmware use Restore-Dm32Stock.ps1,
which works from any state.
After it: radio OFF, Test-Dm32Progmem.ps1 -Against recovery.

.EXAMPLE
.\Restore-Dm32RxOnly.ps1 -Port COM4
#>
param(
	[Parameter(Mandatory)][ValidatePattern('^COM\d+$')][string]$Port,
	[string]$Root = 'C:\dm32'
)
. "$PSScriptRoot\Dm32Install.ps1"
$p = Get-Dm32InstallPaths $Root
$log = New-Dm32Log 'recover-rxonly' $Root

$want = (Get-Dm32CodecManifest $p.CodecManifest 'recovery-sha256').ToUpper()
$why = @()
if (-not (Test-Path $p.Recovery)) { $why += "missing $($p.Recovery): run Test-Dm32CodecReady.ps1 (no radio needed)" }
elseif ((Get-Dm32Sha256 $p.Recovery) -ne $want) { $why += 'rx-only-recovery.bin is not the one CODEC_MANIFEST.txt names' }
if ($why.Count -gt 0) {
	foreach ($w in $why) { Write-Dm32Log $log "[REFUSED] $w" }
	Write-Dm32Log $log 'Nothing was sent. Restore-Dm32Stock.ps1 works from any state.'
	exit 1
}
Confirm-Dm32 @"
RECOVER the RX-only image without a codec on $Port (erases the codec slot; the application is not written).
Battery charged; radio OFF; cable in; antenna or dummy load on. When the tool says so, switch the radio ON, then do not
touch it until the tool ends.
"@ 'RECOVER'
$outcome = Invoke-Dm32Write $log (Get-Dm32RecoveryArgs $p $Port)
if ($outcome -eq 'not-written') {
	Write-Dm32Log $log '[STOPPED BEFORE WRITING]'
	Write-Dm32Log $log $Dm32NotWrittenText
	Write-Dm32Log $log 'A --keep-below refusal means the application area is not the lab image: use Restore-Dm32Stock.ps1.'
	exit 2
}
if ($outcome -ne 'ok') {
	Write-Dm32Log $log '[WRITE INTERRUPTED]'
	Write-Dm32Log $log $Dm32WriteFailedText
	exit 3
}
Write-Dm32Log $log 'Written and verified by CRC. Radio OFF, then:'
Write-Dm32Log $log "  .\Test-Dm32Progmem.ps1 -Port $Port -Against recovery"
Write-Dm32Log $log "Log: $log"
exit 0
