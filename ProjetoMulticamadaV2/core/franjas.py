"""
franjas.py - Espessura optica total a partir do espacamento das franjas (sem modelo).

As franjas de interferencia sao periodicas em energia. Entre extremos consecutivos
(maximo->minimo) a fase muda de pi, e o espacamento em energia vale
    dE_ext = hc / (4 n_g d),
onde n_g = n - lambda*dn/dlambda e o indice de GRUPO (nao o indice n). Ajustando uma
reta a posicao dos extremos em funcao da ordem, obtem-se n_g*d total do filme (ou do
empilhamento), sem depender de biblioteca, modelo de dispersao ou otimizador.
Usado como restricao fisica no ajuste de multicamadas (impede solucoes com ordem de
franja errada ou camadas gigantes cujo efeito a rugosidade "borra").
"""
import numpy as np
from scipy.signal import find_peaks, savgol_filter

HC = 1239.84


def ng_d_franjas(lam, T, tau_sub=None, E_max=3.0, min_ext=4):
    """Retorna (ng_d [nm], lam0 [nm], n_extremos) ou (None, None, n) se nao ha franjas.
    Usa so a regiao transparente: abaixo de E_max, longe da borda do filme e onde o
    substrato transmite (tau >= 0,8)."""
    lam = np.asarray(lam, float); T = np.asarray(T, float)
    E = HC / lam; o = np.argsort(E); E, T = E[o], T[o]
    ok = E < E_max
    if tau_sub is not None:
        ok &= np.asarray(tau_sub, float)[o] >= 0.8
    # longe da borda do filme: para antes de T cair abaixo de 40% do maximo
    Tm = T[ok].max() if ok.any() else T.max()
    queda = np.where(ok & (T < 0.4 * Tm))[0]
    if queda.size:
        ok &= E < E[queda[0]] - 0.15
    e, t = E[ok], T[ok]
    if e.size < 30:
        return None, None, 0
    if t.size > 21:
        t = savgol_filter(t, 11 if t.size > 50 else 7, 2)
    amp = np.ptp(t)
    pk, _ = find_peaks(t, prominence=max(0.004, 0.08 * amp))
    vl, _ = find_peaks(-t, prominence=max(0.004, 0.08 * amp))
    ext = np.sort(np.concatenate([e[pk], e[vl]]))
    if ext.size < min_ext:
        return None, None, int(ext.size)
    m = np.arange(ext.size)
    s = np.polyfit(m, ext, 1)[0]          # eV por meio periodo
    if s <= 0:
        return None, None, int(ext.size)
    return float(HC / (4.0 * s)), float(HC / ext.mean()), int(ext.size)


def ng_em(lam0, n_func):
    """Indice de grupo em lam0 a partir de uma funcao n(lam) (diferenca finita)."""
    h = 2.0
    n0 = float(n_func(np.array([lam0]))[0])
    dn = float(n_func(np.array([lam0 + h]))[0] - n_func(np.array([lam0 - h]))[0]) / (2 * h)
    return n0 - lam0 * dn
