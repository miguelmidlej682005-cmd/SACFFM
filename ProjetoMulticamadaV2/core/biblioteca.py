"""biblioteca.py - Monocamadas conhecidas usadas para montar o empilhamento.

Os materiais vem de tres arquivos e formam dois grupos no seletor:

  Monocamadas medidas ('medida')
    - data/biblioteca_materiais.json: as monocamadas de referencia do LPP
      (GaN/AlGaN de Horta et al.), ajustadas pelo proprio programa;
    - biblioteca_usuario.json, na pasta do usuario: as monocamadas que o
      usuario cadastra (botao "Cadastrar nova camada" ou "Salvar material na
      biblioteca"). Fica fora da pasta do programa porque ela pode ser
      somente leitura depois de instalado.
  Banco de dados ('banco')
    - data/banco_horiba.json: n e k tabelados da biblioteca do DeltaPsi2
      (Horiba), gerado por data/ferramentas/gerar_banco_horiba.py.

Um material medido guarda o MODELO e os parametros do ajuste (Tauc-Lorentz,
Cauchy...); um material do banco guarda a TABELA n, k em energia.
"""
import json
import os

from core import motor_multicamada as mm

GRUPO_MEDIDA = 'medida'
GRUPO_BANCO = 'banco'
TAM_NOME = 60


def caminho_banco():
    """JSON do banco de dados (n, k tabelados)."""
    return os.path.join(os.path.dirname(__file__), '..', 'data', 'banco_horiba.json')


def caminho_usuario():
    """JSON das monocamadas cadastradas pelo usuario (pasta do usuario).
    A variavel SACFFM_BIB_USUARIO troca o caminho (usada nos testes)."""
    p = os.environ.get('SACFFM_BIB_USUARIO')
    if p:
        return p
    base = os.environ.get('APPDATA') or os.path.expanduser('~/.config')
    return os.path.join(base, 'SACFFM', 'biblioteca_usuario.json')


def _ler(path):
    """Lista de materiais de um JSON da biblioteca; [] se nao existir ou estiver ruim."""
    try:
        with open(path, encoding='utf-8') as f:
            d = json.load(f)
        mats = d.get('materiais', []) if isinstance(d, dict) else []
        return [m for m in mats if isinstance(m, dict) and m.get('nome')]
    except Exception:
        return []


def carregar_tudo():
    """Todos os materiais, primeiro os medidos (laboratorio e usuario), depois o
    banco. Cada um ganha 'grupo' e 'origem' ('laboratorio', 'usuario', 'banco')."""
    try:
        lab = mm.carregar_biblioteca()
    except Exception:
        lab = []
    out, nomes = [], set()
    for origem, grupo, mats in (('laboratorio', GRUPO_MEDIDA, lab),
                                ('usuario', GRUPO_MEDIDA, _ler(caminho_usuario())),
                                ('banco', GRUPO_BANCO, _ler(caminho_banco()))):
        for m in mats:
            if m['nome'] in nomes:
                continue            # nome repetido: vale o primeiro
            nomes.add(m['nome'])
            out.append(dict(m, grupo=grupo, origem=origem))
    return out


def validar_nome(nome, mats=None, substituir=False):
    """Confere o nome de uma camada nova. Retorna a mensagem de erro, ou '' se o
    nome serve. Com substituir=True, um nome que ja e do usuario e aceito."""
    nome = (nome or '').strip()
    if not nome:
        return 'Digite um nome para a camada.'
    if len(nome) > TAM_NOME:
        return f'O nome pode ter no maximo {TAM_NOME} caracteres.'
    mats = carregar_tudo() if mats is None else mats
    for m in mats:
        if m['nome'].strip().lower() == nome.lower():
            if m.get('origem') == 'usuario' and substituir:
                return ''
            if m.get('origem') == 'usuario':
                return f'Ja existe uma camada cadastrada com o nome "{m["nome"]}".'
            return (f'"{m["nome"]}" ja e um material do '
                    + ('banco de dados.' if m.get('grupo') == GRUPO_BANCO
                       else 'laboratorio.') + ' Escolha outro nome.')
    return ''


def material_de_ajuste(nome, r, fonte=''):
    """Monta o material da biblioteca a partir do resultado de ajustar_auto (usa
    o ajuste HOMOGENEO em r['para_biblioteca'], o mesmo que o motor multicamada
    usa). Levanta ValueError se o ajuste nao tiver o que guardar."""
    pb = (r or {}).get('para_biblioteca')
    if not pb:
        raise ValueError('O ajuste nao tem um modelo de monocamada para guardar.')
    p = {k: float(v) for k, v in pb['params'].items()
         if k not in ('_modelo', 'espessura', 'grad_n')}
    return {'nome': nome.strip(), 'modelo': pb['modelo'], 'params': p,
            'espessura_nm': round(float(pb['params'].get('espessura', 0))),
            'faixa_nm': [20, 2000], 'fonte': fonte or 'GUI',
            'rms_calibracao': round(float(pb['rms']), 2)}


def _gravar_usuario(mats):
    """Grava a lista do usuario de forma segura (arquivo temporario + troca).
    Um arquivo existente que nao da para ler (corrompido) e guardado ao lado
    como .corrompido antes de ser substituido, para nao perder nada."""
    path = caminho_usuario()
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    if os.path.exists(path):
        try:
            with open(path, encoding='utf-8') as f:
                json.load(f)
        except Exception:
            import shutil
            shutil.copyfile(path, path + '.corrompido')
    doc = {'_ajuda': ['Monocamadas cadastradas no SACFFM por este usuario.'],
           'materiais': mats}
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(doc, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def salvar_material(mat, substituir=False):
    """Acrescenta (ou substitui, se substituir=True) uma camada do usuario.
    Levanta ValueError com a mensagem para o usuario se o nome nao servir."""
    erro = validar_nome(mat.get('nome'), substituir=substituir)
    if erro:
        raise ValueError(erro)
    mats = [m for m in _ler(caminho_usuario())
            if m['nome'].strip().lower() != mat['nome'].strip().lower()]
    limpo = {k: v for k, v in mat.items() if k not in ('grupo', 'origem')}
    mats.append(limpo)
    _gravar_usuario(mats)
    return dict(limpo, grupo=GRUPO_MEDIDA, origem='usuario')


def remover_material(nome):
    """Apaga uma camada cadastrada pelo usuario. Retorna True se apagou."""
    mats = _ler(caminho_usuario())
    resto = [m for m in mats if m['nome'] != nome]
    if len(resto) == len(mats):
        return False
    _gravar_usuario(resto)
    return True
