/* Modified ART Dot V2 R3.2 source derivative from ART Duet V9; see UPSTREAM.md. Apache-2.0. */
"use strict";
const $=id=>document.getElementById(id), token=location.hash.slice(1);
const SVG="http://www.w3.org/2000/svg";
const stageNames=["Select","Probe","Write","Ask","Teach","Repair","Exam"];
const stageNotes=["Lesson selection","Checking what is already known","Preparing teaching material","Asking lesson questions","Teaching an answer","Adjusting missed answers","Native working-model exam; only a qualifying saved model enters the cold check."];
const names={stage:"Stage change",try:"Repair attempt",numbers:"Repair measured",saved:"Checkpoint saved",review:"Review",notfixed:"Repair pending"};
const stateNames={right:"Known",fixed:"Repaired",fixing:"In repair",missed:"Missed",waiting:"Pending / other",asked:"Asked",open:"Awaiting review",aside:"Set aside",unknown:"Unknown"};
const receiptNames={pending:"Cold check pending",verified:"Cold verified",working_only:"Working only",cold_failed:"Cold check failed",unavailable:"Verification unavailable"};
const modeNames={fixture:"Fixture",live:"● Live",snapshot:"Recorded state",stale:"Signal stale"};
let generation=0, timer=null, previousCells=null, chosen="all", currentCells=[], currentNodes=[], chosenNode=null, invoker=null, active=true, controller=null;
const count=n=>Number.isInteger(n)&&n>=0&&n<=1e8;
const setText=(id,text)=>{if($(id).textContent!==text)$(id).textContent=text};
const ratio=x=>Array.isArray(x)&&x.length===2&&x.every(count)&&x[1]>0&&x[0]<=x[1]?x.join(" / "):"Not measured";
function el(name,text){const e=document.createElement(name);if(text!=null)e.textContent=text;return e}
function svg(name,attrs={}){const e=document.createElementNS(SVG,name);Object.entries(attrs).forEach(([k,v])=>e.setAttribute(k,String(v)));return e}
let zoom=1,paused=false;
function magnify(n){
 const sky=$("sky"),before=zoom;
 zoom=Math.min(4,Math.max(1,n));
 const x=(sky.scrollLeft+sky.clientWidth/2)/(sky.scrollWidth||1),y=(sky.scrollTop+sky.clientHeight/2)/(sky.scrollHeight||1);
 sky.dataset.zoom=zoom;
 $("reset").textContent=zoom*100+"%";$("in").disabled=zoom===4;$("out").disabled=zoom===1;
 sky.scrollLeft=(before===1 ? .5 : x)*sky.scrollWidth-sky.clientWidth/2;
 sky.scrollTop=(before===1 ? .5 : y)*sky.scrollHeight-sky.clientHeight/2;
}
$("in").onclick=()=>magnify(zoom+1);$("out").onclick=()=>magnify(zoom-1);$("reset").onclick=()=>magnify(1);
$("motion").onclick=()=>{paused=!paused;document.body.classList.toggle("paused",paused);$("motion").setAttribute("aria-pressed",String(paused));$("motion").textContent=paused?"Resume motion":"Pause motion"};
$("nodeDetail").onkeydown=e=>{if(e.key==="Escape")closeNode(true)};
function clearView(msg){
 magnify(1);
 $("state").dataset.mode="private";setText("state",msg);$("display").hidden=true;$("display").dataset.live="false";$("private").hidden=false;$("privateTitle").textContent="No shared lesson";$("help").textContent=msg==="Disconnected"?"The connection was lost. Waiting for a current response.":"Open a current link from the lesson owner.";
 $("rail").hidden=true;$("rail").removeAttribute("value");$("rail").removeAttribute("max");$("practice").hidden=true;$("mapEmpty").hidden=true;$("eventEmpty").hidden=true;
 for(const id of ["title","sub","percent","chapter","phase","stageNote","steps","nodes","edges","rowList","history","q","a","right","fixed","fixing","missed","held","exam","legend","selection","elapsed","examIndex","geoPhase","blocks","selected","candidate","net","lastSaved","nodeTitle","nodeMeta","nodeHistory","nodeLinks","relations"])$(id).replaceChildren();$("allnodes")?.removeAttribute("open");document.querySelector(".allnodes").open=false;$("mapTitle").textContent="Question map unavailable";previousCells=null;previousSnapshot=null;chosen="all";currentCells=[];currentNodes=[];chosenNode=null;invoker=null;$("relations").hidden=true;$("nodeDetail").hidden=true;$("geometry").hidden=true;$("geoEmpty").hidden=false;$("examProgress").hidden=true;
}
function paintSteps(stage,pending){
 const dest=$("steps");dest.replaceChildren(...stageNames.map((name,i)=>{const e=el("div",name);if(!pending&&stage===i)e.setAttribute("aria-current","step");return e}));
 $("phase").textContent=pending?"Cold verification":stageNames[stage]||"No current stage";
 $("stageNote").textContent=pending?"Teaching has ended. The saved model is being checked before release.":stageNotes[stage]||"No current stage has been reported.";
}
function highlight(){
 const selected=chosen==="all"?null:chosen;
 for(const g of $("nodes").children)g.classList.toggle("dim",!!selected&&!g.classList.contains(selected));
 for(const b of $("legend").querySelectorAll("button"))b.setAttribute("aria-pressed",String(b.dataset.status===chosen));
 const n=selected==="displaced"?currentNodes.filter(x=>x.displaced).length:selected?currentCells.filter(x=>x===selected).length:currentCells.length;
 $("selection").textContent=selected?n+" question"+(n===1?"":"s")+" · "+(selected==="displaced"?"Displaced":stateNames[selected]):currentCells.length?currentCells.length+" reported question statuses":"";
}
$("legend").addEventListener("click",e=>{const b=e.target.closest("button[data-status]");if(b){chosen=b.dataset.status;highlight()}});
function geometry(g,elapsed,exam){
 $("elapsed").textContent=count(elapsed)?"Last reported activity: "+Math.floor(elapsed/60)+":"+String(elapsed%60).padStart(2,"0"):"";
 const examOk=exam&&count(exam.current)&&count(exam.total)&&exam.current>0&&exam.current<=exam.total;
 $("examProgress").hidden=!examOk;$("examIndex").textContent=examOk?"Question "+exam.current+" of "+exam.total:"";
 const blocks=g&&Number.isInteger(g.blocks)&&g.blocks>0&&g.blocks<=256?g.blocks:0;
 $("geometry").hidden=!blocks;$("geoEmpty").hidden=!!blocks;$("blocks").replaceChildren();
 for(const id of ["geoPhase","selected","candidate","net","lastSaved"])$(id).textContent="";
 if(!blocks)return;
 const valid=b=>Number.isInteger(b)&&b>=0&&b<blocks;
 const index=(a,filter)=>Array.isArray(a)?new Map(a.filter(filter).map(v=>[v.block,v])):new Map();
 const supported=index(g.supported,x=>x&&valid(x.block));
 const tested=index(g.tested,x=>x&&valid(x.block)&&typeof x.passed==="boolean");
 const active=new Set(Array.isArray(g.active)?g.active.filter(valid):[]);
 const phase={mapping:"Mapping reported sites",testing:"Testing candidate sites",reducing:"Reducing a candidate",sizing:"Testing edit size",adjusting:"Adjusting retained answers"}[g.phase];
 $("geoPhase").textContent=phase||"Last reported block evidence";
 for(let i=0;i<blocks;i++){
  const box=el("div");box.className="block";const label=["Block "+i];
  if(active.has(i)){box.classList.add("active");label.push("active")}
  if(supported.has(i)){box.classList.add("supported");const n=supported.get(i).coordinates;label.push("candidate support"+(count(n)?": "+n+" coordinates":" measured"))}
  if(tested.has(i)){const ok=tested.get(i).passed;box.classList.add("tested",ok?"passed":"no-pass");label.push(ok?"test passed":"test did not pass")}
  if(g.selected===i){box.classList.add("selected");label.push("selected candidate")}
  box.setAttribute("role","img");box.setAttribute("aria-label",label.join(" · "));box.title=label.join(" · ");box.append(el("span","B"+i),el("small",g.selected===i?"Selected":active.has(i)?"Active":tested.has(i)?(tested.get(i).passed?"Screen ✓":"Screen ×"):supported.has(i)?"Support":"—"));$("blocks").append(box);
 }
 const fmt=v=>count(v)?v.toLocaleString():"Not reported";
 $("selected").textContent=valid(g.selected)?"B"+g.selected:"Not reported";$("candidate").textContent=fmt(g.candidate_coordinates);$("net").textContent=fmt(g.net_checkpoint_coordinates);
 const l=g.last_saved;const sites=l&&Array.isArray(l.blocks)?l.blocks.filter(valid):[];
 $("lastSaved").textContent=l?[(valid(l.block)?"B"+l.block:sites.length?"Blocks "+sites.join(", "):"Block not reported"),fmt(l.coordinates)+" coordinates",count(l.seconds)?l.seconds+" s":null,l.partial?"Partial checkpoint":null].filter(Boolean).join(" · "):"Not reported";
}
const historyNames={accepted:"Accepted",missed:"Missed",fixing:"Repairing",saved:"Working repair saved",ungraded:"Awaiting review",aside:"Set aside",reworded:"Reworded",trimmed:"Trimmed"};
function graphData(n){
 if(!n||n.identity!=="snapshot_local"||!Array.isArray(n.items)||n.items.length>360)return null;
 const items=[],ids=new Set();
 for(const x of n.items){
  if(!x||!count(x.id)||ids.has(x.id)||!["lesson","new","old"].includes(x.kind)||!Object.hasOwn(stateNames,x.state))return null;
  ids.add(x.id);
  items.push({limited:x.history_at_limit===true,id:x.id,kind:x.kind,group:count(x.group)?x.group:null,state:x.state,displaced:x.displaced===true,history:Array.isArray(x.history)?x.history.filter(h=>h&&Object.hasOwn(historyNames,h.kind)).slice(-12).map(h=>({kind:h.kind,at:count(h.at)?h.at:null})):[]});
 }
 const edges=n.complete===true&&n.edges_scope!=="suppressed_truncated_nodes"&&Array.isArray(n.edges)?n.edges.filter(e=>e&&e.kind==="recorded_collateral"&&ids.has(e.from)&&ids.has(e.to)&&e.from!==e.to).slice(-256).map(e=>({from:e.from,to:e.to,at:count(e.at)?e.at:null})):[];return {items,edges,limited:n.edges_limited===true,complete:n.complete===true};
}
function closeNode(focus=false){
 const id=chosenNode,was=invoker;for(const path of $("edges").children)path.classList.remove("linked");chosenNode=null;invoker=null;$("nodeDetail").hidden=true;
 for(const k of ["nodeTitle","nodeMeta","nodeHistory","nodeLinks"])$(k).replaceChildren();
 for(const g of $("nodes").children){g.classList.remove("selected");if(g.hasAttribute("aria-pressed"))g.setAttribute("aria-pressed","false")}
 for(const b of $("rowList").querySelectorAll("button"))b.setAttribute("aria-pressed","false");
 if(focus&&id!==null){if(was?.isConnected)was.focus({preventScroll:true});else $("map").focus({preventScroll:true})}
}
$("closeNode").addEventListener("click",()=>closeNode(true));
function openNode(id,graph){
 const x=graph.items.find(n=>n.id===id);if(!x)return;
 chosenNode=id;invoker=document.activeElement;$("nodeDetail").hidden=false;$("nodeTitle").textContent=(x.kind==="old"?"Previous answer":x.kind==="new"?"Fresh wording":"Lesson question")+" "+(graph.items.indexOf(x)+1);
 $("nodeMeta").textContent=(x.displaced?"Displaced · repair needed":stateNames[x.state])+(x.limited?" · Recent history at limit":" · Recent history")+(x.group===null?"":" · Recorded idea group "+x.group);
 $("nodeHistory").replaceChildren();for(const h of x.history){const t=h.at===null?"":Math.floor(h.at/60)+":"+String(h.at%60).padStart(2,"0")+" · ";$("nodeHistory").append(el("li",t+historyNames[h.kind]))}
 if(!x.history.length)$("nodeHistory").append(el("li","No recorded history shared."));
 for(const p of $("edges").children)p.classList.toggle("linked",p.dataset.ends?.split(",").includes(String(id))===true);
 const links=graph.edges.filter(e=>e.from===id||e.to===id);$("nodeLinks").textContent=links.length?links.length+" recorded collateral relationship"+(links.length===1?"":"s")+". Orange break indicates a recorded displacement remains unresolved.":"No recorded collateral relationship shared for this node.";
 if(links.length)$("nodeLinks").textContent+=" "+links.map(e=>(e.from===id?"Affected #"+(graph.items.findIndex(y=>y.id===e.to)+1):"Affected by #"+(graph.items.findIndex(y=>y.id===e.from)+1))+(e.at===null?"":" at "+e.at+" s")).join(" · ");
 if(!x.displaced)$("nodeLinks").textContent+=" No unresolved loss shown in recent records.";
 for(const g of $("nodes").children){const yes=Number(g.dataset.node)===id;g.classList.toggle("selected",yes);g.setAttribute("aria-pressed",String(yes))}
 for(const b of $("rowList").querySelectorAll("button"))b.setAttribute("aria-pressed",String(Number(b.dataset.node)===id));$("closeNode").focus();
}
let previousSnapshot=null;
function mapCells(cells,lessons,typed,chapter,graph){
 const v=graph?graph.items.map(x=>x.state):Array.isArray(cells)&&cells.length===lessons&&cells.length<=180?cells.map(s=>Object.hasOwn(stateNames,s)?s:"unknown"):[];
 const signature=v.join(",")+"|"+lessons+"|"+typed+"|"+chapter+"|"+JSON.stringify(graph);if(signature===previousCells)return;previousCells=signature;
 const changed=previousSnapshot!==null&&previousSnapshot!==signature;previousSnapshot=signature;
 const focused=document.activeElement?.dataset?.status,detailFocused=$("nodeDetail").contains(document.activeElement)||document.activeElement?.dataset?.node!==undefined;closeNode();
 $("nodes").replaceChildren();$("edges").replaceChildren();$("rowList").replaceChildren();$("legend").replaceChildren();currentCells=v;currentNodes=graph?graph.items:[];$("relations").hidden=!graph;$("relations").textContent=graph?"Dotted lines = recorded shared idea; orange lines = recorded collateral. A gap marks an unresolved displacement."+(graph.complete?"":" Partial map. Collateral links withheld.")+(graph.limited?" Link history limited.":""):"";
 const keys=["all","right","fixed","fixing","missed","waiting",...["asked","open","aside","unknown"].filter(k=>v.includes(k))];
 if(currentNodes.some(x=>x.displaced))keys.push("displaced");
 if(!keys.includes(chosen))chosen="all";
 for(const status of keys){const b=el("button");b.type="button";b.dataset.status=status;b.setAttribute("aria-pressed",String(status===chosen));if(status!=="all"){const i=el("i");i.className="dot "+status;b.append(i)}b.append(document.createTextNode(status==="all"?"All":status==="displaced"?"Displaced":status==="waiting"&&typed?"Waiting":stateNames[status]));$("legend").append(b)}$("mapEmpty").hidden=v.length>0;$("mapTitle").textContent=v.length?"Map of "+v.length+" shared question statuses":"Question map unavailable";
 if(focused)Array.from($("legend").querySelectorAll("button")).find(b=>b.dataset.status===focused)?.focus({preventScroll:true});else if(detailFocused)$("map").focus({preventScroll:true});
 if(!v.length){highlight();return}
 const loc=new Map();
 // Stable, deterministic illustrative placement, NOT an activation map. Golden-angle ring layout.
 const radius=v.length<=36?9:v.length<=90?6.5:v.length<=180?4.7:3.4;
 for(let i=0;i<v.length;i++){
  const phi=i*2.3999632297-Math.PI/2;
  const t=Math.sqrt((i+1)/v.length),r=.24+.72*t;
  const x=320+245*r*Math.cos(phi),y=180+151*r*Math.sin(phi),s=v[i];
  const item=graph?.items[i], displaced=item?.displaced===true;
  const g=svg("g",{class:"node "+s+(displaced?" displaced":""),transform:"translate("+x.toFixed(2)+" "+y.toFixed(2)+")"});
  if(item){loc.set(item.id,[x,y]);g.setAttribute("role","button");g.setAttribute("tabindex","0");g.setAttribute("aria-pressed","false");g.dataset.node=String(item.id);g.setAttribute("aria-label","Anonymous "+item.kind+" question "+(i+1)+", "+(displaced?"displaced":stateNames[s]));g.addEventListener("click",()=>openNode(item.id,graph));g.addEventListener("keydown",e=>{if(e.key==="Enter"||e.key===" "){e.preventDefault();openNode(item.id,graph)}})}
  const tt=svg("title");tt.textContent="Question "+(i+1)+": "+(s==="waiting"&&typed?"Waiting":stateNames[s]);g.append(tt);
  if(s==="fixing"||displaced)g.append(svg("circle",{class:"halo",r:radius+4}));
  g.append(svg("circle",{class:"base",r:radius}));
  const q=radius*.44;
  if(s==="right")g.append(svg("path",{class:"symbol",d:`M${-q} 0 L${-q*.2} ${q*.65} L${q} ${-q*.65}`}));
  else if(s==="fixed")g.append(svg("path",{class:"symbol",d:`M${-q} 0H${q} M0 ${-q}V${q}`}));
  else if(s==="missed")g.append(svg("path",{class:"symbol",d:`M${-q} ${-q}L${q} ${q} M${-q} ${q}L${q} ${-q}`}));
  else if(s==="fixing"||displaced)g.append(svg("path",{class:"symbol",d:`M${-q} 0H${q} M${q*.3} ${-q*.6}L${q} 0 ${q*.3} ${q*.6}`}));
  else g.append(svg("path",{class:"symbol",d:`M${-q*.5} 0H${q*.5}`}));
  if(changed&&$("display").dataset.live==="true"&&(s==="fixing"||displaced))g.classList.add("pulse");
  $("nodes").append(g);const row=el("li"),label="Question "+(i+1)+": "+(displaced?"Displaced":s==="waiting"&&typed?"Waiting":stateNames[s]);if(item){const b=el("button",label);b.type="button";b.dataset.node=String(item.id);b.setAttribute("aria-pressed","false");b.addEventListener("click",()=>openNode(item.id,graph));row.append(b)}else row.textContent=label;$("rowList").append(row);

 }
 if(graph){
  const groups=new Map();for(const n of graph.items){if(n.group===null)continue;const last=groups.get(n.group);if(last!==undefined){const a=loc.get(last),b=loc.get(n.id);$("edges").append(svg("path",{class:"group-edge","data-ends":[last,n.id],d:`M${a[0]} ${a[1]}L${b[0]} ${b[1]}`}))}groups.set(n.group,n.id)}
  for(const e of graph.edges){const a=loc.get(e.from),b=loc.get(e.to),bad=graph.items.find(x=>x.id===e.to).displaced;
   const p=(t)=>[a[0]+t*(b[0]-a[0]),a[1]+t*(b[1]-a[1])];const m=p(.43),n=p(.57);
   const path=svg("path",{"data-ends":[e.from,e.to],class:"collateral-edge"+(bad?" displaced":""),d:bad?`M${a[0]} ${a[1]}L${m[0]} ${m[1]}M${n[0]} ${n[1]}L${b[0]} ${b[1]}`:`M${a[0]} ${a[1]}L${b[0]} ${b[1]}`});const title=svg("title");title.textContent=bad?"Recorded collateral displacement unresolved":"Recorded collateral relationship";path.append(title);$("edges").append(path)
  }
 }
 highlight();
}
function paint(d){
 if(!d||!count(d.lessons)||!d.counts||!["right","fixed","fixing","missed"].every(k=>count(d.counts[k])))throw Error("Invalid projection");
 const c=d.counts, accepted=c.right+c.fixed;
 if(Object.keys(stateNames).slice(0,4).reduce((n,k)=>n+c[k],0)>d.lessons)throw Error("Invalid counts");
 const pending=d.verification==="pending", mode=modeNames[d.mode]?d.mode:"stale";
 if(mode==="stale"){clearView(pending?"Cold check pending · Signal stale":"Signal stale");$("help").textContent="Waiting for a current snapshot.";return}
 const live=mode==="live"&&d.state==="running"&&!pending;
 const receipt=receiptNames[d.verification]||"Unverified";
 const phase=["queued","running","done","paused","stopped","failed","unavailable"].includes(d.state)?d.state:"unavailable";
 setText("state",pending?(mode==="fixture"?"Fixture · ":"")+receipt:(mode==="live"&&!live?"Recorded state":modeNames[mode])+" · "+phase+" · "+receipt);
 $("state").dataset.mode=pending?"snapshot":mode;
 $("display").dataset.live=String(live);
 $("chapter").textContent=[count(d.chapter)&&d.chapter>0?"Chapter "+d.chapter:"",typeof d.stamp==="number"&&Number.isFinite(d.stamp)&&d.stamp>0?(pending?"Last working signal ":"Signal ")+new Date(d.stamp*1000).toISOString().slice(11,19)+" UTC":""].filter(Boolean).join(" · ");
 $("title").textContent=d.lessons?accepted+" of "+d.lessons+" answers accepted":"Preparing the lesson";$("sub").textContent=pending?"Working results remain provisional until the cold check returns.":d.verification==="verified"?"The saved model has passed the cold verification.":"Working answers are not final cold certification.";
 $("percent").textContent=d.lessons?Math.round(100*accepted/d.lessons)+"%":"—";
 $("rail").hidden=!d.lessons;if(d.lessons){$("rail").max=d.lessons;$("rail").value=accepted}
 paintSteps(Number.isInteger(d.stage)&&d.stage>=0&&d.stage<7?d.stage:null,pending);
 for(const k of ["right","fixed","fixing","missed"])$(k).textContent=c[k];
 for(const k of ["held","exam"])$(k).textContent=ratio(d[k]);
 const typed=Array.isArray(d.lesson_statuses?.cells)&&d.lesson_statuses.cells.length===d.lessons;
 mapCells(typed?d.lesson_statuses.cells:d.cells,d.lessons,typed,count(d.chapter)?d.chapter:null,graphData(d.nodes));geometry(d.geometry,d.elapsed_seconds,d.exam_progress);
 const pairs=[]; // No training question/answer text distributed in this preview.
 const example=d.stage!==6&&pairs.some(p=>p[0]===d.practice?.[0]&&p[1]===d.practice?.[1])&&Array.isArray(d.practice)&&d.practice.length===2&&d.practice.every(x=>typeof x==="string"&&x.length<=500)?d.practice:null;
 $("practice").hidden=!example;$("q").textContent=example?example[0]:"";$("a").textContent=example?example[1]:"";
 $("history").replaceChildren();
 const events=Array.isArray(d.events)?d.events.filter(x=>Array.isArray(x)&&Object.hasOwn(names,x[0])&&count(x[1])).slice(-4):[];
 $("eventEmpty").hidden=events.length>0;
 for(const [k,t] of [...events].reverse()){const li=el("li"),tm=el("time",Math.floor(t/60)+":"+String(t%60).padStart(2,"0"));li.append(tm,el("span",names[k]));$("history").append(li)}
 $("private").hidden=true;$("display").hidden=false;
}
// A hidden document may have all timers suspended. Invalidate first, then
// clear synchronously. No previous response can authorize the next view.
let suspended=document.hidden;
function discard(){
 ++generation;
 clearTimeout(timer);
 controller?.abort();
 controller=null;
 clearView("Private");
}
function current(id){
 return active&&!suspended&&!document.hidden&&id===generation&&location.hash.slice(1)===token;
}
async function read(){
 if(!current(generation))return;
 if(!/^[A-Za-z0-9_-]{43}$/.test(token)){clearView("Private");return}
 const now=++generation,request=new AbortController();
 controller=request;
 const timeout=setTimeout(()=>request.abort(),5500);
 try{
  const res=await fetch("view",{headers:{"X-Dot-Watch":token},cache:"no-store",credentials:"omit",signal:request.signal});
  if(!current(now))return;
  if(res.status===404){clearView("Link unavailable");active=false;return}
  if(!res.ok)throw Error();
  const d=await res.json();
  if(request.signal.aborted)throw Error();
  if(current(now))paint(d);
 }catch(e){if(current(now))clearView("Disconnected")}
 finally{
  clearTimeout(timeout);
  if(controller===request)controller=null;
  if(current(now))timer=setTimeout(read,2000);
 }
}
function stop(){active=false;discard()}
document.addEventListener("visibilitychange",()=>{
 if(suspended===document.hidden)return;
 suspended=document.hidden;
 discard();
 if(!suspended&&active){
  if(location.hash.slice(1)!==token){stop();location.reload();return}
  read();
 }else if(!suspended&&!active)clearView("Link unavailable");
});
window.addEventListener("hashchange",()=>{stop();location.reload()});
window.addEventListener("pagehide",stop);
window.addEventListener("pageshow",e=>{if(e.persisted)location.reload()});
if(suspended)discard();else read();
