"""Calcula o mapa de identificabilidade das bicamadas sinteticas (Cramer-Rao e
vies linear) num grid de contraste de indice c e fracao f = d1/D, e salva em
res_mapa.json. Usa as funcoes de identif.py.
"""
import numpy as np, json, identif as I
lam,n,k=I.grade_e_substrato()
cs=np.round(np.linspace(0,0.20,41),4); fs=np.round(np.linspace(0.05,0.95,37),4)
out={'c':cs.tolist(),'f':fs.tolist()}
for D in (600,1200):
  for sig in (0.003,0.01):
    M=np.array([[I.crb_sigma_d(lam,n,k,c,f,D,sig)[0] for c in cs] for f in fs]); out[f'crb_D{D}_s{sig}']=M.tolist()
  V=np.array([[I.vies_linear(lam,n,k,c,f,D,0.01)[0] for c in cs] for f in fs]); out[f'vies_D{D}']=V.tolist()
  print(D, 'feito',flush=True)
json.dump(out,open('res_mapa.json','w'))
