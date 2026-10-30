"""Verificacao do modelo direto contra o pacote independente tmm (S. Byrnes),
que trata camadas coerentes e incoerentes (inc_tmm). Substrato espesso absorvente."""
import numpy as np, json, tmm
import core.motor_multicamada as MM
from core.substrato import SUB_ESPESSURA_NM
lam=np.linspace(300,1100,161)
LIB={m['nome']:m for m in MM.carregar_biblioteca()}
mats=[LIB['GaN (S_0_60)'],LIB['Al0.07Ga0.93N (S_75_90)'],LIB['Al0.25Ga0.75N (S_50_30)'],LIB['Al0.37Ga0.63N (S_75_30)']]
rng=np.random.default_rng(0)
n_sub=np.full_like(lam,1.52); k_sub=1e-7*np.exp((350-lam)/20)   # vidro com corte no UV
out=[]
for nL in (1,2,3,4):
  for rep in range(3):
    ds=list(rng.uniform(30,900,nL)); m=mats[:nL]
    egs=[x['params']['Egap'] for x in m]
    T1=MM._tmm_once(lam,m,ds,[1]*nL,egs,n_sub,k_sub)
    ncs=[MM._indice(lam,x,1.0,e) for x,e in zip(m,egs)]
    T2=np.array([tmm.inc_tmm('s',[1]+[nc[i] for nc in ncs]+[n_sub[i]+1j*k_sub[i],1],
                 [np.inf]+ds+[SUB_ESPESSURA_NM,np.inf],['i']+['c']*nL+['i','i'],0,lam[i])['T'] for i in range(lam.size)])
    out.append({'camadas':nL,'d':ds,'max_abs_dif':float(np.max(np.abs(T1-T2)))})
    print(out[-1])
# conservacao de energia e limite de espessura zero
m=[mats[0]]; eg=[m[0]['params']['Egap']]
def nk0(l,mat,s=1.0,e=None): return 2.3+0j*l
o=MM._indice; MM._indice=nk0
R=lambda d: None
T_film=MM._tmm_once(lam,m,[400.0],[1],eg,np.full_like(lam,1.52),np.zeros_like(lam))
T_zero=MM._tmm_once(lam,m,[0.0],[1],eg,np.full_like(lam,1.52),np.zeros_like(lam))
MM._indice=o
Rs=((1.52-1)/(1.52+1))**2; T_bare=(1-Rs)**2/(1-Rs**2)
# quarto de onda: n=sqrt(ns) zera a reflexao em lam0 = 4 n d
nq=np.sqrt(1.52); d_q=550/(4*nq)
MM._indice=lambda l,mat,s=1.0,e=None: nq+0j*l
Tq=MM._tmm_once(np.array([550.0]),m,[d_q],[1],eg,np.array([1.52]),np.array([0.0]))
MM._indice=o
ext={'d_zero_vs_substrato_nu':float(np.max(np.abs(T_zero-T_bare))),
     'filme_transparente_T_max_igual_substrato_nu':float(abs(T_film.max()-T_bare)),
     'quarto_de_onda_T_esperado':float((1-Rs)/(1+Rs) if False else 1-Rs), 'quarto_de_onda_T':float(Tq[0])}
# com AR perfeito na face de cima, T = (1-Rsa)/(1) por uma passagem: T = 1-Rs (sem multiplas reflexoes pois Rfs=0)
print(ext)
json.dump({'inc_tmm':out,'casos_analiticos':ext},open('res_verif_tmm.json','w'),indent=1)
