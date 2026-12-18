"""Independent component contracts. Intentionally isolate the unguarded plant in most probes."""
from model import Model,Params
from pathlib import Path
import numpy as np, csv, argparse, warnings
from math import sin,cos,atan2,pi

def check(out):
    out.mkdir(parents=True,exist_ok=True); tests=[]
    def test(name,actual,target=0.,tol=1e-10):
        err=float(abs(actual-target))
        tests.append(dict(test=name,value=err,threshold=tol,pass_=bool(np.isfinite(err) and err<=tol)))
    def rejects(name,f):
        try: f()
        except ValueError:test(name,0)
        else:test(name,1)
    for name,opt in [('bad_eta',{'eta_c':1.1}),('zero_H',{'H':0}),('nan',{'xr':float('nan')}),('zero_T',{'reserve_h':0})]:
        rejects(name,lambda:Params(**opt))
    rejects('wrong_mode',lambda:Model(Params(),'gfl',.8))
    rejects('empty_dispatch',lambda:Model(Params(),'GFM',.2))
    p=Params(guard=False)
    test('Z_magnitude',abs(p.zg),.2);test('Z_XR',p.zg.imag/p.zg.real,10)
    for mode in ('GFM','GFL'):
        m=Model(p,mode,.25);y=m.initial.copy()
        y[1]=-.003;y[2]+=.06;y[5]+=.056
        y[6]+=.012;y[7]=.001
        d=m.observe(y,.15);V=d['V'];amp=abs(V);I=d['I'];a=y[5];u=complex(cos(a),sin(a))
        swing=(y[2]-d['Sg'].real-y[1])/6
        test(mode+'_inertia',d['dy'][1],swing);test(mode+'_rocof',d['rocof'],50*swing)
        test(mode+'_KCL',d['kcl']);test(mode+'_loss',d['balance'])
        test(mode+'_reserve',d['cap'],.19)
        test(mode+'_lag',complex(*d['dy'][3:5]),40*(d['cmd']-I))
        if mode=='GFL':
            e=sin(atan2(V.imag,V.real)-a); w=30*e+200*y[6]
            test('PLL_integrator',d['dy'][6],e);test('PLL_PI',d['dy'][5],w)
            test('PLL_filter',d['dy'][7],20*(w/(100*pi)-y[7]))
            test('frequency_watt',(amp*d['raw']/u).real,.1-20*y[7])
            test('volt_var',(amp*d['raw']/u).imag,4*(amp-abs(m.V0)))
        else:
            test('P_droop',d['dy'][5],5*pi*(.1-y[6]))
            test('Q_droop',(V+p.zv*d['raw'])/u,m.Ec0-.1*y[7])
        # Explicit negative current and nonzero efficiency loss.
        y=m.initial.copy();y[3:5]*=-1
        dc=m.observe(y,0)
        test(mode+'_charge_SOC',dc['dy'][8],-dc['Sb'].real*.95/3600,1e-13)
        y[3:5]*=-3
        row=m.rows([(np.array([0.]),[y],0)])[0]
        test(mode+'_excess_telemetry',row['actual_power_cap_excess_pu'],row['battery_p_pu']-.19)
        for sign in [-1,1]:
            y=m.initial.copy()
            if mode=='GFM': y[5]+=sign*1.2;y[7]=-10.
            else:y[7]=sign*.4;y[5]+=sign*.4
            probe=m.observe(y,0);s=probe['V']*probe['cmd'].conjugate()
            test(mode+'_disk_'+str(sign),max(0.,abs(probe['cmd'])-1))
            test(mode+'_active_'+str(sign),max(0.,s.real-.19,-1-s.real))
            test(mode+'_overdrive_'+str(sign),float(abs(probe['raw'])<=1))
        J=m.jac(m.initial,0)
        test(mode+'_passive_columns',np.max(abs(J[:,9:])))
        vec=np.linspace(-.2,.4,11);h=1e-7
        df=(m.observe(m.initial+h*vec,0)['dy']-m.observe(m.initial-h*vec,0)['dy'])/(2*h)
        test(mode+'_jac_direction',max(abs(df-J@vec)),0.,3e-6)
        # Differenced KCL response compared with analytical chain rule away from events.
        y=m.initial.copy(); y[1]=-.002; d=m.observe(y,.15)
        fd=(m.observe(y+h*d['dy'],.15)['Sb']-m.observe(y-h*d['dy'],.15)['Sb']).real/(2*h)
        test(mode+'_dPdt',d['p_dot'],fd,3e-7)
        z=Model(Params(step_t=.03,stop_t=.10),mode,.8).solve(.1,method='DOP853')
        test(mode+'_time_grid',abs(len(z[0][0])-4)+abs(len(z[1][0])-8)+abs(z[1][0][-1]-.10))
    # Off-unity base and nameplate. A 0.19 MW bound is 0.095 pu at 2 MVA.
    m=Model(Params(base_mva=2.,pb0=.05,rated_mw=.7),'GFM',.25)
    d=m.observe(m.initial,0.);test('nonunit_base',d['cap'],.095);test('charge_rating',d['mincap'],-.35)
    test('discharge_MWh_s',d['dy'][9],.10/3600,1e-13)
    test('discharge_SOC_s',d['dy'][8],-.1/(.95*3600),1e-13)
    with (out/'validation.csv').open('w',newline='') as f:
        wr=csv.DictWriter(f,fieldnames=tests[0]);wr.writeheader();wr.writerows(tests)
    bad=[t for t in tests if not t['pass_']]
    print('contracts',len(tests),'failed',len(bad),bad)
    if bad: raise SystemExit(1)
if __name__=='__main__':
    warnings.simplefilter('error',RuntimeWarning)
    ap=argparse.ArgumentParser();ap.add_argument('--out',type=Path,default=Path('results'));check(ap.parse_args().out)
