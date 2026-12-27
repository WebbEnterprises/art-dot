# Modified ART Dot V2 R3.2 source derivative from ART Duet V9; see UPSTREAM.md. Apache-2.0.
"""V2 only. A worker-private proposal can cross one pre-exam checkpoint."""
from pathlib import Path
from copy import deepcopy
import os,time
from . import method as M, native as N, native_adapter as A
from .historical import section_groups

from . import durability as F
MARKER=F.MARKER

def policy(s):
    d=s.D
    return (getattr(d,'reduction','off') in ('scheduled','research')
            and os.environ.get('ART_DOT_V2_REDUCE')=='1'
            and hasattr(d,'guard_session') and not s.R.get('guard_pending')
            and not s.R.get('review') and not s.R.get('exams') and not s.R.get('unread')
            and not getattr(s,'pend',None) and not getattr(s,'sat_known',None)
            and not getattr(d,'week_audit',False))

def quarantine(s):
    p=Path(s.run)/MARKER
    if not F.blocked(s.run):F.begin(s.run)

def signature(s):
    return A.digest([N.weights(s.L),{k:N.hash_tensor(v) for k,v in s.L.model.named_buffers()}])

def mark(d,b,T,rows,status):
    if status in ('skipped','stalled') and d.last is not None and d.last[0]==b:
        before=T.snap.detach()
        after=d.L.dp(b).weight.detach()
        if N.hash_tensor(before)==N.hash_tensor(d.last[1]):
            d.v2_mark=(d.guard_revision,b,N.hash_tensor(before),N.hash_tensor(after),
                       tuple(r['q'] for r in rows),status)

def begin(s,ids):
    d=s.D
    if not policy(s) or not getattr(d,'v2_mark',None):return
    d.v2_audit=None
    if getattr(d,"v2_spent",False) or ids!=d.guarded or not 1<=len(ids)<=7:return
    return (signature(s),d.guard_revision,A.digest(s.L.native.policy))

def finish(s,stamp,ids,packets,bad):
    if stamp and not bad and policy(s) and stamp==begin(s,ids):
        s.D.v2_audit=(stamp,deepcopy(packets),A.digest(s.D.rows))

def approved(ops,rows,packets):
    # Older bare word hits are not a complete semantic authority.
    readers=list(ops.C.guard_readers(ops.s))
    for r,p in zip(rows,packets,strict=True):
        if not ops.accepted(r,p,readers):return False
        if not ((M.week_guard(r) and M.week_result(p)=='pass') or N.reviewed(r,p)):return False
    return True

def parties(ops):
    return A.digest([[who,policy] for _,who,policy in ops.C.guard_readers(ops.s)])

class Live(A.HostOps):
    def review_changed(self,*args,**kw):
        path=Path(self.s.run)/'review.deadline'
        F.write(path,dict(until=min(self.deadline,time.monotonic()+65)))
        try:return super().review_changed(*args,**kw)
        finally:path.unlink(missing_ok=True)
    def native_batch(self,rows):
        packets=super().native_batch(rows)
        self.measured=deepcopy(packets)
        return packets

def cleared(d):
    d.fine=d.near=d.checked=d.just=d.spare=d.seen=None
    d.C={};d.at={};d.old.nx={}

def settle(s,ops,state,baseline,proposal,trial,good,b,roles):
    d=s.D
    # No optimizer, Desk or Bank call occurred while scratch weights were present.
    # Reject even a stale revision restored to the same endpoint.
    A.require_integrity(ops,state,baseline.weights,block=b,good=good,reason='precommit drift')
    if parties(ops)!=roles:return False
    packets=ops.measured
    approvals={r['row']:r for r in proposal.approvals}
    rows=deepcopy(d.rows);receipts={}
    if sorted(approvals)!=d.guarded or len(packets)!=len(d.guarded):return False
    for i,p,old in zip(d.guarded,packets,baseline.packets,strict=True):
        r=rows[i];a=approvals[i]
        if not ops.valid(r,p) or a['signature']!=N.guard_signature(r,p):return False
        if a['kind']=='exact':
            if p!=old:return False
            continue
        if a['kind']=='review':
            if not any((who,pol)==(a['reader'],a['policy']) for _,who,pol in ops.C.guard_readers(s)):return False
            r.update(guard_reader=a['reader'],guard_policy=a['policy'],guard_review=a['ref'])
            receipts[a['ref']]=dict(decision='pass',revision=d.guard_revision+1,reader=a['reader'],policy=a['policy'],weights=proposal.candidate_weights)
        elif a['kind']=='weekday' and M.week_guard(r) and M.week_result(p)=='pass':
            for k in ('guard_reader','guard_policy','guard_review','guard_binding'):r.pop(k,None)
        else:return False
        r.update(guard_signature=a['signature'],text=p['text'],tokens=list(p['tokens']),ids=list(p['ids']),tg=p['tokens']+[p['stop_id']])
        if r.get('long'):r['right']=[p['text']]
        if r.get('guard_review'):r['guard_binding']=N.approval_binding(r)
        if not N.final_guard(r,p):return False
    ops.tick()
    try:
        F.begin(s.run)
        ops.write_bits(b,trial)
        if ops.fingerprint()!=proposal.candidate_weights:raise A.Reject('install mismatch')
        # Build fresh batches for every changed sequence and all retained rows.
        bank=d.old
        new=M.Bank(s.L,d.fast,rows,bank.keep,bs=bank.bs,exact=bank.exact,label=None,spots=deepcopy(bank.spots))
        ops.tick()
        d.old=new;cleared(d)
        d.now=list(new.first);d.heard=dict(zip(d.guarded,deepcopy(packets),strict=True))
        byq={r["q"]:r for r in d.rows if not r["quiet"]}
        d.taught=[byq.get(x["q"],x) for x in getattr(d,"taught",[])]
        d.recent=[];d.can=[];d.added=0
        d.settle_in(b)
        d.old.label=bank.label
        ops.runtime_guard()
        if (d.guard_revision!=baseline.revision+1 or d.out or d.last[0]!=b
                or ops.read_bits(b)!=trial or ops.fingerprint()!=proposal.candidate_weights
                or not approved(ops,[d.rows[i] for i in d.guarded],packets)):
            raise A.Reject('settlement drift')
        ops.tick()
        s.R.setdefault('guard_reviews',{}).update(receipts)
        s.R['reduction_receipt']=dict(guard_ids=list(d.guarded),revision=d.guard_revision,block=b,before=proposal.before,
            after=proposal.after,weights=proposal.candidate_weights,packets=N.decisions(packets),
            policy=A.digest(s.L.native.policy),approvals=list(proposal.approvals),session=A.digest(d.guard_session))
        return True
    except BaseException as exc:
        try:ops.write_bits(b,good)
        finally:A.fail_closed(ops,'settlement uncertain',exc)

def before_checkpoint(s):
    if not getattr(s.D,'v2_mark',None):return
    t=time.monotonic()
    stats=s.R.setdefault('v2_stats',dict(attempts=0,skips=0,accepted=0))
    stats['reason']='ineligible'
    spent=getattr(s.D,'v2_spent',False)
    ok=_attempt(s,stats)
    attempted=not spent and getattr(s.D,'v2_spent',False)
    stats['attempts' if attempted else 'skips']+=1
    stats['seconds']=round(time.monotonic()-t,4)
    if ok:
        r=s.R['reduction_receipt']
        stats.update(reason='verified',accepted=stats['accepted']+1,before=r['before'],after=r['after'])
    elif attempted:stats['reason']='no_acceptance'
    return ok

def _attempt(s,stats):
    d=s.D;mark_=getattr(d,'v2_mark',None)
    if not mark_ or not policy(s) or getattr(s,'wrong',[]):return
    rev,b,base_hash,good_hash,targets,cut=mark_
    if getattr(d,'v2_spent',False) or not targets:return
    if rev!=d.guard_revision or d.out or d.team or not d.last or d.last[0]!=b:return
    if not 1<=len(d.guarded)<=7 or len(d.rows)>32:return
    ids={i for i in d.guarded if d.rows[i]['q'] in targets}
    if len(ids)!=len(targets):
        stats['reason']='awaiting_hold';return
    if len(d.guarded)-len(ids)>6:return
    if any(d.rows[i].get("guard_rejected") is not None for i in d.guarded):return
    saved=getattr(d,'v2_audit',None)
    if not saved and d.reduction!='research':
        stats['reason']='no_full_audit';return
    d.v2_mark=d.v2_audit=None;d.v2_spent=True
    if N.hash_tensor(d.last[1])!=base_hash or N.hash_tensor(s.L.dp(b).weight)!=good_hash:return
    t=time.monotonic()
    def stopped():
        return (getattr(d,'deadline',None) is not None and time.time()>=d.deadline) or any((Path(s.run)/flag).exists() for flag in ('pause','stop'))
    ops=Live(s,stopped,lambda:quarantine(s),deadline=t+119)
    if not (0<=b<s.L.nb):return
    try:
        ops.tick()
        state=ops.current();session,revision,roster,rows,key=state
        roles=parties(ops)
        if saved:
            stamp,packets,rows_hash=saved
            if stamp!=(ops.fingerprint(),revision,A.digest(s.L.native.policy)) or rows_hash!=A.digest(d.rows):return
            ops.baseline=A.Baseline(ops.seal,session,revision,roster,key,stamp[0],A.json.dumps(packets).encode())
        else:

            if any(not r.get('guard_review') and not M.week_guard(r) for r in rows):return
            try:
                if not ops.capture_existing_audit(approved_target_ids=ids,enabled=True,max_rows=7):return
            except ValueError as exc:
                if str(exc)=="incomplete native answer":return
                raise
        baseline=ops.baseline
        if not approved(ops,rows,baseline.packets):return
        if any(not d.rows[i]["tokens"] for i in ids):return
        base_s=time.monotonic()-t
        if parties(ops)!=roles:return
        good=ops.read_bits(b)
        raw=d.last[1].detach().contiguous().view(ops.torch.uint8).numpy().tobytes()
        base=A.canonical_bits(raw,'fp32' if d.last[1].dtype==ops.torch.float32 else 'bf16')
        ix=A.support(base,good)
        if not 16<len(ix)<=4096:return
        g=section_groups([divmod(i,s.L.d_in) for i in ix],list(range(len(ix))),'columns',16)
        groups=tuple(tuple(ix[j] for j in group) for _,group in g)
        trial=bytearray(good)
        for i in groups[0]:trial[2*i:2*i+2]=base[2*i:2*i+2]
        result=A.evaluate(ops,baseline=baseline,block=b,base=base,good=good,
                          groups=groups,cut=cut,enabled=True,max_reviews=2,max_calls=2)
        ops.tick()
        if result.state!='approved_candidate_NOT_installed':return
        if settle(s,ops,state,baseline,result,bytes(trial),good,b,roles):
            s._v2_readback=(ops,bytes(trial),result.candidate_weights)
            s.R['reduction_receipt'].update(baseline_s=base_s,total_s=time.monotonic()-t,scheduled=bool(saved))
            return True
    except A.Reject:return
    except Exception as exc:A.fail_closed(ops,'unexpected transaction failure',exc)
