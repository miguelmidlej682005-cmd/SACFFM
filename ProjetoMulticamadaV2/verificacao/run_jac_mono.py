"""Incerteza (Jacobiano) nas 10 monocamadas reais; compara com a diferenca para Horta et al."""
import pickle, json, numpy as np, sys
import jac
from core.substrato import substrato_do_medido
MONO=["S_0_60","S_50_90","S_75_90","S_50_60","S_100_90","S_75_60","S_100_60","S_50_30","S_75_30","S_100_30"]
# Tab. 2 do artigo: rotulo -> (amostra, d_ref, n633_ref, Eg_ref)
REF={"S_100_60":("A1",382,2.27,3.91),"S_50_60":("A2",341,2.29,3.74),"S_75_60":("A3",379,2.26,3.87),
     "S_0_60":("A4",254,2.44,3.37),"S_50_30":("A5",113,2.24,4.16),"S_100_90":("A6",749,2.24,3.74),
     "S_50_90":("A7",649,2.30,3.52),"S_100_30":("A8",197,2.17,4.19),"S_75_30":("A9",164,2.20,4.23),
     "S_75_90":("A10",784,2.23,3.67)}
out={}
for S in MONO:
    D=pickle.load(open(f'/home/claude/w/pk2/{S}.pkl','rb')); r=D['r']
    d=D['data_film'];v=D['data_sub'];lam=d[:,0];T=d[:,1]/100
    n,k=substrato_do_medido(lam,np.interp(lam,v[:,0],v[:,1])/100)
    a=jac.analisar_mono(lam,T,n,k,r)
    nm=a['nomes']; corr=a['corr']
    i_eps,i_A,i_E0,i_C=[nm.index(x) for x in ('permissiv_fundo','A','E0_pico','C_alarg')]
    osc=[abs(corr[i,j]) for i,j in [(i_eps,i_A),(i_eps,i_E0),(i_eps,i_C),(i_A,i_E0),(i_A,i_C),(i_E0,i_C)]]
    S_=a['S']
    out[S]={'amostra':REF[S][0],'modelo':r['modelo'],'gap_indet':bool(r.get('gap_indeterminado')),
        'params':dict(zip(nm,map(float,a['x']))),'sd':dict(zip(nm,map(float,a['sd']))),
        'd':float(a['deriv'][0]),'sd_d':float(a['sd_deriv'][0]),
        'n633':float(a['deriv'][1]),'sd_n633':float(a['sd_deriv'][1]),
        'EgT':float(a['deriv'][2]),'sd_EgT':float(a['sd_deriv'][2]),
        'ref':REF[S][1:],'s_ruido_pct':100*a['s_ruido'],'rho':a['rho'],'inflacao':a['inflacao'],
        'corr_osc_max':float(max(osc)),'corr_osc_min':float(min(osc)),
        'cond':float(S_[0]/S_[-1]),'S':list(map(float,S_)),
        'v_mole':dict(zip(nm,map(float,a['Vt'][-1]))),'grad':'grad_n' in nm,
        'corr':corr.tolist(),'nomes':nm}
    o=out[S]
    print(f"{o['amostra']:4s} d={o['d']:.1f}±{o['sd_d']:.1f} (ref {REF[S][1]}) n={o['n633']:.3f}±{o['sd_n633']:.3f} (ref {REF[S][2]}) "
          f"EgT={o['EgT']:.3f}±{o['sd_EgT']:.3f} (ref {REF[S][3]}) s={o['s_ruido_pct']:.2f}% rho={o['rho']:.2f} inf={o['inflacao']:.1f} "
          f"|corr osc| {o['corr_osc_min']:.2f}-{o['corr_osc_max']:.2f} cond={o['cond']:.0e} dd={o['params'].get('delta_d'):.1f}±{o['sd'].get('delta_d'):.1f} g={o['params'].get('grad_n',0):.3f}±{o['sd'].get('grad_n',0):.3f}",flush=True)
json.dump(out,open('res_jac_mono.json','w'),indent=1)
