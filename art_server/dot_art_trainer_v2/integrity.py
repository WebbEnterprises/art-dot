# Modified ART Dot V2 R3.2 source derivative from ART Duet V9; see UPSTREAM.md. Apache-2.0.
"""Qualification-only provenance and before/after weight checks."""
from pathlib import Path
import sys,hashlib,inspect,platform,importlib.metadata
def sha(path):
    with Path(path).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def require(x):
    if not x:raise RuntimeError('native qualification provenance mismatch')
def source_stamp(root,classes):
    packages=['torch','safetensors','transformers','tokenizers','numpy']
    out=dict(python=platform.python_version(),versions={n:importlib.metadata.version(n) for n in packages},imports={},functions={})
    for n in packages:
        m=sys.modules[n];out['imports'][n]=sha(m.__file__)
    for obj in classes:
        path=Path(inspect.getsourcefile(inspect.unwrap(obj))).resolve()
        expected=Path(root).resolve().joinpath(*obj.__module__.split('.')).with_suffix('.py')
        require(path==expected and not expected.is_symlink())
        out['functions'][obj.__module__+'.'+obj.__qualname__]=sha(path)
    return out
def cold_decode(verify,decode,expected):
    require(verify()==expected)
    result=decode()
    require(verify()==expected)
    return result
