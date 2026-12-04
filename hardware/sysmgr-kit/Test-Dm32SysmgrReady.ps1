# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
<#
.SYNOPSIS
Checks, without the radio, that everything for the System Manager upgrade (research/28), its rollback to the installed
codec image and the way back to stock is in place. Writes nothing to the radio; prepares
C:\dm32\fw\expected_sysmgr_progmem.bin and PREP-SYSMGR.txt.

.DESCRIPTION
In order, each a PASS or a FAIL:
  1. the lab kit's tool check (Test-Dm32Tools.ps1);
  2. the codec install's prep is in place (PREP-CODEC.txt passed; expected_codec_progmem.bin, app_from_dump.bin): the
     upgrade starts from the codec image the radio runs now, and rolls back to it;
  3. rfoundry_dm32_rx-only-sysmgr.bin has the SHA-256 of SYSMGR_MANIFEST.txt (the Git copy); the installed codec image
     rfoundry_dm32_rx-only-lab_codec.bin is the rollback target it names; the merged image exists
     (New-Dm32SysmgrCodecImage.ps1);
  4. tools\dm32-sysmgr-prep.py: the merged image is the System Manager image + 0xFF + the codec slot of the installed
     image, byte for byte; the application ends below the slot; the whole expected program flash after the upgrade;
     and the rehearsals on upstream's emulated radio with the real images: upgrade, interrupted upgrade and resume,
     interrupted upgrade and rollback, refusals (lab image without codec, RX-only recovery, stock), rollback,
     interrupted rollback, refusal of the codec kit's recovery, return to stock, upgrade after a rollback; bootloader
     and data flash (calibration page) unchanged in every one;
  5. the upgrade approval C:\dm32\logs\FLASH-APPROVAL-SYSMGR.txt (README.md, "Approval file") names the merged image.
READY only when all pass. A NOT READY never changes anything.

.EXAMPLE
.\Test-Dm32SysmgrReady.ps1
#>
param(
	[string]$Root = 'C:\dm32'
)
. "$PSScriptRoot\Dm32Sysmgr.ps1"
$p = Get-Dm32SysmgrPaths $Root
$log = New-Dm32Log 'sysmgr-ready' $Root
$bad = 0
function Step([bool]$ok, [string]$what) {
	$tag = if ($ok) { 'PASS' } else { 'FAIL'; $script:bad++ }
	Write-Dm32Log $log "[$tag] $what"
}

& "$PSScriptRoot\..\windows-kit\Test-Dm32Tools.ps1" -Root $Root | Out-Null
Step ($LASTEXITCODE -eq 0) 'Test-Dm32Tools.ps1 (see its own log)'

$codecPrep = (Test-Path $p.PrepCodec) -and (Select-String -Quiet -SimpleMatch 'RESULT: codec install ready (offline)' $p.PrepCodec)
Step ($codecPrep -and (Test-Path $p.ExpectedCodec) -and (Test-Path $p.AppFromDump)) `
	'the codec install prep is in place (PREP-CODEC.txt, expected_codec_progmem.bin, app_from_dump.bin)'

$want = (Get-Dm32SysmgrManifest $p 'image-sha256').ToUpper()
$have = if (Test-Path $p.SysmgrImage) { Get-Dm32Sha256 $p.SysmgrImage } else { '' }
Step ($have -eq $want) "System Manager image $($p.SysmgrImage) SHA-256 $have equals SYSMGR_MANIFEST.txt $want"
$rb = (Get-Dm32SysmgrManifest $p 'baseline-codec-image-sha256').ToUpper()
$haveRb = if (Test-Path $p.CodecImage) { Get-Dm32Sha256 $p.CodecImage } else { '' }
Step ($haveRb -eq $rb) "rollback image $($p.CodecImage) SHA-256 $haveRb equals the installed codec image $rb"
Step (Test-Path $p.SysmgrCodecImage) "merged image $($p.SysmgrCodecImage) exists (New-Dm32SysmgrCodecImage.ps1)"

$prepArgs = @($p.SysmgrPrep, '--upstream', $p.Upstream, '--progmem', (Join-Path $p.Backup 'read1\progmem.bin'),
	'--fw', $p.Fw, '--image', $p.SysmgrImage, '--merged', $p.SysmgrCodecImage, '--out', $p.Fw)
Step ((Invoke-Dm32Py $log $prepArgs) -eq 0) 'dm32-sysmgr-prep.py: slot identity, layout, expected flash, upgrade/rollback/restore rehearsed offline'

$sha = Get-Dm32SysmgrPrepSha $p
$haveM = if (Test-Path $p.SysmgrCodecImage) { Get-Dm32Sha256 $p.SysmgrCodecImage } else { '' }
Step ($sha -ne '' -and $sha -eq $haveM) "PREP-SYSMGR.txt names the merged image $haveM"

$appr = if ($sha) { Test-Dm32SysmgrApproval $p $sha } else { 'no merged image SHA-256 (PREP-SYSMGR.txt)' }
Step ($appr -eq '') "upgrade approval $($p.SysmgrApproval)$(if ($appr) { ': ' + $appr })"

Write-Dm32Log $log ''
if ($bad -eq 0) {
	Write-Dm32Log $log 'READY. The upgrade is Install-Dm32SysmgrImage.ps1, at the lab site, RF monitor running (README.md).'
} else {
	Write-Dm32Log $log "NOT READY: $bad check(s) failed. Nothing was changed."
}
Write-Dm32Log $log "Log: $log"
exit [int]($bad -ne 0)
