"""Exercise a real portable install, run, compatibility update and uninstall."""
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]


class Portable(unittest.TestCase):
    def test_full_lifecycle(self):
        with TemporaryDirectory(prefix="fictional handout 中文 ") as td:
            p = Path(td)
            setup = ROOT / "tools/portable.py"
            def cli(*args, rc=0):
                q = subprocess.run([sys.executable, "-B", *map(str, args)], cwd=p,
                                   capture_output=True, check=False, timeout=30)
                self.assertEqual(q.returncode, rc, q.stderr.decode(errors="replace"))
                return q.stdout
            archive = p / "reviewed.pyz"
            digest = cli(setup, "build", ROOT, archive).decode().strip()
            second = p / "again.pyz"
            self.assertEqual(digest, cli(setup, "build", ROOT, second).decode().strip())
            self.assertEqual(archive.read_bytes(), second.read_bytes())
            installed=p/"program one"
            cli(setup,"install",archive,"0"*64,installed,rc=2)
            self.assertFalse(installed.exists())
            cli(setup,"install",archive,digest,installed)
            cli(setup,"install",archive,digest,installed,rc=2)
            app=installed/"Daedalus.pyz"
            original=p/"handout.md"
            source=b"\xef\xbb\xbf# Practice\r\n\r\nQuestion\n\n:::solution\r\nAnswer\n:::\r\n"
            original.write_bytes(source)
            def recipe(rev):
                ops=["validate-markers","split-handout"]
                if rev==2:
                    ops.append("audit-blocks")
                ops.append("seal-receipt")
                path=p/f"recipe{rev}.json"
                path.write_text(json.dumps({"schema":"daedalus.handout.v1","revision":rev,"steps":ops}),encoding="utf-8")
                return path
            old=p/"old run"
            cli(app,"run",original,recipe(1),old)
            self.assertNotIn(b"Answer",(old/"student.md").read_bytes())
            self.assertIn(b"Answer",(old/"teacher.md").read_bytes())
            keep={f.name:f.read_bytes() for f in old.iterdir()}
            newer=p/"second installation"
            cli(setup,"install",second,digest,newer)
            newer_app=newer/"Daedalus.pyz"
            upgrade=p/"new run"
            cli(newer_app,"upgrade",old,recipe(2),upgrade)
            for n in ("student.md","teacher.md"):
                self.assertEqual((old/n).read_bytes(),(upgrade/n).read_bytes())
            cli(newer_app,"verify",upgrade)
            recovered=p/"restored"
            cli(newer_app,"restore",upgrade,recovered)
            self.assertEqual((recovered/"original.md").read_bytes(),source)
            extra=installed/"do not delete"
            extra.write_bytes(b"keep")
            cli(setup,"uninstall",installed,digest,rc=2)
            self.assertEqual(extra.read_bytes(),b"keep")
            self.assertTrue(app.is_file())
            cli(setup,"uninstall",installed,"0"*64,rc=2)
            extra.unlink()
            cli(setup,"uninstall",installed,digest)
            self.assertFalse(installed.exists())
            self.assertEqual({f.name:f.read_bytes() for f in old.iterdir()},keep)
            self.assertEqual(original.read_bytes(),source)
            cli(newer_app,"verify",old)
