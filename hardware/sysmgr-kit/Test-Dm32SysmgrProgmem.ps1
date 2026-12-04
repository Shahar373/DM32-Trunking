# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
<#
.SYNOPSIS
Reads only: compares the radio's whole 1 MB program flash with the expected file, sector by sector by CRC (no flash
data crosses the cable). After the System Manager upgrade (-Against sysmgr) or its rollback (-Against codec).

.DESCRIPTION
Runs stubtool.py PORT --board dm32 --slow-cable --verify-progmem FILE through the read-only lab kit's guard.
  -Against sysmgr   C:\dm32\fw\expected_sysmgr_progmem.bin: after Install-Dm32SysmgrImage.ps1 (dm32-sysmgr-prep.py)
  -Against codec    C:\dm32\fw\expected_codec_progmem.bin: before the upgrade, and after Restore-Dm32CodecBaseline.ps1
Radio OFF, cable in; switch it on when the tool says so; switch it off and on afterwards.

.EXAMPLE
.\Test-Dm32SysmgrProgmem.ps1 -Port COM4 -Against sysmgr
#>
param(
	[Parameter(Mandatory)][ValidatePattern('^COM\d+$')][string]$Port,
	[Parameter(Mandatory)][ValidateSet('sysmgr', 'codec')][string]$Against,
	[string]$Root = 'C:\dm32'
)
. "$PSScriptRoot\Dm32Sysmgr.ps1"
$p = Get-Dm32SysmgrPaths $Root
$file = if ($Against -eq 'sysmgr') { $p.ExpectedSysmgr } else { $p.ExpectedCodec }
if (-not (Test-Path $file)) { throw "missing ${file}" }
$log = New-Dm32Log "progmem-vs-$Against" $Root
Write-Host "Radio OFF, cable in. Switch the radio ON when the tool says so. Nothing is written." -ForegroundColor Yellow
$code = Invoke-Dm32Py $log @($p.StubTool, $Port, '--board', 'dm32', '--slow-cable', '--verify-progmem', $file)
$same = Select-String -Quiet -Pattern 'program flash vs .*: identical' $log
Write-Dm32Log $log ''
if ($code -eq 0 -and $same) {
	Write-Dm32Log $log "[PASS] the program flash is identical to $file"
} else {
	Write-Dm32Log $log "[FAIL] the program flash differs from $file (or the read failed): see the sector list above."
	Write-Dm32Log $log '       Do not power the radio on normally: run the same upgrade or rollback script again (README.md, Stop rules).'
}
Write-Dm32Log $log 'Switch the radio OFF and ON.'
Write-Dm32Log $log "Log: $log"
exit [int](-not ($code -eq 0 -and $same))
