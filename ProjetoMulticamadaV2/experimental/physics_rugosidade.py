"""
physics_rugosidade.py — Modelo de transmissão EXPERIMENTAL com amortecimento de franjas.

Adiciona ao modelo padrão (core/physics.py) dois mecanismos que faltavam para
reproduzir espectros reais como o TM36:

  1. RUGOSIDADE DE SUPERFÍCIE via camada EMA de Bruggeman (mistura filme + ar
     no topo). Suaviza a transição de índice ar→filme e reduz a reflexão da
     interface, amortecendo a profundidade das franjas.

  2. NÃO-UNIFORMIDADE DE ESPESSURA (Δd). A espessura varia na área iluminada;
     integrando T sobre uma distribuição de espessuras, as franjas se "lavam"
     — mecanismo clássico tratado por Swanepoel.

Motivação: alimentando a matriz de transferência padrão com o n, k e d do
gabarito do TM36, as franjas saíam profundas demais (mínimo ~35%) contra o
experimental (~67%). A reflexão ar→filme (n salta de 1 para ~2.3) é forte;
estes dois efeitos a amortecem.

NÃO é usado pelo app principal — é um laboratório para experimentar modelos.
"""

import numpy as np
import sys, os

# Permite importar o core do app quando rodado de dentro de experimental/
_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
if _ROOT not in sys.path:
    sys.path.append(_ROOT)

from core.physics import compute_complex_index


def indice_com_urbach(L, model, params):
    """Índice complexo do filme com cauda de Urbach adicionada a k.

    Abaixo do gap, materiais reais têm absorção exponencial (cauda de Urbach)
    em vez de k=0. Sem isso, o modelo mantém franjas espúrias na borda de
    absorção (~350-450nm). Adiciona-se:
        k_urbach(E) = k_u * min(exp((E - Egap)/Eu), 1)
    (decai abaixo do gap; satura em k_u no/acima do gap).
    Parâmetros no dict: 'k_urbach' (amplitude) e 'E_urbach' (energia de Urbach, eV).
    """
    nk = compute_complex_index(L, model, params)
    ku = params.get('k_urbach', 0.0)
    if ku and ku > 0:
        E = 1239.84 / (L + 1e-9)
        Eg = params.get('Egap', 3.5)
        Eu = max(params.get('E_urbach', 0.1), 0.02)
        tail = ku * np.minimum(np.exp((E - Eg) / Eu), 1.0)
        nk = nk.real + 1j * (nk.imag + tail)
    return nk


def bruggeman_ema(n_film, f_void=0.5):
    """Índice efetivo (complexo) de uma mistura filme+ar pela EMA de Bruggeman.

    Resolve  fa·(ea-ee)/(ea+2ee) + fv·(ev-ee)/(ev+2ee) = 0  para ee,
    com ea = n_film², ev = 1 (ar), fv = f_void, fa = 1-f_void.
    f_void = 0  → retorna o próprio n_film (sem rugosidade).
    """
    ea = n_film ** 2
    ev = 1.0 + 0j
    fa = 1.0 - f_void
    fv = f_void
    b = (3 * fa - 1) * ea + (3 * fv - 1) * ev
    raiz = np.sqrt(b ** 2 + 8 * ea * ev)
    ee = (b + raiz) / 4.0
    # escolhe a raiz fisicamente passiva (Im >= 0)
    ee = np.where(ee.imag < 0, (b - raiz) / 4.0, ee)
    return np.sqrt(ee)


def _tmm(L, n_complex, d, n_sub, k_sub):
    """Matriz de transferência de uma única camada (idêntica ao core)."""
    n0 = 1.0
    phi = 2 * np.pi * n_complex * d / L
    phi = phi.real + 1j * np.clip(phi.imag, None, 50.0)
    c = np.cos(phi); s = np.sin(phi)
    M11, M12, M21, M22 = c, -1j * s / n_complex, -1j * n_complex * s, c
    return _finish(L, M11, M12, M21, M22, n_sub, k_sub)


def _tmm_two(L, n1, d1, n2, d2, n_sub, k_sub):
    """Matriz de transferência de duas camadas (rugosidade + filme)."""
    n0 = 1.0
    def mat(nc, d):
        """Matriz caracteristica 2x2 de uma camada (indice nc, espessura d)."""
        phi = 2 * np.pi * nc * d / L
        phi = phi.real + 1j * np.clip(phi.imag, None, 50.0)
        c = np.cos(phi); s = np.sin(phi)
        return c, -1j * s / nc, -1j * nc * s, c
    a11, a12, a21, a22 = mat(n1, d1)
    b11, b12, b21, b22 = mat(n2, d2)
    M11 = a11 * b11 + a12 * b21
    M12 = a11 * b12 + a12 * b22
    M21 = a21 * b11 + a22 * b21
    M22 = a21 * b12 + a22 * b22
    return _finish(L, M11, M12, M21, M22, n_sub, k_sub)


def _finish(L, M11, M12, M21, M22, n_sub, k_sub):
    """Fecha o cálculo de T com correção incoerente do verso do substrato."""
    n0 = 1.0
    ns = n_sub + 1j * k_sub
    # Formulacao padrao Abeles/Macleod: [B;C] = M[1; ns]; T = 4 n0 Re(ns)/|n0 B + C|^2.
    B = M11 + M12 * ns
    C = M21 + M22 * ns
    den = n0 * B + C
    den = np.where(np.abs(den) < 1e-15, 1e-15, den)
    t = 2 * n0 / den
    T_fs = np.abs(t) ** 2 * np.real(ns) / n0
    R_fs = np.abs((n0 * B - C) / den) ** 2
    R_sa = np.abs((ns - 1) / (ns + 1)) ** 2
    df = 1 - R_fs * R_sa
    df = np.where(np.abs(df) < 1e-9, 1e-9, df)
    T = (T_fs * (1 - R_sa)) / df
    return np.nan_to_num(T, nan=0.0, posinf=0.0, neginf=0.0)


def transmissao_rugosa(L, model, params, n_sub, k_sub,
                       rugosidade=0.0, delta_d=0.0, f_void=0.5, n_pontos=7):
    """Transmitância do filme com rugosidade EMA e espalhamento de espessura.

    Parameters
    ----------
    L           : array de comprimentos de onda (nm)
    model       : nome do modelo óptico (ex.: 'Tauc-Lorentz (Semicondutor)')
    params      : dict de parâmetros do filme (inclui 'espessura')
    n_sub,k_sub : índice/absorção do substrato (arrays)
    rugosidade  : espessura da camada de rugosidade EMA (nm). 0 = sem rugosidade.
    delta_d     : semi-largura da distribuição de espessura (nm). 0 = uniforme.
    f_void      : fração de vazio na camada de rugosidade (0.5 = padrão).
    n_pontos    : nº de espessuras na média (para delta_d > 0).
    """
    d = params['espessura']
    n_film = indice_com_urbach(L, model, params)

    def _uma(d_i):
        """T para uma espessura d_i, com ou sem a camada EMA de rugosidade no topo."""
        if rugosidade > 0.5:
            n_rug = bruggeman_ema(n_film, f_void)
            return _tmm_two(L, n_rug, rugosidade, n_film, d_i, n_sub, k_sub)
        return _tmm(L, n_film, d_i, n_sub, k_sub)

    if delta_d < 0.5:
        return _uma(d)

    offs = np.linspace(-delta_d, delta_d, n_pontos)
    w = np.exp(-(offs / (delta_d / 1.5)) ** 2)
    w /= w.sum()
    T = np.zeros_like(L)
    for off, wi in zip(offs, w):
        T += wi * _uma(d + off)
    return T


def substrato_n_2superficies(lam, T_percent):
    """Índice do substrato pela fórmula de LÂMINA com 2 superfícies (sem absorção):
        T = 2n/(n²+1)  =>  n = (1 + sqrt(1 - T²)) / T
    (A versão anterior usava 4s/(s+1)², que é de UMA superfície e inflava o n.)
    Atenção: se o substrato tiver perda (ex.: T cai no NIR), esta inversão
    atribui a perda ao índice. Para vidro, prefira um n constante ~1.5.
    """
    T = np.clip(T_percent / 100.0, 0.02, 0.999)
    n = (1.0 + np.sqrt(np.clip(1.0 - T ** 2, 0.0, None))) / T
    return np.clip(n, 1.0, 4.0)
