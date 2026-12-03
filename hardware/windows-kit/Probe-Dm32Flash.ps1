# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
<#
.SYNOPSIS
Read-only probe of both flashes from RAM (stage 0 of the first hardware experiment): JEDEC IDs, status and protection
bits, the chip's own erase and program times (SFDP), the firmware-equivalent calibration scan, and the firmware's
areas from 0x700000. Nothing is written.

.DESCRIPTION
THIS SCRIPT TALKS TO THE RADIO, the same way as the backups did: radio OFF, cable in, the boot ROM loads upstream's
stub into RAM at power-on (nothing is written to either flash), and the stub is configured with no board, so it refuses
every write by itself. On top of that, tools\dm32-flash-probe.py sends only these SPI commands: 9F (ID), 05/35/15
(status), 5A (SFDP), 03 (read). It never sends PEEK, POKE, CALL or WRITE requests. At the next power-on the radio
starts its own firmware.

It answers, before any flash, the questions about the Puya data flash (research/14): is any block write-protected
(BP, CMP, WPS), are the status registers locked, do the chip's erase and program times fit the firmware driver's busy
limits, does the firmware's calibration scan find the page at the verified address with the same bytes as cal_page.bin.

The report (radio data) goes to C:\dm32\logs, never into Git.

.EXAMPLE
.\Probe-Dm32Flash.ps1 -Port COM4 -CalAddr 0xB3000
#>
param(
	[Parameter(Mandatory)][ValidatePattern('^COM\d+$')][string]$Port,
	[Parameter(Mandatory)][ValidatePattern('^0x[0-9A-Fa-f]+$')][string]$CalAddr,
	[string]$Root = 'C:\dm32'
)
. "$PSScriptRoot\Dm32Kit.ps1"
$p = Get-Dm32Paths $Root
$cal = Join-Path $p.Backup 'cal_page.bin'
foreach ($f in @($p.FlashProbe, $p.StubTool, $cal)) {
	if (-not (Test-Path $f)) { throw "missing ${f}" }
}
$log = New-Dm32Log 'flash-probe' $Root
$report = Join-Path $p.Logs ("{0}-flash-probe-report.txt" -f (Get-Date -Format 'yyyyMMdd-HHmmss'))
$pyArgs = @($p.FlashProbe, $Port, '--upstream', $p.Upstream, '--slow-cable', '--cal-page', $cal, '--cal-addr', $CalAddr,
	'--report', $report)
Assert-Dm32ReadOnly $pyArgs

Confirm-Dm32 @"
Read-only flash probe of the DM-32UV on $Port (stub in RAM, as for the backups).
Before you go on: battery charged, radio OFF, cable in, antenna on, no PTT.
When the tool says so, switch the radio ON. It takes well under a minute. Then switch the radio OFF and ON again.
"@ 'READ ONLY'

$code = Invoke-Dm32Py $log $pyArgs
Write-Dm32Log $log ''
if ($code -eq 0) {
	Write-Dm32Log $log 'Probe PASSED. Switch the radio off, then on: it must start its own firmware as before.'
} else {
	Write-Dm32Log $log "Probe ended with exit $code. Nothing was written. Switch the radio off and on; send the [FAIL] lines (not the report file)."
}
Write-Dm32Log $log "Log: $log"
Write-Dm32Log $log "Report: $report"
exit $code
