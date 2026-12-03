# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
<#
.SYNOPSIS
WRITES THE RADIO: adds the owner's NRF-049 codec to the installed lab RX-only image (research/23). Only with the codec
flash approval, at the authorised site, RF monitor running.

.DESCRIPTION
Refuses to start unless:
  - C:\dm32\fw\rfoundry_dm32_rx-only-lab_codec.bin has the SHA-256 of CODEC_MANIFEST.txt (the Git copy);
  - PREP-CODEC.txt from Test-Dm32CodecReady.ps1 passed for that image, and the way back is ready: rx-only-recovery.bin
    (RX-only, no codec), app_from_dump.bin (stock), their expected program-flash files;
  - C:\dm32\logs\FLASH-APPROVAL-CODEC.txt is complete, names this image, is at most 14 days old, and names an all-PASS
    external RF measurement and the run-time baseline taken BEFORE the codec;
  - the person types WRITE and the first 8 characters of the codec image's SHA-256.
Then runs, and nothing else:
  dm32-stubtool.py --upstream C:\dm32\RadioFoundry PORT --board dm32 --slow-cable --baud off
      --write-app C:\dm32\fw\rfoundry_dm32_rx-only-lab_codec.bin --keep-below 0x77000
Upstream's write_image compares every 4 KB sector of 0xC000..0x100000 by CRC and rewrites only those that differ. Over
the installed lab image those are 0x77000..0x100000 only (the stock leftovers become 0xFF, then the codec slot at
0xE8000); --keep-below refuses, before any write, if any sector below 0x77000 would change (the radio does not hold
the lab image). The bootloader 0x0000..0xBFFF and the data flash are never written. If power is lost mid-way the
application stays the RX-only image and the incomplete slot fails its CRC: the radio starts without a codec; run the
script again.
After it: radio OFF with the knob, then Test-Dm32Progmem.ps1 -Against codec, then the post-install tests
(..\windows-kit\Test-Dm32CodecRuntime.ps1, Record-Dm32RfTest.ps1).

.EXAMPLE
.\Install-Dm32CodecImage.ps1 -Port COM4
#>
param(
	[Parameter(Mandatory)][ValidatePattern('^COM\d+$')][string]$Port,
	[string]$Root = 'C:\dm32'
)
. "$PSScriptRoot\Dm32Install.ps1"
$p = Get-Dm32InstallPaths $Root
$log = New-Dm32Log 'install-codec' $Root

$want = (Get-Dm32CodecManifest $p.CodecManifest 'codec-image-sha256').ToUpper()
$why = @()
if (-not (Test-Path $p.CodecImage)) { $why += "no codec image at $($p.CodecImage)" }
elseif ((Get-Dm32Sha256 $p.CodecImage) -ne $want) { $why += 'the codec image is not the one CODEC_MANIFEST.txt names' }
if (-not (Test-Path $p.PrepCodec) -or -not (Select-String -Quiet -SimpleMatch 'RESULT: codec install ready (offline)' $p.PrepCodec) -or
	-not (Select-String -Quiet -SimpleMatch ('codec-image-sha256: ' + $want.ToLower()) $p.PrepCodec)) {
	$why += 'PREP-CODEC.txt is missing, failed or is for another image: run Test-Dm32CodecReady.ps1'
}
foreach ($f in @($p.Recovery, $p.ExpectedRecovery, $p.ExpectedCodec, $p.AppFromDump, $p.StubTool, $p.StubWrap)) {
	if (-not (Test-Path $f)) { $why += "missing ${f} (the way back must be ready before the way in)" }
}
if ((Test-Path $p.Recovery) -and (Get-Dm32Sha256 $p.Recovery) -ne (Get-Dm32CodecManifest $p.CodecManifest 'recovery-sha256').ToUpper()) {
	$why += 'rx-only-recovery.bin is not the one CODEC_MANIFEST.txt names'
}
$appr = Test-Dm32CodecApproval $p $want
if ($appr) { $why += "codec flash approval $($p.CodecApproval): $appr" }
if ($why.Count -gt 0) {
	foreach ($w in $why) { Write-Dm32Log $log "[REFUSED] $w" }
	Write-Dm32Log $log 'Nothing was sent to the radio.'
	exit 1
}

$sha8 = $want.Substring(0, 8)
Confirm-Dm32 @"
INSTALL the NRF-049 codec (codec image SHA-256 $want) on the DM-32UV on $Port.
This WRITES the radio's program flash, 0x77000..0x100000 only; the RX-only application stays as installed.
Before you go on:
  - at the authorised lab site; the RF monitor is running on the radio's frequencies; antenna or dummy load on;
  - battery charged; radio OFF; cable in; nobody presses PTT;
  - the stop rules of README.md are at hand.
When the tool says so, switch the radio ON, then do not touch it, the cable or the battery until the tool ends.
"@ "WRITE $sha8"

$outcome = Invoke-Dm32Write $log (Get-Dm32CodecInstallArgs $p $Port)
if ($outcome -eq 'not-written') {
	Write-Dm32Log $log '[STOPPED BEFORE WRITING]'
	Write-Dm32Log $log $Dm32NotWrittenText
	exit 2
}
if ($outcome -ne 'ok') {
	Write-Dm32Log $log '[WRITE INTERRUPTED]'
	Write-Dm32Log $log $Dm32WriteFailedText
	Write-Dm32Log $log 'Codec route: the application sectors were not part of this write; the radio starts the RX-only image without a codec.'
	exit 3
}
Write-Dm32Log $log ''
Write-Dm32Log $log 'Written and verified by CRC. Now:'
Write-Dm32Log $log '  1. Switch the radio OFF with the knob (no soft reset). Leave it off.'
Write-Dm32Log $log "  2. .\Test-Dm32Progmem.ps1 -Port $Port -Against codec   (reads only: must say identical)"
Write-Dm32Log $log '  3. Power on with the RF monitor running; ..\windows-kit\Test-Dm32CodecRuntime.ps1, then Record-Dm32RfTest.ps1 again.'
Write-Dm32Log $log "Log: $log"
exit 0
