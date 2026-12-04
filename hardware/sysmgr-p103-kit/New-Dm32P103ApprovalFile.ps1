# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
<#
.SYNOPSIS
Writes the Phase 10.3 flash approval C:\dm32\logs\FLASH-APPROVAL-P103.txt from the owner's own answers and evidence, one
"key: value" per line, ASCII, Windows line ends: no Notepad formatting problems (joined lines, UTF-16, a BOM, a wrong
SHA-256 typed by hand). Or, with -Check, explains what is wrong with an existing approval file. Never touches the radio.

.DESCRIPTION
The helper does not decide anything and never makes evidence. It only:
  - takes image-sha256 from PREP-SYSMGR-P103.txt (and checks the update image file has it) and rollback-image-sha256
    (the installed Phase 10 image) from SYSMGR_P103_MANIFEST.txt, so neither is typed;
  - checks the evidence files the owner names exist and say PASS: -RfLog an all-PASS FULL Record-Dm32RfTest.ps1 log
    (without -Quick) of both bands with their positive controls and firmware TX counters 0; a QUICK RF REGRESSION log
    is refused; -RuntimeLog a PASS of Test-Dm32CodecRuntime.ps1 -Expect codec run live on the radio with the
    installed Phase 10 image (its log holds the radio's version answer, git=928a40b9; a -FromLog re-evaluation is
    refused); -ProfileExport an Export-Dm32Profiles.ps1 file whose Phase 9 check is not a hazard (the secondary
    recovery). Any of them missing or not PASS: nothing is written;
  - takes the owner's name, the site, the RF monitor and the go/no-go from the owner: -GoNoGo must be typed exactly
    'all gates GO' (GO_NO_GO.md), it is never filled in;
  - writes the file only when it does not exist (-Replace to write a new one; the old one is kept as .old), then reads
    it back through the same check Install-Dm32P103Image.ps1 uses.
-Check FILE: reads an approval file as the installer does and reports, line by line, its encoding, its line ends, the
keys found, and why it is refused.

.EXAMPLE
.\New-Dm32P103ApprovalFile.ps1 -ApprovedBy 'Owner Name' -Site 'Lab, Building 2' -RfMonitor 'SDR on 145-146 and 435-440 MHz' -RfLog C:\dm32\logs\20261210-090000-rf-test.log -RuntimeLog C:\dm32\logs\20261210-091500-codec-runtime-codec.log -ProfileExport C:\dm32\profiles\20261210-092000-before-p103.json -GoNoGo 'all gates GO'
.\New-Dm32P103ApprovalFile.ps1 -Check C:\dm32\logs\FLASH-APPROVAL-P103.txt
#>
[CmdletBinding(DefaultParameterSetName = 'Write')]
param(
	[Parameter(Mandatory, ParameterSetName = 'Write')][string]$ApprovedBy,
	[Parameter(Mandatory, ParameterSetName = 'Write')][string]$Site,
	[Parameter(Mandatory, ParameterSetName = 'Write')][string]$RfMonitor,
	[Parameter(Mandatory, ParameterSetName = 'Write')][string]$RfLog,
	[Parameter(Mandatory, ParameterSetName = 'Write')][string]$RuntimeLog,
	[Parameter(Mandatory, ParameterSetName = 'Write')][string]$ProfileExport,
	[Parameter(Mandatory, ParameterSetName = 'Write')][string]$GoNoGo,
	[Parameter(ParameterSetName = 'Write')][string]$Date = (Get-Date -Format 'yyyy-MM-dd'),
	[Parameter(ParameterSetName = 'Write')][string]$Note = '',
	[Parameter(ParameterSetName = 'Write')][switch]$Replace,
	[Parameter(Mandatory, ParameterSetName = 'Check')][string]$Check,
	[string]$Root = 'C:\dm32'
)
. "$PSScriptRoot\Dm32SysmgrP103.ps1"
$p = Get-Dm32P103Paths $Root
$log = New-Dm32Log 'p103-approval' $Root

if ($PSCmdlet.ParameterSetName -eq 'Check') {
	if (-not (Test-Path $Check)) { Write-Dm32Log $log "[FAIL] no file $Check"; exit 1 }
	$bytes = [IO.File]::ReadAllBytes($Check)
	$enc = if ($bytes.Length -ge 2 -and (($bytes[0] -eq 0xFF -and $bytes[1] -eq 0xFE) -or ($bytes[0] -eq 0xFE -and $bytes[1] -eq 0xFF))) { 'UTF-16 (Notepad "Unicode")' }
		elseif ($bytes.Length -ge 3 -and $bytes[0] -eq 0xEF -and $bytes[1] -eq 0xBB -and $bytes[2] -eq 0xBF) { 'UTF-8 with BOM' }
		elseif (@($bytes | Where-Object { $_ -gt 127 }).Count -gt 0) { 'not ASCII' } else { 'ASCII' }
	$crlf = 0; $lf = 0; $cr = 0
	for ($i = 0; $i -lt $bytes.Length; $i++) {
		if ($bytes[$i] -eq 13) { if ($i + 1 -lt $bytes.Length -and $bytes[$i + 1] -eq 10) { $crlf++; $i++ } else { $cr++ } }
		elseif ($bytes[$i] -eq 10) { $lf++ }
	}
	Write-Dm32Log $log "file: $Check ($($bytes.Length) bytes), encoding: $enc, line ends: $crlf CRLF, $lf LF, $cr CR alone"
	$n = 0
	foreach ($l in (Get-Content $Check)) {
		$n++
		if ($l -match '^\s*([a-z0-9-]+)\s*:\s*(.*?)\s*$') {
			$k = $Matches[1]
			$joined = $Matches[2] -match '\s[a-z0-9-]+:\s'
			Write-Dm32Log $log ("  line {0}: {1}{2}" -f $n, $k, $(if ($joined) { '   <- holds another "key:" too: two lines joined into one?' } else { '' }))
		} elseif ($l.Trim()) {
			Write-Dm32Log $log "  line ${n}: not a 'key: value' line: $l"
		}
	}
	$sha = Get-Dm32P103PrepSha $p
	$q = $p.PSObject.Copy()
	$q.P103Approval = (Resolve-Path $Check).Path
	$why = if ($sha) { Test-Dm32P103Approval $q $sha } else { 'PREP-SYSMGR-P103.txt is missing or failed: no update image to check the approval against (New-Dm32P103Image.ps1)' }
	if ($q.P103Approval -ne $p.P103Approval) { Write-Dm32Log $log "[INFO] the installer reads $($p.P103Approval), not this path" }
	if ($why) { Write-Dm32Log $log "RESULT: REFUSED: $why"; exit 1 }
	Write-Dm32Log $log 'RESULT: the installer accepts this approval'
	exit 0
}

$why = @()
foreach ($kv in @(@('ApprovedBy', $ApprovedBy), @('Site', $Site), @('RfMonitor', $RfMonitor))) {
	$v = $kv[1]
	if ([string]::IsNullOrWhiteSpace($v) -or $v -match '[\r\n]' -or $v -match '^(test|todo|tbd|x+|-|n/?a|\.+)$') {
		$why += "-$($kv[0]): a real value on one line is needed (got '$v')"
	}
	if ($v -match '[^\x20-\x7E]') { $why += "-$($kv[0]): ASCII only (write a name in Latin letters)" }
}
if ($GoNoGo -cne 'all gates GO') { $why += "-GoNoGo must be typed exactly 'all gates GO' after the go/no-go review (GO_NO_GO.md)" }
$d = [datetime]::MinValue
if (-not [datetime]::TryParseExact($Date, 'yyyy-MM-dd', $null, 'None', [ref]$d)) { $why += "-Date $Date is not yyyy-MM-dd" }
elseif ($d.Date -gt (Get-Date).Date -or ((Get-Date).Date - $d.Date).TotalDays -gt 14) { $why += "-Date $Date is in the future or more than 14 days old" }
if ($Note -match '[\r\n]' -or $Note -match '[^\x20-\x7E]') { $why += '-Note: one ASCII line' }

$sha = Get-Dm32P103PrepSha $p
if (-not $sha) { $why += 'PREP-SYSMGR-P103.txt is missing or failed: run New-Dm32P103Image.ps1 first' }
elseif (-not (Test-Path $p.P103CodecImage) -or (Get-Dm32Sha256 $p.P103CodecImage) -ne $sha) { $why += 'the update image is missing or not the one PREP-SYSMGR-P103.txt checked' }
$rb = (Get-Dm32P103Manifest $p 'baseline-merged-sha256').ToUpper()
$files = @{}
foreach ($kv in @(@('RfLog', $RfLog), @('RuntimeLog', $RuntimeLog), @('ProfileExport', $ProfileExport))) {
	if (-not (Test-Path -PathType Leaf $kv[1])) { $why += "-$($kv[0]): no file $($kv[1])"; continue }
	$full = (Resolve-Path $kv[1]).Path
	if ($full -match '[^\x20-\x7E]') { $why += "-$($kv[0]): the path $full is not ASCII: move the file to C:\dm32\logs" }
	$files[$kv[0]] = $full
}
if ($files.ContainsKey('RfLog') -and -not (Select-String -Quiet -Pattern $Dm32RfPassPattern $files['RfLog'])) {
	$why += "-RfLog $($files['RfLog']) is not an all-PASS FULL RF measurement of both bands with their positive controls and firmware TX counters 0 (Record-Dm32RfTest.ps1 without -Quick; a QUICK RF REGRESSION is not evidence)"
}
if ($files.ContainsKey('RuntimeLog')) {
	$rtWhy = Test-Dm32P103RuntimeLog $p $files['RuntimeLog']
	if ($rtWhy) { $why += "-RuntimeLog $rtWhy" }
}
if ($files.ContainsKey('ProfileExport')) {
	$c = Test-Dm32ProfileCompat $p $log $files['ProfileExport']
	if ($c.Code -gt 1) { $why += "-ProfileExport $($files['ProfileExport']): rollback check exit $($c.Code) (a hazard or not an export)" }
}
if ((Test-Path $p.P103Approval) -and -not $Replace) { $why += "$($p.P103Approval) exists: -Replace to write a new one (the old one is kept as .old)" }
if ($why.Count -gt 0) {
	foreach ($w in $why) { Write-Dm32Log $log "[REFUSED] $w" }
	Write-Dm32Log $log 'No approval file was written.'
	Write-Dm32Log $log "Log: $log"
	exit 1
}

$lines = @(
	'# DM32-Trunking Phase 10.3 flash approval (written by New-Dm32P103ApprovalFile.ps1 from the owner''s answers)',
	"image-sha256: $($sha.ToLower())",
	"rollback-image-sha256: $($rb.ToLower())",
	"approved-by: $ApprovedBy",
	"date: $Date",
	"site: $Site",
	"rf-monitor: $RfMonitor",
	"go-no-go: $GoNoGo",
	"rf-before: $($files['RfLog'])",
	"runtime-before: $($files['RuntimeLog'])",
	"profile-export: $($files['ProfileExport'])"
)
if ($Note) { $lines += "note: $Note" }
New-Item -ItemType Directory -Force -Path (Split-Path $p.P103Approval) | Out-Null
if (Test-Path $p.P103Approval) { Copy-Item -Force $p.P103Approval ($p.P103Approval + '.old') }
$tmp = $p.P103Approval + '.new'
[IO.File]::WriteAllText($tmp, (($lines -join "`r`n") + "`r`n"), (New-Object System.Text.ASCIIEncoding))
Move-Item -Force $tmp $p.P103Approval
$back = Test-Dm32P103Approval $p $sha
foreach ($l in $lines) { Write-Dm32Log $log "  $l" }
if ($back) {
	Write-Dm32Log $log "[FAIL] read back: $back"
	exit 1
}
Write-Dm32Log $log "[OK] $($p.P103Approval) written ($($lines.Count) lines, ASCII, CRLF) and accepted by the installer's check"
Write-Dm32Log $log 'Next: Test-Dm32P103Ready.ps1'
Write-Dm32Log $log "Log: $log"
exit 0
