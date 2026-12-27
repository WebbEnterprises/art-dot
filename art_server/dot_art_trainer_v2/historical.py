# Modified ART Dot V2 R3.2 source derivative from ART Duet V9; see UPSTREAM.md. Apache-2.0.
# Exact AST source segments of 6ee76e9598e646f9db7c10872715a81b288228c7105178984338e6b1ee76fa68
STAGES=[("columns",16),("rows",256),("columns",8),("rows",128),
 ("columns",4),("rows",64),("columns",2),("rows",32),("columns",1),
 ("rows",16),("rows",8),("rows",4),("rows",2),("rows",1),("cells",32),("cells",8),("cells",1)]
def section_groups(addresses,active,kind,width):
 if kind=="cells":
  ordered=sorted(active,key=lambda j:(addresses[j][0],addresses[j][1]))
  return [(f"cell group {i//width+1}",ordered[i:i+width]) for i in range(0,len(ordered),width)]
 k=1 if kind=="columns" else 0
 groups={}
 for j in sorted(active,key=lambda j:addresses[j][k]):
  groups.setdefault(addresses[j][k],[]).append(j)
 keys=list(groups)
 batches=[keys[i:i+width] for i in range(0,len(keys),width)]
 return [(kind+" "+",".join(map(str,g)),[j for a in g for j in groups[a]]) for g in batches]
def bounded_reduce(job,test,limit):
 ran=0
 while ran<limit and not job["finished"]:
  if not job["queue"]:
   job["queue"]=section_groups(job["addresses"],job["active"],*STAGES[job["stage"]])
   job["cursor"]=0
  if job["cursor"]>=len(job["queue"]):
   job["queue"]=[]; job["stage"]+=1
   if job["stage"]>=len(STAGES): job["finished"]=True
   continue
  label,members=job["queue"][job["cursor"]]; job["cursor"]+=1
  gone=job["active"].intersection(members)
  if not gone or len(gone)==len(job["active"]): continue
  smaller=job["active"]-gone
  result=test(smaller)
  job["attempts"]+=1; ran+=1
  if result["passed"]: job["active"]=smaller; job["best"]=result
  job["history"].append(dict(section=label,restored=len(gone),kept=len(job["active"]),**{k:v for k,v in result.items() if k!="path"}))
 return job
