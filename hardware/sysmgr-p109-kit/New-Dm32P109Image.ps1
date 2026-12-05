# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
<#
.SYNOPSIS
PROPOSED kit, offline only. Prepares, on this PC, the Phase 10.9 update image of profile A or B with the codec slot
the radio runs now: C:\dm32\fw\rfoundry_dm32_rx-only-sysmgr-p109<a|b>_codec.bin, expected_p109<a|b>_progmem.bin and
PREP-SYSMGR-P109<A|B>.txt. No radio; nothing is written to one. No stock file is read.

.DESCRIPTION
Refuses to start unless:
  - C:\dm32\fw\rfoundry_dm32_rx-only-sysmgr-p109<a|b>.bin has the profile's SHA-256 and size of SYSMGR_P109_MANIFEST.txt
    (the Git copy in C:\dm32\DM32-Trunking, never a copy from a zip);
  - the installed Phase 10.3 image C:\dm32\fw\rfoundry_dm32_rx-only-sysmgr-p103_codec.bin has baseline-merged-sha256
    and expected_p103_progmem.bin (the radio now) has baseline-progmem-sha256;
  - the Phase 10 image rfoundry_dm32_rx-only-sysmgr-p10_codec.bin (the secondary recovery), expected_p10_progmem.bin,
    app_from_dump.bin (stock) and the backup C:\dm32\backup\read1\progmem.bin are there.
Then runs tools\dm32-sysmgr-p109-prep.py --profile A|B: derives the update image, checks it with dm32-codec-check,
checks the 111-sector window (--keep-from 0x7B000, not widened against Phase 10.3) and rehearses on upstream's
emulated radio: the update, interrupted and resumed, the refusals, the rollback to Phase 10.3, the recovery to Phase 10
and the return to stock. Nothing is written when a check fails.

.EXAMPLE
.\New-Dm32P109Image.ps1 -Profile A
#>
param(
	[Parameter(Mandatory)][ValidateSet('A', 'B')][Alias('Profile')][string]$Kp,
	[string]$Root = 'C:\dm32'
)
. "$PSScriptRoot\Dm32SysmgrP109.ps1"
$p = Get-Dm32P109Paths $Root $Kp
$log = New-Dm32Log "p109$($p.Profile.ToLower())-prepare" $Root
Write-Dm32Log $log 'PROPOSED kit (research/29i): this preparation is offline; no script of this kit writes a radio while SYSMGR_P109_MANIFEST.txt says PROPOSED.'

$why = @()
$progmem = Join-Path $p.Backup 'read1\progmem.bin'
foreach ($f in @($p.P109Prep, $p.P109Manifest, $p.P109Image, $p.P103CodecImage, $p.ExpectedP103, $p.P10CodecImage, $p.ExpectedP10,
		$p.AppFromDump, $progmem)) {
	if (-not (Test-Path $f)) { $why += "missing $f" }
}
if ($why.Count -eq 0) {
	$want = (Get-Dm32P109Manifest $p 'image-sha256').ToUpper()
	$have = Get-Dm32Sha256 $p.P109Image
	if ($have -ne $want) { $why += "$($p.P109Image) SHA-256 $have is not the profile $($p.Profile) image SYSMGR_P109_MANIFEST.txt names ($want)" }
	$size = [int](Get-Dm32P109Manifest $p 'image-size')
	if ((Get-Item $p.P109Image).Length -ne $size) { $why += "$($p.P109Image) is not $size bytes" }
	$rb = (Get-Dm32P109Manifest $p 'baseline-merged-sha256').ToUpper()
	$haveRb = Get-Dm32Sha256 $p.P103CodecImage
	if ($haveRb -ne $rb) { $why += "$($p.P103CodecImage) SHA-256 $haveRb is not the installed Phase 10.3 image $rb (the primary rollback)" }
	$pm = (Get-Dm32P109Manifest $p 'baseline-progmem-sha256').ToUpper()
	$havePm = Get-Dm32Sha256 $p.ExpectedP103
	if ($havePm -ne $pm) { $why += "$($p.ExpectedP103) SHA-256 $havePm is not the verified Phase 10.3 program flash $pm (the radio now)" }
	$sec = (Get-Dm32P109Manifest $p 'secondary-merged-sha256').ToUpper()
	$haveSec = Get-Dm32Sha256 $p.P10CodecImage
	if ($haveSec -ne $sec) { $why += "$($p.P10CodecImage) SHA-256 $haveSec is not the Phase 10 image $sec (the secondary recovery)" }
}
if ($why.Count -gt 0) {
	foreach ($w in $why) { Write-Dm32Log $log "[REFUSED] $w" }
	Write-Dm32Log $log 'Nothing was made. The radio was not touched.'
	Write-Dm32Log $log "Log: $log"
	exit 1
}

$a = @($p.P109Prep, '--profile', $p.Profile, '--upstream', $p.Upstream, '--progmem', $progmem, '--fw', $p.Fw, '--image', $p.P109Image,
	'--out', $p.Fw, '--manifest', $p.P109Manifest, '--p103-manifest', $p.P103Manifest, '--update-manifest', $p.UpdateManifest,
	'--codec-manifest', $p.CodecManifest)
$rc = Invoke-Dm32Py $log $a
$sha = Get-Dm32P109PrepSha $p
Write-Dm32Log $log ''
if ($rc -ne 0 -or -not $sha -or -not (Test-Path $p.P109CodecImage) -or (Get-Dm32Sha256 $p.P109CodecImage) -ne $sha) {
	Write-Dm32Log $log "NOT MADE: dm32-sysmgr-p109-prep.py exit $rc (see the [FAIL] lines above). The radio was not touched."
	Write-Dm32Log $log "Log: $log"
	exit 1
}
Write-Dm32Log $log "[OK] $($p.P109CodecImage)"
Write-Dm32Log $log "     SHA-256 $sha (this PC only: never commit, upload or share this file; it holds the codec)"
Write-Dm32Log $log "     update-sectors: $(Get-Dm32P109PrepSectors $p) of $Dm32P109SectorsMax at most"
Write-Dm32Log $log 'PROPOSED: prepared for review only. Test-Dm32P109Ready.ps1 lists what an approval would still need.'
Write-Dm32Log $log "Log: $log"
exit 0
