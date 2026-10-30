"""
motor_ajuste.py — Motor de ajuste de monocamada para a interface nova.

Reune, num ponto só e trabalhando com ARRAYS (não arquivos), o pipeline
validado nos experimentos:
  - física da matriz de transferência corrigida (Abelès/Macleod),
  - pré-análise de Swanepoel (chute de espessura, índice e Egap),
  - índice ancorado no n das franjas e Egap ancorado na borda,
  - cauda de Urbach (absorção exponencial abaixo do gap),
  - espalhamento de espessura Δd limitado (evita ajustes "lisos"),
  - avaliação de erro POR REGIÃO (borda / visível / NIR), não só total.

Uso direto (headless):
    r = ajustar_monocamada(lam, T_film, n_sub, k_sub)
    r['T_fit'], r['n'], r['k'], r['alpha'], r['params'], r['erros']

Para a GUI há o worker MotorWorker (QThread-friendly).
"""

import os, sys
import numpy as np

_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
if _ROOT not in sys.path:
    sys.path.append(_ROOT)

from scipy.optimize import differential_evolution, least_squares
from core.physics import compute_complex_index
from core.pre_analysis import estimate_initial_params, estimate_egap
from core.substrato import tau as _tau_sub
from core.preprocess import grade_ajuste_energia
from data.materials import MODEL_CONFIGS

MODELO = 'Tauc-Lorentz (Semicondutor)'
REGIOES = [('borda', 350, 460), ('visivel', 460, 750), ('NIR', 750, 1100)]

# Teto fisico de k: impede alpha/k explodirem no UV (ex.: Cauchy sem gap tem k
# exponencial). Acima da borda o filme ja e opaco (T~0), entao capar nao afeta o
# ajuste, so evita valores nao-fisicos chegarem ao usuario.
K_MAX = 2.5
# Peso da penalizacao suave de k (Occam): entre ajustes equivalentes, prefere a
# MENOR absorcao consistente com os dados -> reduz o pico de alpha exagerado na
# borda (onde T esta saturado e alpha e pouco restringido).
W_K = 3.0e-4

# Termo de Drude (eletrons livres) no Tauc-Lorentz. Para nitretos nao dopados
# (GaN/AlGaN) nao ha portadores livres na faixa medida; deixar o Drude livre so
# servia para o ajuste "entortar" a linha de base do infravermelho com um termo
# sem sentido fisico. Desligado por padrao; ligue para materiais condutores.
USAR_DRUDE = False

# Janela de busca do Egap. A estimativa da pre-analise (ee) e a borda de 10% de
# T MAIS 0,2 eV; a janela antiga (ee +/- 0,2) ia so da borda para cima e prendia
# o gap no limite inferior (ex.: GaN em 3,503 eV, referencia ~3,37). A janela
# agora fica CENTRADA na borda medida (ee - 0,2), +/- 0,25 eV. Continua estreita
# de proposito: o Egap do Tauc-Lorentz correlaciona com o alargamento C e, solto,
# escorrega para valores nao fisicos.
EG_ABAIXO, EG_ACIMA = 0.80, 0.05
EG_ACIMA_DIRETO = 0.35

# Tauc-Lorentz: o pico do oscilador (E0) precisa ficar ACIMA do gap. Sem isso o
# ajuste chegou a por E0 abaixo de Egap. E0 passa a ser buscado como
# E0 = Egap + dE0, com dE0 nesta faixa (eV).
DE0_MIN, DE0_MAX = 0.3, 8.0

# Sementes da busca global por modelo (o melhor refino e mantido).
N_SEMENTES = 3

# Folga relativa para considerar que um parametro "encostou" no limite da busca.
TOL_LIMITE = 0.01


def parametros_no_limite(valores, lo, hi, nomes, so_superior=()):
    """Lista os parametros que terminaram encostados num limite da busca.
    Um parametro no limite nao foi determinado pelo dado: o valor e imposto
    pela faixa, nao medido. Para parametros cujo limite inferior significa
    'ausente' (rugosidade, cauda de Urbach), so o limite superior conta."""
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
    """Gap de Tauc para transicao direta: extrapola o trecho mais ingreme de
    (alpha*E)^2 x E ate o eixo E. E a definicao usada na literatura de GaN/AlGaN,
    comparavel a valores publicados. Usa so a regiao em que o dado restringe
    alpha (alpha >= 1e4 cm^-1 e T ajustado >= 2%, isto e, antes do filme ficar
    opaco). Retorna None se nao houver trecho suficiente."""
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
    """Gap optico E04: energia em que alpha = 1e4 cm^-1. Definicao usual em
    filmes finos, independente dos parametros do modelo. None se fora da faixa."""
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
    """Índice complexo do material. Modelo em p['_modelo'] (default Tauc-Lorentz).
    Cauda de Urbach abaixo do gap so se aplica ao Tauc-Lorentz."""
    model = p.get('_modelo', MODELO)
    nk = compute_complex_index(lam, model, p)
    ku = p.get('k_urbach', 0.0)
    if ku and ku > 0 and 'Tauc' in model and 'Egap' in p:
        E = 1239.84 / (lam + 1e-9)
        Eu = max(p.get('E_urbach', 0.1), 0.02)
        # Broadening SIMETRICO da borda (desordem alarga o edge dos dois lados de
        # Egap) e DECAI no UV — sem o fundo espurio ~1/lam que a versao antiga
        # (k_urbach constante acima do gap) criava e inflava alpha. Mantem alpha
        # fisico e recupera o ajuste da borda que a cauda so-abaixo-do-gap perdia.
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
    return nk.real + 1j * np.clip(nk.imag, 0.0, K_MAX)


N_SUBCAMADAS_GRAD = 6     # subcamadas usadas para o gradiente de indice
GRAD_MAX = 0.20           # variacao relativa maxima de n entre topo e base
GANHO_MIN_GRAD = 0.05     # so adota o gradiente se o RMS cair >= 5 %


def _T(lam, p, n_sub, k_sub, delta_d=0.0, n_pontos=9):
    """Transmitância de um filme sobre substrato, com Δd opcional (espalhamento)
    e gradiente linear de indice opcional p['grad_n'] (filme nao homogeneo na
    espessura: n(z) = n*(1 + g*(z/d - 1/2)), z = 0 na face do ar)."""
    n0 = 1.0
    ns = n_sub + 1j * k_sub
    nc0 = _indice(lam, p)                       # o indice nao depende de d
    nc0 = np.where(np.abs(nc0) < 1e-9, 1e-9 + 0j, nc0)
    g = p.get('grad_n')
    # (com 'grad_n' presente usa subcamadas mesmo em g = 0: a derivada numerica
    # do otimizador precisa enxergar o efeito de g em torno de zero)
    if g is not None:
        g = float(g)
        N = N_SUBCAMADAS_GRAD
        fat = [1 + g * ((j + 0.5) / N - 0.5) for j in range(N)]
    else:
        N, fat = 1, [1.0]
    R_sa = np.abs((ns - 1) / (ns + 1)) ** 2
    # substrato espesso, incoerente e ABSORVENTE: tau = transmitancia interna
    # (ver core/substrato.py). tau = 1 reproduz a formula antiga.
    tq = _tau_sub(lam, k_sub)

    def _uma(d):
        """T do filme com UMA espessura d: produto das matrizes das N subcamadas
        (gradiente de indice) e substrato incoerente absorvente (tau).
        """
        M11 = np.ones_like(lam, complex); M12 = np.zeros_like(M11)
        M21 = np.zeros_like(M11); M22 = np.ones_like(M11)
        # P = produto na ordem inversa: pilha vista do substrato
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
        # reflexao de volta na face de tras: refletancia da pilha vista do
        # SUBSTRATO (R_sf), diferente de R_fs quando o filme absorve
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
    """RMS em %T por região + total."""
    out = {}
    for nome, a, b in REGIOES:
        m = (lam >= a) & (lam < b)
        out[nome] = float(np.sqrt(np.mean((T_fit[m] * 100 - T_exp[m] * 100) ** 2))) if m.any() else float('nan')
    out['total'] = float(np.sqrt(np.mean((T_fit * 100 - T_exp * 100) ** 2)))
    return out


def ajustar_monocamada(lam, T_film, n_sub, k_sub, log=lambda s: None):
    """Ajusta uma monocamada Tauc-Lorentz. Retorna dict de resultados."""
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
        """Converte o vetor do otimizador x no dict de parametros e em delta_d.
        Ordem de x: pf, A, E0, C, Egap, gama, d, delta_d, k_urbach, E_urbach.
        """
        p = dict(base)
        for i, k in enumerate(keys):
            p[k] = x[i]
        p['espessura'] = x[6]
        p['k_urbach'] = x[8]
        p['E_urbach'] = x[9]
        return p, x[7]

    # grade do ajuste uniforme em ENERGIA (ver core/preprocess.py)
    ld, td, nds, kds = grade_ajuste_energia(lam, T_film, n_sub, k_sub, 90)

    def obj(x):
        """Erro quadratico medio na grade em energia (funcao da busca global)."""
        p, dd = unpack(x)
        T = _T(ld, p, nds, kds, dd, 7)
        return 1e9 if not np.all(np.isfinite(T)) else float(np.mean((T - td) ** 2))

    log("Busca global (evolucao diferencial)...")
    res = differential_evolution(obj, bounds=list(zip(lo, hi)), maxiter=30,
                                 popsize=14, seed=1, polish=False, tol=1e-8)

    def resid(x):
        """Residuos T_modelo - T_medido para o refino local (least_squares)."""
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


# ── Ajuste automatico testando VARIOS modelos ──────────────────────────────
def _ajustar_modelo(lam, T_film, n_sub, k_sub, model, pre, log=lambda s: None,
                    progresso=lambda f: None):
    """Ajusta uma monocamada com UM modelo especifico (Cauchy/Tauc/Wemple/Drude).
    progresso(f) recebe a fracao concluida (0-1) a cada semente da busca global."""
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
                base[k] = 0.0          # sem portadores livres (fixo, fora da busca)
            continue
        keys.append(k)
        if k == 'espessura':
            lo.append(d_lo); hi.append(d_hi); base[k] = d0
        elif k == 'Egap':
            # no modelo direto o Egap e o CENTRO da borda alargada (a absorcao ja
            # comeca ~2*Gamma abaixo dele), entao fica acima da estimativa de T
            acima = EG_ACIMA_DIRETO if 'direto' in model else EG_ACIMA
            lo.append(ee - EG_ABAIXO); hi.append(ee + acima); base[k] = ee
        else:
            lo.append(mn); hi.append(mx)
    # o modelo direto ja tem cauda exponencial propria (Gamma_borda)
    tem_urbach = 'Tauc' in model and 'direto' not in model
    if tem_urbach:
        base['k_urbach'] = 0.0; base['E_urbach'] = 0.1
    lo = list(lo) + [0.0] + ([0.0, 0.03] if tem_urbach else [])
    hi = list(hi) + [18.0] + ([0.15, 0.60] if tem_urbach else [])
    # ANCORA a base de indice no n do envelope (Swanepoel). Impede a
    # degenerescencia n<->d: o modelo nao pode 'inventar' um n errado para casar
    # uma espessura de ordem de franja errada (era a causa do d errado em filmes
    # espessos). So aplica quando ha franjas (n_env confiavel).
    if pre.get('n_at_fringes'):
        n_env = float(np.median(list(pre['n_at_fringes'].values())))
        if 'Cauchy' in model and 'A' in keys:
            i = keys.index('A'); lo[i], hi[i] = n_env - 0.25, n_env + 0.25
        if 'Tauc' in model and 'permissiv_fundo' in keys:
            i = keys.index('permissiv_fundo')
            # Piso de eps_inf = 1: o oscilador tambem contribui para eps1 (KK), entao
            # eps_inf NAO e n^2; ancora-lo em (n-0,5)^2 o deixava preso no minimo.
            lo[i], hi[i] = 1.0, (n_env + 0.4) ** 2
    # Cauchy: n = A + B/lam^2 + C/lam^4. Com B ou C negativos o indice pode cair
    # abaixo de 1 (nao fisico; ex.: n(633)=0,99 em filme fino sem franjas).
    # Impoe dispersao normal e um piso de A.
    if 'Cauchy' in model:
        for kk, piso in (('A', 1.3), ('B', 0.0), ('C', 0.0)):
            if kk in keys:
                i = keys.index(kk)
                lo[i] = max(lo[i], piso)
                if hi[i] <= lo[i]:
                    hi[i] = lo[i] + 1e-3
                base[kk] = min(max(base[kk], lo[i]), hi[i])
    # Tauc-Lorentz: busca E0 como deslocamento acima do gap (E0 = Egap + dE0).
    e0_relativo = 'Tauc' in model and 'E0_pico' in keys and 'Egap' in keys
    if e0_relativo:
        i = keys.index('E0_pico')
        lo[i], hi[i] = DE0_MIN, DE0_MAX
        base['E0_pico'] = float(np.clip(base['E0_pico'] - ee, DE0_MIN, DE0_MAX))
    nK = len(keys)

    def unpack(x):
        """Monta o dict de parametros do modelo a partir de x. Quando e0_relativo,
        x guarda E0 - Egap e aqui volta a ser E0 absoluto. Retorna (params, delta_d).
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

    # grade do ajuste uniforme em ENERGIA (ver core/preprocess.py)
    ld, td, nds, kds = grade_ajuste_energia(lam, T_film, n_sub, k_sub, 90)

    def obj(x):
        """MSE da transmitancia + penalizacao suave de k (Occam), para a evolucao diferencial."""
        p, dd = unpack(x)
        T = _T(ld, p, nds, kds, dd, 7)
        if not np.all(np.isfinite(T)):
            return 1e9
        # penalizacao suave de k (Occam) -> evita pico de alpha exagerado
        return float(np.mean((T - td) ** 2)) + W_K * float(np.mean(_indice(ld, p).imag ** 2))

    # MULTI-SEMENTE: a busca global roda com N_SEMENTES sementes. Com uma so, uma
    # mudanca de 0,2 %T no modelo direto (correcao da reflexao na face de tras) fez o
    # Tauc-Lorentz de uma das 10 amostras cair num minimo local (RMS 1,69 contra 0,71).
    buscas = []
    for sd in range(1, N_SEMENTES + 1):
        buscas.append(differential_evolution(obj, bounds=list(zip(lo, hi)), maxiter=25,
                                             popsize=12, seed=sd, polish=False, tol=1e-8))
        progresso(0.8 * sd / N_SEMENTES)     # o refino local fica com os 20% finais

    def resid(x):
        """Residuos do refino local; valores nao finitos viram 1e6 para o TRF fugir deles."""
        p, dd = unpack(x)
        T = _T(ld, p, nds, kds, dd, 7)
        e = T - td
        return np.where(np.isfinite(e), e, 1e6)

    def refina(x0):
        """Refino local (TRF, perda soft_l1) a partir de x0. Retorna (x, MSE).
        Se o least_squares falhar, devolve o proprio x0.
        """
        try:
            rt = least_squares(resid, x0=x0, bounds=(lo, hi), method='trf',
                               loss='soft_l1', max_nfev=400)
            return rt.x, float(np.mean(resid(rt.x) ** 2))
        except Exception:
            return x0, float(np.mean(resid(x0) ** 2))

    # refino local a partir de cada busca global; fica o melhor
    xb, best = None, np.inf
    for b_ in buscas:
        cand, m = refina(b_.x)
        if m < best:
            xb, best, res = cand, m, b_
    # MULTI-START em espessura: evita erro de ordem de franja (d cai num
    # multiplo errado). Semeia o refino em varios d ao longo da faixa e mantem
    # o de menor erro — as franjas so casam na espessura correta.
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
    """2a etapa: libera um gradiente linear de indice na espessura (filme nao
    homogeneo, comum em sputtering/CVD) partindo do melhor ajuste. So e adotado
    se reduzir o RMS em pelo menos GANHO_MIN_GRAD; senao o resultado fica igual."""
    b = r.get('_busca')
    if not b:
        return r
    keys, lo, hi, base = b['keys'], b['lo'] + [-GRAD_MAX], b['hi'] + [GRAD_MAX], b['base']
    nK = len(keys)

    def unpack(x):
        """Igual ao unpack do ajuste, com o gradiente de indice grad_n no fim de x."""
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
        """Residuos do refino com gradiente (grade em energia de 150 pontos)."""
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
    """Testa varios modelos e retorna o de MENOR erro total (com o ranking).
    progresso(f) recebe a fracao concluida (0-1), para a barra da interface."""
    lam = np.asarray(lam, float); T_film = np.asarray(T_film, float)
    n_sub = np.asarray(n_sub, float); k_sub = np.asarray(k_sub, float)
    if modelos is None:
        modelos = ['Cauchy (Transparente)', 'Tauc-Lorentz (Semicondutor)',
                   'Tauc-Lorentz direto (Cristalino)', 'Wemple-DiDomenico (Físico)']
    pre = estimate_initial_params(lam, T_film, np.clip(T_film * 0 + 0.92, 0, 1))
    resultados = []
    # fracao da barra: modelos ate 85%, gradiente de indice ate 95%, resto no fim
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
    # Material para a BIBLIOTECA do multicamada: o motor multicamada trata cada
    # camada como homogenea, entao guarda-se o melhor ajuste HOMOGENEO (antes do
    # gradiente), preferindo modelos com gap.
    com_gap = [r for r in resultados if 'Tauc' in r['modelo']] or resultados
    hb = min(com_gap, key=lambda r: r['erros']['total'])
    para_bib = {'modelo': hb['modelo'], 'params': dict(hb['params']),
                'rms': hb['erros']['total']}
    # 2a etapa (gradiente de indice) nos modelos com gap, que definem n, k e o gap
    for i, r in enumerate(resultados):
        if 'Tauc' in r['modelo']:
            resultados[i] = _refinar_gradiente(lam, T_film, n_sub, k_sub, r, log)
    progresso(0.95)
    resultados.sort(key=lambda r: r['erros']['total'])
    melhor = resultados[0]

    # Como as amostras sao SEMPRE semicondutores, o modelo COM gap (Tauc-Lorentz)
    # e o fisicamente correto QUANDO a borda de absorcao esta dentro da faixa
    # medida. Preferimos o Tauc se ele ajusta de forma competitiva (<=15% do
    # melhor RMS) e seu Egap cai dentro da janela de energia medida. Se a borda
    # esta fora da faixa (gap acima do UV medido), mantemos o melhor modelo
    # (uma aproximacao transparente, ex.: Cauchy, e adequada la).
    tauc0 = next((r for r in resultados if 'Tauc' in r['modelo']), None)
    if tauc0 is not None and melhor is not tauc0:
        lamt = np.asarray(tauc0['lam'])
        Emin = 1239.84 / np.max(lamt); Emax = 1239.84 / np.min(lamt)
        egt = tauc0['params'].get('Egap', 0.0)
        if (Emin + 0.05) < egt < (Emax - 0.05) and \
                tauc0['erros']['total'] <= melhor['erros']['total'] * 1.15:
            melhor = tauc0

    # O Egap (bandgap) deve SEMPRE vir de um modelo COM gap (Tauc-Lorentz),
    # mesmo que o Cauchy (transparente, sem gap) venca a curva de T — senao o
    # Cauchy "rouba" o Egap. Quando o vencedor nao tem gap, reportamos o Egap do
    # Tauc e usamos as constantes opticas (n,k,alpha) do Tauc para a borda (o
    # Cauchy tem k que explode no UV, gerando alpha nao-fisico).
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

    # Gap optico E04 (alpha = 1e4 cm^-1), calculado do modelo COM gap. Serve de
    # referencia independente da parametrizacao: o Egap do Tauc-Lorentz e o inicio
    # de epsilon_2 e correlaciona com o alargamento, nao e o gap optico usual.
    fonte = tauc if tauc is not None else melhor
    melhor['E04'] = energia_e04(fonte['lam'], fonte['alpha'])
    melhor['Egap_tauc'] = gap_tauc_direto(fonte['lam'], fonte['alpha'], fonte['T_fit'])
    # Corte do substrato: acima da energia em que o substrato nu deixa passar
    # menos de 30% (tau < 0,3) nao ha luz para medir o filme. Um gap nessa regiao
    # NAO e determinavel por transmitancia atraves deste substrato (ex.: AlGaN
    # rico em Al sobre vidro borossilicato, que corta em ~3,9-4,0 eV).
    tq = _tau_sub(lam, k_sub)
    Ec = (1239.84 / lam)[tq < 0.3]
    melhor['E_corte_sub'] = float(Ec.min()) if Ec.size else None
    # Criterio: o filme ja absorve forte ANTES do corte do substrato? Se alfa*d < 1 na
    # energia do corte (filme ainda deixa passar > ~37% da luz ali), a borda do filme fica
    # alem do que o substrato deixa medir e o gap nao e determinado.
    melhor['gap_indeterminado'] = False
    if melhor['E_corte_sub']:
        lam_c = 1239.84 / melhor['E_corte_sub']
        a_c = float(np.interp(lam_c, fonte['lam'], fonte['alpha']))
        d_f = float(melhor['params'].get('espessura', 0.0))
        melhor['alfa_d_no_corte'] = a_c * d_f * 1e-7
        melhor['gap_indeterminado'] = bool(melhor['alfa_d_no_corte'] < 1.0)
    if melhor['gap_indeterminado'] and melhor.get('no_limite'):
        # o gap ja e reportado como nao determinavel; o aviso de limite e redundante
        melhor['no_limite'] = [x for x in melhor['no_limite'] if not x.startswith('Egap')]
    if melhor['gap_indeterminado']:
        log(f"  [!] O gap esta no corte do substrato (~{melhor['E_corte_sub']:.2f} eV): o "
            "substrato nao deixa passar luz ali, entao o gap NAO e determinavel com "
            "este substrato (valor e limite inferior). Use quartzo/safira para medi-lo.")
    # Incerteza estatistica pelo Jacobiano no ponto final (core/incerteza.py)
    try:
        from core.incerteza import analisar_mono, resumo_mono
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


# ── Worker para a GUI (opcional, só se PyQt estiver disponível) ─────────────
try:
    from PyQt5.QtCore import QObject, pyqtSignal

    class MotorWorker(QObject):
        """Worker Qt do ajuste automatico de monocamada.

        Roda ajustar_auto() fora da thread da interface (movido para um QThread) e
        avisa pelos sinais: log (texto do progresso), terminado (dict do resultado)
        e erro (mensagem + traceback).
        """
        log = pyqtSignal(str)
        progresso = pyqtSignal(int)     # 0-100 %
        terminado = pyqtSignal(dict)
        erro = pyqtSignal(str)

        def __init__(self, lam, T_film, n_sub, k_sub):
            """Guarda os dados do ajuste: lambda (nm), T do filme e n, k do substrato."""
            super().__init__()
            self.lam, self.T_film = lam, T_film
            self.n_sub, self.k_sub = n_sub, k_sub

        def run(self):
            """Executa o ajuste e emite terminado ou erro. Chamado pelo QThread."""
            try:
                # Ajuste automatico = testa varios modelos e escolhe o de menor erro.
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
