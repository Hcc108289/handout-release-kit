"""Compile, verify and restore a restricted fictional Markdown handout."""
from argparse import ArgumentParser
from pathlib import Path
import sys
from . import __version__
from .compiler import DOC, evaluate, upgraded
from .io_guard import Blocked, canonical, raw, save, verify_saved, put, digest

META=32*1024


def planned(source,recipe,old=None):
    out,report=evaluate(source,recipe) if old is None else upgraded(source,old,recipe)
    files={"original.md":source,"recipe.json":recipe,**out}
    if old is not None:
        files["previous-recipe.json"]=old
    return files,report,tuple(d for d in DOC if d not in files)


def check(directory):
    original=raw(directory/"original.md")
    recipe=raw(directory/"recipe.json",META)
    prior=directory/"previous-recipe.json"
    old=raw(prior,META) if prior.exists() or prior.is_symlink() else None
    files,report,absent=planned(original,recipe,old)
    receipt=verify_saved(directory,files,report,absent)
    return original,recipe,report,receipt


def main(argv=None):
    p=ArgumentParser(description=__doc__)
    p.add_argument("--version",action="version",version=__version__)
    sub=p.add_subparsers(dest="kind",required=True)
    for name,args in (("run",("input","recipe","destination")),("verify",("bundle",)),
                      ("restore",("bundle","destination")),("upgrade",("bundle","recipe","destination"))):
        a=sub.add_parser(name)
        for arg in args:
            a.add_argument(arg,type=Path)
    a=p.parse_args(argv)
    try:
        if a.kind=="run":
            source,recipe=raw(a.input),raw(a.recipe,META)
            files,r,_=planned(source,recipe)
            receipt=save(a.destination,files,r)
            out={**r,"receipt_sha256":receipt}
        else:
            source,recipe,old,prior=check(a.bundle)
            if a.kind=="verify":
                out={"status":"VERIFIED","recorded_status":old["status"],"receipt_sha256":prior}
            elif a.kind=="restore":
                a.destination.mkdir(mode=0o700)
                put(a.destination/"original.md",source)
                out={"status":"ORIGINAL_EXPORTED","original_sha256":digest(source)}
            else:
                next_=raw(a.recipe,META)
                files,r,_=planned(source,next_,recipe)
                receipt=save(a.destination,files,r)
                out={**r,"receipt_sha256":receipt}
    except Blocked as e:
        print(str(e),file=sys.stderr)
        return 2
    except (OSError,ValueError,TypeError,KeyError,RecursionError):
        print("Local document operation could not complete.",file=sys.stderr)
        return 2
    sys.stdout.buffer.write(canonical(out))
    return 1 if out["status"]=="REVIEW_REQUIRED" else 0


if __name__=="__main__":
    raise SystemExit(main())
