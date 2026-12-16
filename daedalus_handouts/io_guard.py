"""Bounded local inputs and sealed, never-overwritten evidence workspaces."""
from hashlib import sha256
import json
import os
import stat

CAP=4*1024*1024


class Blocked(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise Blocked(message)


def canonical(value):
    return (json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False)+"\n").encode()


def digest(value):
    return sha256(value).hexdigest()


def decode(data):
    def pairs(items):
        out=dict(items)
        require(len(out)==len(items),"duplicate recipe key")
        return out
    def bad(_):
        raise Blocked("invalid number")
    return json.loads(data.decode("utf-8-sig"),object_pairs_hook=pairs,parse_constant=bad)


def raw(path,limit=CAP):
    s=path.lstat()
    require(stat.S_ISREG(s.st_mode) and not getattr(s,"st_file_attributes",0)&0x400 and s.st_size<=limit,
            "unsafe file or size")
    with path.open("rb") as f:
        data=f.read(limit+1)
    require(len(data)==s.st_size,"file changed while reading")
    return data


def put(path,b):
    with path.open("xb") as f:
        f.write(b)
        f.flush()
        os.fsync(f.fileno())


def save(directory,files,report):
    data=canonical(report)
    directory.mkdir(mode=0o700)
    for name,b in files.items():
        put(directory/name,b)
    put(directory/"receipt.json",data)
    put(directory/"SEALED.sha256",(digest(data)+"\n").encode("ascii"))
    return digest(data)


def verify_saved(directory,files,report,absent=()):
    data=canonical(report)
    require(raw(directory/"SEALED.sha256",65)==(digest(data)+"\n").encode("ascii")
            and raw(directory/"receipt.json",CAP)==data,"receipt or seal differs from replay")
    require(all(raw(directory/name,CAP)==b for name,b in files.items()),"output differs from replay")
    require(all(not (directory/name).exists() and not (directory/name).is_symlink() for name in absent),
            "unexpected output in manual-review receipt")
    return digest(data)
