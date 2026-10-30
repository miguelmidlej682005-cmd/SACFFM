"""Identificabilidade da divisao de espessuras em bicamadas sinteticas.

Camada de topo: GaN da biblioteca do programa. Camada de baixo: o mesmo GaN com
o indice real multiplicado por (1 - c), c = contraste relativo de indice, com o
mesmo gap. Espessura total fixa D. Substrato: vidro medido (o de TM79).

Duas analises:
  crb_mapa  -> limite de Cramer-Rao para sigma(d1) num grid denso (c, f=d1/D),
               com os priors de ancoragem do programa (escala de n e Egap).
  caso_mc   -> ajuste completo pelo motor do programa (ajustar_multicamada) em
               espectros sinteticos com ruido, com e sem erro de calibracao.
"""
import os, sys, copy
import numpy as np

ROOT = os.environ.get("SACFFM_ROOT", "/home/claude/w/sw/ProjetoMulticamadaV2")
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
import core.motor_multicamada as MM
from core.preprocess import grade_ajuste_energia
from core.substrato import substrato_do_medido

# ---- material com indice escalado (harness de teste, nao altera o programa)
_indice_orig = MM._indice


def _indice_n_mult(lam, mat, n_scale=1.0, egap=None):
    """Indice do material com o fator extra n_mult (usado para criar a camada de baixo)."""
    return _indice_orig(lam, mat, n_scale * mat.get('n_mult', 1.0), egap)


MM._indice = _indice_n_mult

LIB = {m['nome']: m for m in MM.carregar_biblioteca()}
GAN = LIB['GaN (S_0_60)']
SIG_S, SIG_EG = MM.SIG_NSCALE, MM.SIG_EGAP     # 0,02 e 0,05 eV, como no programa


def material(base, n_mult=1.0, d_eg=0.0, nome=None):
    """Copia do material base com indice multiplicado por n_mult e gap deslocado de d_eg."""
    m = copy.deepcopy(base)
    m['n_mult'] = float(n_mult)
    m['params']['Egap'] = float(m['params']['Egap']) + d_eg
    m['nome'] = nome or f"{base['nome']} x{n_mult:.3f}"
    return m


def grade_e_substrato():
    """Grade de lambda e substrato medido (vidro da amostra TM79) usados nos testes."""
    sys.path.insert(0, '/home/claude/w/sw/teste_completo_2026-10-29/scripts')
    from common import load_stack
    lam, Tf, Ts = load_stack('TM79')
    m = (lam >= 300) & (lam <= 1100)
    lam = lam[m]; Ts = Ts[m]
    n, k = substrato_do_medido(lam, Ts / 100)
    return lam, n, k


def T_bicamada(lam, A, B, d1, d2, n_sub, k_sub, eg=None, s=(1.0, 1.0)):
    """T da bicamada A (topo) / B com espessuras d1, d2, sem rugosidade."""
    egs = eg if eg is not None else [A['params']['Egap'], B['params']['Egap']]
    return MM._tmm(lam, [A, B], [d1, d2], list(s), list(egs), n_sub, k_sub, 0.0)


def crb_sigma_d(lam, n_sub, k_sub, c, f, D, sig_T):
    """sigma(d1), sigma(d1+d2) pelo limite de Cramer-Rao com priors."""
    A = GAN; B = material(GAN, 1 - c)
    T0 = T_bicamada(lam, A, B, f * D, (1 - f) * D, n_sub, k_sub)
    ld, _, nds, kds = grade_ajuste_energia(lam, T0, n_sub, k_sub, 120)
    eg0 = [A['params']['Egap'], B['params']['Egap']]
    x0 = np.array([f * D, (1 - f) * D, 1.0, 1.0, eg0[0], eg0[1]])
    h = np.array([0.05, 0.05, 1e-4, 1e-4, 1e-4, 1e-4])

    def fT(x):
        """T na grade do ajuste em funcao de (d1, d2, s1, s2, Eg1, Eg2)."""
        return MM._tmm(ld, [A, B], list(x[:2]), list(x[2:4]), list(x[4:6]), nds, kds, 0.0)
    J = np.zeros((ld.size, 6))
    for i in range(6):
        xp = x0.copy(); xm = x0.copy(); xp[i] += h[i]; xm[i] -= h[i]
        J[:, i] = (fT(xp) - fT(xm)) / (2 * h[i])
    F = J.T @ J / sig_T ** 2 + np.diag([D ** -2, D ** -2, SIG_S ** -2, SIG_S ** -2, SIG_EG ** -2, SIG_EG ** -2])
    C = np.linalg.inv(F)
    g = np.array([1, 1, 0, 0, 0, 0.])
    return float(np.sqrt(C[0, 0])), float(np.sqrt(g @ C @ g))


def caso_mc(lam, n_sub, k_sub, c, f, D, sig_T, seed, erro_calib=False, B_base=None, nB=None):
    """Gera o espectro, soma ruido e roda o ajuste completo do programa."""
    A_true = GAN
    B_true = material(GAN, 1 - c) if B_base is None else material(B_base, 1.0)
    d1, d2 = f * D, (1 - f) * D
    T = T_bicamada(lam, A_true, B_true, d1, d2, n_sub, k_sub)
    rng = np.random.default_rng(seed)
    Tn = np.clip(T + rng.normal(0, sig_T, T.size), 0, 1)
    if erro_calib:
        # biblioteca com erro tipico de calibracao: indice +-1 % e gap +-0,03 eV
        A_lib = material(A_true, 1.01, +0.03, 'A_lib')
        B_lib = material(B_true, B_true['n_mult'] * 0.99, -0.03, 'B_lib')
    else:
        A_lib, B_lib = A_true, B_true
    cam = [{'material': A_lib, 'faixa': [20, 2000]}, {'material': B_lib, 'faixa': [20, 2000]}]
    r = MM.ajustar_multicamada(lam, Tn, n_sub, k_sub, cam)
    return {'c': c, 'f': f, 'D': D, 'sig_T': sig_T, 'seed': seed, 'erro_calib': erro_calib,
            'd_true': [d1, d2], 'd_fit': [float(x) for x in r['espessuras']],
            'rms': r['erros']['total'], 'sigma': r['rugosidade']}


def vies_linear(lam, n_sub, k_sub, c, f, D, sig_T, dn=0.01, deg=0.03):
    """Vies na divisao causado por erro de calibracao da biblioteca, na
    aproximacao linear (um passo de Gauss-Newton com os priors do programa).
    Verdade: A = GaN, B = GaN x (1-c). Biblioteca: A com indice +dn e gap +deg,
    B com indice -dn e gap -deg (erros opostos, o pior caso para o contraste)."""
    A = GAN; B = material(GAN, 1 - c)
    A_l = material(GAN, 1 + dn, +deg); B_l = material(GAN, (1 - c) * (1 - dn), -deg)
    T_true = T_bicamada(lam, A, B, f * D, (1 - f) * D, n_sub, k_sub)
    ld, td, nds, kds = grade_ajuste_energia(lam, T_true, n_sub, k_sub, 120)
    eg0 = [A_l['params']['Egap'], B_l['params']['Egap']]
    x0 = np.array([f * D, (1 - f) * D, 1.0, 1.0, eg0[0], eg0[1]])
    h = np.array([0.05, 0.05, 1e-4, 1e-4, 1e-4, 1e-4])

    def fT(x):
        return MM._tmm(ld, [A_l, B_l], list(x[:2]), list(x[2:4]), list(x[4:6]), nds, kds, 0.0)
    r0 = td - fT(x0)
    J = np.zeros((ld.size, 6))
    for i in range(6):
        xp = x0.copy(); xm = x0.copy(); xp[i] += h[i]; xm[i] -= h[i]
        J[:, i] = (fT(xp) - fT(xm)) / (2 * h[i])
    Pr = np.diag([D ** -2, D ** -2, SIG_S ** -2, SIG_S ** -2, SIG_EG ** -2, SIG_EG ** -2])
    dx = np.linalg.solve(J.T @ J / sig_T ** 2 + Pr, J.T @ r0 / sig_T ** 2)
    return float(dx[0]), float(dx[0] + dx[1]), float(np.sqrt(np.mean(r0 ** 2)))


def subcamadas(mat, d, g, N=6):
    """Camada com gradiente linear de indice n(z)=n[1+g(z/d-1/2)] em N subcamadas
    (mesma construcao do gradiente da monocamada no programa)."""
    base = mat.get('n_mult', 1.0)
    return ([material(mat, base * (1 + g * ((j + 0.5) / N - 0.5))) for j in range(N)], [d / N] * N)


def T_verdade(lam, c, f, D, n_sub, k_sub, g=0.0, sigma=0.0, B=None):
    """Espectro 'verdadeiro' da bicamada, opcionalmente com gradiente de indice g
    e rugosidade sigma (erro de modelo que o ajuste nao inclui).
    """
    A = GAN; B = B or material(GAN, 1 - c)
    if g:
        ma, da = subcamadas(A, f * D, g); mb, db = subcamadas(B, (1 - f) * D, g)
        mats, ds = ma + mb, da + db
    else:
        mats, ds = [A, B], [f * D, (1 - f) * D]
    egs = [m['params']['Egap'] for m in mats]
    return MM._tmm(lam, mats, ds, [1.0] * len(mats), egs, n_sub, k_sub, sigma)


def vies_linear_T(lam, n_sub, k_sub, c, f, D, sig_T, T_true, B=None):
    """Um passo de Gauss-Newton (com priors) a partir da verdade, com o modelo de
    camadas homogeneas da biblioteca; devolve o deslocamento de d1 e de d1+d2."""
    A = GAN; B = B or material(GAN, 1 - c)
    ld, td, nds, kds = grade_ajuste_energia(lam, T_true, n_sub, k_sub, 120)
    eg0 = [A['params']['Egap'], B['params']['Egap']]
    x0 = np.array([f * D, (1 - f) * D, 1.0, 1.0, eg0[0], eg0[1]])
    h = np.array([0.05, 0.05, 1e-4, 1e-4, 1e-4, 1e-4])
    fT = lambda x: MM._tmm(ld, [A, B], list(x[:2]), list(x[2:4]), list(x[4:6]), nds, kds, 0.0)
    Pr = np.diag([D ** -2, D ** -2, SIG_S ** -2, SIG_S ** -2, SIG_EG ** -2, SIG_EG ** -2])
    x = x0.copy()
    for _ in range(8):   # Gauss-Newton iterado (nao so um passo)
        r0 = td - fT(x)
        J = np.zeros((ld.size, 6))
        for i in range(6):
            xp = x.copy(); xm = x.copy(); xp[i] += h[i]; xm[i] -= h[i]
            J[:, i] = (fT(xp) - fT(xm)) / (2 * h[i])
        prior_r = np.concatenate([[0, 0], (x[2:4] - 1) / SIG_S, (x[4:6] - np.array(eg0)) / SIG_EG])
        g_ = J.T @ r0 / sig_T ** 2 - Pr @ np.concatenate([[0, 0], x[2:] - x0[2:]])
        dx = np.linalg.solve(J.T @ J / sig_T ** 2 + Pr, g_)
        x = x + dx
        x[:2] = np.clip(x[:2], 5, 3 * D)
        if np.max(np.abs(dx[:2])) < 0.05:
            break
    rms = float(np.sqrt(np.mean((td - fT(x)) ** 2)))
    return float(x[0] - f * D), float(x[0] + x[1] - D), rms


def caso_mc2(lam, n_sub, k_sub, c, f, D, sig_T, seed, g=0.0, sigma=0.0, B_nome=None, B_lib_nome=None):
    """Ajuste completo (motor do programa) de uma bicamada sintetica. A verdade pode
    ter gradiente de indice (g) e nao uniformidade (sigma) que o modelo de
    camadas homogeneas nao tem. A biblioteca usada no ajuste e a dos materiais
    verdadeiros (calibracao perfeita)."""
    B = LIB[B_nome] if B_nome else material(GAN, 1 - c)
    T = T_verdade(lam, c, f, D, n_sub, k_sub, g=g, sigma=sigma, B=B)
    rng = np.random.default_rng(seed)
    Tn = np.clip(T + rng.normal(0, sig_T, T.size), 0, 1)
    B_lib = LIB[B_lib_nome] if B_lib_nome else B     # biblioteca com outro material = erro de calibracao
    cam = [{'material': GAN, 'faixa': [20, 2000]}, {'material': B_lib, 'faixa': [20, 2000]}]
    r = MM.ajustar_multicamada(lam, Tn, n_sub, k_sub, cam)
    return {'c': c, 'f': f, 'D': D, 'sig_T': sig_T, 'seed': seed, 'g': g, 'sigma_true': sigma,
            'B_lib': B_lib_nome,
            'B': B_nome or f'GaN x{1 - c:.3f}', 'd_true': [f * D, (1 - f) * D],
            'd_fit': [float(x) for x in r['espessuras']], 'rms': r['erros']['total'],
            'sigma_fit': r['rugosidade'], 'n_scale': [float(x) for x in r['n_scale']]}
