# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
<#
.SYNOPSIS
WRITES THE RADIO: installs the lab RX-only image into the DM-32UV's application area through the boot ROM and upstream's
stub (route A, research/16). Run it only with the written flash approval, at the authorised site, RF monitor running.

.DESCRIPTION
Refuses to start unless:
  - the image in C:\dm32\fw has the SHA-256 of hardware\install-kit\MANIFEST.txt (the Git copy);
  - PREP.txt from Test-Dm32InstallReady.ps1 passed for that image, and the return to stock is ready
    (app_from_dump.bin, expected_progmem.bin, the official stock file);
  - C:\dm32\logs\FLASH-APPROVAL.txt is complete, names this image and is at most 14 days old;
  - the person types WRITE and the first 8 characters of the image's SHA-256.
Then runs, and nothing else:
  dm32-stubtool.py --upstream C:\dm32\RadioFoundry PORT --board dm32 --slow-cable --baud off --write-app C:\dm32\fw\rfoundry_dm32_rx-only-lab.bin
(the project's board-aware front end to upstream's stubtool.py, research/17: on a stock DM-32UV upstream alone refuses,
because the stock entry word equals its DB25-D first-stage marker). Exit 2 means nothing was written; 3 means the
write began and did not finish.
What that does: at power-on the boot ROM loads the stub into RAM; the stub checks the program flash's ID, compares each
4 KB sector of 0xC000..0x77000 by CRC and rewrites only those that differ (each erased, programmed and read back by
CRC, up to 3 times), then checks the whole range by CRC again. The Baofeng bootloader (0x0000-0xBFFF) and the data
flash are never written. About a minute at 115200 baud. After it: switch the radio off and on by hand (never a soft
reset: upstream saw the host link stay dead after one on the DM-32), then Test-Dm32Progmem.ps1 -Against installed.

.EXAMPLE
.\Install-Dm32LabImage.ps1 -Port COM4
#>
param(
	[Parameter(Mandatory)][ValidatePattern('^COM\d+$')][string]$Port,
	[string]$Root = 'C:\dm32'
)
. "$PSScriptRoot\Dm32Install.ps1"
$p = Get-Dm32InstallPaths $Root
$log = New-Dm32Log 'install' $Root

$want = Get-Dm32ManifestSha $p.Manifest
$why = @()
if (-not (Test-Path $p.Image)) { $why += "no image at $($p.Image)" }
elseif ((Get-Dm32Sha256 $p.Image) -ne $want) { $why += 'the image is not the one MANIFEST.txt names' }
if (-not (Test-Path $p.Prep) -or -not (Select-String -Quiet -SimpleMatch 'RESULT: all checks passed' $p.Prep) -or
	-not (Select-String -Quiet -SimpleMatch $want.ToLower() $p.Prep)) {
	$why += 'PREP.txt is missing, failed or is for another image: run Test-Dm32InstallReady.ps1'
}
elseif (-not (Select-String -Quiet -SimpleMatch '[PASS] rehearsal: install through tools/dm32-stubtool.py' $p.Prep)) {
	$why += 'PREP.txt predates the offline install rehearsal (research/17): run Test-Dm32InstallReady.ps1 again'
}
foreach ($f in @($p.AppFromDump, $p.Expected, (Join-Path $p.Stock 'DM32_NRF_049_20251017.bin'), $p.StubTool, $p.StubWrap)) {
	if (-not (Test-Path $f)) { $why += "missing ${f} (the way back must be ready before the way in)" }
}
$appr = Test-Dm32Approval $p $want
if ($appr) { $why += "flash approval $($p.Approval): $appr" }
if ($why.Count -gt 0) {
	foreach ($w in $why) { Write-Dm32Log $log "[REFUSED] $w" }
	Write-Dm32Log $log 'Nothing was sent to the radio.'
	exit 1
}

$sha8 = $want.Substring(0, 8)
Confirm-Dm32 @"
INSTALL the lab RX-only image (SHA-256 $want) on the DM-32UV on $Port.
This WRITES the radio's program flash (application area only). Before you go on:
  - at the authorised lab site; the RF monitor is running on the radio's frequencies; antenna or dummy load on;
  - battery charged; radio OFF; cable in; nobody presses PTT;
  - the stop rules of README.md are at hand.
When the tool says so, switch the radio ON, then do not touch it, the cable or the battery until the tool ends.
"@ "WRITE $sha8"

$outcome = Invoke-Dm32Write $log (Get-Dm32InstallArgs $p $Port)
if ($outcome -eq 'not-written') {
	Write-Dm32Log $log '[STOPPED BEFORE WRITING]'
	Write-Dm32Log $log $Dm32NotWrittenText
	exit 2
}
if ($outcome -ne 'ok') {
	Write-Dm32Log $log '[WRITE INTERRUPTED]'
	Write-Dm32Log $log $Dm32WriteFailedText
	exit 3
}
Write-Dm32Log $log ''
Write-Dm32Log $log 'Written and verified by CRC. Now:'
Write-Dm32Log $log '  1. Switch the radio OFF with the knob (no soft reset). Leave it off.'
Write-Dm32Log $log "  2. .\Test-Dm32Progmem.ps1 -Port $Port -Against installed   (reads only: must say identical)"
Write-Dm32Log $log '  3. Then the first power-on, as ..\FIRST_HARDWARE_EXPERIMENT.md stage 2, with the RF monitor running.'
Write-Dm32Log $log "Log: $log"
exit 0
