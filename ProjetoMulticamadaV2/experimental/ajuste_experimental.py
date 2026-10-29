"""
ajuste_experimental.py — Ajuste headless (sem interface) com o modelo de
rugosidade + espalhamento de espessura, para experimentar melhorias no fitting.

Uso:
    python experimental/ajuste_experimental.py FILME.csv SUBSTRATO.csv \
           [--gabarito GABARITO.csv] [--saida comparacao.png]

O que faz:
  1. Carrega filme e substrato (CSV com 3 linhas de cabeçalho: λ, %T).
  2. Índice do substrato pela fórmula de 2 superfícies (corrigida).
  3. Pré-análise de Swanepoel (espessura, n das franjas, Egap).
  4. Ajuste global (evolução diferencial) + refino local (TRF), com:
       - índice ancorado no n de Swanepoel,
       - Egap ancorado na borda de absorção (não escorrega),
       - rugosidade EMA e Δd (espalhamento de espessura) como parâmetros livres.
  5. Se informado o gabarito, sobrepõe e reporta o MSE de cada um.
  6. Salva um PNG comparando Transmitância e Índice.

Rode a partir da raiz do projeto (ProjetoMulticamadaV2) para achar o core.
"""

import sys, os, argparse
import numpy as np

_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
if _ROOT not in sys.path:
    sys.path.append(_ROOT)

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from scipy.optimize import differential_evolution, least_squares
from scipy.interpolate import interp1d

from core.physics import compute_complex_index
from core.pre_analysis import estimate_initial_params, estimate_egap
from experimental.physics_rugosidade import transmissao_rugosa, substrato_n_2superficies

MODEL = 'Tauc-Lorentz (Semicondutor)'


def carregar(path):
    """Carrega CSV λ,%T detectando cabeçalho e delimitador automaticamente."""
    with open(path, 'r', encoding='utf-8', errors='ignore') as f:
        linhas = f.readlines()
    delim, inicio = ',', 0
    for i, ln in enumerate(linhas):
        ln = ln.strip()
        if not ln:
            continue
        for d in [',', '\t', ';', ' ']:
            partes = ln.split(d)
            if len(partes) < 2:
                continue
            try:
                float(partes[0].strip().replace(',', '.'))
                delim, inicio = d, i
                break
            except ValueError:
                continue
        else:
            continue
        break
    # parse manual: robusto a vírgula decimal (formato BR) e colunas extras/vazias
    xs, ys = [], []
    for ln in linhas[inicio:]:
        ln = ln.strip()
        if not ln:
            continue
        partes = ln.split(delim) if delim != ' ' else ln.split()
        if len(partes) < 2:
            continue
        try:
            x = float(partes[0].strip().replace(',', '.'))
            y = float(partes[1].strip().replace(',', '.'))
        except ValueError:
            continue
        xs.append(x); ys.append(y)
    d = np.column_stack([xs, ys])
    d = d[np.isfinite(d[:, 0]) & np.isfinite(d[:, 1])]
    return d[d[:, 0].argsort()]


def ajustar(film_csv, sub_csv, gabarito_csv=None, saida='comparacao_experimental.png'):
    """Ajusta um filme com o modelo experimental (rugosidade EMA + delta_d + Urbach).

    film_csv / sub_csv: espectros do filme e do substrato nu; gabarito_csv opcional
    para comparar. Salva um PNG em saida e retorna um dict com espessura, Egap,
    n(633), rugosidade, delta_d e MSE.
    """
    film = carregar(film_csv)
    sub = carregar(sub_csv)
    lam = film[:, 0]
    T_film = film[:, 1] / 100.0

    # substrato (índice de 2 superfícies, interpolado na grade do filme)
    s_sub = substrato_n_2superficies(sub[:, 0], sub[:, 1])
    n_sub = interp1d(sub[:, 0], s_sub, fill_value='extrapolate')(lam)
    k_sub = np.zeros_like(lam)

    # pré-análise
    pre = estimate_initial_params(lam, T_film, np.interp(lam, sub[:, 0], sub[:, 1] / 100.0))
    if pre.get('n_at_fringes'):
        n_est = float(np.median(list(pre['n_at_fringes'].values())))
        ee = pre['egap_estimate']
        nd = pre['nd_optical'] or (n_est * (pre['d_estimate'] or 300.0))
        d_c = nd / n_est
        d_lo, d_hi = d_c * 0.55, d_c * 1.50
        print(f"Pré-análise: d~{pre['d_estimate']}nm | n_franjas~{n_est:.2f} | "
              f"Egap~{ee}eV | nd_óptico~{nd:.0f}")
    else:
        # Filme fino sem franjas resolvíveis: espessura pequena (limitada), Egap
        # pela borda de absorção. Sem o cap, o otimizador acha uma solução espessa
        # falsa que inventa uma franja inexistente.
        ee = estimate_egap(lam, T_film)[0] or 3.7
        n_est = 2.35
        d_lo, d_hi = 40.0, 250.0
        print(f"Pré-análise sem franjas (filme fino): Egap~{ee}eV | d limitado a [{d_lo:.0f}, {d_hi:.0f}] nm")

    base = dict(permissiv_fundo=n_est ** 2, A=1.0, E0_pico=ee + 1.5,
                C_alarg=1.5, Egap=ee, fator_plasma=0.0, gama_colis=0.1,
                k_urbach=0.0, E_urbach=0.1)
    keys = ['permissiv_fundo', 'A', 'E0_pico', 'C_alarg', 'Egap', 'gama_colis']
    #        pf                        A    E0      C   Egap      gam   d          rug   Δd    k_u   Eu
    # Δd (espalhamento de espessura) é LIMITADO a ~18nm de propósito: sem cap, o
    # otimizador o usa para "achatar" as franjas e esconder uma espessura errada,
    # gerando ajustes lisos e sem sentido físico. Rugosidade também limitada.
    # k_u/Eu = cauda de Urbach (absorção exponencial abaixo do gap): suaviza a
    # borda de absorção e amortece as franjas espúrias nessa região.
    # Dispersão (permissiv_fundo ~ n²) com folga um pouco maior: bounds apertados
    # demais deixavam n(λ) com inclinação levemente errada nos filmes espessos,
    # fazendo as franjas saírem de fase nos λ longos.
    lo = np.array([max(2.5, (n_est - 0.65) ** 2), 1, ee + 0.3, 0.1, ee - 0.20, 0.01, d_lo,  0.0,  0.0, 0.0,  0.03])
    hi = np.array([(n_est + 0.50) ** 2,         150, ee + 6.0, 6.0, ee + 0.20, 1.0, d_hi, 40.0, 18.0, 0.15, 0.60])

    def unpack(x):
        """Vetor x -> (params, rugosidade, delta_d). Ordem igual a lo/hi acima."""
        p = dict(base)
        for i, k in enumerate(keys):
            p[k] = x[i]
        p['espessura'] = x[6]
        p['k_urbach'] = x[9]
        p['E_urbach'] = x[10]
        return p, x[7], x[8]

    # busca global em resolução reduzida
    st = max(1, len(lam) // 90)
    ld, td, nds, kds = lam[::st], T_film[::st], n_sub[::st], k_sub[::st]

    def obj(x):
        """MSE na grade reduzida (busca global)."""
        p, rug, dd = unpack(x)
        T = transmissao_rugosa(ld, MODEL, p, nds, kds, rugosidade=rug, delta_d=dd)
        return 1e9 if not np.all(np.isfinite(T)) else float(np.mean((T - td) ** 2))

    print('Rodando evolução diferencial...')
    res = differential_evolution(obj, bounds=list(zip(lo, hi)),
                                 maxiter=25, popsize=12, seed=1, polish=False)

    # refino local em resolução completa
    def resid(x):
        """Residuos na resolucao completa (refino local)."""
        p, rug, dd = unpack(x)
        T = transmissao_rugosa(lam, MODEL, p, n_sub, k_sub, rugosidade=rug, delta_d=dd)
        r = T - T_film
        return np.where(np.isfinite(r), r, 1e6)

    print('Refinando (TRF)...')
    try:
        rt = least_squares(resid, x0=res.x, bounds=(lo, hi),
                           method='trf', loss='soft_l1', max_nfev=1500)
        xbest = rt.x
    except Exception as e:
        print('TRF falhou:', e); xbest = res.x

    p, rug, dd = unpack(xbest)
    T2 = transmissao_rugosa(lam, MODEL, p, n_sub, k_sub, rugosidade=rug, delta_d=dd)
    mse = float(np.mean((T2 - T_film) ** 2))
    nk = compute_complex_index(lam, MODEL, p)

    print('\n=== RESULTADO ===')
    print(f"  espessura = {p['espessura']:.1f} nm")
    print(f"  Egap      = {p['Egap']:.3f} eV")
    print(f"  rugosidade= {rug:.1f} nm | Δd = {dd:.1f} nm")
    print(f"  n(633nm)  = {np.interp(633, lam, nk.real):.3f}")
    print(f"  MSE       = {mse:.3e}")

    # figura
    fig, ax = plt.subplots(1, 2, figsize=(13, 5))
    ax[0].plot(lam, T_film * 100, 'k.', ms=2, label='Experimental')
    ax[0].plot(lam, T2 * 100, 'r-', lw=1.3,
               label=f'Modelo exp. (rug={rug:.0f}nm, Δd={dd:.0f}nm)')
    ax[1].plot(lam, nk.real, 'r-', lw=1.3, label='n modelo exp.')

    if gabarito_csv:
        gab = np.genfromtxt(gabarito_csv, delimiter=',', skip_header=6)
        gab = gab[np.isfinite(gab[:, 0])]
        lg = 1239.84 / gab[:, 0]
        o = np.argsort(lg)
        lg, fitg, ng = lg[o], gab[o, 2], gab[o, 3]
        ax[0].plot(lg, fitg, 'g-', lw=1.5, label='Gabarito')
        ax[1].plot(lg, ng, 'g-', lw=1.5, label='n gabarito')

    ax[0].set_title(f'Transmitância (MSE={mse:.1e})')
    ax[0].set_xlabel('λ (nm)'); ax[0].set_ylabel('T (%)')
    ax[0].legend(); ax[0].grid(alpha=.3)
    ax[1].set_title('Índice de refração')
    ax[1].set_xlabel('λ (nm)'); ax[1].set_ylabel('n')
    ax[1].legend(); ax[1].grid(alpha=.3)
    plt.tight_layout()
    plt.savefig(saida, dpi=110)
    plt.close(fig)
    print(f'\nFigura salva em: {saida}')

    return {
        'espessura_nm': p['espessura'],
        'Egap_eV': p['Egap'],
        'n_633': float(np.interp(633, lam, nk.real)),
        'rugosidade_nm': rug,
        'delta_d_nm': dd,
        'MSE': mse,
        'figura': saida,
    }


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('filme')
    ap.add_argument('substrato')
    ap.add_argument('--gabarito', default=None)
    ap.add_argument('--saida', default='comparacao_experimental.png')
    a = ap.parse_args()
    ajustar(a.filme, a.substrato, a.gabarito, a.saida)
