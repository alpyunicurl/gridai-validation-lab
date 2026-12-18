"""Balanced fundamental-frequency dynamic phasor prototype; synthetic, not EMT."""
from dataclasses import dataclass, asdict
import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import root

@dataclass(frozen=True)
class Params:
    f0: float=50.; base_mva: float=1.; capacity_mwh: float=1.
    scr: float=5.; xr: float=10.; H: float=3.; D: float=1.
    kg: float=15.; tg: float=.5; mp: float=.05; nq: float=.10
    rv: float=.02; xv: float=.15; tau: float=.025; tp: float=.05
    kp_pll: float=30.; ki_pll: float=200.; tf: float=.05
    pv: float=.40; pl: float=.60; ql: float=.02; pb0: float=.10
    imax: float=1.; soc_min: float=.20; soc_max: float=.90
    eta_d: float=.95; eta_c: float=.95; reserve_h: float=.25
    step_t: float=1.; stop_t: float=11.
    rated_mw: float=1.
    guard: bool=True
    def __post_init__(self):
        if any(not np.isfinite(x) for x in asdict(self).values()): raise ValueError('nonfinite parameter')
        if min(self.f0,self.base_mva,self.capacity_mwh,self.scr,self.H,self.tg,self.mp,
               self.nq,self.xv,self.tau,self.tp,self.tf,self.imax,self.reserve_h,self.step_t,
               self.rated_mw,self.kp_pll,self.ki_pll)<=0: raise ValueError('positive parameter required')
        if min(self.D,self.kg,self.xr,self.rv,self.pl,self.pv)<0: raise ValueError('negative parameter')
        if not (0<=self.soc_min<self.soc_max<=1 and 0<self.eta_c<=1 and 0<self.eta_d<=1
                and self.stop_t>self.step_t): raise ValueError('inconsistent bounds')
    @property
    def w(self): return 2*np.pi*self.f0
    @property
    def zg(self): return (1+1j*self.xr)/(self.scr*np.hypot(1,self.xr))
    @property
    def zv(self): return self.rv+1j*self.xv

def voltage(E, I, Y, S, Z):
    A=1/Z+Y; B=E/Z+I
    b=2*np.real(A*S)+abs(B)**2
    d=b*b-4*abs(A)**2*abs(S)**2
    if d<=0 or abs(B)<1e-12: raise ValueError('No unique high-voltage algebraic branch')
    u=(b+np.sqrt(d))/(2*abs(A)**2)
    V=np.conj((A*u-np.conj(S))/B)
    if abs(V)<.1 or not np.isfinite(V): raise ValueError('Voltage outside prototype domain')
    return V

class Model:
    def __init__(self,p,mode,soc0):
        if mode not in ('GFM','GFL') or not p.soc_min<=soc0<=p.soc_max: raise ValueError('mode or SOC')
        self.p=p; self.mode=mode; self.soc0=soc0
        Y=p.pl-1j*p.ql
        self.V0=voltage(1,0,Y,p.pv+p.pb0,p.zg)
        self.I0=np.conj(p.pb0/self.V0)
        self.Pm0=((1-self.V0)/p.zg).conjugate().real
        Ec=self.V0+p.zv*self.I0; self.Ec0=abs(Ec)
        self.initial=np.array([0.,0., self.Pm0,self.I0.real,self.I0.imag,
             np.angle(Ec) if mode=='GFM' else np.angle(self.V0),
             p.pb0 if mode=='GFM' else 0.,0.,soc0,0.,0.])
        init=self.observe(self.initial,0.)
        if abs(self.I0)>p.imax+1e-10 or init['cap_excess']>1e-10:
            raise ValueError('infeasible initial dispatch')
        self.solver_stats=[]
    def observe(self,y,step):
        p=self.p; a,x,pm,ir,ii,ac,z1,z2,soc,ed,ec=y
        I=ir+1j*ii; E=np.exp(1j*a); Y=p.pl+step-1j*p.ql
        V=voltage(E,I,Y,p.pv,p.zg)
        Ig=(E-V)/p.zg
        Sg=E*np.conj(Ig); Sb=V*np.conj(I); Sl=abs(V)**2*np.conj(Y)
        if self.mode=='GFM':
            ctrl_w=p.w*p.mp*(p.pb0-z1)
            Em=self.Ec0-p.nq*z2
            raw=(Em*np.exp(1j*ac)-V)/p.zv
            dz1=(Sb.real-z1)/p.tp; dz2=(Sb.imag-z2)/p.tp
        else:
            err=np.imag(V*np.exp(-1j*ac))/abs(V)
            ctrl_w=p.kp_pll*err+p.ki_pll*z1
            dz1=err; dz2=(ctrl_w/p.w-z2)/p.tf
            pc=p.pb0-z2/p.mp; qc=(abs(self.V0)-abs(V))/(p.nq+p.xv)
            raw=(pc-1j*qc)/abs(V)*np.exp(1j*ac)
        # Fifteen-minute sustainable reserve, not physical DC protection.
        pcmax=min(p.rated_mw,max(0.,p.eta_d*p.capacity_mwh*(soc-p.soc_min)/p.reserve_h))/p.base_mva
        pcmin=-min(p.rated_mw,max(0.,p.capacity_mwh*(p.soc_max-soc)/(p.eta_c*p.reserve_h)))/p.base_mva
        vunit=V/abs(V); rawdq=raw*np.conj(vunit)
        d=np.clip(rawdq.real,max(-p.imax,pcmin/abs(V)),min(p.imax,pcmax/abs(V)))
        qlim=np.sqrt(max(0,p.imax**2-d*d)); q=np.clip(rawdq.imag,-qlim,qlim)
        cmd=(d+1j*q)*vunit
        dx=(pm-Sg.real-p.D*x)/(2*p.H)
        discharge=max(Sb.real,0)*p.base_mva/3600
        charge=max(-Sb.real,0)*p.base_mva/3600
        dsoc=(-discharge/p.eta_d+charge*p.eta_c)/p.capacity_mwh
        # In a continuous constant-admittance segment differentiate KCL:
        # A Vdot + C conj(Vdot) = Edot/Zg + Idot. Keep q fixed.
        # Pdot is affine in the PCC d-axis command. See docs/METHOD.md.
        proposed=cmd
        A=1/p.zg+Y
        C=p.pv/(V.conjugate()**2)
        det=abs(A)**2-abs(C)**2
        if det<=1e-10: raise ValueError('network sensitivity ill-conditioned')
        def p_rate(icmd):
            di=(icmd-I)/p.tau
            b=1j*p.w*x*E/p.zg+di
            dv=(A.conjugate()*b-C*b.conjugate())/det
            return (dv*I.conjugate()+V*di.conjugate()).real
        ud=p.eta_d*p.capacity_mwh/(p.reserve_h*p.base_mva)
        ld=p.capacity_mwh/(p.eta_c*p.reserve_h*p.base_mva)
        # Directional derivative of clip(slope * distance, 0, rating)
        def cliprate(mw,rate):
            if mw<0 or mw>p.rated_mw: return 0.
            if mw==0: return max(0.,rate)
            if mw==p.rated_mw: return min(0.,rate)
            return rate
        dc=cliprate(ud*(soc-p.soc_min)*p.base_mva,ud*dsoc)
        dl=-cliprate(ld*(p.soc_max-soc)*p.base_mva,-ld*dsoc)
        high=dc+(pcmax-Sb.real)/p.tau
        low=dl+(pcmin-Sb.real)/p.tau
        rate=p_rate(cmd)
        if p.guard and not low<=rate<=high:
            gain=p_rate(cmd+vunit)-rate
            if gain<=1e-9: raise ValueError('nonpositive P sensitivity')
            new_d=(cmd*vunit.conjugate()).real+(min(high,max(low,rate))-rate)/gain
            candidate=(new_d+1j*q)*vunit
            if (abs(candidate)>p.imax+1e-10 or new_d*abs(V)>pcmax+1e-10
                    or new_d*abs(V)<pcmin-1e-10): raise ValueError('infeasible guard at fixed q')
            cmd=candidate
        di=(cmd-I)/p.tau
        dy=np.array([p.w*x,dx,(self.Pm0-p.kg*x-pm)/p.tg,di.real,di.imag,
              ctrl_w,dz1,dz2,dsoc,discharge,charge])
        return dict(dy=dy,V=V,E=E,I=I,Ig=Ig,Sb=Sb,Sg=Sg,Sl=Sl,cmd=cmd,
            raw=raw,cap=pcmax,mincap=pcmin,ctrl_f=p.f0+ctrl_w/(2*np.pi),source_f=p.f0*(1+x),
            rocof=p.f0*dx,kcl=abs(Ig+I+np.conj(p.pv/V)-Y*V),
            balance=abs(Sg+Sb+p.pv-Sl-p.zg*abs(Ig)**2),
            cap_excess=max(0.,Sb.real-pcmax,pcmin-Sb.real),
            limited=abs(raw-cmd)>1e-9,guard_delta=abs(cmd-proposed),
            p_dot=p_rate(cmd),upper_dot=dc,lower_dot=dl,
            guard_violation=max(0.,p_rate(cmd)-high,low-p_rate(cmd)),
            current_clip=bool(abs(rawdq.real)>p.imax or abs(rawdq.imag)>qlim+1e-10),
            reserve_clip=bool(rawdq.real*abs(V)>pcmax+1e-10 or rawdq.real*abs(V)<pcmin-1e-10))
    def jac(self,y,delta):
        # Bounded local central differences; quadrature states never feed back.
        J=np.zeros((11,11))
        for j in range(9):
            h=2e-6*max(1.,abs(y[j]))
            e=np.zeros(11);e[j]=h
            J[:,j]=(self.observe(y+e,delta)['dy']-self.observe(y-e,delta)['dy'])/(2*h)
        if not np.isfinite(J).all(): raise FloatingPointError('Jacobian')
        return J
    def solve(self,step,method='Radau',rtol=1e-8,atol=1e-10,max_step=.04,dt=.01):
        p=self.p
        if not np.isfinite(step) or p.pl+step<0 or not 0<dt<=min(p.step_t,p.stop_t-p.step_t):
            raise ValueError('invalid step or sample interval')
        out=[]
        y=self.initial.copy()
        for start,end,delta in [(0.,p.step_t,0.),(p.step_t,p.stop_t,step)]:
            t=np.linspace(start,end,round((end-start)/dt)+1)
            opts={'jac':lambda t,y:self.jac(y,delta)} if method in ('Radau','BDF') else {}
            s=solve_ivp(lambda t,y:self.observe(y,delta)['dy'],(start,end),y,
                 method=method,rtol=rtol,atol=atol,max_step=max_step,t_eval=t,**opts)
            self.solver_stats.append(dict(method=method,start=start,end=end,rtol=rtol,atol=atol,max_step=max_step,
                dt=dt,nfev=s.nfev,njev=s.njev,nlu=s.nlu,success=s.success))
            if not np.array_equal(s.t,t): raise RuntimeError(s.message)
            if not s.success or not np.all(np.isfinite(s.y)): raise RuntimeError(s.message)
            out.append((t,s.y.T,delta)); y=s.y[:,-1]
        return out
    def rows(self,segments):
        rows=[]
        for si,(ts,ys,step) in enumerate(segments):
            for t,y in zip(ts,ys):
                d=self.observe(y,step)
                rows.append(dict(t_s=t,segment=si,source_f_hz=d['source_f'],source_rocof_hz_s=d['rocof'],
                    pcc_v_pu=abs(d['V']),pcc_angle_rad=np.angle(d['V']),controller_f_hz=d['ctrl_f'],
                    battery_p_pu=d['Sb'].real,battery_q_pu=d['Sb'].imag,source_p_pu=d['Sg'].real,
                    load_p_pu=d['Sl'].real,battery_i_pu=abs(d['I']),cmd_i_pu=abs(d['cmd']),
                    cmd_p_pu=(d['V']*np.conj(d['cmd'])).real,discharge_cap_pu=d['cap'],
                    charge_min_pu=d['mincap'],soc=y[8],kcl_residual_pu=d['kcl'],
                    power_balance_residual_pu=d['balance'],actual_power_cap_excess_pu=d['cap_excess'],
                    command_limited=int(d['limited']),guard_change_pu=d['guard_delta'],
                    p_rate_pu_s=d['p_dot'],upper_rate_pu_s=d['upper_dot'],lower_rate_pu_s=d['lower_dot'],
                    guard_residual_pu_s=d['guard_violation'],current_clip=int(d['current_clip']),
                    reserve_clip=int(d['reserve_clip']),raw_i_pu=abs(d['raw']),
                    discharged_mwh=y[9],charged_mwh=y[10]))
        return rows

def independent_network_check(m,y,step):
    p=m.p; d=m.observe(y,step); E=d['E']; I=d['I']; Y=p.pl+step-1j*p.ql
    def residual(v):
        V=v[0]+1j*v[1]
        z=(E-V)/p.zg+I+np.conj(p.pv/V)-Y*V
        return [z.real,z.imag]
    s=root(residual,[E.real,E.imag],tol=1e-11)
    if not np.isfinite(s.x).all() or not np.linalg.norm(residual(s.x))<=1e-10: raise RuntimeError('Numerical KCL root failed')
    return abs(complex(*s.x)-d['V'])
