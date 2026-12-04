# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
<#
.SYNOPSIS
Prepares, on this PC only, the Phase 10 update image with the codec slot the radio runs now:
C:\dm32\fw\rfoundry_dm32_rx-only-sysmgr-p10_codec.bin, expected_p10_progmem.bin and PREP-SYSMGR-P10.txt.
Offline: no radio, nothing written to one. No stock file is read.

.DESCRIPTION
Refuses to start unless:
  - C:\dm32\fw\rfoundry_dm32_rx-only-sysmgr-p10.bin has the SHA-256 and size of SYSMGR_UPDATE_MANIFEST.txt (the Git
    copy in C:\dm32\DM32-Trunking, never a copy from a zip);
  - the installed image C:\dm32\fw\rfoundry_dm32_rx-only-sysmgr_codec.bin has baseline-merged-sha256 (af98e843...);
  - expected_sysmgr_progmem.bin (the radio now) and app_from_dump.bin (stock) are there, and the backup
    C:\dm32\backup\read1\progmem.bin.
Then runs tools\dm32-sysmgr-update-prep.py, which derives the update image from the Phase 10 application and the
installed image's codec slot (the existing slot, byte for byte), checks it with dm32-codec-check, checks that only the
110 application sectors 0xC000..0x7A000 can change, and rehearses on upstream's emulated radio: the update, the
update interrupted and resumed, interrupted and rolled back, the refusals, the rollback to af98e843, the rollback
interrupted and resumed, the return to stock, the older fallback, update-rollback-update. Nothing is written when a
check fails; an existing different file is never overwritten.

.EXAMPLE
.\New-Dm32P10Image.ps1
#>
param(
	[string]$Root = 'C:\dm32'
)
. "$PSScriptRoot\Dm32SysmgrUpdate.ps1"
$p = Get-Dm32UpdatePaths $Root
$log = New-Dm32Log 'p10-prepare' $Root

$why = @()
$progmem = Join-Path $p.Backup 'read1\progmem.bin'
foreach ($f in @($p.UpdatePrep, $p.UpdateManifest, $p.P10Image, $p.SysmgrCodecImage, $p.ExpectedSysmgr, $p.AppFromDump, $progmem)) {
	if (-not (Test-Path $f)) { $why += "missing $f" }
}
if ($why.Count -eq 0) {
	$want = (Get-Dm32UpdateManifest $p 'image-sha256').ToUpper()
	$have = Get-Dm32Sha256 $p.P10Image
	if ($have -ne $want) { $why += "$($p.P10Image) SHA-256 $have is not the image SYSMGR_UPDATE_MANIFEST.txt names ($want)" }
	$size = [int](Get-Dm32UpdateManifest $p 'image-size')
	if ((Get-Item $p.P10Image).Length -ne $size) { $why += "$($p.P10Image) is not $size bytes" }
	$rb = (Get-Dm32UpdateManifest $p 'baseline-merged-sha256').ToUpper()
	$haveRb = Get-Dm32Sha256 $p.SysmgrCodecImage
	if ($haveRb -ne $rb) { $why += "$($p.SysmgrCodecImage) SHA-256 $haveRb is not the installed Phase 9 image $rb (the rollback target)" }
}
if ($why.Count -gt 0) {
	foreach ($w in $why) { Write-Dm32Log $log "[REFUSED] $w" }
	Write-Dm32Log $log 'Nothing was made. The radio was not touched.'
	Write-Dm32Log $log "Log: $log"
	exit 1
}

$a = @($p.UpdatePrep, '--upstream', $p.Upstream, '--progmem', $progmem, '--fw', $p.Fw, '--image', $p.P10Image, '--out', $p.Fw,
	'--update-manifest', $p.UpdateManifest, '--sysmgr-manifest', $p.SysmgrManifest, '--codec-manifest', $p.CodecManifest)
$rc = Invoke-Dm32Py $log $a
$sha = Get-Dm32P10PrepSha $p
Write-Dm32Log $log ''
if ($rc -ne 0 -or -not $sha -or -not (Test-Path $p.P10CodecImage) -or (Get-Dm32Sha256 $p.P10CodecImage) -ne $sha) {
	Write-Dm32Log $log "NOT MADE: dm32-sysmgr-update-prep.py exit $rc (see the [FAIL] lines above). The radio was not touched."
	Write-Dm32Log $log "Log: $log"
	exit 1
}
Write-Dm32Log $log "[OK] $($p.P10CodecImage)"
Write-Dm32Log $log "     SHA-256 $sha (this PC only: never commit, upload or share this file; it holds the codec)"
Write-Dm32Log $log "     update-sectors: $(Get-Dm32P10PrepSectors $p) of 110 at most"
Write-Dm32Log $log 'Next: Export-Dm32Profiles.ps1, then New-Dm32ApprovalFile.ps1 with your evidence, then Test-Dm32P10Ready.ps1.'
Write-Dm32Log $log "Log: $log"
exit 0
