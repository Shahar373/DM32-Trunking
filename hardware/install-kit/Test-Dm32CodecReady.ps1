# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
<#
.SYNOPSIS
Checks, without the radio, that everything for the codec install (research/23), the RX-only recovery and the way back
to stock is in place. Writes nothing to the radio; prepares C:\dm32\fw\expected_codec_progmem.bin,
rx-only-recovery.bin, expected_recovery_progmem.bin and PREP-CODEC.txt.

.DESCRIPTION
In order, each a PASS or a FAIL:
  1. the lab kit's tool check (Test-Dm32Tools.ps1);
  2. the lab install's prep is in place (PREP.txt passed, expected_progmem.bin, app_from_dump.bin): the codec route
     starts from the installed lab image and keeps its way back to stock;
  3. the codec image C:\dm32\fw\rfoundry_dm32_rx-only-lab_codec.bin has the SHA-256 of CODEC_MANIFEST.txt (the Git copy);
  4. tools\dm32-codec-prep.py: the merged image only adds the codec slot (codec map hashes), the whole expected program
     flash after the codec install and after the RX-only recovery (bootloader included), and the rehearsals on
     upstream's emulated radio: install, interrupted install and resume, refusal over stock, RX-only recovery, return
     to stock, install again;
  5. the codec flash approval C:\dm32\logs\FLASH-APPROVAL-CODEC.txt (README.md, "Codec approval file") names this image,
     with an all-PASS external RF measurement and the run-time baseline.
READY only when all pass. A NOT READY never changes anything.

.EXAMPLE
.\Test-Dm32CodecReady.ps1
#>
param(
	[string]$Root = 'C:\dm32'
)
. "$PSScriptRoot\Dm32Install.ps1"
$p = Get-Dm32InstallPaths $Root
$log = New-Dm32Log 'codec-ready' $Root
$bad = 0
function Step([bool]$ok, [string]$what) {
	$tag = if ($ok) { 'PASS' } else { 'FAIL'; $script:bad++ }
	Write-Dm32Log $log "[$tag] $what"
}

& "$PSScriptRoot\..\windows-kit\Test-Dm32Tools.ps1" -Root $Root | Out-Null
Step ($LASTEXITCODE -eq 0) 'Test-Dm32Tools.ps1 (see its own log)'

$labPrep = (Test-Path $p.Prep) -and (Select-String -Quiet -SimpleMatch 'RESULT: all checks passed' $p.Prep)
Step ($labPrep -and (Test-Path $p.Expected) -and (Test-Path $p.AppFromDump)) `
	'the lab install prep is in place (PREP.txt, expected_progmem.bin, app_from_dump.bin)'

$want = (Get-Dm32CodecManifest $p.CodecManifest 'codec-image-sha256').ToUpper()
$have = if (Test-Path $p.CodecImage) { Get-Dm32Sha256 $p.CodecImage } else { '' }
Step ($have -eq $want) "codec image $($p.CodecImage) SHA-256 $have equals CODEC_MANIFEST.txt $want"

$prepArgs = @($p.CodecPrep, '--upstream', $p.Upstream, '--progmem', (Join-Path $p.Backup 'read1\progmem.bin'),
	'--fw', $p.Fw, '--image', $p.Image, '--codec-image', $p.CodecImage, '--out', $p.Fw)
Step ((Invoke-Dm32Py $log $prepArgs) -eq 0) 'dm32-codec-prep.py: image checked, expected flash written, install/recovery/restore rehearsed offline'

$appr = Test-Dm32CodecApproval $p $want
Step ($appr -eq '') "codec flash approval $($p.CodecApproval)$(if ($appr) { ': ' + $appr })"

Write-Dm32Log $log ''
if ($bad -eq 0) {
	Write-Dm32Log $log 'READY. The codec install is Install-Dm32CodecImage.ps1, at the lab site, RF monitor running (README.md).'
} else {
	Write-Dm32Log $log "NOT READY: $bad check(s) failed. Nothing was changed."
}
Write-Dm32Log $log "Log: $log"
exit [int]($bad -ne 0)
