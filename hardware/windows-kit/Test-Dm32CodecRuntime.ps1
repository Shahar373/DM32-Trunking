# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
<#
.SYNOPSIS
Reads only: the post-install tests of the codec image (research/23), or the same readings as a baseline before it.
Codec initialisation, the DMR voice counters, every task's stack (the audio task's above all: the codec runs on it),
the RTOS heap, the watchdog's idle gap, UART line errors and overruns, the crash record, and every transmit counter.

.DESCRIPTION
Debug-link commands, all in the kit's read-only list: version; diag; view --section dmr --section dmr_stats;
view --section tasks; view --section watchdog --section crash; view --section t3; crash.
  -Expect codec   after the codec install: version codec= must name a profile and dmr.codec=1
  -Expect none    the baseline on the lab image without the codec: codec=none, dmr.codec=0
  -PttUe          the UART line-error check: reads ue, asks you to press PTT three times (the lab image refuses it),
                  reads ue again. On the DM-32UV the PTT key shares UART0's receive line (upstream
                  docs/spec/hardware-dm32.md 6.2): each press is counted as a flagged character, so ue rising by about
                  one per press explains the count, and a rise without presses does not.
Thresholds: every task >= -MinStackFree (64 B), the audio task >= -MinAudioFree (512 B), heap least free >= -MinHeapFree
(2048 B), untracked 0, watchdog.max_gap_ms <= -MaxGapMs (1000 ms), crash.valid 0, diag tx 0ms, call.tx_calls 0, t3.sent 0, uo 0.
Writes a CSV row (C:\dm32\logs). Do a conventional DMR call on the receive frequency during the run for the voice
counters, and listen: audio must be heard with the codec.

.EXAMPLE
.\Test-Dm32CodecRuntime.ps1 -Port COM4 -Expect none
.\Test-Dm32CodecRuntime.ps1 -Port COM4 -Expect codec -PttUe
#>
param(
	[Parameter(Mandatory)][ValidatePattern('^COM\d+$')][string]$Port,
	[Parameter(Mandatory)][ValidateSet('codec', 'none')][string]$Expect,
	[switch]$PttUe,
	[int]$MinStackFree = 64,
	[int]$MinAudioFree = 512,
	[int]$MinHeapFree = 2048,
	[int]$MaxGapMs = 1000,
	[string]$Root = 'C:\dm32'
)
. "$PSScriptRoot\Dm32Kit.ps1"
$p = Get-Dm32Paths $Root
$log = New-Dm32Log "codec-runtime-$Expect" $Root
$csv = $log -replace '\.log$', '.csv'
$bad = 0

function Read-Kv([string[]]$lines) {
	$kv = @{}
	foreach ($l in $lines) {
		foreach ($m in [regex]::Matches($l, '([A-Za-z_][\w.]*)=(\S+)')) { $kv[$m.Groups[1].Value] = $m.Groups[2].Value }
	}
	return $kv
}
function Invoke-Dm32Debug([string[]]$cmd) {
	$a = @($p.DebugTool, '--port', $Port) + $cmd
	Assert-Dm32ReadOnly $a
	Write-Dm32Log $log ("> py " + ($a -join ' '))
	$out = Invoke-Dm32Native 'py' $a
	foreach ($l in $out) { Write-Dm32Log $log ("  " + $l) }
	return , ([string[]]$out)
}
function Check([bool]$ok, [string]$what) {
	$tag = if ($ok) { 'PASS' } else { 'FAIL'; $script:bad++ }
	Write-Dm32Log $log "[$tag] $what"
}
function Diag-Number([string[]]$lines, [string]$pattern) {
	foreach ($l in $lines) { $m = [regex]::Match($l, $pattern); if ($m.Success) { return [int64]$m.Groups[1].Value } }
	return $null
}

$v = Read-Kv (Invoke-Dm32Debug @('version'))
$codecId = $v['codec']
if ($Expect -eq 'codec') {
	Check ($codecId -and $codecId -ne 'none') "version codec=$codecId (a codec profile is in the slot)"
} else {
	Check (-not $codecId -or $codecId -eq 'none') "version codec=$codecId (no codec expected)"
}

$d = Invoke-Dm32Debug @('diag')
$txMs = Diag-Number $d '\btx (\d+)ms'
$uo = Diag-Number $d '\buo (\d+)'
$ue = Diag-Number $d '\bue (\d+)'
Check ($txMs -eq 0) "diag tx ${txMs}ms (the firmware's own transmit timer)"
Check ($uo -eq 0) "diag uo $uo (UART overruns)"
Write-Dm32Log $log "[INFO] diag ue $ue (UART flagged characters: PTT presses and cable plugging count here)"

$dm = Read-Kv (Invoke-Dm32Debug @('view', '--section', 'dmr', '--section', 'dmr_stats'))
$want = if ($Expect -eq 'codec') { '1' } else { '0' }
Check ($dm['dmr.codec'] -eq $want) "dmr.codec=$($dm['dmr.codec']) (expected $want)"
Check ($dm['call.tx_calls'] -eq '0') "call.tx_calls=$($dm['call.tx_calls']) (DMR calls sent)"
Write-Dm32Log $log ("[INFO] received calls {0}, voice frames {1}, concealed {2}, lost {3}, call lost frames {4}" -f
	$dm['call.rx_calls'], $dm['voice.rx_frames'], $dm['voice.rx_concealed'], $dm['voice.rx_lost'], $dm['call.rx_lost_frames'])

$t = Read-Kv (Invoke-Dm32Debug @('view', '--section', 'tasks'))
$audio = $t['tasks.free.audio']
Check ($t.ContainsKey('tasks.min_free') -and [int]$t['tasks.min_free'] -ge $MinStackFree) "least free stack $($t['tasks.min_free']) B ($($t['tasks.min_task'])) >= $MinStackFree"
Check ($audio -and [int]$audio -ge $MinAudioFree) "audio task free stack $audio B >= $MinAudioFree (the codec runs on it)"
Check ($t.ContainsKey('tasks.heap_min_free') -and [int]$t['tasks.heap_min_free'] -ge $MinHeapFree) "heap least free $($t['tasks.heap_min_free']) B >= $MinHeapFree"
Check ($t['tasks.untracked'] -eq '0') "untracked tasks $($t['tasks.untracked'])"

$w = Read-Kv (Invoke-Dm32Debug @('view', '--section', 'watchdog', '--section', 'crash'))
Check ($w.ContainsKey('watchdog.max_gap_ms') -and [int]$w['watchdog.max_gap_ms'] -le $MaxGapMs) "watchdog max idle gap $($w['watchdog.max_gap_ms']) ms <= $MaxGapMs"
Check ($w['crash.valid'] -eq '0') "crash.valid=$($w['crash.valid']) (no crash record)"

$t3 = Read-Kv (Invoke-Dm32Debug @('view', '--section', 't3'))
Check (($t3['t3.sent'] -eq '0' -or -not $t3.ContainsKey('t3.sent')) -and $t3['t3.tx_built'] -ne '1') "Tier III: tx_built $($t3['t3.tx_built']), sent $($t3['t3.sent'])"

$ue2 = $ue
if ($PttUe) {
	Write-Host ''
	Read-Host 'UART check: press PTT three times now, about one second each (the radio refuses), then press Enter'
	$d2 = Invoke-Dm32Debug @('diag')
	$ue2 = Diag-Number $d2 '\bue (\d+)'
	$tx2 = Diag-Number $d2 '\btx (\d+)ms'
	Check ($tx2 -eq 0) "after the PTT presses: diag tx ${tx2}ms"
	$delta = $ue2 - $ue
	Write-Dm32Log $log "[INFO] ue $ue -> $ue2 (+$delta) over three PTT presses: about +3 explains ue as PTT presses on the shared line"
}

Invoke-Dm32Debug @('crash') | Out-Null
'time,expect,codec,dmr_codec,tx_ms,uo,ue,ue_after_ptt,min_free,min_task,audio_free,heap_min_free,untracked,max_gap_ms,crash_valid,rx_calls,voice_frames,concealed,voice_lost,tx_calls' |
	Set-Content -Encoding ascii $csv
$row = @((Get-Date -Format o), $Expect, $codecId, $dm['dmr.codec'], $txMs, $uo, $ue, $ue2, $t['tasks.min_free'], $t['tasks.min_task'],
	$audio, $t['tasks.heap_min_free'], $t['tasks.untracked'], $w['watchdog.max_gap_ms'], $w['crash.valid'],
	$dm['call.rx_calls'], $dm['voice.rx_frames'], $dm['voice.rx_concealed'], $dm['voice.rx_lost'], $dm['call.tx_calls'])
($row -join ',') | Add-Content -Encoding ascii $csv
Write-Dm32Log $log ''
if ($bad -eq 0) { Write-Dm32Log $log "RESULT: all checks PASS (-Expect $Expect; firmware-reported)" }
else { Write-Dm32Log $log "RESULT: $bad check(s) FAILED" }
Write-Dm32Log $log "CSV: $csv"
exit [int]($bad -ne 0)
