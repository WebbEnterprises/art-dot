# Modified ART Dot V2 R3.2 source derivative from ART Duet V9; see UPSTREAM.md. Apache-2.0.
"""Private Linux publication protocol. No tensor dependencies or mutable record as authority."""
from pathlib import Path
import os,json,hashlib,re,secrets

MARKER='v2.quarantine'
def blocked(root):return os.path.lexists(Path(root)/MARKER)
def check(ok):
    if not ok:raise ValueError('unverified V2 generation')
def raw(o):return json.dumps(o,allow_nan=False,sort_keys=True,separators=(',',':')).encode()
def read(p):return json.loads(p.read_bytes())
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def sync(p):
    fd=os.open(p,os.O_RDONLY|os.O_DIRECTORY)
    try:os.fsync(fd)
    finally:os.close(fd)
def write(p,obj):
    buf=raw(obj)
    tmp=p.with_name('.'+secrets.token_hex(16))
    with tmp.open('xb') as f:
        f.write(buf);f.flush();os.fsync(f.fileno())
    os.replace(tmp,p);sync(p.parent)
    check(p.read_bytes()==buf)
def begin(root):
    root=Path(root)
    with (root/MARKER).open('xb') as f:
        f.write(b'pending');f.flush();os.fsync(f.fileno())
    sync(root)
def inventory(folder):
    check(not folder.is_symlink() and not folder.parent.is_symlink())
    result={}
    for f in folder.iterdir():
        check(f.is_file() and not f.is_symlink())
        result[f.name]=sha(f)
    return result
def verify(root,ptr):
    check(re.fullmatch('state/[0-9]+',ptr['state']))
    f=root/ptr['state']
    check(inventory(f)==ptr['files'])
    snap=read(f/'record.snapshot')
    check(snap['state']==ptr['state'] and snap.get('prior_reviewed_state')==ptr['reviewed'])
    return snap
def current(root):
    root=Path(root)
    check(not blocked(root))
    latest=root/'latest.json'
    if not latest.exists():
        check(not (root/'state').exists())
        return None
    ptr=read(latest)
    verify(root,ptr)
    if ptr['reviewed']:
        safe=read(root/'reviewed.json')
        check(ptr['reviewed']==safe['state'] and ptr['safe_sha']==sha(root/'reviewed.json'))
        verify(root,safe)
    check(not blocked(root))
    return ptr
def promote(root,record,ptr,reviewed,guard):
    check(blocked(root))
    snapshot=verify(root,ptr)
    guard()
    # The marker prevents consumption of split generations. Previous snapshots remain intact.
    if (root/'latest.json').exists():
        prior=read(root/'latest.json')
        verify(root,prior)
        write(root/'previous-latest.json',prior)
    if reviewed:
        safe=root/'reviewed.json'
        if safe.exists():write(root/'previous-reviewed.json',read(safe))
        write(safe,ptr)
        ptr=dict(ptr,safe_sha=sha(safe))
    write(record,snapshot)
    write(root/'latest.json',ptr)
    check(verify(root,read(root/'latest.json'))==read(record))
    if ptr['reviewed']:check(sha(root/'reviewed.json')==ptr['safe_sha'])
    guard()
    (root/MARKER).unlink()
    sync(root)
