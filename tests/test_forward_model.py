"""Tests of the forward model (run with:  python -m pytest tests  in the program folder).

1. Analytic cases: zero-thickness layer, transparent film, quarter wave.
2. Comparison with the independent tmm package (S. Byrnes), if installed: stacks of
   1 to 4 absorbing layers on a thick, incoherent and absorbing substrate.
3. Numerical Kramers-Kronig of the direct model against the closed form of the Tauc-Lorentz.
"""
import os, sys
import numpy as np
import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
import core.multilayer_engine as MM
from core import fit_engine as MA
from core.physics import transfer_matrix_multilayer
from core.substrate import SUB_ESPESSURA_NM

LAM = np.linspace(300, 1100, 161)
LIB = {m['nome']: m for m in MM.carregar_biblioteca()}
MATS = [LIB['GaN (S_0_60)'], LIB['Al0.07Ga0.93N (S_75_90)'],
        LIB['Al0.25Ga0.75N (S_50_30)'], LIB['Al0.37Ga0.63N (S_75_30)']]
NS = np.full_like(LAM, 1.52)
KS = 1e-7 * np.exp((350 - LAM) / 20)          # glass with a UV cutoff


def _T_nu(ns):
    """T of a transparent bare-substrate slab with index ns (two faces)."""
    R = ((ns - 1) / (ns + 1)) ** 2
    return (1 - R) ** 2 / (1 - R ** 2)


def test_espessura_zero_e_substrato_nu():
    """A zero-thickness layer must give the transmittance of the bare substrate."""
    eg = [MATS[0]['params']['Egap']]
    T = MM._tmm_once(LAM, MATS[:1], [0.0], [1.0], eg, NS, 0 * LAM)
    assert np.max(np.abs(T - _T_nu(1.52))) < 1e-12


def test_quarto_de_onda_anula_reflexao():
    """A quarter-wave layer with n = sqrt(n_sub) cancels the reflection of the front face."""
    nq = np.sqrt(1.52); d = 550 / (4 * nq)
    orig = MM._indice
    MM._indice = lambda l, mat, s=1.0, e=None: nq + 0j * l
    try:
        T = MM._tmm_once(np.array([550.0]), MATS[:1], [d], [1.0], [3.0],
                         np.array([1.52]), np.array([0.0]))
    finally:
        MM._indice = orig
    R = ((1.52 - 1) / 2.52) ** 2
    assert abs(T[0] - (1 - R)) < 1e-12


def test_monocamada_igual_ao_empilhamento_de_uma_camada():
    """The single-layer engine and the stack engine must give the same T for one layer."""
    m = MATS[0]
    p = dict(m['params']); p['_modelo'] = m['modelo']; p['espessura'] = 400.0
    T1 = MA._T(LAM, p, NS, KS, 0.0)
    T2 = MM._tmm(LAM, [m], [400.0], [1.0], [m['params']['Egap']], NS, KS, 0.0)
    assert np.max(np.abs(T1 - T2)) < 1e-12


@pytest.mark.parametrize('nL', [1, 2, 3, 4])
def test_contra_tmm(nL):
    """Compare with the tmm package (coherent layers + incoherent substrate) for 1 to 4 layers."""
    tmm = pytest.importorskip('tmm')
    rng = np.random.default_rng(nL)
    ds = list(rng.uniform(30, 900, nL)); m = MATS[:nL]
    egs = [x['params']['Egap'] for x in m]
    T1 = MM._tmm_once(LAM, m, ds, [1.0] * nL, egs, NS, KS)
    ncs = [MM._indice(LAM, x, 1.0, e) for x, e in zip(m, egs)]
    T2 = np.array([tmm.inc_tmm('s', [1] + [nc[i] for nc in ncs] + [NS[i] + 1j * KS[i], 1],
                               [np.inf] + ds + [SUB_ESPESSURA_NM, np.inf],
                               ['i'] + ['c'] * nL + ['i', 'i'], 0, LAM[i])['T']
                   for i in range(LAM.size)])
    assert np.max(np.abs(T1 - T2)) < 1e-10
    # the old path (simulator) uses the same physics
    ll = [{'model': x['modelo'], 'params': dict(x['params'], espessura=d)} for x, d in zip(m, ds)]
    from core.physics import compute_complex_index
    T3 = transfer_matrix_multilayer(LAM, ll, NS, KS)
    ncs3 = [compute_complex_index(LAM, l['model'], l['params']) for l in ll]
    T4 = np.array([tmm.inc_tmm('s', [1] + [nc[i] for nc in ncs3] + [NS[i] + 1j * KS[i], 1],
                               [np.inf] + ds + [SUB_ESPESSURA_NM, np.inf],
                               ['i'] + ['c'] * nL + ['i', 'i'], 0, LAM[i])['T']
                   for i in range(LAM.size)])
    assert np.max(np.abs(T3 - T4)) < 1e-10


def test_kramers_kronig_numerico_contra_forma_fechada():
    """The numerical Kramers-Kronig routine of the direct model (fixed grid and
    pole subtraction) applied to the eps2 of the Tauc-Lorentz must reproduce the
    closed form of Jellison and Modine."""
    from core import physics as P
    E = np.linspace(1.2, 5.5, 120)
    A, E0, C, Eg, G, Emax = 100.0, 4.0, 2.0, 3.2, 0.01, 200.0
    fechado = P.dielectric_tauc_lorentz(E, A, E0, C, Eg).real

    def eps2_tl(x):
        """eps2 of the Tauc-Lorentz (same form as in core/physics.py)."""
        out = np.zeros_like(x)
        m = x > Eg
        out[m] = A * E0 * C * (x[m] - Eg) ** 2 / ((x[m] ** 2 - E0 ** 2) ** 2 + C ** 2 * x[m] ** 2) / x[m]
        return out
    xi, w, lo = P._grade_kk(Eg, G, Emax)
    f = xi * eps2_tl(xi); fE = E * eps2_tl(E)
    den = xi[None, :] ** 2 - E[:, None] ** 2
    with np.errstate(divide='ignore', invalid='ignore'):
        integ = np.where(np.abs(den) > 1e-12, (f[None, :] - fE[:, None]) / den, 0.0)
        pv = np.log(np.abs((Emax - E) * (lo + E) / ((Emax + E) * (lo - E)))) / (2 * E)
    numerico = (2 / np.pi) * (integ @ w + fE * np.nan_to_num(pv))
    assert np.max(np.abs(numerico - fechado)) < 1e-2 * np.max(np.abs(fechado))
