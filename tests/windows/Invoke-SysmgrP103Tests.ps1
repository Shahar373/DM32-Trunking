# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
<#
.SYNOPSIS
Runs the Phase 10 -> Phase 10.3 update kit (hardware\sysmgr-p103-kit) end to end under Windows PowerShell 5.1 against
an EMULATED radio, in a synthetic C:\dm32 tree under %TEMP% (CI job "windows-ps"). Success and failure paths:
preparation and its refusals, the 111-sector window (--keep-from 0x7B000), readiness, the approval helper (a QUICK RF
REGRESSION is not evidence), the update, interrupted and resumed, the program flash checks, the run-time checks, the
primary rollback to Phase 10 (interrupted and resumed), the secondary recovery to Phase 9 (profile check, interrupted
and resumed), the emergency paths from a mixed flash, and the way back from Phase 9 to Phase 10.

.DESCRIPTION
Nothing here opens a serial port or can reach a radio. tests\windows\make_p103_world.py makes every file: random
stand-in images of the real sizes, a random codec in the NRF-049 layout, a random backup and data flash, manifests
naming THOSE files. tests\windows\fake\dm32-stubtool.py runs the real front end and upstream's real stubtool.main
against upstream's FakeRadio, whose flash is kept in files; fake\dm32-t3-export.py answers CPKV GET from synthetic
profiles. The RF and run-time evidence are logs the real kit scripts write from the repository's fixtures, in the
temporary tree only. The typed confirmations are given by replacing Read-Host in a child PowerShell.

.EXAMPLE
powershell -NoProfile -ExecutionPolicy Bypass -File tests\windows\Invoke-SysmgrP103Tests.ps1
#>
$ErrorActionPreference = 'Stop'
$repo = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$fix = Join-Path $repo 'tests\tools\fixtures'
$root = Join-Path ([IO.Path]::GetTempPath()) ('dm32-p103-' + [guid]::NewGuid().ToString('N').Substring(0, 8))
$kit = Join-Path $root 'DM32-Trunking\hardware\sysmgr-p103-kit'
$ukit = Join-Path $root 'DM32-Trunking\hardware\sysmgr-update-kit'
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
function RunIn([string]$dir, [string]$name, [string]$params, [string]$answer = '') {
	$ErrorActionPreference = 'Continue'   # a refusal on stderr is an expected result, not a test error
	Start-Sleep -Milliseconds 1100      # log names have one-second resolution
	$file = Join-Path $dir $name
	$env:DM32_TEST_ANSWER = $answer
	$cmd = "function global:Read-Host { param([string]`$Prompt) Write-Host (`$Prompt + ' <- TEST TYPES: ' + `$env:DM32_TEST_ANSWER); return `$env:DM32_TEST_ANSWER }; " +
		"& '$file' $params -Root '$root'; exit `$LASTEXITCODE"
	$enc = [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes($cmd))
	$out = & powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -EncodedCommand $enc 2>&1 | ForEach-Object { "$_" }
	return [pscustomobject]@{ Code = $LASTEXITCODE; Out = $out; Text = ($out -join "`n") }
}
function Run([string]$name, [string]$params, [string]$answer = '') { return RunIn $kit $name $params $answer }
function Invoke-PyTool([string[]]$a) {
	$ErrorActionPreference = 'Continue'
	$out = & py @a 2>&1 | ForEach-Object { "$_" }
	if ($LASTEXITCODE -ne 0) { Write-Host ($out -join "`n") }
	return $LASTEXITCODE
}
function Radio { return [IO.File]::ReadAllBytes((Join-Path $fake 'progmem.bin')) }
function Set-Radio([byte[]]$b) { [IO.File]::WriteAllBytes((Join-Path $fake 'progmem.bin'), $b) }
function Same-Range([byte[]]$a, [byte[]]$b, [int]$from, [int]$to) {
	return [Convert]::ToBase64String($a, $from, $to - $from) -ceq [Convert]::ToBase64String($b, $from, $to - $from)
}
function Written { $f = Join-Path $fake 'written.log'; if (Test-Path $f) { return @(Get-Content $f) } else { return @() } }
function Clear-Written { Remove-Item -ErrorAction SilentlyContinue (Join-Path $fake 'written.log') }
function Profiles([string]$kind) {
	Start-Sleep -Milliseconds 1100
	return (Invoke-PyTool @((Join-Path $repo 'tests\windows\make_p103_world.py'), '--repo', $repo, '--root', $root, '--profiles', $kind)) -eq 0
}
function Export([string]$label) {
	$r = RunIn $ukit 'Export-Dm32Profiles.ps1' "-Port COM9 -Label $label"
	$f = ($r.Out | Where-Object { $_ -match '^EXPORT: ' } | Select-Object -First 1) -replace '^EXPORT: ', ''
	return [pscustomobject]@{ Code = $r.Code; File = $f; Text = $r.Text }
}

Write-Host "PowerShell $($PSVersionTable.PSVersion) ($($PSVersionTable.PSEdition))"
T ($PSVersionTable.PSVersion.Major -eq 5 -and $PSVersionTable.PSVersion.Minor -eq 1) 'Windows PowerShell 5.1'

# 0. every kit script parses with PowerShell's own parser and is ASCII
foreach ($f in (Get-ChildItem (Join-Path $repo 'hardware\sysmgr-p103-kit') -Filter *.ps1)) {
	$tokens = $null; $errors = $null
	[System.Management.Automation.Language.Parser]::ParseFile($f.FullName, [ref]$tokens, [ref]$errors) | Out-Null
	T ($errors.Count -eq 0) ("parse {0}{1}" -f $f.Name, $(if ($errors.Count) { ': ' + (($errors | ForEach-Object { "line $($_.Extent.StartLineNumber): $($_.Message)" }) -join '; ') } else { '' }))
	T (-not ([IO.File]::ReadAllBytes($f.FullName) | Where-Object { $_ -gt 127 })) "ASCII $($f.Name)"
}

# 1. the synthetic tree; upstream through one junction per directory, its tools\ copied with the fake rfoundry_debug.py
T ((Invoke-PyTool @((Join-Path $repo 'tests\windows\make_p103_world.py'), '--repo', $repo, '--root', $root)) -eq 0) 'synthetic C:\dm32 tree made (the fake radio holds the installed Phase 10 image)'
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
$p10State = [IO.File]::ReadAllBytes((Join-Path $fw 'expected_p10_progmem.bin'))
$p9State = [IO.File]::ReadAllBytes((Join-Path $fw 'expected_sysmgr_progmem.bin'))
$q128Sha = Sha (Join-Path $fake 'q128.bin')
$updated = [IO.File]::ReadAllBytes((Join-Path $fake 'updated_expected.bin'))
T ((Same-Range (Radio) $p10State 0 0x100000) -and -not (Same-Range $p10State $updated 0x7A000 0x7B000)) 'the radio now is Phase 10; the update also changes sector 0x7A000 (outside the Phase 10.1 window)'

# 2. evidence from the real kit scripts on the repository's fixtures (temporary tree only)
$rf = Join-Path $wk 'Record-Dm32RfTest.ps1'
$null = & powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -File $rf -FromCsv (Join-Path $fix 'dm32-rf-pass.csv') -FromLog (Join-Path $fix 'dm32-rf-pass.capture.txt') -Root $root 2>&1
T ($LASTEXITCODE -eq 0) 'evidence: Record-Dm32RfTest.ps1 (FULL) offline on the PASS fixture'
$rfLog = Join-Path $logs 'evidence-rf.log'
Copy-Item (Get-ChildItem $logs -Filter '*rf-test.log' | Sort-Object LastWriteTime | Select-Object -Last 1).FullName $rfLog
Start-Sleep -Milliseconds 1100
$null = & powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -File $rf -Quick -FromCsv (Join-Path $fix 'dm32-rf-quick.csv') -FromLog (Join-Path $fix 'dm32-rf-pass.capture.txt') -Root $root 2>&1
T ($LASTEXITCODE -eq 0) 'bad evidence made: a QUICK RF REGRESSION PASS (4 attempts)'
$rfQuick = Join-Path $logs 'evidence-rf-quick.log'
Copy-Item (Get-ChildItem $logs -Filter '*rf-quick.log' | Sort-Object LastWriteTime | Select-Object -Last 1).FullName $rfQuick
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
$cap = @{}
foreach ($g in @('928a40b9', '31278dd3', '4dd4e9d4')) {
	$cap[$g] = Join-Path $root "capture-$g.txt"
	[IO.File]::WriteAllText($cap[$g], $fixText.Replace('git=a8941a69', "git=$g"))
}
$env:DM32_FAKE_CAPTURE = $cap['928a40b9']
$e = Get-RuntimeEvidence @('-Port', 'COM9', '-Expect', 'codec') 'evidence-runtime.log'
$rtLog = $e.File
T ($e.Code -eq 0 -and (Select-String -Quiet -Pattern '^\s+git=928a40b9\s*$' $rtLog)) "evidence: Test-Dm32CodecRuntime.ps1 -Port -Expect codec live on the (emulated) installed Phase 10 image (exit $($e.Code))"
$e = Get-RuntimeEvidence @('-Expect', 'codec', '-FromLog', $cap['928a40b9']) 'evidence-runtime-replay.log'
$rtReplay = $e.File
T ($e.Code -eq 0) 'bad evidence made: a PASS that only re-evaluates a capture (-FromLog)'
$env:DM32_FAKE_CAPTURE = $cap['4dd4e9d4']
$e = Get-RuntimeEvidence @('-Port', 'COM9', '-Expect', 'codec') 'evidence-runtime-p9.log'
$rtP9 = $e.File
T ($e.Code -eq 0) 'bad evidence made: a live PASS on another image (Phase 9, git=4dd4e9d4: the Phase 10.1 evidence)'
$badRf = Join-Path $logs 'evidence-rf-oneband.log'
'RESULT: all 9 attempts PASS against an instrument (positive control 40 dB).' | Set-Content -Encoding ascii $badRf

# 3. preparation: refusals first, then the real run
$p103 = Join-Path $fw 'rfoundry_dm32_rx-only-sysmgr-p103.bin'
$keep = [IO.File]::ReadAllBytes($p103)
$bad = [byte[]]$keep.Clone(); $bad[100] = $bad[100] -bxor 1
[IO.File]::WriteAllBytes($p103, $bad)
$r = Run 'New-Dm32P103Image.ps1' ''
T ($r.Code -eq 1 -and $r.Text -match 'is not the image SYSMGR_P103_MANIFEST.txt names') "prepare: a Phase 10.3 image with a wrong hash is refused (exit $($r.Code))"
[IO.File]::WriteAllBytes($p103, $keep)
$inst = Join-Path $fw 'rfoundry_dm32_rx-only-sysmgr-p10_codec.bin'
Move-Item $inst "$inst.away"
$r = Run 'New-Dm32P103Image.ps1' ''
T ($r.Code -eq 1 -and $r.Text -match 'missing .*rfoundry_dm32_rx-only-sysmgr-p10_codec.bin') "prepare: a missing primary rollback image is refused (exit $($r.Code))"
Move-Item "$inst.away" $inst
$now = Join-Path $fw 'expected_p10_progmem.bin'
$t = [byte[]]$p10State.Clone(); $t[0x5000] = $t[0x5000] -bxor 1
[IO.File]::WriteAllBytes($now, $t)
$r = Run 'New-Dm32P103Image.ps1' ''
T ($r.Code -eq 1 -and $r.Text -match 'is not the verified Phase 10 program flash') "prepare: a 'radio now' file that is not the verified program flash is refused (exit $($r.Code))"
[IO.File]::WriteAllBytes($now, $p10State)
$secImg = Join-Path $fw 'rfoundry_dm32_rx-only-sysmgr_codec.bin'
Move-Item $secImg "$secImg.away"
$r = Run 'New-Dm32P103Image.ps1' ''
T ($r.Code -eq 1 -and $r.Text -match 'missing .*rfoundry_dm32_rx-only-sysmgr_codec.bin') "prepare: a missing Phase 9 (secondary recovery) image is refused (exit $($r.Code))"
Move-Item "$secImg.away" $secImg
$prep = Join-Path $fw 'PREP-SYSMGR-P103.txt'
T (-not (Test-Path $prep)) 'prepare: nothing written by the refusals'
$r = Run 'New-Dm32P103Image.ps1' ''
T ($r.Code -eq 0 -and $r.Text -match 'update-sectors: 111 of 111 at most') "prepare: update image derived and rehearsed, 111 sectors (exit $($r.Code))"
T ((Test-Path $prep) -and (Select-String -Quiet -SimpleMatch 'RESULT: sysmgr Phase 10.3 update ready (offline)' $prep)) 'prepare: PREP-SYSMGR-P103.txt passed'
foreach ($x in 'abcdefghijklmn'.ToCharArray()) {
	T ([bool](Select-String -Quiet -Pattern "^\[PASS\] rehearsal ${x}:" $prep)) "prepare: rehearsal $x PASS"
}
T ([bool](Select-String -Quiet -Pattern '^keep-from: 0x7B000 \(update window 0xC000..0x7B000, 111 sectors at most\)' $prep)) 'prepare: window 0xC000..0x7B000, 111 sectors'
$expP103 = Join-Path $fw 'expected_p103_progmem.bin'
T ((Sha $expP103) -eq (Sha (Join-Path $fake 'updated_expected.bin'))) 'prepare: expected_p103_progmem.bin = the update written over the radio now'

# 4. profile export (read only, the Phase 10.1 kit's script) and its Phase 9 check
$x = Export 'before-p103'
$export = $x.File
T ($x.Code -eq 1 -and (Test-Path $export) -and $x.Text -match 'SAFE WITH WARNINGS') "export: profiles read, Phase 9 check SAFE WITH WARNINGS (exit $($x.Code))"

# 5. the approval helper: refusals, then the real file; -Check on edited files
$ap = Join-Path $logs 'FLASH-APPROVAL-P103.txt'
$common = "-ApprovedBy 'Lab Owner' -Site 'Isolated lab bench' -RfMonitor 'SDR on both bands'"
$r = Run 'New-Dm32P103ApprovalFile.ps1' "$common -RfLog '$rfQuick' -RuntimeLog '$rtLog' -ProfileExport '$export' -GoNoGo 'all gates GO'"
T ($r.Code -eq 1 -and $r.Text -match 'not an all-PASS FULL RF measurement' -and -not (Test-Path $ap)) "approval helper: a QUICK RF REGRESSION log is not evidence (exit $($r.Code))"
$r = Run 'New-Dm32P103ApprovalFile.ps1' "$common -RfLog '$badRf' -RuntimeLog '$rtLog' -ProfileExport '$export' -GoNoGo 'all gates GO'"
T ($r.Code -eq 1 -and $r.Text -match 'RfLog .* is not an all-PASS' -and -not (Test-Path $ap)) "approval helper: a one-band RF log is refused (exit $($r.Code))"
$r = Run 'New-Dm32P103ApprovalFile.ps1' "$common -RfLog '$rfLog' -RuntimeLog '$rtLog' -ProfileExport '$export' -GoNoGo 'all gates go'"
T ($r.Code -eq 1 -and $r.Text -match 'GoNoGo must be typed exactly' -and -not (Test-Path $ap)) "approval helper: go-no-go not typed exactly is refused (exit $($r.Code))"
$r = Run 'New-Dm32P103ApprovalFile.ps1' "$common -RfLog '$rfLog' -RuntimeLog '$rtReplay' -ProfileExport '$export' -GoNoGo 'all gates GO'"
T ($r.Code -eq 1 -and $r.Text -match "holds no 'version' answer" -and -not (Test-Path $ap)) "approval helper: a re-evaluated (-FromLog) runtime log is not evidence (exit $($r.Code))"
$r = Run 'New-Dm32P103ApprovalFile.ps1' "$common -RfLog '$rfLog' -RuntimeLog '$rtP9' -ProfileExport '$export' -GoNoGo 'all gates GO'"
T ($r.Code -eq 1 -and $r.Text -match 'git=4dd4e9d4, not the installed Phase 10 image' -and -not (Test-Path $ap)) "approval helper: the Phase 9 runtime log (Phase 10.1's evidence) is refused (exit $($r.Code))"
$garbage = Join-Path $logs 'garbage.json'
'{"not": "an export"}' | Set-Content -Encoding ascii $garbage
$r = Run 'New-Dm32P103ApprovalFile.ps1' "$common -RfLog '$rfLog' -RuntimeLog '$rtLog' -ProfileExport '$garbage' -GoNoGo 'all gates GO'"
T ($r.Code -eq 1 -and $r.Text -match 'ProfileExport .* rollback check exit [23]' -and -not (Test-Path $ap)) "approval helper: a file that is not a profile export is refused (exit $($r.Code))"
$r = Run 'New-Dm32P103ApprovalFile.ps1' "$common -RfLog '$rfLog' -RuntimeLog '$rtLog' -ProfileExport '$export' -GoNoGo 'all gates GO' -Date '2020-01-01'"
T ($r.Code -eq 1 -and $r.Text -match 'more than 14 days old' -and -not (Test-Path $ap)) "approval helper: an old date is refused (exit $($r.Code))"
$r = Run 'New-Dm32P103ApprovalFile.ps1' "$common -RfLog '$rfLog' -RuntimeLog '$rtLog' -ProfileExport '$export' -GoNoGo 'all gates GO'"
T ($r.Code -eq 0 -and (Test-Path $ap)) "approval helper: written from PASS evidence (exit $($r.Code))"
$bytes = [IO.File]::ReadAllBytes($ap)
$text = [IO.File]::ReadAllText($ap)
T (-not ($bytes | Where-Object { $_ -gt 127 }) -and $bytes[0] -ne 0xEF -and $bytes[0] -ne 0xFF) 'approval file: ASCII, no BOM'
T (($text -split "`r`n").Count -ge 11 -and -not ($text -replace "`r`n", '').Contains("`n")) 'approval file: one key per line, CRLF only'
T ($text -match ('(?m)^image-sha256: ' + (Sha (Join-Path $fw 'rfoundry_dm32_rx-only-sysmgr-p103_codec.bin')).ToLower() + '\r?$')) 'approval file: names the update image from PREP, not typed'
T ($text -match ('(?m)^rollback-image-sha256: ' + (Sha $inst).ToLower() + '\r?$')) 'approval file: names the installed Phase 10 image as the rollback'
$r = Run 'New-Dm32P103ApprovalFile.ps1' "-Check '$ap'"
T ($r.Code -eq 0 -and $r.Text -match 'encoding: ASCII' -and $r.Text -match 'the installer accepts') "approval -Check: the helper's file is accepted (exit $($r.Code))"
$good = Get-Content $ap
function Edited([string]$name, [string]$pattern, [string]$line) {
	$f = Join-Path $logs $name
	($good | ForEach-Object { if ($_ -match $pattern) { $line } else { $_ } } | Where-Object { $_ -ne '<drop>' }) | Set-Content -Encoding ascii $f
	return $f
}
$cases = @(
	@('rb.txt', '^rollback-image-sha256:', ('rollback-image-sha256: ' + (Sha $secImg).ToLower()), 'rollback-image-sha256 must be the installed Phase 10 image', 'the Phase 9 image as the rollback'),
	@('quick.txt', '^rf-before:', "rf-before: $rfQuick", 'rf-before: .* not an all-PASS FULL RF measurement', 'a QUICK RF log written in by hand'),
	@('p9rt.txt', '^runtime-before:', "runtime-before: $rtP9", 'runtime-before: .* not the installed Phase 10 image', 'a Phase 9 runtime log written in by hand'),
	@('img.txt', '^image-sha256:', ('image-sha256: ' + ('ab' * 32)), 'names another image', 'another image'),
	@('nogo.txt', '^go-no-go:', 'go-no-go: NO-GO, full RF pending', "go-no-go must read 'all gates GO'", 'a NO-GO decision'),
	@('noexp.txt', '^profile-export:', '<drop>', "no 'profile-export:' line", 'no profile export')
)
foreach ($c in $cases) {
	$f = Edited $c[0] $c[1] $c[2]
	$r = Run 'New-Dm32P103ApprovalFile.ps1' "-Check '$f'"
	T ($r.Code -eq 1 -and $r.Text -match $c[3]) "approval -Check: $($c[4]) is refused (exit $($r.Code))"
}

# 6. readiness
$r = Run 'Test-Dm32P103Ready.ps1' '-SkipToolCheck'
T ($r.Code -eq 0 -and $r.Text -match 'READY \(tool check SKIPPED') "ready: READY with every file check (exit $($r.Code))"
T ($r.Text -match 'bootloader 0x0000..0xBFFF identical' -and $r.Text -match '0x7B000..0x100000 \(empty sectors, codec slot 0xE8000\) identical \(0 sector' -and $r.Text -match '111 sector\(s\) change, all in 0xC000..0x7B000 \(manifest 111, PREP 111\)') 'ready: bootloader, empty sectors and slot unchanged, exactly 111 sectors, checked by the kit itself'
Copy-Item $ap "$ap.keep"
Copy-Item (Edited 'joined.txt' '^site:' '<drop>') $ap -Force
$r = Run 'Test-Dm32P103Ready.ps1' '-SkipToolCheck'
T ($r.Code -eq 1 -and $r.Text -match 'NOT READY') "ready: an incomplete approval is NOT READY (exit $($r.Code))"

# 7. install refusals; nothing reaches the radio
Clear-Written
$before = Sha (Join-Path $fake 'progmem.bin')
$r = Run 'Install-Dm32P103Image.ps1' '-Port COM9' 'WRITE 00000000'
T ($r.Code -eq 1 -and $r.Text -match 'REFUSED\] update approval' -and (Written).Count -eq 0) "install: an incomplete approval is refused before the radio (exit $($r.Code))"
Remove-Item $ap
$p10ap = Join-Path $logs 'FLASH-APPROVAL-P10.txt'
Copy-Item "$ap.keep" $p10ap
$r = Run 'Install-Dm32P103Image.ps1' '-Port COM9' 'WRITE 00000000'
T ($r.Code -eq 1 -and $r.Text -match 'FLASH-APPROVAL-P103.txt: missing' -and (Written).Count -eq 0) "install: a Phase 10.1 approval file (FLASH-APPROVAL-P10.txt) never covers Phase 10.3 (exit $($r.Code))"
Remove-Item $p10ap
Copy-Item "$ap.keep" $ap -Force
$sha8 = (Sha (Join-Path $fw 'rfoundry_dm32_rx-only-sysmgr-p103_codec.bin')).Substring(0, 8)
$r = Run 'Install-Dm32P103Image.ps1' '-Port COM9' 'WRITE 00000000'
T ($r.Code -ne 0 -and $r.Text -match 'not confirmed' -and (Written).Count -eq 0 -and (Sha (Join-Path $fake 'progmem.bin')) -eq $before) "install: a wrong typed confirmation writes nothing (exit $($r.Code))"
$expBack = [IO.File]::ReadAllBytes($expP103)
$tampered = [byte[]]$expBack.Clone(); $tampered[0x7B010] = $tampered[0x7B010] -bxor 1
[IO.File]::WriteAllBytes($expP103, $tampered)
$r = Run 'Install-Dm32P103Image.ps1' '-Port COM9' "WRITE $sha8"
T ($r.Code -eq 1 -and $r.Text -match '0x7B000..0x100000 .* identical \(1 sector' -and (Written).Count -eq 0) "install: an expected flash that changes a sector at 0x7B000 is refused (exit $($r.Code))"
[IO.File]::WriteAllBytes($expP103, $expBack)
$upd = Join-Path $fw 'rfoundry_dm32_rx-only-sysmgr-p103_codec.bin'
$updBack = [IO.File]::ReadAllBytes($upd)
$t = [byte[]]$updBack.Clone(); $t[0x1000] = $t[0x1000] -bxor 0xFF
[IO.File]::WriteAllBytes($upd, $t)
$r = Run 'Install-Dm32P103Image.ps1' '-Port COM9' "WRITE $sha8"
T ($r.Code -eq 1 -and $r.Text -match 'is the one PREP-SYSMGR-P103.txt checked' -and (Written).Count -eq 0) "install: an update image changed after the prep is refused (exit $($r.Code))"
[IO.File]::WriteAllBytes($upd, $updBack)
$man = Join-Path $kit 'SYSMGR_P103_MANIFEST.txt'
$manBack = [IO.File]::ReadAllText($man)
foreach ($edit in @(@('(?m)^keep-from: 0x7B000', 'keep-from: 0x7A000', 'the Phase 10.1 window 0x7A000'), @('(?m)^keep-from: 0x7B000', 'keep-from: 0xE8000', 'keep-from 0xE8000'),
		@('(?m)^update-sectors-max: 111', 'update-sectors-max: 112', 'update-sectors-max 112'))) {
	[IO.File]::WriteAllText($man, ($manBack -replace $edit[0], $edit[1]))
	$r = Run 'Install-Dm32P103Image.ps1' '-Port COM9' "WRITE $sha8"
	T ($r.Code -ne 0 -and $r.Text -notmatch 'WRITE BEGINS' -and (Written).Count -eq 0) "install: a manifest with $($edit[2]) is refused (exit $($r.Code))"
}
[IO.File]::WriteAllText($man, $manBack)
Move-Item $prep "$prep.away"
$r = Run 'Install-Dm32P103Image.ps1' '-Port COM9' "WRITE $sha8"
T ($r.Code -eq 1 -and $r.Text -match 'PREP-SYSMGR-P103.txt passed' -and (Written).Count -eq 0) "install: no PREP-SYSMGR-P103.txt is refused (exit $($r.Code))"
Move-Item "$prep.away" $prep
$r = Run 'Install-Dm32P103Image.ps1' '-Port COM9x' "WRITE $sha8"
T ($r.Text -match 'COM9x' -and $r.Text -notmatch 'WRITE BEGINS' -and (Written).Count -eq 0) "install: a port that is not COMn is refused by the parameter check (exit $($r.Code))"

# 8. the radio does not hold what the update was made from (data above 0x7B000): refused by --keep-from before any write
$gap = [byte[]]$p10State.Clone(); $gap[0x82000] = 0
Set-Radio $gap
$r = Run 'Install-Dm32P103Image.ps1' '-Port COM9' "WRITE $sha8"
T ($r.Code -eq 2 -and $r.Text -match 'RESULT: NOT WRITTEN' -and $r.Text -match 'keep-from 0x7B000' -and (Written).Count -eq 0) "install: a radio with data above 0x7B000 is refused before the first sector (exit $($r.Code))"
T (Same-Range (Radio) $gap 0 0x100000) 'install: that radio is unchanged'
Set-Radio $p10State
$r = Run 'Test-Dm32P103Progmem.ps1' '-Port COM9 -Against p10'
T ($r.Code -eq 0 -and $r.Text -match 'RESULT: PASS program flash = p10') "progmem check before the update -Against p10: PASS (exit $($r.Code))"

# 9. the update, interrupted, then resumed
$env:DM32_FAKE_STOP_AFTER = '45'
$r = Run 'Install-Dm32P103Image.ps1' '-Port COM9' "WRITE $sha8"
Remove-Item Env:\DM32_FAKE_STOP_AFTER
$mid = Radio
T ($r.Code -eq 3 -and $r.Text -match 'RESULT: INTERRUPTED' -and $r.Text -match 'run the SAME script again') "update interrupted after 45 sectors: exit 3, the stop rules shown (exit $($r.Code))"
T ((Same-Range $mid $p10State 0 0xC000) -and (Same-Range $mid $p10State 0x7B000 0x100000)) 'update interrupted: bootloader, empty sectors and codec slot intact'
T (-not (Same-Range $mid $p10State 0xC000 0x7B000) -and -not (Same-Range $mid $updated 0xC000 0x7B000)) 'update interrupted: the application area is mixed'
$r = Run 'Test-Dm32P103Progmem.ps1' '-Port COM9 -Against p103'
T ($r.Code -eq 1 -and $r.Text -match 'RESULT: FAIL') "progmem check on the mixed flash: FAIL (exit $($r.Code))"
Clear-Written
$r = Run 'Install-Dm32P103Image.ps1' '-Port COM9' "WRITE $sha8"
T ($r.Code -eq 0 -and $r.Text -match 'RESULT: WRITTEN') "update run again: completes (exit $($r.Code))"
T (Same-Range (Radio) $updated 0 0x100000) 'after the update: the whole program flash = expected_p103_progmem.bin'
$r = Run 'Test-Dm32P103Progmem.ps1' '-Port COM9 -Against p103'
T ($r.Code -eq 0 -and $r.Text -match 'RESULT: PASS program flash = p103') "progmem check -Against p103: PASS (exit $($r.Code))"
$addr = @(Written | Where-Object { $_ -match '^progmem ' } | ForEach-Object { [Convert]::ToInt32(($_ -split ' ')[1], 16) })
T ($addr.Count -gt 0 -and @($addr | Where-Object { $_ -lt 0xC000 -or $_ -ge 0x7B000 }).Count -eq 0) "every sector written ($($addr.Count)) lies in 0xC000..0x7B000"
T (@(Written | Where-Object { $_ -notmatch '^progmem ' }).Count -eq 0 -and (Sha (Join-Path $fake 'q128.bin')) -eq $q128Sha) 'the data flash (calibration, profiles) was never written'
T (@($addr | Sort-Object -Unique).Count -le 111) 'at most 111 distinct sectors written'

# 10. run time on the updated image: live through the fake debug tool, then offline
$env:DM32_FAKE_CAPTURE = $cap['31278dd3']
$r = Run 'Test-Dm32P103Runtime.ps1' '-Port COM9 -Image p103'
T ($r.Code -eq 0 -and $r.Text -match 'RESULT: PASS p103 runtime \(git=31278dd3, codec=dm32-049, heap least free \d+ B, least free stack \d+ B, audio stack free \d+ B\)') "runtime -Port -Image p103 (live path): PASS with heap and stack readings (exit $($r.Code))"
$r = Run 'Test-Dm32P103Runtime.ps1' '-Port COM9 -Image p10'
T ($r.Code -eq 1 -and $r.Text -match 'another firmware runs') "runtime -Image p10 on the Phase 10.3 firmware: FAIL (exit $($r.Code))"
$r = Run 'Test-Dm32P103Runtime.ps1' "-Image p103 -FromLog '$(Join-Path $fix 'dm32-runtime-none.capture.txt')'"
T ($r.Code -eq 1) "runtime: an image without the codec FAILS (exit $($r.Code))"

# 11. the primary rollback to Phase 10: profile backup first, then interrupted and resumed
$aside = Join-Path $root 'profiles-aside'
New-Item -ItemType Directory -Force -Path $aside | Out-Null
Move-Item (Join-Path $root 'profiles\*.json') $aside
$rb8 = (Sha $inst).Substring(0, 8)
$r = Run 'Restore-Dm32P10Baseline.ps1' '-Port COM9' "ROLLBACK $rb8"
T ($r.Code -eq 1 -and $r.Text -match 'no profile export' -and (Same-Range (Radio) $updated 0 0x100000)) "rollback: refused without a profile backup (exit $($r.Code))"
Move-Item (Join-Path $aside '*.json') (Join-Path $root 'profiles')     # the approval names one of them
$r = Run 'Restore-Dm32P10Baseline.ps1' "-Port COM9 -ProfileExport '$garbage'" "ROLLBACK $rb8"
T ($r.Code -eq 1 -and $r.Text -match 'not a profile export' -and (Same-Range (Radio) $updated 0 0x100000)) "rollback: a file that is not an export is refused (exit $($r.Code))"
$rbBack = [IO.File]::ReadAllBytes($inst)
$t = [byte[]]$rbBack.Clone(); $t[0x2000] = $t[0x2000] -bxor 0xFF
[IO.File]::WriteAllBytes($inst, $t)
$r = Run 'Restore-Dm32P10Baseline.ps1' '-Port COM9 -Emergency' "ROLLBACK $rb8"
T ($r.Code -eq 1 -and $r.Text -match 'not the installed Phase 10 image' -and (Same-Range (Radio) $updated 0 0x100000)) "rollback: a changed rollback image is refused, -Emergency too (exit $($r.Code))"
[IO.File]::WriteAllBytes($inst, $rbBack)
T (Profiles 'hazard') 'fake radio: a profile with a disabled site stored unparked'
$x = Export 'before-rollback'
T ($x.Code -eq 2) "export before rollback: the Phase 9 check says HAZARD (exit $($x.Code))"
$r = Run 'Restore-Dm32P10Baseline.ps1' '-Port COM9' 'ROLLBACK 00000000'
T ($r.Code -ne 0 -and $r.Text -match 'the profile backup reads' -and $r.Text -match 'not confirmed' -and (Same-Range (Radio) $updated 0 0x100000)) "rollback to Phase 10: a Phase 9 hazard does not block it (same storage); a wrong confirmation writes nothing (exit $($r.Code))"
$env:DM32_FAKE_STOP_AFTER = '30'
$r = Run 'Restore-Dm32P10Baseline.ps1' '-Port COM9' "ROLLBACK $rb8"
Remove-Item Env:\DM32_FAKE_STOP_AFTER
$mid = Radio
T ($r.Code -eq 3 -and $r.Text -match 'RESULT: INTERRUPTED') "rollback interrupted after 30 sectors: exit 3 (exit $($r.Code))"
T ((Same-Range $mid $p10State 0 0xC000) -and (Same-Range $mid $p10State 0x7B000 0x100000)) 'rollback interrupted: bootloader, empty sectors and codec slot intact'
$r = Run 'Restore-Dm32P10Baseline.ps1' '-Port COM9' "ROLLBACK $rb8"
T ($r.Code -eq 0 -and $r.Text -match 'RESULT: WRITTEN') "rollback run again: completes (exit $($r.Code))"
T (Same-Range (Radio) $p10State 0 0x100000) 'after the rollback: the whole program flash = the installed Phase 10 state (080eaf79 in the real tree)'
$r = Run 'Test-Dm32P103Progmem.ps1' '-Port COM9 -Against p10'
T ($r.Code -eq 0 -and $r.Text -match 'RESULT: PASS program flash = p10') "progmem check -Against p10: PASS (exit $($r.Code))"
$env:DM32_FAKE_CAPTURE = $cap['928a40b9']
$r = Run 'Test-Dm32P103Runtime.ps1' '-Port COM9 -Image p10'
T ($r.Code -eq 0 -and $r.Text -match 'RESULT: PASS p10 runtime \(git=928a40b9') "runtime -Port -Image p10 after the rollback: PASS (exit $($r.Code))"

# 12. the secondary recovery to Phase 9, from the updated state: the profile check, interrupted and resumed
$r = Run 'Install-Dm32P103Image.ps1' '-Port COM9' "WRITE $sha8"
T ($r.Code -eq 0 -and (Same-Range (Radio) $updated 0 0x100000)) "update again after the rollback (exit $($r.Code))"
$sec8 = (Sha $secImg).Substring(0, 8)
$r = Run 'Restore-Dm32P9Recovery.ps1' '-Port COM9' "RECOVER $sec8"
T ($r.Code -eq 1 -and $r.Text -match 'found a HAZARD' -and (Same-Range (Radio) $updated 0 0x100000)) "recovery to Phase 9: refused on a HAZARD, nothing written (exit $($r.Code))"
T (Profiles 'warn') 'fake radio: the profile saved by Phase 10.3 (disabled site parked)'
$x = Export 'before-recovery'
T ($x.Code -eq 1) "export before the recovery: SAFE WITH WARNINGS (exit $($x.Code))"
$r = Run 'Restore-Dm32P9Recovery.ps1' '-Port COM9' "RECOVER $sec8"
T ($r.Code -eq 1 -and $r.Text -match 'AcceptProfileWarnings') "recovery: warnings need -AcceptProfileWarnings (exit $($r.Code))"
$r = Run 'Restore-Dm32P9Recovery.ps1' '-Port COM9 -AcceptProfileWarnings' "ROLLBACK $sec8"
T ($r.Code -ne 0 -and $r.Text -match 'not confirmed' -and (Same-Range (Radio) $updated 0 0x100000)) "recovery: the rollback's word (ROLLBACK) is not the recovery's (RECOVER): nothing written (exit $($r.Code))"
$env:DM32_FAKE_STOP_AFTER = '50'
$r = Run 'Restore-Dm32P9Recovery.ps1' '-Port COM9 -AcceptProfileWarnings' "RECOVER $sec8"
Remove-Item Env:\DM32_FAKE_STOP_AFTER
$mid = Radio
T ($r.Code -eq 3 -and $r.Text -match 'RESULT: INTERRUPTED' -and (Same-Range $mid $p9State 0x7B000 0x100000)) "recovery interrupted after 50 sectors: exit 3, slot intact (exit $($r.Code))"
$r = Run 'Restore-Dm32P9Recovery.ps1' '-Port COM9 -AcceptProfileWarnings' "RECOVER $sec8"
T ($r.Code -eq 0 -and $r.Text -match 'RESULT: WRITTEN') "recovery run again: completes (exit $($r.Code))"
T (Same-Range (Radio) $p9State 0 0x100000) 'after the recovery: the whole program flash = the Phase 9 state (af98e843 in the real tree)'
$r = Run 'Test-Dm32P103Progmem.ps1' '-Port COM9 -Against sysmgr'
T ($r.Code -eq 0 -and $r.Text -match 'RESULT: PASS program flash = sysmgr') "progmem check -Against sysmgr: PASS (exit $($r.Code))"
$env:DM32_FAKE_CAPTURE = $cap['4dd4e9d4']
$r = Run 'Test-Dm32P103Runtime.ps1' '-Port COM9 -Image sysmgr'
T ($r.Code -eq 0 -and $r.Text -match 'RESULT: PASS sysmgr runtime \(git=4dd4e9d4') "runtime -Port -Image sysmgr after the recovery: PASS (exit $($r.Code))"

# 13. from Phase 9 the primary rollback image brings back Phase 10
$x = Export 'on-p9'
$r = Run 'Restore-Dm32P10Baseline.ps1' "-Port COM9 -ProfileExport '$($x.File)'" "ROLLBACK $rb8"
T ($r.Code -eq 0 -and (Same-Range (Radio) $p10State 0 0x100000)) "from Phase 9, the primary rollback restores exactly the Phase 10 state (exit $($r.Code))"

# 14. an update interrupted, then each emergency way out from the mixed flash (no profile export possible)
$env:DM32_FAKE_STOP_AFTER = '60'
$r = Run 'Install-Dm32P103Image.ps1' '-Port COM9' "WRITE $sha8"
Remove-Item Env:\DM32_FAKE_STOP_AFTER
T ($r.Code -eq 3) "update interrupted again (exit $($r.Code))"
Remove-Item (Join-Path $root 'profiles\*.json')
$r = Run 'Restore-Dm32P9Recovery.ps1' '-Port COM9 -Emergency' "RECOVER $sec8"
T ($r.Code -eq 0 -and $r.Text -match 'profile check is SKIPPED' -and (Same-Range (Radio) $p9State 0 0x100000)) "emergency secondary recovery from the mixed flash: exactly the Phase 9 state (exit $($r.Code))"
$env:DM32_FAKE_STOP_AFTER = '40'
$r = Run 'Restore-Dm32P10Baseline.ps1' '-Port COM9 -Emergency' "ROLLBACK $rb8"
Remove-Item Env:\DM32_FAKE_STOP_AFTER
T ($r.Code -eq 3) "primary rollback from Phase 9 interrupted (exit $($r.Code))"
$r = Run 'Restore-Dm32P10Baseline.ps1' '-Port COM9 -Emergency' "ROLLBACK $rb8"
T ($r.Code -eq 0 -and $r.Text -match 'backup check is SKIPPED' -and (Same-Range (Radio) $p10State 0 0x100000)) "emergency primary rollback from the mixed flash: exactly the Phase 10 state (exit $($r.Code))"
T ((Sha (Join-Path $fake 'q128.bin')) -eq $q128Sha) 'the data flash is unchanged after every run'

foreach ($j in $junctions) { [IO.Directory]::Delete($j, $false) }    # the junctions only, first: never recurse into the checkout
Remove-Item -Recurse -Force $root
Write-Host ''
if ($script:fails -eq 0) { Write-Host "RESULT: all $script:count Phase 10.3 update kit tests PASS (emulated radio, synthetic files)"; exit 0 }
Write-Host "RESULT: $script:fails of $script:count FAILED"
exit 1
