# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
<#
.SYNOPSIS
Checks, without the radio, that everything for the lab install and for the way back to stock is in place. Writes nothing
to the radio; prepares C:\dm32\fw\app_from_dump.bin, expected_progmem.bin and PREP.txt.

.DESCRIPTION
In order, each a PASS or a FAIL:
  1. the lab kit's tool check (Test-Dm32Tools.ps1: Python, pyserial, upstream at the pin, self-tests);
  2. the backup folder's SHA256SUMS.txt (Test-Dm32BackupCopy.ps1 on C:\dm32\backup);
  3. the image in C:\dm32\fw has the SHA-256 of hardware\install-kit\MANIFEST.txt (the Git copy);
  4. tools\dm32-install-prep.py: stock file and dump agree, image is a raw DM-32UV RadioFoundry build, the restore and
     expected files written; the install and the restore rehearsed offline on upstream's emulated radio (plain
     upstream's first-stage refusal reproduced when 0xC000 holds the stock entry word, the install through
     tools\dm32-stubtool.py leaving exactly expected_progmem.bin, the restore leaving exactly the backup); it also says
     whether the first boot will write the data flash at all;
  5. serial_loader.py --dry-run accepts the image for the DM-32UV (no port is opened);
  6. the written flash approval C:\dm32\logs\FLASH-APPROVAL.txt (README.md, "Approval file") names this image.
READY only when all pass. A NOT READY never changes anything.

.EXAMPLE
.\Test-Dm32InstallReady.ps1 -Port COM4
#>
param(
	[Parameter(Mandatory)][ValidatePattern('^COM\d+$')][string]$Port,
	[string]$Root = 'C:\dm32'
)
. "$PSScriptRoot\Dm32Install.ps1"
$p = Get-Dm32InstallPaths $Root
$log = New-Dm32Log 'install-ready' $Root
$bad = 0
function Step([bool]$ok, [string]$what) {
	$tag = if ($ok) { 'PASS' } else { 'FAIL'; $script:bad++ }
	Write-Dm32Log $log "[$tag] $what"
}

& "$PSScriptRoot\..\windows-kit\Test-Dm32Tools.ps1" -Root $Root | Out-Null
Step ($LASTEXITCODE -eq 0) 'Test-Dm32Tools.ps1 (see its own log)'

& "$PSScriptRoot\..\windows-kit\Test-Dm32BackupCopy.ps1" -Path $p.Backup | Out-Null
Step ($LASTEXITCODE -eq 0) "backup $($p.Backup): every SHA256SUMS.txt line matches"

$want = Get-Dm32ManifestSha $p.Manifest
$haveImage = Test-Path $p.Image
$imgSha = if ($haveImage) { Get-Dm32Sha256 $p.Image } else { '' }
Step ($haveImage -and $imgSha -eq $want) "image $($p.Image) SHA-256 $imgSha equals MANIFEST.txt $want"

$stock = Join-Path $p.Stock 'DM32_NRF_049_20251017.bin'
$prepArgs = @($p.InstallPrep, '--upstream', $p.Upstream, '--progmem', (Join-Path $p.Backup 'read1\progmem.bin'),
	'--q128', (Join-Path $p.Backup 'read1\q128.bin'), '--stock', $stock, '--image', $p.Image,
	'--image-sha256', $want.ToLower(), '--out', $p.Fw)
Step ((Invoke-Dm32Py $log $prepArgs) -eq 0) 'dm32-install-prep.py: stock, dump and image agree; install and restore rehearsed offline; files ready'
Step (Test-Path $p.StubWrap) "board-aware write front end $($p.StubWrap) present"

Step ((Invoke-Dm32Py $log @($p.Loader, '--model', 'dm32', $p.Image, '--port', $Port, '--dry-run')) -eq 0) `
	'serial_loader.py --dry-run accepts the image for the DM-32UV'

$appr = Test-Dm32Approval $p $want
Step ($appr -eq '') "flash approval $($p.Approval)$(if ($appr) { ': ' + $appr })"

Write-Dm32Log $log ''
if ($bad -eq 0) {
	Write-Dm32Log $log 'READY. The install is Install-Dm32LabImage.ps1, at the lab site, with the RF monitor running (README.md).'
} else {
	Write-Dm32Log $log "NOT READY: $bad check(s) failed. Nothing was changed."
}
Write-Dm32Log $log "Log: $log"
exit [int]($bad -ne 0)
