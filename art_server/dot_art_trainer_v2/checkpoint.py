# Modified ART Dot V2 R3.2 source derivative from ART Duet V9; see UPSTREAM.md. Apache-2.0.
"""V2 checkpoints. Failures leave a persistent exclusion marker and no saved event."""
import time,os,hashlib
from pathlib import Path
from . import durability as F,native as N
import torch

def buffers(L):return {k:N.hash_tensor(v.reshape(-1)) for k,v in L.model.named_buffers()}

def parent(L):
    n=L.native
    F.check(N.runtime(L)==n.policy and n.stock==N.files(Path(L.folder)))
    F.check(n.buffers==buffers(L))
    return hashlib.sha256(F.raw([n.stock,n.base,n.policy,n.buffers])).hexdigest()

def confirm(L):
    down={id(L.dp(i).weight) for i in range(L.nb)}
    ps=dict(L.model.named_parameters())
    F.check(ps.keys()==L.native.base['parameters'].keys())
    for k,p in ps.items():
        if id(p) not in down:F.check(N.hash_tensor(p)==L.native.base['parameters'][k])
    return [N.hash_tensor(L.dp(i).weight.detach().to(L.store_dtype)) for i in range(L.nb)]

def resume(root,L,loader):
    try:
        p=F.current(root)
        if not p:return
        F.check(parent(L)==p['parent'])
        loader(L,str(Path(root)/p['state']))
        F.check(confirm(L)==p['down'] and F.current(root)==p)
    except BaseException:
        if not F.blocked(root):F.begin(root)
        raise

def save(s,changed):
    from . import transaction as X
    from .chapter import KEEP
    from safetensors.torch import load_file,save_file
    root=Path(s.run);L=s.L;D=s.D
    if not changed:F.begin(root)
    F.check(F.blocked(root))
    old=root/'reviewed.json'
    prior=F.read(old) if old.exists() else None
    if prior:F.verify(root,prior)
    name='state/'+str(time.time_ns())
    folder=root/name;folder.mkdir(parents=True);F.sync(folder.parent);F.sync(root)
    moved=[];count=0;names={'protected.json','record.snapshot'}
    for i in range(L.nb):
        w=L.dp(i).weight.detach().contiguous()
        base=D.base[i].to(L.store_dtype).contiguous()
        F.check(N.hash_tensor(base)==L.native.base['down'][i])
        bits=w.to(L.store_dtype)
        F.check(N.hash_tensor(bits.to(w.dtype))==N.hash_tensor(w))
        at=bits.view(torch.int16)!=base.view(torch.int16)
        if at.any():
            count+=int(at.sum());moved.append((bits[at].float()-base[at].float()).abs())
            f=folder/f'down{i:03d}.safetensors';names.add(f.name)
            save_file({'w':bits.clone()},str(f))
            with f.open('r+b') as out:os.fsync(out.fileno())
    m=torch.cat(moved) if moved else None
    guards=dict(rows=[{k:r[k] for k in KEEP if k in r} for r in D.rows if not r['quiet']],
                out=[D.rows[i]['q'] for i in D.out],sat=list(dict.fromkeys(s.sat_known+sorted(s.sat()))))
    F.write(folder/'protected.json',guards)
    reviewed=bool(changed)
    ref=name if reviewed else prior['state'] if prior else None
    rec=dict(s.R,state=name,prior_reviewed_state=ref,changed_weights=count,
             moved=dict(mean=round(float(m.mean()),4),median=round(float(m.median()),4),most=round(float(m.max()),4)) if moved else None)
    F.write(folder/'record.snapshot',rec)
    ptr=dict(state=name,chapter=s.n,reviewed=ref,parent=parent(L),down=confirm(L),files=F.inventory(folder),
             safe_sha=F.sha(old) if prior else None)
    F.check(set(ptr['files'])==names)
    F.check(F.raw(guards)==(folder/'protected.json').read_bytes())
    F.check(F.raw(rec)==(folder/'record.snapshot').read_bytes())
    for i,h in enumerate(ptr['down']):
        path=folder/f'down{i:03d}.safetensors'
        if path.exists():
            data=load_file(str(path))
            F.check(set(data)=={'w'} and data['w'].dtype==L.store_dtype and
                    data['w'].shape==L.dp(i).weight.shape and N.hash_tensor(data['w'])==h)
        else:F.check(h==L.native.base['down'][i])
    def guard():
        if changed:
            ops,trial,fp=s._v2_readback
            receipt=rec['reduction_receipt']
            F.check(not D.out and D.guard_revision==receipt['revision'] and ops.fingerprint()==fp
                    and ops.read_bits(receipt['block'])==trial)
            ops.runtime_guard();ops.tick()
    F.promote(root,Path(s.path),ptr,reviewed,guard)
    s.R.update(rec)
    if changed:del s._v2_readback
    s.B.saved(count)
    # Bound space. Preserve both prior pointers, chapter parents and exam states.
    import shutil
    keep={name,ref,getattr(D,'week_parent',None)}
    for item in ('previous-reviewed.json','previous-latest.json'):
        if (root/item).exists():keep.add(F.read(root/item)['state'])
    for path in root.glob('ch*/record.json'):
        record=F.read(path)
        keep.update((record.get('state'),record.get('weekday_recovery_parent'),record.get('prior_reviewed_state'),(record.get('passed') or {}).get('state')))
    for f in folder.parent.iterdir():
        if f.name.isdigit() and not f.is_symlink() and 'state/'+f.name not in keep:
            shutil.rmtree(f,ignore_errors=True)
