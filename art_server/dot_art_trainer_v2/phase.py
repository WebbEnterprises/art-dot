# Modified ART Dot V2 R3.2 source derivative from ART Duet V9; see UPSTREAM.md. Apache-2.0.
"""Internal process entry. Never create a second learner inside this process."""
import os,sys,re,ctypes
from pathlib import Path
from .publication import require
def child(path,nonce,mode,owner):
    d=Path(path);a=d/'native'/nonce
    require(re.fullmatch('[0-9a-f]{48}',nonce) and a.is_dir() and mode in ('hot','cold'))
    require(ctypes.CDLL(None).prctl(1,9,0,0,0)==0 and int(owner)==os.getppid(),'supervisor unavailable')
    # Linux-only V2 private worker. Constrain this child, never the queue or other jobs.
    allowed=sorted(os.sched_getaffinity(0))[:4]
    require(bool(allowed))
    os.sched_setaffinity(0,allowed)
    require(os.sched_getaffinity(0)==set(allowed))
    if os.environ.get('DOT_LOCAL_PANEL')=='1':
        raise RuntimeError('Private qualification mode is not distributed.')
    if mode=='hot':
        from .hot import main
        main(path,a)
    else:
        from .native import cold
        cold(d,a)
if __name__=='__main__':child(*sys.argv[1:])
