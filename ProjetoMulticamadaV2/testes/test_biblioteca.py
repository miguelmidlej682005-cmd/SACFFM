"""Testes da biblioteca de camadas: banco de dados (tabelas n, k), camadas
cadastradas pelo usuario e o uso de uma camada do banco num empilhamento."""
import json
import os

import numpy as np
import pytest

from core import biblioteca as bib
from core import motor_multicamada as mm


@pytest.fixture
def usuario(tmp_path, monkeypatch):
    """Arquivo do usuario numa pasta temporaria."""
    p = tmp_path / 'biblioteca_usuario.json'
    monkeypatch.setenv('SACFFM_BIB_USUARIO', str(p))
    return p


def _r_falso(d=250.0, rms=0.4):
    """Resultado minimo de ajustar_auto com o que material_de_ajuste usa."""
    p = {'espessura': d, 'Egap': 3.4, 'permissiv_fundo': 2.4, '_modelo': 'x'}
    return {'para_biblioteca': {'modelo': 'Tauc-Lorentz (Semicondutor)', 'params': p, 'rms': rms}}


def test_banco_carrega_tabelas_coerentes(usuario):
    mats = bib.carregar_tudo()
    banco = [m for m in mats if m['grupo'] == bib.GRUPO_BANCO]
    medidas = [m for m in mats if m['grupo'] == bib.GRUPO_MEDIDA]
    assert len(banco) >= 80 and len(medidas) >= 10
    assert mats.index(medidas[-1]) < mats.index(banco[0])     # medidas primeiro
    for m in banco:
        t = m['tabela']
        E = np.asarray(t['E_eV'])
        assert len(E) == len(t['n']) == len(t['k']) >= 8
        assert np.all(np.diff(E) > 0)
        assert E.min() <= 1.5 and E.max() >= 4.0
        assert m['faixa_nm'] == [20, 2000]             # faixa de ESPESSURA da busca
        assert min(t['n']) > 0 and min(t['k']) >= 0


def test_indice_tabela_interpola_e_desloca_gap():
    m = next(x for x in bib.carregar_tudo() if x['nome'] == 'GaN (Horiba Jobin Yvon)')
    E = np.asarray(m['tabela']['E_eV'])
    lam = 1239.84 / E[5:8]
    nk = mm._indice(lam, m)
    assert np.allclose(nk.real, m['tabela']['n'][5:8], atol=1e-6)
    assert np.allclose(nk.imag, m['tabela']['k'][5:8], atol=1e-6)
    # escala de indice so em n
    assert np.allclose(mm._indice(lam, m, 1.02).real, 1.02 * nk.real)
    # Egap 0,1 eV maior desloca a tabela: nk(E) passa a valer nk_ref(E - 0,1)
    eg = m['params']['Egap']
    lam2 = 1239.84 / (E[20] + 0.1)
    assert np.isclose(mm._indice(np.array([lam2]), m, 1.0, eg + 0.1).real[0], m['tabela']['n'][20], atol=1e-6)
    # fora da tabela: valor da ponta, sem NaN
    assert np.all(np.isfinite(mm._indice(np.array([2000.0, 150.0]), m)))


def test_validar_nome(usuario):
    mats = bib.carregar_tudo()
    assert bib.validar_nome('', mats)
    assert bib.validar_nome('   ', mats)
    assert bib.validar_nome('x' * 61, mats)
    assert 'laboratorio' in bib.validar_nome('gan (s_0_60)', mats)
    assert 'banco' in bib.validar_nome('SIO2 (Horiba Jobin Yvon)', mats)
    assert bib.validar_nome('ZnO amostra 12', mats) == ''


def test_salvar_substituir_remover(usuario):
    mat = bib.material_de_ajuste('  ZnO 12 ', _r_falso(), fonte='teste')
    assert mat['nome'] == 'ZnO 12' and 'espessura' not in mat['params'] and '_modelo' not in mat['params']
    bib.salvar_material(mat)
    assert [m['nome'] for m in json.load(open(usuario))['materiais']] == ['ZnO 12']
    with pytest.raises(ValueError):
        bib.salvar_material(dict(mat, nome='zno 12'))                # mesmo nome, sem substituir
    bib.salvar_material(dict(mat, nome='zno 12', fonte='nova'), substituir=True)
    lista = json.load(open(usuario))['materiais']
    assert len(lista) == 1 and lista[0]['fonte'] == 'nova'
    with pytest.raises(ValueError):
        bib.salvar_material(dict(mat, nome='GaN (S_0_60)'), substituir=True)   # do laboratorio
    nomes = [m['nome'] for m in bib.carregar_tudo()]
    assert 'zno 12' in nomes and nomes.index('zno 12') < nomes.index('SiO2 (Horiba Jobin Yvon)')
    assert bib.remover_material('zno 12') and not bib.remover_material('zno 12')
    with pytest.raises(ValueError):
        bib.material_de_ajuste('a', {})


def test_arquivo_corrompido_e_guardado(usuario):
    usuario.write_text('{nao e json')
    assert all(m['origem'] != 'usuario' for m in bib.carregar_tudo())
    bib.salvar_material(bib.material_de_ajuste('A', _r_falso()))
    assert os.path.exists(str(usuario) + '.corrompido')
    assert [m['nome'] for m in json.load(open(usuario))['materiais']] == ['A']


def test_empilhamento_com_camada_do_banco_recupera_espessura():
    """Espectro sintetico de Si3N4 (tabela do banco) sobre vidro: o ajuste de
    empilhamento com essa camada recupera a espessura."""
    m = next(x for x in bib.carregar_tudo() if x['nome'] == 'Si3N4 (Palik)')
    lam = np.linspace(350, 1000, 300)
    n_sub, k_sub = np.full_like(lam, 1.52), np.zeros_like(lam)
    T = mm._tmm(lam, [m], [310.0], [1.0], [None], n_sub, k_sub)
    r = mm.ajustar_multicamada(lam, T, n_sub, k_sub, [{'material': m, 'faixa': [20, 2000]}],
                               extrair_material=False)
    assert abs(r['espessuras'][0] - 310.0) < 6
    assert r['erros']['total'] < 0.3
    assert r['tem_gap'] == ['Egap' in m['params']]
