"""Roda ajustes completos de bicamadas sinteticas (identif.caso_mc2).
Uso: python mc2.py '<lista JSON de casos>' saida.json
"""
import sys, json, identif as I
lam,n,k=I.grade_e_substrato()
casos=json.loads(sys.argv[1]); out=sys.argv[2]; res=[]
for cs in casos:
    res.append(I.caso_mc2(lam,n,k,**cs)); print(json.dumps(res[-1]),flush=True)
    json.dump(res,open(out,'w'),indent=1)
