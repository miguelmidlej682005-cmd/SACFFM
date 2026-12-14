"""build_horiba_database.py - converts the DeltaPsi2 material library
(Horiba, .ref files with tabulated n and k) into data/horiba_database.json, the
"database" of ready-made layers of the stack builder.

    python data/tools/build_horiba_database.py <DeltaPsi2 Materials folder>

Only materials that make sense as a thin film measured by transmittance in the
UV-Vis-NIR are included: semiconductors, oxides, nitrides and the like whose
table covers at least 1.5-4.0 eV (310-830 nm). Left out are metals (opaque),
liquids, the 'Void', temperature variants, repeated crystal orientations
and the extraordinary index (-ne) of anisotropic crystals (at normal
incidence on a film with the c axis perpendicular the ordinary index holds).
"""
import glob
import json
import os
import re
import sys

import numpy as np

FONTES = {'HJY': 'Horiba Jobin Yvon', 'pal': 'Palik', 'asp': 'Aspnes', 'jel': 'Jellison',
          'JC': 'Johnson e Christy', 'isa': 'Isaacs', 'irt': 'IRT'}
METAIS = {'Ag', 'Al', 'Au', 'Co', 'Cr', 'Cu', 'Fe', 'Hg', 'Ir', 'Mg', 'Mn', 'Mo', 'Na', 'Ni',
          'Os', 'Pd', 'Pt', 'Re', 'Rh', 'Ru', 'Ta', 'Ti', 'V', 'W', 'Zn', 'Sb', 'HOPG',
          'alfa-Sn', 'beta-Sn', 'TiN', 'TiH2', 'CeB6', 'LaB6', 'ZrZn2', 'NiMnSb', 'PtMnSb',
          'Ni2Si', 'Ni3Al', 'Ni3Si', 'Ni4Si', 'NiSi2', 'NbSi2', 'Pd4Si', 'PdSi', 'PtSi',
          'TaSi2', 'VSi2', 'WSi2', 'CoSi2'}
FORA = {'H2O', 'Nitrobenzene', 'Void', 'KCl'}
E_MIN, E_MAX = 1.5, 4.0          # minimum range the table must cover (eV)
ALFA_GAP = 1e4                   # cm^-1: criterion of the "optical gap" estimated from the table


def ler_ref(path):
    """(E in increasing eV, n, k) from a DeltaPsi2 .ref file, or None."""
    t = open(path, 'rb').read().decode('latin-1')
    u = re.search(r'## UNIT:\s*\n(.*)\n', t)
    unid = u.group(1).strip() if u else 'eV'
    m = re.search(r'# DATA:\s*\n(.*)\n', t)
    if not m:
        return None
    cab = m.group(1).replace('\t', ' ').split()
    linhas = []
    for ln in t[m.end():].splitlines():
        try:
            linhas.append([float(x) for x in ln.split()])
        except ValueError:
            continue
    a3 = np.array([r[:3] for r in linhas if len(r) >= 3])
    if a3.size:
        x, c1, c2 = a3[:, 0], a3[:, 1], a3[:, 2]
        if (cab and cab[0] == 'nm') or unid == 'nm':
            x = 1239.84 / x
        eh_nk = 'n' in cab and 'k' in cab
    else:
        # old format: only two columns (e1, e2) on an implicit grid from
        # FIRST POINT to LAST POINT with NUMBER OF POINTS points
        a2 = np.array([r[:2] for r in linhas if len(r) == 2])
        g = [re.search(rf'# {c}:\s*\n\s*([-\d.eE+]+)', t) for c in
             ('FIRST POINT', 'LAST POINT', 'NUMBER OF POINTS')]
        if a2.size == 0 or not all(g):
            return None
        npts = int(float(g[2].group(1)))
        if npts != len(a2):
            return None
        x = np.linspace(float(g[0].group(1)), float(g[1].group(1)), npts)
        if unid == 'nm':
            x = 1239.84 / x
        c1, c2 = a2[:, 0], a2[:, 1]
        eh_nk = False
    if eh_nk:
        nk = c1 + 1j * c2
    else:                          # table in e1, e2
        nk = np.sqrt(c1 + 1j * c2)
    nk = np.where(nk.imag < 0, np.conj(nk), nk)
    o = np.argsort(x)
    x, nk = x[o], nk[o]
    _, iu = np.unique(x, return_index=True)
    return x[iu], nk.real[iu], np.abs(nk.imag[iu])


def egap_estimado(E, k):
    """First energy (from the bottom up) at which alpha = 4 pi k / lambda exceeds
    ALFA_GAP. None if the material is transparent over the whole table."""
    alfa = 4 * np.pi * k * E / 1239.84 * 1e7
    acima = np.nonzero(alfa >= ALFA_GAP)[0]
    if not len(acima) or acima[0] == 0:
        return None
    i = acima[0]
    return float(np.interp(ALFA_GAP, alfa[i - 1:i + 1], E[i - 1:i + 1]))


def main(pasta, saida):
    """Read all .ref files in the folder, filter them and write the database JSON."""
    vistos, mats = set(), []
    for f in sorted(glob.glob(os.path.join(pasta, '**', '*.ref'), recursive=True)):
        base = os.path.splitext(os.path.basename(f))[0].strip()
        if base in vistos:
            continue                   # the same file appears in more than one folder
        vistos.add(base)
        partes = base.split('_')
        fonte = partes[-1] if len(partes) > 1 and partes[-1] in FONTES else ''
        nome = '_'.join(partes[:-1]) if fonte else base
        nome = nome.strip().replace('_', ' ').replace('Geo2', 'GeO2')
        raiz = re.sub(r'-(ne|no|nE|nO|hexa-no|cub|monoclinic|cubic|100|110|111)$', '', nome)
        if raiz in METAIS or raiz in FORA or nome in METAIS:
            continue
        if re.search(r'-(ne|nE)$', nome) or 'T=' in nome or re.search(r'-(110|111)$', nome):
            continue
        r = ler_ref(f)
        if r is None:
            continue
        E, n, k = r
        if E.min() > E_MIN or E.max() < E_MAX:
            continue
        sel = (E >= 0.6) & (E <= 6.5)            # 190-2000 nm is enough for the program
        E, n, k = E[sel], n[sel], k[sel]
        if len(E) < 8:
            continue
        rotulo = f"{nome} ({FONTES.get(fonte, 'DeltaPsi2')})"
        eg = egap_estimado(E, k)
        mats.append({
            'nome': rotulo,
            'modelo': 'Tabela (n, k)',
            'params': ({'Egap': round(eg, 3)} if eg else {}),
            'tabela': {'E_eV': [round(float(v), 5) for v in E],
                       'n': [round(float(v), 5) for v in n],
                       'k': [round(float(v), 6) for v in k]},
            # faixa_nm is the THICKNESS range of the search (as in the LPP library);
            # the wavelength range covered by the table is stored separately
            'faixa_nm': [20, 2000],
            'faixa_espectral_nm': [round(1239.84 / float(E.max())), round(1239.84 / float(E.min()))],
            'fonte': (f'DeltaPsi2 (Horiba): {os.path.basename(f)}, tabela de '
                      f'{1239.84 / float(E.max()):.0f} a {1239.84 / float(E.min()):.0f} nm'),
            'grupo': 'banco',
        })
        if not np.any(k > 1e-4):
            mats[-1]['aviso'] = ('a tabela tem k = 0 em toda a faixa (sem borda de absorcao): '
                                 'vale so na regiao transparente do material')
    mats.sort(key=lambda m: m['nome'].lower())
    doc = {'_ajuda': ['Banco de dados de camadas prontas: indices n e k tabelados da '
                      'biblioteca de materiais do DeltaPsi2 (Horiba), da literatura '
                      '(Palik, Aspnes, Jellison) e da propria Horiba. Gerado por '
                      'data/tools/build_horiba_database.py. Sao valores de referencia: '
                      'um filme depositado no laboratorio pode ter n e gap diferentes '
                      '(densidade, composicao, cristalinidade).'],
           'materiais': mats}
    with open(saida, 'w', encoding='utf-8') as fh:
        json.dump(doc, fh, ensure_ascii=False, separators=(',', ':'))
    print(f'{len(mats)} materiais gravados em {saida}')


if __name__ == '__main__':
    aqui = os.path.dirname(os.path.abspath(__file__))
    main(sys.argv[1], os.path.join(aqui, '..', 'horiba_database.json'))
