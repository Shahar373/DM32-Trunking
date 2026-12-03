# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
<#
.SYNOPSIS
Lists the serial ports and names the programming-cable chips (step 1). Opens no port and needs no radio.

.DESCRIPTION
Run it once with the cable unplugged and once with the cable plugged in (radio NOT connected). The port that
appears is the cable's. Reads Windows' device list only (Win32_PnPEntity); sends nothing anywhere.

.EXAMPLE
.\Find-Dm32Port.ps1
#>
param([string]$Root = 'C:\dm32')
. "$PSScriptRoot\Dm32Kit.ps1"
$log = New-Dm32Log 'ports' $Root

# USB IDs of the cable chips upstream names (docs/spec/hardware-dm32.md 13.2, 13.3; tools/serial_loader.py)
$known = @{
	'VID_0403&PID_6001' = 'FTDI FT232R: carried a full install and the boot ROM route upstream (2026-10-26). Use --slow-cable; set the latency timer to 1 ms'
	'VID_1A86&PID_7523' = 'WCH CH340: reaches the firmware; some cables fail the boot ROM load. On this project''s radio a CH340 cable carried the boot ROM, stub v7 and two full backups at 300000 baud (owner, 2026-12-03)'
	'VID_067B&PID_2303' = 'Prolific PL2303: accepted by serial_loader.py; not reported on this radio'
	'VID_10C4&PID_EA60' = 'SiLabs CP210x: accepted by serial_loader.py; not reported on this radio'
	'VID_1FC9&PID_0094' = 'an STM32 RadioFoundry radio (not a DM-32UV cable)'
}

$ports = Get-CimInstance -ClassName Win32_PnPEntity | Where-Object { $_.Name -match '\(COM\d+\)' }
if (-not $ports) {
	Write-Dm32Log $log 'No serial ports. Plug in the cable (without the radio) and check Device Manager for a missing driver.'
	exit 1
}
foreach ($p in $ports) {
	$com = [regex]::Match($p.Name, 'COM\d+').Value
	$id = [regex]::Match($p.PNPDeviceID, 'VID_[0-9A-F]{4}&PID_[0-9A-F]{4}').Value
	$note = if ($id -and $known.ContainsKey($id)) { $known[$id] } else { 'unknown chip' }
	Write-Dm32Log $log ("{0,-6} {1,-22} {2}" -f $com, $id, $p.Name)
	Write-Dm32Log $log ("       $note")
}
Write-Dm32Log $log ''
Write-Dm32Log $log 'Unplug and replug the cable: the port that disappears and comes back is the one to use (-Port COMn).'
Write-Dm32Log $log "Log: $log"
