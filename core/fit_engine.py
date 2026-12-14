"""
fit_engine.py — Single-layer fitting engine of the current interface.

Brings together, in one place and working on ARRAYS (not files), the pipeline
validated in the experiments:
  - corrected transfer-matrix physics (Abelès/Macleod),
  - Swanepoel pre-analysis (initial guess of thickness, index and Egap),
  - index anchored to the n from the fringes and Egap anchored to the edge,
  - Urbach tail (exponential absorption below the gap),
  - bounded thickness spread Δd (avoids "smooth" fits),
  - error evaluated PER REGION (edge / visible / NIR), not only the total.

Direct (headless) use:
    r = ajustar_monocamada(lam, T_film, n_sub, k_sub)
    r['T_fit'], r['n'], r['k'], r['alpha'], r['params'], r['erros']

For the GUI there is the worker MotorWorker (QThread-friendly).
"""

import os, sys
import numpy as np

_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
if _ROOT not in sys.path:
    sys.path.append(_ROOT)

from scipy.optimize import differential_evolution, least_squares
from core.physics import compute_complex_index
from core.pre_analysis import estimate_initial_params, estimate_egap
from core.substrate import tau as _tau_sub
from core.preprocess import grade_ajuste_energia
from data.materials import MODEL_CONFIGS

MODELO = 'Tauc-Lorentz (Semicondutor)'
REGIOES = [('borda', 350, 460), ('visivel', 460, 750), ('NIR', 750, 1100)]

# Physical ceiling for k: keeps alpha/k from blowing up in the UV (e.g. Cauchy
# without a gap has an exponential k). Above the edge the film is already opaque
# (T~0), so capping does not affect the fit; it only keeps non-physical values
# from reaching the user.
K_MAX = 2.5
# Weight of the soft penalty on k (Occam): among equivalent fits, prefer the
# SMALLEST absorption consistent with the data -> reduces the exaggerated alpha
# peak at the edge (where T is saturated and alpha is poorly constrained).
W_K = 3.0e-4

# Drude term (free electrons) in the Tauc-Lorentz. For undoped nitrides
# (GaN/AlGaN) there are no free carriers in the measured range; leaving Drude
# free only let the fit "bend" the infrared baseline with a term that has no
# physical meaning. Off by default; turn it on for conducting materials.
USAR_DRUDE = False

# Search window for Egap. The pre-analysis estimate (ee) is the 10% T edge
# PLUS 0.2 eV; the old window (ee +/- 0.2) only went from the edge upwards and
# trapped the gap at the lower bound (e.g. GaN at 3.503 eV, reference ~3.37). The
# window is now CENTRED on the measured edge (ee - 0.2), +/- 0.25 eV. It is kept
# narrow on purpose: the Tauc-Lorentz Egap correlates with the broadening C and,
# left free, slides to non-physical values.
EG_ABAIXO, EG_ACIMA = 0.80, 0.05
EG_ACIMA_DIRETO = 0.35

# Tauc-Lorentz: the oscillator peak (E0) must stay ABOVE the gap. Without this
# the fit once put E0 below Egap. E0 is now searched as
# E0 = Egap + dE0, with dE0 in this range (eV).
DE0_MIN, DE0_MAX = 0.3, 8.0

# Seeds of the global search per model (the best refinement is kept).
N_SEMENTES = 3

# Relative margin to consider that a parameter has "hit" the search bound.
TOL_LIMITE = 0.01


def parametros_no_limite(valores, lo, hi, nomes, so_superior=()):
    """List the parameters that ended up against a search bound.
    A parameter at the bound was not determined by the data: its value is set
    by the range, not measured. For parameters whose lower bound means
    'absent' (roughness, Urbach tail), only the upper bound counts."""
    out = []
    for v, a, b, nm in zip(valores, lo, hi, nomes):
        span = b - a
        if span <= 0:
            continue
        if v >= b - TOL_LIMITE * span:
            out.append(f"{nm} (maximo {b:g})")
        elif nm not in so_superior and v <= a + TOL_LIMITE * span:
            out.append(f"{nm} (minimo {a:g})")
    return out


def gap_tauc_direto(lam, alpha, T_fit, T_min=0.02, alpha_min=1e4, largura=0.15):
    """Tauc gap for a direct transition: extrapolates the steepest stretch of
    (alpha*E)^2 vs E down to the E axis. This is the definition used in the GaN/AlGaN
    literature, comparable to published values. Uses only the region where the data
    constrain alpha (alpha >= 1e4 cm^-1 and fitted T >= 2%, i.e. before the film
    becomes opaque). Returns None if there is not enough of such a stretch."""
    E = 1239.84 / np.asarray(lam, float)
    o = np.argsort(E)
    E, a, Tf = E[o], np.asarray(alpha, float)[o], np.asarray(T_fit, float)[o]
    m = (a >= alpha_min) & (Tf >= T_min)
    if m.sum() < 6:
        return None
    Em, y = E[m], (a[m] * E[m]) ** 2
    melhor = None
    for i in range(len(Em) - 5):
        j = i + 6
        while j <= len(Em) and Em[j - 1] - Em[i] < largura:
            j += 1
        if j - i < 5:
            continue
        inc, lin = np.polyfit(Em[i:j], y[i:j], 1)
        if inc > 0 and (melhor is None or inc > melhor[0]):
            melhor = (inc, lin)
    return None if melhor is None else float(-melhor[1] / melhor[0])


def energia_e04(lam, alpha):
    """Optical gap E04: energy at which alpha = 1e4 cm^-1. Usual definition for
    thin films, independent of the model parameters. None if outside the range."""
    E = 1239.84 / np.asarray(lam, float)
    a = np.asarray(alpha, float)
    o = np.argsort(E); E, a = E[o], a[o]
    acima = np.where(a >= 1e4)[0]
    if len(acima) == 0 or acima[0] == 0:
        return None
    i = acima[0]
    la, lb = np.log10(max(a[i - 1], 1e-12)), np.log10(a[i])
    if lb == la:
        return float(E[i])
    return float(E[i - 1] + (4.0 - la) / (lb - la) * (E[i] - E[i - 1]))


def _indice(lam, p):
    """Complex index of the material. Model in p['_modelo'] (default Tauc-Lorentz).
    The Urbach tail below the gap applies only to the Tauc-Lorentz."""
    model = p.get('_modelo', MODELO)
    nk = compute_complex_index(lam, model, p)
    ku = p.get('k_urbach', 0.0)
    if ku and ku > 0 and 'Tauc' in model and 'Egap' in p:
        E = 1239.84 / (lam + 1e-9)
        Eu = max(p.get('E_urbach', 0.1), 0.02)
        # SYMMETRIC broadening of the edge (disorder widens the edge on both sides of
        # Egap) that DECAYS in the UV — without the spurious ~1/lam background that the
        # old version (constant k_urbach above the gap) created, inflating alpha. Keeps
        # alpha physical and recovers the edge fit that the below-gap-only tail lost.
        # SMOOTH tail around Eg: ku/cosh((E-Eg)/Eu). The previous form,
        # ku*exp(-|E-Eg|/Eu), has a kink (discontinuous derivative) at Eg and produced an
        # artificial 'spike' in T, k and alpha just below the gap. Same amplitude at Eg,
        # same exponential decay on both sides far from Eg.
        # (Change F) MONOTONIC tail: sigmoid ku/(1+exp(-(E-Eg)/Eu)). Below the gap it
        # decays as ku*exp((E-Eg)/Eu) (Urbach); above it saturates at ku. The form
        # ku/cosh(...) had its maximum AT Eg and, added to the slow (E-Eg)^2 onset of the
        # T-L, created a 'bump' in k/alpha just above the gap (seen in S_100_30).
        tail = ku / (1.0 + np.exp(-np.clip((E - p['Egap']) / Eu, -50, 50)))
        nk = nk.real + 1j * (nk.imag + tail)
    return nk.real + 1j * np.clip(nk.imag, 0.0, K_MAX)


N_SUBCAMADAS_GRAD = 6     # sublayers used for the index gradient
GRAD_MAX = 0.20           # maximum relative variation of n between top and bottom
GANHO_MIN_GRAD = 0.05     # the gradient is adopted only if the RMS drops by >= 5 %


def _T(lam, p, n_sub, k_sub, delta_d=0.0, n_pontos=9):
    """Transmittance of a film on a substrate, with optional Δd (spread)
    and an optional linear index gradient p['grad_n'] (film not homogeneous across
    the thickness: n(z) = n*(1 + g*(z/d - 1/2)), z = 0 at the air side)."""
    n0 = 1.0
    ns = n_sub + 1j * k_sub
    nc0 = _indice(lam, p)                       # the index does not depend on d
    nc0 = np.where(np.abs(nc0) < 1e-9, 1e-9 + 0j, nc0)
    g = p.get('grad_n')
    # (with 'grad_n' present, sublayers are used even at g = 0: the numerical
    # derivative of the optimizer must see the effect of g around zero)
    if g is not None:
        g = float(g)
        N = N_SUBCAMADAS_GRAD
        fat = [1 + g * ((j + 0.5) / N - 0.5) for j in range(N)]
    else:
        N, fat = 1, [1.0]
    R_sa = np.abs((ns - 1) / (ns + 1)) ** 2
    # thick, incoherent and ABSORBING substrate: tau = internal transmittance
    # (see core/substrate.py). tau = 1 reproduces the old formula.
    tq = _tau_sub(lam, k_sub)

    def _uma(d):
        """T of the film with ONE thickness d: product of the matrices of the N sublayers
        (index gradient) and an incoherent absorbing substrate (tau).
        """
        M11 = np.ones_like(lam, complex); M12 = np.zeros_like(M11)
        M21 = np.zeros_like(M11); M22 = np.ones_like(M11)
        # P = product in reverse order: stack seen from the substrate
        P11 = np.ones_like(lam, complex); P12 = np.zeros_like(M11)
        P21 = np.zeros_like(M11); P22 = np.ones_like(M11)
        for f in fat:
            nc = nc0.real * f + 1j * nc0.imag
            phi = 2 * np.pi * nc * (d / N) / lam
            phi = phi.real + 1j * np.clip(phi.imag, None, 50.0)
            c = np.cos(phi); s = np.sin(phi)
            a, b, cc, dd_ = c, -1j * s / nc, -1j * nc * s, c
            M11, M12, M21, M22 = (M11 * a + M12 * cc, M11 * b + M12 * dd_,
                                  M21 * a + M22 * cc, M21 * b + M22 * dd_)
            P11, P12, P21, P22 = (a * P11 + b * P21, a * P12 + b * P22,
                                  cc * P11 + dd_ * P21, cc * P12 + dd_ * P22)
        B = M11 + M12 * ns
        C = M21 + M22 * ns
        den = n0 * B + C
        den = np.where(np.abs(den) < 1e-15, 1e-15, den)
        T_fs = np.abs(2 * n0 / den) ** 2 * np.real(ns) / n0
        # reflection back at the rear face: reflectance of the stack seen from the
        # SUBSTRATE (R_sf), different from R_fs when the film absorbs
        Bp = P11 + P12 * n0
        Cp = P21 + P22 * n0
        dp = ns * Bp + Cp
        dp = np.where(np.abs(dp) < 1e-15, 1e-15, dp)
        R_sf = np.abs((ns * Bp - Cp) / dp) ** 2
        dd = 1 - R_sf * R_sa * tq ** 2
        dd = np.where(np.abs(dd) < 1e-9, 1e-9, dd)
        return np.nan_to_num(T_fs * tq * (1 - R_sa) / dd)

    d0 = p['espessura']
    if delta_d < 0.5:
        return _uma(d0)
    offs = np.linspace(-2 * delta_d, 2 * delta_d, n_pontos)
    w = np.exp(-(offs / delta_d) ** 2 / 2)
    w /= w.sum()
    T = np.zeros_like(lam)
    for o, wi in zip(offs, w):
        T += wi * _uma(d0 + o)
    return T


def erro_por_regiao(lam, T_fit, T_exp):
    """RMS in %T per region + total."""
    out = {}
    for nome, a, b in REGIOES:
        m = (lam >= a) & (lam < b)
        out[nome] = float(np.sqrt(np.mean((T_fit[m] * 100 - T_exp[m] * 100) ** 2))) if m.any() else float('nan')
    out['total'] = float(np.sqrt(np.mean((T_fit * 100 - T_exp * 100) ** 2)))
    return out


def ajustar_monocamada(lam, T_film, n_sub, k_sub, log=lambda s: None):
    """Fit a Tauc-Lorentz single layer. Returns a dict of results."""
    lam = np.asarray(lam, float)
    T_film = np.asarray(T_film, float)

    pre = estimate_initial_params(lam, T_film, np.clip(T_film * 0 + 0.92, 0, 1))
    if pre.get('n_at_fringes'):
        n_est = float(np.median(list(pre['n_at_fringes'].values())))
        ee = pre['egap_estimate']
        nd = pre['nd_optical'] or (n_est * (pre['d_estimate'] or 300.0))
        d_c = nd / n_est
        d_lo, d_hi = d_c * 0.55, d_c * 1.50
        log(f"Pre-analise: d~{pre['d_estimate']}nm | n~{n_est:.2f} | Egap~{ee}eV")
    else:
        ee = estimate_egap(lam, T_film)[0] or 3.7
        n_est = 2.35
        d_lo, d_hi = 40.0, 250.0
        log(f"Pre-analise sem franjas (filme fino): Egap~{ee}eV, d em [{d_lo:.0f},{d_hi:.0f}]nm")

    base = dict(permissiv_fundo=n_est ** 2, A=1.0, E0_pico=ee + 1.5, C_alarg=1.5,
                Egap=ee, fator_plasma=0.0, gama_colis=0.1, k_urbach=0.0, E_urbach=0.1)
    keys = ['permissiv_fundo', 'A', 'E0_pico', 'C_alarg', 'Egap', 'gama_colis']
    #        pf                        A    E0      C    Egap      gam   d      Δd    k_u   Eu
    lo = np.array([max(2.5, (n_est - 0.65) ** 2), 1, ee + 0.3, 0.1, ee - 0.20, 0.01, d_lo, 0.0, 0.0, 0.03])
    hi = np.array([(n_est + 0.50) ** 2,          150, ee + 6.0, 6.0, ee + 0.20, 1.0, d_hi, 18.0, 0.15, 0.60])

    def unpack(x):
        """Convert the optimizer vector x into the parameter dict and delta_d.
        Order of x: pf, A, E0, C, Egap, gama, d, delta_d, k_urbach, E_urbach.
        """
        p = dict(base)
        for i, k in enumerate(keys):
            p[k] = x[i]
        p['espessura'] = x[6]
        p['k_urbach'] = x[8]
        p['E_urbach'] = x[9]
        return p, x[7]

    # fit grid uniform in ENERGY (see core/preprocess.py)
    ld, td, nds, kds = grade_ajuste_energia(lam, T_film, n_sub, k_sub, 90)

    def obj(x):
        """Mean squared error on the energy grid (objective of the global search)."""
        p, dd = unpack(x)
        T = _T(ld, p, nds, kds, dd, 7)
        return 1e9 if not np.all(np.isfinite(T)) else float(np.mean((T - td) ** 2))

    log("Busca global (evolucao diferencial)...")
    res = differential_evolution(obj, bounds=list(zip(lo, hi)), maxiter=30,
                                 popsize=14, seed=1, polish=False, tol=1e-8)

    def resid(x):
        """Residuals T_model - T_measured for the local refinement (least_squares)."""
        p, dd = unpack(x)
        T = _T(ld, p, nds, kds, dd, 7)
        e = T - td
        return np.where(np.isfinite(e), e, 1e6)

    log("Refino local (TRF)...")
    try:
        rt = least_squares(resid, x0=res.x, bounds=(lo, hi), method='trf',
                           loss='soft_l1', max_nfev=600)
        xb = rt.x
    except Exception:
        xb = res.x

    p, dd = unpack(xb)
    T_fit = _T(lam, p, n_sub, k_sub, dd, 13)
    nk = _indice(lam, p)
    alpha = 4 * np.pi * nk.imag / (lam * 1e-7)   # cm^-1
    erros = erro_por_regiao(lam, T_fit, T_film)
    log(f"Concluido. d={p['espessura']:.0f}nm Egap={p['Egap']:.2f}eV "
        f"n(633)={np.interp(633, lam, nk.real):.2f} | RMS total={erros['total']:.1f}%T")

    return {
        'params': p, 'delta_d': dd,
        'T_fit': T_fit, 'n': nk.real, 'k': nk.imag, 'alpha': alpha,
        'erros': erros, 'lam': lam,
    }


# ── Automatic fit testing SEVERAL models ───────────────────────────────────
def _ajustar_modelo(lam, T_film, n_sub, k_sub, model, pre, log=lambda s: None,
                    progresso=lambda f: None):
    """Fit a single layer with ONE specific model (Cauchy/Tauc/Wemple/Drude).
    progresso(f) receives the completed fraction (0-1) at each seed of the global search."""
    cfg = MODEL_CONFIGS.get(model)
    if not cfg:
        return None
    if pre.get('n_at_fringes'):
        n_est = float(np.median(list(pre['n_at_fringes'].values())))
        ee = pre.get('egap_estimate') or 3.6
        nd = pre['nd_optical'] or (n_est * (pre['d_estimate'] or 300.0))
        d_c = nd / n_est
        d_lo, d_hi = d_c * 0.55, d_c * 1.5
        d0 = float(np.clip(pre.get('d_estimate') or d_c, d_lo, d_hi))
    else:
        ee = estimate_egap(lam, T_film)[0] or 3.7
        d_lo, d_hi = 40.0, 250.0
        d0 = 150.0

    base = {'_modelo': model}
    keys, lo, hi = [], [], []
    for (k, v, mn, mx) in cfg:
        base[k] = v
        if k in ('fator_plasma', 'gama_colis') and not USAR_DRUDE:
            if k == 'fator_plasma':
                base[k] = 0.0          # no free carriers (fixed, outside the search)
            continue
        keys.append(k)
        if k == 'espessura':
            lo.append(d_lo); hi.append(d_hi); base[k] = d0
        elif k == 'Egap':
            # in the direct model Egap is the CENTRE of the broadened edge (absorption
            # already starts ~2*Gamma below it), so it lies above the estimate from T
            acima = EG_ACIMA_DIRETO if 'direto' in model else EG_ACIMA
            lo.append(ee - EG_ABAIXO); hi.append(ee + acima); base[k] = ee
        else:
            lo.append(mn); hi.append(mx)
    # the direct model already has its own exponential tail (Gamma_borda)
    tem_urbach = 'Tauc' in model and 'direto' not in model
    if tem_urbach:
        base['k_urbach'] = 0.0; base['E_urbach'] = 0.1
    lo = list(lo) + [0.0] + ([0.0, 0.03] if tem_urbach else [])
    hi = list(hi) + [18.0] + ([0.15, 0.60] if tem_urbach else [])
    # ANCHORS the index base to the n of the envelope (Swanepoel). Prevents the
    # n<->d degeneracy: the model cannot 'invent' a wrong n to match a thickness
    # with the wrong fringe order (this was the cause of the wrong d in thick
    # films). Applied only when there are fringes (reliable n_env).
    if pre.get('n_at_fringes'):
        n_env = float(np.median(list(pre['n_at_fringes'].values())))
        if 'Cauchy' in model and 'A' in keys:
            i = keys.index('A'); lo[i], hi[i] = n_env - 0.25, n_env + 0.25
        if 'Tauc' in model and 'permissiv_fundo' in keys:
            i = keys.index('permissiv_fundo')
            # Floor eps_inf = 1: the oscillator also contributes to eps1 (KK), so
            # eps_inf is NOT n^2; anchoring it at (n-0.5)^2 kept it stuck at the minimum.
            lo[i], hi[i] = 1.0, (n_env + 0.4) ** 2
    # Cauchy: n = A + B/lam^2 + C/lam^4. With negative B or C the index can drop
    # below 1 (non-physical; e.g. n(633)=0.99 in a thin film without fringes).
    # Enforces normal dispersion and a floor for A.
    if 'Cauchy' in model:
        for kk, piso in (('A', 1.3), ('B', 0.0), ('C', 0.0)):
            if kk in keys:
                i = keys.index(kk)
                lo[i] = max(lo[i], piso)
                if hi[i] <= lo[i]:
                    hi[i] = lo[i] + 1e-3
                base[kk] = min(max(base[kk], lo[i]), hi[i])
    # Tauc-Lorentz: search E0 as an offset above the gap (E0 = Egap + dE0).
    e0_relativo = 'Tauc' in model and 'E0_pico' in keys and 'Egap' in keys
    if e0_relativo:
        i = keys.index('E0_pico')
        lo[i], hi[i] = DE0_MIN, DE0_MAX
        base['E0_pico'] = float(np.clip(base['E0_pico'] - ee, DE0_MIN, DE0_MAX))
    nK = len(keys)

    def unpack(x):
        """Build the model parameter dict from x. When e0_relativo,
        x holds E0 - Egap and here it is turned back into absolute E0. Returns (params, delta_d).
        """
        p = dict(base)
        for i, k in enumerate(keys):
            p[k] = x[i]
        if e0_relativo:
            p['E0_pico'] = p['Egap'] + p['E0_pico']
        dd = x[nK]
        if tem_urbach:
            p['k_urbach'] = x[nK + 1]; p['E_urbach'] = x[nK + 2]
        return p, dd

    # fit grid uniform in ENERGY (see core/preprocess.py)
    ld, td, nds, kds = grade_ajuste_energia(lam, T_film, n_sub, k_sub, 90)

    def obj(x):
        """MSE of the transmittance + soft penalty on k (Occam), for the differential evolution."""
        p, dd = unpack(x)
        T = _T(ld, p, nds, kds, dd, 7)
        if not np.all(np.isfinite(T)):
            return 1e9
        # soft penalty on k (Occam) -> avoids an exaggerated alpha peak
        return float(np.mean((T - td) ** 2)) + W_K * float(np.mean(_indice(ld, p).imag ** 2))

    # MULTI-SEED: the global search runs with N_SEMENTES seeds. With a single one, a
    # 0.2 %T change in the forward model (correction of the rear-face reflection) made
    # the Tauc-Lorentz of one of the 10 samples fall into a local minimum (RMS 1.69 vs 0.71).
    buscas = []
    for sd in range(1, N_SEMENTES + 1):
        buscas.append(differential_evolution(obj, bounds=list(zip(lo, hi)), maxiter=25,
                                             popsize=12, seed=sd, polish=False, tol=1e-8))
        progresso(0.8 * sd / N_SEMENTES)     # the local refinement takes the last 20%

    def resid(x):
        """Residuals of the local refinement; non-finite values become 1e6 so that TRF avoids them."""
        p, dd = unpack(x)
        T = _T(ld, p, nds, kds, dd, 7)
        e = T - td
        return np.where(np.isfinite(e), e, 1e6)

    def refina(x0):
        """Local refinement (TRF, soft_l1 loss) starting at x0. Returns (x, MSE).
        If least_squares fails, returns x0 itself.
        """
        try:
            rt = least_squares(resid, x0=x0, bounds=(lo, hi), method='trf',
                               loss='soft_l1', max_nfev=400)
            return rt.x, float(np.mean(resid(rt.x) ** 2))
        except Exception:
            return x0, float(np.mean(resid(x0) ** 2))

    # local refinement from each global search; the best one is kept
    xb, best = None, np.inf
    for b_ in buscas:
        cand, m = refina(b_.x)
        if m < best:
            xb, best, res = cand, m, b_
    # MULTI-START in thickness: avoids fringe-order errors (d falling on a wrong
    # multiple). Seeds the refinement at several d across the range and keeps
    # the one with the smallest error — the fringes only match at the right thickness.
    idx_d = keys.index('espessura') if 'espessura' in keys else None
    if idx_d is not None:
        for d_seed in np.linspace(lo[idx_d], hi[idx_d], 5):
            x0 = np.array(res.x, float)
            x0[idx_d] = d_seed
            cand, m = refina(x0)
            if m < best:
                xb, best = cand, m

    p, dd = unpack(xb)
    T_fit = _T(lam, p, n_sub, k_sub, dd, 13)
    nk = _indice(lam, p)
    alpha = 4 * np.pi * nk.imag / (lam * 1e-7)
    nomes = [('E0_pico-Egap' if (k == 'E0_pico' and e0_relativo) else k) for k in keys] + ['delta_d'] + (['k_urbach', 'E_urbach'] if tem_urbach else [])
    no_limite = parametros_no_limite(xb, lo, hi, nomes,
                                     so_superior=('delta_d', 'k_urbach', 'k_amp', 'permissiv_fundo',
                                                  'E0_pico-Egap'))
    return {'modelo': model, 'params': p, 'delta_d': dd, 'T_fit': T_fit,
            'n': nk.real, 'k': nk.imag, 'alpha': alpha,
            'erros': erro_por_regiao(lam, T_fit, T_film), 'lam': lam,
            'no_limite': no_limite,
            '_busca': {'x': np.array(xb, float), 'lo': list(lo), 'hi': list(hi),
                       'keys': list(keys), 'e0_rel': e0_relativo,
                       'urbach': tem_urbach, 'base': dict(base)}}


def _refinar_gradiente(lam, T_film, n_sub, k_sub, r, log=lambda s: None):
    """2nd stage: frees a linear index gradient across the thickness (film not
    homogeneous, common in sputtering/CVD) starting from the best fit. It is adopted
    only if it reduces the RMS by at least GANHO_MIN_GRAD; otherwise the result is unchanged."""
    b = r.get('_busca')
    if not b:
        return r
    keys, lo, hi, base = b['keys'], b['lo'] + [-GRAD_MAX], b['hi'] + [GRAD_MAX], b['base']
    nK = len(keys)

    def unpack(x):
        """Same as the fit's unpack, with the index gradient grad_n at the end of x."""
        p = dict(base)
        for i, k in enumerate(keys):
            p[k] = x[i]
        if b['e0_rel']:
            p['E0_pico'] = p['Egap'] + p['E0_pico']
        if b['urbach']:
            p['k_urbach'] = x[nK + 1]; p['E_urbach'] = x[nK + 2]
        p['grad_n'] = x[-1]
        return p, x[nK]

    ld, td, nds, kds = grade_ajuste_energia(lam, T_film, n_sub, k_sub, 150)

    def resid(x):
        """Residuals of the refinement with gradient (energy grid of 150 points)."""
        p, dd = unpack(x)
        e = _T(ld, p, nds, kds, dd, 7) - td
        return np.where(np.isfinite(e), e, 1e6)

    x0 = np.clip(np.append(b['x'], 0.0), np.array(lo) + 1e-9, np.array(hi) - 1e-9)
    try:
        rt = least_squares(resid, x0=x0, bounds=(lo, hi), method='trf', max_nfev=300)
    except Exception as e:
        log(f"  gradiente de indice: falhou ({e})")
        return r
    p, dd = unpack(rt.x)
    T_fit = _T(lam, p, n_sub, k_sub, dd, 13)
    err = erro_por_regiao(lam, T_fit, T_film)
    if err['total'] > r['erros']['total'] * (1 - GANHO_MIN_GRAD):
        log(f"  gradiente de indice: sem ganho (RMS {err['total']:.2f}); filme tratado como homogeneo")
        return r
    nk = _indice(lam, p)
    log(f"  gradiente de indice adotado: n varia {100 * p['grad_n']:+.1f} % do topo a base; "
        f"RMS {r['erros']['total']:.2f} -> {err['total']:.2f} %T (n, k relatados = media na espessura)")
    out = dict(r)
    out.update({'params_homogeneo': dict(r['params']), 'delta_d_homogeneo': r['delta_d'],
                'erros_homogeneo': r['erros'], 'params': p, 'delta_d': dd, 'T_fit': T_fit, 'n': nk.real, 'k': nk.imag,
                'alpha': 4 * np.pi * nk.imag / (lam * 1e-7), 'erros': err})
    return out


def ajustar_auto(lam, T_film, n_sub, k_sub, modelos=None, log=lambda s: None,
                 progresso=lambda f: None):
    """Test several models and return the one with the SMALLEST total error (with the ranking).
    progresso(f) receives the completed fraction (0-1), for the interface progress bar."""
    lam = np.asarray(lam, float); T_film = np.asarray(T_film, float)
    n_sub = np.asarray(n_sub, float); k_sub = np.asarray(k_sub, float)
    if modelos is None:
        modelos = ['Cauchy (Transparente)', 'Tauc-Lorentz (Semicondutor)',
                   'Tauc-Lorentz direto (Cristalino)', 'Wemple-DiDomenico (Físico)']
    pre = estimate_initial_params(lam, T_film, np.clip(T_film * 0 + 0.92, 0, 1))
    resultados = []
    # fraction of the bar: models up to 85%, index gradient up to 95%, the rest at the end
    for i_m, m in enumerate(modelos):
        def prog_m(f, i_m=i_m):
            progresso(0.85 * (i_m + f) / len(modelos))
        try:
            r = _ajustar_modelo(lam, T_film, n_sub, k_sub, m, pre, log, prog_m)
            if r:
                resultados.append(r)
                log(f"  {m}: RMS total = {r['erros']['total']:.2f} %T")
        except Exception as e:
            log(f"  {m}: falhou ({e})")
    if not resultados:
        return None
    resultados.sort(key=lambda r: r['erros']['total'])
    # Material for the multilayer LIBRARY: the multilayer engine treats each
    # layer as homogeneous, so the best HOMOGENEOUS fit (before the gradient)
    # is stored, preferring models with a gap.
    com_gap = [r for r in resultados if 'Tauc' in r['modelo']] or resultados
    hb = min(com_gap, key=lambda r: r['erros']['total'])
    para_bib = {'modelo': hb['modelo'], 'params': dict(hb['params']),
                'rms': hb['erros']['total']}
    # 2nd stage (index gradient) in the models with a gap, which define n, k and the gap
    for i, r in enumerate(resultados):
        if 'Tauc' in r['modelo']:
            resultados[i] = _refinar_gradiente(lam, T_film, n_sub, k_sub, r, log)
    progresso(0.95)
    resultados.sort(key=lambda r: r['erros']['total'])
    melhor = resultados[0]

    # Since the samples are ALWAYS semiconductors, the model WITH a gap (Tauc-Lorentz)
    # is the physically correct one WHEN the absorption edge lies inside the measured
    # range. We prefer the Tauc if it fits competitively (<=15% of the best RMS) and
    # its Egap falls inside the measured energy window. If the edge is outside the
    # range (gap above the measured UV), we keep the best model
    # (a transparent approximation, e.g. Cauchy, is adequate there).
    tauc0 = next((r for r in resultados if 'Tauc' in r['modelo']), None)
    if tauc0 is not None and melhor is not tauc0:
        lamt = np.asarray(tauc0['lam'])
        Emin = 1239.84 / np.max(lamt); Emax = 1239.84 / np.min(lamt)
        egt = tauc0['params'].get('Egap', 0.0)
        if (Emin + 0.05) < egt < (Emax - 0.05) and \
                tauc0['erros']['total'] <= melhor['erros']['total'] * 1.15:
            melhor = tauc0

    # The Egap (bandgap) must ALWAYS come from a model WITH a gap (Tauc-Lorentz),
    # even if the Cauchy (transparent, no gap) wins on the T curve — otherwise the
    # Cauchy "steals" the Egap. When the winner has no gap, we report the Egap of the
    # Tauc and use the optical constants (n,k,alpha) of the Tauc for the edge (the
    # Cauchy has a k that blows up in the UV, giving a non-physical alpha).
    tauc = next((r for r in resultados if 'Tauc' in r['modelo']), None)
    eg = melhor['params'].get('Egap')
    if (eg is None or eg <= 0) and tauc is not None:
        melhor['Egap_reportado'] = float(tauc['params'].get('Egap'))
        melhor['egap_fonte'] = 'Tauc (curva T=%s)' % melhor['modelo'].split()[0]
        melhor['nk_fisico'] = {'lam': tauc['lam'], 'n': tauc['n'], 'k': tauc['k'],
                               'alpha': tauc['alpha'], 'modelo': 'Tauc-Lorentz'}
    else:
        melhor['Egap_reportado'] = float(eg) if eg else None
        melhor['egap_fonte'] = melhor['modelo'].split()[0]

    # Optical gap E04 (alpha = 1e4 cm^-1), computed from the model WITH a gap. It is
    # a reference independent of the parametrization: the Tauc-Lorentz Egap is the onset
    # of epsilon_2 and correlates with the broadening; it is not the usual optical gap.
    fonte = tauc if tauc is not None else melhor
    melhor['E04'] = energia_e04(fonte['lam'], fonte['alpha'])
    melhor['Egap_tauc'] = gap_tauc_direto(fonte['lam'], fonte['alpha'], fonte['T_fit'])
    # Substrate cutoff: above the energy at which the bare substrate transmits
    # less than 30% (tau < 0.3) there is no light to measure the film. A gap in that
    # region is NOT determinable by transmittance through this substrate (e.g. Al-rich
    # AlGaN on borosilicate glass, which cuts off at ~3.9-4.0 eV).
    tq = _tau_sub(lam, k_sub)
    Ec = (1239.84 / lam)[tq < 0.3]
    melhor['E_corte_sub'] = float(Ec.min()) if Ec.size else None
    # Criterion: does the film already absorb strongly BEFORE the substrate cutoff? If
    # alpha*d < 1 at the cutoff energy (the film still transmits > ~37% of the light there),
    # the film edge lies beyond what the substrate lets us measure and the gap is not determined.
    melhor['gap_indeterminado'] = False
    if melhor['E_corte_sub']:
        lam_c = 1239.84 / melhor['E_corte_sub']
        a_c = float(np.interp(lam_c, fonte['lam'], fonte['alpha']))
        d_f = float(melhor['params'].get('espessura', 0.0))
        melhor['alfa_d_no_corte'] = a_c * d_f * 1e-7
        melhor['gap_indeterminado'] = bool(melhor['alfa_d_no_corte'] < 1.0)
    if melhor['gap_indeterminado'] and melhor.get('no_limite'):
        # the gap is already reported as not determinable; the bound warning is redundant
        melhor['no_limite'] = [x for x in melhor['no_limite'] if not x.startswith('Egap')]
    if melhor['gap_indeterminado']:
        log(f"  [!] O gap esta no corte do substrato (~{melhor['E_corte_sub']:.2f} eV): o "
            "substrato nao deixa passar luz ali, entao o gap NAO e determinavel com "
            "este substrato (valor e limite inferior). Use quartzo/safira para medi-lo.")
    # Statistical uncertainty from the Jacobian at the final point (core/uncertainty.py)
    try:
        from core.uncertainty import analisar_mono, resumo_mono
        inc = analisar_mono(lam, T_film, n_sub, k_sub, melhor)
        melhor['incerteza'] = {k: inc[k] for k in ('nomes', 'x', 'sd', 'corr', 'inflacao',
                                                   'deriv', 'sd_deriv', 'S')}
        for linha in resumo_mono(inc):
            log(linha)
    except Exception as e:
        log(f"  incerteza: nao calculada ({e})")
    melhor['ranking'] = [(r['modelo'], r['erros']['total']) for r in resultados]
    melhor['para_biblioteca'] = para_bib
    if melhor.get('no_limite'):
        log('  [!] Encostaram no limite da busca (valor imposto pela faixa, '
            'nao medido): ' + ', '.join(melhor['no_limite']))
    log(f"Melhor modelo: {melhor['modelo']}  (RMS {melhor['erros']['total']:.2f} %T)"
        + (f" | Egap de {melhor['egap_fonte']}={melhor['Egap_reportado']:.3f}"
           if melhor.get('Egap_reportado') else '')
        + (f" | Egap Tauc direto={melhor['Egap_tauc']:.3f}" if melhor.get('Egap_tauc') else ''))
    return melhor


# ── Worker for the GUI (optional, only if PyQt is available) ─────────────────
try:
    from PyQt5.QtCore import QObject, pyqtSignal

    class MotorWorker(QObject):
        """Qt worker of the automatic single-layer fit.

        Runs ajustar_auto() outside the interface thread (moved to a QThread) and
        reports through the signals: log (progress text), terminado (result dict)
        and erro (message + traceback).
        """
        log = pyqtSignal(str)
        progresso = pyqtSignal(int)     # 0-100 %
        terminado = pyqtSignal(dict)
        erro = pyqtSignal(str)

        def __init__(self, lam, T_film, n_sub, k_sub):
            """Store the fit data: lambda (nm), film T and n, k of the substrate."""
            super().__init__()
            self.lam, self.T_film = lam, T_film
            self.n_sub, self.k_sub = n_sub, k_sub

        def run(self):
            """Run the fit and emit terminado or erro. Called by the QThread."""
            try:
                # Automatic fit = tests several models and picks the one with the smallest error.
                r = ajustar_auto(self.lam, self.T_film, self.n_sub,
                                 self.k_sub, log=self.log.emit,
                                 progresso=lambda f: self.progresso.emit(int(round(100 * f))))
                if r is None:
                    self.erro.emit('Nenhum modelo convergiu.')
                    return
                self.terminado.emit(r)
            except Exception as e:
                import traceback
                self.erro.emit(f"{e}\n{traceback.format_exc()}")
except ImportError:
    pass
