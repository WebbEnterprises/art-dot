# Modified ART Dot V2 R3.2 source derivative from ART Duet V9; see UPSTREAM.md. Apache-2.0.
"""Singleton native generation with no Voice, guard-bank predictions or teaching hooks."""
import contextlib,sys,hashlib,time,os
from pathlib import Path
import torch,transformers,numpy,tokenizers,safetensors
from safetensors.torch import load_file
from ..engine.learner import Learner
from ..engine import artcore
from .. import export,runs as RU
from . import method as M
from .longer import mark
from .integrity import source_stamp
from .publication import atomic,files,read,prepare,consume,require,sha
from ..engine.loop import Stop

def runtime(L):
    here=Path(__file__).resolve()
    return dict(identity=source_stamp(here.parents[2],[Learner,Learner._gen,Learner.file_key,M.Fast,M._no_waste,M.tiny_edit,artcore.load_state,export.full_model]),
        code={p.name:sha(p) for p in here.parent.glob('*.py')},decoder=sha(Path(sys.modules[type(L.layers[0]).__module__].__file__)),
        dtype=str(L.head_w.dtype),stored=str(L.store_dtype),threads=torch.get_num_threads(),interop=torch.get_num_interop_threads(),
        stops=sorted(L.stops),suffix=L.suffix,system=L.system,template=L.tok.chat_template,seed=9218,
        limit=getattr(getattr(L.model.config,'text_config',L.model.config),'max_position_embeddings'))

def hash_tensor(t):
    return hashlib.sha256(memoryview(t.detach().contiguous().view(torch.uint8).numpy())).hexdigest()
def weights(L):
    return dict(parameters={k:hash_tensor(v) for k,v in L.model.named_parameters()},
                down=[hash_tensor(L.dp(i).weight.to(L.store_dtype)) for i in range(L.nb)])

def exact(r,item):
    # Complete-string matching only. No substring acceptance or extra clauses.
    norm=lambda x:x.strip().casefold().removesuffix('.')
    return bool(r['stop'] and norm(r['text']) and norm(r['text']) in {norm(t) for t in item['forms']})

class Trace(set):
    def __contains__(self,t):
        self.seen.append(t)
        return super().__contains__(t)

class Difference:
    """Observe an existing singleton projection. No hooks, extra head calls, or altered logits."""
    def __init__(self, learner, item, ids):
        self.owner = learner
        self.proposal = bool(item.get("week_target"))
        self.ref = tuple(item.get("week_target") or item.get("tokens") or ())
        self.index = 0
        self.valid = bool(self.ref) and item.get("ids") == ids
        self.sample = None

    def __getattr__(self, key):
        return getattr(self.owner, key)

    def logits_of(self, hidden):
        logits = self.owner.logits_of(hidden)
        j = self.index
        self.index += 1
        if self.valid and self.sample is None and j < len(self.ref):
            # The preceding winners have all matched. No forced continuation.
            target = self.ref[j]
            if (logits.ndim != 2 or logits.shape[0] != 1 or type(target) is not int
                    or not 0 <= target < logits.shape[1] or logits.shape[1]<2):
                self.valid = False
            elif int(logits[0].argmax()) != target:
                self.sample = self.measure(logits[0], target, j)
                self.valid = self.sample is not None
        return logits

    @staticmethod
    def measure(z, target, j):
        if not torch.isfinite(z).all(): return None
        winner = int(z.argmax())
        rank = 1 + int((z > z[target]).sum()) + int((z[:target] == z[target]).sum())
        other = z.clone()
        other[target] = -torch.inf
        rival = int(other.argmax())
        return dict(index=j, target=target, winner=winner, rival=rival, rank=rank,
                    gap=float(z[target])-float(z[rival]))

    def evidence(self, packet, stop_id):
        e = self.sample
        if not self.valid or not e or packet.get("stop") is not True: return None
        path = tuple(packet["tokens"]) + (stop_id,)
        j = e["index"]
        if (len(path) != self.index or j >= len(path) or path[:j] != self.ref[:j]
                or path[j] != e["winner"] or e["winner"] == e["target"]): return None
        return dict(e, proposal=self.proposal, eos=(j==len(path)-1))


class Native:
    def __init__(self,L):
        self.L=L;mod=sys.modules[type(L.layers[0]).__module__]
        self.attrs=[(m,k) for m in L.dec.modules() for k in ('forward','chunk_gated_delta_rule') if hasattr(m,k)]
        if hasattr(mod,'torch_chunk_gated_delta_rule'):self.attrs.append((mod,'torch_chunk_gated_delta_rule'))
        self.absent=object();self.original=self.capture();self.fast=self.original;self.busy=False
        self.policy=runtime(L);self.base=weights(L);self.stock=files(Path(L.folder))
        self.clean()

    def capture(self):return [(vars(m).get(k,self.absent),getattr(m,k)) for m,k in self.attrs]
    def check(self,want):
        require(all(a is b and f==g for (a,f),(b,g) in zip(self.capture(),want)),'decoder callable drift')
    def restore(self,want):
        for (m,k),(value,_) in zip(self.attrs,want):
            if value is self.absent:
                if k in vars(m):delattr(m,k)
            elif vars(m).get(k,self.absent) is not value:setattr(m,k,value)
        self.check(want)
    def clean(self):
        require(not any(m.training or m._forward_hooks or m._forward_pre_hooks or m._backward_hooks for m in self.L.model.modules()),'teaching hook active')
        require(not any(getattr(torch.nn.modules.module,k) for k in ('_global_forward_hooks','_global_forward_pre_hooks','_global_backward_hooks')))
    @contextlib.contextmanager
    def active(self):
        require(not self.busy);self.clean();self.check(self.fast);self.busy=True
        try:
            self.restore(self.original)
            with torch.random.fork_rng(devices=[]):
                torch.manual_seed(9218);yield
        finally:
            self.restore(self.fast);self.busy=False;self.clean()
    def ask(self,rows,tick,*,observations=None):
        L=self.L;mark(L,rows);out=[]
        with self.active():
            for item in rows:
                tick();self.clean();self.check(self.original)
                ids=L.encode(item['q']);limit=self.policy['limit']-len(ids);require(limit>0)
                if "guard_limit" in item:
                    limit=min(limit,item["guard_limit"])
                old=L.stops;trace=Trace(old);trace.seen=[];L.stops=trace
                try:
                    observer = Difference(L,item,ids) if observations is not None else None
                    r=Learner._gen(observer if observer is not None else L,[ids],limit,on_token=lambda _:tick())[0]
                finally:L.stops=old
                require(r['stop'] is True and trace.seen[-1] in old and trace.seen[:-1]==r['tokens'] and L.tok.decode(r['tokens'])==r['text'],'incomplete native answer')
                self.check(self.original)
                if observer is not None:
                    observations.append(observer.evidence(r, trace.seen[-1]))
                out.append(dict(r,stop_id=trace.seen[-1],ids=ids,maxnew=limit))
        return out

def decisions(packets):
    from .publication import digest
    return digest([{k:r[k] for k in ('ids','maxnew','text','tokens','stop','stop_id')} for r in packets])

def exam(s,rows,n):
    s.say('checking the current weights without help');s.book=[];s.R['reason']=None
    result=[]
    for i,item in enumerate(rows):
        if i<n:s.B.sat(i+1,n)
        source = guard_input(item) if i>=n and hasattr(s.D,"guard_session") else item
        packet=s.L.native.ask([source],s.D.tick)[0]
        result.append(dict(item,**dict(packet,**M.score(packet,item))))
    return result,[]

def guard_input(item):
    """Stable per-guard budget. Hitting it never supplies a stop or a verdict."""
    limit = item.get("guard_limit")
    if type(limit) is not int or limit <= 0:
        limit = max(64, 2*len(item["tokens"])+16, int(item.get("long") or 0)+32)
    return dict(item, guard_limit=limit)


def guard_signature(item, packet):
    from .publication import digest
    return digest(["whole-guard-v4",item["q"],item["cid"],item["forms"],item.get("rivals"),
                   item["term"],item.get("meaning"),item.get("long"),decisions([packet])])


def approval_binding(item):
    from .publication import digest
    return digest(["approved-native-v4", item["guard_signature"],item["guard_policy"],
                   item["guard_review"],item["guard_reader"],item["text"],item["tokens"]])


def reviewed(item,r):
    return (not item.get("guard_invalid") and item.get("tokens")==r["tokens"]
            and item.get("text")==r["text"] and item.get("guard_signature")==guard_signature(item,r)
            and all(item.get(k) for k in ("guard_policy","guard_review","guard_reader"))
            and item.get("guard_binding")==approval_binding(item))


def final_guard(item,r):
    if item.get("guard_invalid") or item.get("week_target"): return False
    if M.week_guard(item):
        state = M.week_result(r)
        if state != "review": return state == "pass"
        return reviewed(item,r)
    if item.get("guard_review"): return reviewed(item,r)
    return (item["tokens"]==r["tokens"] and
            ("guard_signature" not in item or item["guard_signature"]==guard_signature(item,r)))


def audit(d,a,L,chapters,D,tick,log,strict=False):
    n=L.native;latest=read(d/'latest.json');state=d/latest['state'];guard=read(state/'protected.json')
    require(not D.out and not guard['out'],'retention pending')
    roster=[dict(x,source='guard') for x in guard['rows']]
    if not strict: roster=[guard_input(x) for x in roster]
    for i,ch in enumerate(chapters,1):
        rec=read(d/f'ch{i:02d}/record.json');by={c['id']:c for c in ch['concepts']}
        def add(c,q,source):
            roster.append(dict(q=q,forms=c['forms'],cid=c['id'],term=c['term'],rivals=c['rivals'],source=source,long=D.native_long))
        for c in by.values():
            for q in [q for group in c['lessons']+c['teach'] for q in group]+c['practice']:add(c,q,'original')
        e=rec['exams'][-1]
        for cid,q in zip(e['cids'],e['qs']):add(by[cid],q,'exam')
    require(runtime(L)==n.policy and n.stock==files(Path(L.folder)))
    before=weights(L)
    for k,v in before['parameters'].items():
        if n.base['parameters'][k]!=v:require(k in {L.down_key_suffix(i)+'.weight' for i in range(L.nb)},'unexpected parameter change')
    changed=0
    for i in range(L.nb):
        path=state/f'down{i:03d}.safetensors';orig=D.base[i]
        require(hash_tensor(orig)==n.base['down'][i])
        w=load_file(str(path))['w'] if path.exists() else orig
        require(w.dtype==L.store_dtype and torch.equal(w.float(),L.dp(i).weight) and hash_tensor(w)==before['down'][i])
        changed+=int((w!=orig).sum())
    if strict:
        from .publication import digest
        panel=read(d/'work/frozen.json')
        require(list(zip(e['cids'],e['qs']))==[(cid,panel[cid][i]) for i in range(6) for cid in panel])
        require(digest(chapters[0])==os.environ['DOT_PRACTICE_DIGEST'])
        require(changed>0 and sha(d/'work/frozen.json')==os.environ['DOT_PANEL_SHA'])
        require(len(e['qs'])==12 and len([x for x in roster if x['source']=='original'])==16)
        require(len([x for x in guard['rows'] if x['cid']=='fixed'])>=2)
        require({x['q'] for x in roster}<={x['q'] for x in guard['rows']})
        require(read(d/'stock-check.json')['misses'])
    require(changed==read(d/f"ch{latest['chapter']:02d}/record.json")['changed_weights'])
    packets=n.ask(roster,tick)
    require(len(packets)==len(roster))
    final_exam=[r for item,r in zip(roster,packets) if item['source']=='exam'][-len(e['qs']):]
    require(decisions(final_exam)==e['decision_sha'] and [r['text'] for r in final_exam]==e['replies'],'working and final exam drift')
    for item,r in zip(roster,packets):
        if not strict and item['source']=='guard':
            require(final_guard(item,r),'unreviewed native guard drift')
            continue
        held=any(x['q']==item['q'] and x['tokens']==r['tokens'] and bool(x.get('long'))==bool(item.get('long')) and x['forms']==item['forms'] for x in guard['rows'])
        require((not item.get('long') and exact(r,item)) or (held and not strict),'native retention or original answer requires review')
    require(weights(L)==before and runtime(L)==n.policy)
    tick();export.full_model(L,str(state),str(a/'model'),log)
    (a/'model/protected.json').unlink(missing_ok=True)
    atomic(a/'model/protected.json',guard)
    prepare(d,a,dict(roster=roster,packets=packets,stock=n.stock,runtime=n.policy,weights=before,changed=changed,strict=strict))

def cold(d,a):
    consume(d,a);hot=read(a/'hot.json');policy=hot['runtime']
    def tick():
        for k in ('stop','pause'):
            if (d/k).exists():raise Stop(k)
    tick();L=Learner(str(a/'model'),nthreads=policy['threads']);n=Native(L)
    require(n.policy==policy and n.base==hot['weights'],'cold byte or policy mismatch')
    require(n.ask(hot['roster'],tick)==hot['packets'],'cold native decision drift')
    require(weights(L)==hot['weights'] and runtime(L)==policy,'post-decode drift')
    require(files(Path(read(d/'run.json')['model']))==hot['stock'],'source changed')
    tick();atomic(a/'cold.json',dict(nonce=a.name,consumed=sha(a/'consumed.json'),hot=sha(a/'hot.json'),match=True))
