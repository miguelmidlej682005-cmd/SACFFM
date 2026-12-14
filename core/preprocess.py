"""
preprocess.py - Pre-treatment of the spectrum before the fit.

reamostrar_em_energia(lam_nm, T): converts the axis to energy (eV) and resamples
by linear interpolation onto a grid UNIFORM in energy. This balances the weight
between the absorption edge (UV) and the fringe region (NIR) and makes the fringes
equally spaced, since the interference is periodic in energy.

Returns (lam_nm_resampled, T_resampled), both on the new grid, in increasing
order of wavelength (compatible with the rest of the engine, which works
in lambda).
"""
import numpy as np
HC = 1239.84  # eV*nm

def reamostrar_em_energia(lam_nm, T, dE=None, n=None):
    """Resample (lam, T) onto a grid uniform in energy.
    Use dE (step in eV) or n (number of points); with neither of them the
    number of points is kept. Returns the arrays in increasing lambda.
    """
    lam = np.asarray(lam_nm, float)
    T = np.asarray(T, float)
    E = HC / lam
    o = np.argsort(E)
    E, Ts = E[o], T[o]
    Emin, Emax = E.min(), E.max()
    if n is None:
        n = len(E) if dE is None else int(round((Emax - Emin) / dE)) + 1
    Eu = np.linspace(Emin, Emax, n)
    Tu = np.interp(Eu, E, Ts)
    lam_u = HC / Eu
    oo = np.argsort(lam_u)           # back to increasing lambda
    return lam_u[oo], Tu[oo]

if __name__ == "__main__":
    # quick check: gap/thickness stable with and without resampling
    import sys, os
    sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    import numpy as np
    lam = np.linspace(190, 1100, 1822)
    T = 0.8 + 0.05*np.cos(2*np.pi*2*300*(1/lam))  # fictitious fringes
    l2, T2 = reamostrar_em_energia(lam, T)
    print("pontos:", len(lam), "->", len(l2))
    print("faixa nm:", round(l2.min(),1), round(l2.max(),1))
    print("dE medio (meV):", round(1000*np.mean(np.diff(np.sort(HC/l2))),3))


def grade_ajuste_energia(lam_nm, T, n_sub, k_sub, n_pts, T_min=0.005, folga_eV=0.25):
    """Grid used INSIDE the fit: points uniform in ENERGY (eV), with T, n_sub and
    k_sub linearly interpolated from the fine native grid. In energy the fringes are
    equally spaced and the absorption edge gets as many points as the rest
    (on a grid uniform in lambda the IR concentrates the points). The range goes from the
    smallest measured E up to a little (folga_eV) above the last point with T > T_min: the
    opaque region, where T = 0, carries no information and should not consume points."""
    lam = np.asarray(lam_nm, float)
    E = HC / lam
    o = np.argsort(E)
    E, Tf, ns, ks = E[o], np.asarray(T, float)[o], np.asarray(n_sub, float)[o], np.asarray(k_sub, float)[o]
    vis = np.where(Tf > T_min)[0]
    Emax = min(E.max(), (E[vis.max()] if vis.size else E.max()) + folga_eV)
    Eu = np.linspace(E.min(), Emax, int(max(n_pts, 20)))
    Tu, nu, ku = (np.interp(Eu, E, a) for a in (Tf, ns, ks))
    lu = HC / Eu
    oo = np.argsort(lu)
    return lu[oo], Tu[oo], nu[oo], ku[oo]
