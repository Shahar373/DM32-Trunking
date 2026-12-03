# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
<#
.SYNOPSIS
Checks the lab PC before anything touches the radio (step 2): Python, pyserial, the upstream tools at the pinned
commit, their self-tests, this project's checker, and the stock file's SHA-256 if it is there. Needs no radio.

.EXAMPLE
.\Test-Dm32Tools.ps1
#>
param([string]$Root = 'C:\dm32')
. "$PSScriptRoot\Dm32Kit.ps1"
$p = Get-Dm32Paths $Root
$log = New-Dm32Log 'tools' $Root
$bad = 0
function Check([bool]$ok, [string]$what) {
	$tag = if ($ok) { 'PASS' } else { 'FAIL'; $script:bad++ }
	Write-Dm32Log $log "[$tag] $what"
}

$py = Get-Command py -ErrorAction SilentlyContinue
Check ($null -ne $py) 'Windows Python launcher (py) on PATH'
if ($py) {
	# No double quotes inside the Python code: Windows PowerShell 5.1 does not escape them for native commands.
	$ver = (Invoke-Dm32Native 'py' @('-c', 'import sys; print(chr(46).join(map(str, sys.version_info[:2])))')) | Select-Object -First 1
	$verOk = ($LASTEXITCODE -eq 0) -and ("$ver" -match '^\d+\.\d+$') -and ([version]"$ver" -ge [version]'3.11')
	Check $verOk "Python $ver (3.11 or later)"
	Invoke-Dm32Native 'py' @('-c', 'import serial') | Out-Null
	Check ($LASTEXITCODE -eq 0) 'pyserial installed (py -m pip install pyserial)'
}

Check (Test-Path $p.StubTool) "upstream stub\stubtool.py at $($p.StubTool)"
Check (Test-Path $p.Loader) "upstream tools\serial_loader.py at $($p.Loader)"
Check (Test-Path $p.DebugTool) "upstream tools\rfoundry_debug.py at $($p.DebugTool)"
Check (Test-Path $p.Verify) "this project's tools\verify-dm32-backup.py at $($p.Verify)"
if (Get-Command git -ErrorAction SilentlyContinue) {
	$head = (Invoke-Dm32Native 'git' @('-C', $p.Upstream, 'rev-parse', 'HEAD')) | Select-Object -First 1
	Check ("$head" -eq $Dm32UpstreamPin) "upstream checkout at the pinned commit $Dm32UpstreamPin (found $head)"
	$dirty = Invoke-Dm32Native 'git' @('-C', $p.Upstream, 'status', '--porcelain')
	Check ([string]::IsNullOrWhiteSpace("$dirty")) 'upstream checkout has no local changes'
} else {
	Check $false 'git on PATH (to check the upstream commit)'
}

if ($py -and (Test-Path $p.StubTool)) {
	Check ((Invoke-Dm32Py $log @($p.StubTool, '--self-test')) -eq 0) 'stubtool.py --self-test'
}
if ($py -and (Test-Path $p.Loader)) {
	Check ((Invoke-Dm32Py $log @($p.Loader, '--self-test')) -eq 0) 'serial_loader.py --self-test'
}

$stock = Join-Path $p.Stock 'DM32_NRF_049_20251017.bin'
if (Test-Path $stock) {
	$h = Get-Dm32Sha256 $stock
	Check ($h -eq $Dm32StockNrf049Sha256) "stock file SHA-256 $h (expected $Dm32StockNrf049Sha256)"
} else {
	Write-Dm32Log $log "[INFO] no stock file at $stock yet (Baofeng's official DM32_NRF_049_20251017.bin; needed for the restore plan and the codec)"
}

Write-Dm32Log $log ''
Write-Dm32Log $log ($(if ($bad) { "$bad check(s) failed: fix them before going on." } else { 'All checks passed.' }))
Write-Dm32Log $log "Log: $log"
exit [int]($bad -ne 0)
