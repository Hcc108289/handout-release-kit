"""Restricted, byte-preserving Markdown solution-block split."""
from dataclasses import dataclass
import re
from .io_guard import Blocked, require, decode, digest

SCHEMA="daedalus.handout.v1"
STEPS={1:["validate-markers","split-handout","seal-receipt"],
       2:["validate-markers","split-handout","audit-blocks","seal-receipt"]}
DOC=("student.md","teacher.md")
BOM=b"\xef\xbb\xbf"
FENCE=re.compile(r"^ {0,3}(?P<tag>`{3,}|~{3,})(?P<rest>.*)$")
RAW_HTML=re.compile(r"<!--|<!|<\?|</?[A-Za-z][A-Za-z0-9-]*(?:[\s/>]|$)")
NESTED=re.compile(r"^ {0,3}(?:>|[-*+]\s|[0-9]{1,9}[.)]\s)")
FENCE_NESTED=re.compile(r"^\s*(?:>\s*|[-*+]\s+|[0-9]{1,9}[.)]\s+)?(?:`{3,}|~{3,})")


@dataclass(frozen=True)
class Manual(Exception):
    code: str
    line: int


def recipe(value):
    d=decode(value)
    require(isinstance(d,dict) and set(d)=={"schema","revision","steps"}
            and d["schema"]==SCHEMA and type(d["revision"]) is int and d["revision"] in STEPS
            and d["steps"]==STEPS[d["revision"]],"unsupported declarative recipe")
    return d["revision"]


def lines(source):
    head=BOM if source.startswith(BOM) else b""
    b=source[len(head):]
    if b""==b:
        raise Manual("EMPTY_HANDOUT",1)
    if b"\x00" in b or b"\r" in b.replace(b"\r\n",b""):
        raise Manual("UNSUPPORTED_ENCODING_OR_LINE_END",1)
    try:
        b.decode("utf-8")
    except UnicodeDecodeError:
        raise Manual("UNSUPPORTED_ENCODING_OR_LINE_END",1) from None
    raw=b.split(b"\n")
    if len(raw)>50001 or len(raw)==50001 and raw[-1]:
        raise Manual("TOO_MANY_LINES",50001)
    result=[]
    for i,x in enumerate(raw):
        if i+1<len(raw):
            result.append(x+b"\n")
        elif x:
            result.append(x)
    return head,result


def split(source):
    head,items=lines(source)
    student=[head]
    teacher=[head]
    audits=[]
    active=None
    interior=[]
    meaningful=False
    fence=None
    nested=False
    if items and items[0].rstrip(b"\r\n")==b"---":
        raise Manual("UNSUPPORTED_FRONT_MATTER",1)
    for n,b in enumerate(items,1):
        t=b.rstrip(b"\r\n").decode("utf-8")
        marker=t in (":::solution",":::")
        if ":::" in t and (not marker or fence is not None or nested):
            raise Manual("AMBIGUOUS_MARKER",n)
        m=FENCE.match(t)
        if fence is not None:
            if m is not None:
                tag,rest=m.group("tag","rest")
                if tag[0]==fence[0] and len(tag)>=fence[1] and not rest.strip(" \t"):
                    fence=None
        elif m is not None:
            tag,rest=m.group("tag","rest")
            if tag[0]=="`" and "`" in rest:
                raise Manual("AMBIGUOUS_FENCE",n)
            fence=(tag[0],len(tag),n)
        elif FENCE_NESTED.match(t):
            raise Manual("AMBIGUOUS_FENCE",n)
        elif RAW_HTML.search(t):
            raise Manual("UNSUPPORTED_RAW_MARKUP",n)
        elif marker:
            if t==":::solution":
                if active is not None:
                    raise Manual("NESTED_SOLUTION",n)
                active=n
                interior=[]
                meaningful=False
            else:
                if active is None:
                    raise Manual("ORPHAN_SOLUTION_END",n)
                if not meaningful:
                    raise Manual("EMPTY_SOLUTION",active)
                audits.append({"first_marker_line":active,"last_marker_line":n,
                               "interior_sha256":digest(b"".join(interior))})
                active=None
            continue
        if fence is None:
            if not t.strip():
                nested=False
            elif NESTED.match(t):
                nested=True
        teacher.append(b)
        if active is None:
            student.append(b)
        else:
            interior.append(b)
            meaningful=meaningful or bool(t.strip())
    if fence is not None:
        raise Manual("UNCLOSED_FENCE",fence[2])
    if active is not None:
        raise Manual("UNCLOSED_SOLUTION",active)
    return dict(zip(DOC,(b"".join(student),b"".join(teacher)))),audits


def evaluate(source,config):
    r=recipe(config)
    document={"schema":"daedalus.receipt.v1","revision":r,"source_sha256":digest(source),
              "recipe_sha256":digest(config)}
    try:
        outputs,blocks=split(source)
    except Manual as problem:
        return {}, {**document,"status":"REVIEW_REQUIRED","line":problem.line,"reason":problem.code,
                    "outputs":{}}
    report={**document,"status":"READY","outputs":{k:digest(b) for k,b in outputs.items()},
            "solution_blocks":len(blocks)}
    if r==2:
        report["block_audit"]=blocks
    return outputs,report


def upgraded(source,old_config,new_config):
    old,prior=evaluate(source,old_config)
    new,after=evaluate(source,new_config)
    require(prior["revision"]<after["revision"],"only a supported forward revision may be proposed")
    after["compatibility"]={"old_revision":prior["revision"],"old_recipe_sha256":digest(old_config),
                            "old_receipt_sha256":digest(_receipt_bytes(prior)),
                            "prior_outputs":prior["outputs"],"candidate_outputs":after["outputs"],
                            "exact_match":prior["status"]==after["status"]=="READY" and old==new}
    if not after["compatibility"]["exact_match"]:
        return {},{**after,"status":"REVIEW_REQUIRED","reason":"INCOMPATIBLE_OR_UNREVIEWED_PREVIOUS_OUTPUT",
                   "outputs":{}}
    return new,after


def _receipt_bytes(report):
    from .io_guard import canonical
    return canonical(report)
