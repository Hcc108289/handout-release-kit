"""Replay a fictional two-edition handout, a rejected file, upgrade and restore."""
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
from shutil import copytree
import json
import os
import subprocess
import sys

from walkthrough import page

ROOT = Path(__file__).resolve().parents[1]
FIX = Path(__file__).resolve().parent / "fixtures" / "lesson.json"
BOM = b"\xef\xbb\xbf"
SCHEMA = "daedalus.handout.v1"
NEW_REPORT = ("student.md", "teacher.md")
BASE = ("original.md", "recipe.json", "receipt.json", "SEALED.sha256")


def need(ok, message):
    if not ok:
        raise ValueError(message)


def hashdata(b):
    return sha256(b).hexdigest()


def digest(path):
    return hashdata(path.read_bytes())


def tree(root):
    return {p.relative_to(root).as_posix(): digest(p) for p in root.rglob("*") if p.is_file()}


def data(obj):
    return (json.dumps(obj, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode()


def put(path, b):
    with path.open("xb") as f:
        f.write(b)
    return path


def dump(path, obj):
    return put(path, data(obj))


def cli(*args, rc=0):
    env = dict(os.environ, PYTHONUTF8="1", PYTHONNOUSERSITE="1")
    env.pop("PYTHONPATH", None)
    r = subprocess.run([sys.executable, "-B", "-m", "daedalus_handouts", *map(str, args)],
                       cwd=ROOT, env=env, capture_output=True, stdin=subprocess.DEVNULL, timeout=25)
    need(r.returncode == rc, "unexpected " + str(args[0]) + ": " + r.stderr.decode())
    if rc == 2:
        need(not r.stdout and r.stderr, "a refused command had no diagnostic")
        return None
    need(not r.stderr, "unexpected diagnostic: " + r.stderr.decode())
    return json.loads(r.stdout)


def recipe(revision):
    steps = ["validate-markers", "split-handout"]
    if revision == 2:
        steps.append("audit-blocks")
    return {"schema": SCHEMA, "revision": revision, "steps": steps + ["seal-receipt"]}


def compose(lesson):
    """Generate independently constructed expected subsets; keep mixed line endings."""
    rows = []
    def add(kind, text):
        index = len(rows)
        eol = "\r\n" if index % 4 in (0, 3) else "\n"
        rows.append((kind, (text + eol).encode("utf-8")))
    add("common", "# " + lesson["title"])
    add("common", "")
    for line in lesson["opening"]:
        add("common", line)
    add("common", "")
    blocks = []
    for item in lesson["problems"]:
        add("common", "## " + item["heading"])
        add("common", "")
        for line in item["public"]:
            add("common", line)
        add("common", "")
        add("start", ":::solution")
        open_line = len(rows)
        for line in item["private"]:
            add("teacher", line)
        add("end", ":::")
        close_line = len(rows)
        inside = b"".join(b for part, b in rows[open_line:close_line-1])
        blocks.append((open_line, close_line, hashdata(inside)))
        add("common", "")
    for line in lesson["closing"]:
        add("common", line)
    # Opaque, ordinary fenced data is part of both byte-identical outputs.
    for line in ("", "```text", "a = -2", "count = 4", "```"):
        add("common", line)
    original = BOM + b"".join(b for _, b in rows)
    student = BOM + b"".join(b for k, b in rows if k == "common")
    teacher = BOM + b"".join(b for k, b in rows if k in ("common", "teacher"))
    last_end = blocks[-1][1]
    invalid = BOM + b"".join(b for i, (_, b) in enumerate(rows, 1) if i != last_end)
    return original, student, teacher, invalid, blocks


def render_receipt(path):
    return json.loads((path / "receipt.json").read_bytes())


def result_status(behavior):
    return behavior.get("status")


def verify(work, want):
    value = cli("verify", work)
    need(value["status"] == "VERIFIED" and value["recorded_status"] == want, "verification result does not match recorded status")
    return value


def replay(out, lesson):
    original, student, teacher, invalid, blocks = compose(lesson)
    fixtures, audits = (out / x for x in ("inputs", "checks"))
    fixtures.mkdir()
    audits.mkdir()
    put(fixtures / "lesson.json", FIX.read_bytes())
    source = put(fixtures / "lesson.md", original)
    blocked_source = put(fixtures / "broken.md", invalid)
    r1 = dump(fixtures / "recipe-v1.json", recipe(1))
    r2 = dump(fixtures / "recipe-v2.json", recipe(2))
    original_set = tree(fixtures)
    previous = out / "valid-before"
    promoted = out / "valid-upgrade"
    trouble = out / "blocked-private"
    restored, restored_blocked = out / "recovered-valid", out / "recovered-blocked"

    good = cli("run", source, r1, previous)
    need(result_status(good) == "READY" and set(tree(previous)) == set(BASE + NEW_REPORT),
         "a normal run hasn't yielded exactly the declared outputs")
    old_seal = tree(previous)
    for name, expected in zip(NEW_REPORT, (student, teacher)):
        need((previous / name).read_bytes() == expected, "normal output differs from the fixture's exact expected bytes")
    for item in lesson["problems"]:
        for text in item["private"]:
            need(text.encode() not in student and text.encode() in teacher, "marked synthetic solution leaked")
    need((previous / "original.md").read_bytes() == original, "original was not sealed unmodified")
    dump(audits / "01-verify-before.json", verify(previous, "READY"))

    bad = cli("run", blocked_source, r1, trouble, rc=1)
    need(result_status(bad) == "REVIEW_REQUIRED" and bad.get("reason") == "UNCLOSED_SOLUTION"
         and bad.get("outputs") == {} and set(tree(trouble)) == set(BASE),
         "unclosed solution must yield only a private review receipt")
    need((trouble / "original.md").read_bytes() == invalid, "stopped input was lost")
    dump(audits / "02-verify-exception.json", verify(trouble, "REVIEW_REQUIRED"))
    refused_upgrade = out / "blocked-upgrade-private"
    fail_upgrade = cli("upgrade", trouble, r2, refused_upgrade, rc=1)
    need(fail_upgrade["status"] == "REVIEW_REQUIRED" and fail_upgrade["compatibility"]["exact_match"] is False
         and fail_upgrade["outputs"] == {} and set(tree(refused_upgrade)) == set(BASE + ("previous-recipe.json",)),
         "an upgrade improperly promoted a previously blocked document")
    dump(audits / "05-verify-blocked-upgrade.json", verify(refused_upgrade, "REVIEW_REQUIRED"))
    no_change = tree(trouble)

    new = cli("upgrade", previous, r2, promoted)
    need(result_status(new) == "READY" and new["compatibility"]["exact_match"] is True, "upgrade did not prove exact old/new match")
    upgraded_receipt = render_receipt(promoted)
    check_audit(upgraded_receipt, blocks, lesson)
    for name, expected in zip(NEW_REPORT, (student, teacher)):
        need((promoted / name).read_bytes() == expected, "upgrade changed output bytes")
    dump(audits / "03-verify-upgrade.json", verify(promoted, "READY"))
    both_restore = []
    for ws, target, referent in [(promoted, restored, original), (trouble, restored_blocked, invalid)]:
        result = cli("restore", ws, target)
        need(result_status(result) == "ORIGINAL_EXPORTED"
             and (target / "original.md").read_bytes() == referent, "restore did not recover byte-for-byte input")
        both_restore.append(result)
    dump(audits / "04-restore.json", both_restore)
    cli("restore", previous, restored, rc=2)

    altered = out / "changed-copy-private"
    copytree(previous, altered)
    snap = tree(altered)
    p = altered / "student.md"
    p.write_bytes(p.read_bytes() + b"\nSynthetic local tamper check only.\n")
    cli("verify", altered, rc=2)
    need(tree(altered)["student.md"] != snap["student.md"], "the negative check did not change its disposable copy")
    need(tree(previous) == old_seal and tree(trouble) == no_change and tree(fixtures) == original_set,
         "a source or an existing run was modified")
    cli("run", source, r1, previous, rc=2)
    need(tree(previous) == old_seal, "an existing run was overwritten")

    result = {
        "fictional": True, "offline": True, "model_calls": 0,
        "normal_status": good["status"], "blocked_status": bad["status"],
        "blocked_reason": bad["reason"], "blocked_line": bad["line"],
        "upgrade_exact": new["compatibility"]["exact_match"], "blocked_upgrade": fail_upgrade["status"],
        "restored_original_sha256": digest(restored / "original.md"),
        "restored_blocked_sha256": digest(restored_blocked / "original.md"), "tamper_refused": True,
        "old_work_unchanged": True, "input_sha256": original_set,
        "outputs_sha256": {n: digest(promoted / n) for n in NEW_REPORT},
        "report_replay_sha256": {x: digest(out / x / "receipt.json") for x in ("valid-before", "valid-upgrade", "blocked-private")},
        "teacher_block_count": len(blocks), "human_effort": "UNMEASURED",
    }
    dump(out / "demo-evidence.json", result)
    return result


def check_audit(receipt, expected, lesson):
    audit = receipt["block_audit"]
    need(len(audit) == len(expected), "upgrade did not record every answer block")
    for row, (first, last, checksum) in zip(audit, expected):
        need(row == {"first_marker_line": first, "last_marker_line": last, "interior_sha256": checksum},
             "answer audit did not preserve expected line endpoints and interior digest")
    proof = data(audit)
    need(all(line.encode() not in proof for p in lesson["problems"] for line in p["private"]),
         "block audit included raw synthetic answer text")


def summary(lesson, result):
    task = lesson["problems"][0]
    excerpt = "\n".join(task["public"])
    return page({
        "app": "Handout Release Kit",
        "title": "一份讲义，分别交给学生和教师",
        "why": "重复工作是删答案、查漏删、对版本。工具只执行明确约定的这几步，含糊结构先由人处理。",
        "outcome": "两份文件按规则生成；有一份在成稿前停止。",
        "what_next": "先核对学生稿没有误留答案，再选正确的文件给对应对象。",
        "outputs_heading": "题目相同，教师稿多一段答题要点",
        "outputs": [
            {"role": "学生版", "title": task["heading"], "excerpt": excerpt,
             "path": "valid-upgrade/student.md", "link_label": "打开学生稿"},
            {"role": "教师版 · 虚构演示", "title": task["heading"], "excerpt": excerpt + "\n\n" + "\n".join(task["private"]),
             "path": "valid-upgrade/teacher.md", "link_label": "打开教师稿"},
        ],
        "review_note": "只排除明确标出的答案区，不推断正文里的内容是不是答案。原样保留其余文本的顺序和换行。",
        "reject_status": "REVIEW_REQUIRED · 未产双稿",
        "reject_title": "第二个答案区未闭合",
        "reject_reason": f"检查记录指向原稿第 {result['blocked_line']} 行。工具没有猜测答案到哪里结束，只保留原件、配方和私有回执。",
        "reject_recovery": "请人工核对答案区的边界，在原件的副本改完后再生成到新的目录。回执可以复验，但不表示这份讲义可分发。",
        "reject_path": "blocked-private/receipt.json",
        "changes": [
            {"role": "版本 1 → 2", "title": "原稿和两份交付内容没变",
             "note": "升级只增加答案区的行范围与摘要。程序验证旧版后在新目录生成，学生版和教师版分别比对完整字节。",
             "path": "valid-upgrade/receipt.json", "link_label": "看新旧逐字校验结果"},
            {"role": "需要回原件", "title": "逐字恢复，不覆盖",
             "note": "正常与停住两条路径都实际恢复。原件的 UTF-8 字节、换行与答案区均从私有回执完整取回，新目录不得已存在。",
             "path": "checks/04-restore.json", "link_label": "看另存验证"},
        ],
        "migration_note": "改过副本中的学生稿后，复验会拒绝；旧件和旧回执不被修改。",
        "evidence": [
            ("正常运行：私有回执", "valid-before/receipt.json"),
            ("重放旧件：已核对全部预期文件", "checks/01-verify-before.json"),
            ("验证停住的回执：可核对，不是可发", "checks/02-verify-exception.json"),
            ("重放升级结果", "checks/03-verify-upgrade.json"),
            ("升级也没有放行那份异常讲义", "checks/05-verify-blocked-upgrade.json"),
            ("整个虚构例子的原件与输出摘要", "demo-evidence.json"),
        ],
        "private_note": "这是可公开的原创虚构讲义。真实工作区、教师稿、回执与原件要放在任何 Git 仓库之外的私有目录。本页链接含答案，仅供示范；自己的私有稿件不要随源码上传。",
        "limit_note": "作者离线走查。没有调用模型、联网或发送文件；没有真人返工计时和回本证明。",
    })


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("new_directory", type=Path)
    args = parser.parse_args()
    try:
        out = args.new_directory.resolve()
        out.mkdir()
        lesson = json.loads(FIX.read_bytes())
        evidence = replay(out, lesson)
        put(out / "00-start.html", summary(lesson, evidence).encode())
    except (OSError, ValueError, KeyError, subprocess.TimeoutExpired) as error:
        parser.exit(2, f"Demo did not finish: {error}\n")
    print("Demo complete. Open 00-start.html in the new output directory.")


if __name__ == "__main__":
    main()
