"""Frozen-model, deterministic synthetic comparison on bundled OSM GraphML.
Synthetic reference edges are selected before seeded GPS perturbation. Not real-world validation.
"""
import json,random,sys
from datetime import datetime,timedelta,timezone
from math import cos,radians,sqrt,ceil
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))
from app.geo import metres
from app.graph import load_region, same_physical_geometry
from app.matcher import match,confidence
from app.models import Observation
def sample_polyline(coords,n):
 lengths=[metres(a,b) for a,b in zip(coords,coords[1:])]; total=sum(lengths); out=[]
 for i in range(n):
  target=total*i/(n-1); walked=0
  for a,b,length in zip(coords,coords[1:],lengths):
   if walked+length>=target:
    t=(target-walked)/length if length else 0; out.append((a[0]+(b[0]-a[0])*t,a[1]+(b[1]-a[1])*t));break
   walked+=length
 return out
def stats(x):
 x=sorted(x);n=len(x);return {'mean_m':round(sum(x)/n,3) if n else None,'median_m':round(x[n//2],3) if n else None,'p95_m':round(x[min(n-1,ceil(.95*n)-1)],3) if n else None,'rmse_m':round(sqrt(sum(v*v for v in x)/n),3) if n else None}
def run(region,kind,sigma,bias=0,jump=False):
 g=load_region(region); edge=max(g.edges,key=lambda e:e.length); refs=sample_polyline(edge.geometry,24);rng=random.Random(sum(ord(ch) for ch in region+kind)); obs=[]
 for i,p in enumerate(refs):
  lateral=sigma+(40 if jump and i==12 else 0); obs.append(Observation(id=str(i),latitude=p[0]+rng.gauss(0,lateral)/110540+bias/110540,longitude=p[1]+rng.gauss(0,lateral)/(111320*cos(radians(p[0]))),accuracy_m=max(8,sigma*1.5),timestamp=datetime(2026,1,1,tzinfo=timezone.utc)+timedelta(seconds=i*8)))
 out={'region':region,'scenario':kind,'observations':len(obs),'reference_edge':edge.id,'algorithms':{}}
 for algo in ('nearest','hmm','hmm_uncertain'):
  choices,layers=match(g,obs,algo); accepted=[(c,p) for c,p in zip(choices,refs) if c]; correct=[c for c,_ in accepted if same_physical_geometry(c.edge,edge)]; errors=[metres(c.point,p) for c,p in accepted]; high_false=0
  for i,c in enumerate(choices):
   if c and {c.edge.u,c.edge.v}!={edge.u,edge.v} and confidence(c,layers[i],i>0)[0]=='HIGH':high_false+=1
  directed=sum(1 for c,_ in accepted if c.edge.id==edge.id)
  recall=sum(any(same_physical_geometry(c.edge,edge) for c in layer) for layer in layers)
  out['algorithms'][algo]={**stats(errors),'accepted':len(accepted),'unmatched':len(obs)-len(accepted),'coverage_percent':round(100*len(accepted)/len(obs),2),'candidate_recall_percent':round(100*recall/len(obs),2),'correct_all_percent':round(100*len(correct)/len(obs),2),'correct_accepted_percent':round(100*len(correct)/len(accepted),2) if accepted else None,'directed_edge_correct_percent':round(100*directed/len(obs),2),'incorrect_accepted':len(accepted)-len(correct),'false_high_confidence':high_false}
 return out
cases=[]
for region in ('singapore-cbd','manhattan'):
 for kind,sigma,bias,jump in [('zero_noise',0,0,False),('normal',6,0,False),('moderate_noise',16,0,False),('severe_noise',35,0,False),('persistent_bias',10,18,False),('isolated_jump',8,0,True)]:cases.append(run(region,kind,sigma,bias,jump))
Path('data/osm-comparative-evaluation.json').write_text(json.dumps({'kind':'deterministic synthetic OSM evaluation; references defined before noise','cases':cases},indent=2)+'\n')
print(json.dumps(cases,indent=2))
