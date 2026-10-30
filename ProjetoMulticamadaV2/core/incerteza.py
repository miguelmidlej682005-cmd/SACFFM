"""incerteza.py - Covariancia e SVD do Jacobiano no ponto de ajuste
(monocamada e empilhamento).

Usa o mesmo modelo direto do programa (core.motor_ajuste._T e
core.motor_multicamada._tmm) e a mesma grade uniforme em energia do ajuste.
O Jacobiano e calculado por diferencas centrais. A variancia do ruido e
estimada pelos residuos (s^2 = RSS/(M-P)), entao as incertezas incluem o erro
de modelo que sobra no ajuste, tratado como se fosse ruido branco.
"""
import numpy as np

from core.preprocess import grade_ajuste_energia

N_GRADE_MONO = 90
N_GRADE_MULTI = 120


def jacobiano(f, x, passo_rel=1e-4, passo_abs=None):
    """Jacobiano de f em x por diferencas centrais. Passo relativo passo_rel
    (minimo 1 em modulo) ou absoluto por parametro (passo_abs).
    Retorna (f(x), J).
    """
    x = np.asarray(x, float)
    f0 = f(x)
    J = np.zeros((f0.size, x.size))
    for i in range(x.size):
        h = passo_rel * max(abs(x[i]), 1.0) if passo_abs is None else passo_abs[i]
        xp = x.copy(); xm = x.copy()
        xp[i] += h; xm[i] -= h
        J[:, i] = (f(xp) - f(xm)) / (2 * h)
    return f0, J


def covariancia(J, r, P_dados=None, M_dados=None):
    """s^2 (J^T J)^-1, com s^2 dos residuos de dados."""
    M = M_dados if M_dados is not None else J.shape[0]
    P = J.shape[1]
    rd = r[:M]
    s2 = float(np.sum(rd ** 2) / max(M - P, 1))
    JtJ = J.T @ J
    cov = s2 * np.linalg.pinv(JtJ, rcond=1e-14)
    return cov, s2


def inflacao_correlacao(rd):
    """Fator de inflacao para residuos correlacionados (AR(1)): com
    autocorrelacao rho no passo da grade, o numero efetivo de pontos
    independentes e M(1-rho)/(1+rho), e o desvio cresce por sqrt((1+rho)/(1-rho))."""
    rd = np.asarray(rd, float) - np.mean(rd)
    rho = float(np.sum(rd[1:] * rd[:-1]) / np.sum(rd * rd))
    rho = min(max(rho, 0.0), 0.95)
    return rho, float(np.sqrt((1 + rho) / (1 - rho)))


def svd_escalado(J, x, nomes):
    """SVD do Jacobiano em variaveis relativas (dx/x): valores singulares e
    vetores, para identificar as combinacoes mal determinadas."""
    esc = np.where(np.abs(x) > 1e-12, np.abs(x), 1.0)
    Js = J * esc[None, :]
    U, S, Vt = np.linalg.svd(Js, full_matrices=False)
    return S, Vt


# ---------------------------------------------------------------- monocamada
def nomes_mono(r):
    """Nomes dos parametros livres do ajuste de monocamada, na ordem do vetor x."""
    p = r['params']
    b = r['_busca']
    nomes = [('E0_pico' if k == 'E0_pico' else k) for k in b['keys']] + ['delta_d']
    if b['urbach']:
        nomes += ['k_urbach', 'E_urbach']
    if p.get('grad_n') is not None:
        nomes += ['grad_n']
    return nomes


def montar_mono(r):
    """Retorna (f_residuo, x0, nomes, extras) para o resultado de ajustar_auto."""
    p0 = dict(r['params'])
    nomes = nomes_mono(r)
    x0 = np.array([r['delta_d'] if k == 'delta_d' else p0[k] for k in nomes], float)

    def p_de(x):
        """Vetor x -> (dict de parametros, delta_d)."""
        p = dict(p0)
        dd = 0.0
        for k, v in zip(nomes, x):
            if k == 'delta_d':
                dd = v
            else:
                p[k] = v
        return p, dd
    return p_de, x0, nomes


def analisar_mono(lam, T, n_sub, k_sub, r):
    """Incerteza do ajuste de monocamada (resultado r de ajustar_auto).

    Calcula o Jacobiano na grade do ajuste, a covariancia, a SVD e as
    incertezas de d, n(633) e Egap de Tauc: as duas primeiras por propagacao
    linear e o gap por amostragem da normal multivariada (desvio robusto).
    """
    from core import motor_ajuste as MA
    p_de, x0, nomes = montar_mono(r)
    ld, td, nds, kds = grade_ajuste_energia(lam, T, n_sub, k_sub, N_GRADE_MONO)

    def res(x):
        """Residuo T_modelo - T_medido na grade uniforme em energia."""
        p, dd = p_de(x)
        return MA._T(ld, p, nds, kds, dd, 7) - td

    # delta_d em nm pode estar em 0 (fronteira). Passo absoluto pequeno.
    passos = np.array([1e-4 * max(abs(v), 1.0) for v in x0])
    if 'delta_d' in nomes:
        i = nomes.index('delta_d')
        x0 = x0.copy(); x0[i] = max(x0[i], 0.6)   # _T so aplica delta_d >= 0,5 nm
        passos[i] = 0.05
    r0, J = jacobiano(res, x0, passo_abs=passos)
    cov, s2 = covariancia(J, r0)
    sd = np.sqrt(np.clip(np.diag(cov), 0, None))
    corr = cov / np.outer(sd + 1e-300, sd + 1e-300)

    # grandezas derivadas por propagacao linear (metodo delta)
    def derivadas(x):
        """Grandezas derivadas que vao para o log: d, n(633) e Egap de Tauc."""
        p, dd = p_de(x)
        nk = MA._indice(lam, p)
        alpha = 4 * np.pi * nk.imag / (lam * 1e-7)
        Tfit = MA._T(lam, p, n_sub, k_sub, dd, 13)
        eg_t = MA.gap_tauc_direto(lam, alpha, Tfit)
        return np.array([p['espessura'], float(np.interp(633, lam, nk.real)),
                         np.nan if eg_t is None else eg_t])
    g0 = derivadas(x0)
    G = np.zeros((3, x0.size))
    for i in range(x0.size):
        h = passos[i] * 10
        xp = x0.copy(); xm = x0.copy(); xp[i] += h; xm[i] -= h
        G[:, i] = (derivadas(xp) - derivadas(xm)) / (2 * h)
    cov_g = G @ cov @ G.T
    sd_lin = np.sqrt(np.clip(np.diag(cov_g), 0, None))
    # O gap de Tauc vem de uma extrapolacao com escolha de janela (nao suave);
    # por isso as grandezas derivadas usam amostragem da normal multivariada.
    rng = np.random.default_rng(0)
    amos = rng.multivariate_normal(x0, cov, size=200, check_valid='ignore')
    vals = np.array([derivadas(xx) for xx in amos])
    med = np.nanmedian(vals, axis=0)
    mad = 1.4826 * np.nanmedian(np.abs(vals - med), axis=0)    # desvio robusto
    # d e n(633) sao suaves: propagacao linear; gap de Tauc: amostragem robusta
    sd_g = np.array([sd_lin[0], sd_lin[1], mad[2]])
    S, Vt = svd_escalado(J, x0, nomes)
    rho, inf = inflacao_correlacao(r0)
    return {'nomes': nomes, 'x': x0, 'sd': sd, 'corr': corr, 's_ruido': np.sqrt(s2),
            'rho': rho, 'inflacao': inf, 'deriv': g0, 'sd_deriv': sd_g, 'sd_deriv_lin': sd_lin, 'S': S, 'Vt': Vt, 'J': J, 'M': J.shape[0]}


# ------------------------------------------------------------- empilhamento
def analisar_multi(lam, T, n_sub, k_sub, r, priors=True):
    """priors=True inclui as linhas de ancoragem (escala de n e Egap) com os
    mesmos pesos do ajuste; priors=False usa so os dados."""
    from core import motor_multicamada as MM
    mats = r['mats']; nL = len(mats)
    ds = np.array(r['espessuras'], float); scs = np.array(r['n_scale'], float)
    egs = np.array(r['egaps'], float); sig = float(r['rugosidade'])
    eg_ref = np.array(r['egaps_ref'], float)
    nomes = [f'd{i+1}' for i in range(nL)] + [f's{i+1}' for i in range(nL)] + \
            [f'Eg{i+1}' for i in range(nL)]
    usa_sig = sig > 2e-3
    if usa_sig:
        nomes += ['sigma']
    x0 = np.concatenate([ds, scs, egs] + ([[sig]] if usa_sig else []))
    ld, td, nds, kds = grade_ajuste_energia(lam, T, n_sub, k_sub, N_GRADE_MULTI)
    M = ld.size

    def unpack(x):
        """Separa x em espessuras, escalas de n, Egaps e rugosidade."""
        return (list(x[:nL]), list(x[nL:2 * nL]), list(x[2 * nL:3 * nL]),
                float(x[3 * nL]) if usa_sig else 0.0)

    def res(x):
        """Residuo do empilhamento; com priors, inclui as linhas de ancoragem."""
        d, s, e, sg = unpack(x)
        rr = MM._tmm(ld, mats, d, s, e, nds, kds, sg, npts=7) - td
        if priors:
            pen = MM.W_REG * np.concatenate([(np.array(s) - 1) / MM.SIG_NSCALE,
                                             (np.array(e) - eg_ref) / MM.SIG_EGAP])
            rr = np.concatenate([rr, pen])
        return rr

    passos = np.array([0.05] * nL + [1e-4] * nL + [1e-4] * nL + ([1e-4] if usa_sig else []))
    r0, J = jacobiano(res, x0, passo_abs=passos)
    cov, s2 = covariancia(J, r0, M_dados=M)
    sd = np.sqrt(np.clip(np.diag(cov), 0, None))
    corr = cov / np.outer(sd + 1e-300, sd + 1e-300)
    # espessura total e espessura optica total
    n633 = np.array([float(np.interp(633, lam, MM._indice(lam, m, s, e).real))
                     for m, s, e in zip(mats, scs, egs)])
    gt = np.zeros(x0.size); gt[:nL] = 1.0
    sd_tot = float(np.sqrt(gt @ cov @ gt))
    go = np.zeros(x0.size); go[:nL] = n633
    sd_opt = float(np.sqrt(go @ cov @ go))
    S, Vt = svd_escalado(J, x0, nomes)
    # direcao mais mole restrita as espessuras (subbloco d da covariancia)
    cd = cov[:nL, :nL]
    w, V = np.linalg.eigh(cd)
    v_mole = V[:, -1] * np.sign(V[0, -1] if abs(V[0, -1]) > 1e-12 else 1)
    rho, inf = inflacao_correlacao(r0[:M])
    return {'nomes': nomes, 'x': x0, 'sd': sd, 'corr': corr, 's_ruido': np.sqrt(s2),
            'rho': rho, 'inflacao': inf, 'cov': cov, 'n633': n633, 'd_tot': ds.sum(), 'sd_tot': sd_tot,
            'opt_tot': float(n633 @ ds), 'sd_opt': sd_opt,
            'S': S, 'Vt': Vt, 'v_mole_d': v_mole, 'eig_d': w, 'M': M}


def resumo_mono(a):
    """Linhas de log com as incertezas (ja multiplicadas pelo fator de
    correlacao dos residuos)."""
    f = a['inflacao']
    d, n, eg = a['deriv']; sd, sn, se = a['sd_deriv'] * f
    linhas = [f"Incerteza estatistica (1 sigma, residuos correlacionados: fator {f:.1f}): "
              f"d = {d:.1f} +- {sd:.1f} nm | n(633) = {n:.3f} +- {sn:.3f}"
              + ("" if not np.isfinite(eg) else f" | Egap Tauc = {eg:.3f} +- {se:.3f} eV")]
    S = a['S']
    linhas.append(f"  SVD do Jacobiano: numero de condicao {S[0] / S[-1]:.0e}; "
                  "a direcao menos determinada envolve " +
                  ", ".join(k for k, v in sorted(zip(a['nomes'], a['Vt'][-1]), key=lambda t: -abs(t[1]))[:3]))
    return linhas


def resumo_multi(a, nL):
    """Linhas de log com as incertezas das espessuras (ja com o fator de
    correlacao), a espessura total e a direcao mais mole entre as espessuras.
    """
    f = a['inflacao']
    ds = a['x'][:nL]; sds = a['sd'][:nL] * f
    linhas = ["Incerteza estatistica (1 sigma, fator de correlacao %.1f): " % f
              + " | ".join(f"d{i + 1} = {d:.0f} +- {s:.0f} nm" for i, (d, s) in enumerate(zip(ds, sds)))
              + f" | total = {a['d_tot']:.0f} +- {a['sd_tot'] * f:.0f} nm"]
    if nL >= 2:
        linhas.append(f"  correlacao d1-d2 = {a['corr'][0, 1]:+.2f}; direcao mais mole das espessuras: "
                      + ", ".join(f"{v:+.2f}" for v in a['v_mole_d']))
    return linhas
