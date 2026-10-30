"""Figura de identificabilidade: (a) limite de Cramer-Rao para a divisao, com os
ajustes completos sinteticos; (b) erro na camada de topo contra o RMS do ajuste,
sinteticos com erro de modelo e empilhamentos reais (desvio da receita)."""
import json, glob, numpy as np, matplotlib
matplotlib.use('Agg'); import matplotlib.pyplot as plt
from matplotlib.colors import LogNorm
d=json.load(open('res_mapa.json')); c=np.array(d['c'])*100; f=np.array(d['f'])
mc=[]
for fn in sorted(glob.glob('res_mc_*.json')): mc+=json.load(open(fn))
json.dump(mc,open('res_mc_todos.json','w'),indent=1)
fig,ax=plt.subplots(1,2,figsize=(11,4.4),constrained_layout=True,gridspec_kw=dict(width_ratios=[1.15,1]))
a=ax[0]
M=np.array(d['crb_D600_s0.01'])/600*100
cc=c.copy(); cc[0]=0.2   # contraste zero desenhado na borda do eixo log
im=a.pcolormesh(cc[1:],f,np.clip(M[:,1:],0.05,100),norm=LogNorm(0.05,100),cmap='viridis_r',shading='nearest')
cs=a.contour(c[1:],f,M[:,1:],levels=[1,5],colors=['w','k'],linewidths=1.2)
a.clabel(cs,fmt={1:'1 %',5:'5 %'},fontsize=8)
a.set_xscale('log'); a.set_xlim(0.45,21)
a.set_xlabel(r'index contrast $1-n_2/n_1$ (%)'); a.set_ylabel(r'top-layer fraction $d_1/(d_1+d_2)$')
a.axvline(10,ls=':',color='r',lw=1.2)
for m in mc:
    if m['B'].startswith('GaN x'):
        ok=abs(m['d_fit'][0]-m['d_true'][0])/m['D']*100<5
        a.plot(m['c']*100*(1.08 if m['g'] else 0.93),m['f'],'s' if m['g'] else 'o',ms=8,mfc='w' if ok else 'r',mec='k')
fig.colorbar(im,ax=a,label=r'$\sigma(d_1)$ / total thickness (%)')
a.text(0.03,0.96,'(a)',transform=a.transAxes,fontsize=12,va='top',bbox=dict(fc='w',ec='none',alpha=0.85))
b=ax[1]
cat={('none',0):('o','tab:blue','exact model'),('grad',0):('s','tab:orange','index gradient 10 %'),
     ('grad',1):('D','tab:green','gradient + roughness'),('lib',0):('^','tab:purple','other alloy in library')}
seen=set()
for m in mc:
    if m['B'].startswith('GaN x'): continue
    k=('lib',0) if m.get('B_lib') else (('grad',1 if m['sigma_true'] else 0) if m['g'] else ('none',0))
    mk,col,lab=cat[k]
    b.plot(m['rms'],max(abs(m['d_fit'][0]-m['d_true'][0]),0.5),mk,color=col,ms=8,label=None if k in seen else lab); seen.add(k)
real={'E1':(1.35,40,252),'E2':(1.58,158,252),'E3':(1.37,503,252),'E4':(1.50,277,252),'E5':(1.26,264,252),'E7':(1.61,287,252)}
for e,(r,dfit,drec) in real.items():
    b.plot(r,abs(dfit-drec),'*',color='k',ms=12,label='measured stacks (fit vs recipe)' if e=='E1' else None)
    b.annotate(e,(r,abs(dfit-drec)),textcoords='offset points',xytext=(6,-3),fontsize=8)
b.set_yscale('log'); b.set_ylim(0.3,600); b.set_xlim(0.3,2.0)
b.set_xlabel('fit RMS (%T)'); b.set_ylabel(r'$|d_1^{\rm fit}-d_1^{\rm ref}|$ (nm)')
b.legend(fontsize=8,loc='center left')
b.text(0.03,0.96,'(b)',transform=b.transAxes,fontsize=12,va='top')
fig.savefig('identificabilidade.pdf'); fig.savefig('identificabilidade.png',dpi=300)
