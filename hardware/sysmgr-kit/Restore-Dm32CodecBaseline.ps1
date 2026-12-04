# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
<#
.SYNOPSIS
WRITES THE RADIO: rolls the System Manager upgrade back to the codec image installed before it
(rfoundry_dm32_rx-only-lab_codec.bin, the stable baseline). Also the way out of an interrupted upgrade.

.DESCRIPTION
Needs no new approval: it writes back the exact image the radio ran before the upgrade, whose own approval and checks
stand (install kit, CODEC_MANIFEST.txt). Refuses to start unless:
  - C:\dm32\fw\rfoundry_dm32_rx-only-lab_codec.bin has the SHA-256 baseline-codec-image-sha256 of SYSMGR_MANIFEST.txt
    (= codec-image-sha256 of CODEC_MANIFEST.txt), and expected_codec_progmem.bin is there for the check after it;
  - PREP-SYSMGR.txt passed (it rehearsed this rollback, plain and interrupted);
  - the person types ROLLBACK and the first 8 characters of that image's SHA-256.
Then runs, and nothing else:
  dm32-stubtool.py --upstream C:\dm32\RadioFoundry PORT --board dm32 --slow-cable --baud off
      --write-app C:\dm32\fw\rfoundry_dm32_rx-only-lab_codec.bin --keep-from 0xE8000
Only application sectors are rewritten; the codec slot is the same bytes. A radio whose slot differs is refused before
any write: for that radio the codec kit's Restore-Dm32RxOnly.ps1 or Restore-Dm32Stock.ps1 apply (README.md).
After it: radio OFF, Test-Dm32SysmgrProgmem.ps1 -Against codec (= the state before the upgrade, byte for byte).

.EXAMPLE
.\Restore-Dm32CodecBaseline.ps1 -Port COM4
#>
param(
	[Parameter(Mandatory)][ValidatePattern('^COM\d+$')][string]$Port,
	[string]$Root = 'C:\dm32'
)
. "$PSScriptRoot\Dm32Sysmgr.ps1"
$p = Get-Dm32SysmgrPaths $Root
$log = New-Dm32Log 'rollback-codec' $Root

$why = @()
$rb = (Get-Dm32SysmgrManifest $p 'baseline-codec-image-sha256').ToUpper()
if ($rb -ne (Get-Dm32CodecManifest $p.CodecManifest 'codec-image-sha256').ToUpper()) {
	$why += 'SYSMGR_MANIFEST.txt and CODEC_MANIFEST.txt name different codec images'
}
if (-not (Test-Path $p.CodecImage) -or (Get-Dm32Sha256 $p.CodecImage) -ne $rb) {
	$why += "$($p.CodecImage) is missing or not the installed codec image $rb"
}
if (-not (Get-Dm32SysmgrPrepSha $p)) { $why += 'PREP-SYSMGR.txt is missing or failed: run Test-Dm32SysmgrReady.ps1' }
foreach ($f in @($p.ExpectedCodec, $p.StubTool, $p.StubWrap)) {
	if (-not (Test-Path $f)) { $why += "missing ${f}" }
}
if ($why.Count -gt 0) {
	foreach ($w in $why) { Write-Dm32Log $log "[REFUSED] $w" }
	Write-Dm32Log $log 'Nothing was sent to the radio.'
	exit 1
}

$sha8 = $rb.Substring(0, 8)
Confirm-Dm32 @"
ROLL BACK the DM-32UV on $Port to the installed codec image (SHA-256 $rb).
This WRITES the radio's program flash, application sectors only; the codec slot, the bootloader and the data flash
are not written. At the lab site, RF monitor running, radio OFF, cable in, battery charged.
When the tool says so, switch the radio ON, then do not touch it, the cable or the battery until the tool ends.
"@ "ROLLBACK $sha8"

$outcome = Invoke-Dm32Write $log (Get-Dm32SysmgrRollbackArgs $p $Port)
if ($outcome -eq 'not-written') {
	Write-Dm32Log $log '[STOPPED BEFORE WRITING]'
	Write-Dm32Log $log $Dm32NotWrittenText
	exit 2
}
if ($outcome -ne 'ok') {
	Write-Dm32Log $log '[WRITE INTERRUPTED]'
	Write-Dm32Log $log $Dm32WriteFailedText
	Write-Dm32Log $log $Dm32SysmgrInterruptedText
	exit 3
}
Write-Dm32Log $log ''
Write-Dm32Log $log 'Written and verified by CRC. Now:'
Write-Dm32Log $log '  1. Switch the radio OFF with the knob (no soft reset). Leave it off.'
Write-Dm32Log $log "  2. .\Test-Dm32SysmgrProgmem.ps1 -Port $Port -Against codec   (reads only: must say identical)"
Write-Dm32Log $log "Log: $log"
exit 0
