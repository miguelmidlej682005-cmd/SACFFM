r"""cli.py - Command-line interface of SACFFM (no graphical interface needed).

Examples
--------
  python cli.py materials
  python cli.py fit  film.csv --substrate glass.csv --out result.json --curves curves.csv
  python cli.py stack stack.csv --layers "GaN (S_0_60)" "Al0.07Ga0.93N (S_75_90)" \
                --out result.json

Input files: two numeric columns, wavelength (nm) or photon energy (eV) and
transmittance (%). A file with a third column (film, bare substrate) can be
used without --substrate; the third column is then taken as the substrate.
Results are written as JSON (and optionally the fitted curves as CSV).
"""
import argparse
import json
import os
import sys
import time

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from core.reader import carregar_csv, validar_espectro  # noqa: E402
from core.substrate import substrato_do_medido  # noqa: E402
from core.language import tr, MODELOS  # noqa: E402
from core.output import para_json, resumo_mono, resumo_empilhamento  # noqa: E402


def _ler(path, coluna=1, rotulo='film'):
    d = carregar_csv(path, coluna)
    ok, msg, em_fracao = validar_espectro(d, os.path.basename(path))
    if not ok:
        sys.exit(f'error: {rotulo} file: {msg}')
    if msg:
        print(f'warning ({rotulo}): {msg}', file=sys.stderr)
    if em_fracao:
        d[:, 1] *= 100.0
        print(f'warning ({rotulo}): transmittance read as 0-1, converted to %',
              file=sys.stderr)
    return d


def _substrato(args, lam):
    """(n_sub, k_sub, origem) on the film grid."""
    if args.substrate:
        s = _ler(args.substrate, 1, 'substrate')
        origem = os.path.basename(args.substrate)
    else:
        s = carregar_csv(args.film, 2)
        if len(s) < 0.8 * len(lam) or np.nanmax(s[:, 1]) <= 20:
            s = None
        origem = '3rd column of ' + os.path.basename(args.film) if s is not None else None
    if s is not None:
        Ts = np.interp(lam, s[:, 0], s[:, 1]) / 100.0
        n, k = substrato_do_medido(lam, Ts)
        return n, k, origem
    return np.full_like(lam, args.n_sub), np.zeros_like(lam), f'constant n={args.n_sub}, k=0'


def _log(args):
    if args.quiet:
        return lambda s: None
    return lambda s: print(tr(s), file=sys.stderr)


def _salvar(args, saida, lam, T_exp, T_fit, extra_cols):
    txt = json.dumps(saida, default=para_json, indent=2, ensure_ascii=False)
    if args.out:
        with open(args.out, 'w', encoding='utf-8') as f:
            f.write(txt + '\n')
        print(f'result written to {args.out}', file=sys.stderr)
    else:
        print(txt)
    if args.curves:
        cab = ['wavelength_nm', 'T_meas_pct', 'T_fit_pct'] + [c for c, _ in extra_cols]
        cols = [lam, T_exp * 100, np.asarray(T_fit) * 100] + \
               [np.asarray(v, float) for _, v in extra_cols]
        np.savetxt(args.curves, np.column_stack(cols), delimiter=',',
                   header=','.join(cab), comments='', fmt='%.6g')
        print(f'curves written to {args.curves}', file=sys.stderr)


def cmd_fit(args):
    from core.fit_engine import ajustar_auto
    d = _ler(args.film, args.column)
    lam, T = d[:, 0], d[:, 1] / 100.0
    n_sub, k_sub, origem = _substrato(args, lam)
    t0 = time.time()
    r = ajustar_auto(lam, T, n_sub, k_sub, log=_log(args))
    if r is None:
        sys.exit('error: no model converged')
    nk = r
    saida = resumo_mono(r, os.path.abspath(args.film), origem, round(time.time() - t0, 1))
    _salvar(args, saida, lam, T, r['T_fit'],
            [('n', np.interp(lam, nk['lam'], nk['n'])),
             ('k', np.interp(lam, nk['lam'], nk['k'])),
             ('alpha_cm-1', np.interp(lam, nk['lam'], nk['alpha']))])


def _biblioteca(path=None):
    """Materials: those of a JSON given in --library, or the same ones as the interface
    (LPP single layers, layers registered by the user and the database)."""
    from core.multilayer_engine import carregar_biblioteca
    from core.library import carregar_tudo
    return carregar_biblioteca(path) if path else carregar_tudo()


def cmd_materials(args):
    for m in _biblioteca(args.library):
        f = m.get('faixa_nm')
        eg = m.get('params', {}).get('Egap')
        mod = MODELOS.get(m.get('modelo'), m.get('modelo', '?'))
        if m.get('grupo') == 'banco':
            mod = 'n,k table (database)'
        print(f"{m['nome']:<32s} model={mod:<40s}"
              + (f" Eg={eg:.2f} eV" if eg else '')
              + (f"  range {f[0]:.0f}-{f[1]:.0f} nm" if f else ''))


def cmd_stack(args):
    from core.multilayer_engine import ajustar_multicamada_melhor
    bib = {m['nome']: m for m in _biblioteca(args.library)}
    camadas = []
    for i, nome in enumerate(args.layers):
        if nome not in bib:
            cand = [k for k in bib if k.lower().startswith(nome.lower())]
            if len(cand) != 1:
                sys.exit(f'error: material "{nome}" not found (or ambiguous). '
                         'Use "python cli.py materials" to list the library.')
            nome = cand[0]
        faixa = args.range[i] if args.range and i < len(args.range) else bib[nome].get('faixa_nm')
        camadas.append({'material': bib[nome], 'faixa': list(faixa) if faixa else None})
    d = _ler(args.film, args.column)
    lam, T = d[:, 0], d[:, 1] / 100.0
    n_sub, k_sub, origem = _substrato(args, lam)
    t0 = time.time()
    r = ajustar_multicamada_melhor(lam, T, n_sub, k_sub, camadas, log=_log(args))
    saida = resumo_empilhamento(r, os.path.abspath(args.film), origem, round(time.time() - t0, 1))
    _salvar(args, saida, lam, T, r['T_fit'], [])


def main(argv=None):
    ap = argparse.ArgumentParser(prog='sacffm', description=__doc__.split('\n')[0],
                                 formatter_class=argparse.RawDescriptionHelpFormatter,
                                 epilog=__doc__.split('\n', 2)[2])
    sub = ap.add_subparsers(dest='cmd', required=True)

    def comuns(p):
        p.add_argument('film', help='measured transmittance of the sample (CSV/TXT)')
        p.add_argument('--substrate', help='transmittance of the bare substrate (CSV/TXT)')
        p.add_argument('--n-sub', type=float, default=1.52,
                       help='constant substrate index if no substrate spectrum (default 1.52)')
        p.add_argument('--column', type=int, default=1,
                       help='column of the film transmittance (default 1, the 2nd column)')
        p.add_argument('--out', help='JSON file for the result (default: stdout)')
        p.add_argument('--curves', help='CSV file for measured and fitted curves')
        p.add_argument('-q', '--quiet', action='store_true', help='no progress log')

    p = sub.add_parser('fit', help='automatic single-layer fit (model selection)')
    comuns(p)
    p.set_defaults(func=cmd_fit)

    p = sub.add_parser('stack', help='fit a known stack of library materials')
    comuns(p)
    p.add_argument('--layers', nargs='+', required=True,
                   help='library materials, top layer (air side) first')
    p.add_argument('--range', nargs=2, type=float, action='append', metavar=('LO', 'HI'),
                   help='thickness search range in nm, one per layer, in layer order')
    p.add_argument('--library', help='material library JSON (default: data/materials_library.json)')
    p.set_defaults(func=cmd_stack)

    p = sub.add_parser('materials', help='list the material library')
    p.add_argument('--library', help='material library JSON')
    p.set_defaults(func=cmd_materials)

    args = ap.parse_args(argv)
    args.func(args)


if __name__ == '__main__':
    main()
