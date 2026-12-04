# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
# Shared guard of the Phase 10 -> Phase 10.3 UPDATE kit (research/29c). Dot-source it:
#   . "$PSScriptRoot\Dm32SysmgrP103.ps1"
#
# THIS KIT WRITES THE RADIO'S PROGRAM FLASH. It reuses the Phase 10.1 kit's guard (..\sysmgr-update-kit\
# Dm32SysmgrUpdate.ps1), which reuses the Phase 9 and install kits' guards (refused flags, approval file rules,
# Invoke-Dm32Write and its stop rules), and adds the three writes of this route. Nothing else in this kit may name a
# write (tools/check-repo.sh):
#   Get-Dm32P103UpdateArgs    --write-app <rfoundry_dm32_rx-only-sysmgr-p103_codec.bin> --keep-from 0x7B000
#   Get-Dm32P103RollbackArgs  --write-app <rfoundry_dm32_rx-only-sysmgr-p10_codec.bin (the installed Phase 10)> --keep-from 0x7B000
#   Get-Dm32P103RecoveryArgs  --write-app <rfoundry_dm32_rx-only-sysmgr_codec.bin (Phase 9, af98e843)> --keep-from 0x7B000
# each as: dm32-stubtool.py --upstream U PORT --board dm32 --slow-cable --baud off --write-app ... --keep-from 0x7B000.
# The three images carry the SAME codec slot (0xE8000..0x100000), the slot the radio runs now, and 0xFF from the end of
# their application to it. --keep-from 0x7B000 (SYSMGR_P103_MANIFEST.txt) refuses, before the first sector write, any
# change at or above 0x7B000: only the 111 application sectors 0xC000..0x7B000 can change, never the empty sectors above
# them or the codec slot. The bootloader 0x0000..0xBFFF and the data flash (calibration, settings, channels, System
# Manager profiles) are never written by this kit. The 111-sector window is approved for offline development, review
# and simulation; a write to a radio needs the separate written approval FLASH-APPROVAL-P103.txt.
. "$PSScriptRoot\..\sysmgr-update-kit\Dm32SysmgrUpdate.ps1"

$Dm32P103KeepFrom = '0x7B000'
$Dm32P103SectorsMax = 111
$Dm32P103Ready = 'RESULT: sysmgr Phase 10.3 update ready (offline)'

function Get-Dm32P103Paths([string]$Root = 'C:\dm32') {
	$p = Get-Dm32UpdatePaths $Root
	$fw = $p.Fw
	$add = [ordered]@{
		# the Phase 10.3 application image (from the package zip; checked against SYSMGR_P103_MANIFEST.txt in Git)
		P103Image        = Join-Path $fw 'rfoundry_dm32_rx-only-sysmgr-p103.bin'
		# derived on this PC by dm32-sysmgr-p103-prep.py: the Phase 10.3 application + the INSTALLED codec slot
		P103CodecImage   = Join-Path $fw 'rfoundry_dm32_rx-only-sysmgr-p103_codec.bin'
		ExpectedP103     = Join-Path $fw 'expected_p103_progmem.bin'
		PrepP103         = Join-Path $fw 'PREP-SYSMGR-P103.txt'
		P103Approval     = Join-Path $Root 'logs\FLASH-APPROVAL-P103.txt'
		P103Prep         = Join-Path $Root 'DM32-Trunking\tools\dm32-sysmgr-p103-prep.py'
		P103Manifest     = Join-Path $Root 'DM32-Trunking\hardware\sysmgr-p103-kit\SYSMGR_P103_MANIFEST.txt'
		P103Kit          = Join-Path $Root 'DM32-Trunking\hardware\sysmgr-p103-kit'
		ExportScript     = Join-Path $Root 'DM32-Trunking\hardware\sysmgr-update-kit\Export-Dm32Profiles.ps1'
	}
	foreach ($k in $add.Keys) { $p | Add-Member -NotePropertyName $k -NotePropertyValue $add[$k] }
	# P10CodecImage and ExpectedP10 (Phase 10.1's outputs) are now the INSTALLED image and the radio now; SysmgrCodecImage
	# and ExpectedSysmgr (Phase 9) the secondary recovery
	return $p
}

# One key of SYSMGR_P103_MANIFEST.txt (the Git copy)
function Get-Dm32P103Manifest($p, [string]$Key) {
	return Get-Dm32CodecManifest $p.P103Manifest $Key
}

# One 'key: value' line of PREP-SYSMGR-P103.txt, only when the preparation passed; '' otherwise
function Get-Dm32P103PrepValue($p, [string]$Key) {
	if (-not (Test-Path $p.PrepP103)) { return '' }
	if (-not (Select-String -Quiet -SimpleMatch $Dm32P103Ready $p.PrepP103)) { return '' }
	$line = Get-Content $p.PrepP103 | Where-Object { $_ -match ('^' + [regex]::Escape($Key) + ':\s*\S') } | Select-Object -First 1
	if (-not $line) { return '' }
	return ($line -replace ('^' + [regex]::Escape($Key) + ':\s*'), '').Trim()
}

# The update image's SHA-256 as PREP-SYSMGR-P103.txt derived it (upper case); '' when missing or not passed
function Get-Dm32P103PrepSha($p) {
	$v = Get-Dm32P103PrepValue $p 'p103-codec-image-sha256'
	if ($v -notmatch '^[0-9a-f]{64}$') { return '' }
	return $v.ToUpper()
}

# The number of sectors PREP-SYSMGR-P103.txt says the update changes; -1 when it does not say
function Get-Dm32P103PrepSectors($p) {
	$v = Get-Dm32P103PrepValue $p 'update-sectors'
	if ($v -notmatch '^\d+') { return -1 }
	return [int]($v.Split(' ')[0])
}

# The runtime evidence for the approval: a PASS of Test-Dm32CodecRuntime.ps1 -Expect codec run LIVE on the radio as it
# is now, the installed Phase 10 image: its log holds the radio's own 'version' answer git=928a40b9
# (baseline-firmware-git). A -FromLog re-evaluation holds no such answer; a run on another image names another git.
function Test-Dm32P103RuntimeLog($p, [string]$File) {
	if (-not $File -or -not (Test-Path -PathType Leaf $File)) { return "no file $File" }
	if (-not (Select-String -Quiet -Pattern $Dm32RuntimePassPattern $File)) {
		return "$File is not a PASS of Test-Dm32CodecRuntime.ps1 -Expect codec"
	}
	$git = Get-Dm32P103Manifest $p 'baseline-firmware-git'
	$seen = @(Get-Content $File | Where-Object { $_ -match '^\s+git=(\S+)\s*$' } | ForEach-Object { $Matches[1] })
	if ($seen.Count -eq 0) {
		return "$File holds no 'version' answer from the radio (a -FromLog re-evaluation?): run Test-Dm32CodecRuntime.ps1 -Port COMx -Expect codec on the radio"
	}
	if (@($seen | Where-Object { $_ -ne $git }).Count -gt 0) {
		return "$File is a run on firmware git=$(($seen | Select-Object -Unique) -join ','), not the installed Phase 10 image (git=$git)"
	}
	return ''
}

# The update's own approval: a separate file naming the update image, the primary rollback image (the installed Phase
# 10 image), an all-PASS FULL external RF measurement (a QUICK RF REGRESSION is never accepted), a live PASS run-time
# check of the INSTALLED Phase 10 image and a profile export. An approval for Phase 9 or Phase 10.1 never covers it.
function Test-Dm32P103Approval($p, [string]$Sha) {
	$why = Test-Dm32ApprovalFile $p.P103Approval $Sha @('rollback-image-sha256', 'rf-before', 'runtime-before', 'profile-export')
	if ($why) { return $why }
	$kv = Read-Dm32ApprovalKv $p.P103Approval
	$rb = (Get-Dm32P103Manifest $p 'baseline-merged-sha256').ToUpper()
	if ($kv['rollback-image-sha256'].ToUpper() -ne $rb) { return "rollback-image-sha256 must be the installed Phase 10 image $rb" }
	$rf = $kv['rf-before']
	if (-not (Test-Path $rf)) { return "rf-before: no file $rf" }
	if (-not (Select-String -Quiet -Pattern $Dm32RfPassPattern $rf)) {
		return "rf-before: $rf is not an all-PASS FULL RF measurement of both bands with their positive controls and the firmware TX counters (Record-Dm32RfTest.ps1 without -Quick; a QUICK RF REGRESSION is not evidence)"
	}
	$why = Test-Dm32P103RuntimeLog $p $kv['runtime-before']
	if ($why) { return "runtime-before: $why" }
	$ex = $kv['profile-export']
	if (-not (Test-Path $ex)) { return "profile-export: no file $ex (Export-Dm32Profiles.ps1)" }
	return ''
}

function Get-Dm32P103KeepFrom($p) {
	$keep = Get-Dm32P103Manifest $p 'keep-from'
	if ($keep -ne $Dm32P103KeepFrom) { throw "SYSMGR_P103_MANIFEST.txt keep-from is $keep, not $Dm32P103KeepFrom" }
	if ((Get-Dm32P103Manifest $p 'update-sectors-max') -ne "$Dm32P103SectorsMax") { throw "SYSMGR_P103_MANIFEST.txt update-sectors-max is not $Dm32P103SectorsMax" }
	return $keep
}

function Get-Dm32P103WriteArgs($p, [string]$Port, [string]$Image) {
	$keep = Get-Dm32P103KeepFrom $p
	$a = @($p.StubWrap, '--upstream', $p.Upstream, $Port, '--board', 'dm32', '--slow-cable', '--baud', 'off', '--write-app', $Image,
		'--keep-from', $keep)
	Assert-Dm32InstallArgs $a
	return , $a
}

function Get-Dm32P103UpdateArgs($p, [string]$Port) { return , (Get-Dm32P103WriteArgs $p $Port $p.P103CodecImage) }
function Get-Dm32P103RollbackArgs($p, [string]$Port) { return , (Get-Dm32P103WriteArgs $p $Port $p.P10CodecImage) }
function Get-Dm32P103RecoveryArgs($p, [string]$Port) { return , (Get-Dm32P103WriteArgs $p $Port $p.SysmgrCodecImage) }

# A file's SHA-256 (upper case), or '(missing)'
function Get-Dm32ShaOrMissing([string]$File) {
	if (Test-Path -PathType Leaf $File) { return Get-Dm32Sha256 $File }
	return '(missing)'
}

# Every file check before the update, offline, as a list of @{ Ok; What } (Test-Dm32P103Ready.ps1 shows them all;
# Install-Dm32P103Image.ps1 refuses on the first FAIL). The expected program flash after the update is compared here
# with the radio now, independently of the Python preparation: the bootloader 0x0000..0xBFFF and everything from
# keep-from (0x7B000: empty sectors and the codec slot) identical, exactly update-sectors-expected sectors changed.
function Test-Dm32P103Files($p) {
	$r = New-Object System.Collections.Generic.List[object]
	function Add-Check([bool]$ok, [string]$what) { $r.Add([pscustomobject]@{ Ok = $ok; What = $what }) }
	$want = (Get-Dm32P103Manifest $p 'image-sha256').ToUpper()
	$have = Get-Dm32ShaOrMissing $p.P103Image
	Add-Check ($have -eq $want) "Phase 10.3 image $($p.P103Image) SHA-256 $have equals SYSMGR_P103_MANIFEST.txt $want"
	$rb = (Get-Dm32P103Manifest $p 'baseline-merged-sha256').ToUpper()
	$haveRb = Get-Dm32ShaOrMissing $p.P10CodecImage
	Add-Check ($haveRb -eq $rb) "primary rollback image $($p.P10CodecImage) SHA-256 $haveRb is the installed Phase 10 image $rb"
	$pm = (Get-Dm32P103Manifest $p 'baseline-progmem-sha256').ToUpper()
	$havePm = Get-Dm32ShaOrMissing $p.ExpectedP10
	Add-Check ($havePm -eq $pm) "the radio now $($p.ExpectedP10) SHA-256 $havePm is the verified Phase 10 program flash $pm"
	$sec = (Get-Dm32P103Manifest $p 'secondary-merged-sha256').ToUpper()
	$haveSec = Get-Dm32ShaOrMissing $p.SysmgrCodecImage
	Add-Check ($haveSec -eq $sec) "secondary recovery image $($p.SysmgrCodecImage) SHA-256 $haveSec is the Phase 9 image $sec"
	foreach ($f in @($p.ExpectedSysmgr, $p.AppFromDump, $p.StubWrap, $p.Upstream)) {
		Add-Check (Test-Path $f) "present: $f (the way back must be ready before the way in)"
	}
	$sha = Get-Dm32P103PrepSha $p
	Add-Check ($sha -ne '') 'PREP-SYSMGR-P103.txt passed (New-Dm32P103Image.ps1)'
	$haveU = Get-Dm32ShaOrMissing $p.P103CodecImage
	Add-Check ($sha -ne '' -and $haveU -eq $sha) "update image $($p.P103CodecImage) SHA-256 $haveU is the one PREP-SYSMGR-P103.txt checked"
	Add-Check ((Get-Dm32P103PrepValue $p 'p103-image-sha256') -eq $want.ToLower()) 'PREP-SYSMGR-P103.txt is for the manifest Phase 10.3 image'
	Add-Check ((Get-Dm32P103PrepValue $p 'rollback-image-sha256') -eq $rb.ToLower()) 'PREP-SYSMGR-P103.txt rolls back to the installed Phase 10 image'
	Add-Check ((Get-Dm32P103PrepValue $p 'recovery-image-sha256') -eq $sec.ToLower()) 'PREP-SYSMGR-P103.txt recovers to the Phase 9 image'
	$keep = Get-Dm32P103Manifest $p 'keep-from'
	$max = [int](Get-Dm32P103Manifest $p 'update-sectors-max')
	$exp = [int](Get-Dm32P103Manifest $p 'update-sectors-expected')
	Add-Check ($keep -eq $Dm32P103KeepFrom -and $max -eq $Dm32P103SectorsMax) "SYSMGR_P103_MANIFEST.txt keep-from $keep, update-sectors-max $max"
	$n = Get-Dm32P103PrepSectors $p
	Add-Check ($n -eq $exp -and $n -le $max) "PREP-SYSMGR-P103.txt update-sectors $n (the manifest expects $exp, at most $max)"
	$diff = Compare-Dm32Progmem $p.ExpectedP10 $p.ExpectedP103
	if ($null -eq $diff) {
		Add-Check $false 'expected_p10_progmem.bin and expected_p103_progmem.bin: both present and 1 MB'
	} else {
		$k = [Convert]::ToInt32($keep, 16)
		$low = @($diff | Where-Object { $_ -lt 0xC000 }).Count
		$high = @($diff | Where-Object { $_ -ge $k }).Count
		Add-Check ($low -eq 0) "expected program flash after the update: bootloader 0x0000..0xBFFF identical to the radio now ($low sector(s) differ)"
		Add-Check ($high -eq 0) ("expected program flash after the update: 0x{0:X}..0x100000 (empty sectors, codec slot 0xE8000) identical ({1} sector(s) differ)" -f $k, $high)
		Add-Check ($diff.Count -eq $exp -and $diff.Count -le $max -and $diff.Count -eq $n) "expected program flash after the update: $($diff.Count) sector(s) change, all in 0xC000..$keep (manifest $exp, PREP $n)"
	}
	return , $r.ToArray()
}

# What to do after an interrupted update, rollback or recovery (README.md, "Stop rules")
$Dm32P103InterruptedText = @"
Nothing at or above 0x7B000 was part of this write (--keep-from 0x7B000): the codec slot is intact. The application
area 0xC000..0x7B000 may be mixed: do NOT power the radio on normally. Radio OFF, then run the SAME script again (it
resumes), or roll back with Restore-Dm32P10Baseline.ps1 -Emergency, or recover with Restore-Dm32P9Recovery.ps1
-Emergency. Each works from a mixed application area.
"@
