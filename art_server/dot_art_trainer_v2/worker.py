# Modified ART Dot V2 R4.2 generic source derivative from ART Duet V9; see UPSTREAM.md. Apache-2.0.
"""Dot's queue-owned PID holds the lease while isolated model processes run in series."""
import os,sys,subprocess,secrets,time,shutil
from pathlib import Path
from .. import runs as RU,jobs
from ..resident_v15.queue_guard import file_lock
from . import ENGINE
from .publication import require,read,atomic,finish,sha,digest

from .durability import blocked,current,begin
from .workflow_policy import elapsed_review,stop_expired
def limit(name,maximum):
    value=int(os.environ.get(name) or maximum)
    require(0<value<=maximum,'invalid finite V2 limit')
    return value

def command(d,a,mode):
    return [sys.executable,'-B','-m',__package__+'.phase',str(d),a.name,mode,str(os.getpid())]

def available():
    return int(next(x for x in Path('/proc/meminfo').read_text().splitlines() if x.startswith('MemAvailable:')).split()[1])

GIB=1024**3
def cgroup_memory(root=Path('/sys/fs/cgroup')):
    """Read finite service v2 limit and reclaimable inactive file cache only."""
    try:
        limit=(root/'memory.max').read_text().strip()
        if limit=='max':return None
        maximum=int(limit); used=int((root/'memory.current').read_text().strip())
        if maximum<=0 or used<0:return None
        stats=dict(x.split() for x in (root/'memory.stat').read_text().splitlines())
        reclaim=min(used,max(0,int(stats.get('inactive_file','0'))))
        return maximum,used,reclaim
    except (OSError,ValueError,TypeError):return None

def child_cap(group,override=None):
    # Original finite 7.4M KiB fallback if no verified cgroup limit.
    if group is None:maximum=7400000
    else:
        maximum=min(10*1024**2,max(1,(group[0]-3*GIB)//1024))
    value=maximum if override is None else int(override)
    require(0<value<=maximum,'invalid finite V2 child memory limit')
    return value

def memory_safe(rss,low,cap,group):
    if rss>=cap or low<=1300000:return False
    if group is None:return True
    maximum,used,reclaim=group
    # Keep 1.5 GiB service working-set reserve and 512MiB hard total reserve.
    return used-reclaim<maximum-1536*1024**2 and used<maximum-512*1024**2

def launch(d,a,mode,lease,deadline):
    env=os.environ.copy()
    env.update(HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',CUDA_VISIBLE_DEVICES='',ART_RUN_WORKERS='0',DOT_V2_CALL_FILE=str(d/'role.deadline'))
    if mode=='cold':env={k:v for k,v in env.items() if not k.startswith('ART_ROLE_')}
    t=time.monotonic();rss=0;low=available();group=cgroup_memory();cap=child_cap(group,env.get('DOT_CHILD_KIB'));wall_notice=False;stop_seen=None
    env.update(OMP_NUM_THREADS='4',MKL_NUM_THREADS='4',OPENBLAS_NUM_THREADS='1',TOKENIZERS_PARALLELISM='false')
    require(low>max(6500000,int(env.get('DOT_START_KIB','6500000'))),'insufficient host memory')
    if group is not None:
        require(group[0]-(group[1]-group[2])>(cap+1024**2)*1024,'insufficient service memory reserve')
    with (a/(mode+'.log')).open('xb') as f:
        require(shutil.disk_usage(d).free>750000000,'insufficient disk')
        proc=subprocess.Popen(command(d,a,mode),env=env,stdout=f,stderr=f,pass_fds=lease)
        try:
            while proc.poll() is None:
                try:
                    for line in Path('/proc',str(proc.pid),'status').read_text().splitlines():
                        if line.startswith('VmHWM:'):rss=max(rss,int(line.split()[1]))
                except (ProcessLookupError,FileNotFoundError):pass
                low=min(low,available())
                held=control(d);now=time.monotonic()
                if held and stop_seen is None:
                    stop_seen=now
                    atomic(a/(mode+'-stop-request.json'),dict(nonce=a.name,mode=mode,action=held,grace_seconds=90))
                if held:require(not stop_expired(now,stop_seen,blocked(d)),'user requested stop/pause; cooperative grace expired')
                for flag in ('role.deadline','review.deadline'):
                    try:until=read(d/flag)['until']
                    except FileNotFoundError:continue
                    require(time.monotonic()<until,'review cancelled or timed out')
                actual_group=cgroup_memory()
                require(group is None or actual_group is not None,'service memory telemetry unavailable')
                require(memory_safe(rss,low,cap,actual_group),'native memory limit')
                require(not cap or shutil.disk_usage(d).free>750000000,'disk reserve')
                if elapsed_review(time.monotonic(),deadline):
                    if not wall_notice:
                        atomic(a/(mode+'-wall-review.json'),dict(nonce=a.name,mode=mode,elapsed=time.monotonic()-t,action='review-not-stop'))
                        wall_notice=True
                time.sleep(.2)
        except (ValueError,OSError) as exc:
            error=exc
        else:error=None
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:proc.wait(5)
                except subprocess.TimeoutExpired:proc.kill();proc.wait()
    key='pending' if mode=='hot' else 'cold'
    artifact=a/(key+'.json')
    atomic(a/(mode+'-exit.json'),dict(nonce=a.name,pid=proc.pid,code=proc.returncode,elapsed=time.monotonic()-t,peak_kib=rss,low_available_kib=low,**{key:sha(artifact) if artifact.exists() else None}))
    if error:
        atomic(a/(mode+'-failure.json'),dict(nonce=a.name,stage=mode,reason=safe_failure(error),peak_kib=rss,cap_kib=cap,
                group=list(actual_group if 'actual_group' in locals() and actual_group is not None else group) if (('actual_group' in locals() and actual_group is not None) or group is not None) else None))
        raise error
    require(proc.returncode==0,mode+' process failed')
    with (a/(mode+'.log')).open('rb') as log:require(not any(b'KV-cache generation failed' in x for x in log),'decoder fallback')

SAFE_FAILURES={'native memory limit','service memory telemetry unavailable','insufficient service memory reserve','insufficient host memory','disk reserve','insufficient disk','review cancelled or timed out','hot process failed','cold process failed','no working checkpoint','decoder fallback','user requested stop/pause; cooperative grace expired'}
def safe_failure(error):
    reason=str(error)
    return reason if reason in SAFE_FAILURES else 'verification evidence requires review'

def control(d):
    for flag in ('stop','pause'):
        if (d/flag).exists():return 'stopped' if flag=='stop' else 'paused'

def main(d):
    d=Path(d).resolve();rid=d.name
    require(os.environ.get('ART_DOT_V2')=='1' and d==Path(RU.run_dir(rid)).resolve() and read(d/'run.json')['engine']==ENGINE)
    require(not (d/'certified.json').exists() and not (d/'export/taught-model').exists(),'immutable export already exists')
    require(not blocked(d),"quarantined")
    with file_lock(str(d/'.dot.lock'),blocking=False) as fd:
        require(fd is not None,'Dot worker busy')
        leader=Path(RU.root('.resident-queue-leader.lock')).resolve()
        lease=[fd]
        for p in Path('/proc/self/fd').iterdir():
            try:
                if p.resolve(strict=True)==leader:lease.append(int(p.name))
            except OSError:pass
        require(len(lease)>1 and jobs.MAX==1,'Dot needs an inherited shared queue lease')
        deadline=time.monotonic()+limit('DOT_WALL_SECONDS',2400)
        try:current(d)
        except BaseException:
            if not blocked(d):begin(d)
            raise
        a=d/'native'/secrets.token_hex(24);a.mkdir(mode=0o700,parents=True)
        env_guard=d/'review.deadline'
        env_guard.unlink(missing_ok=True)
        (d/'role.deadline').unlink(missing_ok=True)
        mode="hot"
        try:
            RU.set_status(rid,state='running',pid=os.getpid(),verification='working_only',phase='Starting teaching',certified=None)
            for mode in ('hot','cold'):
                require(not control(d))
                launch(d,a,mode,tuple(lease),deadline)
                require(not blocked(d) and not control(d))
                if mode=='hot':
                    if not (a/'pending.json').exists():
                        require(RU.status(rid)['state'] in ('paused','stopped','done'),'no working checkpoint')
                        return
                    with jobs.transition():
                        require(not control(d))
                        RU.set_status(rid,state='running',verification='pending',phase='Pending cold verification',verification_stage='cold',busy='Checking stored weights',checkpoint_only=True)
            with jobs.transition():
                require(not control(d))
                cert=finish(d,a)
                require(not blocked(d) and not control(d))
                weights=d/'export/taught-model/model.safetensors'
                RU.write_json(str(d/'version.json'),dict(sha256=cert['export'].get(weights.name),bytes=weights.stat().st_size if weights.exists() else None,at=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime())))
                metrics=RU.read_json(str(d/'metrics.json'),{}) or {}
                metrics.update(finished=True,serial={mode:read(a/(mode+'-exit.json')) for mode in ('hot','cold')})
                RU.write_json(str(d/'metrics.json'),metrics)
                RU.set_status(rid,state='done',verification='verified',phase='Cold verification complete',busy=None,certified=digest(cert),checkpoint_only=False)
        except BaseException as error:
            reason=safe_failure(error)
            atomic(a/'quarantine.json',dict(nonce=a.name,reason=type(error).__name__,stage=mode,detail=reason))
            if blocked(d):
                RU.set_status(rid,state='failed',verification='unavailable',busy=None,certified=None,checkpoint_only=True,phase='V2 checkpoint unverified. Resume disabled.')
                raise
            held=control(d)
            RU.set_status(rid,state=held or 'failed',verification='cold_failed' if not held and mode=='cold' else 'working_only',busy=None,certified=None,checkpoint_only=True,phase=(held or 'Verification incomplete: '+reason)+' · working checkpoint only')
            if not held:raise

if __name__=='__main__':main(sys.argv[1])
