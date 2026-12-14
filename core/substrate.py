"""
substrate.py - Thick substrate treated as an INCOHERENT and ABSORBING slab.

Why it exists: the previous version converted the measured transmittance of the bare
substrate into an index by the transparent-slab formula, n = (1+sqrt(1-T^2))/T, with
k = 0. Where the glass ABSORBS (borosilicate cuts off below ~320 nm, that is,
above ~3.9 eV) this formula invents a false index (n -> 2.5 ... 4.0) and the
model sees a transparent substrate: the drop in T caused by the glass
was attributed to the FILM, which trapped the gap of the Al-rich samples near
4.0 eV (the edge of the glass, not that of the AlGaN).

Now:
  - n_sub comes from the region where the glass transmits (where the formula holds);
  - the measured loss (UV cutoff and NIR drop) becomes an internal transmittance tau,
    stored as an equivalent k_sub for a slab of thickness SUB_ESPESSURA_NM:
        tau = exp(-4*pi*k_sub*D/lambda)
  - the engines use  T = T_fs * tau * (1 - R_sa) / (1 - R_sf * R_sa * tau^2),
    with R_sf the reflectance of the stack seen from the substrate.
Where tau ~ 0 the glass lets no light through: the model gives T ~ 0 regardless
of the film, and those points stop influencing the film parameters.
"""
import numpy as np

SUB_ESPESSURA_NM = 1.2e6      # 1,2 mm (borossilicato 13x13x1,2 mm, Horta et al. 2023)


def tau(lam, k_sub):
    """Internal transmittance of the substrate slab (1 = no absorption)."""
    k = np.asarray(k_sub, float)
    if not np.any(k > 0):
        return np.ones_like(np.asarray(lam, float))
    return np.exp(-4.0 * np.pi * np.clip(k, 0.0, None) * SUB_ESPESSURA_NM / np.asarray(lam, float))


def substrato_do_medido(lam, T_sub, frac_transparente=0.97, n_fixo=None):
    """(n_sub, k_sub) from the measured transmittance of the bare substrate (0-1).

    n: median of the transparent-slab formula at the points with T >= 97% of the
       maximum (where the glass really does not absorb), used as a constant.
    k: from the internal transmittance tau that reproduces the measured T with that n:
       T = (1-R)^2 tau / (1 - R^2 tau^2)  ->  solve for tau  ->  equivalent k.
    """
    lam = np.asarray(lam, float)
    T = np.clip(np.asarray(T_sub, float), 0.0, 0.999)
    Tm = T.max()
    sel = T >= frac_transparente * Tm
    n_pts = (1.0 + np.sqrt(np.clip(1 - T[sel] ** 2, 0, None))) / np.clip(T[sel], 1e-3, None)
    n = float(np.clip(np.median(n_pts), 1.3, 2.2)) if n_fixo is None else float(n_fixo)
    R = ((n - 1) / (n + 1)) ** 2
    a = R ** 2 * T; b = (1 - R) ** 2
    with np.errstate(divide='ignore', invalid='ignore'):
        t = np.where(a > 1e-12, (-b + np.sqrt(b * b + 4 * a * T)) / (2 * a), T / b)
    t = np.clip(np.nan_to_num(t, nan=0.0), 1e-8, 1.0)
    k = -lam * np.log(t) / (4.0 * np.pi * SUB_ESPESSURA_NM)
    return np.full_like(lam, n), k
