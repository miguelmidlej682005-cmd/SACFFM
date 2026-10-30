"""Covariancia e SVD do Jacobiano nos 8 empilhamentos reais."""
import pickle, json, numpy as np, sys
import jac
from core.substrato import substrato_do_medido
STACKS=["TM79","TM85","TM86","TM80","TM81","TM88","TM87","TM89"]
EID={'TM79':'E1','TM85':'E2','TM86':'E3','TM80':'E4','TM81':'E5','TM88':'E6','TM87':'E7','TM89':'E8'}
out={}
for tm in STACKS:
    D=pickle.load(open(f'/home/claude/w/pk2/{tm}.pkl','rb')); r=D['r']
    lam=D['data_film'][:,0]; T=D['data_film'][:,1]/100; Ts=D['data_sub'][:,1]
    n,k=substrato_do_medido(lam,Ts/100)
    a=jac.analisar_multi(lam,T,n,k,r,priors=True)
    b=jac.analisar_multi(lam,T,n,k,r,priors=False)
    nL=len(r['espessuras'])
    # alinhamento da direcao mole das espessuras com a de espessura optica constante
    nn=a['n633']; v=a['v_mole_d']
    if nL==2:
        u=np.array([nn[1],-nn[0]]); u/=np.linalg.norm(u)
        ang=float(np.degrees(np.arccos(min(1,abs(v@u)))))
    else:
        # componente de v ortogonal a n (v.n ~ 0 => espessura optica constante)
        ang=float(np.degrees(np.arcsin(min(1,abs(v@nn)/np.linalg.norm(nn)))))
    corr12=float(a['corr'][0,1])
    o={'E':EID[tm],'d':[float(x) for x in r['espessuras']],'sd_d':[float(x) for x in a['sd'][:nL]],
       'sd_d_sem_prior':[float(x) for x in b['sd'][:nL]],
       'd_tot':a['d_tot'],'sd_tot':a['sd_tot'],'opt_tot':a['opt_tot'],'sd_opt':a['sd_opt'],
       'n633':list(map(float,nn)),'corr_d1_d2':corr12,'v_mole_d':list(map(float,v)),
       'angulo_vs_opt_const_graus':ang,'rho':a['rho'],'inflacao':a['inflacao'],
       's_ruido_pct':100*a['s_ruido'],'S':list(map(float,a['S'])),'cond':float(a['S'][0]/a['S'][-1]),
       'rms':r['erros']['total'],'sigma':r['rugosidade'],'nomes':a['nomes'],'corr':a['corr'].tolist()}
    out[tm]=o
    print(f"{o['E']} d={[round(x) for x in o['d']]} sd={[round(x,1) for x in o['sd_d']]} sd_semprior={[round(x,1) for x in o['sd_d_sem_prior']]} tot={o['d_tot']:.0f}±{o['sd_tot']:.1f} opt={o['opt_tot']:.0f}±{o['sd_opt']:.1f} corr12={corr12:.3f} ang={ang:.1f} inf={o['inflacao']:.1f} rms={o['rms']:.2f}",flush=True)
json.dump(out,open('res_jac_multi.json','w'),indent=1)
