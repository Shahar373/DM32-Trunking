# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
<#
.SYNOPSIS
Runs the Phase 10 update kit (hardware\sysmgr-update-kit) end to end under Windows PowerShell 5.1 against an EMULATED
radio, in a synthetic C:\dm32 tree under %TEMP% (CI job "windows-ps"). Success and failure paths: preparation,
readiness, the approval helper and malformed approval files, missing files, wrong hashes, the update, the update
interrupted and resumed, the 110-sector limit, the program flash check, the run-time check, the profile check before
a rollback, the rollback, the rollback interrupted and resumed, the emergency rollback from a mixed flash.

.DESCRIPTION
Nothing here opens a serial port or can reach a radio. tests\windows\make_update_world.py makes every file: random
stand-in images, a random codec in the NRF-049 layout, a random backup and data flash, manifests naming THOSE
files. tests\windows\fake\dm32-stubtool.py runs the real front end and upstream's real stubtool.main against
upstream's FakeRadio, whose flash is kept in files; fake\dm32-t3-export.py answers CPKV GET from synthetic profiles.
The RF and run-time evidence are logs the real kit scripts write from the repository's reconstructed fixtures, in the
temporary tree only. The typed confirmations (WRITE xxxxxxxx, ROLLBACK xxxxxxxx) are given by replacing Read-Host in
a child PowerShell; everything else runs unchanged.

.EXAMPLE
powershell -NoProfile -ExecutionPolicy Bypass -File tests\windows\Invoke-SysmgrUpdateTests.ps1
#>
$ErrorActionPreference = 'Stop'
$repo = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$fix = Join-Path $repo 'tests\tools\fixtures'
$root = Join-Path ([IO.Path]::GetTempPath()) ('dm32-p10-' + [guid]::NewGuid().ToString('N').Substring(0, 8))
$kit = Join-Path $root 'DM32-Trunking\hardware\sysmgr-update-kit'
$wk = Join-Path $root 'DM32-Trunking\hardware\windows-kit'
$logs = Join-Path $root 'logs'
$fake = Join-Path $root 'fake'
$fw = Join-Path $root 'fw'
$script:fails = 0
$script:count = 0

function T([bool]$ok, [string]$what) {
	$script:count++
	if ($ok) { Write-Host "[PASS] $what" } else { Write-Host "[FAIL] $what" -ForegroundColor Red; $script:fails++ }
}
function Sha([string]$f) { return (Get-FileHash -Algorithm SHA256 -LiteralPath $f).Hash }
# A kit script in a child PowerShell. -Answer: what the person types at Read-Host (the typed confirmation).
function Run([string]$name, [string]$params, [string]$answer = '') {
	$ErrorActionPreference = 'Continue'   # a refusal on stderr is an expected result, not a test error
	Start-Sleep -Milliseconds 1100      # log names have one-second resolution
	$file = Join-Path $kit $name
	$env:DM32_TEST_ANSWER = $answer
	$cmd = "function global:Read-Host { param([string]`$Prompt) Write-Host (`$Prompt + ' <- TEST TYPES: ' + `$env:DM32_TEST_ANSWER); return `$env:DM32_TEST_ANSWER }; " +
		"& '$file' $params -Root '$root'; exit `$LASTEXITCODE"
	$enc = [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes($cmd))
	$out = & powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -EncodedCommand $enc 2>&1 | ForEach-Object { "$_" }
	return [pscustomobject]@{ Code = $LASTEXITCODE; Out = $out; Text = ($out -join "`n") }
}
function Invoke-PyTool([string[]]$a) {
	$ErrorActionPreference = 'Continue'
	$out = & py @a 2>&1 | ForEach-Object { "$_" }
	if ($LASTEXITCODE -ne 0) { Write-Host ($out -join "`n") }
	return $LASTEXITCODE
}
function Radio { return [IO.File]::ReadAllBytes((Join-Path $fake 'progmem.bin')) }
function Same-Range([byte[]]$a, [byte[]]$b, [int]$from, [int]$to) {
	return [Convert]::ToBase64String($a, $from, $to - $from) -ceq [Convert]::ToBase64String($b, $from, $to - $from)
}
function Written { $f = Join-Path $fake 'written.log'; if (Test-Path $f) { return @(Get-Content $f) } else { return @() } }

Write-Host "PowerShell $($PSVersionTable.PSVersion) ($($PSVersionTable.PSEdition))"
T ($PSVersionTable.PSVersion.Major -eq 5 -and $PSVersionTable.PSVersion.Minor -eq 1) 'Windows PowerShell 5.1'

# 0. every update-kit script parses with PowerShell's own parser and is ASCII
foreach ($f in (Get-ChildItem (Join-Path $repo 'hardware\sysmgr-update-kit') -Filter *.ps1)) {
	$tokens = $null; $errors = $null
	[System.Management.Automation.Language.Parser]::ParseFile($f.FullName, [ref]$tokens, [ref]$errors) | Out-Null
	T ($errors.Count -eq 0) ("parse {0}{1}" -f $f.Name, $(if ($errors.Count) { ': ' + (($errors | ForEach-Object { "line $($_.Extent.StartLineNumber): $($_.Message)" }) -join '; ') } else { '' }))
	T (-not ([IO.File]::ReadAllBytes($f.FullName) | Where-Object { $_ -gt 127 })) "ASCII $($f.Name)"
}

# 1. the synthetic tree; upstream through one junction per directory (read: stub\stubtool.py, the board layout), its
# tools\ copied with the fake rfoundry_debug.py in it (the live run-time check answers from a capture, no port)
T ((Invoke-PyTool @((Join-Path $repo 'tests\windows\make_update_world.py'), '--repo', $repo, '--root', $root)) -eq 0) 'synthetic C:\dm32 tree made'
$rfRoot = Join-Path $root 'RadioFoundry'
New-Item -ItemType Directory -Force -Path $rfRoot | Out-Null
$junctions = @()
foreach ($c in (Get-ChildItem -Force (Join-Path $repo 'upstream\RadioFoundry'))) {
	if ($c.Name -eq 'tools' -or $c.Name -eq '.git') { continue }
	if ($c.PSIsContainer) {
		$j = Join-Path $rfRoot $c.Name
		New-Item -ItemType Junction -Path $j -Target $c.FullName | Out-Null
		$junctions += $j
	} else {
		Copy-Item $c.FullName $rfRoot
	}
}
Copy-Item -Recurse (Join-Path $repo 'upstream\RadioFoundry\tools') (Join-Path $rfRoot 'tools')
Copy-Item -Force (Join-Path $repo 'tests\windows\fake\rfoundry_debug.py') (Join-Path $rfRoot 'tools\rfoundry_debug.py')
New-Item -ItemType Directory -Force -Path $logs | Out-Null
$env:DM32_FAKE_DIR = $fake
$env:DM32_FAKE_LOG = Join-Path $fake 'written.log'
Remove-Item Env:\DM32_FAKE_STOP_AFTER -ErrorAction SilentlyContinue
$installed = [IO.File]::ReadAllBytes((Join-Path $fw 'expected_sysmgr_progmem.bin'))
$q128Sha = Sha (Join-Path $fake 'q128.bin')
$updated = [IO.File]::ReadAllBytes((Join-Path $fake 'updated_expected.bin'))

# 2. evidence from the real kit scripts on the repository's fixtures (temporary tree only)
$rf = Join-Path $wk 'Record-Dm32RfTest.ps1'
$r = & powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -File $rf -FromCsv (Join-Path $fix 'dm32-rf-pass.csv') -FromLog (Join-Path $fix 'dm32-rf-pass.capture.txt') -Root $root 2>&1
T ($LASTEXITCODE -eq 0) 'evidence: Record-Dm32RfTest.ps1 offline on the PASS fixture'
$rfLog = Join-Path $logs 'evidence-rf.log'
Copy-Item (Get-ChildItem $logs -Filter '*rf-test.log' | Sort-Object LastWriteTime | Select-Object -Last 1).FullName $rfLog
Start-Sleep -Milliseconds 1100
function Get-RuntimeEvidence([string[]]$ScriptArgs, [string]$Name) {
	Start-Sleep -Milliseconds 1100
	$ErrorActionPreference = 'Continue'
	$null = & powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -File (Join-Path $wk 'Test-Dm32CodecRuntime.ps1') @ScriptArgs -Root $root 2>&1
	$code = $LASTEXITCODE
	$dst = Join-Path $logs $Name
	Copy-Item (Get-ChildItem $logs -Filter '*codec-runtime-codec.log' | Sort-Object LastWriteTime | Select-Object -Last 1).FullName $dst
	return @{ Code = $code; File = $dst }
}
$fixText = [IO.File]::ReadAllText((Join-Path $fix 'dm32-runtime-codec.capture.txt'))
$capP9 = Join-Path $root 'capture-installed.txt'
[IO.File]::WriteAllText($capP9, $fixText.Replace('git=a8941a69', 'git=4dd4e9d4'))
$capP10 = Join-Path $root 'capture-p10.txt'
[IO.File]::WriteAllText($capP10, $fixText.Replace('git=a8941a69', 'git=928a40b9'))
$env:DM32_FAKE_CAPTURE = $capP9
$e = Get-RuntimeEvidence @('-Port', 'COM9', '-Expect', 'codec') 'evidence-runtime.log'
$rtLog = $e.File
T ($e.Code -eq 0 -and (Select-String -Quiet -Pattern '^\s+git=4dd4e9d4\s*$' $rtLog)) "evidence: Test-Dm32CodecRuntime.ps1 -Port -Expect codec live on the (emulated) installed image (exit $($e.Code))"
$e = Get-RuntimeEvidence @('-Expect', 'codec', '-FromLog', $capP9) 'evidence-runtime-replay.log'
$rtReplay = $e.File
T ($e.Code -eq 0) 'bad evidence made: a PASS that only re-evaluates a capture (-FromLog)'
$env:DM32_FAKE_CAPTURE = Join-Path $fix 'dm32-runtime-codec.capture.txt'
$e = Get-RuntimeEvidence @('-Port', 'COM9', '-Expect', 'codec') 'evidence-runtime-lab.log'
$rtLab = $e.File
T ($e.Code -eq 0) 'bad evidence made: a live PASS on another image (the lab image, git=a8941a69)'
$badRf = Join-Path $logs 'evidence-rf-oneband.log'
'RESULT: all 9 attempts PASS against an instrument (positive control 40 dB).' | Set-Content -Encoding ascii $badRf

# 3. preparation: refusals first, then the real run
$p10 = Join-Path $fw 'rfoundry_dm32_rx-only-sysmgr-p10.bin'
$keepP10 = [IO.File]::ReadAllBytes($p10)
$bad = [byte[]]$keepP10.Clone(); $bad[100] = $bad[100] -bxor 1
[IO.File]::WriteAllBytes($p10, $bad)
$r = Run 'New-Dm32P10Image.ps1' ''
T ($r.Code -eq 1 -and $r.Text -match 'is not the image SYSMGR_UPDATE_MANIFEST.txt names') "prepare: a Phase 10 image with a wrong hash is refused (exit $($r.Code))"
[IO.File]::WriteAllBytes($p10, $keepP10)
$inst = Join-Path $fw 'rfoundry_dm32_rx-only-sysmgr_codec.bin'
Move-Item $inst "$inst.away"
$r = Run 'New-Dm32P10Image.ps1' ''
T ($r.Code -eq 1 -and $r.Text -match 'missing .*rfoundry_dm32_rx-only-sysmgr_codec.bin') "prepare: a missing rollback image is refused (exit $($r.Code))"
Move-Item "$inst.away" $inst
T (-not (Test-Path (Join-Path $fw 'PREP-SYSMGR-P10.txt'))) 'prepare: nothing written by the refusals'
$r = Run 'New-Dm32P10Image.ps1' ''
T ($r.Code -eq 0 -and $r.Text -match 'update-sectors: 110 of 110 at most') "prepare: update image derived and rehearsed (exit $($r.Code))"
$prep = Join-Path $fw 'PREP-SYSMGR-P10.txt'
T ((Test-Path $prep) -and (Select-String -Quiet -SimpleMatch 'RESULT: sysmgr Phase 10 update ready (offline)' $prep)) 'prepare: PREP-SYSMGR-P10.txt passed'
foreach ($x in 'abcdefghi'.ToCharArray()) {
	T ([bool](Select-String -Quiet -Pattern "^\[PASS\] rehearsal ${x}:" $prep)) "prepare: rehearsal $x PASS"
}
$expP10 = Join-Path $fw 'expected_p10_progmem.bin'
T ((Sha $expP10) -eq (Sha (Join-Path $fake 'updated_expected.bin'))) 'prepare: expected_p10_progmem.bin = the update written over the radio now'

# 4. profile export (read only) and its rollback check
$r = Run 'Export-Dm32Profiles.ps1' '-Port COM9 -Label before-p10'
$export = ($r.Out | Where-Object { $_ -match '^EXPORT: ' } | Select-Object -First 1) -replace '^EXPORT: ', ''
T ($r.Code -eq 1 -and (Test-Path $export) -and $r.Text -match 'SAFE WITH WARNINGS') "export: profiles read, rollback check SAFE WITH WARNINGS (exit $($r.Code))"
T ((Get-Content $export -Raw) -notmatch '0x03[0-9A-F]{2}') 'export: no system key in the file'

# 5. the approval helper: refusals, then the real file; -Check on malformed files
$ap = Join-Path $logs 'FLASH-APPROVAL-P10.txt'
$common = "-ApprovedBy 'Lab Owner' -Site 'Isolated lab bench' -RfMonitor 'SDR on both bands'"
$r = Run 'New-Dm32ApprovalFile.ps1' "$common -RfLog '$rfLog' -RuntimeLog '$rtLog' -ProfileExport '$export' -GoNoGo 'all gates go'"
T ($r.Code -eq 1 -and $r.Text -match "GoNoGo must be typed exactly" -and -not (Test-Path $ap)) "approval helper: go-no-go not typed exactly is refused (exit $($r.Code))"
$r = Run 'New-Dm32ApprovalFile.ps1' "$common -RfLog '$badRf' -RuntimeLog '$rtLog' -ProfileExport '$export' -GoNoGo 'all gates GO'"
T ($r.Code -eq 1 -and $r.Text -match 'RfLog .* is not an all-PASS' -and -not (Test-Path $ap)) "approval helper: a one-band RF log is refused (exit $($r.Code))"
$r = Run 'New-Dm32ApprovalFile.ps1' "$common -RfLog '$rfLog' -RuntimeLog '$logs\no-such.log' -ProfileExport '$export' -GoNoGo 'all gates GO'"
T ($r.Code -eq 1 -and $r.Text -match 'RuntimeLog: no file' -and -not (Test-Path $ap)) "approval helper: a missing runtime log is refused (exit $($r.Code))"
$r = Run 'New-Dm32ApprovalFile.ps1' "-ApprovedBy 'test' -Site 'Isolated lab bench' -RfMonitor 'SDR' -RfLog '$rfLog' -RuntimeLog '$rfLog' -ProfileExport '$export' -GoNoGo 'all gates GO'"
T ($r.Code -eq 1 -and $r.Text -match 'ApprovedBy: a real value' -and $r.Text -match 'RuntimeLog .* is not a PASS' -and -not (Test-Path $ap)) "approval helper: a placeholder name and a wrong runtime log are refused (exit $($r.Code))"
$r = Run 'New-Dm32ApprovalFile.ps1' "$common -RfLog '$rfLog' -RuntimeLog '$rtReplay' -ProfileExport '$export' -GoNoGo 'all gates GO'"
T ($r.Code -eq 1 -and $r.Text -match "holds no 'version' answer" -and -not (Test-Path $ap)) "approval helper: a re-evaluated (-FromLog) runtime log is not evidence (exit $($r.Code))"
$r = Run 'New-Dm32ApprovalFile.ps1' "$common -RfLog '$rfLog' -RuntimeLog '$rtLab' -ProfileExport '$export' -GoNoGo 'all gates GO'"
T ($r.Code -eq 1 -and $r.Text -match 'git=a8941a69, not the installed Phase 9 image' -and -not (Test-Path $ap)) "approval helper: a runtime log of another image is refused (exit $($r.Code))"
$garbage = Join-Path $logs 'garbage.json'
'{"not": "an export"}' | Set-Content -Encoding ascii $garbage
$r = Run 'New-Dm32ApprovalFile.ps1' "$common -RfLog '$rfLog' -RuntimeLog '$rtLog' -ProfileExport '$garbage' -GoNoGo 'all gates GO'"
T ($r.Code -eq 1 -and $r.Text -match 'ProfileExport .* rollback check exit [23]' -and -not (Test-Path $ap)) "approval helper: a file that is not a profile export is refused (exit $($r.Code))"
$r = Run 'New-Dm32ApprovalFile.ps1' "-ApprovedBy 'Lab Owner' -Site 'Isolated lab bench' -RfMonitor 'SDR on both bands' -RfLog '$rfLog' -RuntimeLog '$rtLog' -ProfileExport '$export' -GoNoGo 'all gates GO' -Date '$((Get-Date).AddDays(1).ToString('yyyy-MM-dd'))'"
T ($r.Code -eq 1 -and $r.Text -match 'in the future' -and -not (Test-Path $ap)) "approval helper: a future date is refused (exit $($r.Code))"
$r = Run 'New-Dm32ApprovalFile.ps1' "-ApprovedBy 'Lab Owner' -Site 'Isolated lab bench' -RfMonitor 'SDR on both bands' -RfLog '$rfLog' -RuntimeLog '$rtLog' -ProfileExport '$export' -GoNoGo 'all gates GO' -Note 'line one`nline two'"
T ($r.Code -eq 1 -and $r.Text -match 'Note: one ASCII line' -and -not (Test-Path $ap)) "approval helper: a two-line note is refused (exit $($r.Code))"
$r = Run 'New-Dm32ApprovalFile.ps1' "$common -RfLog '$rfLog' -RuntimeLog '$rtLog' -ProfileExport '$export' -GoNoGo 'all gates GO' -Date '2020-01-01'"
T ($r.Code -eq 1 -and $r.Text -match 'more than 14 days old') "approval helper: an old date is refused (exit $($r.Code))"
$r = Run 'New-Dm32ApprovalFile.ps1' "$common -RfLog '$rfLog' -RuntimeLog '$rtLog' -ProfileExport '$export' -GoNoGo 'all gates GO'"
T ($r.Code -eq 0 -and (Test-Path $ap)) "approval helper: written from PASS evidence (exit $($r.Code))"
$bytes = [IO.File]::ReadAllBytes($ap)
$text = [IO.File]::ReadAllText($ap)
T (-not ($bytes | Where-Object { $_ -gt 127 }) -and $bytes[0] -ne 0xEF -and $bytes[0] -ne 0xFF) 'approval file: ASCII, no BOM'
T (($text -split "`r`n").Count -ge 11 -and -not ($text -replace "`r`n", '').Contains("`n")) 'approval file: one key per line, CRLF only'
T ($text -match ('(?m)^image-sha256: ' + (Sha (Join-Path $fw 'rfoundry_dm32_rx-only-sysmgr-p10_codec.bin')).ToLower() + '\r?$')) 'approval file: names the update image from PREP, not typed'
$r = Run 'New-Dm32ApprovalFile.ps1' "$common -RfLog '$rfLog' -RuntimeLog '$rtLog' -ProfileExport '$export' -GoNoGo 'all gates GO'"
T ($r.Code -eq 1 -and $r.Text -match 'exists: -Replace') "approval helper: an existing approval is not overwritten (exit $($r.Code))"
$r = Run 'New-Dm32ApprovalFile.ps1' "-Check '$ap'"
T ($r.Code -eq 0 -and $r.Text -match 'encoding: ASCII' -and $r.Text -match 'the installer accepts') "approval -Check: the helper's file is accepted (exit $($r.Code))"
$good = Get-Content $ap
$joined = Join-Path $logs 'joined.txt'
[IO.File]::WriteAllText($joined, (($good | Where-Object { $_ -notmatch '^#' }) -join ' '))
$r = Run 'New-Dm32ApprovalFile.ps1' "-Check '$joined'"
T ($r.Code -eq 1 -and $r.Text -match 'two lines joined' -and $r.Text -match 'REFUSED') "approval -Check: Notepad-joined lines are found and refused (exit $($r.Code))"
$u16 = Join-Path $logs 'utf16.txt'
[IO.File]::WriteAllText($u16, (($good -join "`r`n") + "`r`n"), [Text.Encoding]::Unicode)
$r = Run 'New-Dm32ApprovalFile.ps1' "-Check '$u16'"
T ($r.Text -match 'UTF-16') "approval -Check: a UTF-16 (Notepad Unicode) file is reported as such (exit $($r.Code))"
$noKey = Join-Path $logs 'nokey.txt'
($good | Where-Object { $_ -notmatch '^profile-export:' }) | Set-Content -Encoding ascii $noKey
$r = Run 'New-Dm32ApprovalFile.ps1' "-Check '$noKey'"
T ($r.Code -eq 1 -and $r.Text -match "no 'profile-export:' line") "approval -Check: a missing key is refused (exit $($r.Code))"
$other = Join-Path $logs 'other.txt'
($good -replace '^image-sha256: .*$', ('image-sha256: ' + ('ab' * 32))) | Set-Content -Encoding ascii $other
$r = Run 'New-Dm32ApprovalFile.ps1' "-Check '$other'"
T ($r.Code -eq 1 -and $r.Text -match 'names another image') "approval -Check: another image's SHA-256 is refused (exit $($r.Code))"
# more files the installer reads (-Check uses the installer's own check): edited by hand after the helper wrote them
function Edited([string]$name, [string]$pattern, [string]$line) {
	$f = Join-Path $logs $name
	($good | ForEach-Object { if ($_ -match $pattern) { $line } else { $_ } } | Where-Object { $_ -ne '<drop>' }) | Set-Content -Encoding ascii $f
	return $f
}
$cases = @(
	@('rb.txt', '^rollback-image-sha256:', ('rollback-image-sha256: ' + ('cd' * 32)), 'rollback-image-sha256 must be the installed Phase 9 image', 'another rollback image'),
	@('future.txt', '^date:', ('date: ' + (Get-Date).AddDays(2).ToString('yyyy-MM-dd')), 'in the future', 'a future date'),
	@('baddate.txt', '^date:', 'date: 04.12.2026', 'date is not yyyy-MM-dd', 'a date not yyyy-MM-dd'),
	@('nogo.txt', '^go-no-go:', '<drop>', "no 'go-no-go:' line", 'no go-no-go line'),
	@('nogo2.txt', '^go-no-go:', 'go-no-go: NO-GO, RF gate open', "go-no-go must read 'all gates GO'", 'a NO-GO decision'),
	@('norf.txt', '^rf-before:', "rf-before: $logs\no-such-rf.log", 'rf-before: no file', 'an RF log that is not there'),
	@('replay.txt', '^runtime-before:', "runtime-before: $rtReplay", "runtime-before: .* holds no 'version' answer", 'a re-evaluated runtime log'),
	@('labrt.txt', '^runtime-before:', "runtime-before: $rtLab", 'runtime-before: .* not the installed Phase 9 image', 'a runtime log of another image'),
	@('noexp.txt', '^profile-export:', "profile-export: $logs\no-such.json", 'profile-export: no file', 'a profile export that is not there'),
	@('empty.txt', '^approved-by:', 'approved-by:', "no 'approved-by:' line", 'an empty approved-by')
)
foreach ($c in $cases) {
	$f = Edited $c[0] $c[1] $c[2]
	$r = Run 'New-Dm32ApprovalFile.ps1' "-Check '$f'"
	T ($r.Code -eq 1 -and $r.Text -match $c[3]) "approval -Check: $($c[4]) is refused (exit $($r.Code))"
}
$lfOnly = Join-Path $logs 'lf.txt'
[IO.File]::WriteAllText($lfOnly, (($good -join "`n") + "`n"))
$r = Run 'New-Dm32ApprovalFile.ps1' "-Check '$lfOnly'"
T ($r.Code -eq 0 -and $r.Text -match '0 CRLF, \d+ LF') "approval -Check: LF line ends are read as the installer reads them, accepted (exit $($r.Code))"
$bom = Join-Path $logs 'bom.txt'
[IO.File]::WriteAllText($bom, (($good -join "`r`n") + "`r`n"), (New-Object Text.UTF8Encoding $true))
$r = Run 'New-Dm32ApprovalFile.ps1' "-Check '$bom'"
T ($r.Code -eq 0 -and $r.Text -match 'UTF-8 with BOM') "approval -Check: a UTF-8 BOM is reported and the keys still read (exit $($r.Code))"
$r = Run 'New-Dm32ApprovalFile.ps1' "-Check '$logs\no-such-approval.txt'"
T ($r.Code -eq 1 -and $r.Text -match 'no file') "approval -Check: a missing file (exit $($r.Code))"

# 6. readiness
$r = Run 'Test-Dm32P10Ready.ps1' '-SkipToolCheck'
T ($r.Code -eq 0 -and $r.Text -match 'READY \(tool check SKIPPED') "ready: READY with every file check (exit $($r.Code))"
T ($r.Text -match 'bootloader 0x0000..0xBFFF identical' -and $r.Text -match '0x7A000..0x100000 \(empty sectors, codec slot 0xE8000\) identical \(0 sector' -and $r.Text -match '110 sector\(s\) change') 'ready: bootloader, empty sectors and slot unchanged, 110 sectors, checked by the kit itself'
Copy-Item $ap "$ap.keep"
Copy-Item $joined $ap -Force
$r = Run 'Test-Dm32P10Ready.ps1' '-SkipToolCheck'
T ($r.Code -eq 1 -and $r.Text -match 'NOT READY') "ready: a malformed approval is NOT READY (exit $($r.Code))"

# 7. install refusals: malformed approval, wrong confirmation; nothing reaches the radio
$before = Sha (Join-Path $fake 'progmem.bin')
$r = Run 'Install-Dm32P10Image.ps1' '-Port COM9' 'WRITE 00000000'
T ($r.Code -eq 1 -and $r.Text -match 'REFUSED\] update approval' -and (Written).Count -eq 0) "install: a malformed approval is refused before the radio (exit $($r.Code))"
Copy-Item "$ap.keep" $ap -Force
$sha8 = (Sha (Join-Path $fw 'rfoundry_dm32_rx-only-sysmgr-p10_codec.bin')).Substring(0, 8)
$r = Run 'Install-Dm32P10Image.ps1' '-Port COM9' 'WRITE 00000000'
T ($r.Code -ne 0 -and $r.Text -match 'not confirmed' -and (Written).Count -eq 0 -and (Sha (Join-Path $fake 'progmem.bin')) -eq $before) "install: a wrong typed confirmation writes nothing (exit $($r.Code))"
$expBack = [IO.File]::ReadAllBytes($expP10)
$tampered = [byte[]]$expBack.Clone(); $tampered[0x90000] = 0
[IO.File]::WriteAllBytes($expP10, $tampered)
$r = Run 'Install-Dm32P10Image.ps1' '-Port COM9' "WRITE $sha8"
T ($r.Code -eq 1 -and $r.Text -match '0x7A000..0x100000 .* identical \(1 sector' -and (Written).Count -eq 0) "install: an expected flash that changes the empty sectors is refused (exit $($r.Code))"
[IO.File]::WriteAllBytes($expP10, $expBack)
$upd = Join-Path $fw 'rfoundry_dm32_rx-only-sysmgr-p10_codec.bin'
$updBack = [IO.File]::ReadAllBytes($upd)
$t = [byte[]]$updBack.Clone(); $t[0x1000] = $t[0x1000] -bxor 0xFF
[IO.File]::WriteAllBytes($upd, $t)
$r = Run 'Install-Dm32P10Image.ps1' '-Port COM9' "WRITE $sha8"
T ($r.Code -eq 1 -and $r.Text -match 'is the one PREP-SYSMGR-P10.txt checked' -and (Written).Count -eq 0) "install: an update image changed after the prep is refused (exit $($r.Code))"
[IO.File]::WriteAllBytes($upd, $updBack)
$man = Join-Path $root 'DM32-Trunking\hardware\sysmgr-kit\SYSMGR_UPDATE_MANIFEST.txt'
$manBack = [IO.File]::ReadAllText($man)
[IO.File]::WriteAllText($man, ($manBack -replace '(?m)^keep-from: 0x7A000', 'keep-from: 0xE8000'))
$r = Run 'Install-Dm32P10Image.ps1' '-Port COM9' "WRITE $sha8"
T ($r.Code -ne 0 -and $r.Text -match 'keep-from 0xE8000' -and (Written).Count -eq 0) "install: a manifest with another keep-from is refused (exit $($r.Code))"
[IO.File]::WriteAllText($man, $manBack)
Move-Item $prep "$prep.away"
$r = Run 'Install-Dm32P10Image.ps1' '-Port COM9' "WRITE $sha8"
T ($r.Code -eq 1 -and $r.Text -match 'PREP-SYSMGR-P10.txt passed' -and (Written).Count -eq 0) "install: no PREP-SYSMGR-P10.txt is refused (exit $($r.Code))"
Move-Item "$prep.away" $prep
$r = Run 'Install-Dm32P10Image.ps1' '-Port COM9x' "WRITE $sha8"
T ($r.Text -match 'COM9x' -and $r.Text -notmatch 'WRITE BEGINS' -and (Written).Count -eq 0) "install: a port that is not COMn is refused by the parameter check (exit $($r.Code))"

# 8. the radio does not hold what the update was made from (data above 0x7A000): refused by --keep-from before any write
$orig = Radio
$gap = [byte[]]$orig.Clone(); $gap[0x82000] = 0
[IO.File]::WriteAllBytes((Join-Path $fake 'progmem.bin'), $gap)
$r = Run 'Install-Dm32P10Image.ps1' '-Port COM9' "WRITE $sha8"
T ($r.Code -eq 2 -and $r.Text -match 'RESULT: NOT WRITTEN' -and $r.Text -match 'keep-from 0x7A000' -and (Written).Count -eq 0) "install: a radio with data above 0x7A000 is refused before the first sector (exit $($r.Code))"
T (Same-Range (Radio) $gap 0 0x100000) 'install: that radio is unchanged'
[IO.File]::WriteAllBytes((Join-Path $fake 'progmem.bin'), $orig)

# 9. the update, interrupted, then resumed
$env:DM32_FAKE_STOP_AFTER = '45'
$r = Run 'Install-Dm32P10Image.ps1' '-Port COM9' "WRITE $sha8"
Remove-Item Env:\DM32_FAKE_STOP_AFTER
$mid = Radio
T ($r.Code -eq 3 -and $r.Text -match 'RESULT: INTERRUPTED' -and $r.Text -match 'run the SAME script again') "update interrupted after 45 sectors: exit 3, the stop rules shown (exit $($r.Code))"
T ((Same-Range $mid $installed 0 0xC000) -and (Same-Range $mid $installed 0x7A000 0x100000)) 'update interrupted: bootloader, empty sectors and codec slot intact'
T (-not (Same-Range $mid $installed 0xC000 0x7A000) -and -not (Same-Range $mid $updated 0xC000 0x7A000)) 'update interrupted: the application area is mixed'
$r = Run 'Test-Dm32P10Progmem.ps1' '-Port COM9 -Against p10'
T ($r.Code -eq 1 -and $r.Text -match 'RESULT: FAIL') "progmem check on the mixed flash: FAIL (exit $($r.Code))"
$r = Run 'Install-Dm32P10Image.ps1' '-Port COM9' "WRITE $sha8"
T ($r.Code -eq 0 -and $r.Text -match 'RESULT: WRITTEN') "update run again: completes (exit $($r.Code))"
T (Same-Range (Radio) $updated 0 0x100000) 'after the update: the whole program flash = expected_p10_progmem.bin'
$r = Run 'Test-Dm32P10Progmem.ps1' '-Port COM9 -Against p10'
T ($r.Code -eq 0 -and $r.Text -match 'RESULT: PASS program flash = p10') "progmem check -Against p10: PASS (exit $($r.Code))"
$addr = Written | Where-Object { $_ -match '^progmem ' } | ForEach-Object { [Convert]::ToInt32(($_ -split ' ')[1], 16) }
T (@($addr | Where-Object { $_ -lt 0xC000 -or $_ -ge 0x7A000 }).Count -eq 0) "every sector written ($(@($addr).Count)) lies in 0xC000..0x7A000"
T (@(Written | Where-Object { $_ -notmatch '^progmem ' }).Count -eq 0 -and (Sha (Join-Path $fake 'q128.bin')) -eq $q128Sha) 'the data flash (calibration, profiles) was never written'
T (@($addr | Sort-Object -Unique).Count -le 110) 'at most 110 distinct sectors written'

# 10. run time on the updated image: live through the fake debug tool, then offline fixtures with each image's git=
$env:DM32_FAKE_CAPTURE = $capP10
$r = Run 'Test-Dm32P10Runtime.ps1' '-Port COM9 -Image p10'
T ($r.Code -eq 0 -and $r.Text -match 'RESULT: PASS p10 runtime \(git=928a40b9, codec=dm32-049, heap least free \d+ B, least free stack \d+ B, audio stack free \d+ B\)') "runtime -Port -Image p10 (live path): PASS with heap and stack readings (exit $($r.Code))"
$r = Run 'Test-Dm32P10Runtime.ps1' '-Port COM9 -Image sysmgr'
T ($r.Code -eq 1 -and $r.Text -match 'another firmware runs') "runtime -Port -Image sysmgr on the Phase 10 firmware: FAIL (exit $($r.Code))"
$p10Cap = $capP10
$r = Run 'Test-Dm32P10Runtime.ps1' "-Image p10 -FromLog '$p10Cap'"
T ($r.Code -eq 0 -and $r.Text -match 'RESULT: PASS p10 runtime \(git=928a40b9, codec=dm32-049, heap least free \d+ B, least free stack \d+ B') "runtime -Image p10: PASS with heap and stack readings (exit $($r.Code))"
$r = Run 'Test-Dm32P10Runtime.ps1' "-Image sysmgr -FromLog '$p10Cap'"
T ($r.Code -eq 1 -and $r.Text -match 'another firmware runs') "runtime: the Phase 10 firmware is not the Phase 9 one (exit $($r.Code))"
$r = Run 'Test-Dm32P10Runtime.ps1' "-Image p10 -FromLog '$(Join-Path $fix 'dm32-runtime-none.capture.txt')'"
T ($r.Code -eq 1) "runtime: an image without the codec FAILS (exit $($r.Code))"

# 11. the rollback: the profile check first (the exports so far are set aside: the approval names one, section 12 needs it)
$aside = Join-Path $root 'profiles-aside'
New-Item -ItemType Directory -Force -Path $aside | Out-Null
Move-Item (Join-Path $root 'profiles\*.json') $aside
$r = Run 'Restore-Dm32SysmgrBaseline.ps1' '-Port COM9' 'ROLLBACK 00000000'
T ($r.Code -eq 1 -and $r.Text -match 'no profile export' -and (Same-Range (Radio) $updated 0 0x100000)) "rollback: refused without a profile export (exit $($r.Code))"
$r = Run 'Restore-Dm32SysmgrBaseline.ps1' "-Port COM9 -ProfileExport '$garbage' -AcceptProfileWarnings" 'ROLLBACK 00000000'
T ($r.Code -eq 1 -and $r.Text -match 'gave no verdict' -and (Same-Range (Radio) $updated 0 0x100000)) "rollback: a file that is not an export gives no verdict, refused (exit $($r.Code))"
$rbImg = Join-Path $fw 'rfoundry_dm32_rx-only-sysmgr_codec.bin'
$rbBack = [IO.File]::ReadAllBytes($rbImg)
$t = [byte[]]$rbBack.Clone(); $t[0x2000] = $t[0x2000] -bxor 0xFF
[IO.File]::WriteAllBytes($rbImg, $t)
$r = Run 'Restore-Dm32SysmgrBaseline.ps1' '-Port COM9 -Emergency' 'ROLLBACK 00000000'
T ($r.Code -eq 1 -and $r.Text -match 'not the installed Phase 9 image' -and (Same-Range (Radio) $updated 0 0x100000)) "rollback: a changed rollback image is refused, -Emergency too (exit $($r.Code))"
[IO.File]::WriteAllBytes($rbImg, $rbBack)
T ((Invoke-PyTool @((Join-Path $repo 'tests\windows\make_update_world.py'), '--repo', $repo, '--root', $root, '--profiles', 'hazard')) -eq 0) 'fake radio: a profile with a disabled site stored unparked (as an older PC tool would)'
$r = Run 'Export-Dm32Profiles.ps1' '-Port COM9 -Label before-rollback'
T ($r.Code -eq 2 -and $r.Text -match 'HAZARD') "export before rollback: HAZARD found (exit $($r.Code))"
$r = Run 'Restore-Dm32SysmgrBaseline.ps1' '-Port COM9' 'ROLLBACK 00000000'
T ($r.Code -eq 1 -and $r.Text -match 'found a HAZARD' -and (Same-Range (Radio) $updated 0 0x100000)) "rollback: refused on a HAZARD, nothing written (exit $($r.Code))"
Start-Sleep -Milliseconds 1100
T ((Invoke-PyTool @((Join-Path $repo 'tests\windows\make_update_world.py'), '--repo', $repo, '--root', $root, '--profiles', 'warn')) -eq 0) 'fake radio: the profile saved by Phase 10 again (disabled site parked)'
$r = Run 'Export-Dm32Profiles.ps1' '-Port COM9 -Label before-rollback'
T ($r.Code -eq 1) "export before rollback: SAFE WITH WARNINGS (exit $($r.Code))"
$rb8 = (Sha (Join-Path $fw 'rfoundry_dm32_rx-only-sysmgr_codec.bin')).Substring(0, 8)
$r = Run 'Restore-Dm32SysmgrBaseline.ps1' '-Port COM9' "ROLLBACK $rb8"
T ($r.Code -eq 1 -and $r.Text -match 'AcceptProfileWarnings') "rollback: warnings need -AcceptProfileWarnings (exit $($r.Code))"
$env:DM32_FAKE_STOP_AFTER = '30'
$r = Run 'Restore-Dm32SysmgrBaseline.ps1' '-Port COM9 -AcceptProfileWarnings' "ROLLBACK $rb8"
Remove-Item Env:\DM32_FAKE_STOP_AFTER
$mid = Radio
T ($r.Code -eq 3 -and $r.Text -match 'RESULT: INTERRUPTED') "rollback interrupted after 30 sectors: exit 3 (exit $($r.Code))"
T ((Same-Range $mid $installed 0 0xC000) -and (Same-Range $mid $installed 0x7A000 0x100000)) 'rollback interrupted: bootloader, empty sectors and codec slot intact'
$r = Run 'Restore-Dm32SysmgrBaseline.ps1' '-Port COM9 -AcceptProfileWarnings' "ROLLBACK $rb8"
T ($r.Code -eq 0 -and $r.Text -match 'RESULT: WRITTEN') "rollback run again: completes (exit $($r.Code))"
T (Same-Range (Radio) $installed 0 0x100000) 'after the rollback: the whole program flash = the installed Phase 9 state (af98e843 in the real tree)'
$r = Run 'Test-Dm32P10Progmem.ps1' '-Port COM9 -Against sysmgr'
T ($r.Code -eq 0 -and $r.Text -match 'RESULT: PASS program flash = sysmgr') "progmem check -Against sysmgr: PASS (exit $($r.Code))"
$p9Cap = Join-Path $logs 'runtime-p9.capture.txt'
[IO.File]::WriteAllText($p9Cap, ([IO.File]::ReadAllText((Join-Path $fix 'dm32-runtime-codec.capture.txt'))).Replace('git=a8941a69', 'git=4dd4e9d4'))
$r = Run 'Test-Dm32P10Runtime.ps1' "-Image sysmgr -FromLog '$p9Cap'"
T ($r.Code -eq 0 -and $r.Text -match 'RESULT: PASS sysmgr runtime \(git=4dd4e9d4') "runtime -Image sysmgr after the rollback: PASS (exit $($r.Code))"
$env:DM32_FAKE_CAPTURE = $capP9
$r = Run 'Test-Dm32P10Runtime.ps1' '-Port COM9 -Image sysmgr'
T ($r.Code -eq 0 -and $r.Text -match 'RESULT: PASS sysmgr runtime \(git=4dd4e9d4') "runtime -Port -Image sysmgr after the rollback (live path): PASS (exit $($r.Code))"

# 12. an update interrupted, then the emergency rollback from the mixed flash (no profile export possible)
Move-Item (Join-Path $aside '*.json') (Join-Path $root 'profiles')
$env:DM32_FAKE_STOP_AFTER = '60'
$r = Run 'Install-Dm32P10Image.ps1' '-Port COM9' "WRITE $sha8"
Remove-Item Env:\DM32_FAKE_STOP_AFTER
T ($r.Code -eq 3) "update interrupted again (exit $($r.Code))"
Remove-Item (Join-Path $root 'profiles\*.json')
$r = Run 'Restore-Dm32SysmgrBaseline.ps1' '-Port COM9 -Emergency' "ROLLBACK $rb8"
T ($r.Code -eq 0 -and $r.Text -match 'profile check is SKIPPED' -and (Same-Range (Radio) $installed 0 0x100000)) "emergency rollback from the mixed flash: exactly the installed state (exit $($r.Code))"
T ((Sha (Join-Path $fake 'q128.bin')) -eq $q128Sha) 'the data flash is unchanged after every run'

foreach ($j in $junctions) { [IO.Directory]::Delete($j, $false) }    # the junctions only, first: never recurse into the checkout
Remove-Item -Recurse -Force $root
Write-Host ''
if ($script:fails -eq 0) { Write-Host "RESULT: all $script:count Phase 10 update kit tests PASS (emulated radio, synthetic files)"; exit 0 }
Write-Host "RESULT: $script:fails of $script:count FAILED"
exit 1
