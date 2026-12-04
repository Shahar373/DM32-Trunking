# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
# Shared guard of the System Manager UPDATE kit (Phase 10.1, research/29a). Dot-source it:
#   . "$PSScriptRoot\Dm32SysmgrUpdate.ps1"
#
# THIS KIT WRITES THE RADIO'S PROGRAM FLASH. It reuses the Phase 9 kit's guard (..\sysmgr-kit\Dm32Sysmgr.ps1), which
# reuses the install kit's (..\install-kit\Dm32Install.ps1: refused flags, approval file rules, Invoke-Dm32Write and its
# stop rules), and adds the two writes of this route. Nothing else in this kit may name a write (tools/check-repo.sh):
#   Get-Dm32P10UpdateArgs     dm32-stubtool.py --upstream U PORT --board dm32 --slow-cable --baud off
#                                 --write-app <rfoundry_dm32_rx-only-sysmgr-p10_codec.bin> --keep-from 0x7A000
#   Get-Dm32P10RollbackArgs   dm32-stubtool.py --upstream U PORT --board dm32 --slow-cable --baud off
#                                 --write-app <rfoundry_dm32_rx-only-sysmgr_codec.bin (af98e843)> --keep-from 0x7A000
# Both images carry the SAME codec slot (0xE8000..0x100000), the slot the radio runs now, and 0xFF from the end of
# their application to it. --keep-from 0x7A000 (SYSMGR_UPDATE_MANIFEST.txt) refuses, before the first sector write,
# any change at or above 0x7A000: only the 110 application sectors 0xC000..0x7A000 can change, never the empty sectors
# above them or the codec slot. The bootloader 0x0000..0xBFFF and the data flash (calibration, settings, channels,
# System Manager profiles) are never written by this kit. The older fallbacks stay those of the Phase 9 kit
# (Restore-Dm32CodecBaseline.ps1) and the install kit (Restore-Dm32Stock.ps1), unchanged.
. "$PSScriptRoot\..\sysmgr-kit\Dm32Sysmgr.ps1"

function Get-Dm32UpdatePaths([string]$Root = 'C:\dm32') {
	$p = Get-Dm32SysmgrPaths $Root
	$fw = $p.Fw
	$tools = Join-Path $Root 'DM32-Trunking\tools'
	$kit = Join-Path $Root 'DM32-Trunking\hardware\sysmgr-update-kit'
	$add = [ordered]@{
		# the Phase 10 application image (from the package zip; checked against SYSMGR_UPDATE_MANIFEST.txt in Git)
		P10Image         = Join-Path $fw 'rfoundry_dm32_rx-only-sysmgr-p10.bin'
		# derived on this PC by dm32-sysmgr-update-prep.py: the Phase 10 application + the INSTALLED codec slot
		P10CodecImage    = Join-Path $fw 'rfoundry_dm32_rx-only-sysmgr-p10_codec.bin'
		ExpectedP10      = Join-Path $fw 'expected_p10_progmem.bin'
		PrepP10          = Join-Path $fw 'PREP-SYSMGR-P10.txt'
		P10Approval      = Join-Path $Root 'logs\FLASH-APPROVAL-P10.txt'
		UpdatePrep       = Join-Path $tools 'dm32-sysmgr-update-prep.py'
		ProfileTool      = Join-Path $tools 'dm32-t3-profile.py'
		ExportTool       = Join-Path $tools 'dm32-t3-export.py'
		Profiles         = Join-Path $Root 'profiles'
		UpdateManifest   = Join-Path $Root 'DM32-Trunking\hardware\sysmgr-kit\SYSMGR_UPDATE_MANIFEST.txt'
		RuntimeTest      = Join-Path $Root 'DM32-Trunking\hardware\windows-kit\Test-Dm32CodecRuntime.ps1'
		UpdateKit        = $kit
	}
	foreach ($k in $add.Keys) { $p | Add-Member -NotePropertyName $k -NotePropertyValue $add[$k] }
	return $p
}

# One key of SYSMGR_UPDATE_MANIFEST.txt (the Git copy)
function Get-Dm32UpdateManifest($p, [string]$Key) {
	return Get-Dm32CodecManifest $p.UpdateManifest $Key
}

# The update image's SHA-256 as PREP-SYSMGR-P10.txt derived it; '' when the file is missing or did not pass
function Get-Dm32P10PrepSha($p) {
	if (-not (Test-Path $p.PrepP10)) { return '' }
	if (-not (Select-String -Quiet -SimpleMatch 'RESULT: sysmgr Phase 10 update ready (offline)' $p.PrepP10)) { return '' }
	$line = Get-Content $p.PrepP10 | Where-Object { $_ -match '^p10-codec-image-sha256:\s*[0-9a-f]{64}\s*$' } | Select-Object -First 1
	if (-not $line) { return '' }
	return ($line -replace '^p10-codec-image-sha256:\s*', '').Trim().ToUpper()
}

# The number of sectors PREP-SYSMGR-P10.txt says the update changes; -1 when it does not say
function Get-Dm32P10PrepSectors($p) {
	if (-not (Test-Path $p.PrepP10)) { return -1 }
	$line = Get-Content $p.PrepP10 | Where-Object { $_ -match '^update-sectors:\s*\d+' } | Select-Object -First 1
	if (-not $line) { return -1 }
	return [int](($line -replace '^update-sectors:\s*', '').Split(' ')[0])
}

# A profile export (Export-Dm32Profiles.ps1) checked for the rollback to Phase 9: dm32-t3-profile.py compat.
# Returns @{ Code = 0 safe / 1 warnings / 2 hazard / 3 no verdict; Lines = the tool's output }
function Test-Dm32ProfileCompat($p, [string]$Log, [string]$Export) {
	if (-not (Test-Path $Export)) { return @{ Code = 3; Lines = @("no profile export $Export") } }
	$a = @($p.ProfileTool, 'compat', $Export)
	Assert-Dm32ReadOnly $a
	$out = Invoke-Dm32Native 'py' $a
	$code = $LASTEXITCODE
	if ($Log) { foreach ($l in $out) { Write-Dm32Log $Log ('  ' + $l) } }
	if (-not ($out -match '^RESULT: ')) { $code = 3 }
	return @{ Code = $code; Lines = $out }
}

# The newest profile export in C:\dm32\profiles, at most $MaxAgeHours old; '' when there is none
function Get-Dm32RecentExport($p, [int]$MaxAgeHours = 24) {
	if (-not (Test-Path $p.Profiles)) { return '' }
	$f = Get-ChildItem $p.Profiles -Filter '*.json' | Where-Object { $_.LastWriteTime -gt (Get-Date).AddHours(-$MaxAgeHours) } |
		Sort-Object LastWriteTime | Select-Object -Last 1
	if (-not $f) { return '' }
	return $f.FullName
}

$Dm32RfPassPattern = '^RESULT: all \d+ attempts PASS against an instrument \(VHF and UHF; positive control VHF [\d.]+ dB, UHF [\d.]+ dB; firmware TX counters 0\)'
$Dm32RuntimePassPattern = '^RESULT: all checks PASS \(-Expect codec, codec='

# The runtime evidence for the approval: a PASS of Test-Dm32CodecRuntime.ps1 -Expect codec run LIVE on the radio as it
# is now, the installed Phase 9 image. The log must hold the debug link's own "version" answer with
# git=<baseline-firmware-git> (4dd4e9d4): a -FromLog re-evaluation holds no such answer, and a run on another image
# names another git. '' when it is such a log, else the reason.
function Test-Dm32InstalledRuntimeLog($p, [string]$File) {
	if (-not $File -or -not (Test-Path -PathType Leaf $File)) { return "no file $File" }
	if (-not (Select-String -Quiet -Pattern $Dm32RuntimePassPattern $File)) {
		return "$File is not a PASS of Test-Dm32CodecRuntime.ps1 -Expect codec"
	}
	$git = Get-Dm32UpdateManifest $p 'baseline-firmware-git'
	$seen = @(Get-Content $File | Where-Object { $_ -match '^\s+git=(\S+)\s*$' } | ForEach-Object { $Matches[1] })
	if ($seen.Count -eq 0) {
		return "$File holds no 'version' answer from the radio (a -FromLog re-evaluation?): run Test-Dm32CodecRuntime.ps1 -Port COMx -Expect codec on the radio"
	}
	if (@($seen | Where-Object { $_ -ne $git }).Count -gt 0) {
		return "$File is a run on firmware git=$(($seen | Select-Object -Unique) -join ','), not the installed Phase 9 image (git=$git)"
	}
	return ''
}

# The update's own approval (README.md, "Approval file"): a separate file, naming the update image, the rollback image
# (af98e843, the installed image), an all-PASS external RF measurement, a PASS codec run-time check of the INSTALLED
# image, and a profile export of the radio with its compat verdict. An approval for Phase 9 never covers it.
function Test-Dm32P10Approval($p, [string]$Sha) {
	$why = Test-Dm32ApprovalFile $p.P10Approval $Sha @('rollback-image-sha256', 'rf-before', 'runtime-before', 'profile-export')
	if ($why) { return $why }
	$kv = Read-Dm32ApprovalKv $p.P10Approval
	$rb = (Get-Dm32UpdateManifest $p 'baseline-merged-sha256').ToUpper()
	if ($kv['rollback-image-sha256'].ToUpper() -ne $rb) { return "rollback-image-sha256 must be the installed Phase 9 image $rb" }
	$rf = $kv['rf-before']
	if (-not (Test-Path $rf)) { return "rf-before: no file $rf" }
	if (-not (Select-String -Quiet -Pattern $Dm32RfPassPattern $rf)) {
		return "rf-before: $rf is not an all-PASS RF measurement of both bands with their positive controls and the firmware TX counters (Record-Dm32RfTest.ps1)"
	}
	$rt = $kv['runtime-before']
	$why = Test-Dm32InstalledRuntimeLog $p $rt
	if ($why) { return "runtime-before: $why" }
	$ex = $kv['profile-export']
	if (-not (Test-Path $ex)) { return "profile-export: no file $ex (Export-Dm32Profiles.ps1)" }
	return ''
}

function Get-Dm32P10KeepFrom($p) {
	$keep = Get-Dm32UpdateManifest $p 'keep-from'
	if ($keep -ne '0x7A000') { throw "SYSMGR_UPDATE_MANIFEST.txt keep-from is $keep, not 0x7A000" }
	if ((Get-Dm32UpdateManifest $p 'update-sectors-max') -ne '110') { throw 'SYSMGR_UPDATE_MANIFEST.txt update-sectors-max is not 110' }
	return $keep
}

function Get-Dm32P10UpdateArgs($p, [string]$Port) {
	$keep = Get-Dm32P10KeepFrom $p
	$a = @($p.StubWrap, '--upstream', $p.Upstream, $Port, '--board', 'dm32', '--slow-cable', '--baud', 'off', '--write-app', $p.P10CodecImage,
		'--keep-from', $keep)
	Assert-Dm32InstallArgs $a
	return , $a
}

function Get-Dm32P10RollbackArgs($p, [string]$Port) {
	$keep = Get-Dm32P10KeepFrom $p
	$a = @($p.StubWrap, '--upstream', $p.Upstream, $Port, '--board', 'dm32', '--slow-cable', '--baud', 'off', '--write-app', $p.SysmgrCodecImage,
		'--keep-from', $keep)
	Assert-Dm32InstallArgs $a
	return , $a
}

# Reads only: the whole program flash against an expected file, by CRC per sector, through the same front end
function Get-Dm32P10VerifyArgs($p, [string]$Port, [string]$File) {
	$a = @($p.StubWrap, '--upstream', $p.Upstream, $Port, '--board', 'dm32', '--slow-cable', '--verify-progmem', $File)
	Assert-Dm32ReadOnly $a
	Assert-Dm32InstallArgs $a
	return , $a
}

# Sector-by-sector comparison of two 1 MB program flash files (4 KB sectors). Returns the list of differing sector
# addresses, or $null when a file is missing or not 1 MB.
function Compare-Dm32Progmem([string]$A, [string]$B) {
	if (-not (Test-Path $A) -or -not (Test-Path $B)) { return $null }
	$x = [IO.File]::ReadAllBytes($A)
	$y = [IO.File]::ReadAllBytes($B)
	if ($x.Length -ne $Dm32ProgmemSize -or $y.Length -ne $Dm32ProgmemSize) { return $null }
	$diff = New-Object System.Collections.Generic.List[int]
	for ($off = 0; $off -lt $Dm32ProgmemSize; $off += 4096) {
		if ([Convert]::ToBase64String($x, $off, 4096) -cne [Convert]::ToBase64String($y, $off, 4096)) { $diff.Add($off) }
	}
	return , $diff.ToArray()
}

# Every file check before the update, offline, as a list of @{ Ok; What } (Test-Dm32P10Ready.ps1 shows them all;
# Install-Dm32P10Image.ps1 refuses on the first FAIL). The expected program flash after the update is compared here
# with the radio now, independently of the Python preparation: the bootloader 0x0000..0xBFFF and everything from
# keep-from (0x7A000: empty sectors and the codec slot) identical, at most update-sectors-max (110) sectors changed.
function Test-Dm32P10Files($p) {
	$r = New-Object System.Collections.Generic.List[object]
	function Add-Check([bool]$ok, [string]$what) { $r.Add([pscustomobject]@{ Ok = $ok; What = $what }) }
	$want = (Get-Dm32UpdateManifest $p 'image-sha256').ToUpper()
	$have = if (Test-Path $p.P10Image) { Get-Dm32Sha256 $p.P10Image } else { '(missing)' }
	Add-Check ($have -eq $want) "Phase 10 image $($p.P10Image) SHA-256 $have equals SYSMGR_UPDATE_MANIFEST.txt $want"
	$rb = (Get-Dm32UpdateManifest $p 'baseline-merged-sha256').ToUpper()
	$haveRb = if (Test-Path $p.SysmgrCodecImage) { Get-Dm32Sha256 $p.SysmgrCodecImage } else { '(missing)' }
	Add-Check ($haveRb -eq $rb) "rollback image $($p.SysmgrCodecImage) SHA-256 $haveRb is the installed Phase 9 image $rb"
	foreach ($f in @($p.ExpectedSysmgr, $p.AppFromDump, $p.StubWrap, $p.Upstream)) {
		Add-Check (Test-Path $f) "present: $f (the way back must be ready before the way in)"
	}
	$sha = Get-Dm32P10PrepSha $p
	Add-Check ($sha -ne '') 'PREP-SYSMGR-P10.txt passed (New-Dm32P10Image.ps1)'
	$haveU = if (Test-Path $p.P10CodecImage) { Get-Dm32Sha256 $p.P10CodecImage } else { '(missing)' }
	Add-Check ($sha -ne '' -and $haveU -eq $sha) "update image $($p.P10CodecImage) SHA-256 $haveU is the one PREP-SYSMGR-P10.txt checked"
	$prepText = if (Test-Path $p.PrepP10) { Get-Content $p.PrepP10 } else { @() }
	Add-Check ([bool]($prepText -contains ('p10-image-sha256: ' + $want.ToLower()))) 'PREP-SYSMGR-P10.txt is for the manifest Phase 10 image'
	Add-Check ([bool]($prepText -contains ('rollback-image-sha256: ' + $rb.ToLower()))) 'PREP-SYSMGR-P10.txt rolls back to the installed Phase 9 image'
	$keep = Get-Dm32UpdateManifest $p 'keep-from'
	$max = [int](Get-Dm32UpdateManifest $p 'update-sectors-max')
	Add-Check ($keep -eq '0x7A000' -and $max -eq 110) "SYSMGR_UPDATE_MANIFEST.txt keep-from $keep, update-sectors-max $max"
	$n = Get-Dm32P10PrepSectors $p
	Add-Check ($n -ge 1 -and $n -le $max) "PREP-SYSMGR-P10.txt update-sectors $n (1..$max)"
	$diff = Compare-Dm32Progmem $p.ExpectedSysmgr $p.ExpectedP10
	if ($null -eq $diff) {
		Add-Check $false "expected_sysmgr_progmem.bin and expected_p10_progmem.bin: both present and 1 MB"
	} else {
		$k = [Convert]::ToInt32($keep, 16)
		$low = @($diff | Where-Object { $_ -lt 0xC000 }).Count
		$high = @($diff | Where-Object { $_ -ge $k }).Count
		Add-Check ($low -eq 0) "expected program flash after the update: bootloader 0x0000..0xBFFF identical to the radio now ($low sector(s) differ)"
		Add-Check ($high -eq 0) ("expected program flash after the update: 0x{0:X}..0x100000 (empty sectors, codec slot 0xE8000) identical ({1} sector(s) differ)" -f $k, $high)
		Add-Check ($diff.Count -ge 1 -and $diff.Count -le $max -and $diff.Count -eq $n) "expected program flash after the update: $($diff.Count) sector(s) change, all in 0xC000..$keep (PREP says $n)"
	}
	return , $r.ToArray()
}

# What to do after an interrupted update or rollback (README.md, "Stop rules")
$Dm32P10InterruptedText = @"
Nothing at or above 0x7A000 was part of this write (--keep-from 0x7A000): the codec slot is intact. The application
area 0xC000..0x7A000 may be mixed: do NOT power the radio on normally. Radio OFF, then run the SAME script again (it
resumes), or roll back with Restore-Dm32SysmgrBaseline.ps1 -Emergency. Both work from a mixed application area.
"@
