# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
<#
.SYNOPSIS
Makes, on this PC only, the System Manager image with the owner's NRF-049 AMBE+2 codec:
C:\dm32\fw\rfoundry_dm32_rx-only-sysmgr_codec.bin. Offline: no radio, nothing written to one.

.DESCRIPTION
The codec is proprietary code from the owner's own stock firmware file. It is never in Git, never in a zip, never sent
anywhere: this script merges it locally with upstream's tools\hrc7000_codec.py, as the codec install did (research/23).
Refuses to start unless:
  - C:\dm32\stock\DM32_NRF_049_20251017.bin has the NRF-049 SHA-256 (aff6b4dc...52dd);
  - C:\dm32\fw\rfoundry_dm32_rx-only-sysmgr.bin has the SHA-256 of SYSMGR_MANIFEST.txt (the Git copy);
  - the installed codec image C:\dm32\fw\rfoundry_dm32_rx-only-lab_codec.bin is the one CODEC_MANIFEST.txt names.
Then, in order:
  1. hrc7000_codec.py --stock <stock> --board dm32 --image <sysmgr image> -o <fw>\sysmgr-merge-1.bin, and again to
     sysmgr-merge-2.bin: the two must be byte-identical (the merge is deterministic);
  2. dm32-codec-check.py: the application part is the System Manager image of SYSMGR_MANIFEST.txt, 0xFF up to the
     slot, the slot well formed (DDRC v2, CRC, NRF-049 tag 49);
  3. the result is renamed to rfoundry_dm32_rx-only-sysmgr_codec.bin (an existing different file is not overwritten).
Its SHA-256 is printed; Test-Dm32SysmgrReady.ps1 then checks that its codec slot is byte-identical to the slot the
radio runs now, and the approval names this SHA-256.

.EXAMPLE
.\New-Dm32SysmgrCodecImage.ps1
#>
param(
	[string]$Root = 'C:\dm32'
)
. "$PSScriptRoot\Dm32Sysmgr.ps1"
$p = Get-Dm32SysmgrPaths $Root
$log = New-Dm32Log 'sysmgr-merge' $Root

$why = @()
foreach ($f in @($p.CodecTool, $p.CodecCheck, $p.StockFile, $p.SysmgrImage, $p.CodecImage)) {
	if (-not (Test-Path $f)) { $why += "missing $f" }
}
if ((Test-Path $p.StockFile) -and (Get-Dm32Sha256 $p.StockFile) -ne $Dm32StockNrf049Sha256) {
	$why += "$($p.StockFile) is not the NRF-049 stock file (SHA-256 $Dm32StockNrf049Sha256)"
}
$want = (Get-Dm32SysmgrManifest $p 'image-sha256').ToUpper()
if ((Test-Path $p.SysmgrImage) -and (Get-Dm32Sha256 $p.SysmgrImage) -ne $want) {
	$why += "$($p.SysmgrImage) is not the image SYSMGR_MANIFEST.txt names ($want)"
}
$rb = (Get-Dm32SysmgrManifest $p 'baseline-codec-image-sha256').ToUpper()
if ((Test-Path $p.CodecImage) -and (Get-Dm32Sha256 $p.CodecImage) -ne $rb) {
	$why += "$($p.CodecImage) is not the installed codec image $rb (the rollback target)"
}
if ($why.Count -gt 0) {
	foreach ($w in $why) { Write-Dm32Log $log "[REFUSED] $w" }
	Write-Dm32Log $log 'Nothing was made.'
	exit 1
}

$m1 = Join-Path $p.Fw 'sysmgr-merge-1.bin'
$m2 = Join-Path $p.Fw 'sysmgr-merge-2.bin'
Remove-Item -Force -ErrorAction SilentlyContinue $m1, $m2
$bad = 0
foreach ($m in @($m1, $m2)) {
	$rc = Invoke-Dm32Py $log @($p.CodecTool, '--stock', $p.StockFile, '--board', 'dm32', '--image', $p.SysmgrImage, '-o', $m)
	if ($rc -ne 0 -or -not (Test-Path $m)) { $bad++ }
}
if ($bad -eq 0 -and (Get-Dm32Sha256 $m1) -ne (Get-Dm32Sha256 $m2)) {
	Write-Dm32Log $log '[FAIL] the two merges differ'
	$bad++
}
if ($bad -eq 0) {
	$rc = Invoke-Dm32Py $log @($p.CodecCheck, '--merged', $m1, '--lab', $p.SysmgrImage, '--manifest', $p.SysmgrManifest,
		'--upstream', $p.Upstream)
	if ($rc -ne 0) { Write-Dm32Log $log '[FAIL] dm32-codec-check.py'; $bad++ }
}
if ($bad -eq 0) {
	$sha = Get-Dm32Sha256 $m1
	if (Test-Path $p.SysmgrCodecImage) {
		if ((Get-Dm32Sha256 $p.SysmgrCodecImage) -ne $sha) {
			Write-Dm32Log $log "[FAIL] $($p.SysmgrCodecImage) exists and differs: not overwritten (move it away and run again)"
			$bad++
		}
	} else {
		Move-Item $m1 $p.SysmgrCodecImage
	}
}
Remove-Item -Force -ErrorAction SilentlyContinue $m1, $m2
Write-Dm32Log $log ''
if ($bad -ne 0) {
	Write-Dm32Log $log "NOT MADE: $bad step(s) failed. The radio was not touched."
	exit 1
}
Write-Dm32Log $log "[OK] $($p.SysmgrCodecImage)"
Write-Dm32Log $log "     SHA-256 $sha (this PC only: never commit, upload or share this file; it holds the stock codec)"
Write-Dm32Log $log 'Next: .\Test-Dm32SysmgrReady.ps1, then write FLASH-APPROVAL-SYSMGR.txt naming this SHA-256 (README.md).'
Write-Dm32Log $log "Log: $log"
exit 0
