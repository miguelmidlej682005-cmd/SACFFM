"""saida.py - Resultado do ajuste em forma de dict (para JSON), em ingles.

Usado pela linha de comando (cli.py) e pela exportacao da interface, para que
as duas gravem o mesmo resumo: parametros, erro por regiao, avisos e a
incerteza (1 sigma) calculada em core/incerteza.py.
"""
import numpy as np

from core.idioma import tr, renomear, MODELOS


def para_json(o):
    """Converts numpy objects for json.dump."""
    if isinstance(o, np.ndarray):
        return o.tolist()
    if isinstance(o, (np.floating, np.integer, np.bool_)):
        return o.item()
    return str(o)


def incerteza_json(inc):
    if not inc:
        return None
    nomes = list(inc['nomes'])
    sd = np.asarray(inc['sd'], float) * float(inc.get('inflacao', 1.0))
    out = {'note': '1-sigma, from the Jacobian at the solution, inflated by the '
                   'residual-correlation factor',
           'inflation_factor': inc.get('inflacao'),
           'parameters': renomear({n: {'value': float(x), 'sd': float(s)}
                                   for n, x, s in zip(nomes, inc['x'], sd)})}
    if 'deriv' in inc:
        f = float(inc.get('inflacao', 1.0))
        dv, ds = inc['deriv'], inc['sd_deriv']
        out['derived'] = {k: {'value': float(dv[i]), 'sd': float(ds[i]) * f}
                          for i, k in enumerate(('thickness_nm', 'n_633nm', 'Eg_tauc_eV'))}
    if 'sd_tot' in inc:
        out['total_thickness_nm'] = {'value': float(inc['d_tot']),
                                     'sd': float(inc['sd_tot']) * float(inc.get('inflacao', 1.0))}
    return out


def resumo_mono(r, arquivo=None, origem=None, tempo_s=None):
    """Resumo do resultado de ajustar_auto()."""
    p = r['params']
    return {
        'program': 'SACFFM', 'mode': 'single layer',
        'film_file': arquivo, 'substrate': origem,
        'runtime_s': tempo_s,
        'model': MODELOS.get(r['modelo'], r['modelo']),
        'rms_pct': renomear(r['erros']),
        'thickness_nm': p.get('espessura'),
        'n_633nm': float(np.interp(633, r['lam'], np.asarray(r['n']))),
        'Eg_model_eV': r.get('Egap_reportado'), 'Eg_model_source': tr(r.get('egap_fonte')),
        'Eg_tauc_eV': r.get('Egap_tauc'), 'E04_eV': r.get('E04'),
        'gap_undetermined_substrate_cutoff': r.get('gap_indeterminado'),
        'substrate_cutoff_eV': r.get('E_corte_sub'),
        'at_search_bound': r.get('no_limite') or [],
        'parameters': renomear(p),
        'model_ranking': [{'model': MODELOS.get(m, m), 'rms_pct': e}
                          for m, e in r.get('ranking', [])],
        'uncertainty': incerteza_json(r.get('incerteza')),
    }


def resumo_empilhamento(r, arquivo=None, origem=None, tempo_s=None):
    """Resumo do resultado de ajustar_multicamada_melhor()."""
    return {
        'program': 'SACFFM', 'mode': 'stack (top layer first)',
        'film_file': arquivo, 'substrate': origem,
        'runtime_s': tempo_s,
        'rms_pct': renomear(r['erros']),
        'layers': [{'material': m, 'thickness_nm': float(dd), 'n_scale': float(s),
                    'Eg_eV': float(g) if tg else None, 'Eg_library_eV': float(g0) if tg else None,
                    'at_search_bound': bool(nl), 'too_thin': bool(cf)}
                   for m, dd, s, g, g0, nl, cf, tg in zip(
                       r['materiais'], r['espessuras'], r['n_scale'], r['egaps'], r['egaps_ref'],
                       r['no_limite'], r['camada_fina'],
                       r.get('tem_gap') or [True] * len(r['materiais']))],
        'roughness_fraction': r['rugosidade'], 'roughness_nm': r['rugosidade_nm'],
        'fringe_optical_thickness_deviation_pct': r.get('ngd_desvio_pct'),
        'substrate_cutoff_eV': r.get('E_corte_sub'),
        'uncertainty': incerteza_json(r.get('incerteza')),
    }
