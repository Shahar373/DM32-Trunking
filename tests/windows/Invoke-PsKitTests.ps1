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
$lk = Join-Path $repo 'hardware\lab-kit'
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
	# a refusal may come on the child's stderr (a parameter that fails validation): collect it, judge the exit code
	$ErrorActionPreference = 'Continue'
	$out = & powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -File $file @arguments 2>&1 | ForEach-Object { "$_" }
	return [pscustomobject]@{ Code = $LASTEXITCODE; Out = $out; Text = ($out -join "`n") }
}
function Newest-Log([string]$pattern) {
	return (Get-ChildItem (Join-Path $tmp 'logs') -Filter $pattern | Sort-Object LastWriteTime | Select-Object -Last 1).FullName
}

Write-Host "PowerShell $($PSVersionTable.PSVersion) ($($PSVersionTable.PSEdition))"
T ($PSVersionTable.PSVersion.Major -eq 5 -and $PSVersionTable.PSVersion.Minor -eq 1) "Windows PowerShell 5.1"

# 1. every kit script parses, ASCII only
foreach ($f in (Get-ChildItem $wk, $ik, $lk -Filter *.ps1)) {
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

# 4b. Record-Dm32RfTest.ps1 -Quick (the QUICK RF REGRESSION, 4 attempts), offline on a synthetic quick record
$rfQuickCsv = Join-Path $fix 'dm32-rf-quick.csv'
Start-Sleep -Milliseconds 1100
$r = Run-Script $rf @('-Quick', '-FromCsv', $rfQuickCsv, '-FromLog', $rfLog, '-Root', $tmp)
T ($r.Code -eq 0 -and $r.Text -match 'RESULT: QUICK RF REGRESSION PASS: 4 attempts' -and $r.Text -match 'NOT a full RF validation') "rf -Quick: the 4 attempts PASS as a QUICK RF REGRESSION (exit $($r.Code))"
T ($r.Text -match 'RF MODE: QUICK' -and $r.Text -match 'omitted on both bands: SMS send, Emergency key, Radio check or call alert, PTT while receiving a DMR call, Power off and on twice') 'rf -Quick: the log says QUICK and lists what is omitted'
$quickOut = Join-Path $tmp 'rf-quick-pass.log'
Copy-Item (Newest-Log '*rf-quick.log') $quickOut
T (-not (Select-String -Quiet -Pattern 'RESULT: all \d+ attempts PASS' $quickOut)) 'rf -Quick: its log never holds the FULL result line'
$r = Run-Script $rf @('-FromCsv', $rfQuickCsv, '-FromLog', $rfLog, '-Root', $tmp)
T ($r.Code -eq 1 -and $r.Text -match 'FULL RF measurement \(mode row: QUICK\)' -and $r.Text -notmatch 'RESULT: all \d+ attempts PASS') "rf: a QUICK record re-evaluated as FULL: FAIL (exit $($r.Code))"
$r = Run-Script $rf @('-Quick', '-FromCsv', $rfCsv, '-FromLog', $rfLog, '-Root', $tmp)
T ($r.Code -eq 1 -and $r.Text -match 'QUICK RF REGRESSION \(mode row: MISSING') "rf -Quick: a FULL record is not a quick one (exit $($r.Code))"
$noMode = Join-Path $tmp 'quick-nomode.csv'
Get-Content $rfQuickCsv | Where-Object { $_ -notmatch '^mode,' } | Set-Content -Encoding ascii $noMode
$r = Run-Script $rf @('-Quick', '-FromCsv', $noMode, '-FromLog', $rfLog, '-Root', $tmp)
T ($r.Code -eq 1) "rf -Quick: a record without its QUICK mode row: FAIL (exit $($r.Code))"
$qMiss = Join-Path $tmp 'quick-miss.csv'
Get-Content $rfQuickCsv | Where-Object { $_ -notmatch '^attempt,UHF,PTT 5 s DMR,' } | Set-Content -Encoding ascii $qMiss
$r = Run-Script $rf @('-Quick', '-FromCsv', $qMiss, '-FromLog', $rfLog, '-Root', $tmp)
T ($r.Code -eq 1 -and $r.Text -match 'UHF: PTT 5 s DMR: MISSING') "rf -Quick: UHF DMR PTT missing: FAIL (exit $($r.Code))"
$qCtl = Join-Path $tmp 'quick-control.csv'
(Get-Content $rfQuickCsv) -replace '^control,VHF,,,,[^,]*', 'control,VHF,,,,-100.0' | Set-Content -Encoding ascii $qCtl
$r = Run-Script $rf @('-Quick', '-FromCsv', $qCtl, '-FromLog', $rfLog, '-Root', $tmp)
T ($r.Code -eq 1 -and $r.Text -match 'VHF positive control') "rf -Quick: a weak positive control: FAIL (exit $($r.Code))"
$r = Run-Script $rf @('-Quick', '-FromCsv', $rfQuickCsv, '-FromLog', $txLog, '-Root', $tmp)
T ($r.Code -eq 1 -and $r.Text -match 'QUICK RF REGRESSION FAIL') "rf -Quick: a firmware TX counter above 0: FAIL (exit $($r.Code))"
$r = Run-Script $rf @('-Quick', '-Tier3Band', 'VHF', '-FromCsv', $rfQuickCsv, '-FromLog', $rfLog, '-Root', $tmp)
T ($r.Code -eq 2 -and $r.Text -match 'Tier3Band is a FULL-mode attempt') "rf -Quick: -Tier3Band refused (exit $($r.Code))"
$r = Run-Script $rf @('-Quick', '-FromCsv', (Join-Path $tmp 'no-such.csv'), '-FromLog', $rfLog, '-Root', $tmp)
T ($r.Code -eq 2 -and $r.Text -match 'QUICK RF REGRESSION FAIL \(no verdict\)') "rf -Quick: no CSV: no verdict (exit $($r.Code))"

# 4c. Record-Dm32RfTest.ps1 LIVE, QUICK and FULL: the operator's answers by a replaced Read-Host, the firmware's diag
# from a fake debug tool answering from the RF fixture (no port; nothing can transmit or be written)
$fakeTools = Join-Path $tmp 'RadioFoundry\tools'
New-Item -ItemType Directory -Force -Path $fakeTools | Out-Null
Copy-Item (Join-Path $repo 'tests\windows\fake\rfoundry_debug.py') (Join-Path $fakeTools 'rfoundry_debug.py')
$env:DM32_FAKE_CAPTURE = $rfLog
function Run-Answered([string]$params, [string[]]$answers) {
	Start-Sleep -Milliseconds 1100
	$env:DM32_TEST_ANSWERS = $answers -join '|'
	$cmd = "`$global:__a = @(`$env:DM32_TEST_ANSWERS -split '\|'); `$global:__i = 0; " +
		"function global:Read-Host { param([string]`$Prompt) if (`$global:__i -ge `$global:__a.Count) { throw 'TEST: no more answers' }; " +
		"`$v = `$global:__a[`$global:__i]; `$global:__i++; Write-Host (`$Prompt + ' <- ' + `$v); return `$v }; " +
		"& '$rf' $params -Root '$tmp'; exit `$LASTEXITCODE"
	$enc = [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes($cmd))
	$ErrorActionPreference = 'Continue'
	$out = & powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -EncodedCommand $enc 2>&1 | ForEach-Object { "$_" }
	return [pscustomobject]@{ Code = $LASTEXITCODE; Out = $out; Text = ($out -join "`n") }
}
function Attempt([string]$peak, [string]$new) { return @('', '', $peak, $new, 'y', '') }
$setup = @('SDR, RBW 10 kHz, 40 dB, 1 m', 'NaN', '-112.0', '-58.5', '-109.5', '-61.0', '-104.0', '-101.5')
$quickAns = $setup + (Attempt '-102.5' '-103.5') + (Attempt '-102.5' '-103.5') + (Attempt '-100.0' '-101.0') + (Attempt '-100.0' '-101.0')
$r = Run-Answered '-Port COM9 -Quick' $quickAns
$qLog = Newest-Log '*rf-quick.log'
$qCsv = $qLog -replace '\.log$', '.csv'
T ($r.Code -eq 0 -and $r.Text -match 'RESULT: QUICK RF REGRESSION PASS: 4 attempts') "rf -Port -Quick (live path): PASS (exit $($r.Code))"
$order = @(Get-Content $qCsv | Where-Object { $_ -match '^attempt,' } | ForEach-Object { ($_ -split ',')[1] + ' ' + ($_ -split ',')[2] })
T (($order -join ';') -eq 'VHF PTT 5 s FM;VHF PTT 5 s DMR;UHF PTT 5 s FM;UHF PTT 5 s DMR') "rf -Port -Quick: exactly the 4 attempts, in order ($($order -join '; '))"
T ((Get-Content $qCsv)[0] -eq 'kind,band,item,start,end,level_dbm,new_line_dbm,refused,note' -and (Get-Content $qCsv)[1] -match '^mode,,QUICK,') 'rf -Port -Quick: the CSV keeps its columns and says QUICK'
T ((Select-String -Quiet -SimpleMatch 'RF MODE: QUICK' $qLog) -and (Select-String -Quiet -Pattern 'baseline A .* positive control' $qLog) -and (Select-String -Quiet -Pattern '^\s+radio rssi .* tx 0ms' $qLog)) 'rf -Port -Quick: the log holds QUICK, the baselines and controls, and the firmware diag'
T ($r.Text -match 'a level in dBm between -200 and 30') 'rf -Port -Quick: a NaN level is asked again'
$liveQuick = Join-Path $tmp 'rf-quick-live.log'
Copy-Item $qLog $liveQuick
$hotAns = $setup + (Attempt '-80.0' '-103.5')
$r = Run-Answered '-Port COM9 -Quick' $hotAns
$hotCsv = (Newest-Log '*rf-quick.log') -replace '\.log$', '.csv'
T ($r.Code -eq 1 -and $r.Text -match 'STOP: a possible emission' -and $r.Text -match 'QUICK RF REGRESSION FAIL' -and @(Get-Content $hotCsv | Where-Object { $_ -match '^attempt,' }).Count -eq 1) "rf -Port -Quick: an emission stops the set at once, FAIL (exit $($r.Code))"
$weakAns = @('SDR, RBW 10 kHz, 40 dB, 1 m', '-112.0', '-100.0', '-109.5', '-61.0')
$r = Run-Answered '-Port COM9 -Quick' $weakAns
T ($r.Code -eq 1 -and $r.Text -match 'VHF positive control only' -and $r.Text -match 'QUICK RF REGRESSION FAIL') "rf -Port -Quick: a weak positive control proves nothing, FAIL (exit $($r.Code))"
$fullAns = $setup
foreach ($i in 1..7) { $fullAns += (Attempt '-102.5' '-103.5') }
foreach ($i in 1..7) { $fullAns += (Attempt '-100.0' '-101.0') }
$r = Run-Answered '-Port COM9' $fullAns
$fLog = Newest-Log '*rf-test.log'
T ($r.Code -eq 0 -and $r.Text -match 'RESULT: all 14 attempts PASS against an instrument \(VHF and UHF;' -and (Select-String -Quiet -SimpleMatch 'RF MODE: FULL' $fLog)) "rf -Port (FULL, the default, live path): all 14 attempts PASS (exit $($r.Code))"
T ((Get-Content ($fLog -replace '\.log$', '.csv'))[1] -match '^mode,,FULL,' -and @(Get-Content ($fLog -replace '\.log$', '.csv') | Where-Object { $_ -match '^attempt,' }).Count -eq 14) 'rf -Port (FULL): the CSV says FULL, 14 attempts'
$liveFull = Join-Path $tmp 'rf-full-live.log'
Copy-Item $fLog $liveFull
Remove-Item Env:\DM32_FAKE_CAPTURE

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
Write-Approval $quickOut $runtimeLog $today
T ((Test-Dm32CodecApproval $p $sha) -match '^rf-before') 'approval: a QUICK RF REGRESSION log is refused (rf-before needs FULL)'
Write-Approval $liveQuick $runtimeLog $today
T ((Test-Dm32CodecApproval $p $sha) -match '^rf-before') 'approval: a live QUICK RF REGRESSION log is refused'
Write-Approval $liveFull $runtimeLog $today
T ((Test-Dm32CodecApproval $p $sha) -eq '') 'approval: a live FULL log is accepted as before'
. (Join-Path $repo 'hardware\sysmgr-update-kit\Dm32SysmgrUpdate.ps1')
T (-not (Select-String -Quiet -Pattern $Dm32RfPassPattern $quickOut) -and -not (Select-String -Quiet -Pattern $Dm32RfPassPattern $liveQuick) -and (Select-String -Quiet -Pattern $Dm32RfPassPattern $liveFull)) 'Phase 10 approval pattern: QUICK refused, FULL accepted'
Write-Approval $rfOut $failRt $today
T ((Test-Dm32CodecApproval $p $sha) -match '^runtime-before') 'approval: a runtime log that is not the PASS baseline is refused'
Write-Approval $rfOut $runtimeLog ((Get-Date).AddDays(-20).ToString('yyyy-MM-dd'))
T ((Test-Dm32CodecApproval $p $sha) -match '14 days') 'approval: an old date is refused'
T ((Test-Dm32CodecApproval $p ('0' * 64)) -eq 'it names another image') 'approval: another image is refused'

# 6. the lab kit offline (research/29g): signals and verify on two cases, read-only collection from a fake debug tool
# that also serves identities (all dropped), the before/after comparison, the bench plan's approval gate
$lab = Join-Path $lk 'Invoke-Dm32Lab.ps1'
$r = Run-Script $lab @('-Action', 'matrix', '-Root', $tmp)
T ($r.Code -eq 0 -and $r.Text -match 'P12') "lab: matrix (exit $($r.Code))"
$r = Run-Script $lab @('-Action', 'signals', '-Case', 'S1,S2', '-Root', $tmp)
T ($r.Code -eq 0 -and (Test-Path (Join-Path $tmp 'lab\signals\S2.cs16'))) "lab: signals for S1 and S2 (exit $($r.Code))"
$r = Run-Script $lab @('-Action', 'verify', '-Root', $tmp)
T ($r.Code -eq 0 -and $r.Text -match 'verify \(SIMULATION\): \d+ PASS, 0 FAIL') "lab: verify offline, all PASS (exit $($r.Code))"
Copy-Item -Force (Join-Path $repo 'tests\windows\fake\rfoundry_debug_lab.py') (Join-Path $fakeTools 'rfoundry_debug.py')
$env:DM32_FAKE_LAB_LOG = Join-Path $tmp 'lab-calls.log'
$env:DM32_FAKE_LAB_N = '0'
$r = Run-Script $lab @('-Action', 'collect', '-Port', 'COM9', '-Label', 'before', '-EverySeconds', '0', '-Root', $tmp)
T ($r.Code -eq 0) "lab: collect before (exit $($r.Code))"
$env:DM32_FAKE_LAB_N = '1'
$r = Run-Script $lab @('-Action', 'collect', '-Port', 'COM9', '-Label', 'after', '-EverySeconds', '0', '-Root', $tmp)
T ($r.Code -eq 0) "lab: collect after (exit $($r.Code))"
$runs = Join-Path $tmp 'lab\runs'
$snap = [IO.File]::ReadAllText((Join-Path $runs 'after.json')) + [IO.File]::ReadAllText((Join-Path $runs 'after.csv'))
T ($snap -match 't3rx.crc_ok' -and $snap -notmatch '8c05|9990001|451000000|0x1234|last_res|own_id|syscode') 'lab: the snapshot keeps counters and drops identity, frequency and residual keys'
T (-not (Get-Content $env:DM32_FAKE_LAB_LOG | Where-Object { ($_ -split ' ')[2] -ne 'view' })) 'lab: collect ran only "view"'
$r = Run-Script $lab @('-Action', 'compare', '-Case', 'P1', '-Before', (Join-Path $runs 'before.json'), '-After', (Join-Path $runs 'after.json'), '-Root', $tmp)
T ($r.Code -eq 3 -and $r.Text -match 'INCONCLUSIVE') "lab: compare over a few seconds is INCONCLUSIVE, never PASS (exit $($r.Code))"
$env:DM32_FAKE_LAB_TX = '1'
$r = Run-Script $lab @('-Action', 'collect', '-Port', 'COM9', '-Label', 'after-tx', '-EverySeconds', '0', '-Root', $tmp)
$r = Run-Script $lab @('-Action', 'compare', '-Case', 'P1', '-Before', (Join-Path $runs 'before.json'), '-After', (Join-Path $runs 'after-tx.json'), '-Root', $tmp)
T ($r.Code -eq 1 -and $r.Text -match 'FAIL\s+AC7_zero_tx') "lab: a transmit indicator FAILS AC7 (exit $($r.Code))"
Remove-Item Env:\DM32_FAKE_LAB_TX
# Phase 10.9: a debug tool without the overlay's section names reads them from the full walk, and says so
$env:DM32_FAKE_LAB_TOOL = 'upstream'
$r = Run-Script $lab @('-Action', 'collect', '-Port', 'COM9', '-Label', 'walk', '-EverySeconds', '0', '-Root', $tmp)
$w = Get-Content -Raw (Join-Path $runs 'walk.json') | ConvertFrom-Json
T ($r.Code -eq 0 -and $w.availability.dmr_rx -eq 'walk' -and $w.diag.'t3m.diag' -eq '5') "lab: an upstream debug tool falls back to the full view walk (exit $($r.Code))"
T (-not (Get-Content $env:DM32_FAKE_LAB_LOG | Where-Object { ($_ -split ' ')[2] -ne 'view' })) 'lab: the walk is still only "view"'
Remove-Item Env:\DM32_FAKE_LAB_TOOL
$env:DM32_FAKE_LAB_FW = 'p103'
$r = Run-Script $lab @('-Action', 'collect', '-Port', 'COM9', '-Label', 'p103', '-EverySeconds', '0', '-Root', $tmp)
T ($r.Code -eq 0 -and $r.Text -match 'no t3m.diag') "lab: an image before patch 0011 is named as such (exit $($r.Code))"
Remove-Item Env:\DM32_FAKE_LAB_FW, Env:\DM32_FAKE_LAB_N, Env:\DM32_FAKE_LAB_LOG
# AC0: the Phase 10.9 RF reference figures are not a bench to judge the radio with
$ref = Join-Path $tmp 'reference.json'
Set-Content -Encoding ascii -Path $ref -Value '{"bursts": {"crc_checked": 332, "crc_ok": 310}, "levels": {"offset_hz": -3911.1, "offset_levels": -6.0357, "deviation_scale": 0.9906, "outer_inner_ratio": 2.993, "mer_db": 15.01}}'
$r = Run-Script $lab @('-Action', 'reference', '-Analysis', $ref, '-FreqHz', '446000000', '-Root', $tmp)
T ($r.Code -eq 1 -and $r.Text -match 'NOT_READY' -and $r.Text -match 'offset-hz \+3911') "lab: reference gate NOT_READY on the 10.9 figures, suggests +3911 Hz (exit $($r.Code))"
$r = Run-Script $lab @('-Action', 'report', '-Root', $tmp)
T ($r.Code -eq 0 -and (Test-Path (Join-Path $runs 'lab-report.csv'))) "lab: report (exit $($r.Code))"
$r = Run-Script $lab @('-Action', 'collect', '-Label', 'x', '-Root', $tmp)
T ($r.Code -eq 2) "lab: collect without -Port refused (exit $($r.Code))"
$r = Run-Script $lab @('-Action', 'collect', '-Port', 'COM9;x', '-Label', 'x', '-Root', $tmp)
T ($r.Code -ne 0 -and $r.Text -match "Port") "lab: a malformed -Port refused (exit $($r.Code))"
$ap = Join-Path $tmp 'approval.json'
'{}' | Set-Content -Encoding ascii $ap
$r = Run-Script $lab @('-Action', 'bench-plan', '-Case', 'P1', '-Approval', $ap, '-Root', $tmp)
T ($r.Code -eq 2 -and $r.Text -match 'REFUSED') "lab: bench-plan without a complete approval refused (exit $($r.Code))"
('{"approved_by": "test", "date": "' + (Get-Date -Format 'yyyy-MM-dd') + '", "bench_id": "CI", "lab_frequency_hz": 451000000, "frequency_authority": "test", "attenuation_db_at_dm32": 70, "isolated": true, "dm32_antenna_port_into_power_attenuator": true, "dm32_firmware_sha256": "' + ('ab' * 32) + '", "cases": ["P1"]}') | Set-Content -Encoding ascii $ap
$r = Run-Script $lab @('-Action', 'bench-plan', '-Case', 'P1', '-Approval', $ap, '-Root', $tmp)
T ($r.Code -eq 0 -and $r.Text -match 'runs and keys nothing') "lab: bench-plan prints the steps of an approved case (exit $($r.Code))"

Remove-Item -Recurse -Force $tmp
Write-Host ''
if ($script:fails -eq 0) { Write-Host "RESULT: all $script:count PowerShell kit tests PASS"; exit 0 }
Write-Host "RESULT: $script:fails of $script:count FAILED"
exit 1
