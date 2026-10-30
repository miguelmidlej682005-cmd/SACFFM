# -*- mode: python ; coding: utf-8 -*-
# PyInstaller spec do SACFFM (modo pasta / onedir, sem UPX).
#   pyinstaller --noconfirm --clean SACFFM.spec
# Variaveis de ambiente:
#   SACFFM_SRC     pasta ProjetoMulticamadaV2 (padrao: ../ProjetoMulticamadaV2)
#   SACFFM_ASSETS  pasta com splash.png e sacffm.ico (padrao: build_assets)
#   SACFFM_SEM_SPLASH=1  gera sem tela de carregamento (Python sem tkinter)
import os

AQUI = os.path.abspath(SPECPATH)
SRC = os.path.abspath(os.environ.get('SACFFM_SRC', os.path.join(AQUI, '..', 'ProjetoMulticamadaV2')))
ASSETS = os.path.abspath(os.environ.get('SACFFM_ASSETS', os.path.join(AQUI, 'build_assets')))
ICO = os.path.join(ASSETS, 'sacffm.ico')

a = Analysis(
    [os.path.join(AQUI, 'sacffm_launcher.py')],
    pathex=[SRC],
    binaries=[],
    datas=[
        (os.path.join(SRC, 'data', 'biblioteca_materiais.json'), 'data'),
        (ICO, '.'),
    ],
    # a GUI importa estes modulos dentro de funcoes; listados para garantir
    hiddenimports=[
        'gui.analisador_novo', 'gui.mapa_erro', 'gui.stack_builder',
        'gui.simulator', 'gui.layer_editor', 'gui.help_dialog', 'gui.mapping_dialog',
        'core.motor_ajuste', 'core.motor_multicamada', 'core.franjas',
        'core.substrato', 'core.preprocess', 'core.recipes',
        'workers.optimizer', 'data.materials',
    ],
    hookspath=[],
    hooksconfig={'matplotlib': {'backends': ['QtAgg', 'Qt5Agg', 'Agg']}},
    runtime_hooks=[],
    excludes=['tkinter', 'IPython', 'jupyter', 'notebook', 'pytest', 'experimental',
              'PyQt5.QtWebEngine', 'PyQt5.QtWebEngineWidgets', 'PyQt5.QtWebEngineCore',
              'PyQt5.QtQml', 'PyQt5.QtQuick', 'PyQt5.QtMultimedia', 'PyQt5.QtBluetooth'],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

USAR_SPLASH = not os.environ.get('SACFFM_SEM_SPLASH')
splash = None if not USAR_SPLASH else Splash(
    os.path.join(ASSETS, 'splash.png'),
    binaries=a.binaries,
    datas=a.datas,
    text_pos=(302, 262),
    text_size=11,
    text_color='#dce6f2',
    text_default='Iniciando...',
    always_on_top=True,
)

exe = EXE(
    pyz,
    a.scripts,
    *([splash] if splash else []),
    [],
    exclude_binaries=True,
    name='SACFFM',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,                      # UPX aumenta muito os falsos positivos de antivirus
    console=False,
    disable_windowed_traceback=False,
    icon=ICO,
    version=os.path.join(AQUI, 'version_info.txt'),
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    *([splash.binaries] if splash else []),
    strip=False,
    upx=False,
    name='SACFFM',
)
