"""
pre_analysis.py — Estimativa cega de espessura e índice pelo método de Swanepoel/Cisneros.

Chame estimate_initial_params() ANTES de rodar o otimizador para obter um
chute inicial fisicamente fundamentado, sem precisar de nenhum gabarito externo.

Referência: Swanepoel, J. Phys. E: Sci. Instrum. 16 (1983) 1214;
            Cisneros, "Optical Characterization of Dielectric and Semiconductor
            Thin Films" (capítulo do livro que o seu professor usou).
"""

import numpy as np
from scipy.signal import find_peaks
from scipy.ndimage import gaussian_filter1d
from scipy.interpolate import interp1d


# ── Passo 0: n do substrato via Fresnel inverso ────────────────────────────
def estimate_substrate_n(lam, T_sub, lam_range=(800, 1100)):
    """
    Extrai n_sub do espectro de transmissão do substrato sozinho.

    Para um substrato sem absorção e sem filme:
        T = 4s / (s+1)²   →   s² + (2 - 4/T)·s + 1 = 0

    Parameters
    ----------
    lam      : array de comprimentos de onda (nm)
    T_sub    : array de transmitância do substrato [0–1]
    lam_range: faixa segura para calcular T médio (evita ruído no UV)

    Returns
    -------
    s : float — índice de refração médio do substrato
    """
    mask = (lam >= lam_range[0]) & (lam <= lam_range[1])
    if mask.sum() == 0:
        return 1.5  # faixa de referencia fora dos dados: usa vidro generico
    T_avg = np.mean(T_sub[mask])
    if not np.isfinite(T_avg) or T_avg <= 0:
        return 1.5
    b = -(4.0 / T_avg - 2.0)
    disc = b**2 - 4.0
    if disc < 0:
        return 1.5  # fallback: vidro genérico
    s = (-b + np.sqrt(disc)) / 2.0
    return float(s)


# ── Passo 1: achar picos e vales no espectro de franjas ───────────────────
def find_fringes(lam, T_film, lam_min=400, lam_max=1100,
                 smooth_sigma=3, prominence=0.03, min_distance=15):
    """
    Localiza picos (máximos) e vales (mínimos) na região transparente.

    Returns
    -------
    p_lam, p_T : arrays de λ e T nos picos
    v_lam, v_T : arrays de λ e T nos vales
    """
    mask = (lam >= lam_min) & (lam <= lam_max)
    lam_t = lam[mask]
    T_t   = T_film[mask]

    T_sm = gaussian_filter1d(T_t, sigma=smooth_sigma)

    pi, _ = find_peaks( T_sm, prominence=prominence, distance=min_distance)
    vi, _ = find_peaks(-T_sm, prominence=prominence, distance=min_distance)

    return lam_t[pi], T_t[pi], lam_t[vi], T_t[vi]


# ── Passo 2: n via método do envelope (Swanepoel) ─────────────────────────
def swanepoel_n(p_lam, p_T, v_lam, v_T, s):
    """
    Estima n(λ) nos pontos de vale usando os envelopes superior (picos) e
    inferior (vales) do espectro de transmissão.

    Fórmula de Swanepoel:
        N  = 2s·(T_M - T_m) / (T_M·T_m)  +  (s²+1)/2
        n  = sqrt( N + sqrt(N² - s²) )

    onde T_M é o envelope superior avaliado no comprimento de onda do vale,
    e T_m é o valor do vale em si.

    Returns
    -------
    n_lam : array de λ onde n foi estimado
    n_val : array de n estimados
    """
    if len(p_lam) < 1 or len(v_lam) < 1:
        return np.array([]), np.array([])

    # Envelope superior = interpolação linear entre picos
    f_up = interp1d(p_lam, p_T, kind='linear', fill_value='extrapolate')

    n_lam_list, n_val_list = [], []
    for lam_v, Tm_v in zip(v_lam, v_T):
        # só avalia onde a interpolação do envelope é confiável
        if lam_v < p_lam.min() or lam_v > p_lam.max():
            continue
        TM_v = float(f_up(lam_v))
        if TM_v < Tm_v + 1e-4:
            continue  # envelope mal condicionado

        N = 2.0 * s * (TM_v - Tm_v) / (TM_v * Tm_v) + (s**2 + 1.0) / 2.0
        disc = N**2 - s**2
        if disc < 0:
            continue
        n = np.sqrt(N + np.sqrt(disc))
        n_lam_list.append(lam_v)
        n_val_list.append(n)

    return np.array(n_lam_list), np.array(n_val_list)


# ── Passo 3: espessura via espaçamento de franjas ─────────────────────────
def estimate_thickness(p_lam, v_lam, n_lam, n_val):
    """
    Calcula d a partir do espaçamento entre extremos consecutivos do mesmo tipo.

    Para dois máximos consecutivos (Δm = 1):
        2·n₁·d / λ₁  −  2·n₂·d / λ₂  = 1
        → d = λ₁·λ₂ / (2·(n₁·λ₂ − n₂·λ₁))

    O mesmo vale para mínimos consecutivos.

    Returns
    -------
    d_median : float — estimativa robusta (mediana dos pares)
    d_all    : list  — todas as estimativas individuais (para diagnóstico)
    """
    if len(n_lam) == 0:
        return None, []

    # Interpolador de n para qualquer λ
    if len(n_lam) == 1:
        n_func = lambda x: float(n_val[0])
    else:
        _fn = interp1d(n_lam, n_val, kind='linear', fill_value='extrapolate')
        n_func = lambda x: float(_fn(x))

    d_all = []

    def _pair_d(lam_arr):
        """Espessura de Swanepoel para cada par de extremos vizinhos do mesmo tipo:
        d = lam1*lam2 / (2*(n1*lam2 - n2*lam1)). Pares com denominador pequeno
        (mal condicionados) sao descartados; os resultados vao para d_all.
        """
        for i in range(len(lam_arr) - 1):
            l1, l2 = lam_arr[i], lam_arr[i+1]
            n1, n2 = n_func(l1), n_func(l2)
            denom = 2.0 * (n1 * l2 - n2 * l1)
            if abs(denom) < 0.5:
                continue
            d = (l1 * l2) / denom
            if d > 0:
                d_all.append(d)

    _pair_d(p_lam)
    _pair_d(v_lam)

    if not d_all:
        return None, []

    return float(np.median(d_all)), d_all


# ── Passo 4: Egap via borda de absorção ───────────────────────────────────
def estimate_egap(lam, T_film, threshold_low=0.10):
    """
    Estima o bandgap óptico a partir da posição da borda de absorção.

    Estratégia: encontra o comprimento de onda onde T ultrapassa
    `threshold_low * T_max` (borda de 10%). O Egap de Tauc fica ligeiramente
    acima dessa borda, então adiciona uma correção empírica conservadora de
    +0.2 eV.

    Parameters
    ----------
    lam           : array (nm), ordenado crescente
    T_film        : array [0–1]
    threshold_low : fração de T_max usada como critério de onset (default 10%)

    Returns
    -------
    egap_est  : float — estimativa de Egap (eV)
    egap_min  : float — bound inferior sugerido
    egap_max  : float — bound superior sugerido
    lam_edge  : float — comprimento de onda da borda (nm)
    """
    T_max = T_film.max()
    if T_max < 1e-3:
        return None, None, None, None

    mask = T_film > threshold_low * T_max
    if not mask.any():
        return None, None, None, None

    lam_edge = float(lam[mask][0])
    E_edge   = 1240.0 / lam_edge
    egap_est = E_edge + 0.2          # correção empírica para Egap de Tauc

    egap_min = round(max(0.5, egap_est - 0.5), 2)
    egap_max = round(egap_est + 0.8, 2)

    return round(egap_est, 3), egap_min, egap_max, round(lam_edge, 1)


# ── Interface pública ──────────────────────────────────────────────────────
def estimate_initial_params(lam, T_film, T_sub,
                            lam_transparent=(400, 1100),
                            lam_substrate_ref=(800, 1100),
                            safety_factor=0.5):
    """
    Estima automaticamente espessura e índice de refração pelo método de
    Swanepoel — sem nenhum parâmetro de entrada externo (totalmente "cego").

    Parameters
    ----------
    lam               : array (nm)
    T_film            : array de transmitância do filme [0–1]
    T_sub             : array de transmitância do substrato [0–1]
    lam_transparent   : faixa usada para encontrar franjas
    lam_substrate_ref : faixa usada para estimar n_sub
    safety_factor     : metade da faixa relativa em torno de d_est para os bounds

    Returns
    -------
    result : dict com:
        'd_estimate'   — melhor estimativa de espessura (nm)
        'd_min'        — limite inferior para o otimizador (nm)
        'd_max'        — limite superior para o otimizador (nm)
        'n_at_fringes' — dict {lambda_nm: n_estimado}
        'n_sub'        — índice do substrato
        'peaks_lam'    — posições dos picos (nm)
        'valleys_lam'  — posições dos vales (nm)
        'success'      — bool
        'message'      — string de diagnóstico
    """
    result = {
        'd_estimate': None, 'd_min': None, 'd_max': None,
        'egap_estimate': None, 'egap_min': None, 'egap_max': None,
        'lam_edge': None,
        'n_at_fringes': {}, 'n_sub': None,
        'peaks_lam': [], 'valleys_lam': [],
        'success': False, 'message': ''
    }

    # 0. n_substrato
    s = estimate_substrate_n(lam, T_sub, lam_range=lam_substrate_ref)
    result['n_sub'] = s

    # 0b. Egap via borda de absorção (independente das franjas)
    egap_est, egap_min, egap_max, lam_edge = estimate_egap(lam, T_film)
    result['egap_estimate'] = egap_est
    result['egap_min']      = egap_min
    result['egap_max']      = egap_max
    result['lam_edge']      = lam_edge

    # 1. Franjas
    p_lam, p_T, v_lam, v_T = find_fringes(
        lam, T_film,
        lam_min=lam_transparent[0],
        lam_max=lam_transparent[1]
    )
    result['peaks_lam']   = p_lam.tolist()
    result['valleys_lam'] = v_lam.tolist()

    n_found = len(p_lam) + len(v_lam)
    if n_found < 2:
        result['message'] = (
            f"Apenas {n_found} extremo(s) encontrado(s) na região transparente. "
            "Filme muito fino ou espectro muito ruidoso para estimativa automática. "
            "Use chute inicial manual (sugestão: 100–500 nm)."
        )
        return result

    # 2. n pelo método de Swanepoel
    n_lam, n_val = swanepoel_n(p_lam, p_T, v_lam, v_T, s)
    result['n_at_fringes'] = {int(l): round(float(n), 4)
                               for l, n in zip(n_lam, n_val)}

    # 3. Espessura
    d_est, d_all = estimate_thickness(p_lam, v_lam, n_lam, n_val)

    # 3b. Produto optico n*d a partir do espacamento de franjas
    # Usa a formula direta: nd = λ1*λ2 / (2*(λ2-λ1)) entre extremos consecutivos.
    # Independe do n absoluto, apenas da posicao dos picos — mais robusto.
    nd_all = []
    for arr in [p_lam, v_lam]:
        for i in range(len(arr)-1):
            l1, l2 = float(arr[i]), float(arr[i+1])
            denom = 2.0*(l2-l1)
            if denom > 1.0:
                nd_all.append(l1*l2/denom)
    nd_optical = float(np.median(nd_all)) if nd_all else None

    if d_est is None:
        result['message'] = (
            "Índice encontrado mas não foi possível estimar d "
            "(poucos pares de franjas). "
            "Sugestão: use d inicial = 300 nm, range [100, 800] nm."
        )
        return result

    # Bounds conservadores: ±50% em torno da estimativa (mínimo 50 nm)
    d_min = max(50.0, d_est * (1.0 - safety_factor))
    d_max = d_est * (1.0 + safety_factor)

    result.update({
        'd_estimate': round(d_est, 1),
        'd_min'     : round(d_min, 1),
        'd_max'     : round(d_max, 1),
        'nd_optical': round(nd_optical, 1) if nd_optical else None,
        'success'   : True,
        'message'   : (
            f"Estimativa Swanepoel: d = {d_est:.0f} nm  "
            f"(todas: {[f'{x:.0f}' for x in d_all]})  |  "
            f"nd_optico = {nd_optical:.0f} nm  |  "
            f"Egap = {egap_est} eV (borda em {lam_edge} nm)  |  "
            f"n_sub = {s:.3f}  |  "
            f"Picos em {[int(x) for x in p_lam]} nm  |  "
            f"Vales em {[int(x) for x in v_lam]} nm"
        )
    })
    return result


# ── Uso standalone / teste ─────────────────────────────────────────────────
if __name__ == "__main__":
    import sys

    if len(sys.argv) < 3:
        print("Uso: python pre_analysis.py <filme.csv> <substrato.csv>")
        print("     (CSV com cabeçalho de 3 linhas, colunas: lambda, T%)")
        sys.exit(1)

    film_raw = np.genfromtxt(sys.argv[1], delimiter=',', skip_header=3)
    sub_raw  = np.genfromtxt(sys.argv[2], delimiter=',', skip_header=3)
    film = film_raw[np.argsort(film_raw[:, 0])]
    sub  = sub_raw [np.argsort(sub_raw [:, 0])]

    r = estimate_initial_params(
        lam    = film[:, 0],
        T_film = film[:, 1] / 100.0,
        T_sub  = sub [:, 1] / 100.0,
    )

    print("\n=== Resultado da Pré-Análise (Swanepoel) ===")
    print(r['message'])
    if r['success']:
        print(f"\n  → Chute inicial:  espessura = {r['d_estimate']} nm")
        print(f"  → Bounds sugeridos: [{r['d_min']}, {r['d_max']}] nm")
        print(f"  → n estimado por franja: {r['n_at_fringes']}")
