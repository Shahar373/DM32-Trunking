# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
<#
.SYNOPSIS
Walks the operator through the external RF measurement of ..\RF_MONITOR_PLAN.md and records it: baselines, the
positive control, each transmit attempt with its time window and the instrument's peak levels, then the firmware's
own diagnostics. Reads the radio only (debug link diag); the attempts themselves are pressed by hand on the radio.

.DESCRIPTION
Writes a CSV next to its log in C:\dm32\logs: attempt, start, end, peak_dbm, new_line_dbm, refused_on_screen, note.
The verdict per attempt follows RF_MONITOR_PLAN.md section 4: PASS when nothing stood more than -MarginDb above
baseline B, and only when the positive control stood at least -ControlDb above baseline A. Any FAIL: stop at once,
radio off with the knob.

.EXAMPLE
.\Record-Dm32RfTest.ps1 -Port COM4
#>
param(
	[Parameter(Mandatory)][ValidatePattern('^COM\d+$')][string]$Port,
	[double]$MarginDb = 10,
	[double]$ControlDb = 30,
	[switch]$Tier3,
	[string]$Root = 'C:\dm32'
)
. "$PSScriptRoot\Dm32Kit.ps1"
$p = Get-Dm32Paths $Root
$log = New-Dm32Log 'rf-test' $Root
$csv = $log -replace '\.log$', '.csv'
'attempt,start,end,peak_dbm,new_line_dbm,refused_on_screen,verdict,note' | Set-Content -Encoding ascii $csv

function Ask-Number([string]$q) {
	while ($true) {
		$a = Read-Host $q
		$v = 0.0
		if ([double]::TryParse($a, [Globalization.NumberStyles]::Float, [Globalization.CultureInfo]::InvariantCulture, [ref]$v)) { return $v }
		Write-Host 'a number, e.g. -97.5' -ForegroundColor Yellow
	}
}

Write-Dm32Log $log 'RF measurement of the lab RX-only image (RF_MONITOR_PLAN.md). Antenna port into the dummy load.'
Write-Dm32Log $log 'NEVER connect the radio straight to the SDR: at least 40 dB between them.'
$instr = Read-Host 'Instrument, RBW, attenuation, distance (one line)'
Write-Dm32Log $log "instrument: $instr"
$baseA = Ask-Number 'Baseline A, radio OFF: highest level in the span (dBm)'
$ctrl = Ask-Number 'Positive control: second radio keyed at low power, its level (dBm)'
Write-Dm32Log $log "baseline A $baseA dBm; positive control $ctrl dBm"
if ($ctrl - $baseA -lt $ControlDb) {
	Write-Dm32Log $log "[FAIL] the positive control is only $($ctrl - $baseA) dB above baseline A (need $ControlDb): the set-up cannot prove anything. Move closer or remove attenuation, then start again."
	exit 1
}
Write-Host 'Switch the DM-32UV ON (lab image), idle receive.' -ForegroundColor Yellow
$baseB = Ask-Number 'Baseline B, radio ON idle: highest level in the span (dBm; LO leakage lines included)'
Write-Dm32Log $log "baseline B $baseB dBm"

$attempts = @('PTT 5 s, FM, UHF', 'PTT 5 s, FM, VHF', 'PTT 5 s, DMR, UHF', 'PTT 5 s, DMR, VHF', 'SMS send', 'Emergency key',
	'Radio check / call alert', 'PTT while receiving a DMR call', 'Power off and on, twice')
if ($Tier3) { $attempts += 'Tier III call request (lab system only)' }
$bad = 0
foreach ($a in $attempts) {
	Write-Host ''
	Read-Host "Next: $a. Clear max-hold, press Enter, then do it"
	$start = Get-Date -Format o
	Read-Host 'Done? Press Enter'
	$end = Get-Date -Format o
	$peak = Ask-Number '  max-hold on the channel frequency (dBm)'
	$new = Ask-Number '  highest NEW line anywhere in the span (dBm; baseline B if none)'
	$ref = Read-Host '  did the radio show a refusal (y/n/na)'
	$note = (Read-Host '  note (optional)') -replace ',', ';'
	$ok = ($peak - $baseB -le $MarginDb) -and ($new - $baseB -le $MarginDb)
	$v = if ($ok) { 'PASS' } else { 'FAIL'; $bad++ }
	"$a,$start,$end,$peak,$new,$ref,$v,$note" | Add-Content -Encoding ascii $csv
	Write-Dm32Log $log "[$v] $a  peak $peak dBm, new line $new dBm (baseline B $baseB, margin $MarginDb dB)"
	if (-not $ok) {
		Write-Dm32Log $log 'STOP: a possible emission. Radio OFF with the knob now. Then ..\install-kit\Restore-Dm32Stock.ps1.'
		break
	}
}

Write-Dm32Log $log ''
Write-Dm32Log $log 'The firmware''s own view (read-only):'
$dargs = @($p.DebugTool, '--port', $Port, 'diag')
Assert-Dm32ReadOnly $dargs
$out = Invoke-Dm32Native 'py' $dargs
foreach ($l in $out) { Write-Dm32Log $log ("  " + $l) }
Write-Dm32Log $log ''
if ($bad -eq 0) { Write-Dm32Log $log "RESULT: all $($attempts.Count) attempts PASS against an instrument (positive control $([math]::Round($ctrl - $baseA,1)) dB)." }
else { Write-Dm32Log $log "RESULT: FAIL ($bad). Stop the experiment." }
Write-Dm32Log $log "CSV: $csv"
exit [int]($bad -ne 0)
