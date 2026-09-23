"""Compare actual candidate renders on one immutable canvas; never resize to pass."""
import argparse, hashlib, json
from pathlib import Path
from qa_compare import load_rgba, measure

def compare(reference, candidates, regions, baseline=None, gate_regions=None):
    ref=load_rgba(reference);results=[]
    def evidence(p):return {'path':str(p.resolve()),'sha256':hashlib.sha256(p.read_bytes()).hexdigest()}
    for name,path in candidates:
        got=load_rgba(path)
        if got.shape!=ref.shape:raise ValueError(f'{name}: canvas mismatch {got.shape} != {ref.shape}')
        regional={}
        for id,b in regions.items():
            if len(b)!=4 or any(not isinstance(v,int) for v in b):raise ValueError('Regions must be integer [x,y,width,height]')
            x,y,w,h=b
            if min(x,y)<0 or min(w,h)<=0 or x+w>ref.shape[1] or y+h>ref.shape[0]:raise ValueError('Region outside canonical canvas')
            regional[id]=measure(ref[y:y+h,x:x+w],got[y:y+h,x:x+w])
        results.append({'name':name,'render':evidence(path),'whole':measure(ref,got),'regions':regional})
    guardrail=None
    if baseline is not None:
        by_name={item['name']:item for item in results}
        if baseline not in by_name:raise ValueError('Baseline must name one of the candidates')
        selected=list(regions) if gate_regions is None else gate_regions
        if not selected:raise ValueError('Edge guardrail needs at least one region')
        if len(set(selected))!=len(selected) or any(name not in regions for name in selected):
            raise ValueError('Gate regions must be unique names in --regions')
        guardrail={}
        # Tolerances absorb raster/antialias noise; they are not quality targets.
        tolerances={'edge_f1':0.02,'ssim':0.02,'delta_e2000_mean':1.0}
        for item in results:
            checks={}
            for region in selected:
                current=by_name[baseline]['regions'][region]
                candidate=item['regions'][region]
                failures=[]
                if candidate['edge_f1'] < current['edge_f1']-tolerances['edge_f1']:failures.append('edge_f1')
                if candidate['ssim'] < current['ssim']-tolerances['ssim']:failures.append('ssim')
                if candidate['delta_e2000_mean'] > current['delta_e2000_mean']+tolerances['delta_e2000_mean']:failures.append('delta_e2000_mean')
                checks[region]={'failures':failures,'baseline':{key:current[key] for key in tolerances},
                                'candidate':{key:candidate[key] for key in tolerances}}
            guardrail[item['name']]={'status':'baseline' if item['name']==baseline else
                                    'reject' if any(check['failures'] for check in checks.values()) else 'eligible',
                                    'regions':checks}
    return {'reference':evidence(reference),'candidates':results,'automatic_winner':None,
            'edge_guardrail':guardrail,'edge_guardrail_baseline':baseline,
            'edge_guardrail_tolerances':{'edge_f1_drop':0.02,'ssim_drop':0.02,'delta_e2000_mean_rise':1.0} if baseline else None,
            'decision':'Review local edge, color and text differences before selecting; SSIM is not a 1:1 percentage',
            'semantic_topology_verified':False}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--reference',type=Path,required=True)
    p.add_argument('--candidate',action='append',required=True,help='name=actual-render.png')
    p.add_argument('--regions',type=Path);p.add_argument('--baseline',help='Candidate name used for the local edge guardrail')
    p.add_argument('--gate-region',action='append',help='Critical region name; repeat for multiple regions (default: all)')
    p.add_argument('--report',type=Path,required=True);a=p.parse_args()
    candidates=[]
    for value in a.candidate:
        name,sep,path=value.partition('=')
        if not sep or not name or not path:raise ValueError('Use name=render.png')
        candidates.append((name,Path(path)))
    if len({name for name,_ in candidates})!=len(candidates):raise ValueError('Candidate names must be unique')
    inputs=[a.reference]+[path for _,path in candidates]+([a.regions] if a.regions else [])
    if a.report.resolve() in {p.resolve() for p in inputs}:raise ValueError('Report must not overwrite inputs')
    if a.baseline and not a.regions:raise ValueError('--baseline requires --regions')
    if a.gate_region and not a.baseline:raise ValueError('--gate-region requires --baseline')
    report=compare(a.reference,candidates,json.loads(a.regions.read_text(encoding='utf-8-sig')) if a.regions else {},
                   baseline=a.baseline,gate_regions=a.gate_region)
    a.report.parent.mkdir(parents=True,exist_ok=True);a.report.write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps({'compared':len(candidates),'report':str(a.report)}))
if __name__=='__main__':main()
