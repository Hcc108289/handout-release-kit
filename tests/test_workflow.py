"""Original synthetic CLI tests, not independent product acceptance."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT=Path(__file__).resolve().parents[1]
BASE=["validate-markers","split-handout","seal-receipt"]


class DaedalusTest(unittest.TestCase):
    def setUp(self):
        w=TemporaryDirectory(prefix="handout course ")
        self.addCleanup(w.cleanup)
        self.root=Path(w.name)
        self.r1=self.recipe("old",1,BASE)
        self.r2=self.recipe("new",2,[*BASE[:-1],"audit-blocks",BASE[-1]])

    def recipe(self,name,rev,steps):
        p=self.root/(name+".json")
        p.write_text(json.dumps({"schema":"daedalus.handout.v1","revision":rev,"steps":steps}),encoding="utf-8")
        return p

    def cli(self,*args,rc=0):
        p=subprocess.run([sys.executable,"-B","-S","-m","daedalus_handouts",*map(str,args)],
                         cwd=ROOT,capture_output=True)
        self.assertEqual(p.returncode,rc,(args,p.stdout,p.stderr))
        if rc!=2:
            return json.loads(p.stdout)
        self.assertEqual(p.stdout,b"")

    def test_pair_replay_upgrade_restore(self):
        head="\ufeff# Fictional frequencies\r\nQuestion: what is the period?\n".encode("utf-8")
        reveal=b"Sample answer: 2 ms\r\n"
        tail=b"\r\n~~~text\nexample of raw data\r\n~~~\nEnd without final newline"
        original=head+b":::solution\r\n"+reveal+b":::\n"+tail
        doc=self.root/"worksheet.md"
        doc.write_bytes(original)
        prepared=self.root/"run r1"
        result=self.cli("run",doc,self.r1,prepared)
        self.assertEqual(result["status"],"READY")
        self.assertEqual((prepared/"student.md").read_bytes(),head+tail)
        self.assertEqual((prepared/"teacher.md").read_bytes(),head+reveal+tail)
        self.assertEqual(doc.read_bytes(),original)
        self.cli("run",doc,self.r1,prepared,rc=2)
        self.assertEqual(self.cli("verify",prepared)["recorded_status"],"READY")
        before={f.name:f.read_bytes() for f in prepared.iterdir()}
        upgraded=self.root/"run r2"
        r=self.cli("upgrade",prepared,self.r2,upgraded)
        self.assertTrue(r["compatibility"]["exact_match"])
        self.assertEqual(r["block_audit"],[{"first_marker_line":3,"last_marker_line":5,
                                           "interior_sha256":sha256(reveal).hexdigest()}])
        self.assertEqual({f.name:f.read_bytes() for f in prepared.iterdir()},before)
        for name in ("student.md","teacher.md"):
            self.assertEqual((upgraded/name).read_bytes(),before[name])
        self.assertEqual(self.cli("verify",upgraded)["recorded_status"],"READY")
        restored=self.root/"restored source"
        self.cli("restore",upgraded,restored)
        self.assertEqual((restored/"original.md").read_bytes(),original)
        self.cli("restore",upgraded,restored,rc=2)
        self.cli("upgrade",upgraded,self.r1,self.root/"not forward",rc=2)
        (upgraded/"teacher.md").write_bytes(b"altered")
        self.cli("verify",upgraded,rc=2)
        self.assertEqual(self.cli("verify",prepared)["recorded_status"],"READY")

    def test_manual_never_outputs_distribution(self):
        cases=[
            (b"# Lesson\n:::solution\nSecret\n","UNCLOSED_SOLUTION"),
            (b"# Lesson\n:::\n","ORPHAN_SOLUTION_END"),
            (b"# Lesson\n:::solution\n \t\n:::\n","EMPTY_SOLUTION"),
            (b"# Lesson\n:::solution\n:::solution\nX\n:::\n:::\n","NESTED_SOLUTION"),
            (b"# Lesson\n> :::solution\nQ\n","AMBIGUOUS_MARKER"),
            (b"# Lesson\n~~~\n:::solution\n~~~\n","AMBIGUOUS_MARKER"),
            (b"# Lesson\n:::Solution\nX\n:::\n","AMBIGUOUS_MARKER"),
            (b"# Lesson\n- A\n:::solution\nX\n:::\n","AMBIGUOUS_MARKER"),
            (b"# Lesson\n~~~\nnever closes\n","UNCLOSED_FENCE"),
            (b"# Lesson\n<!-- hidden markup -->\n","UNSUPPORTED_RAW_MARKUP"),
        ]
        for i,(sample,reason) in enumerate(cases):
            doc=self.root/(str(i)+".md")
            doc.write_bytes(sample)
            run=self.root/("blocked "+str(i))
            review=self.cli("run",doc,self.r1,run,rc=1)
            self.assertEqual((review["status"],review["reason"],review["outputs"]),("REVIEW_REQUIRED",reason,{}))
            self.assertNotIn("Secret",json.dumps(review))
            self.assertFalse((run/"teacher.md").exists() or (run/"student.md").exists())
            self.assertEqual(self.cli("verify",run)["recorded_status"],"REVIEW_REQUIRED")
        first=self.root/"blocked 0"
        next_=self.root/"cannot propose"
        invalid=self.cli("upgrade",first,self.r2,next_,rc=1)
        self.assertFalse(invalid["compatibility"]["exact_match"])
        self.assertFalse((next_/"student.md").exists() or (next_/"teacher.md").exists())
        self.assertEqual(self.cli("verify",next_)["recorded_status"],"REVIEW_REQUIRED")
        restored=self.root/"review original"
        self.cli("restore",next_,restored)
        self.assertEqual((restored/"original.md").read_bytes(),cases[0][0])
        (first/"student.md").write_bytes(b"alien")
        self.cli("verify",first,rc=2)
        candidate=self.recipe("not whitelist",1,[*BASE,"unknown-step"])
        refused=self.root/"not approved"
        self.cli("run",self.root/"0.md",candidate,refused,rc=2)
        self.assertFalse(refused.exists())


if __name__=="__main__":
    unittest.main()
