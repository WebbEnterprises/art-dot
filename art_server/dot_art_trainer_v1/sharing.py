# Modified for ART Dot R8 research preview from ART Duet V9; see UPSTREAM.md.
"""Private publication registry. Nothing reaches a viewer by string filtering."""
import hashlib, re, secrets, time
from pathlib import Path
from fastapi import HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from .. import jobs, runs as RU
from . import ENGINE
from .publication import verification
ROOT='/dot-art/v1/watch/'
PUBLIC=frozenset(ROOT+p for p in ('','view','watch.js','watch.css'))
PRIVATE='/api/dot-art/v1'
HEAD={'Cache-Control':'private, no-store, max-age=0','Pragma':'no-cache','Referrer-Policy':'no-referrer','X-Content-Type-Options':'nosniff','Content-Security-Policy':"default-src 'none'; style-src 'self'; script-src 'self'; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'"}
RID=re.compile(r'[0-9]{8}-[0-9]{6}-[a-f0-9]{4}')
# Only exact public practice pairs, published from constants, never disk text.
PAIRS=()  # No training question/answer text distributed in this preview.
def number(v):
    return v if type(v) is int and 0<=v<=10**8 else None
def projection(rid):
    if not isinstance(rid,str) or not RID.fullmatch(rid): raise HTTPException(404)
    d=Path(RU.run_dir(rid))
    def get(name):
        obj=RU.read_json(d/name,{})
        return obj if type(obj) is dict else {}
    if get('run.json').get('engine')!=ENGINE:raise HTTPException(404)
    st,board,stream=get('status.json'),get('live.json'),get('stream.json')
    state=st.get('state')
    if state not in ('queued','running','done','paused','stopped','failed'): state='unavailable'
    beat=stream.get('beat')
    fresh=type(beat) in (int,float) and 0<=time.time()-beat<=20
    mode=('live' if fresh else 'stale') if state=='running' else 'snapshot'
    rows=board.get('rows');rows=[r for r in rows if type(r) is dict and r.get('kind')=='lesson'] if type(rows) is list else []
    counts={k:sum(r.get('state')==k for r in rows) for k in ('right','fixed','fixing','missed')}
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
    cells=[r['state'] if r.get('state') in counts else 'waiting' for r in rows] if len(rows)<=180 else []
    stamp=int(beat) if type(beat) in (int,float) and 0<beat<=time.time() else None
    if get('run.json').get('fixture') is True:mode='fixture'
    return dict(mode=mode,state=state,verification=verification(d),lessons=len(rows),counts=counts,cells=cells,stage=stage,chapter=chapter,
                practice=PAIRS[pair] if pair is not None and stage!=6 else None,stamp=stamp,held=old,exam=exam,events=timeline)
def register(router,own,same_site,ready):
    ui=Path(__file__).parent/'ui'
    registry=RU.root('dot-art-v1-publications.json')
    def page():return FileResponse(ui/'watch.html',headers=HEAD)
    def js():return FileResponse(ui/'watch.js',headers=HEAD)
    def css():return FileResponse(ui/'watch.css',headers=HEAD)
    for leaf,fn in [('',page),('watch.js',js),('watch.css',css)]:
        router.add_api_route(ROOT+leaf,fn,methods=['GET'],include_in_schema=False)
    def shares():return RU.read_json(registry,{}) or {}
    @router.get(ROOT+'view',include_in_schema=False)
    def view(req:Request):
        key=req.headers.get('x-dot-watch','')
        if re.fullmatch('[A-Za-z0-9_-]{43}',key):
            lookup=hashlib.sha256(key.encode()).hexdigest()
            with jobs.transition():
                rid=shares().get(lookup)
                if rid:
                    try:return JSONResponse(projection(rid),headers=HEAD)
                    except HTTPException:pass
        return JSONResponse({'available':False},status_code=404,headers=HEAD)
    @router.get(PRIVATE+'/owner/{rid}')
    def preview(rid:str):
        own(rid)
        cfg=RU.read_json(str(Path(RU.run_dir(rid))/"settings.json"),{}) or {}
        return JSONResponse(dict(preview=projection(rid),published=rid in shares().values(),answer=dict(active=cfg.get("answers","short"),switchable=False)),headers=HEAD)
    @router.post(PRIVATE+'/owner/{rid}/{action}')
    async def edit(rid:str,action:str,req:Request):
        same_site(req);run=own(rid)
        if not RID.fullmatch(rid):raise HTTPException(404)
        if action=='mode':raise HTTPException(409,'Answer mode is fixed for this run.')
        if action not in ('publish','revoke'):raise HTTPException(404)
        if action=='publish' and await req.json()!={'confirm_public_practice':True}:raise HTTPException(400)
        with jobs.transition():
            registry_now={k:v for k,v in shares().items() if v!=rid}
            token=None
            if action=='publish':
                projection(rid);token=secrets.token_urlsafe(32)
                registry_now[hashlib.sha256(token.encode()).hexdigest()]=rid
            RU.write_json(registry,registry_now)
        return JSONResponse(dict(published=bool(token),token=token),headers=HEAD)
