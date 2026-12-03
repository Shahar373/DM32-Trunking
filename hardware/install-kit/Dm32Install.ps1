# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
# Shared guard of the install kit. Dot-source it: . "$PSScriptRoot\Dm32Install.ps1"
#
# THE INSTALL KIT WRITES THE RADIO'S PROGRAM FLASH. It is kept apart from the read-only lab kit (..\windows-kit), whose
# paths, logs and native-command helper it reuses. Every write the kit can make is built here, by one of three
# functions, with a fixed argument list; nothing else in the kit may name a write (tools/check-repo.sh checks it):
#   Get-Dm32InstallArgs   dm32-stubtool.py --upstream U PORT --board dm32 --slow-cable --baud off --write-app <lab image>
#   Get-Dm32RestoreArgs   dm32-stubtool.py --upstream U PORT --board dm32 --slow-cable --baud off --write-app <app_from_dump.bin>
#   Get-Dm32FallbackArgs  serial_loader.py --stock <official stock file> --port PORT   (the Baofeng update mode)
#   Get-Dm32CodecInstallArgs  dm32-stubtool.py ... --write-app <codec-merged image> --keep-below 0x77000   (research/23)
#   Get-Dm32RecoveryArgs      dm32-stubtool.py ... --write-app <rx-only-recovery.bin> --keep-below 0x77000
# The two codec-route writes may change only 0x77000..0x100000: the front end refuses, before any write, a sector below
# it, so the RX-only application sectors are never erased by them.
# Both write routes touch only the application area 0xC000..0x100000 of the program flash: stubtool refuses any other
# range (check_write_range), and the Baofeng bootloader below 0xC000 is never written. No tool here writes the data
# flash. The two route-A writes go through tools\dm32-stubtool.py, the project's board-aware front end to upstream's
# stubtool.py (research/17): upstream refuses the first install on a stock DM-32UV because the stock entry word equals
# its DB25-D first-stage marker. Its exit code tells a refusal before writing (2) from an interrupted write (3).
# Flags that are refused in every command, whoever builds it: --force, --replace-stage, --boot, --attach,
# --rfoundry-enter, --write-test, --write-q128, --yes.
. "$PSScriptRoot\..\windows-kit\Dm32Kit.ps1"

$Dm32InstallRefused = @('^--force$', '^--replace-stage$', '^--boot', '^--attach$', '^--rfoundry-enter$', '^--write-test$',
	'^--write-q128$', '^--yes$', '^-y$', '^--stub$', '^--load-base$', '^--legacy-stub$')

function Get-Dm32InstallPaths([string]$Root = 'C:\dm32') {
	$p = Get-Dm32Paths $Root
	$fw = Join-Path $Root 'fw'
	$p | Add-Member -NotePropertyName Fw -NotePropertyValue $fw
	$p | Add-Member -NotePropertyName Image -NotePropertyValue (Join-Path $fw 'rfoundry_dm32_rx-only-lab.bin')
	$p | Add-Member -NotePropertyName Expected -NotePropertyValue (Join-Path $fw 'expected_progmem.bin')
	$p | Add-Member -NotePropertyName AppFromDump -NotePropertyValue (Join-Path $fw 'app_from_dump.bin')
	$p | Add-Member -NotePropertyName Prep -NotePropertyValue (Join-Path $fw 'PREP.txt')
	$p | Add-Member -NotePropertyName Approval -NotePropertyValue (Join-Path $Root 'logs\FLASH-APPROVAL.txt')
	$p | Add-Member -NotePropertyName StubWrap -NotePropertyValue (Join-Path $Root 'DM32-Trunking\tools\dm32-stubtool.py')
	$p | Add-Member -NotePropertyName InstallPrep -NotePropertyValue (Join-Path $Root 'DM32-Trunking\tools\dm32-install-prep.py')
	$p | Add-Member -NotePropertyName Manifest -NotePropertyValue (Join-Path $Root 'DM32-Trunking\hardware\install-kit\MANIFEST.txt')
	# the codec route (research/23); the codec image is the owner's own merge, never in Git
	$p | Add-Member -NotePropertyName CodecImage -NotePropertyValue (Join-Path $fw 'rfoundry_dm32_rx-only-lab_codec.bin')
	$p | Add-Member -NotePropertyName ExpectedCodec -NotePropertyValue (Join-Path $fw 'expected_codec_progmem.bin')
	$p | Add-Member -NotePropertyName Recovery -NotePropertyValue (Join-Path $fw 'rx-only-recovery.bin')
	$p | Add-Member -NotePropertyName ExpectedRecovery -NotePropertyValue (Join-Path $fw 'expected_recovery_progmem.bin')
	$p | Add-Member -NotePropertyName PrepCodec -NotePropertyValue (Join-Path $fw 'PREP-CODEC.txt')
	$p | Add-Member -NotePropertyName CodecApproval -NotePropertyValue (Join-Path $Root 'logs\FLASH-APPROVAL-CODEC.txt')
	$p | Add-Member -NotePropertyName CodecPrep -NotePropertyValue (Join-Path $Root 'DM32-Trunking\tools\dm32-codec-prep.py')
	$p | Add-Member -NotePropertyName CodecManifest -NotePropertyValue (Join-Path $Root 'DM32-Trunking\hardware\install-kit\CODEC_MANIFEST.txt')
	return $p
}

# The image SHA-256 the repository's manifest names (the Git copy, never one from a download)
function Get-Dm32ManifestSha([string]$Manifest) {
	$line = Get-Content $Manifest | Where-Object { $_ -match '^image-sha256:\s*([0-9a-f]{64})\s*$' } | Select-Object -First 1
	if (-not $line) { throw "no image-sha256 line in $Manifest" }
	return ($line -replace '^image-sha256:\s*', '').Trim().ToUpper()
}

# One key of CODEC_MANIFEST.txt (the Git copy)
function Get-Dm32CodecManifest([string]$Manifest, [string]$Key) {
	$line = Get-Content $Manifest | Where-Object { $_ -match ('^' + [regex]::Escape($Key) + ':\s*(\S+)') } | Select-Object -First 1
	if (-not $line) { throw "no ${Key}: line in $Manifest" }
	return ($line -replace ('^' + [regex]::Escape($Key) + ':\s*'), '').Split(' ')[0].Trim()
}

# The owner's written flash approval, a text file kept with the private logs (README.md, "Approval file"). Returns ''
# when it is complete and names this image, otherwise what is wrong.
function Test-Dm32Approval($p, [string]$Sha) {
	return Test-Dm32ApprovalFile $p.Approval $Sha @()
}

# The codec install's own approval (README.md, "Codec approval file"): a separate file, naming the codec image, with the
# external RF measurement of the installed lab image (Record-Dm32RfTest.ps1's log, all attempts PASS) and the run-time
# baseline log before it. An approval for the lab image never covers the codec image.
function Test-Dm32CodecApproval($p, [string]$Sha) {
	$why = Test-Dm32ApprovalFile $p.CodecApproval $Sha @('rf-before', 'runtime-before', 'codec-source')
	if ($why) { return $why }
	$kv = Read-Dm32ApprovalKv $p.CodecApproval
	$rf = $kv['rf-before']
	if (-not (Test-Path $rf)) { return "rf-before: no file $rf" }
	if (-not (Select-String -Quiet -Pattern '^RESULT: all \d+ attempts PASS against an instrument \(VHF and UHF; positive control VHF [\d.]+ dB, UHF [\d.]+ dB; firmware TX counters 0\)' $rf)) {
		return "rf-before: $rf is not an all-PASS RF measurement of both bands with their positive controls and the firmware TX counters (Record-Dm32RfTest.ps1, this version)"
	}
	$rt = $kv['runtime-before']
	if (-not (Test-Path $rt)) { return "runtime-before: no file $rt" }
	if (-not (Select-String -Quiet -Pattern '^RESULT: all checks PASS \(-Expect none, codec=absent;' $rt)) {
		return "runtime-before: $rt is not a PASS baseline of Test-Dm32CodecRuntime.ps1 -Expect none (codec=absent)"
	}
	return ''
}

function Read-Dm32ApprovalKv([string]$File) {
	$kv = @{}
	foreach ($l in Get-Content $File) {
		if ($l -match '^\s*([a-z0-9-]+)\s*:\s*(.*?)\s*$') { $kv[$Matches[1]] = $Matches[2] }
	}
	return $kv
}

function Test-Dm32ApprovalFile([string]$File, [string]$Sha, [string[]]$Extra) {
	if (-not (Test-Path $File)) { return 'missing' }
	$kv = Read-Dm32ApprovalKv $File
	foreach ($k in (@('image-sha256', 'approved-by', 'date', 'site', 'rf-monitor', 'go-no-go') + $Extra)) {
		if (-not $kv.ContainsKey($k) -or [string]::IsNullOrWhiteSpace($kv[$k])) { return "no '${k}:' line" }
	}
	if ($kv['image-sha256'].ToUpper() -ne $Sha.ToUpper()) { return 'it names another image' }
	if ($kv['go-no-go'] -ne 'all gates GO') { return "go-no-go must read 'all gates GO'" }
	$d = [datetime]::MinValue
	if (-not [datetime]::TryParseExact($kv['date'], 'yyyy-MM-dd', $null, 'None', [ref]$d)) { return 'date is not yyyy-MM-dd' }
	$age = ((Get-Date).Date - $d.Date).TotalDays
	if ($age -lt 0 -or $age -gt 14) { return 'date is in the future or more than 14 days old: approve again' }
	return ''
}

function Assert-Dm32InstallArgs([string[]]$PyArgs) {
	foreach ($a in $PyArgs) {
		foreach ($pat in $Dm32InstallRefused) {
			if ($a -match $pat) { throw "Refused: '$a' is never used by the install kit." }
		}
	}
}

function Get-Dm32InstallArgs($p, [string]$Port) {
	$a = @($p.StubWrap, '--upstream', $p.Upstream, $Port, '--board', 'dm32', '--slow-cable', '--baud', 'off', '--write-app', $p.Image)
	Assert-Dm32InstallArgs $a
	return , $a
}

function Get-Dm32RestoreArgs($p, [string]$Port) {
	$a = @($p.StubWrap, '--upstream', $p.Upstream, $Port, '--board', 'dm32', '--slow-cable', '--baud', 'off', '--write-app', $p.AppFromDump)
	Assert-Dm32InstallArgs $a
	return , $a
}

function Get-Dm32CodecInstallArgs($p, [string]$Port) {
	$keep = Get-Dm32CodecManifest $p.CodecManifest 'keep-below'
	$a = @($p.StubWrap, '--upstream', $p.Upstream, $Port, '--board', 'dm32', '--slow-cable', '--baud', 'off', '--write-app', $p.CodecImage,
		'--keep-below', $keep)
	Assert-Dm32InstallArgs $a
	return , $a
}

function Get-Dm32RecoveryArgs($p, [string]$Port) {
	$keep = Get-Dm32CodecManifest $p.CodecManifest 'keep-below'
	$a = @($p.StubWrap, '--upstream', $p.Upstream, $Port, '--board', 'dm32', '--slow-cable', '--baud', 'off', '--write-app', $p.Recovery,
		'--keep-below', $keep)
	Assert-Dm32InstallArgs $a
	return , $a
}

function Get-Dm32FallbackArgs($p, [string]$Port, [string]$Stock) {
	$a = @($p.Loader, '--stock', $Stock, '--port', $Port)
	Assert-Dm32InstallArgs $a
	return , $a
}

# Runs one write command: the line is logged, the output shown as it comes and logged. Returns the outcome:
#   'ok'           written and verified
#   'not-written'  stopped before the first sector write (dm32-stubtool exit 2, no WRITE BEGINS line): flash unchanged
#   'interrupted'  anything else: sector writes began, or it cannot be told that they did not
function Invoke-Dm32Write([string]$Log, [string[]]$PyArgs) {
	Assert-Dm32InstallArgs $PyArgs
	Write-Dm32Log $Log ("> py " + ($PyArgs -join ' '))
	$out = Invoke-Dm32Native 'py' $PyArgs -Echo
	$code = $LASTEXITCODE
	foreach ($line in $out) { Add-Content -Encoding utf8 -Path $Log -Value ("  " + $line) }
	Write-Dm32Log $Log "  (exit $code)"
	$began = @($out | Where-Object { "$_" -match 'dm32-stubtool: WRITE BEGINS' }).Count -gt 0
	if ($code -eq 0) { return 'ok' }
	if ($code -eq 2 -and -not $began) { return 'not-written' }
	return 'interrupted'
}

# The fallback's serial_loader.py waits for Enter behind a prompt without a newline, which a line-by-line capture would
# hide: it runs on the console directly, and only the command line and exit code go to the log
function Invoke-Dm32WriteInteractive([string]$Log, [string[]]$PyArgs) {
	Assert-Dm32InstallArgs $PyArgs
	foreach ($a in $PyArgs) { if ($a.Contains('"')) { throw "argument with a double quote refused: $a" } }
	Write-Dm32Log $Log ("> py " + ($PyArgs -join ' '))
	# Start-Process joins its arguments with spaces and quotes nothing (5.1): each is quoted here
	$line = ($PyArgs | ForEach-Object { '"' + $_ + '"' }) -join ' '
	$proc = Start-Process -FilePath 'py' -ArgumentList $line -NoNewWindow -Wait -PassThru
	$code = $proc.ExitCode
	Write-Dm32Log $Log "  (exit $code; the tool's output was on the screen only)"
	return $code
}

# A write refused or stopped before its first sector (README.md, "Stop rules")
$Dm32NotWrittenText = @"
NOTHING WAS WRITTEN. The tool stopped before its first sector write; the program flash is exactly as it was.
1. Switch the radio OFF and ON: it starts the firmware it had (stock, or the lab image).
2. Read the refusal above and note it in the lab log. Do NOT retry with another flag, never --force or
   --replace-stage, and do not switch to the update mode route because of a refusal.
3. A boot ROM load failure (no greeting answered, stub not loaded): retry once, then another cable (FTDI FT232R).
   Any other refusal: send the log lines to the project before trying again.
"@

# The rules after a write that began and did not end well (README.md, "Stop rules")
$Dm32WriteFailedText = @"
THE WRITE DID NOT FINISH. Do not enter the Baofeng update mode, do not try another tool.
1. Leave the radio and the cable as they are. Note the last lines above in the lab log.
2. Switch the radio OFF. Run the SAME script again: it starts the stub at power-on again, skips the sectors that are
   already right and writes the rest. The bootloader (0x0000-0xBFFF) was not touched, so the power-on route still works.
3. If it fails twice more: stop. Use another cable (FTDI FT232R preferred) and run Restore-Dm32Stock.ps1.
"@
