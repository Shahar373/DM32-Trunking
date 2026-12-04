# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
<#
.SYNOPSIS
Prepares, on this PC only, the Phase 10.3 update image with the codec slot the radio runs now:
C:\dm32\fw\rfoundry_dm32_rx-only-sysmgr-p103_codec.bin, expected_p103_progmem.bin and PREP-SYSMGR-P103.txt.
Offline: no radio, nothing written to one. No stock file is read.

.DESCRIPTION
Refuses to start unless:
  - C:\dm32\fw\rfoundry_dm32_rx-only-sysmgr-p103.bin has the SHA-256 and size of SYSMGR_P103_MANIFEST.txt (the Git
    copy in C:\dm32\DM32-Trunking, never a copy from a zip);
  - the installed Phase 10 image C:\dm32\fw\rfoundry_dm32_rx-only-sysmgr-p10_codec.bin has baseline-merged-sha256
    (4bbc68e9...) and expected_p10_progmem.bin (the radio now) has baseline-progmem-sha256 (080eaf79...);
  - the Phase 9 image rfoundry_dm32_rx-only-sysmgr_codec.bin (af98e843..., the secondary recovery),
    expected_sysmgr_progmem.bin, app_from_dump.bin (stock) and the backup C:\dm32\backup\read1\progmem.bin are there.
Then runs tools\dm32-sysmgr-p103-prep.py: derives the update image from the Phase 10.3 application and the installed
codec slot, checks it with dm32-codec-check, computes the update window from the three applications (0x7B000, 111
sectors) and the sectors that change, and rehearses on upstream's emulated radio: the update, interrupted and resumed,
interrupted and rolled back, the refusals, the rollback to Phase 10, interrupted and resumed, the return to stock, the
older fallback, update-rollback-update, the recovery to Phase 9, interrupted and resumed, and from every mixed state.
Nothing is written when a check fails; an existing different file is never overwritten.

.EXAMPLE
.\New-Dm32P103Image.ps1
#>
param(
	[string]$Root = 'C:\dm32'
)
. "$PSScriptRoot\Dm32SysmgrP103.ps1"
$p = Get-Dm32P103Paths $Root
$log = New-Dm32Log 'p103-prepare' $Root

$why = @()
$progmem = Join-Path $p.Backup 'read1\progmem.bin'
foreach ($f in @($p.P103Prep, $p.P103Manifest, $p.P103Image, $p.P10CodecImage, $p.ExpectedP10, $p.SysmgrCodecImage, $p.ExpectedSysmgr,
		$p.AppFromDump, $progmem)) {
	if (-not (Test-Path $f)) { $why += "missing $f" }
}
if ($why.Count -eq 0) {
	$want = (Get-Dm32P103Manifest $p 'image-sha256').ToUpper()
	$have = Get-Dm32Sha256 $p.P103Image
	if ($have -ne $want) { $why += "$($p.P103Image) SHA-256 $have is not the image SYSMGR_P103_MANIFEST.txt names ($want)" }
	$size = [int](Get-Dm32P103Manifest $p 'image-size')
	if ((Get-Item $p.P103Image).Length -ne $size) { $why += "$($p.P103Image) is not $size bytes" }
	$rb = (Get-Dm32P103Manifest $p 'baseline-merged-sha256').ToUpper()
	$haveRb = Get-Dm32Sha256 $p.P10CodecImage
	if ($haveRb -ne $rb) { $why += "$($p.P10CodecImage) SHA-256 $haveRb is not the installed Phase 10 image $rb (the primary rollback)" }
	$pm = (Get-Dm32P103Manifest $p 'baseline-progmem-sha256').ToUpper()
	$havePm = Get-Dm32Sha256 $p.ExpectedP10
	if ($havePm -ne $pm) { $why += "$($p.ExpectedP10) SHA-256 $havePm is not the verified Phase 10 program flash $pm (the radio now)" }
	$sec = (Get-Dm32P103Manifest $p 'secondary-merged-sha256').ToUpper()
	$haveSec = Get-Dm32Sha256 $p.SysmgrCodecImage
	if ($haveSec -ne $sec) { $why += "$($p.SysmgrCodecImage) SHA-256 $haveSec is not the Phase 9 image $sec (the secondary recovery)" }
}
if ($why.Count -gt 0) {
	foreach ($w in $why) { Write-Dm32Log $log "[REFUSED] $w" }
	Write-Dm32Log $log 'Nothing was made. The radio was not touched.'
	Write-Dm32Log $log "Log: $log"
	exit 1
}

$a = @($p.P103Prep, '--upstream', $p.Upstream, '--progmem', $progmem, '--fw', $p.Fw, '--image', $p.P103Image, '--out', $p.Fw,
	'--manifest', $p.P103Manifest, '--update-manifest', $p.UpdateManifest, '--sysmgr-manifest', $p.SysmgrManifest,
	'--codec-manifest', $p.CodecManifest)
$rc = Invoke-Dm32Py $log $a
$sha = Get-Dm32P103PrepSha $p
Write-Dm32Log $log ''
if ($rc -ne 0 -or -not $sha -or -not (Test-Path $p.P103CodecImage) -or (Get-Dm32Sha256 $p.P103CodecImage) -ne $sha) {
	Write-Dm32Log $log "NOT MADE: dm32-sysmgr-p103-prep.py exit $rc (see the [FAIL] lines above). The radio was not touched."
	Write-Dm32Log $log "Log: $log"
	exit 1
}
Write-Dm32Log $log "[OK] $($p.P103CodecImage)"
Write-Dm32Log $log "     SHA-256 $sha (this PC only: never commit, upload or share this file; it holds the codec)"
Write-Dm32Log $log "     update-sectors: $(Get-Dm32P103PrepSectors $p) of $Dm32P103SectorsMax at most"
Write-Dm32Log $log 'Next: ..\sysmgr-update-kit\Export-Dm32Profiles.ps1, then New-Dm32P103ApprovalFile.ps1 with your evidence, then Test-Dm32P103Ready.ps1.'
Write-Dm32Log $log "Log: $log"
exit 0
