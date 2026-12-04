# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
# Shared guard of the System Manager upgrade kit (research/28). Dot-source it: . "$PSScriptRoot\Dm32Sysmgr.ps1"
#
# THIS KIT WRITES THE RADIO'S PROGRAM FLASH. It reuses the install kit's guard (..\install-kit\Dm32Install.ps1: refused
# flags, approval file rules, Invoke-Dm32Write and its stop rules) and adds the two writes of this route. Nothing else
# in this kit may name a write (tools/check-repo.sh checks it):
#   Get-Dm32SysmgrUpgradeArgs   dm32-stubtool.py --upstream U PORT --board dm32 --slow-cable --baud off
#                                   --write-app <rfoundry_dm32_rx-only-sysmgr_codec.bin> --keep-from 0xE8000
#   Get-Dm32SysmgrRollbackArgs  dm32-stubtool.py --upstream U PORT --board dm32 --slow-cable --baud off
#                                   --write-app <rfoundry_dm32_rx-only-lab_codec.bin> --keep-from 0xE8000
# Both images carry the SAME codec slot (0xE8000..0x100000), byte for byte: the slot already on the radio. So both
# writes change application sectors only (0xC000..0x79000 at most), and --keep-from refuses, before the first sector
# write, a radio whose slot differs (no codec, another codec, stock). The bootloader 0x0000..0xBFFF and the data flash
# (calibration, settings, channels) are never written. The way back to stock stays the install kit's
# Restore-Dm32Stock.ps1, unchanged.
. "$PSScriptRoot\..\install-kit\Dm32Install.ps1"

function Get-Dm32SysmgrPaths([string]$Root = 'C:\dm32') {
	$p = Get-Dm32InstallPaths $Root
	$fw = $p.Fw
	$kit = Join-Path $Root 'DM32-Trunking\hardware\sysmgr-kit'
	# the System Manager application image (from the package zip; checked against SYSMGR_MANIFEST.txt in Git)
	$p | Add-Member -NotePropertyName SysmgrImage -NotePropertyValue (Join-Path $fw 'rfoundry_dm32_rx-only-sysmgr.bin')
	# the owner's own merge of it with their stock codec: never in Git, never in a zip
	$p | Add-Member -NotePropertyName SysmgrCodecImage -NotePropertyValue (Join-Path $fw 'rfoundry_dm32_rx-only-sysmgr_codec.bin')
	$p | Add-Member -NotePropertyName ExpectedSysmgr -NotePropertyValue (Join-Path $fw 'expected_sysmgr_progmem.bin')
	$p | Add-Member -NotePropertyName PrepSysmgr -NotePropertyValue (Join-Path $fw 'PREP-SYSMGR.txt')
	$p | Add-Member -NotePropertyName SysmgrApproval -NotePropertyValue (Join-Path $Root 'logs\FLASH-APPROVAL-SYSMGR.txt')
	$p | Add-Member -NotePropertyName SysmgrPrep -NotePropertyValue (Join-Path $Root 'DM32-Trunking\tools\dm32-sysmgr-prep.py')
	$p | Add-Member -NotePropertyName CodecCheck -NotePropertyValue (Join-Path $Root 'DM32-Trunking\tools\dm32-codec-check.py')
	$p | Add-Member -NotePropertyName CodecTool -NotePropertyValue (Join-Path $p.Upstream 'tools\hrc7000_codec.py')
	$p | Add-Member -NotePropertyName StockFile -NotePropertyValue (Join-Path $p.Stock 'DM32_NRF_049_20251017.bin')
	$p | Add-Member -NotePropertyName SysmgrManifest -NotePropertyValue (Join-Path $kit 'SYSMGR_MANIFEST.txt')
	return $p
}

# One key of SYSMGR_MANIFEST.txt (the Git copy)
function Get-Dm32SysmgrManifest($p, [string]$Key) {
	return Get-Dm32CodecManifest $p.SysmgrManifest $Key
}

# The SHA-256 of the merged image, as PREP-SYSMGR.txt derived it from the System Manager image and the installed codec
# image (dm32-sysmgr-prep.py); '' when PREP-SYSMGR.txt is missing or did not pass
function Get-Dm32SysmgrPrepSha($p) {
	if (-not (Test-Path $p.PrepSysmgr)) { return '' }
	if (-not (Select-String -Quiet -SimpleMatch 'RESULT: sysmgr upgrade ready (offline)' $p.PrepSysmgr)) { return '' }
	$line = Get-Content $p.PrepSysmgr | Where-Object { $_ -match '^sysmgr-codec-image-sha256:\s*[0-9a-f]{64}\s*$' } | Select-Object -First 1
	if (-not $line) { return '' }
	return ($line -replace '^sysmgr-codec-image-sha256:\s*', '').Trim().ToUpper()
}

# The upgrade's own approval (README.md, "Approval file"): a separate file, naming the merged image the owner made, the
# rollback image (the installed codec image), the stock file the codec came from, an all-PASS external RF measurement
# and a PASS codec run-time check of the INSTALLED codec image. An approval for the lab or codec install never covers it.
function Test-Dm32SysmgrApproval($p, [string]$Sha) {
	$why = Test-Dm32ApprovalFile $p.SysmgrApproval $Sha @('rollback-image-sha256', 'codec-source', 'rf-before', 'runtime-before')
	if ($why) { return $why }
	$kv = Read-Dm32ApprovalKv $p.SysmgrApproval
	$rb = (Get-Dm32SysmgrManifest $p 'baseline-codec-image-sha256').ToUpper()
	if ($kv['rollback-image-sha256'].ToUpper() -ne $rb) { return "rollback-image-sha256 must be the installed codec image $rb" }
	if ($kv['codec-source'].ToUpper() -ne $Dm32StockNrf049Sha256) { return "codec-source must be the NRF-049 stock file's SHA-256 $Dm32StockNrf049Sha256" }
	$rf = $kv['rf-before']
	if (-not (Test-Path $rf)) { return "rf-before: no file $rf" }
	if (-not (Select-String -Quiet -Pattern '^RESULT: all \d+ attempts PASS against an instrument \(VHF and UHF; positive control VHF [\d.]+ dB, UHF [\d.]+ dB; firmware TX counters 0\)' $rf)) {
		return "rf-before: $rf is not an all-PASS RF measurement of both bands with their positive controls and the firmware TX counters (Record-Dm32RfTest.ps1)"
	}
	$rt = $kv['runtime-before']
	if (-not (Test-Path $rt)) { return "runtime-before: no file $rt" }
	if (-not (Select-String -Quiet -Pattern '^RESULT: all checks PASS \(-Expect codec, codec=' $rt)) {
		return "runtime-before: $rt is not a PASS of Test-Dm32CodecRuntime.ps1 -Expect codec on the installed codec image"
	}
	return ''
}

function Get-Dm32SysmgrUpgradeArgs($p, [string]$Port) {
	$keep = Get-Dm32SysmgrManifest $p 'keep-from'
	if ($keep -ne '0xE8000') { throw "SYSMGR_MANIFEST.txt keep-from is $keep, not 0xE8000" }
	$a = @($p.StubWrap, '--upstream', $p.Upstream, $Port, '--board', 'dm32', '--slow-cable', '--baud', 'off', '--write-app', $p.SysmgrCodecImage,
		'--keep-from', $keep)
	Assert-Dm32InstallArgs $a
	return , $a
}

function Get-Dm32SysmgrRollbackArgs($p, [string]$Port) {
	$keep = Get-Dm32SysmgrManifest $p 'keep-from'
	if ($keep -ne '0xE8000') { throw "SYSMGR_MANIFEST.txt keep-from is $keep, not 0xE8000" }
	$a = @($p.StubWrap, '--upstream', $p.Upstream, $Port, '--board', 'dm32', '--slow-cable', '--baud', 'off', '--write-app', $p.CodecImage,
		'--keep-from', $keep)
	Assert-Dm32InstallArgs $a
	return , $a
}

# What to do after an interrupted upgrade or rollback (README.md, "Stop rules")
$Dm32SysmgrInterruptedText = @"
The codec slot was not part of this write (--keep-from 0xE8000): it is intact. The application area 0xC000..0x79000
may be mixed: do NOT power the radio on normally. Radio OFF, then run the SAME script again (it resumes), or roll back
with Restore-Dm32CodecBaseline.ps1. Both work from a mixed application area.
"@
