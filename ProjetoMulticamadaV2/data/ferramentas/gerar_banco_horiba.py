"""gerar_banco_horiba.py - converte a biblioteca de materiais do DeltaPsi2
(Horiba, arquivos .ref com n e k tabelados) em data/banco_horiba.json, o
"banco de dados" de camadas prontas do montador de empilhamento.

    python data/ferramentas/gerar_banco_horiba.py <pasta Materials do DeltaPsi2>

Entram so os materiais que fazem sentido como filme fino medido por
transmitancia no UV-Vis-NIR: semicondutores, oxidos, nitretos e afins cuja
tabela cobre ao menos 1,5-4,0 eV (310-830 nm). Ficam de fora metais (opacos),
liquidos, o 'Void', variantes em temperatura, orientacoes cristalinas
repetidas e o indice extraordinario (-ne) de cristais anisotropicos (em
incidencia normal sobre filme com eixo c perpendicular vale o ordinario).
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
E_MIN, E_MAX = 1.5, 4.0          # faixa minima que a tabela precisa cobrir (eV)
ALFA_GAP = 1e4                   # cm^-1: criterio do "gap optico" estimado da tabela


def ler_ref(path):
    """(E em eV crescente, n, k) de um .ref do DeltaPsi2, ou None."""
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
        # formato antigo: so duas colunas (e1, e2) numa grade implicita de
        # FIRST POINT a LAST POINT com NUMBER OF POINTS pontos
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
    else:                          # tabela em e1, e2
        nk = np.sqrt(c1 + 1j * c2)
    nk = np.where(nk.imag < 0, np.conj(nk), nk)
    o = np.argsort(x)
    x, nk = x[o], nk[o]
    _, iu = np.unique(x, return_index=True)
    return x[iu], nk.real[iu], np.abs(nk.imag[iu])


def egap_estimado(E, k):
    """Primeira energia (de baixo para cima) em que alfa = 4 pi k / lambda passa
    de ALFA_GAP. None se o material for transparente em toda a tabela."""
    alfa = 4 * np.pi * k * E / 1239.84 * 1e7
    acima = np.nonzero(alfa >= ALFA_GAP)[0]
    if not len(acima) or acima[0] == 0:
        return None
    i = acima[0]
    return float(np.interp(ALFA_GAP, alfa[i - 1:i + 1], E[i - 1:i + 1]))


def main(pasta, saida):
    """Le todos os .ref da pasta, filtra e grava o JSON do banco."""
    vistos, mats = set(), []
    for f in sorted(glob.glob(os.path.join(pasta, '**', '*.ref'), recursive=True)):
        base = os.path.splitext(os.path.basename(f))[0].strip()
        if base in vistos:
            continue                   # o mesmo arquivo aparece em mais de uma pasta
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
        sel = (E >= 0.6) & (E <= 6.5)            # 190-2000 nm basta para o programa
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
            # faixa_nm e a faixa de ESPESSURA da busca (como na biblioteca do LPP);
            # a faixa de comprimento de onda coberta pela tabela vai a parte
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
                      'data/ferramentas/gerar_banco_horiba.py. Sao valores de referencia: '
                      'um filme depositado no laboratorio pode ter n e gap diferentes '
                      '(densidade, composicao, cristalinidade).'],
           'materiais': mats}
    with open(saida, 'w', encoding='utf-8') as fh:
        json.dump(doc, fh, ensure_ascii=False, separators=(',', ':'))
    print(f'{len(mats)} materiais gravados em {saida}')


if __name__ == '__main__':
    aqui = os.path.dirname(os.path.abspath(__file__))
    main(sys.argv[1], os.path.join(aqui, '..', 'banco_horiba.json'))
