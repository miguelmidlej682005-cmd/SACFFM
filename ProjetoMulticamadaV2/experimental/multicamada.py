"""
multicamada.py — Ajuste de heteroestruturas (multicamadas) a partir do espectro
de transmitância, na melhor configuração encontrada nos experimentos.

Estratégia consolidada (ver multicamada_experimentos.md):
  1. Biblioteca de materiais: cada composição (GaN, AlGaN de cada fração de Al) é
     caracterizada UMA vez a partir de uma monocamada de referência (constantes
     ópticas do Tauc-Lorentz + Urbach).
  2. Para cada multicamada, a estrutura (sequência de materiais, do topo para o
     substrato) é conhecida. Ajustam-se, por camada: espessura, um fator de escala
     de índice `n_scale` (folga ±15%) e a amplitude de Urbach `k_urbach`; e um
     `E_urbach` por amostra.
  3. Objetivo com PESO por região (borda de absorção reforçada), avaliado por
     região (borda/visível/NIR), não só pelo erro total.

Limitações conhecidas (documentadas): empilhamentos de 4 camadas são degenerados
(vários mínimos equivalentes); o erro do NIR (~5% RMS) é um piso do modelo de
camadas coerentes com constantes emprestadas. Física da matriz de transferência
já corrigida (Abelès/Macleod) em core/physics.py.
"""

import os, sys
import numpy as np

_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
if _ROOT not in sys.path:
    sys.path.append(_ROOT)

from scipy.optimize import differential_evolution, least_squares
from core.physics import compute_complex_index

MODEL = 'Tauc-Lorentz (Semicondutor)'
REGIOES = [('borda', 350, 460), ('visivel', 460, 750), ('NIR', 750, 1100)]


# ── Leitura de dados ────────────────────────────────────────────────────────
def carregar_2col(path):
    """CSV λ(nm),%T com detecção de cabeçalho/delimitador e vírgula decimal."""
    linhas = open(path, encoding='utf-8', errors='ignore').readlines()
    delim, ini = ',', 0
    for i, ln in enumerate(linhas):
        s = ln.strip()
        if not s:
            continue
        for d in [',', '\t', ';', ' ']:
            p = s.split(d)
            if len(p) < 2:
                continue
            try:
                float(p[0].replace(',', '.'))
                delim, ini = d, i
                break
            except ValueError:
                continue
        else:
            continue
        break
    xs, ys = [], []
    for ln in linhas[ini:]:
        s = ln.strip()
        if not s:
            continue
        p = s.split(delim) if delim != ' ' else s.split()
        if len(p) < 2:
            continue
        try:
            xs.append(float(p[0].replace(',', '.')))
            ys.append(float(p[1].replace(',', '.')))
        except ValueError:
            continue
    d = np.column_stack([xs, ys])
    return d[d[:, 0].argsort()]


def carregar_multi(path):
    """CSV de multicamada: colunas hw(eV), %T_amostra, %T_substrato.
    Retorna (lam_nm, T_amostra[0-1], T_substrato[0-1]) ordenado por λ."""
    rows = []
    for ln in open(path, encoding='utf-8', errors='ignore'):
        p = ln.strip().split(',')
        if len(p) < 3:
            continue
        try:
            hw, ts, tb = float(p[0]), float(p[1]), float(p[2])
        except ValueError:
            continue
        rows.append((1239.84 / hw, ts / 100.0, tb / 100.0))
    a = np.array(rows)
    a = a[a[:, 0].argsort()]
    return a[:, 0], a[:, 1], a[:, 2]


def substrato_n(lam, T_percent):
    """Índice do substrato pela fórmula de 2 superfícies T = 4s/(s+1)²."""
    T = np.clip(T_percent, 0.02, 0.999)
    b = -(4.0 / T - 2.0)
    disc = np.clip(b ** 2 - 4.0, 0.0, None)
    return np.clip((-b + np.sqrt(disc)) / 2.0, 1.0, 4.0)


# ── Física ──────────────────────────────────────────────────────────────────
def indice(L, base, n_scale=1.0, k_urbach=None, E_urbach=None):
    """Índice complexo de um material (Tauc-Lorentz) com escala de índice e Urbach."""
    p = dict(base)
    nk = compute_complex_index(L, MODEL, p)
    ku = base.get('k_urbach', 0.0) if k_urbach is None else k_urbach
    Eu = base.get('E_urbach', 0.1) if E_urbach is None else E_urbach
    tail = 0.0
    if ku and ku > 0:
        E = 1239.84 / (L + 1e-9)
        tail = ku * np.minimum(np.exp((E - p['Egap']) / max(Eu, 0.02)), 1.0)
    return nk.real * n_scale + 1j * (nk.imag + tail)


def transmitancia(L, camadas, n_sub, k_sub):
    """Transmitância de um empilhamento coerente sobre substrato incoerente.
    camadas: lista de (base_params, espessura, n_scale, k_urbach, E_urbach)."""
    n0 = 1.0
    ns = n_sub + 1j * k_sub
    M11 = np.ones_like(L, dtype=complex); M12 = 0j * L
    M21 = 0j * L; M22 = np.ones_like(L, dtype=complex)
    for base, d, sc, ku, Eu in camadas:
        nc = indice(L, base, sc, ku, Eu)
        nc = np.where(np.abs(nc) < 1e-9, 1e-9 + 0j, nc)
        phi = 2 * np.pi * nc * d / L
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


def erro_por_regiao(lam, T_fit, T_exp):
    """RMS em %T por região espectral + total."""
    out = {}
    for nome, a, b in REGIOES:
        m = (lam >= a) & (lam < b)
        out[nome] = float(np.sqrt(np.mean((T_fit[m] * 100 - T_exp[m] * 100) ** 2))) if m.any() else float('nan')
    out['total'] = float(np.sqrt(np.mean((T_fit * 100 - T_exp * 100) ** 2)))
    return out


# ── Ajuste ──────────────────────────────────────────────────────────────────
def _pesos_regiao(lam, peso_borda=3.0):
    """Pesos por ponto: peso_borda na borda (350-460 nm), 1 no resto; media 1."""
    W = np.ones_like(lam)
    W[(lam >= 350) & (lam < 460)] = peso_borda
    return W / W.mean()


def ajustar_multicamada(lam, T_exp, n_sub, k_sub, materiais, d_iniciais,
                        peso_borda=3.0, janela_d=0.30, seed=1):
    """Ajusta uma multicamada.

    materiais   : lista de dicts de constantes ópticas base (uma por camada, topo→substrato)
    d_iniciais  : lista de espessuras iniciais (nm), uma por camada
    Retorna dict com espessuras, n_scale, k_urbach, T_fit e erros por região.
    """
    nL = len(materiais)
    #        d(nL)                       n_scale(nL)      k_urbach(nL)   E_urbach(1)
    lo = [max(15, g * (1 - janela_d)) for g in d_iniciais] + [0.85] * nL + [0.0] * nL + [0.05]
    hi = [g * (1 + janela_d) for g in d_iniciais] + [1.15] * nL + [0.35] * nL + [0.60]

    step = max(1, len(lam) // 110)
    ld, td = lam[::step], T_exp[::step]
    nds, kds = n_sub[::step], k_sub[::step]
    W = _pesos_regiao(ld, peso_borda)

    def unpack(x):
        """Separa x em espessuras, escalas de indice, k de Urbach por camada e E_urbach comum."""
        d = list(x[:nL]); sc = list(x[nL:2 * nL])
        ku = list(x[2 * nL:3 * nL]); Eu = x[3 * nL]
        return d, sc, ku, Eu

    def camadas(d, sc, ku, Eu):
        """Lista de tuplas (material, d, escala, k_urbach, E_urbach) aceita por transmitancia()."""
        return [(materiais[i], d[i], sc[i], ku[i], Eu) for i in range(nL)]

    def obj(x):
        """MSE ponderado por regiao, usado pela evolucao diferencial."""
        d, sc, ku, Eu = unpack(x)
        T = transmitancia(ld, camadas(d, sc, ku, Eu), nds, kds)
        if not np.all(np.isfinite(T)):
            return 1e9
        return float(np.average((T - td) ** 2, weights=W))

    res = differential_evolution(obj, bounds=list(zip(lo, hi)),
                                 maxiter=45, popsize=18, seed=seed,
                                 polish=False, tol=1e-9)

    def resid(x):
        """Residuos ponderados (raiz dos pesos) para o refino TRF."""
        d, sc, ku, Eu = unpack(x)
        T = transmitancia(ld, camadas(d, sc, ku, Eu), nds, kds)
        e = (T - td) * np.sqrt(W)
        return np.where(np.isfinite(e), e, 1e6)

    try:
        rt = least_squares(resid, x0=res.x, bounds=(lo, hi),
                           method='trf', loss='soft_l1', max_nfev=1200)
        xb = rt.x
    except Exception:
        xb = res.x

    d, sc, ku, Eu = unpack(xb)
    T_fit = transmitancia(lam, camadas(d, sc, ku, Eu), n_sub, k_sub)
    return {
        'espessuras': d, 'n_scale': sc, 'k_urbach': ku, 'E_urbach': Eu,
        'T_fit': T_fit, 'erros': erro_por_regiao(lam, T_fit, T_exp),
    }
