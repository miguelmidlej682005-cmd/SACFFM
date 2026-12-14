"""reader.py - Reading and validation of spectra (no Qt dependency).

Used by the graphical interface (gui/main_window.py) and by the command
line (cli.py).
"""
import numpy as np


def carregar_csv(path, coluna=1):
    """Read a spectrum (x column, %T column) robustly.

    Accepts: a text header or no header; delimiter , ; TAB or space;
    comma OR point as decimal separator; x column in WAVELENGTH (nm) or in
    ENERGY (eV) - detects it and converts eV->nm. Uses the first two numeric
    columns (x, %T); extra columns (e.g. the substrate in the multilayer file)
    are ignored here.
    """
    linhas = open(path, encoding='utf-8', errors='ignore').readlines()
    delim, ini = ',', 0
    for i, ln in enumerate(linhas):
        s = ln.strip()
        if not s:
            continue
        for d in ['\t', ';', ',', ' ']:   # ';' and TAB first: '1,5;40,2' (decimal comma)
            p = s.split(d)
            if len(p) < 2:
                continue
            try:
                float(p[0].replace(',', '.'))
                delim, ini = d, i
                break
            except ValueError:
                continue
        else:
            continue
        break
    xs, ys = [], []
    for ln in linhas[ini:]:
        s = ln.strip()
        if not s:
            continue
        p = s.split(delim) if delim != ' ' else s.split()
        if len(p) < 2:
            continue
        try:
            xv = float(p[0].replace(',', '.'))
            yv = float(p[coluna].replace(',', '.'))
            xs.append(xv); ys.append(yv)
        except (ValueError, IndexError):
            continue
    if not xs:
        return np.zeros((0, 2))
    d = np.column_stack([xs, ys])
    d = d[np.isfinite(d[:, 0]) & np.isfinite(d[:, 1])]
    # x column in energy (eV, values ~1-6) instead of nm (~200-1100)? convert.
    if len(d) and np.nanmax(d[:, 0]) < 50:
        d[:, 0] = 1239.84 / d[:, 0]
    return d[d[:, 0].argsort()]


MIN_PONTOS = 20


def validar_espectro(d, nome):
    """Check whether the file read is a usable spectrum.

    Returns (ok, msg, em_fracao). ok=False: file rejected (msg says why).
    ok=True with msg: warnings (odd data, but accepted). em_fracao=True: the
    transmittance seems to be in 0-1 instead of 0-100 %."""
    n = 0 if d is None else len(d)
    if n < MIN_PONTOS or np.ptp(d[:, 0]) <= 0:
        return False, (f'"{nome}" nao tem um espectro valido: so {n} linhas com dois '
                       'numeros foram encontradas. O arquivo precisa de duas colunas '
                       'numericas: comprimento de onda (nm) ou energia (eV), e '
                       'transmitancia (%).'), False
    T = d[:, 1]
    avisos = []
    if np.mean(T < 0) > 0.05:
        avisos.append('mais de 5% dos pontos tem transmitancia negativa')
    if np.nanmax(T) > 120:
        avisos.append('ha transmitancias acima de 120%')
    return True, '; '.join(avisos), bool(np.nanmax(T) <= 1.5)


def n_substrato_medido(T_frac):
    """n of a slab (2 surfaces, no absorption): n = (1+sqrt(1-T²))/T."""
    T = np.clip(T_frac, 0.02, 0.999)
    return np.clip((1.0 + np.sqrt(np.clip(1 - T ** 2, 0.0, None))) / T, 1.0, 4.0)
