# Modified ART Dot V2 R3.2 source derivative from ART Duet V9; see UPSTREAM.md. Apache-2.0.
"""Private publication registry. Nothing reaches a viewer by string filtering."""
import hashlib, re, secrets, time
from pathlib import Path
from fastapi import HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from .. import jobs, runs as RU
from . import ENGINE
from .publication import verification
ROOT='/dot-art/v2/watch/'
PUBLIC=frozenset(ROOT+p for p in ('','view','watch.js','watch.css'))
PRIVATE='/api/dot-art/v2'
HEAD={'Cache-Control':'private, no-store, max-age=0','Pragma':'no-cache','Referrer-Policy':'no-referrer','X-Content-Type-Options':'nosniff','Content-Security-Policy':"default-src 'none'; style-src 'self'; script-src 'self'; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'"}
RID=re.compile(r'[0-9]{8}-[0-9]{6}-[a-f0-9]{4}')
# Only exact public practice pairs, published from constants, never disk text.
PAIRS=()  # No training question/answer text distributed in this preview.
def number(v):
    return v if type(v) is int and 0<=v<=10**8 else None
# Only typed, measured producer fields. No inferred density or copied prose.
_STATES=('waiting','asked','open','aside','right','fixed','fixing','missed')
_PHASES={'map':'mapping','block':'testing','size':'sizing','adjust':'adjusting'}
def _dict(v):return v if type(v) is dict else {}
def _list(v):return v if type(v) is list else []
def _enum(v,allowed):return v if type(v) is str and v in allowed else None
def _positive(v,limit=10**8):return v if type(v) is int and 1<=v<=limit else None
def _block(v,n):return v if n is not None and type(v) is int and 0<=v<n else None
def _blocks(xs,n):
    return sorted({x for x in (_block(v,n) for v in _list(xs)[:256]) if x is not None})
def telemetry(board,stream,metrics,stage,live):
    """Same R8 snapshots, bounded structural fields only; unknown stays null/empty."""
    n=_positive(_dict(metrics.get('model')).get('blocks'),256)
    work=_dict(stream.get('work')) if live and stage in (4,5) else {}
    step=_enum(work.get('step'),_PHASES)
    wn=_positive(work.get('blocks' if step=='map' else 'row'),256) if step in ('map','size','adjust') else None
    if n is None:n=wn
    if wn is not None and n!=wn:
        work={};step=None
    phase=_PHASES.get(step)
    active=[];tested={};supported={};selected=None;size=None
    def trial(v,with_size):
        if type(v) is not list or len(v)!=(3 if with_size else 2):return
        b=_block(v[0],n)
        if b is None or type(v[1]) is not bool:return
        c=_positive(v[2]) if with_size else None
        # Missing size is unknown, not zero; a support result isn't a retained edit.
        tested[b]=v[1]
        if with_size and v[1]:supported[b]=c
        elif with_size:supported.pop(b,None)
    if step=='map':
        active=_blocks(work.get('now'),n);size=_positive(work.get('size'))
        for v in _list(work.get('tried'))[:256]:trial(v,True)
    elif step=='block':
        b=_block(work.get('now'),n)
        if b is not None:active=[b]
        selected=_block(work.get('pick'),n) # provisional selected candidate, not a retained edit
        for v in _list(work.get('tried'))[:256]:trial(v,False)
    elif step in ('size','adjust'):
        b=_block(work.get('block'),n)
        if b is not None:active=[b]
        size=_positive(work.get('now'))
        # Desk.can is a measured map candidate list; not a weight-change ledger.
        for v in _list(work.get('can'))[:256]:
            if type(v) is list and len(v)==2:
                k=_block(v[0],n);c=_positive(v[1])
                if k is not None and c is not None:supported[k]=c
    done=_list(board.get('done'));last=None
    if done and type(done[-1]) is dict:
        r=done[-1];b=_block(r.get('block'),n);bs=[b] if b is not None else _blocks(r.get('block'),n)
        # board.done comes from Board.saved: saved repair support, NOT net W.
        if bs:
            last=dict(block=b,blocks=bs,coordinates=number(r.get('weights')),seconds=_positive(r.get('seconds')),partial=r.get('part') is True)
    # The event clock is actual recorded activity. Do not extrapolate while stale/paused.
    seen=[number(_dict(e).get('at')) for e in _list(board.get('events'))[-120:]]
    seen=[v for v in seen if v is not None]
    elapsed=max(seen) if seen else None
    sit=_dict(board.get('sit'));current=_positive(sit.get('on'));total=_positive(sit.get('of'))
    exam=dict(current=current,total=total) if live and stage==6 and current is not None and total is not None and current<=total else None
    return dict(geometry=dict(blocks=n,phase=phase,active=active,
                              supported=[dict(block=b,coordinates=c) for b,c in sorted(supported.items())],
                              tested=[dict(block=b,passed=v) for b,v in sorted(tested.items())],
                              selected=selected,candidate_coordinates=size,
                              net_checkpoint_coordinates=number(board.get('weights')),last_saved=last),
                elapsed_seconds=elapsed,exam_progress=exam)

# Current Board rows are mutable and reworded/reordered. Numeric IDs only identify
# rows in the current projected snapshot. Never hash or publish questions.
_NODE_KINDS=('lesson','new','old')
_HIST={'right':'accepted','missed':'missed','fixing':'fixing','saved':'saved',
       'open':'ungraded','aside':'aside','clearer':'reworded','trim':'trimmed'}
_VERIFICATION=('working_only','pending','cold_failed','verified','unavailable')
_MAX_ROWS=4096
_MAX_NODES=360

def _private_label(v,limit=1024):
    # Local matching only, never exported. Reject malformed/overlong keys.
    return v if type(v) is str and 0<len(v)<=limit else None

def node_map(rows,board):
    """Same recorded idea label, typed row history and explicitly recorded collateral.
    Scope is a single snapshot, never a persistent model/neuron identity."""
    eligible=[r for r in rows if type(r) is dict and _enum(r.get('kind'),_NODE_KINDS)]
    complete=len(eligible)<=_MAX_NODES
    groups={};items=[];links={}
    for r in eligible[:_MAX_NODES]:
        i=len(items);idea=_private_label(r.get('idea'),256)
        g=groups.setdefault(idea,len(groups)) if idea else None
        kind=r['kind'];q=_private_label(r.get('q'))
        if q:links.setdefault((kind,q),[]).append(i)
        state=_enum(r.get('state'),_STATES) or 'unknown'
        h=[];story=_list(r.get('story'))
        for v in story[-12:]:
            if type(v) is not dict:continue
            event=_enum(v.get('kind'),_HIST)
            if event:h.append(dict(kind=_HIST[event],at=number(v.get('at'))))
        # Only documented acceptance or saved status, followed by a recorded miss.
        # "knew" is Board.heard's immutable initial grade boolean, not a guessed history.
        accepted=r.get('knew') is True; lost=False
        for event in h:
            if event['kind'] in ('accepted','saved'):accepted=True;lost=False
            elif event['kind']=='missed' and accepted:lost=True
        displaced=lost and state in ('missed','fixing','open','aside')
        items.append(dict(id=i,kind=kind,group=g,state=state,displaced=displaced,history=h,
                          history_at_limit=len(story)>=12))
    def unique(kind,q):
        v=links.get((kind,q),[])
        return v[0] if len(v)==1 else None
    def target(q):
        old=links.get(('old',q),[])
        if old:return old[0] if len(old)==1 else None
        rest=links.get(('lesson',q),[])+links.get(('new',q),[])
        return rest[0] if len(rest)==1 else None
    edges={}
    # Actual Board.close(... broke=lost[:12]) is recorded by the solver.
    # Do not infer causal links from co-occurring misses, grouping or text.
    repairs=_list(board.get('repairs'))
    # A duplicate source/target could exist outside the visible node cap. In a
    # truncated snapshot suppress ALL inferred matches, even apparent unique ones.
    for repair in repairs[-64:] if complete else []:
        if type(repair) is not dict or _enum(repair.get('state'),('fixed','part','not fixed')) is None:continue
        q=_private_label(repair.get('q'));kind=_enum(repair.get('kind'),_NODE_KINDS);at=number(repair.get('ended'))
        source=unique(kind,q) if q and kind and at is not None else None
        if source is None:continue
        for name in _list(repair.get('broke'))[:12]:
            name=_private_label(name);dest=target(name) if name else None
            if dest is not None and source!=dest:
                prev=edges.get((source,dest))
                if prev is None or at>prev:edges[source,dest]=at
    return dict(identity='snapshot_local',items=items,groups=len(groups),complete=complete,
                history_scope='recent_recorded',edges_scope='recorded_visible' if complete else 'suppressed_truncated_nodes',
                edges_limited=not complete or len(repairs)>=64 or len(edges)>256,
                edges=[dict(**{'from':a,'to':b},kind='recorded_collateral',at=at) for (a,b),at in sorted(edges.items())[:256]])

def projection(rid,expanded=False):
    if not isinstance(rid,str) or not RID.fullmatch(rid): raise HTTPException(404)
    d=Path(RU.run_dir(rid))
    from .durability import blocked
    if blocked(d):raise HTTPException(404)
    def get(name):
        obj=RU.read_json(d/name,{})
        return obj if type(obj) is dict else {}
    run=get('run.json')
    if run.get('engine')!=ENGINE:raise HTTPException(404)
    st,board,stream=get('status.json'),get('live.json'),get('stream.json')
    state=st.get('state')
    if state not in ('queued','running','done','paused','stopped','failed'): state='unavailable'
    beat=stream.get('beat')
    now=time.time()
    # Bound before subtraction/conversion; huge JSON ints, NaN, inf and bool are invalid.
    valid_beat=type(beat) in (int,float) and 0<beat<=now
    fresh=valid_beat and now-20<=beat
    mode=('live' if fresh else 'stale') if state=='running' else 'snapshot'
    all_rows=_list(board.get('rows'))
    if len(all_rows)>_MAX_ROWS:raise HTTPException(404) # fail closed rather than invent a truncated total
    rows=[r for r in all_rows if type(r) is dict and r.get('kind')=='lesson']
    counts={k:0 for k in ('right','fixed','fixing','missed')}
    statuses=[];status_counts={k:0 for k in (*_STATES,'unknown')}
    for row in rows:
        state_= _enum(row.get('state'),_STATES) or 'unknown'
        status_counts[state_]+=1;statuses.append(state_)
        if state_ in counts:counts[state_]+=1
    pair=None
    if stream.get('mode')=='lesson' and type(stream.get('recent')) is list:
        for item in reversed(stream['recent'][-1:]):
            if type(item) is dict and item.get('ok') is True and item.get('how')=='lesson':
                pair=next((i for i,(q,a) in enumerate(PAIRS) if item.get('q')==q and item.get('text')==a and any(r.get('q')==q and r.get('state') in ('right','fixed') for r in rows)),None)
    stage=number(board.get('stage'));chapter=number(st.get('chapter'))
    stage=stage if stage in range(7) else None
    def ratio(x):
        if type(x) is list and len(x)==2 and all(number(a)!=None for a in x) and 0<=x[0]<=x[1] and x[1]:return x
    old=ratio(board.get('old'));exam=None
    rec=get(f'ch{chapter:02d}/record.json') if chapter and chapter<=100 else {}
    exams=rec.get('exams')
    if type(exams) is list and exams and type(exams[-1]) is dict:
        e=exams[-1];exam=ratio([e.get('score'),e.get('of')])
    events=board.get('events')
    kinds=('stage','try','numbers','saved','review','notfixed')
    timeline=[(e['kind'],e['at']) for e in events[-32:] if type(e) is dict and e.get('kind') in kinds and number(e.get('at')) is not None][-4:] if type(events) is list else []
    cells=[r['state'] if _enum(r.get('state'),counts) else 'waiting' for r in rows] if len(rows)<=180 else []
    stamp=int(beat) if valid_beat else None
    if run.get('fixture') is True:mode='fixture'
    result=dict(mode=mode,state=state,verification=_enum(verification(d),_VERIFICATION) or 'unavailable',lessons=len(rows),counts=counts,cells=cells,stage=stage,chapter=chapter,
                practice=PAIRS[pair] if pair is not None and stage!=6 else None,stamp=stamp,held=old,exam=exam,events=timeline)
    if expanded is True:
        result.update(lesson_statuses=dict(counts=status_counts,cells=statuses if len(rows)<=180 else []),
                      nodes=node_map(all_rows,board),**telemetry(board,stream,get('metrics.json'),stage,mode=='live'))
    return result

def share_entry(value):
    # Legacy str values remain minimal forever. Only exact versioned rich entries enable new fields.
    if type(value) is str and RID.fullmatch(value):return value,1
    if type(value) is dict and set(value)=={'rid','consent_version'} and type(value['consent_version']) is int and value['consent_version']==2 and type(value['rid']) is str and RID.fullmatch(value['rid']):return value['rid'],2
    return None,None

def consent(body):
    if type(body) is not dict or body.get('confirm_public_practice') is not True:return None
    if set(body)=={'confirm_public_practice'}:return 1
    if set(body)=={'confirm_public_practice','confirm_public_geometry_and_history','consent_version'} and body['confirm_public_geometry_and_history'] is True and type(body['consent_version']) is int and body['consent_version']==2:return 2
    return None
def register(router,own,same_site,ready):
    ui=Path(__file__).parent/'ui'
    registry=RU.root('dot-art-v2-publications.json')
    def page():return FileResponse(ui/'watch.html',headers=HEAD)
    def js():return FileResponse(ui/'watch.js',headers=HEAD)
    def css():return FileResponse(ui/'watch.css',headers=HEAD)
    for leaf,fn in [('',page),('watch.js',js),('watch.css',css)]:
        router.add_api_route(ROOT+leaf,fn,methods=['GET'],include_in_schema=False)
    def shares():return _dict(RU.read_json(registry,{}))
    @router.get(ROOT+'view',include_in_schema=False)
    def view(req:Request):
        key=req.headers.get('x-dot-watch','')
        if not req.url.query and len(req.headers.getlist('x-dot-watch'))==1 and re.fullmatch('[A-Za-z0-9_-]{43}',key):
            lookup=hashlib.sha256(key.encode()).hexdigest()
            with jobs.transition():
                rid,version=share_entry(shares().get(lookup))
                if rid:
                    try:return JSONResponse(projection(rid,expanded=version==2),headers=HEAD)
                    except HTTPException:pass
        return JSONResponse({'available':False},status_code=404,headers=HEAD)
    @router.get(PRIVATE+'/owner/{rid}')
    def preview(rid:str):
        own(rid)
        cfg=RU.read_json(str(Path(RU.run_dir(rid))/"settings.json"),{}) or {}
        versions=[version for saved,version in map(share_entry,shares().values()) if saved==rid]
        version=max(versions,default=None)
        return JSONResponse(dict(preview=projection(rid,expanded=version==2),published=version is not None,published_consent_version=version,answer=dict(active=cfg.get("answers","short"),switchable=False)),headers=HEAD)
    @router.post(PRIVATE+'/owner/{rid}/{action}')
    async def edit(rid:str,action:str,req:Request):
        same_site(req);run=own(rid)
        if not RID.fullmatch(rid):raise HTTPException(404)
        if action=='mode':raise HTTPException(409,'Answer mode is fixed for this run.')
        if action not in ('publish','revoke'):raise HTTPException(404)
        version=None
        if action=='publish':
            try:version=consent(await req.json())
            except (ValueError,TypeError):raise HTTPException(400)
            if version is None:raise HTTPException(400)
        with jobs.transition():
            registry_now={k:v for k,v in shares().items() if share_entry(v)[0]!=rid}
            token=None
            if action=='publish':
                projection(rid,expanded=version==2);token=secrets.token_urlsafe(32)
                registry_now[hashlib.sha256(token.encode()).hexdigest()]=rid if version==1 else dict(rid=rid,consent_version=2)
            RU.write_json(registry,registry_now)
        return JSONResponse(dict(published=bool(token),token=token,published_consent_version=version),headers=HEAD)
