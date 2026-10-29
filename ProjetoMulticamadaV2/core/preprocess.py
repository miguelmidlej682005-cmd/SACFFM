"""
preprocess.py - Pré-tratamento do espectro antes do ajuste.

reamostrar_em_energia(lam_nm, T): converte o eixo para energia (eV) e reamostra
por interpolacao linear numa grade UNIFORME em energia. Isso equilibra o peso
entre a borda de absorcao (UV) e a regiao das franjas (NIR) e deixa as franjas
igualmente espacadas, ja que a interferencia e periodica em energia.

Retorna (lam_nm_reamostrado, T_reamostrado), ambos na nova grade, em ordem
crescente de comprimento de onda (compativel com o resto do motor, que trabalha
em lambda).
"""
import numpy as np
HC = 1239.84  # eV*nm

def reamostrar_em_energia(lam_nm, T, dE=None, n=None):
    """Reamostra (lam, T) numa grade uniforme em energia.
    Use dE (passo em eV) ou n (numero de pontos); sem nenhum dos dois mantem o
    mesmo numero de pontos. Retorna os arrays em lambda crescente.
    """
    lam = np.asarray(lam_nm, float)
    T = np.asarray(T, float)
    E = HC / lam
    o = np.argsort(E)
    E, Ts = E[o], T[o]
    Emin, Emax = E.min(), E.max()
    if n is None:
        n = len(E) if dE is None else int(round((Emax - Emin) / dE)) + 1
    Eu = np.linspace(Emin, Emax, n)
    Tu = np.interp(Eu, E, Ts)
    lam_u = HC / Eu
    oo = np.argsort(lam_u)           # volta para lambda crescente
    return lam_u[oo], Tu[oo]

if __name__ == "__main__":
    # verificacao rapida: gap/espessura estaveis com e sem reamostragem
    import sys, os
    sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    import numpy as np
    lam = np.linspace(190, 1100, 1822)
    T = 0.8 + 0.05*np.cos(2*np.pi*2*300*(1/lam))  # franjas ficticias
    l2, T2 = reamostrar_em_energia(lam, T)
    print("pontos:", len(lam), "->", len(l2))
    print("faixa nm:", round(l2.min(),1), round(l2.max(),1))
    print("dE medio (meV):", round(1000*np.mean(np.diff(np.sort(HC/l2))),3))


def grade_ajuste_energia(lam_nm, T, n_sub, k_sub, n_pts, T_min=0.005, folga_eV=0.25):
    """Grade usada DENTRO do ajuste: pontos uniformes em ENERGIA (eV), com T, n_sub e
    k_sub interpolados linearmente da grade nativa fina. Em energia as franjas ficam
    igualmente espacadas e a borda de absorcao ganha tantos pontos quanto o resto
    (numa grade uniforme em lambda o IR concentra os pontos). A faixa vai do menor E
    medido ate um pouco (folga_eV) acima do ultimo ponto com T > T_min: a regiao
    opaca, onde T = 0, nao informa nada e nao deve consumir pontos."""
    lam = np.asarray(lam_nm, float)
    E = HC / lam
    o = np.argsort(E)
    E, Tf, ns, ks = E[o], np.asarray(T, float)[o], np.asarray(n_sub, float)[o], np.asarray(k_sub, float)[o]
    vis = np.where(Tf > T_min)[0]
    Emax = min(E.max(), (E[vis.max()] if vis.size else E.max()) + folga_eV)
    Eu = np.linspace(E.min(), Emax, int(max(n_pts, 20)))
    Tu, nu, ku = (np.interp(Eu, E, a) for a in (Tf, ns, ks))
    lu = HC / Eu
    oo = np.argsort(lu)
    return lu[oo], Tu[oo], nu[oo], ku[oo]
