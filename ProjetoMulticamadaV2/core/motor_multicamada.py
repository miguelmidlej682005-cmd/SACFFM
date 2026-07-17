"""
motor_multicamada.py — Ajuste de EMPILHAMENTO (multicamada) a partir de uma
estrutura conhecida (materiais + ordem), para o montador de stack da GUI.

O pesquisador sabe a natureza da amostra: informa a sequencia de materiais (do
topo/ar para o substrato) e um chute de espessura por camada. As constantes
opticas vem da biblioteca editavel (data/biblioteca_materiais.json). O ajuste
deixa livres as ESPESSURAS (dentro da faixa de cada camada) e um pequeno fator
de escala de indice por camada (+-12%, para acomodar variacao real sem cair na
degenerescencia). Avaliacao de erro por regiao.

Fisica: matriz de transferencia corrigida (Abeles/Macleod) + cauda de Urbach.
"""

import os
import json
import numpy as np

from scipy.optimize import differential_evolution, least_squares
from core.physics import compute_complex_index

MODELO_PADRAO = 'Tauc-Lorentz (Semicondutor)'
REGIOES = [('borda', 350, 460), ('visivel', 460, 750), ('NIR', 750, 1100)]


def caminho_biblioteca():
    return os.path.join(os.path.dirname(__file__), '..', 'data', 'biblioteca_materiais.json')


def carregar_biblioteca(path=None):
    """Le a biblioteca de materiais (JSON). Retorna a lista de materiais."""
    if path is None:
        path = caminho_biblioteca()
    with open(path, encoding='utf-8') as f:
        d = json.load(f)
    return d.get('materiais', [])


def erro_por_regiao(lam, T_fit, T_exp):
    out = {}
    for nome, a, b in REGIOES:
        m = (lam >= a) & (lam < b)
        out[nome] = float(np.sqrt(np.mean((T_fit[m] * 100 - T_exp[m] * 100) ** 2))) if m.any() else float('nan')
    out['total'] = float(np.sqrt(np.mean((T_fit * 100 - T_exp * 100) ** 2)))
    return out


def _indice(lam, mat, n_scale=1.0):
    p = mat['params']
    model = mat.get('modelo', MODELO_PADRAO)
    nk = compute_complex_index(lam, model, p)
    ku = p.get('k_urbach', 0.0)
    if ku and ku > 0 and 'Tauc' in model and 'Egap' in p:
        E = 1239.84 / (lam + 1e-9)
        Eu = max(p.get('E_urbach', 0.1), 0.02)
        nk = nk.real + 1j * (nk.imag + ku * np.minimum(np.exp((E - p['Egap']) / Eu), 1.0))
    return nk.real * n_scale + 1j * nk.imag


def _tmm(lam, mats, ds, scs, n_sub, k_sub):
    n0 = 1.0
    ns = n_sub + 1j * k_sub
    M11 = np.ones_like(lam, dtype=complex); M12 = 0j * lam
    M21 = 0j * lam; M22 = np.ones_like(lam, dtype=complex)
    for mat, d, sc in zip(mats, ds, scs):
        nc = _indice(lam, mat, sc)
        nc = np.where(np.abs(nc) < 1e-9, 1e-9 + 0j, nc)
        phi = 2 * np.pi * nc * d / lam
        phi = phi.real + 1j * np.clip(phi.imag, None, 50.0)
        c = np.cos(phi); s = np.sin(phi)
        M11, M12, M21, M22 = (
            M11 * c + M12 * (-1j * nc * s),
            M11 * (-1j * s / nc) + M12 * c,
            M21 * c + M22 * (-1j * nc * s),
            M21 * (-1j * s / nc) + M22 * c,
        )
    B = M11 + M12 * ns
    C = M21 + M22 * ns
    den = n0 * B + C
    den = np.where(np.abs(den) < 1e-15, 1e-15, den)
    T_fs = np.abs(2 * n0 / den) ** 2 * np.real(ns) / n0
    R_fs = np.abs((n0 * B - C) / den) ** 2
    R_sa = np.abs((ns - 1) / (ns + 1)) ** 2
    dd = 1 - R_fs * R_sa
    dd = np.where(np.abs(dd) < 1e-9, 1e-9, dd)
    return np.nan_to_num(T_fs * (1 - R_sa) / dd)


def ajustar_multicamada(lam, T_film, n_sub, k_sub, camadas,
                        ajustar_indice=True, log=lambda s: None):
    """Ajusta um empilhamento conhecido.

    camadas: lista (topo->substrato) de dicts:
        {'material': <dict do material>, 'd0': espessura_inicial_nm, 'faixa': [lo, hi]}
    Retorna dict com espessuras, n_scale por camada, T_fit e erros por regiao.
    """
    lam = np.asarray(lam, float); T_film = np.asarray(T_film, float)
    n_sub = np.asarray(n_sub, float); k_sub = np.asarray(k_sub, float)
    mats = [c['material'] for c in camadas]
    nL = len(mats)
    # espessura NAO precisa ser conhecida: faixa (da biblioteca) define os limites;
    # o chute inicial e a media geometrica da faixa quando 'd0' nao e informado.
    faixa = [c.get('faixa') or [15.0, 1500.0] for c in camadas]
    d0 = [float(c['d0']) if c.get('d0') else float(np.sqrt(f[0] * f[1]))
          for c, f in zip(camadas, faixa)]
    win = 0.12 if ajustar_indice else 1e-3
    lo = [f[0] for f in faixa] + [1 - win] * nL
    hi = [f[1] for f in faixa] + [1 + win] * nL
    x0 = list(d0) + [1.0] * nL

    step = max(1, len(lam) // 120)
    ld, td = lam[::step], T_film[::step]
    nds, kds = n_sub[::step], k_sub[::step]

    def unpack(x):
        return list(x[:nL]), list(x[nL:])

    def obj(x):
        ds, scs = unpack(x)
        T = _tmm(ld, mats, ds, scs, nds, kds)
        return 1e9 if not np.all(np.isfinite(T)) else float(np.mean((T - td) ** 2))

    # sem chute de espessura, a busca precisa ser mais ampla (escala com nL)
    log(f"Ajustando empilhamento de {nL} camada(s) (espessuras desconhecidas)...")
    maxit = min(150, 45 + 25 * nL)
    res = differential_evolution(obj, bounds=list(zip(lo, hi)), maxiter=maxit,
                                 popsize=20, seed=1, polish=False, tol=1e-9)

    def resid(x):
        ds, scs = unpack(x)
        T = _tmm(ld, mats, ds, scs, nds, kds)
        e = T - td
        return np.where(np.isfinite(e), e, 1e6)

    try:
        rt = least_squares(resid, x0=res.x, bounds=(lo, hi), method='trf',
                           loss='soft_l1', max_nfev=1000)
        xb = rt.x
    except Exception:
        xb = res.x

    ds, scs = unpack(xb)
    T_fit = _tmm(lam, mats, ds, scs, n_sub, k_sub)
    camadas_nk = []
    for mat, sc in zip(mats, scs):
        nk = _indice(lam, mat, sc)
        camadas_nk.append((mat['nome'], nk.real, nk.imag))
    erros = erro_por_regiao(lam, T_fit, T_film)
    log("Empilhamento: " + " | ".join(f"{m['nome']}={d:.0f}nm"
                                       for m, d in zip(mats, ds))
        + f"  | RMS total={erros['total']:.1f}%T")
    return {'espessuras': ds, 'n_scale': scs, 'T_fit': T_fit,
            'erros': erros, 'materiais': [m['nome'] for m in mats],
            'camadas_nk': camadas_nk, 'lam': lam}


def ajustar_multicamada_melhor(lam, T_film, n_sub, k_sub, camadas, log=lambda s: None):
    """Testa o empilhamento COM e SEM o ajuste fino de indice e retorna o melhor
    (o usuario nao decide; o software escolhe o de menor erro total)."""
    log('Testando SEM ajuste fino de indice...')
    r_sem = ajustar_multicamada(lam, T_film, n_sub, k_sub, camadas, ajustar_indice=False, log=log)
    log('Testando COM ajuste fino de indice...')
    r_com = ajustar_multicamada(lam, T_film, n_sub, k_sub, camadas, ajustar_indice=True, log=log)
    usa_com = r_com['erros']['total'] <= r_sem['erros']['total']
    melhor = r_com if usa_com else r_sem
    outro = r_sem if usa_com else r_com
    melhor['ajuste_indice'] = usa_com
    log(f"Melhor: {'COM' if usa_com else 'SEM'} ajuste de indice "
        f"(RMS {melhor['erros']['total']:.1f}% vs {outro['erros']['total']:.1f}%)")
    return melhor


# ── Worker para a GUI ───────────────────────────────────────────────────────
try:
    from PyQt5.QtCore import QObject, pyqtSignal

    class MulticamadaWorker(QObject):
        log = pyqtSignal(str)
        terminado = pyqtSignal(dict)
        erro = pyqtSignal(str)

        def __init__(self, lam, T_film, n_sub, k_sub, camadas):
            super().__init__()
            self.lam, self.T_film = lam, T_film
            self.n_sub, self.k_sub = n_sub, k_sub
            self.camadas = camadas

        def run(self):
            try:
                r = ajustar_multicamada_melhor(self.lam, self.T_film, self.n_sub,
                                               self.k_sub, self.camadas, log=self.log.emit)
                self.terminado.emit(r)
            except Exception as e:
                import traceback
                self.erro.emit(f"{e}\n{traceback.format_exc()}")
except ImportError:
    pass
