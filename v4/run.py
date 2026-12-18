from pathlib import Path
import argparse, csv, json, sys, warnings
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict
from importlib.metadata import version
import numpy as np
from scipy.integrate import trapezoid
from model import Params, Model, independent_network_check

def write_csv(path, rows):
    with path.open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)

CASES=[('no_event',5.,.80,0.,{}),('baseline',5.,.80,.15,{}),
       ('low_reserve',5.,.25,.15,{}),('weak_grid',2.,.80,.15,{}),
       ('weak_low',2.,.25,.15,{}),('low_xr',5.,.80,.15,dict(xr=1.)),
       ('low_H',5.,.80,.15,dict(H=1.5)),('charge',5.,.85,-.27,{}),
       ('limited',5.,.80,.15,dict(imax=.16))]
def one(args):
    out,case,mode=args
    warnings.simplefilter("error",RuntimeWarning)
    out.mkdir(parents=True,exist_ok=True)
    cases=[case]
    stats=[]
    summary=[]; gates=[]; profiles=[]
    def gate(case,mode,name,value,threshold):
        ok=bool(np.isfinite(value) and value<=threshold)
        gates.append(dict(case=case,mode=mode,test=name,value=float(value),threshold=threshold,pass_=ok))
    for name,scr,soc,step,opt in cases:
        p=Params(scr=scr,**opt)
        for mode in [mode]:
            print('Running',name,mode,flush=True)
            m=Model(p,mode,soc)
            segments=m.solve(step)
            r=m.rows(segments)
            other=m.rows(m.solve(step,method='DOP853',rtol=2e-10,atol=2e-12,max_step=.015))
            refined=m.rows(m.solve(step,rtol=2e-10,atol=2e-12,max_step=.02))
            for rr in (r,other,refined):
                if len(rr)!=1102 or [(e['t_s'],e['segment']) for e in rr]!=[(e['t_s'],e['segment']) for e in r]:
                    raise ValueError('time alignment')
                if not np.isfinite(np.array([list(e.values()) for e in rr])).all(): raise ValueError('nonfinite')
            states=np.concatenate([z[1] for z in segments])
            for y,e in zip(states,r,strict=True):
                e.update(theta_source=y[0],theta_controller=y[5],pm=y[2],i_re=y[3],i_im=y[4],z1=y[6],z2=y[7])
            write_csv(out/f'{name}_{mode}.csv',r)
            stats.extend([dict(case=name,mode=mode,**x) for x in m.solver_stats])
            def mx(k):return max(row[k] for row in r)
            def mn(k):return min(row[k] for row in r)
            def diff(a,b,k):return max(abs(x[k]-y[k]) for x,y in zip(a,b))
            # Initial electrical derivative, excludes purposeful SOC/energy drift.
            gate(name,mode,'initial_electrical_equilibrium',max(abs(m.observe(m.initial,0)['dy'][:8])),1e-8)
            gate(name,mode,'network_KCL',mx('kcl_residual_pu'),1e-9)
            gate(name,mode,'complex_power_balance',mx('power_balance_residual_pu'),1e-9)
            oracle=max(independent_network_check(m,y,d) for ts,ys,d in segments for y in ys[::20])
            gate(name,mode,'independent_nonlinear_KCL_root',oracle,1e-8)
            gate(name,mode,'command_current_limit',max(0,mx('cmd_i_pu')-p.imax),1e-10)
            gate(name,mode,'command_power_limit',max(max(0,z['cmd_p_pu']-z['discharge_cap_pu'],z['charge_min_pu']-z['cmd_p_pu']) for z in r),1e-10)
            gate(name,mode,'SOC_bounds',max(0,p.soc_min-mn('soc'),mx('soc')-p.soc_max),1e-10)
            exp_soc=soc+(-r[-1]['discharged_mwh']/p.eta_d+r[-1]['charged_mwh']*p.eta_c)/p.capacity_mwh
            gate(name,mode,'integrated_SOC_energy_identity',abs(r[-1]['soc']-exp_soc),1e-9)
            # Independent output-grid trapezoid quadrature; split at the discontinuity.
            qd=qc=0.
            for j in (0,1):
                rr=[z for z in r if z['segment']==j]
                t=np.array([z['t_s'] for z in rr]); pp=np.array([z['battery_p_pu'] for z in rr])
                qd+=trapezoid(np.maximum(pp,0),t)*p.base_mva/3600
                qc+=trapezoid(np.maximum(-pp,0),t)*p.base_mva/3600
            gate(name,mode,'quadrature_AC_energy_MWh',max(abs(qd-r[-1]['discharged_mwh']),abs(qc-r[-1]['charged_mwh'])),2e-6)
            for label,comp in [('DOP853',other),('refined_Radau',refined)]:
                for k,th in [('source_f_hz',2e-5),('pcc_v_pu',5e-6),('battery_p_pu',3e-5)]:
                    gate(name,mode,label+'_'+k,diff(r,comp,k),th)
            if not step:
                gate(name,mode,'no_event_source_frequency',max(abs(z['source_f_hz']-p.f0) for z in r),1e-7)
                gate(name,mode,'no_event_battery_power',max(abs(z['battery_p_pu']-p.pb0) for z in r),1e-7)
            if name=='low_reserve':
                gate(name,mode,'low_reserve_command_limit_activated',0 if any(z['command_limited'] for z in r) else 1,0)
            gate(name,mode,'actual_current_limit',max(0,mx('battery_i_pu')-p.imax),1e-8)
            gate(name,mode,'actual_P_budget',mx('actual_power_cap_excess_pu'),1e-8)
            gate(name,mode,'guard_residual',mx('guard_residual_pu_s'),1e-8)
            gate(name,mode,'state_continuity',max(abs(segments[0][1][-1]-segments[1][1][0])),1e-12)
            gate(name,mode,'energy_all',max(abs(e['soc']-soc+(e['discharged_mwh']/p.eta_d-e['charged_mwh']*p.eta_c)/p.capacity_mwh) for e in r),1e-9)
            gate(name,mode,'DOP853_Q',diff(r,other,'battery_q_pu'),3e-5)
            gate(name,mode,'DOP853_SOC',diff(r,other,'soc'),1e-8)
            if name in ('low_reserve','weak_low'):gate(name,mode,'reserve_active',1-mx('reserve_clip'),0)
            if name=='limited':gate(name,mode,'current_saturated',abs(mx('cmd_i_pu')-p.imax),1e-8)
            if name=='charge':gate(name,mode,'charging',int(mx('charged_mwh')<=0),0)
            angle=states[:,5]-states[:,0]
            summary.append(dict(case=name,mode=mode,max_abs_angle_drift_rad=max(abs(angle-angle[0])),
                f_max_hz=mx('source_f_hz'),p_min_pu=mn('battery_p_pu'),max_command_i=mx('cmd_i_pu'),
                max_guard=mx('guard_change_pu'),guard_n=sum(x['guard_change_pu']>1e-10 for x in r),
                current_n=sum(x['current_clip'] for x in r),reserve_n=sum(x['reserve_clip'] for x in r),
                realized_delta_pu=r[101]['load_p_pu']-r[100]['load_p_pu'],
                charged_mwh=r[-1]['charged_mwh'],discharged_mwh=r[-1]['discharged_mwh'],scr=scr,soc0=soc,load_delta_nominal_pu=step,
                source_f_nadir_hz=mn('source_f_hz'),source_f_max_hz=mx('source_f_hz'),
                source_f_final_hz=r[-1]['source_f_hz'],pcc_v_min_pu=mn('pcc_v_pu'),
                pcc_v_final_pu=r[-1]['pcc_v_pu'],battery_p_peak_pu=mx('battery_p_pu'),
                battery_i_peak_pu=mx('battery_i_pu'),actual_cap_excess_peak_pu=mx('actual_power_cap_excess_pu'),
                actual_i_limit_excess_peak_pu=max(0,mx('battery_i_pu')-p.imax),
                command_limited_samples=sum(z['command_limited'] for z in r),samples=len(r),
                soc_final=r[-1]['soc'],max_kcl=mx('kcl_residual_pu'),max_power_balance=mx('power_balance_residual_pu'),
                max_independent_root_diff=oracle,max_freq_solver_diff_hz=diff(r,other,'source_f_hz')))
            profiles.append(dict(case=name,mode=mode,parameters=asdict(p),initial=m.initial.tolist(),initial_v=[m.V0.real,m.V0.imag]))
    return summary,gates,profiles,stats

def run(out,workers):
    out.mkdir(parents=True,exist_ok=False)
    args=[(out,c,m) for c in CASES for m in ('GFM','GFL')]
    with ProcessPoolExecutor(max_workers=workers) as ex: results=list(ex.map(one,args))
    summary,gates,profiles,stats=([item for sub in arr for item in sub] for arr in zip(*results))
    for a,b in zip(profiles[::2],profiles[1::2],strict=True):
        if a['parameters']!=b['parameters'] or a['initial_v']!=b['initial_v'] or a['initial'][:5]!=b['initial'][:5] or a['initial'][8:]!=b['initial'][8:]:
            raise RuntimeError('mismatched initial pair')
    write_csv(out/'solver_stats.csv',stats)
    write_csv(out/'summary.csv',summary)
    write_csv(out/'validation.csv',gates)
    (out/'config.json').write_text(json.dumps(dict(versions={k:version(k) for k in ('numpy','scipy')},python=sys.version,profiles=profiles),indent=2))
    status=dict(primary_simulations=len(summary),additional_solver_runs=2*len(summary),validation_passed=sum(g['pass_'] for g in gates),validation_total=len(gates))
    status.update(angle_drift_flags=[x['case']+'_'+x['mode'] for x in summary if x['max_abs_angle_drift_rad']>=2*np.pi],
        scope='numerical gates only; >= one full relative revolution separately flagged; no physical certification')
    (out/'status.json').write_text(json.dumps(status,indent=2))
    print(status,flush=True)
    if not all(g['pass_'] for g in gates): raise SystemExit('VALIDATION FAILED: see validation.csv')
if __name__=='__main__':
    ap=argparse.ArgumentParser(); ap.add_argument('--output',default='results')
    ap.add_argument('--workers',type=int,default=3);args=ap.parse_args()
    run(Path(args.output),args.workers)
