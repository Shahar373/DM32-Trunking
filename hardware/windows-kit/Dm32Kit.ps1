# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
# Shared settings and guards for the DM-32UV lab kit. Dot-source it: . "$PSScriptRoot\Dm32Kit.ps1"
#
# Every script in this kit only reads: it lists ports, checks files, or runs an upstream tool with a fixed argument
# list that contains no write. Invoke-Dm32Py refuses to start any command whose arguments contain a write, an erase,
# a flash, a firmware load or a setting change, whatever the caller passes, so a typo or an edit cannot turn a read
# into a write. There is deliberately no flash or restore script.
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
# Python buffers its output when it goes into a pipe: without this, a prompt such as stubtool's "switch it ON now"
# would show only after the run has ended
$env:PYTHONUNBUFFERED = '1'

# The upstream commit this kit was checked against (this repository's submodule pin)
$Dm32UpstreamPin = 'a8941a69a2bf0f6846bae4a0739b6e55ff9772f4'
# Baofeng's DM32.NRF.01.049 stock file, DM32_NRF_049_20251017.bin (upstream codec_maps/dm32/dm32-nrf-049.json)
$Dm32StockNrf049Sha256 = 'AFF6B4DC09DCCE45847173DEFBA26E94157CC628AF86826E21E5AF227BDC52DD'
$Dm32ProgmemSize = 1MB
$Dm32DataFlashSize = 16MB

# Default layout on the lab PC; every script takes -Root to change it
function Get-Dm32Paths([string]$Root = 'C:\dm32') {
	[pscustomobject]@{
		Root       = $Root
		Upstream   = Join-Path $Root 'RadioFoundry'		# upstream checkout at $Dm32UpstreamPin
		Project    = Join-Path $Root 'DM32-Trunking'		# this repository
		Backup     = Join-Path $Root 'backup'
		Stock      = Join-Path $Root 'stock'
		Logs       = Join-Path $Root 'logs'
		StubTool   = Join-Path $Root 'RadioFoundry\stub\stubtool.py'
		Loader     = Join-Path $Root 'RadioFoundry\tools\serial_loader.py'
		DebugTool  = Join-Path $Root 'RadioFoundry\tools\rfoundry_debug.py'
		Verify     = Join-Path $Root 'DM32-Trunking\tools\verify-dm32-backup.py'
		FlashProbe = Join-Path $Root 'DM32-Trunking\tools\dm32-flash-probe.py'
	}
}

# Flags that would change the radio, refused in every command the kit runs:
#   stubtool:      --write-app --write-test --write-q128 --write-progmem, any --erase, --boot (resets the radio after a
#                  write), --rfoundry-enter, --attach
#   serial_loader: --yes; an image or --stock without --dry-run (checked below)
$Dm32WriteFlags = @('^--write', '^--erase', '^--flash', '^--boot', '^--rfoundry-enter$', '^--attach$', '^--yes$', '^-y$')
# rfoundry_debug.py: only these commands, which read (upstream docs/spec/debuglink.md). Refused are, among others:
# crash clear / crash test, watchdog test, storage claim, reg ADDR VALUE, detour, key presses and settings.
$Dm32DebugReadCommands = @('version', 'diag', 'view', 'support', 'crash')

function Assert-Dm32ReadOnly([string[]]$PyArgs) {
	foreach ($a in $PyArgs) {
		foreach ($pat in $Dm32WriteFlags) {
			if ($a -match $pat) {
				throw "Refused: '$a' would change the radio. This kit only reads."
			}
		}
	}
	$script = if ($PyArgs.Count -gt 0) { Split-Path -Leaf $PyArgs[0] } else { '' }
	if ($script -eq 'serial_loader.py') {
		if (-not ($PyArgs -contains '--dry-run' -or $PyArgs -contains '--probe' -or $PyArgs -contains '--list-ports' -or
			  $PyArgs -contains '--self-test')) {
			throw 'Refused: serial_loader.py without --dry-run, --probe, --list-ports or --self-test writes the radio.'
		}
	}
	if ($script -eq 'rfoundry_debug.py') {
		# the command is the first argument after the options (--port X, --timeout X)
		$i = 1
		while ($i -lt $PyArgs.Count -and $PyArgs[$i].StartsWith('--')) { $i += 2 }
		$cmd = if ($i -lt $PyArgs.Count) { $PyArgs[$i] } else { '' }
		if ($Dm32DebugReadCommands -notcontains $cmd) {
			throw "Refused: rfoundry_debug.py '$cmd' is not one of the read-only commands ($($Dm32DebugReadCommands -join ', '))."
		}
		if ($cmd -eq 'crash' -and $i + 1 -lt $PyArgs.Count) {
			throw 'Refused: crash with an argument (clear, test) changes the radio; plain crash only shows the record.'
		}
	}
	if ($script -eq 'stubtool.py' -and -not ($PyArgs -contains '--self-test' -or $PyArgs -contains '--probe' -or
			($PyArgs -match '^--(progmem|q128|verify-progmem|verify-q128)$').Count -gt 0)) {
		throw 'Refused: stubtool.py is run here only to read (--progmem, --q128, --verify-*, --probe, --self-test).'
	}
}

function New-Dm32Log([string]$Name, [string]$Root = 'C:\dm32') {
	$p = Get-Dm32Paths $Root
	New-Item -ItemType Directory -Force -Path $p.Logs | Out-Null
	$file = Join-Path $p.Logs ("{0}-{1}.log" -f (Get-Date -Format 'yyyyMMdd-HHmmss'), $Name)
	"# $Name, $(Get-Date -Format o), $env:COMPUTERNAME" | Set-Content -Encoding utf8 $file
	return $file
}

function Write-Dm32Log([string]$Log, [string]$Text) {
	Write-Host $Text
	Add-Content -Encoding utf8 -Path $Log -Value $Text
}

# Runs a native command and returns its stdout and stderr lines as strings; the exit code stays in $LASTEXITCODE.
# Windows PowerShell 5.1 turns every stderr line of a redirected native command into an error record, and with
# $ErrorActionPreference = 'Stop' (set above) the first one ends the script with NativeCommandError. So the
# preference is relaxed for this call only. Arguments must not contain double quotes: 5.1 passes them on unescaped.
function Invoke-Dm32Native([string]$Exe, [string[]]$Arguments, [switch]$Echo) {
	foreach ($a in $Arguments) { if ($a.Contains('"')) { throw "argument with a double quote refused: $a" } }
	$ErrorActionPreference = 'Continue'
	# each line goes to the screen as it comes (prompts, progress), and is also returned for the log
	$out = & $Exe @Arguments 2>&1 | ForEach-Object { $s = "$_"; if ($Echo) { Write-Host ("  " + $s) }; $s }
	return , ([string[]]$out)
}

# Runs Windows Python ("py") with the given arguments after the read-only check; output goes to the screen and the log.
# Returns the exit code.
function Invoke-Dm32Py([string]$Log, [string[]]$PyArgs) {
	Assert-Dm32ReadOnly $PyArgs
	Write-Dm32Log $Log ("> py " + ($PyArgs -join ' '))
	$out = Invoke-Dm32Native 'py' $PyArgs -Echo
	$code = $LASTEXITCODE
	foreach ($line in $out) { Add-Content -Encoding utf8 -Path $Log -Value ("  " + $line) }	# already on the screen
	Write-Dm32Log $Log "  (exit $code)"
	return $code
}

function Get-Dm32Sha256([string]$Path) {
	return (Get-FileHash -Algorithm SHA256 -LiteralPath $Path).Hash
}

# The owner types the exact phrase, or nothing happens
function Confirm-Dm32([string]$What, [string]$Phrase) {
	Write-Host ""
	Write-Host $What -ForegroundColor Yellow
	$answer = Read-Host "Type '$Phrase' to go on, anything else to stop"
	if ($answer -cne $Phrase) {
		throw 'Stopped: not confirmed.'
	}
}
