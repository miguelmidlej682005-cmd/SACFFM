"""uncertainty.py - Covariance and SVD of the Jacobian at the fit point
(single layer and stack).

Uses the same forward model as the program (core.fit_engine._T and
core.multilayer_engine._tmm) and the same energy-uniform grid as the fit.
The Jacobian is computed by central differences. The noise variance is
estimated from the residuals (s^2 = RSS/(M-P)), so the uncertainties include the
model error left in the fit, treated as if it were white noise.
"""
import numpy as np

from core.preprocess import grade_ajuste_energia

N_GRADE_MONO = 90
N_GRADE_MULTI = 120


def jacobiano(f, x, passo_rel=1e-4, passo_abs=None):
    """Jacobian of f at x by central differences. Relative step passo_rel
    (minimum 1 in absolute value) or absolute step per parameter (passo_abs).
    Returns (f(x), J).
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
    """s^2 (J^T J)^-1, with s^2 from the data residuals."""
    M = M_dados if M_dados is not None else J.shape[0]
    P = J.shape[1]
    rd = r[:M]
    s2 = float(np.sum(rd ** 2) / max(M - P, 1))
    JtJ = J.T @ J
    cov = s2 * np.linalg.pinv(JtJ, rcond=1e-14)
    return cov, s2


def inflacao_correlacao(rd):
    """Inflation factor for correlated residuals (AR(1)): with
    autocorrelation rho at the grid step, the effective number of independent
    points is M(1-rho)/(1+rho), and the deviation grows by sqrt((1+rho)/(1-rho))."""
    rd = np.asarray(rd, float) - np.mean(rd)
    rho = float(np.sum(rd[1:] * rd[:-1]) / np.sum(rd * rd))
    rho = min(max(rho, 0.0), 0.95)
    return rho, float(np.sqrt((1 + rho) / (1 - rho)))


def svd_escalado(J, x, nomes):
    """SVD of the Jacobian in relative variables (dx/x): singular values and
    vectors, to identify the poorly determined combinations."""
    esc = np.where(np.abs(x) > 1e-12, np.abs(x), 1.0)
    Js = J * esc[None, :]
    U, S, Vt = np.linalg.svd(Js, full_matrices=False)
    return S, Vt


# ---------------------------------------------------------------- monocamada
def nomes_mono(r):
    """Names of the free parameters of the single-layer fit, in the order of the vector x."""
    p = r['params']
    b = r['_busca']
    nomes = [('E0_pico' if k == 'E0_pico' else k) for k in b['keys']] + ['delta_d']
    if b['urbach']:
        nomes += ['k_urbach', 'E_urbach']
    if p.get('grad_n') is not None:
        nomes += ['grad_n']
    return nomes


def montar_mono(r):
    """Returns (f_residual, x0, names, extras) for the result of ajustar_auto."""
    p0 = dict(r['params'])
    nomes = nomes_mono(r)
    x0 = np.array([r['delta_d'] if k == 'delta_d' else p0[k] for k in nomes], float)

    def p_de(x):
        """Vector x -> (parameter dict, delta_d)."""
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
    """Uncertainty of the single-layer fit (result r of ajustar_auto).

    Computes the Jacobian on the fit grid, the covariance, the SVD and the
    uncertainties of d, n(633) and the Tauc Egap: the first two by linear
    propagation and the gap by sampling the multivariate normal (robust deviation).
    """
    from core import fit_engine as MA
    p_de, x0, nomes = montar_mono(r)
    ld, td, nds, kds = grade_ajuste_energia(lam, T, n_sub, k_sub, N_GRADE_MONO)

    def res(x):
        """Residual T_model - T_measured on the energy-uniform grid."""
        p, dd = p_de(x)
        return MA._T(ld, p, nds, kds, dd, 7) - td

    # delta_d in nm may be at 0 (boundary). Small absolute step.
    passos = np.array([1e-4 * max(abs(v), 1.0) for v in x0])
    if 'delta_d' in nomes:
        i = nomes.index('delta_d')
        x0 = x0.copy(); x0[i] = max(x0[i], 0.6)   # _T only applies delta_d >= 0.5 nm
        passos[i] = 0.05
    r0, J = jacobiano(res, x0, passo_abs=passos)
    cov, s2 = covariancia(J, r0)
    sd = np.sqrt(np.clip(np.diag(cov), 0, None))
    corr = cov / np.outer(sd + 1e-300, sd + 1e-300)

    # derived quantities by linear propagation (delta method)
    def derivadas(x):
        """Derived quantities that go to the log: d, n(633) and Tauc Egap."""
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
    # The Tauc gap comes from an extrapolation with a choice of window (not smooth);
    # that is why the derived quantities use sampling of the multivariate normal.
    rng = np.random.default_rng(0)
    amos = rng.multivariate_normal(x0, cov, size=200, check_valid='ignore')
    vals = np.array([derivadas(xx) for xx in amos])
    med = np.nanmedian(vals, axis=0)
    mad = 1.4826 * np.nanmedian(np.abs(vals - med), axis=0)    # robust deviation
    # d and n(633) are smooth: linear propagation; Tauc gap: robust sampling
    sd_g = np.array([sd_lin[0], sd_lin[1], mad[2]])
    S, Vt = svd_escalado(J, x0, nomes)
    rho, inf = inflacao_correlacao(r0)
    return {'nomes': nomes, 'x': x0, 'sd': sd, 'corr': corr, 's_ruido': np.sqrt(s2),
            'rho': rho, 'inflacao': inf, 'deriv': g0, 'sd_deriv': sd_g, 'sd_deriv_lin': sd_lin, 'S': S, 'Vt': Vt, 'J': J, 'M': J.shape[0]}


# ------------------------------------------------------------- empilhamento
def analisar_multi(lam, T, n_sub, k_sub, r, priors=True):
    """priors=True includes the anchoring rows (n scale and Egap) with the
    same weights as the fit; priors=False uses only the data."""
    from core import multilayer_engine as MM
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
        """Split x into thicknesses, n scales, Egaps and roughness."""
        return (list(x[:nL]), list(x[nL:2 * nL]), list(x[2 * nL:3 * nL]),
                float(x[3 * nL]) if usa_sig else 0.0)

    def res(x):
        """Residual of the stack; with priors, includes the anchoring rows."""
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
    # total thickness and total optical thickness
    n633 = np.array([float(np.interp(633, lam, MM._indice(lam, m, s, e).real))
                     for m, s, e in zip(mats, scs, egs)])
    gt = np.zeros(x0.size); gt[:nL] = 1.0
    sd_tot = float(np.sqrt(gt @ cov @ gt))
    go = np.zeros(x0.size); go[:nL] = n633
    sd_opt = float(np.sqrt(go @ cov @ go))
    S, Vt = svd_escalado(J, x0, nomes)
    # softest direction restricted to the thicknesses (d sub-block of the covariance)
    cd = cov[:nL, :nL]
    w, V = np.linalg.eigh(cd)
    v_mole = V[:, -1] * np.sign(V[0, -1] if abs(V[0, -1]) > 1e-12 else 1)
    rho, inf = inflacao_correlacao(r0[:M])
    return {'nomes': nomes, 'x': x0, 'sd': sd, 'corr': corr, 's_ruido': np.sqrt(s2),
            'rho': rho, 'inflacao': inf, 'cov': cov, 'n633': n633, 'd_tot': ds.sum(), 'sd_tot': sd_tot,
            'opt_tot': float(n633 @ ds), 'sd_opt': sd_opt,
            'S': S, 'Vt': Vt, 'v_mole_d': v_mole, 'eig_d': w, 'M': M}


def resumo_mono(a):
    """Log lines with the uncertainties (already multiplied by the
    residual-correlation factor)."""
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
    """Log lines with the uncertainties of the thicknesses (already with the
    correlation factor), the total thickness and the softest direction among the thicknesses.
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
