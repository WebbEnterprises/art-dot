# Modified ART Dot V2 R3.2 source derivative from ART Duet V9; see UPSTREAM.md. Apache-2.0.
"""Unwired, source-only ART V2 host adapter. Evaluates one exact-value candidate,
restores resident W_good *before* reviewer call and always returns uncommitted.
Never imports torch or host at module import. Host is pinned, tests use mocks."""
from copy import deepcopy
from dataclasses import dataclass
from hashlib import sha256
import json, time, sys, math
from array import array

def digest(x):
    return sha256(json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()

class Reject(Exception): pass
class Quarantine(BaseException): pass

@dataclass(frozen=True)
class Baseline:
    seal: object
    session: str
    revision: int
    roster: tuple[int,...]
    state: str
    weights: str
    packet_bytes: bytes

    @property
    def packets(self): return tuple(json.loads(self.packet_bytes))

@dataclass(frozen=True)
class Proposal:
    state: str
    before: int=0
    after: int=0
    elapsed: float=0.
    candidate_weights: str=''
    approvals: tuple=()

class HostOps:
    """Binding factory for exact pinned V2 sibling. Real classes/functions, no
    untrusted HTTP entry. Set up only under the shared MAX1 host worker lock."""
    def __init__(self, chapter, stop, quarantine, deadline=None):
        from . import native as N, chapter as C, method as M
        import torch
        self.N,self.C,self.M,self.torch=N,C,M,torch
        self.s=chapter; self.stop=stop; self.quarantine=quarantine
        validate_deadline(deadline)
        self.deadline=deadline; self.seal=object(); self.baseline=None
        if type(chapter.L.native) is not N.Native: raise Reject('native class mismatch')
    def tick(self):
        if self.stop() or time.monotonic()>=self.deadline:
            raise Reject('stopped or deadline')
    def runtime_guard(self):
        L=self.s.L
        # Native.fast is the expected resident callable set; actual runtime
        # source/policy/template/thread changes must not pass a frozen dict.
        L.native.clean(); L.native.check(L.native.fast)
        if self.N.runtime(L)!=L.native.policy: raise Reject('native runtime drift')
    def current(self):
        s=self.s; D=s.D; L=s.L
        self.runtime_guard()
        if D.out or s.R.get('guard_pending') or not D.guarded:
            raise Reject('unresolved collateral or absent roster')
        ids=tuple(sorted(D.guarded))
        rows=tuple(deepcopy(D.rows[i]) for i in ids)
        if len({r['q'] for r in rows})!=len(rows) or any(r.get('guard_invalid') or r.get('week_target') for r in rows):
            raise Reject('invalid guard roster')
        marked=getattr(L,'_duet_long',{})
        if any(r.get('long') and marked.get(r['q'])!=int(r['long']) for r in rows):
            raise Reject('long prompt not already frozen')
        if any(not r.get('long') and r['q'] in marked for r in rows):
            raise Reject('short/long prompt conflict')
        # Private state only. Do not read or persist other records.
        state=digest([ids,rows,L.native.policy,sorted(L.stops),marked,
                      dict(D.guard_receipts),s.R.get('guard_pending')])
        return str(D.guard_session),D.guard_revision,ids,rows,state
    def fingerprint(self):
        L=self.s.L
        return digest([self.N.weights(L),
                       {k:self.N.hash_tensor(v) for k,v in L.model.named_buffers()}])
    def native_batch(self, rows):
        L=self.s.L
        # Native.ask enforces natural stop and hook/callable gates, restores RNG.
        # Requiring identical prior long markers above prevents mark mutation.
        return tuple(L.native.ask([self.N.guard_input(r) for r in rows],self.tick))
    def valid(self,row,p):
        L=self.s.L
        item=self.N.guard_input(row)
        limit=min(item['guard_limit'],L.native.policy['limit']-len(L.encode(row['q'])))
        return (p.get('stop') is True and p.get('stop_id') in L.stops
                and p.get('ids')==L.encode(row['q']) and p.get('maxnew')==limit
                and len(p.get('tokens',()))<limit and bool(p.get('tokens'))
                and L.tok.decode(p['tokens'])==p.get('text')
                and bool(p['text'].strip()) and row.get('guard_rejected')!=p['tokens'])
    def accepted(self,row,p,readers):
        if not self.valid(row,p) or not self.N.final_guard(row,p): return False
        if row.get('guard_review'):
            return any(row['guard_policy']==policy for _,_,policy in readers)
        return True
    def capture_existing_audit(self, *, approved_target_ids, enabled=False, max_rows=8):
        """Called in place of an ALREADY SCHEDULED complete natural guard audit
        only; never invoked automatically by evaluate. Target rows must already
        be native-approved, inside guarded. NO silent provider calls or edits."""
        self.baseline=None
        if enabled is not True: return None
        self.tick()
        a=self.current(); session,rev,ids,rows,state=a
        if not (approved_target_ids and set(approved_target_ids)<=set(ids) and 1<=len(ids)<=max_rows<=16):
            return None
        f=self.fingerprint()
        self.tick()
        try:
            packets=self.native_batch(rows)
            self.tick()
            readers=list(self.C.guard_readers(self.s))
            if len(packets)!=len(rows): fail_closed(self,'baseline packet count mismatch')
            if not all(self.accepted(row,p,readers) for row,p in zip(rows,packets)):
                return None
        finally:
            require_integrity(self,a,f,reason='baseline audit state drift')
        # Deepcopy so callers cannot alias current guard rows/packet objects.
        self.baseline=Baseline(self.seal,session,rev,ids,state,f,json.dumps(packets,sort_keys=True,separators=(',',':')).encode())
        return self.baseline
    def _storage(self, block):
        w=self.s.L.dp(block).weight; T=self.torch
        if (self.s.L.store_dtype!=T.bfloat16 or w.device.type!='cpu'
            or w.dtype not in (T.bfloat16,T.float32) or not w.is_contiguous() or w.ndim!=2):
            raise Reject('requires contiguous CPU BF16 or canonical BF16-expanded FP32')
        return w,T
    def read_bits(self, block):
        w,T=self._storage(block)
        raw=w.detach().view(T.uint8).numpy().tobytes()
        kind='bf16' if w.dtype==T.bfloat16 else 'fp32'
        bits=canonical_bits(raw,kind)
        if kind=='fp32':
            # Host's actual conversion must agree byte-for-byte, including -0.
            rounded=w.detach().to(T.bfloat16).float().contiguous().view(T.uint8).numpy().tobytes()
            if rounded!=raw: raise Reject('host BF16 roundtrip not byte-exact')
        return bits
    def write_bits(self, block, data):
        w,T=self._storage(block)
        if len(data)!=len(self.read_bits(block)): raise Reject('size mismatch')
        kind='bf16' if w.dtype==T.bfloat16 else 'fp32'
        expected=expanded_bytes(data,kind)
        # bytearray owns backing storage; clone removes alias. The conversion
        # is exactly representable and raw-byte verified, not an approximate fit.
        src=T.frombuffer(bytearray(data),dtype=T.uint8).clone().view(T.bfloat16).reshape(w.shape)
        if kind=='fp32': src=src.float()
        if src.contiguous().view(T.uint8).numpy().tobytes()!=expected:
            raise Reject('host expansion not byte-exact')
        with T.no_grad(): w.copy_(src)
        if w.detach().view(T.uint8).numpy().tobytes()!=expected or self.read_bits(block)!=data:
            raise Reject('BF16 write not byte-exact')
    def review_changed(self, rows, packets, binding, max_calls):
        """Pure read-only mirror of pinned Chapter.guard_check decisions.
        Calls only guard_batch/guard_readers, never guard_check/pending_guard,
        changes no rows/receipts/ledger. Real role usage cannot be undone."""
        readers=list(self.C.guard_readers(self.s)); decision={}; unknown={}
        for i,(row,p) in enumerate(zip(rows,packets,strict=True)):
            if not self.valid(row,p): return None
            if self.M.week_guard(row):
                r=self.M.week_result(p)
                if r=='fail': return None
                if r=='pass':
                    decision[i]=dict(kind='weekday',signature=self.N.guard_signature(row,p))
                    continue
                if r!='review': return None
            if self.accepted(row,p,readers):
                decision[i]=dict(kind='existing',signature=self.N.guard_signature(row,p))
                continue
            unknown[i]=self.s.entry(dict(row,text=p['text']))
        calls=0
        for agent,who,policy in readers:
            self.tick()
            todo=[i for i in unknown if i not in decision]
            if not todo: break
            if calls>=max_calls: break
            if not agent.available or agent.counter.used>=agent.counter.limit: continue
            keys={i:digest([binding,policy,unknown[i],self.N.guard_signature(rows[i],packets[i]),rows[i]['tokens']]) for i in todo}
            if len(set(keys.values()))!=len(keys): return None
            before=agent.counter.used
            # full digest ref; original guard_batch validates exact refs & duplicates.
            calls+=1
            res=self.C.guard_batch(agent,[dict(deepcopy(unknown[i]),ref=keys[i]) for i in todo])
            self.tick()
            if agent.counter.used-before != 1: return None
            if any(res.get(keys[i])=='fail' for i in todo): return None
            for i in todo:
                if res.get(keys[i])=='pass':
                    decision[i]=dict(kind='review',ref=keys[i],reader=who,policy=policy,signature=self.N.guard_signature(rows[i],packets[i]))
            # Missing/malformed/pending only goes to a second configured distinct
            # reviewer if explicit max_calls allows it. Default 1.
        return tuple(decision[i] for i in range(len(rows))) if len(decision)==len(rows) else None

def fail_closed(ops, reason, cause=None):
    # Always emit the non-Exception sentinel, even if the host quarantine
    # callback itself fails. Caller must treat it as no checkpoint/resume.
    try:
        ops.quarantine()
    finally:
        raise Quarantine(reason) from cause

def require_integrity(ops, state, weights, *, block=None, good=None, reason):
    try:
        if (ops.current()!=state or ops.fingerprint()!=weights
            or block is not None and ops.read_bits(block)!=good):
            raise Reject(reason)
    except BaseException as e:
        fail_closed(ops,reason,e)

def validate_deadline(deadline, clock=time.monotonic):
    if type(deadline) not in (int,float) or not math.isfinite(deadline):
        raise Reject('explicit finite monotonic deadline required')
    remaining=deadline-clock()
    if not (0<remaining<=120):
        raise Reject('deadline past or over hard cap')

def _words(raw):
    if sys.byteorder!='little' or type(raw) is not bytes or not raw or len(raw)%2:
        raise Reject('unsupported byte order or malformed tensor storage')
    result=array('H'); result.frombytes(raw)
    if result.itemsize!=2: raise Reject('unsupported native word size')
    return result

def _finite(words):
    if any((v&0x7f80)==0x7f80 for v in words):
        raise Reject('nonfinite BF16 storage')

def canonical_bits(raw,kind):
    """Exact BF16 raw-bit extraction, no floating conversion, signed zero kept."""
    w=_words(raw)
    if kind=='bf16': _finite(w); return raw
    if kind!='fp32' or len(raw)%4: raise Reject('unsupported storage')
    if any(w[::2]): raise Reject('noncanonical FP32 (discarded low bits)')
    high=w[1::2]; _finite(high)
    return high.tobytes()

def expanded_bytes(bits,kind):
    """Inverse exact expansion, preserving all sign and subnormal bits."""
    high=_words(bits); _finite(high)
    if kind=='bf16': return bits
    if kind!='fp32': raise Reject('unsupported storage')
    full=array('H',[0])*(2*len(high)); full[1::2]=high
    return full.tobytes()

def support(base,good):
    if type(base) is not bytes or type(good) is not bytes or not base or len(base)!=len(good) or len(base)%2:
        raise Reject('invalid byte tensor')
    return tuple(i//2 for i in range(0,len(base),2) if base[i:i+2]!=good[i:i+2])

def evaluate(ops, *, baseline, block, base, good, groups, cut, enabled=False,
             max_reviews=2, max_calls=1):
    """Read-only host candidate adapter. A real commit adapter is NOT present.
    No durable changes. Full immutable binding restored before reviewer calls.
    Always leaves W_good (unless restoration fails -> quarantine)."""
    t=time.monotonic()
    def ret(state,b=0,a=0,f='',approvals=()):
        return Proposal(state,b,a,time.monotonic()-t,f,approvals)
    if enabled is not True or cut not in ('skipped','stalled'): return ret('disabled_or_ineligible')
    if not baseline or baseline is not ops.baseline or baseline.seal is not ops.seal:
        return ret('no_bound_existing_audit')
    # One evaluation per receipt, including all skipped or failed attempts.
    ops.baseline=None
    if not (0<=max_reviews<=4 and 0<=max_calls<=2): return ret('invalid_budget')
    try:
        a=ops.current(); session,rev,ids,rows,state=a
        if (session,rev,ids,state)!=(baseline.session,baseline.revision,baseline.roster,baseline.state) or ops.fingerprint()!=baseline.weights:
            return ret('stale')
        if ops.read_bits(block)!=good: return ret('winner_mismatch')
        ix=support(base,good); before=len(ix)
        flat=tuple(i for g in groups for i in g)
        if (not groups or any(not g for g in groups) or len(set(flat))!=len(flat)
                or any(type(i) is not int for i in flat) or set(flat)!=set(ix)):
            return ret('grouping_missing',before,before)
        g=groups[0]
        if len(g)>=before: return ret('nonreducing',before,before)
        trial=bytearray(good)
        for i in g: trial[2*i:2*i+2]=base[2*i:2*i+2]
        trial=bytes(trial); after=len(support(base,trial))
        ops.tick()
    except Reject: return ret('ineligible')
    packets=None; candidate=''; scratch_drift=None
    try:
        ops.write_bits(block,trial)
        if ops.read_bits(block)!=trial: raise Reject('candidate write mismatch')
        candidate=ops.fingerprint()
        if candidate==baseline.weights: raise Reject('candidate fingerprint unchanged')
        packets=ops.native_batch(rows)
        try:
            if ops.current()!=a or ops.fingerprint()!=candidate or ops.read_bits(block)!=trial:
                raise Reject('scratch state drift')
        except BaseException as e:
            scratch_drift=e
            raise
        if (len(packets)!=len(rows) or not all(ops.valid(r,p) for r,p in zip(rows,packets))
                or any(p['ids']!=q['ids'] or p['maxnew']!=q['maxnew'] for p,q in zip(baseline.packets,packets))):
            raise Reject('native packet invalid')
    except Exception:
        packets=None
    finally:
        try:
            ops.write_bits(block,good)
        except BaseException as e:
            fail_closed(ops,'failed restore; forbid checkpoint/resume/publish',e)
        require_integrity(ops,a,baseline.weights,block=block,good=good,reason='restore drift')
        if scratch_drift is not None:
            fail_closed(ops,'scratch state drift',scratch_drift)
    if packets is None: return ret('rejected_native',before,before)
    try:
        ops.tick()
        changed=[i for i,(p,q) in enumerate(zip(baseline.packets,packets))
                 if any(p[k]!=q[k] for k in ('ids','maxnew','text','tokens','stop','stop_id'))]
        if len(changed)>max_reviews: return ret('review_budget',before,before)
        approvals=tuple(dict(kind='exact',row=ids[i],signature=ops.N.guard_signature(rows[i],packets[i])) for i in range(len(rows)) if i not in changed)
        if changed:
            proof=ops.review_changed(tuple(rows[i] for i in changed),tuple(packets[i] for i in changed),
                          [session,rev,candidate,state,ids,tuple(ids[i] for i in changed)], max_calls)
            if not proof: return ret('review_failed_or_pending',before,before)
            approvals+=tuple(dict(p,row=ids[i]) for i,p in zip(changed,proof,strict=True))
        ops.tick()
        return ret('approved_candidate_NOT_installed',before,after,candidate,approvals)
    except Exception:
        return ret('review_failed_or_pending',before,before)
    finally:
        require_integrity(ops,a,baseline.weights,block=block,good=good,reason='post-review integrity could not be proven')
