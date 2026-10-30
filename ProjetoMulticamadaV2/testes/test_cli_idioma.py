"""Testes da leitura de arquivos, da traducao e da linha de comando
(rodar com:  python -m pytest testes  na pasta do programa).

O teste de ponta a ponta da linha de comando ajusta um espectro sintetico de
uma camada transparente (Cauchy) e confere a espessura e o indice; leva cerca
de um minuto.
"""
import json
import os
import subprocess
import sys

import numpy as np
import pytest

RAIZ = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
sys.path.insert(0, RAIZ)
from core.leitura import carregar_csv, validar_espectro  # noqa: E402
from core import idioma  # noqa: E402


def test_leitura_virgula_decimal_e_energia(tmp_path):
    """Ponto e virgula como separador, virgula decimal, eixo em eV."""
    E = np.linspace(1.2, 4.0, 60)
    p = tmp_path / 'a.csv'
    p.write_text('E (eV);T (%)\n' + '\n'.join(f'{e:.4f};{50 + e:.3f}'.replace('.', ',') for e in E))
    d = carregar_csv(str(p))
    assert d.shape == (60, 2)
    assert np.all(np.diff(d[:, 0]) > 0)                      # ordenado em nm
    assert d[0, 0] == pytest.approx(1239.84 / 4.0, rel=1e-4)
    ok, msg, frac = validar_espectro(d, 'a.csv')
    assert ok and not frac


def test_leitura_recusa_arquivo_curto(tmp_path):
    p = tmp_path / 'b.csv'
    p.write_text('400,50\n500,60\n')
    ok, msg, _ = validar_espectro(carregar_csv(str(p)), 'b.csv')
    assert not ok and msg


def test_traducao():
    idioma.definir_idioma('en')
    tr = idioma.tr
    assert tr('Erro') == 'Error'
    assert tr('Error') == 'Error'                             # nao traduz de novo
    assert tr('Filme carregado: x.csv') == 'Film loaded: x.csv'
    assert tr('  Tauc-Lorentz (Semicondutor): RMS total = 0.46 %T') == \
        '  Tauc-Lorentz (semiconductor): RMS total = 0.46 %T'
    assert tr('Errata') == 'Errata'                           # so palavra inteira
    idioma.definir_idioma('pt')
    assert tr('Erro') == 'Erro'
    idioma.definir_idioma('en')


def test_cli_materials():
    out = subprocess.run([sys.executable, os.path.join(RAIZ, 'cli.py'), 'materials'],
                         capture_output=True, text=True, check=True).stdout
    assert 'GaN (S_0_60)' in out


def test_cli_fit_sintetico(tmp_path):
    """Filme transparente de 600 nm (Cauchy A = 2,0, B = 0,02) sobre vidro n = 1,52."""
    from core import motor_ajuste as MA
    lam = np.linspace(400, 1100, 351)
    p = {'_modelo': 'Cauchy (Transparente)', 'espessura': 600.0, 'A': 2.0, 'B': 0.02,
         'C': 0.0, 'k_amp': 0.0, 'k_exp': 0.0}
    T = MA._T(lam, p, np.full_like(lam, 1.52), np.zeros_like(lam))
    n633 = float(np.interp(633, lam, MA._indice(lam, p).real))
    film = tmp_path / 'film.csv'
    np.savetxt(film, np.column_stack([lam, 100 * T]), delimiter=',')
    sub = tmp_path / 'glass.csv'
    R = ((1.52 - 1) / 2.52) ** 2
    np.savetxt(sub, np.column_stack([lam, np.full_like(lam, 100 * (1 - R) ** 2 / (1 - R ** 2))]),
               delimiter=',')
    res = tmp_path / 'r.json'
    subprocess.run([sys.executable, os.path.join(RAIZ, 'cli.py'), 'fit', str(film),
                    '--substrate', str(sub), '--out', str(res), '-q'], check=True)
    r = json.loads(res.read_text())
    assert r['thickness_nm'] == pytest.approx(600, abs=6)
    assert r['n_633nm'] == pytest.approx(n633, abs=0.02)
    assert r['rms_pct']['total'] < 0.2
