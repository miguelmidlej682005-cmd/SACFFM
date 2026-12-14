"""
multilayer_engine.py — STACK (multilayer) fit.

The researcher gives the sequence of materials (top->substrate). The fit
always determines the THICKNESSES. There are two modes for the optical constants:

  - extrair_material=False: n(lam) and Egap LOCKED to the library; fits only the
    thickness + an index scale of +-12% (robust, known materials).

  - extrair_material=True (default): BESIDES the thickness, fits the index (scale)
    and the Egap of EACH layer as FREE but ANCHORED parameters: a
    regularization penalizes departures from the reference value of the material,
    avoiding the degeneracy. Allows EXTRACTING n / Egap / thickness per layer.
    Reliable for 1-2 layers; for 3-4 (or materials repeated in the stack) the
    values come out as weakly determined ESTIMATES.

Physics: corrected transfer matrix (Abeles/Macleod) + Urbach tail.
"""

import os
import json
import numpy as np

from scipy.optimize import differential_evolution, least_squares
from core.substrate import tau as _tau_sub
from core.preprocess import grade_ajuste_energia
from core.fringes import ng_d_franjas
from core.physics import compute_complex_index

MODELO_PADRAO = 'Tauc-Lorentz (Semicondutor)'
REGIOES = [('borda', 350, 460), ('visivel', 460, 750), ('NIR', 750, 1100)]

# --- Regularization of the material extraction (anchoring to the library) ---
# Allowed departure of the Egap of each layer from the calibrated material. It was +-0.30 eV:
# since Egap enters the Tauc-Lorentz, shifting it changes n in the visible via Kramers-Kronig and
# became a "back door" to move the index (thin top GaN ended up with n~2.8).
# The same growth recipe should not change the gap by tenths of an eV.
DELTA_EGAP = 0.10    # eV: maximum allowed variation of Egap per layer
SIG_EGAP = 0.05      # eV: "typical" tolerated departure (scale of the penalty)
# A layer with optical thickness below lambda/8 (phase < pi/4) barely affects the
# spectrum: its n and Egap are not determined by the data. The program warns.
FRACAO_CAMADA_FINA = 1.0 / 8.0
# Window of the index scale factor of each layer. It was +-12%, larger than the difference
# between GaN (n~2.45) and Al0.37 (n~2.20): the fit inverted the physical order of the indices
# (AlGaN with a higher n than GaN). +-4% preserves the identity of the calibrated material.
WIN_NSCALE = 0.04    # +-4% on the index scale
SIG_NSCALE = 0.02    # scale of the index penalty
W_REG = 0.10         # global weight of the anchoring in the residuals of the local refinement
K_MAX = 2.5          # physical ceiling for k (avoids non-physical alpha/k in the UV)
# Constraint of the TOTAL optical thickness (group index x thickness) to the value measured from
# the fringe spacing (core/fringes.py, model-free). Prevents solutions with the wrong fringe
# order or with giant layers whose fringes the roughness "smears out" (TM87/TM89
# reached 2-5 um with a recipe of ~0.5-1.3 um). Tolerance of 8%: the estimator agrees
# with the model within +1 to +4% in the single layers.
TOL_NGD = 0.08
W_NGD = 1.0e-4


def caminho_biblioteca():
    """Path of the material library JSON (data/materials_library.json)."""
    return os.path.join(os.path.dirname(__file__), '..', 'data', 'materials_library.json')


def carregar_biblioteca(path=None):
    """Read the material library (JSON). Returns the list of materials."""
    if path is None:
        path = caminho_biblioteca()
    with open(path, encoding='utf-8') as f:
        d = json.load(f)
    return d.get('materiais', [])


def erro_por_regiao(lam, T_fit, T_exp):
    """RMS in %T per spectral region (edge, visible, NIR) and total."""
    out = {}
    for nome, a, b in REGIOES:
        m = (lam >= a) & (lam < b)
        out[nome] = float(np.sqrt(np.mean((T_fit[m] * 100 - T_exp[m] * 100) ** 2))) if m.any() else float('nan')
    out['total'] = float(np.sqrt(np.mean((T_fit * 100 - T_exp * 100) ** 2)))
    return out


_CACHE_DIRETO = {}
_N_EG_TAB = 41


def _nk_direto_tab(lam, model, p, egap):
    """Forward model: the Kramers-Kronig is numerical (expensive). In the per-layer
    extraction only the Egap varies (+-DELTA_EGAP); n+ik is tabulated on an Egap grid
    for this material and this lam grid, and interpolated linearly."""
    eg0 = float(p['Egap'])
    chave = (model, tuple(sorted((k, round(float(v), 10)) for k, v in p.items()
                                 if k != 'Egap' and not k.startswith('_'))),
             round(eg0, 10), lam.size, float(lam[0]), float(lam[-1]))
    tab = _CACHE_DIRETO.get(chave)
    if tab is None:
        if len(_CACHE_DIRETO) > 64:
            _CACHE_DIRETO.clear()
        egs = np.linspace(eg0 - DELTA_EGAP, eg0 + DELTA_EGAP, _N_EG_TAB)
        tab = (egs, np.array([compute_complex_index(lam, model, dict(p, Egap=e)) for e in egs]))
        _CACHE_DIRETO[chave] = tab
    egs, nks = tab
    t = (float(np.clip(egap, egs[0], egs[-1])) - egs[0]) / (egs[1] - egs[0])
    i = min(int(t), len(egs) - 2); f = t - i
    return nks[i] * (1 - f) + nks[i + 1] * f


def _indice_tabela(lam, mat, n_scale=1.0, egap=None):
    """Index of a database material (n and k tabulated versus energy).
    Outside the table the end value holds. If 'egap' is given and the material has an
    estimated Egap, the whole table is shifted in energy by the difference."""
    tab = mat['tabela']
    E_tab = np.asarray(tab['E_eV'], float)
    E = 1239.84 / np.maximum(np.asarray(lam, float), 1e-9)
    eg0 = mat.get('params', {}).get('Egap')
    if egap is not None and eg0 is not None:
        E = E - (float(egap) - float(eg0))
    n = np.interp(E, E_tab, np.asarray(tab['n'], float))
    k = np.interp(E, E_tab, np.asarray(tab['k'], float))
    return n * n_scale + 1j * np.clip(k, 0.0, K_MAX)


def _indice(lam, mat, n_scale=1.0, egap=None):
    """Complex index of the layer. If 'egap' is given, it overrides the Egap of the
    material (shifts the absorption edge) — used in the per-layer extraction."""
    if mat.get('tabela'):
        return _indice_tabela(lam, mat, n_scale, egap)
    p = dict(mat['params'])
    model = mat.get('modelo', MODELO_PADRAO)
    lam = np.asarray(lam, float)
    if 'direto' in model and egap is not None and 'Egap' in p \
            and abs(float(egap) - float(p['Egap'])) <= DELTA_EGAP + 1e-9:
        nk = _nk_direto_tab(lam, model, p, egap)
    else:
        if egap is not None and 'Egap' in p:
            p['Egap'] = float(egap)
        nk = compute_complex_index(lam, model, p)
    ku = p.get('k_urbach', 0.0)
    if ku and ku > 0 and 'Tauc' in model and 'Egap' in p:
        E = 1239.84 / (lam + 1e-9)
        Eu = max(p.get('E_urbach', 0.1), 0.02)
        # SYMMETRIC broadening of the edge (see fit_engine): decays on both sides
        # of Egap and in the UV, keeping alpha physical without the spurious ~1/lam background.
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
    return nk.real * n_scale + 1j * np.clip(nk.imag, 0.0, K_MAX)


def _tmm_once(lam, mats, ds, scs, egs, n_sub, k_sub, ncs=None):
    """ncs: complex indices already computed (one per layer); the index does not depend
    on the thickness, so _tmm computes it once and reuses it in the roughness average."""
    n0 = 1.0
    if ncs is None:
        ncs = [_indice(lam, mat, sc, eg) for mat, sc, eg in zip(mats, scs, egs)]
    ns = n_sub + 1j * k_sub
    M11 = np.ones_like(lam, dtype=complex); M12 = 0j * lam
    M21 = 0j * lam; M22 = np.ones_like(lam, dtype=complex)
    # P = M_N ... M_1: stack seen from the substrate (reflection back at the rear face)
    P11 = np.ones_like(lam, dtype=complex); P12 = 0j * lam
    P21 = 0j * lam; P22 = np.ones_like(lam, dtype=complex)
    for nc, d in zip(ncs, ds):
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
        P11, P12, P21, P22 = (
            c * P11 + (-1j * s / nc) * P21,
            c * P12 + (-1j * s / nc) * P22,
            (-1j * nc * s) * P11 + c * P21,
            (-1j * nc * s) * P12 + c * P22,
        )
    B = M11 + M12 * ns
    C = M21 + M22 * ns
    den = n0 * B + C
    den = np.where(np.abs(den) < 1e-15, 1e-15, den)
    T_fs = np.abs(2 * n0 / den) ** 2 * np.real(ns) / n0
    # The light reflected at the rear face returns to the stack from the SUBSTRATE side. With
    # an absorbing film this reflectance (R_sf) differs from the one seen from air (R_fs); using
    # R_fs gave errors of up to 0.2 %T near the edge (checked against the tmm package).
    Bp = P11 + P12 * n0
    Cp = P21 + P22 * n0
    dp = ns * Bp + Cp
    dp = np.where(np.abs(dp) < 1e-15, 1e-15, dp)
    R_sf = np.abs((ns * Bp - Cp) / dp) ** 2
    R_sa = np.abs((ns - 1) / (ns + 1)) ** 2
    # thick, incoherent and ABSORBING substrate: tau = internal transmittance
    # (see core/substrate.py). tau = 1 reproduces the old formula.
    tq = _tau_sub(lam, k_sub)
    dd = 1 - R_sf * R_sa * tq ** 2
    dd = np.where(np.abs(dd) < 1e-9, 1e-9, dd)
    return np.nan_to_num(T_fs * tq * (1 - R_sa) / dd)


def _tmm(lam, mats, ds, scs, egs, n_sub, k_sub, sigma=0.0, npts=9):
    """Transmittance of the stack with ROUGHNESS / thickness non-uniformity:
    Gaussian average of T over a fractional variation +-sigma of the
    thicknesses. Damps the fringes in a lambda-dependent way (strong in the UV,
    weak in the IR) — the physical signature of a rough interface. sigma=0 -> ideal."""
    ncs = [_indice(lam, mat, sc, eg) for mat, sc, eg in zip(mats, scs, egs)]
    if sigma < 1e-4:
        return _tmm_once(lam, mats, ds, scs, egs, n_sub, k_sub, ncs)
    offs = np.linspace(-2 * sigma, 2 * sigma, npts)
    w = np.exp(-(offs / sigma) ** 2 / 2); w = w / w.sum()
    T = np.zeros_like(lam)
    for o, wi in zip(offs, w):
        T = T + wi * _tmm_once(lam, mats, [d * (1 + o) for d in ds], scs, egs, n_sub, k_sub, ncs)
    return T


def ajustar_multicamada(lam, T_film, n_sub, k_sub, camadas,
                        ajustar_indice=True, extrair_material=True,
                        log=lambda s: None, progresso=lambda f: None):
    """Fit a known stack.

    camadas: list (top->substrate) of dicts:
        {'material': <material dict>, 'd0': initial_thickness_nm, 'faixa': [lo, hi]}

    Returns a dict with thicknesses, n_scale, egaps (per layer), T_fit, errors,
    camadas_nk and flags of bound reached (to signal low confidence).
    """
    lam = np.asarray(lam, float); T_film = np.asarray(T_film, float)
    n_sub = np.asarray(n_sub, float); k_sub = np.asarray(k_sub, float)
    mats = [c['material'] for c in camadas]
    nL = len(mats)
    faixa = [c.get('faixa') or [15.0, 1500.0] for c in camadas]
    d0 = [float(c['d0']) if c.get('d0') else float(np.sqrt(f[0] * f[1]))
          for c, f in zip(camadas, faixa)]
    eg_ref = np.array([(m.get('params') or {}).get('Egap', 3.6) for m in mats], float)

    win = WIN_NSCALE if (ajustar_indice or extrair_material) else 1e-3
    lo = [f[0] for f in faixa] + [1 - win] * nL
    hi = [f[1] for f in faixa] + [1 + win] * nL
    if extrair_material:
        lo += list(eg_ref - DELTA_EGAP)
        hi += list(eg_ref + DELTA_EGAP)
    lo += [0.0]; hi += [0.06]   # ROUGHNESS sigma (fractional non-uniformity, 0-6%)
    x0 = list(d0) + [1.0] * nL + (list(eg_ref) if extrair_material else []) + [0.0]

    # fit grid uniform in ENERGY (see core/preprocess.py)
    ld, td, nds, kds = grade_ajuste_energia(lam, T_film, n_sub, k_sub, 120)

    def unpack(x):
        """Split x into thicknesses, index scales, Egaps (if extracted) and roughness sigma."""
        sig = float(x[-1])
        ds = list(x[:nL]); scs = list(x[nL:2 * nL])
        egs = list(x[2 * nL:3 * nL]) if extrair_material else [None] * nL
        return ds, scs, egs, sig

    def penalidades(scs, egs):
        """Artificial residuals that anchor the index and Egap to the reference."""
        r = [(s - 1.0) / SIG_NSCALE for s in scs]
        if extrair_material:
            r += [(e - er) / SIG_EGAP for e, er in zip(egs, eg_ref)]
        return W_REG * np.array(r)

    # Total optical thickness (n_g*d) measured from the fringes, model-free
    ngd_fr, lam0, n_ext = ng_d_franjas(lam, T_film, _tau_sub(lam, k_sub))
    if ngd_fr:
        log(f"Franjas: n_g*d total = {ngd_fr:.0f} nm ({n_ext} extremos, lambda0={lam0:.0f} nm)"
            " -> usado como restricao da espessura optica total")
    lam3 = np.array([lam0 - 3.0, lam0, lam0 + 3.0]) if ngd_fr else None

    def desvio_ngd(ds, scs, egs):
        """Normalized departure between the optical thickness of the model, the sum of n_g*d of the
        layers at lambda0 (n_g by a finite difference of +-3 nm), and the n_g*d measured
        from the fringes. Equals 1 when the departure reaches TOL_NGD.
        """
        if not ngd_fr:
            return 0.0
        tot = 0.0
        for mat, d, sc, eg in zip(mats, ds, scs, egs):
            n3 = _indice(lam3, mat, sc, eg).real
            tot += d * (n3[1] - lam0 * (n3[2] - n3[0]) / 6.0)
        return (tot - ngd_fr) / (TOL_NGD * ngd_fr)

    def obj(x):
        """Objective of the global search: MSE + anchoring to the library + n_g*d constraint."""
        ds, scs, egs, sig = unpack(x)
        T = _tmm(ld, mats, ds, scs, egs, nds, kds, sig, npts=7)
        if not np.all(np.isfinite(T)):
            return 1e9
        mse = float(np.mean((T - td) ** 2))
        pen = float(np.mean(penalidades(scs, egs) ** 2)) * 1e-3
        return mse + pen + W_NGD * desvio_ngd(ds, scs, egs) ** 2

    log(f"Ajustando {nL} camada(s) — "
        + ("extraindo n/Egap/espessura (ancorado)" if extrair_material
           else "so espessura (+indice)") + "...")
    maxit = min(160, 45 + 30 * nL)
    # MULTI-SEED: the error surface of stacks is full of local minima
    # (degeneracy of many layers). Runs the global search with several
    # seeds and keeps the best -> escapes bad minima. General gain, valid
    # for any material. (E.g.: TM89 with 4 layers went from ~5.4% to ~3.4%.)
    res = None
    _melhor_fun = float('inf')
    for _sd in range(1, 6):
        # updates the bar at each generation (does not change the search); refinement takes the last 10%
        def _cb(xk, convergence=None, _sd=_sd, _g=[0]):
            _g[0] += 1
            progresso(0.9 * ((_sd - 1) + min(_g[0] / maxit, 1.0)) / 5)
        _rr = differential_evolution(obj, bounds=list(zip(lo, hi)), maxiter=maxit,
                                     popsize=18, seed=_sd, polish=False, tol=1e-9,
                                     callback=_cb)
        if _rr.fun < _melhor_fun:
            _melhor_fun = _rr.fun
            res = _rr

    def resid(x):
        """Residuals of the local refinement: T error, anchoring penalties and, when there are
        fringes, the n_g*d term (scaled to weigh as in the objective function).
        """
        ds, scs, egs, sig = unpack(x)
        T = _tmm(ld, mats, ds, scs, egs, nds, kds, sig, npts=7)
        e = T - td
        e = np.where(np.isfinite(e), e, 1e6)
        extra = [np.sqrt(W_NGD * len(td)) * desvio_ngd(ds, scs, egs)] if ngd_fr else []
        return np.concatenate([e, penalidades(scs, egs), extra])

    try:
        rt = least_squares(resid, x0=res.x, bounds=(lo, hi), method='trf',
                           loss='soft_l1', max_nfev=1200)
        xb = rt.x
    except Exception:
        xb = res.x

    ds, scs, egs, sigma = unpack(xb)
    T_fit = _tmm(lam, mats, ds, scs, egs, n_sub, k_sub, sigma, npts=13)
    egaps = [float(e) if e is not None else float(er)
             for e, er in zip(egs, eg_ref)]
    # materials without Egap (Cauchy, transparent table): the Egap of the layer does not
    # exist and must not be shown (the internal value stays at the anchor)
    tem_gap = ['Egap' in (m.get('params') or {}) for m in mats]
    camadas_nk = []
    for mat, sc, eg in zip(mats, scs, egs):
        nk = _indice(lam, mat, sc, eg)
        camadas_nk.append((mat['nome'], nk.real, nk.imag))

    # flags of bound reached (signals low confidence / degeneracy)
    tol = 1e-3
    lim_esp = [ds[i] <= faixa[i][0] * (1 + tol) or ds[i] >= faixa[i][1] * (1 - tol)
               for i in range(nL)]
    lim_n = [abs(scs[i] - 1) >= win * (1 - tol) for i in range(nL)]
    lim_eg = [bool(extrair_material and tem_gap[i]
                   and abs(egaps[i] - eg_ref[i]) >= DELTA_EGAP * (1 - tol))
              for i in range(nL)]
    no_limite = [bool(lim_esp[i] or lim_n[i] or lim_eg[i]) for i in range(nL)]

    erros = erro_por_regiao(lam, T_fit, T_film)
    log("Empilhamento: " + " | ".join(f"{m['nome']}={d:.0f}nm" + (f"(Eg={g:.2f})" if tg else '')
                                       for m, d, g, tg in zip(mats, ds, egaps, tem_gap))
        + f"  | rugosidade={sigma * 100:.1f}%  | RMS total={erros['total']:.1f}%T")
    _dv = desvio_ngd(ds, scs, egs) if ngd_fr else None
    _lr = 600.0
    camada_fina = []
    for (nome_c, n_c, k_c), d_c in zip(camadas_nk, ds):
        n_r = float(np.interp(_lr, lam, n_c))
        camada_fina.append(bool(n_r * d_c < FRACAO_CAMADA_FINA * _lr))
    for i_c, fino in enumerate(camada_fina):
        if fino:
            no_limite[i_c] = True
            log(f"  [!] Camada {i_c + 1} ({mats[i_c]['nome']}, {ds[i_c]:.0f} nm) e fina demais para o "
                "espectro determinar seu indice e gap (espessura optica < lambda/8).")
    _tq = _tau_sub(lam, k_sub); _Ec = (1239.84 / lam)[_tq < 0.3]
    return {'E_corte_sub': (float(_Ec.min()) if _Ec.size else None),
            'camada_fina': camada_fina, 'ngd_franjas': ngd_fr, 'ngd_desvio_pct': (None if _dv is None else _dv * TOL_NGD * 100),
            'espessuras': ds, 'n_scale': scs, 'egaps': egaps, 'T_fit': T_fit,
            'erros': erros, 'materiais': [m['nome'] for m in mats],
            'egaps_ref': list(eg_ref), 'tem_gap': tem_gap, 'no_limite': no_limite,
            'extraido': bool(extrair_material),
            'rugosidade': float(sigma), 'rugosidade_nm': float(sigma * sum(ds)),
            'camadas_nk': camadas_nk, 'lam': lam,
            # materials used (library dicts): the error map recomputes T with them
            'mats': [dict(m) for m in mats]}


def _incerteza(lam, T_film, n_sub, k_sub, r, log):
    """Statistical uncertainty from the Jacobian (core/uncertainty.py), with the anchoring."""
    try:
        from core.uncertainty import analisar_multi, resumo_multi
        inc = analisar_multi(np.asarray(lam, float), np.asarray(T_film, float),
                             np.asarray(n_sub, float), np.asarray(k_sub, float), r)
        r['incerteza'] = {k: inc[k] for k in ('nomes', 'x', 'sd', 'corr', 'inflacao',
                                              'd_tot', 'sd_tot', 'v_mole_d')}
        for linha in resumo_multi(inc, len(r['espessuras'])):
            log(linha)
    except Exception as e:
        log(f"  incerteza: nao calculada ({e})")


def ajustar_multicamada_melhor(lam, T_film, n_sub, k_sub, camadas,
                               extrair_material=True, log=lambda s: None,
                               progresso=lambda f: None):
    """Default mode: EXTRACTS n/Egap/thickness per layer (anchored).

    If extrair_material=False, falls back to the old mode and tests WITH and WITHOUT the fine
    index adjustment, choosing the one with the smallest error."""
    if extrair_material:
        r = ajustar_multicamada(lam, T_film, n_sub, k_sub, camadas,
                                extrair_material=True, log=log,
                                progresso=lambda f: progresso(0.95 * f))
        r['ajuste_indice'] = True
        _incerteza(lam, T_film, n_sub, k_sub, r, log)
        progresso(1.0)
        return r
    log('Testando SEM ajuste fino de indice...')
    r_sem = ajustar_multicamada(lam, T_film, n_sub, k_sub, camadas,
                                ajustar_indice=False, extrair_material=False, log=log,
                                progresso=lambda f: progresso(0.47 * f))
    log('Testando COM ajuste fino de indice...')
    r_com = ajustar_multicamada(lam, T_film, n_sub, k_sub, camadas,
                                ajustar_indice=True, extrair_material=False, log=log,
                                progresso=lambda f: progresso(0.47 + 0.48 * f))
    usa_com = r_com['erros']['total'] <= r_sem['erros']['total']
    melhor = r_com if usa_com else r_sem
    melhor['ajuste_indice'] = usa_com
    _incerteza(lam, T_film, n_sub, k_sub, melhor, log)
    progresso(1.0)
    return melhor


# ── Worker for the GUI ──────────────────────────────────────────────────────
try:
    from PyQt5.QtCore import QObject, pyqtSignal

    class MulticamadaWorker(QObject):
        """Qt worker of the stack fit.

        Runs ajustar_multicamada_melhor() outside the interface thread and emits log,
        terminado (result dict) or erro (message + traceback).
        """
        log = pyqtSignal(str)
        progresso = pyqtSignal(int)     # 0-100 %
        terminado = pyqtSignal(dict)
        erro = pyqtSignal(str)

        def __init__(self, lam, T_film, n_sub, k_sub, camadas, extrair_material=True):
            """camadas: list of library materials in the order top -> substrate.
            extrair_material=True also fits the index and Egap of each layer (anchored).
            """
            super().__init__()
            self.lam, self.T_film = lam, T_film
            self.n_sub, self.k_sub = n_sub, k_sub
            self.camadas = camadas
            self.extrair_material = extrair_material

        def run(self):
            """Run the fit and emit terminado or erro. Called by the QThread."""
            try:
                r = ajustar_multicamada_melhor(self.lam, self.T_film, self.n_sub,
                                               self.k_sub, self.camadas,
                                               extrair_material=self.extrair_material,
                                               log=self.log.emit,
                                               progresso=lambda f: self.progresso.emit(int(round(100 * f))))
                self.terminado.emit(r)
            except Exception as e:
                import traceback
                self.erro.emit(f"{e}\n{traceback.format_exc()}")
except ImportError:
    pass
