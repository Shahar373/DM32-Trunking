# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
<#
.SYNOPSIS
The DM-32UV Tier III receive lab on the Windows PC (research/29g): synthetic signals, offline verification, read-only
counter collection, before/after comparison, reports and the bench procedure of an approved case. Runs
..\..\tools\dm32-lab.py with Windows Python ("py").

.DESCRIPTION
Actions:
  matrix      the test matrix: each case's level (SIMULATION, HOST, PHYSICAL), approval and what passes
  signals     the synthetic corpus and one file per case into -Dir (default C:\dm32\lab\signals); -Bench adds the
              960 kS/s cs16 files a bench generator plays (only after an approval; this script never plays them)
  verify      offline: every file of -Dir through the independent analyzer, the corpus through its decoders
  collect     read-only snapshots of the radio's counters (-Port, -Label) into C:\dm32\lab\runs: the debug link's
              "view" command only, checked by Dm32Kit.ps1's read-only guard; identities, frequencies, payload and
              residual values are dropped before anything is written
              (a section the debug tool cannot name comes from one full "view" walk; the snapshot records which
              sections the image has and its diagnostic version, t3m.diag)
  compare     -Before and -After snapshots against -Case: counter deltas, rates, PASS / FAIL / INCONCLUSIVE
              (INCONCLUSIVE when a counter went down or the engine started again between them: AC9)
  reference   AC0, before any radio is judged: -Analysis, the analyzer's JSON of the reference receiver's capture
              of the generator: READY (exit 0) or NOT_READY (exit 1), and the offset correction it suggests
  report      every compare in -Dir (default C:\dm32\lab\runs) into lab-report.csv and lab-report.json
  bench-plan  prints the bench steps of one PHYSICAL case when -Approval holds a complete, matching approval;
              it starts nothing, plays nothing and keys nothing

Nothing here writes or flashes the radio, and nothing transmits: there is no transmit action in the lab tool, the
generator is started by the operator by hand, after the approval. A firmware counter is the firmware's own reading,
never an RF measurement (Record-Dm32RfTest.ps1 with an instrument is).

Exit codes: 0 PASS (or done), 1 FAIL, 2 refused or a usage error, 3 INCONCLUSIVE.

.EXAMPLE
.\Invoke-Dm32Lab.ps1 -Action signals
.\Invoke-Dm32Lab.ps1 -Action verify
.\Invoke-Dm32Lab.ps1 -Action collect -Port COM4 -Label p1-before
.\Invoke-Dm32Lab.ps1 -Action compare -Case P1 -Before C:\dm32\lab\runs\p1-before.json -After C:\dm32\lab\runs\p1-after.json
.\Invoke-Dm32Lab.ps1 -Action reference -Analysis C:\dm32\lab\runs\reference.json -FreqHz 446000000
.\Invoke-Dm32Lab.ps1 -Action bench-plan -Case P1 -Approval C:\dm32\lab\approval.json
#>
param(
	[Parameter(Mandatory)][ValidateSet('matrix', 'signals', 'verify', 'collect', 'compare', 'reference', 'report', 'bench-plan')]
	[string]$Action,
	[string]$Root = 'C:\dm32',
	[string]$Dir = '',
	[string[]]$Case = @(),
	[switch]$Bench,
	[ValidatePattern('^(COM\d+)?$')][string]$Port = '',
	[ValidatePattern('^[A-Za-z0-9_.-]*$')][string]$Label = '',
	[double]$EverySeconds = 5,
	[int]$Count = 1,
	[string]$Before = '',
	[string]$After = '',
	[string]$Approval = '',
	[string]$Analysis = '',
	[double]$FreqHz = 0,
	[switch]$ShowAll
)
. "$PSScriptRoot\..\windows-kit\Dm32Kit.ps1"
$p = Get-Dm32Paths $Root
$tool = (Resolve-Path (Join-Path $PSScriptRoot '..\..\tools\dm32-lab.py')).Path
$labDir = Join-Path $Root 'lab'
$log = New-Dm32Log ('lab-' + $Action) $Root
# -Case S1,S2 also works through powershell.exe -File, which passes the list as one string
$Case = @($Case | ForEach-Object { $_ -split ',' } | Where-Object { $_ -ne '' })

function Fail-Usage([string]$why) {
	Write-Dm32Log $log "[REFUSED] $why"
	exit 2
}

$a = @($tool)
switch ($Action) {
	'matrix' { $a += 'matrix' }
	'signals' {
		if ($Dir -eq '') { $Dir = Join-Path $labDir 'signals' }
		$a += @('signals', '--out', $Dir)
		if ($Bench) { $a += '--bench' }
		foreach ($c in $Case) { $a += @('--case', $c) }
	}
	'verify' {
		if ($Dir -eq '') { $Dir = Join-Path $labDir 'signals' }
		$a += @('verify', '--dir', $Dir)
		if ($ShowAll) { $a += '--verbose' }
	}
	'collect' {
		if ($Port -eq '') { Fail-Usage 'collect needs -Port COMn' }
		if ($Label -eq '') { Fail-Usage 'collect needs -Label (letters, digits, dot, dash, underscore)' }
		if (-not (Test-Path $p.DebugTool)) { Fail-Usage "$($p.DebugTool) not found" }
		if ($Count -lt 1 -or $EverySeconds -lt 0) { Fail-Usage '-Count is at least 1, -EverySeconds at least 0' }
		# the same guard as every kit command, on the only commands the collector runs (once per section, and the
		# full walk for a section the debug tool cannot name)
		foreach ($s in @('core', 't3', 't3_mgr', 't3_rx_diag', 'dmr_rx', 'freq_diag', 'tasks', 'dmr_call')) {
			Assert-Dm32ReadOnly @($p.DebugTool, '--port', $Port, 'view', '--section', $s, '--json')
		}
		Assert-Dm32ReadOnly @($p.DebugTool, '--port', $Port, 'view', '--json')
		$a += @('collect', '--label', $Label, '--out', (Join-Path $labDir 'runs'), '--port', $Port, '--debug-tool',
			$p.DebugTool, '--every', "$EverySeconds", '--count', "$Count")
	}
	'compare' {
		if ($Case.Count -ne 1) { Fail-Usage 'compare needs one -Case' }
		if (-not (Test-Path $Before) -or -not (Test-Path $After)) { Fail-Usage 'compare needs -Before and -After snapshot files' }
		$a += @('compare', $Before, $After, '--case', $Case[0])
		if ($Dir -ne '') { $a += @('--out', $Dir) }
	}
	'reference' {
		if (-not (Test-Path $Analysis)) { Fail-Usage 'reference needs -Analysis (dmr-4fsk-analyze.py --json of the reference capture)' }
		$a += @('reference', $Analysis)
		if ($FreqHz -gt 0) { $a += @('--freq-hz', "$FreqHz") }
		if ($Dir -ne '') { $a += @('--out', $Dir) }
	}
	'report' {
		if ($Dir -eq '') { $Dir = Join-Path $labDir 'runs' }
		$a += @('report', $Dir)
	}
	'bench-plan' {
		if ($Case.Count -ne 1) { Fail-Usage 'bench-plan needs one -Case' }
		if (-not (Test-Path $Approval)) { Fail-Usage 'bench-plan needs -Approval (a filled approval.json; see LAB_GUIDE_HE.md)' }
		$a += @('bench-plan', '--case', $Case[0], '--approval', $Approval)
	}
}
$code = Invoke-Dm32Py $log $a
switch ($code) {
	0 { Write-Dm32Log $log "RESULT: $Action done (exit 0)." }
	1 { Write-Dm32Log $log "RESULT: $Action FAIL (exit 1)." }
	3 { Write-Dm32Log $log "RESULT: $Action INCONCLUSIVE (exit 3): not enough data or a counter missing; not a PASS." }
	default { Write-Dm32Log $log "RESULT: $Action refused or did not run (exit $code)." }
}
exit $code
