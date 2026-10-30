"""montar_portatil.py - monta o pacote do SACFFM para Windows que se instala
so com o .zip (sem internet e sem administrador no computador de destino).

    python montar_portatil.py <versao> <pasta de saida>

Roda em qualquer sistema com internet (inclusive Linux). Baixa o Python para
Windows do pacote oficial "python" do NuGet (o mesmo do python.org, ja
extraido), baixa as rodas win_amd64 de numpy, scipy, matplotlib e PyQt5 do
PyPI, abre as rodas dentro de python/Lib/site-packages e junta o codigo do
repositorio (pasta app), o icone e os .bat de instalacao. O resultado e
SACFFM_<versao>_Windows.zip.

Os .pyc sao gerados aqui com um Python da MESMA versao (3.13), em modo
'unchecked-hash', para a primeira abertura nao ficar lenta.
"""
import compileall
import glob
import os
import shutil
import subprocess
import sys
import urllib.request
import zipfile

PY_VER = '3.13.17'
PACOTES = ['PyQt5==5.15.11', 'numpy==2.5.3', 'scipy==1.18.1', 'matplotlib==3.11.2']
AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.abspath(os.path.join(AQUI, '..', '..'))
FORA_DO_APP = ('ruins', '__pycache__', '.pytest_cache')   # e as pastas tmp_* do robo


def baixar_python(dest, cache):
    """Python para Windows x64 (pasta tools do pacote NuGet) em dest."""
    nupkg = os.path.join(cache, f'python.{PY_VER}.nupkg')
    if not os.path.exists(nupkg):
        urllib.request.urlretrieve(
            f'https://api.nuget.org/v3-flatcontainer/python/{PY_VER}/python.{PY_VER}.nupkg', nupkg)
    with zipfile.ZipFile(nupkg) as z:
        for nome in z.namelist():
            if nome.startswith('tools/') and not nome.endswith('/'):
                alvo = os.path.join(dest, nome[len('tools/'):])
                os.makedirs(os.path.dirname(alvo), exist_ok=True)
                with z.open(nome) as a, open(alvo, 'wb') as b:
                    shutil.copyfileobj(a, b)


def instalar_rodas(site, cache):
    """Baixa as rodas win_amd64 e as abre em site-packages (instalar uma roda
    e, no essencial, descompacta-la)."""
    rodas = os.path.join(cache, 'rodas')
    subprocess.check_call([sys.executable, '-m', 'pip', 'download', '-q', '--only-binary=:all:',
                           '--platform', 'win_amd64', '--python-version', PY_VER[:4],
                           '--implementation', 'cp', '-d', rodas] + PACOTES)
    for r in sorted(glob.glob(os.path.join(rodas, '*.whl'))):
        with zipfile.ZipFile(r) as z:
            z.extractall(site)


def copiar_app(dest):
    """Codigo do SACFFM (ProjetoMulticamadaV2) sem saidas de teste."""
    src = os.path.join(RAIZ, 'ProjetoMulticamadaV2')

    def ignorar(pasta, nomes):
        return [n for n in nomes if n.startswith('tmp_') or n in FORA_DO_APP]
    shutil.copytree(src, dest, ignore=ignorar)
    shutil.copy(os.path.join(RAIZ, 'LICENSE'), dest)


def main(versao, saida):
    """Monta a pasta SACFFM_<versao> e o zip."""
    if sys.version_info[:2] != (3, 13):
        sys.exit('rode com Python 3.13 (os .pyc precisam ser da mesma versao do pacote)')
    cache = os.path.join(saida, '_cache'); os.makedirs(cache, exist_ok=True)
    nome = f'SACFFM_{versao}'
    pasta = os.path.join(saida, nome)
    shutil.rmtree(pasta, ignore_errors=True)
    os.makedirs(pasta)
    print('Python para Windows...'); baixar_python(os.path.join(pasta, 'python'), cache)
    site = os.path.join(pasta, 'python', 'Lib', 'site-packages')
    print('numpy, scipy, matplotlib, PyQt5...'); instalar_rodas(site, cache)
    print('codigo do SACFFM...'); copiar_app(os.path.join(pasta, 'app'))
    for f in ('INSTALAR.bat', 'DESINSTALAR.bat', 'Abrir SACFFM sem instalar.bat',
              'atalhos.ps1', 'LEIA-ME.txt'):
        shutil.copy(os.path.join(AQUI, f), pasta)
    ico = os.path.join(AQUI, '..', 'build_assets', 'sacffm.ico')
    if not os.path.exists(ico):
        subprocess.check_call([sys.executable, os.path.join(AQUI, '..', 'make_assets.py'),
                               '--saida', os.path.join(AQUI, '..', 'build_assets')])
    shutil.copy(ico, pasta)
    with open(os.path.join(pasta, 'app', 'VERSAO.txt'), 'w') as f:
        f.write(versao + '\n')
    print('pre-compilando...')
    from py_compile import PycInvalidationMode
    for d in (os.path.join(pasta, 'app'), os.path.join(pasta, 'python', 'Lib')):
        compileall.compile_dir(d, quiet=1, workers=0,
                               invalidation_mode=PycInvalidationMode.UNCHECKED_HASH)
    zp = os.path.join(saida, f'{nome}_Windows.zip')
    print('zip...')
    if os.path.exists(zp):
        os.remove(zp)
    shutil.make_archive(zp[:-4], 'zip', saida, nome)
    print('pronto:', zp, f'({os.path.getsize(zp) / 1e6:.0f} MB)')


if __name__ == '__main__':
    main(sys.argv[1], os.path.abspath(sys.argv[2]))
