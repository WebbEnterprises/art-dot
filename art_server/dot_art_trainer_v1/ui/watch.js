/* Modified for ART Dot R8 research preview from ART Duet V9; see UPSTREAM.md. */
function paintSteps(d){
 const steps=['Select','Probe','Write','Ask','Teach','Repair','Exam'];
 const dest=document.getElementById('steps');
 dest.replaceChildren(...steps.map((name,i)=>{
  const b=document.createElement('span');b.textContent=name;
  if(d.stage===i)b.setAttribute('aria-current','step');
  return b
 }));
}
"use strict";
const $=x=>document.getElementById(x),token=location.hash.slice(1);
const names={stage:'Stage change',try:'Repair attempt',numbers:'Repair measured',saved:'Checkpoint saved',review:'Review',notfixed:'Repair pending'};
function clearView(msg){
 $('state').dataset.mode='private';$('rail').hidden=true;$('rail').removeAttribute('value');$('rail').removeAttribute('max');$('state').textContent=msg;$('counts').hidden=$('details').hidden=$('practice').hidden=true;
 $('title').textContent='No shared lesson';$('help').textContent='Open a current link from the lesson owner.';
 for(const k of ['bar','steps','chapter','history','q','a','fixed','right','missed','fixing','held','exam'])$(k).replaceChildren()
}
async function read(){
 if(!/^[A-Za-z0-9_-]{43}$/.test(token))return clearView('Private');
 try{
  const res=await fetch('view',{headers:{'X-Dot-Watch':token},cache:'no-store',credentials:'omit',signal:AbortSignal.timeout(5500)});
  if(res.status===404)return clearView('Link unavailable');if(!res.ok)throw Error();
  const d=await res.json(), c=d.counts;
  const receipt=({pending:'Cold check pending',verified:'Cold verified',working_only:'Working only',cold_failed:'Cold check failed',unavailable:'Verification unavailable'})[d.verification]||'Unverified';
  const pending=d.verification==='pending';
  $('state').textContent=pending?(d.mode==='fixture'?'Fixture · ':'')+receipt:({fixture:'Fixture',live:'● Live',snapshot:'Recorded state',stale:'Signal stale'})[d.mode]+' · '+d.state+' · '+receipt;
  $('chapter').textContent=[d.chapter?'Chapter '+d.chapter:'',d.stamp?(pending?'Last working signal ':'')+new Date(d.stamp*1000).toISOString().slice(11,19)+' UTC':''].filter(Boolean).join(' · ');
  $('state').dataset.mode=d.verification==='pending'?'snapshot':d.mode;$('rail').hidden=!d.lessons;if(d.lessons){$('rail').max=d.lessons;$('rail').value=c.right+c.fixed}
  paintSteps(pending?{stage:null}:d);$('counts').hidden=$('details').hidden=false;$('bar').replaceChildren();
  $('title').textContent=d.lessons?(c.right+c.fixed)+' of '+d.lessons+' lesson answers accepted':'Preparing the lesson';
  $('help').textContent='✓ Known   ·   + Repaired   ·   ↻ In repair   ·   × Missed';
  for(const k of ['right','fixed','fixing','missed'])$(k).textContent=c[k];
  for(const k of ['held','exam'])$(k).textContent=d[k]?.join('/')||'—';
  d.cells.forEach((s,i)=>{const b=document.createElement('span');b.className=s;b.textContent=({right:'✓',fixed:'+',missed:'×',fixing:'↻'})[s]||'·';b.setAttribute('aria-label','Question '+(i+1)+' '+s);$('bar').append(b)});
  $('practice').hidden=!d.practice;$('q').textContent=d.practice?.[0]||'';$('a').textContent=d.practice?.[1]||'';
  $('history').replaceChildren();$('journal').hidden=!d.events.length;
  for(const [k,t] of d.events.reverse()){const li=document.createElement('li'),tm=document.createElement('time');tm.textContent=Math.floor(t/60)+':'+String(t%60).padStart(2,'0');li.append(tm,names[k]);$('history').append(li)}
 }catch(e){clearView('Disconnected')}
 setTimeout(read,2000);
}
window.addEventListener('hashchange',()=>location.reload());window.addEventListener('pagehide',()=>clearView('Private'));read();
