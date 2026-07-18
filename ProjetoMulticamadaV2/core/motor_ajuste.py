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
        tail = ku * np.exp(-np.abs(E - p['Egap']) / Eu)
        nk = nk.real + 1j * (nk.imag + tail)
    return nk.real + 1j * np.clip(nk.imag, 0.0, K_MAX)


def _T(lam, p, n_sub, k_sub, delta_d=0.0, n_pontos=9):
    """Transmitância de um filme sobre substrato, com Δd opcional (espalhamento)."""
    n0 = 1.0
    ns = n_sub + 1j * k_sub

    def _uma(d):
        nc = _indice(lam, dict(p, espessura=d))
        nc = np.where(np.abs(nc) < 1e-9, 1e-9 + 0j, nc)
        phi = 2 * np.pi * nc * d / lam
        phi = phi.real + 1j * np.clip(phi.imag, None, 50.0)
        c = np.cos(phi); s = np.sin(phi)
        M11, M12, M21, M22 = c, -1j * s / nc, -1j * nc * s, c
        B = M11 + M12 * ns
        C = M21 + M22 * ns
        den = n0 * B + C
        den = np.where(np.abs(den) < 1e-15, 1e-15, den)
        T_fs = np.abs(2 * n0 / den) ** 2 * np.real(ns) / n0
        R_fs = np.abs((n0 * B - C) / den) ** 2
        R_sa = np.abs((ns - 1) / (ns + 1)) ** 2
        dd = 1 - R_fs * R_sa
        dd = np.where(np.abs(dd) < 1e-9, 1e-9, dd)
        return np.nan_to_num(T_fs * (1 - R_sa) / dd)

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
        p = dict(base)
        for i, k in enumerate(keys):
            p[k] = x[i]
        p['espessura'] = x[6]
        p['k_urbach'] = x[8]
        p['E_urbach'] = x[9]
        return p, x[7]

    step = max(1, len(lam) // 90)
    ld, td = lam[::step], T_film[::step]
    nds, kds = n_sub[::step], k_sub[::step]

    def obj(x):
        p, dd = unpack(x)
        T = _T(ld, p, nds, kds, dd, 7)
        return 1e9 if not np.all(np.isfinite(T)) else float(np.mean((T - td) ** 2))

    log("Busca global (evolucao diferencial)...")
    res = differential_evolution(obj, bounds=list(zip(lo, hi)), maxiter=30,
                                 popsize=14, seed=1, polish=False, tol=1e-8)

    def resid(x):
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
def _ajustar_modelo(lam, T_film, n_sub, k_sub, model, pre, log=lambda s: None):
    """Ajusta uma monocamada com UM modelo especifico (Cauchy/Tauc/Wemple/Drude)."""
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
        keys.append(k)
        if k == 'espessura':
            lo.append(d_lo); hi.append(d_hi); base[k] = d0
        elif k == 'Egap':
            lo.append(ee - 0.2); hi.append(ee + 0.2); base[k] = ee
        else:
            lo.append(mn); hi.append(mx)
    tem_urbach = 'Tauc' in model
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
            lo[i], hi[i] = (n_env - 0.5) ** 2, (n_env + 0.4) ** 2
    nK = len(keys)

    def unpack(x):
        p = dict(base)
        for i, k in enumerate(keys):
            p[k] = x[i]
        dd = x[nK]
        if tem_urbach:
            p['k_urbach'] = x[nK + 1]; p['E_urbach'] = x[nK + 2]
        return p, dd

    step = max(1, len(lam) // 90)
    ld, td = lam[::step], T_film[::step]
    nds, kds = n_sub[::step], k_sub[::step]

    def obj(x):
        p, dd = unpack(x)
        T = _T(ld, p, nds, kds, dd, 7)
        if not np.all(np.isfinite(T)):
            return 1e9
        # penalizacao suave de k (Occam) -> evita pico de alpha exagerado
        return float(np.mean((T - td) ** 2)) + W_K * float(np.mean(_indice(ld, p).imag ** 2))

    res = differential_evolution(obj, bounds=list(zip(lo, hi)), maxiter=25,
                                 popsize=12, seed=1, polish=False, tol=1e-8)

    def resid(x):
        p, dd = unpack(x)
        T = _T(ld, p, nds, kds, dd, 7)
        e = T - td
        return np.where(np.isfinite(e), e, 1e6)

    def refina(x0):
        try:
            rt = least_squares(resid, x0=x0, bounds=(lo, hi), method='trf',
                               loss='soft_l1', max_nfev=400)
            return rt.x, float(np.mean(resid(rt.x) ** 2))
        except Exception:
            return x0, float(np.mean(resid(x0) ** 2))

    # refino local a partir da busca global
    xb, best = refina(res.x)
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
    return {'modelo': model, 'params': p, 'delta_d': dd, 'T_fit': T_fit,
            'n': nk.real, 'k': nk.imag, 'alpha': alpha,
            'erros': erro_por_regiao(lam, T_fit, T_film), 'lam': lam}


def ajustar_auto(lam, T_film, n_sub, k_sub, modelos=None, log=lambda s: None):
    """Testa varios modelos e retorna o de MENOR erro total (com o ranking)."""
    lam = np.asarray(lam, float); T_film = np.asarray(T_film, float)
    n_sub = np.asarray(n_sub, float); k_sub = np.asarray(k_sub, float)
    if modelos is None:
        modelos = ['Cauchy (Transparente)', 'Tauc-Lorentz (Semicondutor)',
                   'Wemple-DiDomenico (Físico)']
    pre = estimate_initial_params(lam, T_film, np.clip(T_film * 0 + 0.92, 0, 1))
    resultados = []
    for m in modelos:
        try:
            r = _ajustar_modelo(lam, T_film, n_sub, k_sub, m, pre, log)
            if r:
                resultados.append(r)
                log(f"  {m}: RMS total = {r['erros']['total']:.2f} %T")
        except Exception as e:
            log(f"  {m}: falhou ({e})")
    if not resultados:
        return None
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

    melhor['ranking'] = [(r['modelo'], r['erros']['total']) for r in resultados]
    log(f"Melhor modelo: {melhor['modelo']}  (RMS {melhor['erros']['total']:.2f} %T)"
        + (f" | Egap de {melhor['egap_fonte']}={melhor['Egap_reportado']:.3f}"
           if melhor.get('Egap_reportado') else ''))
    return melhor


# ── Worker para a GUI (opcional, só se PyQt estiver disponível) ─────────────
try:
    from PyQt5.QtCore import QObject, pyqtSignal

    class MotorWorker(QObject):
        log = pyqtSignal(str)
        terminado = pyqtSignal(dict)
        erro = pyqtSignal(str)

        def __init__(self, lam, T_film, n_sub, k_sub):
            super().__init__()
            self.lam, self.T_film = lam, T_film
            self.n_sub, self.k_sub = n_sub, k_sub

        def run(self):
            try:
                # Ajuste automatico = testa varios modelos e escolhe o de menor erro.
                r = ajustar_auto(self.lam, self.T_film, self.n_sub,
                                 self.k_sub, log=self.log.emit)
                if r is None:
                    self.erro.emit('Nenhum modelo convergiu.')
                    return
                self.terminado.emit(r)
            except Exception as e:
                import traceback
                self.erro.emit(f"{e}\n{traceback.format_exc()}")
except ImportError:
    pass
