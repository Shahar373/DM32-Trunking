# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
<#
.SYNOPSIS
Runs the PROPOSED Phase 10.3 -> Phase 10.9 update kit (hardware\sysmgr-p109-kit) under Windows PowerShell 5.1 against
an EMULATED radio, in a synthetic C:\dm32 tree under %TEMP% (CI job "windows-ps"): the offline preparation of
profiles A and B and its refusal of a wrong image, the readiness check, and the negative controls: while the manifest
says PROPOSED the update and the rollback refuse before opening a port and nothing reaches the radio; with the
manifest switched to APPROVED in the TEMPORARY tree only, the update still refuses without the approval file.

.DESCRIPTION
Nothing here opens a serial port or can reach a radio. tests\windows\make_p109_world.py makes every file: random
stand-in images of the real sizes, a random codec in the NRF-049 layout, a random backup and data flash, manifests
naming THOSE files. tests\windows\fake\dm32-stubtool.py stands in for the write tool and logs every write it is asked
for into fake\written.log: the test checks that log stays empty.

.EXAMPLE
powershell -NoProfile -ExecutionPolicy Bypass -File tests\windows\Invoke-SysmgrP109Tests.ps1
#>
$ErrorActionPreference = 'Stop'
$repo = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$root = Join-Path ([IO.Path]::GetTempPath()) ('dm32-p109-' + [guid]::NewGuid().ToString('N').Substring(0, 8))
$kit = Join-Path $root 'DM32-Trunking\hardware\sysmgr-p109-kit'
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
function Run([string]$name, [string]$params, [string]$answer = '') {
	$ErrorActionPreference = 'Continue'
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
function Written { $f = Join-Path $fake 'written.log'; if (Test-Path $f) { return @(Get-Content $f) } else { return @() } }

Write-Host "PowerShell $($PSVersionTable.PSVersion) ($($PSVersionTable.PSEdition))"

# 0. every kit script parses with PowerShell's own parser and is ASCII
foreach ($f in (Get-ChildItem (Join-Path $repo 'hardware\sysmgr-p109-kit') -Filter *.ps1)) {
	$tokens = $null; $errors = $null
	[System.Management.Automation.Language.Parser]::ParseFile($f.FullName, [ref]$tokens, [ref]$errors) | Out-Null
	T ($errors.Count -eq 0) ("parse {0}{1}" -f $f.Name, $(if ($errors.Count) { ': ' + (($errors | ForEach-Object { "line $($_.Extent.StartLineNumber): $($_.Message)" }) -join '; ') } else { '' }))
	T (-not ([IO.File]::ReadAllBytes($f.FullName) | Where-Object { $_ -gt 127 })) "ASCII $($f.Name)"
}
$gitMan = Join-Path $repo 'hardware\sysmgr-p109-kit\SYSMGR_P109_MANIFEST.txt'
T (Select-String -Quiet -Pattern '^approval-status: PROPOSED' $gitMan) 'the Git manifest says approval-status: PROPOSED'

# 1. the synthetic tree; upstream through one junction per directory
T ((Invoke-PyTool @((Join-Path $repo 'tests\windows\make_p109_world.py'), '--repo', $repo, '--root', $root)) -eq 0) 'synthetic C:\dm32 tree made (the fake radio holds the installed Phase 10.3 image)'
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
New-Item -ItemType Directory -Force -Path $logs | Out-Null
$env:DM32_FAKE_DIR = $fake
$env:DM32_FAKE_LOG = Join-Path $fake 'written.log'
Remove-Item Env:\DM32_FAKE_STOP_AFTER -ErrorAction SilentlyContinue
$radioSha = Sha (Join-Path $fake 'progmem.bin')
$q128Sha = Sha (Join-Path $fake 'q128.bin')
T ($radioSha -eq (Sha (Join-Path $fw 'expected_p103_progmem.bin'))) 'the radio now is the installed Phase 10.3 program flash'

# 2. offline preparation of both profiles
foreach ($kp in @('A', 'B')) {
	$r = Run 'New-Dm32P109Image.ps1' "-Profile $kp"
	$prep = Join-Path $fw "PREP-SYSMGR-P109$kp.txt"
	T ($r.Code -eq 0 -and (Test-Path $prep) -and (Select-String -Quiet -SimpleMatch "RESULT: sysmgr Phase 10.9 profile $kp update ready (offline, PROPOSED)" $prep)) "profile ${kp}: prepared offline (exit $($r.Code))"
	T ((Select-String -Quiet -Pattern '^update-sectors: 111 ' $prep) -and (Select-String -Quiet -Pattern 'rehearsal n: ' $prep)) "profile ${kp}: 111 sectors (window not widened), rehearsals a..n"
}
# a wrong image is refused before the Python preparation runs
$imgA = Join-Path $fw 'rfoundry_dm32_rx-only-sysmgr-p109a.bin'
$keep = [IO.File]::ReadAllBytes($imgA)
$bad = [byte[]]$keep.Clone(); $bad[100] = $bad[100] -bxor 1
[IO.File]::WriteAllBytes($imgA, $bad)
$r = Run 'New-Dm32P109Image.ps1' '-Profile A'
T ($r.Code -eq 1 -and $r.Text -match 'REFUSED.*is not the profile A image') "a changed profile A image is refused (exit $($r.Code))"
[IO.File]::WriteAllBytes($imgA, $keep)

# 3. readiness: every file check passes; the approval status and the approval fail
$r = Run 'Test-Dm32P109Ready.ps1' '-Profile A'
$failLines = @($r.Out | Where-Object { $_ -match '\[FAIL\]' })
T ($r.Code -eq 1 -and $r.Text -match 'RESULT: NOT READY') "readiness: NOT READY while PROPOSED (exit $($r.Code))"
T ($failLines.Count -eq 2 -and ($failLines -join ' ') -match 'PROPOSED') "readiness: only the approval status and the approval fail ($($failLines.Count) FAIL line(s))"

# 4. negative controls: no write while PROPOSED
foreach ($s in @(@('Install-Dm32P109Image.ps1', 'WRITE 00000000'), @('Restore-Dm32P103Baseline.ps1', 'ROLLBACK 00000000'))) {
	foreach ($kp in @('A', 'B')) {
		$r = Run $s[0] "-Profile $kp -Port COM9" $s[1]
		T ($r.Code -eq 1 -and $r.Text -match 'RESULT: REFUSED \(PROPOSED\)' -and $r.Text -notmatch 'TEST TYPES') "$($s[0]) -Profile ${kp}: refused before any prompt while PROPOSED (exit $($r.Code))"
	}
}
T ((Written).Count -eq 0) 'nothing was written to the emulated radio'
T ((Sha (Join-Path $fake 'progmem.bin')) -eq $radioSha) 'the emulated radio still holds the Phase 10.3 program flash'

# 5. APPROVED in the temporary tree only: the other gates still hold (no approval file)
T ((Invoke-PyTool @((Join-Path $repo 'tests\windows\make_p109_world.py'), '--repo', $repo, '--root', $root, '--approved')) -eq 0) 'temporary tree manifest switched to APPROVED (test)'
$r = Run 'Install-Dm32P109Image.ps1' '-Profile A -Port COM9' 'WRITE 00000000'
T ($r.Code -eq 1 -and $r.Text -match 'FLASH-APPROVAL-P109' -and $r.Text -notmatch 'TEST TYPES') "APPROVED manifest without the approval file: still refused (exit $($r.Code))"
T ((Written).Count -eq 0 -and (Sha (Join-Path $fake 'progmem.bin')) -eq $radioSha) 'still nothing written'
T ((Sha (Join-Path $fake 'q128.bin')) -eq $q128Sha) 'the data flash is unchanged'

foreach ($j in $junctions) { [IO.Directory]::Delete($j, $false) }    # the junctions only, first: never recurse into the checkout
Remove-Item -Recurse -Force $root
Write-Host ''
if ($script:fails -eq 0) { Write-Host "RESULT: all $script:count PROPOSED Phase 10.9 kit tests PASS (emulated radio, synthetic files)"; exit 0 }
Write-Host "RESULT: $script:fails of $script:count FAILED"
exit 1
