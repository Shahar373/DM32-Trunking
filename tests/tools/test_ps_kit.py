# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
"""Static checks of the Windows kits' PowerShell scripts, for a container without PowerShell: they do not replace
running them on Windows. Each script: ASCII; braces, brackets and parentheses balanced outside strings and comments;
every Dm32 function it calls defined in the kit; every $p.<Name> it reads set by Get-Dm32Paths / Get-Dm32InstallPaths;
every script it calls by path present; the codec route's write builders use --keep-below from CODEC_MANIFEST.txt; the
System Manager route's (sysmgr-kit) use --keep-from 0xE8000 from SYSMGR_MANIFEST.txt and write the right image; the
Phase 10 update kit's (sysmgr-update-kit) use --keep-from 0x7A000 from SYSMGR_UPDATE_MANIFEST.txt, the update image
for the update and af98e843 for the rollback, and only its guard names them."""
import glob
import os
import re
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
KITS = [os.path.join(ROOT, "hardware", k) for k in ("windows-kit", "install-kit", "sysmgr-kit", "sysmgr-update-kit")]
SCRIPTS = sorted(f for k in KITS for f in glob.glob(os.path.join(k, "*.ps1")))


def read(f):
    with open(f, "rb") as h:
        return h.read().decode("ascii").replace("\r\n", "\n")     # *.ps1 are checked out CRLF (.gitattributes)


def strip_code(src):
    """The code with comments, block comments, here-strings and quoted strings blanked out."""
    src = re.sub(r"<#.*?#>", "", src, flags=re.S)
    src = re.sub(r'@"\r?\n.*?\r?\n"@', '""', src, flags=re.S)
    src = re.sub(r"@'\r?\n.*?\r?\n'@", "''", src, flags=re.S)
    out = []
    for line in src.splitlines():
        res, i, q = [], 0, None
        while i < len(line):
            c = line[i]
            if q:
                if c == "`" and q == '"':
                    i += 2
                    continue
                if c == q:
                    if i + 1 < len(line) and line[i + 1] == q:      # doubled quote inside a string
                        i += 2
                        continue
                    q = None
                i += 1
                continue
            if c in "'\"":
                q = c
            elif c == "#":
                break
            else:
                res.append(c)
            i += 1
        out.append("".join(res))
    return "\n".join(out)


def defined_functions():
    names = set()
    for f in SCRIPTS:
        names |= set(re.findall(r"(?mi)^\s*function\s+([\w-]+)", read(f)))
    return names


def path_props():
    props = set()
    for f in SCRIPTS:
        src = read(f)
        props |= set(re.findall(r"^\s*(\w+)\s*=\s*Join-Path", src, flags=re.M))
        props |= set(re.findall(r"-NotePropertyName\s+(\w+)", src))
    return props | {"Root", "PSObject"}


class PsKit(unittest.TestCase):
    def test_found(self):
        names = {os.path.basename(f) for f in SCRIPTS}
        for n in ("Install-Dm32CodecImage.ps1", "Restore-Dm32RxOnly.ps1", "Test-Dm32CodecReady.ps1",
                  "Test-Dm32CodecRuntime.ps1", "Watch-Dm32Tier3.ps1"):
            self.assertIn(n, names)

    def test_balanced(self):
        pairs = {"(": ")", "[": "]", "{": "}"}
        for f in SCRIPTS:
            code = strip_code(read(f))
            stack = []
            for n, line in enumerate(code.splitlines(), 1):
                for c in line:
                    if c in pairs:
                        stack.append((c, n))
                    elif c in pairs.values():
                        self.assertTrue(stack and pairs[stack[-1][0]] == c,
                                        "%s:%d: unbalanced %s" % (os.path.basename(f), n, c))
                        stack.pop()
            self.assertEqual(stack, [], "%s: unclosed %s" % (os.path.basename(f), stack[-1:]))

    def test_functions_defined(self):
        known = defined_functions()
        for f in SCRIPTS:
            code = strip_code(read(f))
            for name in set(re.findall(r"\b((?:Get|Test|Invoke|New|Write|Assert|Confirm|Read)-Dm32[\w]*)", code)):
                self.assertIn(name, known, "%s calls %s, defined nowhere in the kits" % (os.path.basename(f), name))

    def test_path_properties(self):
        props = path_props()
        for f in SCRIPTS:
            if not re.search(r"\$p = Get-Dm32(Install|Sysmgr|Update)?Paths", read(f)):
                continue            # $p is something else there (Find-Dm32Port.ps1: a port)
            for name in set(re.findall(r"\$p\.(\w+)", read(f))):
                self.assertIn(name, props, "%s reads $p.%s, set by no paths function" % (os.path.basename(f), name))

    def test_called_scripts_exist(self):
        for f in SCRIPTS:
            for rel in re.findall(r'\$PSScriptRoot\\([\w.\\-]+\.ps1)', read(f)):
                target = os.path.normpath(os.path.join(os.path.dirname(f), rel.replace("\\", os.sep)))
                self.assertTrue(os.path.exists(target), "%s calls missing %s" % (os.path.basename(f), rel))

    def test_codec_builders(self):
        src = read(os.path.join(ROOT, "hardware", "install-kit", "Dm32Install.ps1"))
        for fn in ("Get-Dm32CodecInstallArgs", "Get-Dm32RecoveryArgs"):
            body = src[src.index("function " + fn):]
            body = body[:body.index("\n}\n")]
            self.assertIn("'--keep-below', $keep", body)
            self.assertIn("Get-Dm32CodecManifest $p.CodecManifest 'keep-below'", body)
            self.assertIn("Assert-Dm32InstallArgs", body)
        man = read(os.path.join(ROOT, "hardware", "install-kit", "CODEC_MANIFEST.txt"))
        self.assertRegex(man, r"(?m)^keep-below: 0x77000\b")
        # the codec install and recovery never pass the lab image's approval
        inst = read(os.path.join(ROOT, "hardware", "install-kit", "Install-Dm32CodecImage.ps1"))
        self.assertIn("Test-Dm32CodecApproval", inst)
        self.assertNotIn("Test-Dm32Approval ", inst)

    def test_sysmgr_builders(self):
        kit = os.path.join(ROOT, "hardware", "sysmgr-kit")
        src = read(os.path.join(kit, "Dm32Sysmgr.ps1"))
        for fn, image in (("Get-Dm32SysmgrUpgradeArgs", "$p.SysmgrCodecImage"), ("Get-Dm32SysmgrRollbackArgs", "$p.CodecImage")):
            body = src[src.index("function " + fn):]
            body = body[:body.index("\n}\n")]
            self.assertIn("'--write-app', %s," % image, body)
            self.assertIn("'--keep-from', $keep", body)
            self.assertIn("Get-Dm32SysmgrManifest $p 'keep-from'", body)
            self.assertIn("Assert-Dm32InstallArgs", body)
            self.assertNotIn("--keep-below", body)
        man = read(os.path.join(kit, "SYSMGR_MANIFEST.txt"))
        self.assertRegex(man, r"(?m)^keep-from: 0xE8000$")
        self.assertRegex(man, r"(?m)^baseline-codec-image-sha256: 658c180f9d202866fa79b770952d4b52bcbe8c7f783f5b7d6589fb5dd43377b1$")
        self.assertRegex(man, r"(?m)^baseline-app-sha256: d66e63a6e986a276be690c563fe36a6a960fb95d634a0bc7d090fa87fb3c868f$")
        # the paths: the merged image is the owner's, under C:\dm32\fw, never in the checkout
        self.assertIn("(Join-Path $fw 'rfoundry_dm32_rx-only-sysmgr_codec.bin')", src)
        # each writing script: its own builder, the upgrade approval only for the upgrade, typed confirmation
        inst = read(os.path.join(kit, "Install-Dm32SysmgrImage.ps1"))
        self.assertIn("Get-Dm32SysmgrUpgradeArgs $p $Port", inst)
        self.assertIn("Test-Dm32SysmgrApproval", inst)
        self.assertNotIn("RollbackArgs", inst)
        self.assertIn('"WRITE $sha8"', inst)
        rb = read(os.path.join(kit, "Restore-Dm32CodecBaseline.ps1"))
        self.assertIn("Get-Dm32SysmgrRollbackArgs $p $Port", rb)
        self.assertNotIn("UpgradeArgs", rb)
        self.assertIn('"ROLLBACK $sha8"', rb)
        # the merge script and the readiness check never write the radio
        for n in ("New-Dm32SysmgrCodecImage.ps1", "Test-Dm32SysmgrReady.ps1", "Test-Dm32SysmgrProgmem.ps1"):
            code = strip_code(read(os.path.join(kit, n)))
            self.assertNotIn("Invoke-Dm32Write", code, n)
            self.assertNotIn("Args $p $Port", code, n)
        merge = read(os.path.join(kit, "New-Dm32SysmgrCodecImage.ps1"))
        self.assertIn("$Dm32StockNrf049Sha256", merge)
        self.assertIn("'--stock', $p.StockFile, '--board', 'dm32', '--image', $p.SysmgrImage, '-o', $m", merge)


    def test_update_builders(self):
        kit = os.path.join(ROOT, "hardware", "sysmgr-update-kit")
        src = read(os.path.join(kit, "Dm32SysmgrUpdate.ps1"))
        for fn, image in (("Get-Dm32P10UpdateArgs", "$p.P10CodecImage"), ("Get-Dm32P10RollbackArgs", "$p.SysmgrCodecImage")):
            body = src[src.index("function " + fn):]
            body = body[:body.index("\n}\n")]
            self.assertIn("'--write-app', %s," % image, body)
            self.assertIn("'--keep-from', $keep", body)
            self.assertIn("Get-Dm32P10KeepFrom $p", body)
            self.assertIn("Assert-Dm32InstallArgs", body)
        keep = src[src.index("function Get-Dm32P10KeepFrom"):]
        self.assertIn("'0x7A000'", keep[:keep.index("\n}\n")])
        man = read(os.path.join(ROOT, "hardware", "sysmgr-kit", "SYSMGR_UPDATE_MANIFEST.txt"))
        self.assertRegex(man, r"(?m)^keep-from: 0x7A000$")
        self.assertRegex(man, r"(?m)^update-sectors-max: 110$")
        self.assertRegex(man, r"(?m)^baseline-merged-sha256: af98e84331065369982bf93d9dc2cf8bb7840b61745340d26c105302a9716b9e$")
        self.assertRegex(man, r"(?m)^baseline-firmware-git: 4dd4e9d4$")
        # the rollback target is the installed Phase 9 image's path, under C:\dm32\fw
        self.assertIn("(Join-Path $fw 'rfoundry_dm32_rx-only-sysmgr_codec.bin')",
                      read(os.path.join(ROOT, "hardware", "sysmgr-kit", "Dm32Sysmgr.ps1")))
        inst = read(os.path.join(kit, "Install-Dm32P10Image.ps1"))
        self.assertIn("Get-Dm32P10UpdateArgs $p $Port", inst)
        self.assertIn("Test-Dm32P10Approval", inst)
        self.assertNotIn("RollbackArgs", inst)
        self.assertIn('"WRITE $sha8"', inst)
        rb = read(os.path.join(kit, "Restore-Dm32SysmgrBaseline.ps1"))
        self.assertIn("Get-Dm32P10RollbackArgs $p $Port", rb)
        self.assertNotIn("UpdateArgs", rb)
        self.assertIn('"ROLLBACK $sha8"', rb)
        self.assertIn("Test-Dm32ProfileCompat", rb)
        for n in ("New-Dm32P10Image.ps1", "Test-Dm32P10Ready.ps1", "Test-Dm32P10Progmem.ps1", "Test-Dm32P10Runtime.ps1",
                  "Export-Dm32Profiles.ps1", "New-Dm32ApprovalFile.ps1"):
            code = strip_code(read(os.path.join(kit, n)))
            self.assertNotIn("Invoke-Dm32Write", code, n)
            self.assertNotIn("UpdateArgs", code, n)
            self.assertNotIn("RollbackArgs", code, n)


if __name__ == "__main__":
    unittest.main()
