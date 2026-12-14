"""physics.py - Optical physics of SACFFM: dispersion models and transfer matrix.

Optical-constant models (n + ik as a function of lambda or E):
  - Cauchy (transparent dielectric, with an optional exponential absorption tail);
  - Wemple-DiDomenico (single oscillator);
  - Tauc-Lorentz (amorphous semiconductor, analytic Kramers-Kronig);
  - direct Tauc-Lorentz (direct-gap crystal, smoothed (E-Eg)^(1/2) edge);
  - Drude-Lorentz (metal/conductor) and a Drude term for free carriers.

transfer_matrix_multilayer() computes the transmittance of the stack of thin
(coherent) films on a thick (incoherent) substrate, in the Abeles/Macleod
formulation at normal incidence.

Conventions: lambda in nm, energy in eV (E = 1239.84 / lambda).
"""
import numpy as np

# DIELECTRIC FUNCTIONS
def dielectric_cauchy(lam_nm,params):
    """Cauchy complex index: n = A + B/lam^2 + C/lam^4 (lam in um) and
    k = k_amp*exp(k_exp*(E - 4 eV)), a simple exponential absorption tail.
    """
    lam_um= lam_nm/1000.0
    n =params['A'] +params['B']/(lam_um**2)+params['C']/(lam_um**4)
    k =params['k_amp']* np.exp(params['k_exp']*(1240.0/lam_nm - 4.0))
    return n + 1j * k

def dielectric_wemple(lam_nm, params):
    """Wemple-DiDomenico index (single oscillator):
    n^2 = 1 + Ed*E0 / (E0^2 - E^2), with E0 = mean oscillator energy and
    Ed = dispersion energy. k is an empirical exponential tail (k_amp).
    """
    E = 1239.84 /(lam_nm + 1e-9)
    E0 = params['E0_oscilMed']
    Ed = params['E_dispers']
    n_sq = 1 + (Ed * E0) / (E0**2 - E**2 + 1e-9)
    n = np.sqrt(np.abs(n_sq))
    k = params['k_amp'] * np.exp(2.0 * (E - E0/1.5))
    return n + 1j * k

def dielectric_drude(E, fator_plasma, gama_colis):
    """Drude contribution (free carriers) to the permittivity:
    eps = -wp^2 / (E^2 + i*gama*E). Returns 0 when there is no plasma.
    """
    if fator_plasma <= 1e-6: return 0j
    return - (fator_plasma**2) / (E**2 + 1j * gama_colis * E)

def dielectric_tauc_lorentz(E, A, E0_pico, C_alarg, Egap):
    """Tauc-Lorentz (Jellison & Modine, APL 69, 371, 1996 + erratum).

    eps2 in the usual form and eps1 from the ANALYTIC Kramers-Kronig expression.
    The previous version integrated KK numerically over the requested grid ITSELF,
    only inside the measured range: the index changed with the grid (n(633) of GaN
    came out 2.455 on the full grid and 2.11 evaluated at 3 points) and the absorption
    above the measured range was ignored. The analytic form is exact and does not
    depend on the grid (validated against a fine numerical KK to the 4th decimal).
    """
    E = np.asarray(E, float)
    A, E0, C, Eg = float(A), float(E0_pico), float(C_alarg), float(Egap)
    eps2 = np.zeros_like(E)
    m = E > Eg
    if np.any(m):
        Ev = E[m]
        eps2[m] = A * E0 * C * (Ev - Eg) ** 2 / ((Ev ** 2 - E0 ** 2) ** 2 + C ** 2 * Ev ** 2) / Ev
    C = max(C, 1e-6)
    a_ln = (Eg ** 2 - E0 ** 2) * E ** 2 + Eg ** 2 * C ** 2 - E0 ** 2 * (E0 ** 2 + 3 * Eg ** 2)
    a_at = (E ** 2 - E0 ** 2) * (E0 ** 2 + Eg ** 2) + Eg ** 2 * C ** 2
    al = np.sqrt(max(4 * E0 ** 2 - C ** 2, 1e-12))
    ga = np.sqrt(max(E0 ** 2 - C ** 2 / 2, 1e-12))
    z4 = (E ** 2 - ga ** 2) ** 2 + al ** 2 * C ** 2 / 4
    with np.errstate(divide='ignore', invalid='ignore'):
        t1 = A * C * a_ln / (2 * np.pi * z4 * al * E0) * np.log(
            (E0 ** 2 + Eg ** 2 + al * Eg) / (E0 ** 2 + Eg ** 2 - al * Eg))
        t2 = -A * a_at / (np.pi * z4 * E0) * (
            np.pi - np.arctan((2 * Eg + al) / C) + np.arctan((al - 2 * Eg) / C))
        t3 = 4 * A * E0 * Eg * (E ** 2 - ga ** 2) / (np.pi * z4 * al) * (
            np.arctan((al + 2 * Eg) / C) + np.arctan((al - 2 * Eg) / C))
        t4 = -A * E0 * C * (E ** 2 + Eg ** 2) / (np.pi * z4 * E) * np.log(np.abs(E - Eg) / (E + Eg))
        t5 = 2 * A * E0 * C * Eg / (np.pi * z4) * np.log(
            np.abs(E - Eg) * (E + Eg) / np.sqrt((E0 ** 2 - Eg ** 2) ** 2 + Eg ** 2 * C ** 2))
    eps1 = np.nan_to_num(t1 + t2 + t3 + t4 + t5)
    return eps1 + 1j * eps2

# ── DIRECT gap (crystalline) ────────────────────────────────────────────────
# The Tauc-Lorentz starts from eps2 ~ (E-Eg)^2, a form derived for AMORPHOUS
# materials. In crystalline direct-gap semiconductors (GaN, AlGaN, ZnO, GaAs, CdS...)
# the interband absorption rises as (E-Eg)^(1/2): the edge is steeper.
# In a real film the edge is broadened (disorder, composition fluctuation, phonons).
# The SMOOTHED root  g = sqrt(G*ln(1+exp((E-Eg)/G)))  is used:
#   E-Eg >> G  ->  sqrt(E-Eg)              (direct transition)
#   E-Eg << -G ->  sqrt(G)*exp((E-Eg)/2G)  (exponential Urbach tail, Eu = 2G)
# continuous and smooth at Eg (no step in alpha nor spike in n). Lorentz envelope
# equal to that of the T-L. eps1 from NUMERICAL Kramers-Kronig on a FIXED grid
# (independent of the requested grid), pole-subtraction method.
def _g_borda(xi, Eg, G):
    """Smoothed root of the direct edge: sqrt(G*ln(1+exp((E-Eg)/G))).
    The cut at x > 30 avoids overflow of the exponential.
    """
    x = (xi - Eg) / G
    sp = np.where(x > 30, x, np.log1p(np.exp(np.minimum(x, 30))))
    return np.sqrt(G * sp)

def _eps2_direto(xi, A, E0, C, Eg, G):
    """eps2 of the direct-gap model: smoothed edge _g_borda times the Lorentz envelope."""
    return A * E0 * E0 * C * _g_borda(xi, Eg, G) / (((xi ** 2 - E0 ** 2) ** 2 + C ** 2 * xi ** 2) * xi)

def _grade_kk(Eg, G, Emax):
    """Fixed integration grid for the numerical Kramers-Kronig of the direct model.
    Dense (step <= G/6) near the edge and geometric (sparse) up to Emax in the UV.
    Returns (midpoints, integration weights, lower limit).
    """
    lo = max(0.02, Eg - 25 * G)
    h = min(G / 6, 0.02)
    a = np.arange(lo + h / 2, Eg + 2.0, h)                     # dense at the edge
    b = np.geomspace(Eg + 2.0, Emax, 400)                       # sparse in the UV
    xb = 0.5 * (b[1:] + b[:-1]); wb = np.diff(b)
    return np.concatenate([a, xb]), np.concatenate([np.full(a.size, h), wb]), lo

def dielectric_direto(E, A, E0_pico, C_alarg, Egap, Gamma_borda=0.05, Emax=200.0):
    """Permittivity of the DIRECT-gap Tauc-Lorentz (crystalline).

    eps2 comes from _eps2_direto and eps1 from numerical Kramers-Kronig on the fixed grid of
    _grade_kk, using the pole-subtraction method (subtracts f(E) in the integrand and
    adds the analytic part pv), so as not to depend on the grid requested by the user.
    """
    E = np.asarray(E, float)
    A, E0, C, Eg = float(A), float(E0_pico), max(float(C_alarg), 1e-3), float(Egap)
    G = max(float(Gamma_borda), 0.005)
    eps2 = _eps2_direto(E, A, E0, C, Eg, G)
    xi, w, lo = _grade_kk(Eg, G, Emax)
    f = xi * _eps2_direto(xi, A, E0, C, Eg, G)
    fE = E * eps2
    den = xi[None, :] ** 2 - E[:, None] ** 2
    with np.errstate(divide='ignore', invalid='ignore'):
        integ = np.where(np.abs(den) > 1e-12, (f[None, :] - fE[:, None]) / den, 0.0)
        I = integ @ w
        pv = np.log(np.abs((Emax - E) * (lo + E) / ((Emax + E) * (lo - E)))) / (2 * E)
    eps1 = (2 / np.pi) * (I + fE * np.nan_to_num(pv))
    return np.nan_to_num(eps1) + 1j * eps2

def compute_complex_index(lam_nm, model_type, p):
    """Complex index N = n + ik of the requested model, evaluated at lam_nm.

    The model is chosen by name (substring): 'Cauchy', 'Wemple', 'direto',
    'Tauc' or 'Drude'. For the permittivity models it returns sqrt(eps).
    If the calculation fails (invalid parameter), returns N = 1.5 (glass) so that the
    optimizer does not break; the large error of that point discards it naturally.
    """
    E_ev = 1239.84 / (lam_nm + 1e-9)
    # Error handling to avoid nulls
    try:
        if "Cauchy" in model_type: return dielectric_cauchy(lam_nm, p)
        elif "Wemple" in model_type: return dielectric_wemple(lam_nm, p)
        elif "direto" in model_type:
            eps = p['permissiv_fundo'] + 0j
            eps += dielectric_direto(E_ev, p['A'], p['E0_pico'], p['C_alarg'], p['Egap'], p.get('Gamma_borda', 0.05))
            return np.sqrt(eps)
        elif "Tauc" in model_type:
            eps = p['permissiv_fundo'] + 0j
            eps += dielectric_tauc_lorentz(E_ev, p['A'], p['E0_pico'], p['C_alarg'], p['Egap'])
            if p['fator_plasma'] > 0: eps += dielectric_drude(E_ev, p['fator_plasma'], p['gama_colis'])
            return np.sqrt(eps)
        elif "Drude" in model_type:
            eps = p['eps_inf'] + 0j
            num = p['f']**2
            den = (p['E0_pico']**2 - E_ev**2) - 1j * p['alarg_gamma'] * E_ev
            eps += num/den
            eps += dielectric_drude(E_ev, p['fator_plasma'], p['gama_colis'])
            return np.sqrt(eps)
    except Exception:
        return np.ones_like(lam_nm, dtype=complex) * 1.5 #returns glass in case of a math error
    return np.ones_like(lam_nm, dtype=complex)

#transfer matrix
def transfer_matrix_multilayer(wavelengths_nm, layer_list, n_sub, k_sub):
    """Transmittance of a stack of films on a thick substrate.

    layer_list: list of dicts {'model': model name, 'params': {... 'espessura'}},
    in the order air -> substrate. Each layer enters with its 2x2 characteristic matrix
    (coherent films). The substrate is treated as an INCOHERENT slab: sum in
    intensity of the multiple reflections between the film/substrate interface and the
    rear substrate/air face. Returns T (0-1) per wavelength.
    """
    n0 = 1.0 #ar
    
    M11 = np.ones_like(wavelengths_nm, dtype=complex)
    M12 = np.zeros_like(wavelengths_nm, dtype=complex)
    M21 = np.zeros_like(wavelengths_nm, dtype=complex)
    M22 = np.ones_like(wavelengths_nm, dtype=complex)
    # product in reverse order (stack seen from the substrate), for the back reflection
    P11 = np.ones_like(wavelengths_nm, dtype=complex)
    P12 = np.zeros_like(wavelengths_nm, dtype=complex)
    P21 = np.zeros_like(wavelengths_nm, dtype=complex)
    P22 = np.ones_like(wavelengths_nm, dtype=complex)
    
    for layer in layer_list:
        model = layer['model']
        params = layer['params']
        d = params['espessura']
        n_complex = compute_complex_index(wavelengths_nm, model, params)
        #if n is very small (perfect metal) add an epsilon
        n_complex = np.where(np.abs(n_complex) < 1e-9, 1e-9+0j, n_complex)
        phi = 2 * np.pi * n_complex * d / wavelengths_nm
        
        # FIX HERE: limit only the imaginary part so the matrix does not lock up (no longer zeroes the whole plot)
        phi = phi.real + 1j * np.clip(phi.imag, None, 50.0)
        
        cos_phi = np.cos(phi)
        sin_phi = np.sin(phi)
        
        m11 = cos_phi
        m12 = -1j * sin_phi / n_complex 
        m21 = -1j * n_complex * sin_phi
        m22 = cos_phi
        
        new_M11 = M11 * m11 + M12 * m21
        new_M12 = M11 * m12 + M12 * m22
        new_M21 = M21 * m11 + M22 * m21
        new_M22 = M21 * m12 + M22 * m22
        
        M11, M12, M21, M22 = new_M11, new_M12, new_M21, new_M22
        P11, P12, P21, P22 = (m11 * P11 + m12 * P21, m11 * P12 + m12 * P22,
                              m21 * P11 + m22 * P21, m21 * P12 + m22 * P22)

    ns_complex = n_sub + 1j * k_sub

    # Standard formulation (Abeles/Macleod): [B;C] = M[1; ns]; T = 4 n0 Re(ns)/|n0 B + C|^2.
    # (The previous version swapped the n0/ns factors between M11..M22, making the fringe
    #  valleys ~2x too deep and the mean transmittance too low.)
    B = M11 + M12 * ns_complex
    C = M21 + M22 * ns_complex
    den = n0 * B + C
    #final safeguard
    den = np.where(np.abs(den) < 1e-15, 1e-15, den)
    t_sys = 2 * n0 / den
    T_film_sub = np.abs(t_sys)**2 * np.real(ns_complex) / n0
    # reflectance of the stack seen from the SUBSTRATE (the light reflected at the rear face
    # comes back from that side; differs from the one seen from air when the film absorbs)
    Bp = P11 + P12 * n0
    Cp = P21 + P22 * n0
    dp = ns_complex * Bp + Cp
    dp = np.where(np.abs(dp) < 1e-15, 1e-15, dp)
    R_sub_film = np.abs((ns_complex * Bp - Cp) / dp)**2
    R_sub_air = np.abs((ns_complex - 1)/(ns_complex + 1))**2
    # thick, incoherent and absorbing substrate (tau = internal transmittance)
    from core.substrate import tau as _tau_sub
    tq = _tau_sub(wavelengths_nm, k_sub)
    #denominator of the internal reflection
    den_final = 1 - R_sub_film * R_sub_air * tq ** 2
    den_final = np.where(np.abs(den_final) < 1e-9, 1e-9, den_final)
    T_final = (T_film_sub * tq * (1 - R_sub_air)) / den_final
    #makes sure no NaNs are returned
    return np.nan_to_num(T_final, nan=0.0, posinf=0.0, neginf=0.0)