# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
<#
.SYNOPSIS
Runs the Windows kits under Windows PowerShell 5.1 without a radio (CI job "windows-ps", or by hand on the lab PC):
every script parsed by PowerShell's own parser; the read-only and install guards; Test-Dm32CodecRuntime.ps1 and
Record-Dm32RfTest.ps1 end to end in their offline modes on the device-format fixtures; the codec approval check with
real logs those runs wrote. Nothing here opens a serial port or writes a radio.

.EXAMPLE
powershell -NoProfile -ExecutionPolicy Bypass -File tests\windows\Invoke-PsKitTests.ps1
#>
$ErrorActionPreference = 'Stop'
$repo = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$wk = Join-Path $repo 'hardware\windows-kit'
$ik = Join-Path $repo 'hardware\install-kit'
$fix = Join-Path $repo 'tests\tools\fixtures'
$tmp = Join-Path ([IO.Path]::GetTempPath()) ('dm32-pskit-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Force -Path (Join-Path $tmp 'logs') | Out-Null
$script:fails = 0
$script:count = 0

function T([bool]$ok, [string]$what) {
	$script:count++
	if ($ok) { Write-Host "[PASS] $what" } else { Write-Host "[FAIL] $what" -ForegroundColor Red; $script:fails++ }
}
function Run-Script([string]$file, [string[]]$arguments) {
	$out = & powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -File $file @arguments 2>&1 | ForEach-Object { "$_" }
	return [pscustomobject]@{ Code = $LASTEXITCODE; Out = $out; Text = ($out -join "`n") }
}
function Newest-Log([string]$pattern) {
	return (Get-ChildItem (Join-Path $tmp 'logs') -Filter $pattern | Sort-Object LastWriteTime | Select-Object -Last 1).FullName
}

Write-Host "PowerShell $($PSVersionTable.PSVersion) ($($PSVersionTable.PSEdition))"
T ($PSVersionTable.PSVersion.Major -eq 5 -and $PSVersionTable.PSVersion.Minor -eq 1) "Windows PowerShell 5.1"

# 1. every kit script parses, ASCII only
foreach ($f in (Get-ChildItem $wk, $ik -Filter *.ps1)) {
	$tokens = $null; $errors = $null
	[System.Management.Automation.Language.Parser]::ParseFile($f.FullName, [ref]$tokens, [ref]$errors) | Out-Null
	T ($errors.Count -eq 0) ("parse {0}{1}" -f $f.Name, $(if ($errors.Count) { ': ' + ($errors | ForEach-Object { "line $($_.Extent.StartLineNumber): $($_.Message)" }) -join '; ' } else { '' }))
	$bytes = [IO.File]::ReadAllBytes($f.FullName)
	T (-not ($bytes | Where-Object { $_ -gt 127 })) "ASCII $($f.Name)"
}

# 2. the guards, dot-sourced
. (Join-Path $ik 'Dm32Install.ps1')
$dbg = 'C:\dm32\RadioFoundry\tools\rfoundry_debug.py'
foreach ($ok in @(@('version'), @('diag'), @('view', '--section', 'tasks'), @('crash'))) {
	$r = $true; try { Assert-Dm32ReadOnly (@($dbg, '--port', 'COM4') + $ok) } catch { $r = $false }
	T $r "read-only guard allows: $($ok -join ' ')"
}
foreach ($bad in @(@('ptt'), @('key', 'ptt'), @('crash', 'clear'), @('reboot'), @('t3', 'setup'), @('wake'))) {
	$r = $false; try { Assert-Dm32ReadOnly (@($dbg, '--port', 'COM4') + $bad) } catch { $r = $true }
	T $r "read-only guard refuses: $($bad -join ' ')"
}
foreach ($bad in @('--force', '--replace-stage', '--write-q128', '--boot')) {
	$r = $false; try { Assert-Dm32InstallArgs @('x.py', 'COM4', $bad) } catch { $r = $true }
	T $r "install guard refuses $bad"
}
T ((Get-Dm32CodecManifest (Join-Path $ik 'CODEC_MANIFEST.txt') 'keep-below') -eq '0x77000') 'CODEC_MANIFEST keep-below 0x77000'
T ((Get-Dm32CodecManifest (Join-Path $ik 'CODEC_MANIFEST.txt') 'codec-id') -eq 'dm32-049') 'CODEC_MANIFEST codec-id dm32-049'

# 3. Test-Dm32CodecRuntime.ps1 offline on the device-format fixtures
$rt = Join-Path $wk 'Test-Dm32CodecRuntime.ps1'
$none = Join-Path $fix 'dm32-runtime-none.capture.txt'
$codec = Join-Path $fix 'dm32-runtime-codec.capture.txt'
$r = Run-Script $rt @('-Expect', 'none', '-PttUe', '-FromLog', $none, '-Root', $tmp)
T ($r.Code -eq 0 -and $r.Text -match 'RESULT: all checks PASS \(-Expect none, codec=absent;') "runtime: lab image without codec, codec=absent: PASS (exit $($r.Code))"
$newest = Newest-Log '*codec-runtime-none.log'
T ([bool](Test-Path ($newest -replace '\.log$', '.csv'))) 'runtime: CSV written'
$runtimeLog = Join-Path $tmp 'baseline-pass.log'      # kept apart: log names have one-second resolution
Copy-Item $newest $runtimeLog
$r = Run-Script $rt @('-Expect', 'codec', '-PttUe', '-FromLog', $codec, '-Root', $tmp)
T ($r.Code -eq 0) "runtime: codec image, codec=dm32-049: PASS (exit $($r.Code))"
$r = Run-Script $rt @('-Expect', 'codec', '-FromLog', $none, '-Root', $tmp)
$failRt = Join-Path $tmp 'codec-fail.log'
Copy-Item (Newest-Log '*codec-runtime-codec.log') $failRt
T ($r.Code -eq 1 -and $r.Text -match 'version codec=absent \(the codec expected: dm32-049\)') "runtime: codec=absent is not a codec (exit $($r.Code))"
$r = Run-Script $rt @('-Expect', 'none', '-FromLog', $codec, '-Root', $tmp)
T ($r.Code -eq 1) "runtime: a codec present fails -Expect none (exit $($r.Code))"
foreach ($case in @(@('codec=absent', 'codec=none'), @('codec=absent', 'codec=present'), @('tasks.free.audio=5820', 'x=1'),
		@('crash.valid=0', 'x=1'), @('fd wr 214 uo 0 ue 7', 'fd wr 214'), @('tx0 rf0 pa0 s0', 'tx2 rf0 pa0 s0'))) {
	$f = Join-Path $tmp ('case-' + [guid]::NewGuid().ToString('N') + '.log')
	[IO.File]::WriteAllText($f, ([IO.File]::ReadAllText($none)).Replace($case[0], $case[1]))
	$r = Run-Script $rt @('-Expect', 'none', '-FromLog', $f, '-Root', $tmp)
	T ($r.Code -eq 1) "runtime: '$($case[1])' in place of '$($case[0])' FAILS (exit $($r.Code))"
}
$r = Run-Script $rt @('-Expect', 'none', '-FromLog', (Join-Path $tmp 'no-such.log'), '-Root', $tmp)
T ($r.Code -eq 2) "runtime: no log: no verdict (exit $($r.Code))"

# 4. Record-Dm32RfTest.ps1 offline
$rf = Join-Path $wk 'Record-Dm32RfTest.ps1'
$rfCsv = Join-Path $fix 'dm32-rf-pass.csv'
$rfLog = Join-Path $fix 'dm32-rf-pass.capture.txt'
$r = Run-Script $rf @('-FromCsv', $rfCsv, '-FromLog', $rfLog, '-Root', $tmp)
T ($r.Code -eq 0 -and $r.Text -match 'RESULT: all 14 attempts PASS against an instrument \(VHF and UHF;') "rf: both bands complete: PASS (exit $($r.Code))"
$rfOut = Join-Path $tmp 'rf-pass.log'
Copy-Item (Newest-Log '*rf-test.log') $rfOut
$oneBand = Join-Path $tmp 'one-band.csv'
Get-Content $rfCsv | Where-Object { $_ -notmatch ',UHF,' } | Set-Content -Encoding ascii $oneBand
$r = Run-Script $rf @('-FromCsv', $oneBand, '-FromLog', $rfLog, '-Root', $tmp)
T ($r.Code -eq 1 -and $r.Text -match 'UHF baseline_a: MISSING') "rf: UHF missing: FAIL (exit $($r.Code))"
$inf = Join-Path $tmp 'inf.csv'
(Get-Content $rfCsv) -replace '^(attempt,VHF,PTT 5 s DMR,[^,]*,[^,]*,)[^,]*', '${1}-Infinity' | Set-Content -Encoding ascii $inf
$r = Run-Script $rf @('-FromCsv', $inf, '-FromLog', $rfLog, '-Root', $tmp)
T ($r.Code -eq 1) "rf: -Infinity is not a measurement (exit $($r.Code))"
$txLog = Join-Path $tmp 'tx.log'
[IO.File]::WriteAllText($txLog, ([IO.File]::ReadAllText($rfLog)).Replace('tx0 rf0', 'tx1 rf0'))
$r = Run-Script $rf @('-FromCsv', $rfCsv, '-FromLog', $txLog, '-Root', $tmp)
T ($r.Code -eq 1) "rf: a firmware TX counter above 0: FAIL (exit $($r.Code))"

# 5. the codec approval with the logs the runs above wrote
$p = Get-Dm32InstallPaths $tmp
$sha = '658c180f9d202866fa79b770952d4b52bcbe8c7f783f5b7d6589fb5dd43377b1'
function Write-Approval([string]$rfFile, [string]$rtFile, [string]$date) {
	@("image-sha256: $sha", 'approved-by: test', "date: $date", 'site: test', 'rf-monitor: test', 'go-no-go: all gates GO',
		'codec-source: test', "rf-before: $rfFile", "runtime-before: $rtFile") | Set-Content -Encoding ascii $p.CodecApproval
}
$today = Get-Date -Format 'yyyy-MM-dd'
Write-Approval $rfOut $runtimeLog $today
$why = Test-Dm32CodecApproval $p $sha
T ($why -eq '') "approval: complete with PASS logs of both bands and the baseline ('$why')"
$oldRf = Join-Path $tmp 'old-rf.log'
'RESULT: all 9 attempts PASS against an instrument (positive control 40 dB).' | Set-Content -Encoding ascii $oldRf
Write-Approval $oldRf $runtimeLog $today
T ((Test-Dm32CodecApproval $p $sha) -match '^rf-before') 'approval: an old one-band RF log is refused'
Write-Approval $rfOut $failRt $today
T ((Test-Dm32CodecApproval $p $sha) -match '^runtime-before') 'approval: a runtime log that is not the PASS baseline is refused'
Write-Approval $rfOut $runtimeLog ((Get-Date).AddDays(-20).ToString('yyyy-MM-dd'))
T ((Test-Dm32CodecApproval $p $sha) -match '14 days') 'approval: an old date is refused'
T ((Test-Dm32CodecApproval $p ('0' * 64)) -eq 'it names another image') 'approval: another image is refused'

Remove-Item -Recurse -Force $tmp
Write-Host ''
if ($script:fails -eq 0) { Write-Host "RESULT: all $script:count PowerShell kit tests PASS"; exit 0 }
Write-Host "RESULT: $script:fails of $script:count FAILED"
exit 1
