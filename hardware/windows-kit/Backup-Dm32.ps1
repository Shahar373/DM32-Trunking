# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
<#
.SYNOPSIS
Reads both flashes of the DM-32UV into files (step 4), with upstream's stubtool.py, and logs their SHA-256. Reads only.

.DESCRIPTION
THIS SCRIPT TALKS TO THE RADIO. Run it only with the owner's go-ahead (GO_NO_GO.md, gate G2).

What happens to the radio: at power-on its boot ROM loads upstream's stub into RAM (nothing is written to either
flash), the stub reads the program flash (1 MB) and the data flash (16 MB), and at the next power-on the radio starts
its own firmware again. The argument list is fixed here: --slow-cable --progmem FILE --q128 FILE. Nothing can be added
to it, and Dm32Kit.ps1 refuses any write flag. --board is left out on purpose: upstream's stub/USER-GUIDE.md says a
backup works without it and that writing is then refused by the tool itself (with -BoardLed it is given, only so the
radio's LED shows progress; that also enables the tool's checked writes, which this script never asks for).

Run it twice, with -Read 1 and -Read 2 and a power cycle between, then Test-Dm32Backup.ps1 compares the two.
On this project's radio both reads were made on 2026-12-03: do not run it again; it refuses to write into a
folder that is not empty anyway.

.EXAMPLE
.\Backup-Dm32.ps1 -Port COM4 -Read 1
#>
param(
	[Parameter(Mandatory)][ValidatePattern('^COM\d+$')][string]$Port,
	[Parameter(Mandatory)][ValidateSet(1, 2, 3)][int]$Read,
	[switch]$BoardLed,
	[string]$Root = 'C:\dm32'
)
. "$PSScriptRoot\Dm32Kit.ps1"
$p = Get-Dm32Paths $Root
$dir = Join-Path $p.Backup "read$Read"
if ((Test-Path $dir) -and (Get-ChildItem $dir | Measure-Object).Count -gt 0) {
	throw "$dir is not empty: a backup is never overwritten. Use another -Read number or move the old files."
}
New-Item -ItemType Directory -Force -Path $dir | Out-Null
$prog = Join-Path $dir 'progmem.bin'
$q128 = Join-Path $dir 'q128.bin'
$log = New-Dm32Log "backup-read$Read" $Root

$pyArgs = @($p.StubTool, $Port, '--slow-cable', '--progmem', $prog, '--q128', $q128)
if ($BoardLed) { $pyArgs = @($p.StubTool, $Port, '--board', 'dm32', '--slow-cable', '--progmem', $prog, '--q128', $q128) }
Assert-Dm32ReadOnly $pyArgs

Confirm-Dm32 @"
Read $Read of the DM-32UV on $Port into $dir.
Before you go on: battery charged, radio OFF, cable in, antenna on, no PTT.
When the tool says so, switch the radio ON. Do not touch the cable or the battery until it finishes
(about 1 minute for the program flash, a few minutes for the data flash).
"@ 'READ ONLY'

$code = Invoke-Dm32Py $log $pyArgs
if ($code -ne 0) {
	Write-Dm32Log $log "stubtool.py failed (exit $code). Switch the radio off and on: it starts its own firmware. Nothing was written."
	exit 1
}
foreach ($f in @($prog, $q128)) {
	if (-not (Test-Path $f)) { Write-Dm32Log $log "missing $f"; exit 1 }
	$len = (Get-Item $f).Length
	Write-Dm32Log $log ("{0}  {1,9} bytes  SHA-256 {2}" -f $f, $len, (Get-Dm32Sha256 $f))
}
$okSize = (Get-Item $prog).Length -eq $Dm32ProgmemSize -and (Get-Item $q128).Length -eq $Dm32DataFlashSize
Write-Dm32Log $log ($(if ($okSize) { 'Sizes as expected (1 MB, 16 MB).' } else { 'WRONG SIZE: do not use this read.' }))
Write-Dm32Log $log 'Switch the radio off, then on: it must start its own firmware as before.'
Write-Dm32Log $log "Log: $log"
exit [int](-not $okSize)
