# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
<#
.SYNOPSIS
Reads only: compares the radio's whole 1 MB program flash with a file, sector by sector by CRC (no flash data crosses
the cable), through the boot ROM and upstream's stub. After an install (-Against installed) or a return to stock
(-Against backup).

.DESCRIPTION
Runs stubtool.py PORT --board dm32 --slow-cable --verify-progmem FILE through the read-only lab kit's guard.
  -Against installed   C:\dm32\fw\expected_progmem.bin: the backup with the lab image at 0xC000 (dm32-install-prep.py)
  -Against backup      C:\dm32\backup\read1\progmem.bin: the radio exactly as it was backed up
  -Against codec       C:\dm32\fw\expected_codec_progmem.bin: after Install-Dm32CodecImage.ps1 (dm32-codec-prep.py)
  -Against recovery    C:\dm32\fw\expected_recovery_progmem.bin: after Restore-Dm32RxOnly.ps1
Radio OFF, cable in; switch it on when the tool says so; switch it off and on afterwards.

.EXAMPLE
.\Test-Dm32Progmem.ps1 -Port COM4 -Against installed
#>
param(
	[Parameter(Mandatory)][ValidatePattern('^COM\d+$')][string]$Port,
	[Parameter(Mandatory)][ValidateSet('installed', 'backup', 'codec', 'recovery')][string]$Against,
	[string]$Root = 'C:\dm32'
)
. "$PSScriptRoot\Dm32Install.ps1"
$p = Get-Dm32InstallPaths $Root
$file = switch ($Against) {
	'installed' { $p.Expected }
	'codec' { $p.ExpectedCodec }
	'recovery' { $p.ExpectedRecovery }
	default { Join-Path $p.Backup 'read1\progmem.bin' }
}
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
	if ($Against -eq 'backup') {
		Write-Dm32Log $log '       After the fallback route (serial_loader --stock) a difference only in sector 0xE1000 is expected:'
		Write-Dm32Log $log '       that route pads the last block with zeros (research/16). Any other sector: restore again with route A.'
	} else {
		Write-Dm32Log $log '       Do not power the radio on normally: run the same install or recovery script again, or Restore-Dm32Stock.ps1.'
	}
}
Write-Dm32Log $log 'Switch the radio OFF and ON.'
Write-Dm32Log $log "Log: $log"
exit [int](-not ($code -eq 0 -and $same))
