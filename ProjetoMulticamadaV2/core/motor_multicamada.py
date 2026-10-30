"""
motor_multicamada.py — Ajuste de EMPILHAMENTO (multicamada).

O pesquisador informa a sequencia de materiais (topo->substrato). O ajuste
sempre determina as ESPESSURAS. Ha dois modos para as constantes opticas:

  - extrair_material=False: n(lam) e Egap TRAVADOS na biblioteca; ajusta so a
    espessura + uma escala de indice de +-12% (robusto, materiais conhecidos).

  - extrair_material=True (padrao): ALEM da espessura, ajusta o indice (escala)
    e o Egap de CADA camada como parametros LIVRES, porem ANCORADOS: uma
    regularizacao penaliza desvios do valor de referencia do material, evitando
    a degenerescencia. Permite EXTRAIR n / Egap / espessura por camada.
    Confiavel para 1-2 camadas; para 3-4 (ou materiais repetidos no stack) os
    valores saem como ESTIMATIVAS fracamente determinadas.

Fisica: matriz de transferencia corrigida (Abeles/Macleod) + cauda de Urbach.
"""

import os
import json
import numpy as np

from scipy.optimize import differential_evolution, least_squares
from core.substrato import tau as _tau_sub
from core.preprocess import grade_ajuste_energia
from core.franjas import ng_d_franjas
from core.physics import compute_complex_index

MODELO_PADRAO = 'Tauc-Lorentz (Semicondutor)'
REGIOES = [('borda', 350, 460), ('visivel', 460, 750), ('NIR', 750, 1100)]

# --- Regularizacao da extracao de material (ancoragem na biblioteca) ---
# Desvio permitido do Egap de cada camada em relacao ao material calibrado. Era +-0,30 eV:
# como o Egap entra no Tauc-Lorentz, desloca-lo muda n no visivel via Kramers-Kronig e
# virava uma "porta dos fundos" para mexer no indice (GaN fino do topo terminava com n~2,8).
# A mesma receita de crescimento nao deve mudar o gap em decimos de eV.
DELTA_EGAP = 0.10    # eV: variacao maxima permitida do Egap por camada
SIG_EGAP = 0.05      # eV: desvio "tipico" tolerado (escala da penalidade)
# Camada com espessura optica menor que lambda/8 (fase < pi/4) quase nao afeta o
# espectro: seu n e seu Egap nao sao determinados pelo dado. O programa avisa.
FRACAO_CAMADA_FINA = 1.0 / 8.0
# Janela do fator de escala do indice de cada camada. Era +-12%, maior que a diferenca
# entre GaN (n~2,45) e Al0,37 (n~2,20): o ajuste invertia a ordem fisica dos indices
# (AlGaN com n maior que GaN). +-4% preserva a identidade do material calibrado.
WIN_NSCALE = 0.04    # +-4% na escala de indice
SIG_NSCALE = 0.02    # escala da penalidade do indice
W_REG = 0.10         # peso global da ancoragem nos residuos do refino local
K_MAX = 2.5          # teto fisico de k (evita alpha/k nao-fisicos no UV)
# Restricao da espessura optica TOTAL (indice de grupo x espessura) ao valor medido no
# espacamento das franjas (core/franjas.py, sem modelo). Impede solucoes com ordem de
# franja errada ou com camadas gigantes cujas franjas a rugosidade "borra" (TM87/TM89
# chegavam a 2-5 um com receita de ~0,5-1,3 um). Tolerancia de 8%: o estimador concorda
# com o modelo em +1 a +4% nas monocamadas.
TOL_NGD = 0.08
W_NGD = 1.0e-4


def caminho_biblioteca():
    """Caminho do JSON da biblioteca de materiais (data/biblioteca_materiais.json)."""
    return os.path.join(os.path.dirname(__file__), '..', 'data', 'biblioteca_materiais.json')


def carregar_biblioteca(path=None):
    """Le a biblioteca de materiais (JSON). Retorna a lista de materiais."""
    if path is None:
        path = caminho_biblioteca()
    with open(path, encoding='utf-8') as f:
        d = json.load(f)
    return d.get('materiais', [])


def erro_por_regiao(lam, T_fit, T_exp):
    """RMS em %T por regiao espectral (borda, visivel, NIR) e total."""
    out = {}
    for nome, a, b in REGIOES:
        m = (lam >= a) & (lam < b)
        out[nome] = float(np.sqrt(np.mean((T_fit[m] * 100 - T_exp[m] * 100) ** 2))) if m.any() else float('nan')
    out['total'] = float(np.sqrt(np.mean((T_fit * 100 - T_exp * 100) ** 2)))
    return out


_CACHE_DIRETO = {}
_N_EG_TAB = 41


def _nk_direto_tab(lam, model, p, egap):
    """Modelo direto: o Kramers-Kronig e numerico (mais caro). Na extracao por
    camada so o Egap varia (+-DELTA_EGAP); tabela-se n+ik numa grade de Egap
    para este material e esta grade de lam, e interpola-se linearmente."""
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
    """Indice de um material do banco de dados (n e k tabelados em energia).
    Fora da tabela vale o valor da ponta. Se 'egap' for dado e o material tiver
    Egap estimado, a tabela inteira e deslocada em energia pela diferenca."""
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
    """Indice complexo da camada. Se 'egap' for dado, sobrescreve o Egap do
    material (desloca a borda de absorcao) — usado na extracao por camada."""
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
        # Broadening SIMETRICO da borda (ver motor_ajuste): decai dos dois lados
        # de Egap e no UV, mantendo alpha fisico sem o fundo espurio ~1/lam.
        # Cauda SUAVE em torno de Eg: ku/cosh((E-Eg)/Eu). A forma anterior,
        # ku*exp(-|E-Eg|/Eu), tem quina (derivada descontinua) em Eg e gerava um
        # 'bico' artificial em T, k e alfa logo abaixo do gap. Mesma amplitude em Eg,
        # mesmo decaimento exponencial dos dois lados longe de Eg.
        # (Mudanca F) Cauda MONOTONA: sigmoide ku/(1+exp(-(E-Eg)/Eu)). Abaixo do gap
        # decai como ku*exp((E-Eg)/Eu) (Urbach); acima satura em ku. A forma
        # ku/cosh(...) tinha maximo EM Eg e, somada ao inicio lento (E-Eg)^2 do T-L,
        # criava um 'calombo' em k/alfa logo acima do gap (visto no S_100_30).
        tail = ku / (1.0 + np.exp(-np.clip((E - p['Egap']) / Eu, -50, 50)))
        nk = nk.real + 1j * (nk.imag + tail)
    return nk.real * n_scale + 1j * np.clip(nk.imag, 0.0, K_MAX)


def _tmm_once(lam, mats, ds, scs, egs, n_sub, k_sub, ncs=None):
    """ncs: indices complexos ja calculados (um por camada); o indice nao depende
    da espessura, entao _tmm calcula uma vez e reaproveita na media de rugosidade."""
    n0 = 1.0
    if ncs is None:
        ncs = [_indice(lam, mat, sc, eg) for mat, sc, eg in zip(mats, scs, egs)]
    ns = n_sub + 1j * k_sub
    M11 = np.ones_like(lam, dtype=complex); M12 = 0j * lam
    M21 = 0j * lam; M22 = np.ones_like(lam, dtype=complex)
    # P = M_N ... M_1: pilha vista do substrato (reflexao de volta na face de tras)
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
    # A luz refletida na face de tras volta a pilha pelo lado do SUBSTRATO. Com
    # filme absorvente essa refletancia (R_sf) difere da vista do ar (R_fs); usar
    # R_fs dava erro de ate 0,2 %T perto da borda (verificado contra o pacote tmm).
    Bp = P11 + P12 * n0
    Cp = P21 + P22 * n0
    dp = ns * Bp + Cp
    dp = np.where(np.abs(dp) < 1e-15, 1e-15, dp)
    R_sf = np.abs((ns * Bp - Cp) / dp) ** 2
    R_sa = np.abs((ns - 1) / (ns + 1)) ** 2
    # substrato espesso, incoerente e ABSORVENTE: tau = transmitancia interna
    # (ver core/substrato.py). tau = 1 reproduz a formula antiga.
    tq = _tau_sub(lam, k_sub)
    dd = 1 - R_sf * R_sa * tq ** 2
    dd = np.where(np.abs(dd) < 1e-9, 1e-9, dd)
    return np.nan_to_num(T_fs * tq * (1 - R_sa) / dd)


def _tmm(lam, mats, ds, scs, egs, n_sub, k_sub, sigma=0.0, npts=9):
    """Transmitancia do empilhamento com RUGOSIDADE / nao-uniformidade de
    espessura: media gaussiana de T sobre uma variacao fracionaria +-sigma das
    espessuras. Amortece as franjas de forma lambda-dependente (forte no UV,
    fraca no IR) — a assinatura fisica de interface rugosa. sigma=0 -> ideal."""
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
    """Ajusta um empilhamento conhecido.

    camadas: lista (topo->substrato) de dicts:
        {'material': <dict do material>, 'd0': espessura_inicial_nm, 'faixa': [lo, hi]}

    Retorna dict com espessuras, n_scale, egaps (por camada), T_fit, erros,
    camadas_nk e flags de limite atingido (para sinalizar baixa confianca).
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
    lo += [0.0]; hi += [0.06]   # RUGOSIDADE sigma (nao-uniformidade fracionaria, 0-6%)
    x0 = list(d0) + [1.0] * nL + (list(eg_ref) if extrair_material else []) + [0.0]

    # grade do ajuste uniforme em ENERGIA (ver core/preprocess.py)
    ld, td, nds, kds = grade_ajuste_energia(lam, T_film, n_sub, k_sub, 120)

    def unpack(x):
        """Separa x em espessuras, escalas de indice, Egaps (se extraidos) e rugosidade sigma."""
        sig = float(x[-1])
        ds = list(x[:nL]); scs = list(x[nL:2 * nL])
        egs = list(x[2 * nL:3 * nL]) if extrair_material else [None] * nL
        return ds, scs, egs, sig

    def penalidades(scs, egs):
        """Residuos artificiais que ancoram indice e Egap na referencia."""
        r = [(s - 1.0) / SIG_NSCALE for s in scs]
        if extrair_material:
            r += [(e - er) / SIG_EGAP for e, er in zip(egs, eg_ref)]
        return W_REG * np.array(r)

    # Espessura optica total (n_g*d) medida nas franjas, sem modelo
    ngd_fr, lam0, n_ext = ng_d_franjas(lam, T_film, _tau_sub(lam, k_sub))
    if ngd_fr:
        log(f"Franjas: n_g*d total = {ngd_fr:.0f} nm ({n_ext} extremos, lambda0={lam0:.0f} nm)"
            " -> usado como restricao da espessura optica total")
    lam3 = np.array([lam0 - 3.0, lam0, lam0 + 3.0]) if ngd_fr else None

    def desvio_ngd(ds, scs, egs):
        """Desvio normalizado entre a espessura optica do modelo, soma de n_g*d das
        camadas em lambda0 (n_g por diferenca finita de +-3 nm), e o n_g*d medido
        nas franjas. Vale 1 quando o desvio chega a TOL_NGD.
        """
        if not ngd_fr:
            return 0.0
        tot = 0.0
        for mat, d, sc, eg in zip(mats, ds, scs, egs):
            n3 = _indice(lam3, mat, sc, eg).real
            tot += d * (n3[1] - lam0 * (n3[2] - n3[0]) / 6.0)
        return (tot - ngd_fr) / (TOL_NGD * ngd_fr)

    def obj(x):
        """Funcao da busca global: MSE + ancoragem na biblioteca + restricao de n_g*d."""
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
    # MULTI-SEMENTE: a superficie de erro de empilhamentos e cheia de minimos
    # locais (degenerescencia de muitas camadas). Roda a busca global com varias
    # sementes e mantem a melhor -> escapa de minimos ruins. Ganho geral, vale
    # p/ qualquer material. (Ex.: TM89 4 camadas passou de ~5.4% p/ ~3.4%.)
    res = None
    _melhor_fun = float('inf')
    for _sd in range(1, 6):
        # avisa a barra a cada geracao (nao altera a busca); refino fica com os 10% finais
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
        """Residuos do refino local: erro de T, penalidades de ancoragem e, quando ha
        franjas, o termo de n_g*d (escalado para pesar como na funcao obj).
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
    # materiais sem Egap (Cauchy, tabela transparente): o Egap da camada nao
    # existe e nao deve ser mostrado (o valor interno fica parado na ancora)
    tem_gap = ['Egap' in (m.get('params') or {}) for m in mats]
    camadas_nk = []
    for mat, sc, eg in zip(mats, scs, egs):
        nk = _indice(lam, mat, sc, eg)
        camadas_nk.append((mat['nome'], nk.real, nk.imag))

    # flags de limite atingido (sinaliza baixa confianca / degenerescencia)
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
            # materiais usados (dicts da biblioteca): o mapa de erro recalcula T com eles
            'mats': [dict(m) for m in mats]}


def _incerteza(lam, T_film, n_sub, k_sub, r, log):
    """Incerteza estatistica pelo Jacobiano (core/incerteza.py), com a ancoragem."""
    try:
        from core.incerteza import analisar_multi, resumo_multi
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
    """Modo padrao: EXTRAI n/Egap/espessura por camada (ancorado).

    Se extrair_material=False, cai no modo antigo e testa COM e SEM o ajuste
    fino de indice, escolhendo o de menor erro."""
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


# ── Worker para a GUI ───────────────────────────────────────────────────────
try:
    from PyQt5.QtCore import QObject, pyqtSignal

    class MulticamadaWorker(QObject):
        """Worker Qt do ajuste de empilhamento.

        Roda ajustar_multicamada_melhor() fora da thread da interface e emite log,
        terminado (dict do resultado) ou erro (mensagem + traceback).
        """
        log = pyqtSignal(str)
        progresso = pyqtSignal(int)     # 0-100 %
        terminado = pyqtSignal(dict)
        erro = pyqtSignal(str)

        def __init__(self, lam, T_film, n_sub, k_sub, camadas, extrair_material=True):
            """camadas: lista de materiais da biblioteca na ordem topo -> substrato.
            extrair_material=True tambem ajusta indice e Egap de cada camada (ancorados).
            """
            super().__init__()
            self.lam, self.T_film = lam, T_film
            self.n_sub, self.k_sub = n_sub, k_sub
            self.camadas = camadas
            self.extrair_material = extrair_material

        def run(self):
            """Executa o ajuste e emite terminado ou erro. Chamado pelo QThread."""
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
