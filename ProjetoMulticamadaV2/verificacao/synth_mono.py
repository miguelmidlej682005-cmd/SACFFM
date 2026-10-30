"""Benchmark sintetico de monocamada: gera T com parametros conhecidos (biblioteca),
soma ruido branco e roda o ajuste automatico completo do programa (ajustar_auto)."""
import sys, json, pickle, numpy as np, time
import jac
from core import motor_ajuste as MA
from core import motor_multicamada as MM
from core.substrato import substrato_do_medido
sys.path.insert(0,'/home/claude/w/sw/teste_completo_2026-10-29/scripts')
from common import carregar_csv, U
LIB={m['nome']:m for m in MM.carregar_biblioteca()}
MATS={'GaN':'GaN (S_0_60)','Al0.07':'Al0.07Ga0.93N (S_75_90)','Al0.14':'Al0.14Ga0.86N (S_100_60)'}
d0=carregar_csv(U+"S_0_60.csv"); vid=carregar_csv(U+"vidro.csv")
lam=d0[:,0]; n_s,k_s=substrato_do_medido(lam,np.interp(lam,vid[:,0],vid[:,1])/100)
def caso(mat,d,sig,g,seed):
    """Gera um espectro sintetico de monocamada (material, espessura d, ruido sig,
    gradiente g, semente), roda o ajuste automatico e a analise de incerteza e
    compara com os valores verdadeiros.
    """
    p=dict(LIB[MATS[mat]]['params']); p['_modelo']=LIB[MATS[mat]]['modelo']; p['espessura']=float(d)
    if g: p['grad_n']=g
    T=MA._T(lam,p,n_s,k_s,0.0)
    nk=MA._indice(lam,p); al=4*np.pi*nk.imag/(lam*1e-7)
    tr={'d':d,'n633':float(np.interp(633,lam,nk.real)),'EgT':MA.gap_tauc_direto(lam,al,T)}
    rng=np.random.default_rng(seed); Tn=np.clip(T+rng.normal(0,sig,T.size),0,1)
    t0=time.time(); r=MA.ajustar_auto(lam,Tn,n_s,k_s); dt=time.time()-t0
    a=jac.analisar_mono(lam,Tn,n_s,k_s,r)
    return {'mat':mat,'d_true':d,'sig_T':sig,'g_true':g,'seed':seed,'true':tr,'modelo':r['modelo'],
            'fit':{'d':float(a['deriv'][0]),'n633':float(a['deriv'][1]),'EgT':float(a['deriv'][2])},
            'sd':{'d':float(a['sd_deriv'][0]),'n633':float(a['sd_deriv'][1]),'EgT':float(a['sd_deriv'][2])},
            'inflacao':a['inflacao'],'rms':r['erros']['total'],'grad_adotado':'grad_n' in r['params'],
            'g_fit':float(r['params'].get('grad_n',0.0)),'sd_g':float(dict(zip(a['nomes'],a['sd'])).get('grad_n',np.nan)),
            'gap_indet':bool(r.get('gap_indeterminado')),'tempo_s':dt}
if __name__=='__main__':
    casos=json.loads(sys.argv[1]); out=sys.argv[2]
    res=[]
    for c in casos:
        res.append(caso(*c)); print(json.dumps(res[-1]),flush=True)
    json.dump(res,open(out,'w'),indent=1)
