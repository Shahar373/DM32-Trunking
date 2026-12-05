# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
# Shared guard of the PROPOSED Phase 10.3 -> Phase 10.9 UPDATE kit (research/29i). Dot-source it:
#   . "$PSScriptRoot\Dm32SysmgrP109.ps1"
#
# PROPOSED, NOT APPROVED FOR A RADIO. While SYSMGR_P109_MANIFEST.txt (the Git copy) says approval-status PROPOSED,
# Assert-Dm32P109Approved throws and no script of this kit builds a write. The preparation (New-Dm32P109Image.ps1)
# and the readiness check (Test-Dm32P109Ready.ps1) run offline and write nothing to a radio.
#
# It reuses the Phase 10.3 kit's guard (..\sysmgr-p103-kit\Dm32SysmgrP103.ps1, and through it the Phase 10.1, Phase 9
# and install kits' guards: refused flags, approval file rules, Invoke-Dm32Write and its stop rules) and adds the two
# writes of this route. Nothing else in this kit may name a write (tools/check-repo.sh):
#   Get-Dm32P109UpdateArgs    --write-app <rfoundry_dm32_rx-only-sysmgr-p109<a|b>_codec.bin> --keep-from 0x7B000
#   Get-Dm32P109RollbackArgs  --write-app <rfoundry_dm32_rx-only-sysmgr-p103_codec.bin (the installed Phase 10.3)> --keep-from 0x7B000
# The window is the Phase 10.3 kit's, not widened: --keep-from 0x7B000 refuses, before the first sector write, any
# change at or above 0x7B000; only the 111 application sectors 0xC000..0x7B000 can change, never the empty sectors
# above them or the codec slot 0xE8000..0x100000. The bootloader and the data flash (calibration, settings, channels,
# System Manager profiles) are never written by this kit.
. "$PSScriptRoot\..\sysmgr-p103-kit\Dm32SysmgrP103.ps1"

$Dm32P109KeepFrom = '0x7B000'
$Dm32P109SectorsMax = 111

function Get-Dm32P109Ready([string]$Kp) { return "RESULT: sysmgr Phase 10.9 profile $Kp update ready (offline, PROPOSED)" }

# -Kp: the profile, A or B ($Profile is PowerShell's own variable, so the kit scripts take -Profile into $Kp)
function Get-Dm32P109Paths([string]$Root = 'C:\dm32', [ValidateSet('A', 'B')][string]$Kp = 'A') {
	$p = Get-Dm32P103Paths $Root
	$fw = $p.Fw
	$x = $Kp.ToLower()
	$add = [ordered]@{
		Profile          = $Kp.ToUpper()
		# the Phase 10.9 application image of the profile (from the package zip; checked against the Git manifest)
		P109Image        = Join-Path $fw "rfoundry_dm32_rx-only-sysmgr-p109$x.bin"
		# derived on this PC by dm32-sysmgr-p109-prep.py: the Phase 10.9 application + the INSTALLED codec slot
		P109CodecImage   = Join-Path $fw "rfoundry_dm32_rx-only-sysmgr-p109${x}_codec.bin"
		ExpectedP109     = Join-Path $fw "expected_p109${x}_progmem.bin"
		PrepP109         = Join-Path $fw ("PREP-SYSMGR-P109{0}.txt" -f $Kp.ToUpper())
		P109Approval     = Join-Path $Root 'logs\FLASH-APPROVAL-P109.txt'
		P109Prep         = Join-Path $Root 'DM32-Trunking\tools\dm32-sysmgr-p109-prep.py'
		P109Manifest     = Join-Path $Root 'DM32-Trunking\hardware\sysmgr-p109-kit\SYSMGR_P109_MANIFEST.txt'
		P109Kit          = Join-Path $Root 'DM32-Trunking\hardware\sysmgr-p109-kit'
	}
	foreach ($k in $add.Keys) { $p | Add-Member -NotePropertyName $k -NotePropertyValue $add[$k] }
	# P103CodecImage (Phase 10.3's output) is now the INSTALLED image, the primary rollback; ExpectedP103 the radio now;
	# P10CodecImage and ExpectedP10 the secondary recovery
	return $p
}

# One key of SYSMGR_P109_MANIFEST.txt (the Git copy); for image-sha256, image-size, update-sectors-expected and
# variant the profile's own key (image-sha256-a, ...)
function Get-Dm32P109Manifest($p, [string]$Key) {
	if (@('image-sha256', 'image-size', 'update-sectors-expected', 'variant', 'image') -contains $Key) {
		$Key = "$Key-$($p.Profile.ToLower())"
	}
	return Get-Dm32CodecManifest $p.P109Manifest $Key
}

# '' when the Git manifest approves this kit for a radio; the reason otherwise. PROPOSED (the state of this phase)
# is always a refusal.
function Test-Dm32P109Approved($p) {
	if (-not (Test-Path -PathType Leaf $p.P109Manifest)) { return "no $($p.P109Manifest)" }
	$st = Get-Dm32P109Manifest $p 'approval-status'
	if ($st -notmatch '^APPROVED(\s|$)') {
		return "SYSMGR_P109_MANIFEST.txt approval-status is '$st': this kit is PROPOSED and not approved for a radio (research/29i). Physical installation needs a separate review and approval."
	}
	return ''
}
function Assert-Dm32P109Approved($p) {
	$why = Test-Dm32P109Approved $p
	if ($why) { throw $why }
}

# One 'key: value' line of PREP-SYSMGR-P109<A|B>.txt, only when the preparation passed; '' otherwise
function Get-Dm32P109PrepValue($p, [string]$Key) {
	if (-not (Test-Path $p.PrepP109)) { return '' }
	if (-not (Select-String -Quiet -SimpleMatch (Get-Dm32P109Ready $p.Profile) $p.PrepP109)) { return '' }
	$line = Get-Content $p.PrepP109 | Where-Object { $_ -match ('^' + [regex]::Escape($Key) + ':\s*\S') } | Select-Object -First 1
	if (-not $line) { return '' }
	return ($line -replace ('^' + [regex]::Escape($Key) + ':\s*'), '').Trim()
}
function Get-Dm32P109PrepSha($p) {
	$v = Get-Dm32P109PrepValue $p 'p109-codec-image-sha256'
	if ($v -notmatch '^[0-9a-f]{64}$') { return '' }
	return $v.ToUpper()
}
function Get-Dm32P109PrepSectors($p) {
	$v = Get-Dm32P109PrepValue $p 'update-sectors'
	if ($v -notmatch '^\d+') { return -1 }
	return [int]($v.Split(' ')[0])
}

function Get-Dm32P109KeepFrom($p) {
	$keep = Get-Dm32P109Manifest $p 'keep-from'
	if ($keep -ne $Dm32P109KeepFrom) { throw "SYSMGR_P109_MANIFEST.txt keep-from is $keep, not $Dm32P109KeepFrom" }
	if ((Get-Dm32P109Manifest $p 'update-sectors-max') -ne "$Dm32P109SectorsMax") { throw "SYSMGR_P109_MANIFEST.txt update-sectors-max is not $Dm32P109SectorsMax" }
	return $keep
}

function Get-Dm32P109WriteArgs($p, [string]$Port, [string]$Image) {
	Assert-Dm32P109Approved $p
	$keep = Get-Dm32P109KeepFrom $p
	$a = @($p.StubWrap, '--upstream', $p.Upstream, $Port, '--board', 'dm32', '--slow-cable', '--baud', 'off', '--write-app', $Image,
		'--keep-from', $keep)
	Assert-Dm32InstallArgs $a
	return , $a
}
function Get-Dm32P109UpdateArgs($p, [string]$Port) { return , (Get-Dm32P109WriteArgs $p $Port $p.P109CodecImage) }
function Get-Dm32P109RollbackArgs($p, [string]$Port) { return , (Get-Dm32P109WriteArgs $p $Port $p.P103CodecImage) }

# The update's own approval: a separate file naming the update image, the primary rollback image (the installed Phase
# 10.3 image), an all-PASS FULL external RF measurement, a live PASS run-time check of the INSTALLED Phase 10.3 image
# and a profile export. An approval for an earlier phase never covers it.
function Test-Dm32P109Approval($p, [string]$Sha) {
	$why = Test-Dm32P109Approved $p
	if ($why) { return $why }
	$why = Test-Dm32ApprovalFile $p.P109Approval $Sha @('rollback-image-sha256', 'rf-before', 'runtime-before', 'profile-export', 'profile')
	if ($why) { return $why }
	$kv = Read-Dm32ApprovalKv $p.P109Approval
	if ($kv['profile'].ToUpper() -ne $p.Profile) { return "profile must be $($p.Profile)" }
	$rb = (Get-Dm32P109Manifest $p 'baseline-merged-sha256').ToUpper()
	if ($kv['rollback-image-sha256'].ToUpper() -ne $rb) { return "rollback-image-sha256 must be the installed Phase 10.3 image $rb" }
	$rf = $kv['rf-before']
	if (-not (Test-Path $rf)) { return "rf-before: no file $rf" }
	if (-not (Select-String -Quiet -Pattern $Dm32RfPassPattern $rf)) {
		return "rf-before: $rf is not an all-PASS FULL RF measurement (Record-Dm32RfTest.ps1 without -Quick)"
	}
	$rt = $kv['runtime-before']
	if (-not (Test-Path -PathType Leaf $rt) -or -not (Select-String -Quiet -Pattern $Dm32RuntimePassPattern $rt)) {
		return "runtime-before: $rt is not a PASS of Test-Dm32CodecRuntime.ps1 -Expect codec"
	}
	$git = Get-Dm32P109Manifest $p 'baseline-firmware-git'
	$seen = @(Get-Content $rt | Where-Object { $_ -match '^\s+git=(\S+)\s*$' } | ForEach-Object { $Matches[1] })
	if ($seen.Count -eq 0 -or @($seen | Where-Object { $_ -ne $git }).Count -gt 0) {
		return "runtime-before: $rt is not a live run on the installed Phase 10.3 image (git=$git)"
	}
	if (-not (Test-Path $kv['profile-export'])) { return "profile-export: no file $($kv['profile-export'])" }
	return ''
}

# Every file check before the update, offline, as a list of @{ Ok; What }. The expected program flash after the
# update is compared here with the radio now, independently of the Python preparation.
function Test-Dm32P109Files($p) {
	$r = New-Object System.Collections.Generic.List[object]
	function Add-Check([bool]$ok, [string]$what) { $r.Add([pscustomobject]@{ Ok = $ok; What = $what }) }
	$want = (Get-Dm32P109Manifest $p 'image-sha256').ToUpper()
	$have = Get-Dm32ShaOrMissing $p.P109Image
	Add-Check ($have -eq $want) "Phase 10.9 profile $($p.Profile) image $($p.P109Image) SHA-256 $have equals SYSMGR_P109_MANIFEST.txt $want"
	$rb = (Get-Dm32P109Manifest $p 'baseline-merged-sha256').ToUpper()
	$haveRb = Get-Dm32ShaOrMissing $p.P103CodecImage
	Add-Check ($haveRb -eq $rb) "primary rollback image $($p.P103CodecImage) SHA-256 $haveRb is the installed Phase 10.3 image $rb"
	$pm = (Get-Dm32P109Manifest $p 'baseline-progmem-sha256').ToUpper()
	$havePm = Get-Dm32ShaOrMissing $p.ExpectedP103
	Add-Check ($havePm -eq $pm) "the radio now $($p.ExpectedP103) SHA-256 $havePm is the verified Phase 10.3 program flash $pm"
	$sec = (Get-Dm32P109Manifest $p 'secondary-merged-sha256').ToUpper()
	$haveSec = Get-Dm32ShaOrMissing $p.P10CodecImage
	Add-Check ($haveSec -eq $sec) "secondary recovery image $($p.P10CodecImage) SHA-256 $haveSec is the Phase 10 image $sec"
	foreach ($f in @($p.ExpectedP10, $p.AppFromDump, $p.StubWrap, $p.Upstream)) {
		Add-Check (Test-Path $f) "present: $f (the way back must be ready before the way in)"
	}
	$sha = Get-Dm32P109PrepSha $p
	Add-Check ($sha -ne '') "PREP-SYSMGR-P109$($p.Profile).txt passed (New-Dm32P109Image.ps1 -Profile $($p.Profile))"
	$haveU = Get-Dm32ShaOrMissing $p.P109CodecImage
	Add-Check ($sha -ne '' -and $haveU -eq $sha) "update image $($p.P109CodecImage) SHA-256 $haveU is the one PREP-SYSMGR-P109$($p.Profile).txt checked"
	Add-Check ((Get-Dm32P109PrepValue $p 'p109-image-sha256') -eq $want.ToLower()) 'PREP is for the manifest Phase 10.9 image of this profile'
	Add-Check ((Get-Dm32P109PrepValue $p 'rollback-image-sha256') -eq $rb.ToLower()) 'PREP rolls back to the installed Phase 10.3 image'
	Add-Check ((Get-Dm32P109PrepValue $p 'recovery-image-sha256') -eq $sec.ToLower()) 'PREP recovers to the Phase 10 image'
	$keep = Get-Dm32P109Manifest $p 'keep-from'
	$max = [int](Get-Dm32P109Manifest $p 'update-sectors-max')
	$exp = [int](Get-Dm32P109Manifest $p 'update-sectors-expected')
	Add-Check ($keep -eq $Dm32P109KeepFrom -and $max -eq $Dm32P109SectorsMax) "SYSMGR_P109_MANIFEST.txt keep-from $keep, update-sectors-max $max (the Phase 10.3 window, not widened)"
	$n = Get-Dm32P109PrepSectors $p
	Add-Check ($n -eq $exp -and $n -le $max) "PREP update-sectors $n (the manifest expects $exp, at most $max)"
	$diff = Compare-Dm32Progmem $p.ExpectedP103 $p.ExpectedP109
	if ($null -eq $diff) {
		Add-Check $false 'expected_p103_progmem.bin and the expected program flash after the update: both present and 1 MB'
	} else {
		$k = [Convert]::ToInt32($keep, 16)
		$low = @($diff | Where-Object { $_ -lt 0xC000 }).Count
		$high = @($diff | Where-Object { $_ -ge $k }).Count
		Add-Check ($low -eq 0) "expected program flash after the update: bootloader 0x0000..0xBFFF identical to the radio now ($low sector(s) differ)"
		Add-Check ($high -eq 0) ("expected program flash after the update: 0x{0:X}..0x100000 (empty sectors, codec slot) identical ({1} sector(s) differ)" -f $k, $high)
		Add-Check ($diff.Count -eq $exp -and $diff.Count -le $max -and $diff.Count -eq $n) "expected program flash after the update: $($diff.Count) sector(s) change, all in 0xC000..$keep (manifest $exp, PREP $n)"
	}
	return , $r.ToArray()
}
