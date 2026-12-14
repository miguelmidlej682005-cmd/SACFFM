"""
fringes.py - Total optical thickness from the fringe spacing (model-free).

Interference fringes are periodic in energy. Between consecutive extrema
(maximum->minimum) the phase changes by pi, and the energy spacing is
    dE_ext = hc / (4 n_g d),
where n_g = n - lambda*dn/dlambda is the GROUP index (not the index n). Fitting a
straight line to the position of the extrema versus their order gives the total n_g*d
of the film (or of the stack), without depending on a library, dispersion model or optimizer.
Used as a physical constraint in the multilayer fit (prevents solutions with the wrong
fringe order or giant layers whose effect the roughness "smears out").
"""
import numpy as np
from scipy.signal import find_peaks, savgol_filter

HC = 1239.84


def ng_d_franjas(lam, T, tau_sub=None, E_max=3.0, min_ext=4):
    """Returns (ng_d [nm], lam0 [nm], n_extrema) or (None, None, n) if there are no fringes.
    Uses only the transparent region: below E_max, away from the film edge and where the
    substrate transmits (tau >= 0.8)."""
    lam = np.asarray(lam, float); T = np.asarray(T, float)
    E = HC / lam; o = np.argsort(E); E, T = E[o], T[o]
    ok = E < E_max
    if tau_sub is not None:
        ok &= np.asarray(tau_sub, float)[o] >= 0.8
    # away from the film edge: stop before T falls below 40% of the maximum
    Tm = T[ok].max() if ok.any() else T.max()
    queda = np.where(ok & (T < 0.4 * Tm))[0]
    if queda.size:
        ok &= E < E[queda[0]] - 0.15
    e, t = E[ok], T[ok]
    if e.size < 30:
        return None, None, 0
    if t.size > 21:
        t = savgol_filter(t, 11 if t.size > 50 else 7, 2)
    amp = np.ptp(t)
    pk, _ = find_peaks(t, prominence=max(0.004, 0.08 * amp))
    vl, _ = find_peaks(-t, prominence=max(0.004, 0.08 * amp))
    ext = np.sort(np.concatenate([e[pk], e[vl]]))
    if ext.size < min_ext:
        return None, None, int(ext.size)
    m = np.arange(ext.size)
    s = np.polyfit(m, ext, 1)[0]          # eV per half period
    if s <= 0:
        return None, None, int(ext.size)
    return float(HC / (4.0 * s)), float(HC / ext.mean()), int(ext.size)


def ng_em(lam0, n_func):
    """Group index at lam0 from a function n(lam) (finite difference)."""
    h = 2.0
    n0 = float(n_func(np.array([lam0]))[0])
    dn = float(n_func(np.array([lam0 + h]))[0] - n_func(np.array([lam0 - h]))[0]) / (2 * h)
    return n0 - lam0 * dn
