# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
<#
.SYNOPSIS
WRITES THE RADIO: upgrades the installed codec image to the RX-only System Manager image with the same NRF-049 codec
(research/28). Only with the upgrade approval, at the authorised site, RF monitor running.

.DESCRIPTION
Refuses to start unless:
  - rfoundry_dm32_rx-only-sysmgr.bin has the SHA-256 of SYSMGR_MANIFEST.txt (the Git copy);
  - PREP-SYSMGR.txt from Test-Dm32SysmgrReady.ps1 passed and names the merged image
    rfoundry_dm32_rx-only-sysmgr_codec.bin as it is now;
  - the way back is ready: the installed codec image (rollback, SHA-256 baseline-codec-image-sha256), its expected
    program flash, app_from_dump.bin (stock) and expected_sysmgr_progmem.bin;
  - C:\dm32\logs\FLASH-APPROVAL-SYSMGR.txt is complete, names the merged image, at most 14 days old;
  - the person types WRITE and the first 8 characters of the merged image's SHA-256.
Then runs, and nothing else:
  dm32-stubtool.py --upstream C:\dm32\RadioFoundry PORT --board dm32 --slow-cable --baud off
      --write-app C:\dm32\fw\rfoundry_dm32_rx-only-sysmgr_codec.bin --keep-from 0xE8000
Upstream's write_image rewrites only the 4 KB sectors whose CRC differs. Over the installed codec image those are
application sectors only (0xC000..0x79000); the codec slot 0xE8000..0x100000 is the same bytes and is skipped.
--keep-from refuses, before any write, if any sector at or above 0xE8000 would change (the radio does not hold the
codec slot of this merge). The bootloader 0x0000..0xBFFF and the data flash (calibration, settings, channels) are
never written. If power is lost mid-way the application area is mixed: radio OFF, run this script again, or roll back
with Restore-Dm32CodecBaseline.ps1.
After it: radio OFF with the knob, Test-Dm32SysmgrProgmem.ps1 -Against sysmgr, then the post-install tests.

.EXAMPLE
.\Install-Dm32SysmgrImage.ps1 -Port COM4
#>
param(
	[Parameter(Mandatory)][ValidatePattern('^COM\d+$')][string]$Port,
	[string]$Root = 'C:\dm32'
)
. "$PSScriptRoot\Dm32Sysmgr.ps1"
$p = Get-Dm32SysmgrPaths $Root
$log = New-Dm32Log 'install-sysmgr' $Root

$why = @()
$want = (Get-Dm32SysmgrManifest $p 'image-sha256').ToUpper()
if (-not (Test-Path $p.SysmgrImage) -or (Get-Dm32Sha256 $p.SysmgrImage) -ne $want) {
	$why += "$($p.SysmgrImage) is missing or not the image SYSMGR_MANIFEST.txt names"
}
$sha = Get-Dm32SysmgrPrepSha $p
if (-not $sha) {
	$why += 'PREP-SYSMGR.txt is missing or failed: run Test-Dm32SysmgrReady.ps1'
} elseif (-not (Test-Path $p.SysmgrCodecImage) -or (Get-Dm32Sha256 $p.SysmgrCodecImage) -ne $sha) {
	$why += 'the merged image is missing or is not the one PREP-SYSMGR.txt checked: run Test-Dm32SysmgrReady.ps1 again'
}
if (-not (Select-String -Quiet -SimpleMatch ('sysmgr-image-sha256: ' + $want.ToLower()) $p.PrepSysmgr -ErrorAction SilentlyContinue)) {
	$why += 'PREP-SYSMGR.txt is for another System Manager image'
}
foreach ($f in @($p.CodecImage, $p.ExpectedCodec, $p.AppFromDump, $p.ExpectedSysmgr, $p.StubTool, $p.StubWrap)) {
	if (-not (Test-Path $f)) { $why += "missing ${f} (the way back must be ready before the way in)" }
}
$rb = (Get-Dm32SysmgrManifest $p 'baseline-codec-image-sha256').ToUpper()
if ((Test-Path $p.CodecImage) -and (Get-Dm32Sha256 $p.CodecImage) -ne $rb) {
	$why += "$($p.CodecImage) is not the installed codec image $rb (the rollback target)"
}
if ($sha) {
	$appr = Test-Dm32SysmgrApproval $p $sha
	if ($appr) { $why += "upgrade approval $($p.SysmgrApproval): $appr" }
}
if ($why.Count -gt 0) {
	foreach ($w in $why) { Write-Dm32Log $log "[REFUSED] $w" }
	Write-Dm32Log $log 'Nothing was sent to the radio.'
	exit 1
}

$sha8 = $sha.Substring(0, 8)
Confirm-Dm32 @"
UPGRADE the DM-32UV on $Port to the RX-only System Manager image with the NRF-049 codec (SHA-256 $sha).
This WRITES the radio's program flash, application sectors 0xC000..0x79000 only; the codec slot, the bootloader and
the data flash (calibration, settings, channels) are not written.
Before you go on:
  - at the authorised lab site; the RF monitor is running on the radio's frequencies; antenna or dummy load on;
  - battery charged; radio OFF; cable in; nobody presses PTT;
  - the stop rules of README.md are at hand; Restore-Dm32CodecBaseline.ps1 is the way back.
When the tool says so, switch the radio ON, then do not touch it, the cable or the battery until the tool ends.
"@ "WRITE $sha8"

$outcome = Invoke-Dm32Write $log (Get-Dm32SysmgrUpgradeArgs $p $Port)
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
Write-Dm32Log $log "  2. .\Test-Dm32SysmgrProgmem.ps1 -Port $Port -Against sysmgr   (reads only: must say identical)"
Write-Dm32Log $log '  3. Power on with the RF monitor running; ..\windows-kit\Test-Dm32CodecRuntime.ps1 -Expect codec, then Record-Dm32RfTest.ps1 again.'
Write-Dm32Log $log "Log: $log"
exit 0
