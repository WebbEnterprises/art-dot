# Modified ART Dot V2 R4.2 generic source derivative from ART Duet V9; see UPSTREAM.md. Apache-2.0.
"""A private attempt is bound to a run and may publish once, after both processes exit."""
from pathlib import Path
import os,json,hashlib,secrets,re,stat
from .. import runs as RU
from .durability import blocked,current
from .workflow_policy import VERSION

def require(ok,msg='Dot checkpoint evidence mismatch'):
    if not ok:raise ValueError(msg)

def read(p):return json.loads(p.read_bytes())
def digest(v):return hashlib.sha256(json.dumps(v,sort_keys=True,allow_nan=False,separators=(',',':')).encode()).hexdigest()
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def sync(d):
    fd=os.open(d,os.O_RDONLY)
    try:os.fsync(fd)
    finally:os.close(fd)

def atomic(path,data):
    tmp=path.with_name('.'+secrets.token_hex(12))
    with tmp.open('x') as f:json.dump(data,f,sort_keys=True,allow_nan=False);f.flush();os.fsync(f.fileno())
    os.link(tmp,path);tmp.unlink();sync(path.parent)

def files(folder,durable=False):
    result={}
    for f in sorted(folder.iterdir()):
        if f.is_dir():continue
        if durable:
            with f.open('rb') as handle:os.fsync(handle.fileno())
        result[f.name]=sha(f)
    if durable:sync(folder)
    return result

def complete(r):
    e=(r.get('exams') or [{}])[-1]
    return (r.get('workflow_policy_version')==VERSION and r.get('status')=='passed' and not any(r.get(k) for k in ('more_to_do','unread','carried','left_out','review','teaching'))
            and e.get('native_working') is True and bool(re.fullmatch('[0-9a-f]{64}',e.get('decision_sha',''))) and e.get('of',0)>=10 and e.get('score')==e['of']==len(e['qs'])==len(e['hits'])==len(e['cids'])
            and all(x is True for x in e['hits']) and e['old_kept']==e['old_of'])

def learning_evidence(d,record):
    """Presentation of actual working mastery, not export certification."""
    d=Path(d)
    require(complete(record) and not blocked(d),'working mastery incomplete')
    ptr=current(d);require(ptr and ptr['chapter']==record['number'] and ptr['state']==record['state'],'mastery pointer mismatch')
    state=d/ptr['state'];snap=read(state/'record.snapshot');guards=read(state/'protected.json')
    # Snapshot preceded the final status/pass annotation but contains the actual
    # native score, complete exam packet digest and protected bank at exact state.
    require(not guards['out'] and not snap.get('carried') and not snap.get('review') and not snap.get('unread'),'mastery retention pending')
    require(snap.get('exams')==record['exams'] and snap.get('changed_weights')==record['changed_weights'],'mastery snapshot mismatch')
    require(snap.get('held')==snap.get('protected')==record['held']==record['protected']==len(guards['rows']),'mastery retained roster mismatch')
    e=record['exams'][-1]
    require(record['passed']==dict(exam=len(record['exams']),score=e['score'],of=e['of'],state=ptr['state']),'mastery pass annotation mismatch')
    path=d/f"ch{record['number']:02d}/record.json"
    require(read(path)==record and not blocked(d),'mastery record changed')
    return dict(pointer=sha(d/'latest.json'),record=sha(path),state=ptr['state'],exam=e['decision_sha'])

def freeze_learning(d,record):
    """Small immutable pass receipt; no duplicate model serialization."""
    d=Path(d);evidence=learning_evidence(d,record);path=d/f"ch{record['number']:02d}/learning-pass.json"
    if path.exists():require(read(path)==evidence,'mastery receipt mismatch')
    else:atomic(path,evidence)
    return evidence

def learning_passed(d,record):
    try:
        evidence=learning_evidence(d,record)
        path=Path(d)/f"ch{record['number']:02d}/learning-pass.json"
        if path.exists():return read(path)==evidence
        return False
    except (ValueError,OSError,KeyError,IndexError,TypeError,AttributeError):return False

def binding(d):
    latest=current(d);require(latest)
    require(re.fullmatch('state/[0-9]+',latest['state']))
    state=d/latest['state'];protected=read(state/'protected.json')
    require(not protected['out'] and protected['rows'],'unresolved retention')
    chapters=sorted((d/'chapters').glob('*.json'))
    require(len(chapters)==latest['chapter']>0)
    records=[d/f'ch{i+1:02d}/record.json' for i in range(len(chapters))]
    require(all(complete(read(f)) for f in records),'repair or exam pending')
    require(read(records[-1])['state']==latest['state'])
    return dict(run=d.name,latest=latest,model=read(d/'run.json')['model'],settings=sha(d/'settings.json'),
                stock_check=sha(d/'stock-check.json') if (d/'stock-check.json').exists() else None,panel=sha(d/'work/frozen.json') if (d/'work/frozen.json').exists() else None,chapters=[sha(f) for f in chapters],records=[sha(f) for f in records],patch=files(state))

def prepare(d,a,hot):
    check=binding(d);state=d/check['latest']['state']
    require(check['patch']==files(state,True))
    require(hot['packets'] and len(hot['packets'])==len(hot['roster']) and all(x['stop'] is True and type(x['stop_id'])==int for x in hot['packets']))
    atomic(a/'hot.json',hot)
    atomic(a/'pending.json',dict(nonce=a.name,scope=check,hot=sha(a/'hot.json'),export=files(a/'model',True)))

def verify(d,a,installed=None):
    m=read(a/'pending.json');e=read(a/'hot-exit.json')
    require(e['code']==0 and e['nonce']==m['nonce']==a.name and e['pending']==sha(a/'pending.json'))
    require(not (a/'quarantine.json').exists() and m['scope']==binding(d) and m['hot']==sha(a/'hot.json') and m['export']==files(installed or a/'model'))
    return m

def consume(d,a):
    verify(d,a)
    atomic(a/'consumed.json',dict(hot_exit=sha(a/'hot-exit.json'),nonce=a.name))

def identities(d,a,folder,scope):
    """Cheap Linux change detector only. Selection and download still hash bytes."""
    state=scope['latest']['state']
    require(re.fullmatch('state/[0-9]+',state))
    def stamp(path):
        info=path.lstat()
        import stat
        require(stat.S_ISREG(info.st_mode))
        return [info.st_dev,info.st_ino,info.st_size,info.st_mtime_ns,info.st_ctime_ns]
    paths=[d/name for name in ('run.json','latest.json','settings.json')]
    paths.extend(d/name for name in ('stock-check.json','work/frozen.json') if (d/name).exists())
    paths.extend((d/'chapters').glob('*.json'))
    paths.extend(d/f'ch{i+1:02d}/record.json' for i in range(len(scope['chapters'])))
    paths.extend((d/state).iterdir())
    reviewed=scope['latest'].get('reviewed')
    if reviewed:
        require(re.fullmatch('state/[0-9]+',reviewed))
        paths.append(d/'reviewed.json')
        paths.extend((d/reviewed).iterdir())
    paths.extend(a/(key+'.json') for key in ('pending','hot','hot-exit','consumed','cold','cold-exit'))
    return digest(dict(inputs={str(q.relative_to(d)):stamp(q) for q in paths},
                       model={q.name:stamp(q) for q in folder.iterdir()}))

def checkpoint_in_progress(d,st=None):
    """Presentation only. A pending marker never grants resume, download or publication."""
    from .. import jobs
    d=Path(d)
    try:
        st=read(d/'status.json') if st is None else st
        marker=d/'v2.quarantine'
        before=marker.lstat()
        if not stat.S_ISREG(before.st_mode):return False
        content=marker.read_bytes()
        after=marker.lstat()
        def stamp(x):return (x.st_dev,x.st_ino,x.st_size,x.st_mtime_ns,x.st_ctime_ns)
        if not stat.S_ISREG(after.st_mode) or stamp(after)!=stamp(before):return False
        lease=read(d/'worker-identity.json')
        if type(lease)is not dict or set(lease)!={'pid','start'}:return False
        pid=lease.get("pid");start=lease.get("start")
        return (st.get("state")=="running" and type(pid)is int and pid>1 and st.get("pid")==pid
                and type(start) in (int,str) and bool(start)
                and content==b"pending"
                and jobs.running_identity(d.name,st) is True
                and jobs.pid_start(pid)==start)
    except (OSError,ValueError,TypeError,AttributeError,KeyError):return False

def verification(d,st=None):
    d=Path(d)
    if blocked(d):
        if checkpoint_in_progress(d,st):return "checkpointing"
        # Atomic promotion may remove the marker between the two reads.
        # Only presentation can fall through; authorization gates are unchanged.
        if blocked(d):return "unavailable"
    try:
        st=read(d/'status.json') if st is None else st
        if st.get('state')=='done':
            if certified(d):return 'verified'
            if st.get('certified') or (d/'certified.json').exists():return 'unavailable'
        if st.get('state')=='running' and st.get('verification')=='pending':return 'pending'
        if st.get('state')=='failed' and st.get('verification')=='cold_failed':return 'cold_failed'
    except (OSError,ValueError,AttributeError):return 'unavailable'
    return 'working_only'

def finish(d,a):
    require(not blocked(d))
    scope=read(a/'pending.json')['scope']
    stamps=identities(d,a,a/'model',scope)
    m=verify(d,a);e=read(a/'cold-exit.json');c=read(a/'cold.json')
    require(e['code']==0 and e['nonce']==a.name and e['cold']==sha(a/'cold.json'))
    require(read(a/'consumed.json')==dict(hot_exit=sha(a/'hot-exit.json'),nonce=a.name))
    require(c==dict(consumed=sha(a/'consumed.json'),nonce=a.name,hot=m['hot'],match=True))
    require(not any((d/x).exists() for x in ('stop','pause')))
    target=d/'export/taught-model';target.parent.mkdir(exist_ok=True)
    require(not target.exists() and not (d/'certified.json').exists())
    require(stamps==identities(d,a,a/'model',m['scope']))
    cert=dict(identities=stamps,nonce=a.name,pending=sha(a/'pending.json'),cold_exit=sha(a/'cold-exit.json'),export=m['export'],scope=m['scope'])
    atomic(a/'verified.json',cert)
    os.rename(a/'model',target);sync(target.parent)
    atomic(d/'certified.json',cert)
    return cert

def certified(d,full=False):
    if blocked(d):return False
    d=Path(d)
    try:
        status=read(d/'status.json');c=read(d/'certified.json');n=c['nonce']
        if status.get('state')!='done' or status.get('certified')!=digest(c) or not re.fullmatch('[0-9a-f]{48}',n):return False
        a=d/'native'/n;t=d/'export/taught-model'
        if (a/'quarantine.json').exists() or c!=read(a/'verified.json') or c['scope']['run']!=d.name:return False
        if c['identities']!=identities(d,a,t,c['scope']):return False
        if full:
            m=verify(d,a,t)
            require(read(a/'consumed.json')==dict(hot_exit=sha(a/'hot-exit.json'),nonce=n))
            require(read(a/'cold.json')==dict(consumed=sha(a/'consumed.json'),nonce=n,hot=m['hot'],match=True))
            require(read(a/'cold-exit.json')['code']==0 and read(a/'cold-exit.json')['nonce']==n)
            return (m['scope']==c['scope']==binding(d) and c['pending']==sha(a/'pending.json') and c['cold_exit']==sha(a/'cold-exit.json')
                    and read(a/'cold-exit.json')['cold']==sha(a/'cold.json') and m['export']==c['export'])
        return (t/'config.json').is_file()
    except (OSError,ValueError,KeyError,TypeError,IndexError,AttributeError):return False

def report(d):
    """Owner aggregate. Never archive the run tree, working panel or raw packets."""
    d=Path(d)
    require(certified(d,full=True))
    c=read(d/'certified.json')
    out=[]
    for i in range(1,len(c['scope']['chapters'])+1):
        r=read(d/f'ch{i:02d}/record.json');e=r['exams'][-1]
        out.append(dict(exam=e['score'],questions=e['of'],held=e['old_kept'],required=e['old_of'],
                        changed=r.get('changed_weights')))
    return dict(certificate=digest(c),chapters=out,verified_cold=True)
