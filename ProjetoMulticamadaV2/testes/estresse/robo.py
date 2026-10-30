"""
robo.py - testes de estresse da janela do SACFFM, sem fechar a janela.

    python robo.py <pasta ProjetoMulticamadaV2> <cenario> <saida.json>

Usa a janela real (Analisador) fora da tela. Os dialogos de arquivo,
mensagens e caixas de texto sao trocados por respostas programadas; toda
excecao nao tratada (inclusive dentro de slots do Qt) e registrada.
"""
import json
import os
import sys
import time
import traceback

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
SRC = os.path.abspath(sys.argv[1])
CEN = sys.argv[2]
SAIDA = sys.argv[3]
sys.path.insert(0, SRC)
os.environ['MPLBACKEND'] = 'Qt5Agg'

AM = os.environ.get('SACFFM_AMOSTRAS', '/mnt/project-files/5_pt1/amostras_de_teste')
MONO = os.path.join(AM, '1_monocamadas')
MULTI = os.path.join(AM, '2_multicamadas')
RUINS = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'ruins')
TMP = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'tmp_' + CEN + os.environ.get('SEMENTE', ''))
os.makedirs(TMP, exist_ok=True)
VIDRO = os.path.join(MONO, 'vidro.csv')

from PyQt5 import QtWidgets
from PyQt5.QtWidgets import QApplication, QMessageBox, QFileDialog, QInputDialog
from PyQt5.QtGui import QCloseEvent

app = QApplication(sys.argv)

registro = {'cenario': CEN, 'excecoes': [], 'mensagens': [], 'passos': [], 'checagens': []}
_passo = ['inicio']


def passo(txt):
    _passo[0] = txt
    registro['passos'].append([round(time.time() - T0, 1), txt])
    print(f'[{time.time() - T0:7.1f}s] {txt}', flush=True)


def gancho(t, v, tb):
    registro['excecoes'].append({'passo': _passo[0],
                                 'tb': ''.join(traceback.format_exception(t, v, tb))})
    print('!! EXCECAO em', _passo[0], v, flush=True)


sys.excepthook = gancho

# ── respostas programadas ──────────────────────────────────────────────
fila_abrir, fila_salvar = [], []


def _msg(tipo):
    def f(parent, titulo, texto, *a, **k):
        registro['mensagens'].append({'passo': _passo[0], 'tipo': tipo,
                                      'titulo': titulo, 'texto': str(texto)[:400]})
        return resposta_pergunta[0] if tipo == 'question' else QMessageBox.Ok
    return staticmethod(f)


# o que o "usuario" responde nas perguntas Sim/Nao (os cenarios podem trocar)
resposta_pergunta = [QMessageBox.Yes]


for _t in ('information', 'warning', 'critical', 'question'):
    setattr(QMessageBox, _t, _msg(_t))
QFileDialog.getOpenFileName = staticmethod(lambda *a, **k: (fila_abrir.pop(0) if fila_abrir else '', ''))
QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: (fila_salvar.pop(0) if fila_salvar else '', ''))
QInputDialog.getText = staticmethod(lambda *a, **k: ('Material teste robo', True))

from gui import analisador_novo as an        # noqa: E402
from gui.mapa_erro import MapaErroDialog     # noqa: E402
from gui.help_dialog import HelpDialog       # noqa: E402
from gui.layer_editor import LayerEditorDialog  # noqa: E402

# o mapa de erro e os outros dialogos modais: roda uma acao e fecha
acao_mapa = [None]


def _exec_mapa(self):
    self.show()
    app.processEvents()
    if acao_mapa[0]:
        acao_mapa[0](self)
    self.close()
    return 0


MapaErroDialog.exec_ = _exec_mapa
HelpDialog.exec_ = lambda self: (self.show(), app.processEvents(), self.close(), 0)[-1]
LayerEditorDialog.exec_ = lambda self: (self.show(), app.processEvents(), self.validate_and_accept(), 1)[-1]

# biblioteca numa pasta temporaria (nao suja a original)
import shutil                                   # noqa: E402
import core.motor_multicamada as mm             # noqa: E402
_bib = os.path.join(TMP, 'biblioteca_materiais.json')
shutil.copyfile(os.path.join(SRC, 'data', 'biblioteca_materiais.json'), _bib)
mm.caminho_biblioteca = lambda: _bib

T0 = time.time()
w = an.Analisador()
w.show()


# ── utilitarios ────────────────────────────────────────────────────────
def esperar(cond, limite=600, rotulo=''):
    t = time.time()
    while not cond():
        app.processEvents()
        time.sleep(0.02)
        if time.time() - t > limite:
            registro['checagens'].append({'passo': _passo[0], 'ok': False,
                                          'txt': f'tempo esgotado esperando {rotulo}'})
            return False
    return True


def ocioso():
    return w.thread is None or not w.thread.isRunning()


def esperar_ajuste(limite=900):
    app.processEvents()
    return esperar(lambda: ocioso() and w.btn_fit.isEnabled(), limite, 'fim do ajuste')


def checar(cond, txt):
    registro['checagens'].append({'passo': _passo[0], 'ok': bool(cond), 'txt': txt})
    if not cond:
        print('!! FALHOU:', txt, flush=True)


def abrir_filme(p):
    passo('carregar filme ' + os.path.basename(p))
    fila_abrir.append(p)
    w.btn_film.click()
    app.processEvents()


def abrir_sub(p):
    passo('carregar substrato ' + os.path.basename(p))
    fila_abrir.append(p)
    w.btn_sub.click()
    app.processEvents()


def todas_vistas(rotulo=''):
    for i in range(w.combo_vista.count()):
        passo(f'vista {w.combo_vista.itemText(i)} {rotulo}')
        w.combo_vista.setCurrentIndex(i)
        app.processEvents()
    w.combo_vista.setCurrentIndex(0)


def coerente(rotulo):
    """O resultado na tela pertence ao filme carregado? (compara o ajuste com o
    dado ATUAL: se o ajuste for de outro espectro, o erro explode)"""
    import numpy as np
    r = w.resultado
    if r is None or w.data_film is None or len(w.data_film) == 0:
        return
    lam = w.data_film[:, 0]
    checar(len(r['lam']) == len(r['T_fit']), f'{rotulo}: lam e T_fit do ajuste tem o mesmo tamanho')
    checar(len(r['lam']) == len(lam), f'{rotulo}: ajuste com o mesmo numero de pontos do filme')
    try:
        Tn = np.interp(r['lam'], lam, w.data_film[:, 1])
        sel = (np.asarray(r['lam']) > 350) & (np.asarray(r['lam']) < 1100)
        rms = float(np.sqrt(np.nanmean((np.asarray(r['T_fit'])[sel] * 100 - Tn[sel]) ** 2)))
        ref = float(r['erros']['total'])
        checar(rms < 3 * ref + 1.5, f'{rotulo}: ajuste na tela casa com o filme carregado '
                                    f'(RMS contra o dado atual {rms:.2f} x erro do ajuste {ref:.2f})')
    except Exception as e:
        checar(False, f'{rotulo}: nao deu para comparar ajuste e filme ({e})')


def ajustar(rotulo='', limite=900):
    passo('AJUSTAR ' + rotulo)
    w.btn_fit.click()
    app.processEvents()
    ok = esperar_ajuste(limite)
    checar(ok and w.resultado is not None, f'ajuste {rotulo} terminou com resultado')
    coerente(rotulo)
    return w.resultado


def montar_stack(nomes):
    w.chk_desconhecida.setChecked(False)
    w.lista_cam.clear()
    for nm in nomes:
        i = w.combo_mat.findText(nm)
        checar(i >= 0, f'material {nm} existe no combo')
        w.combo_mat.setCurrentIndex(i)
        w.btn_addc.click()
    app.processEvents()


def mapa(res=20, fechar_cedo=False, exportar=True):
    def acao(dlg):
        dlg.spin_res.setValue(res)
        passo('mapa: gerar')
        dlg.btn_run.click()
        if fechar_cedo:
            for _ in range(5):
                app.processEvents(); time.sleep(0.05)
            passo('mapa: fechar antes de terminar')
            return
        esperar(lambda: dlg.btn_run.isEnabled(), 300, 'mapa')
        checar(dlg.dados is not None, 'mapa gerado')
        if exportar and dlg.dados is not None:
            fila_salvar.append(os.path.join(TMP, 'mapa.png')); dlg.export_png()
            fila_salvar.append(os.path.join(TMP, 'mapa.csv')); dlg.export_csv()
        # troca de eixo e gera de novo
        if dlg.cx.count() > 2:
            dlg.cy.setCurrentIndex((dlg.cy.currentIndex() + 1) % dlg.cy.count())
            passo('mapa: trocar eixo Y e gerar')
            dlg.btn_run.click()
            esperar(lambda: dlg.btn_run.isEnabled(), 300, 'mapa 2')
    acao_mapa[0] = acao
    passo('abrir mapa de erro')
    w.abrir_mapa_erro()
    app.processEvents()


def exportar(nome):
    passo('exportar csv/png ' + nome)
    fila_salvar.append(os.path.join(TMP, nome + '.csv')); w.btn_csv.click()
    fila_salvar.clear()   # exportar recusado (ajuste rodando) nao consome o nome
    fila_salvar.append(os.path.join(TMP, nome + '.png')); w.btn_png.click()
    app.processEvents()


def m(n):
    return os.path.join(MONO, n + '.csv')


def tm(n):
    return os.path.join(MULTI, n + '.csv')


# ── cenarios ───────────────────────────────────────────────────────────
def c_sequencia_mono():
    """Varias monocamadas seguidas, alternando ordem filme/substrato."""
    for i, n in enumerate(['S_50_60', 'S_0_60', 'S_75_30', 'S_100_90', 'S_50_60']):
        if i % 2 == 0:
            abrir_sub(VIDRO); abrir_filme(m(n))
        else:
            abrir_filme(m(n)); abrir_sub(VIDRO)
        todas_vistas('antes do ajuste')
        r = ajustar(n)
        if r:
            registro['checagens'].append({'passo': n, 'ok': True,
                'txt': f"{n}: d={r['params'].get('espessura', 0):.1f} nm, erro={r['erros']['total']:.2f}"})
        todas_vistas('depois do ajuste')
        exportar(n)


def c_ordem_substrato():
    """Substrato antes x depois do filme: o resultado deve ser o mesmo."""
    abrir_sub(VIDRO); abrir_filme(m('S_50_60'))
    r1 = ajustar('substrato antes')
    d1 = r1['params']['espessura'] if r1 else None
    abrir_filme(m('S_50_60')); abrir_sub(VIDRO)
    r2 = ajustar('substrato depois')
    d2 = r2['params']['espessura'] if r2 else None
    checar(d1 is not None and d2 is not None and abs(d1 - d2) < 5,
           f'mesma espessura nas duas ordens ({d1} x {d2})')
    passo('sem substrato (n constante)')
    w.rb_vidro.setChecked(True)
    ajustar('n constante')
    passo('volta para derivar do medido')
    w.rb_medido.setChecked(True)
    ajustar('medido de novo')


def c_ajuste_repetido():
    """AJUSTAR varias vezes seguidas, inclusive durante o ajuste."""
    abrir_filme(m('S_75_60')); abrir_sub(VIDRO)
    ds = []
    for k in range(4):
        passo(f'clique {k + 1} no AJUSTAR (com cliques extras durante)')
        w.btn_fit.click()
        for _ in range(3):
            app.processEvents(); w.iniciar_ajuste()   # tenta furar o botao desativado
            w.combo_vista.setCurrentIndex(_ % 4)     # troca de grafico durante o ajuste
        esperar_ajuste()
        coerente(f'repeticao {k + 1}')
        if w.resultado:
            ds.append(round(w.resultado['params']['espessura'], 1))
        todas_vistas()
    checar(len(ds) == 4 and max(ds) - min(ds) < 10, f'espessuras repetidas estaveis: {ds}')
    avisos = [x for x in registro['mensagens'] if x['titulo'] == 'Aguarde']
    checar(True, f'{len(avisos)} avisos "ja existe um ajuste" mostrados')


def c_trocar_filme_durante_ajuste():
    """Carregar outro filme enquanto o ajuste do anterior ainda roda."""
    abrir_filme(m('S_100_90')); abrir_sub(VIDRO)
    passo('AJUSTAR S_100_90 e trocar de filme no meio')
    w.btn_fit.click()
    for _ in range(20):
        app.processEvents(); time.sleep(0.05)
    abrir_filme(m('S_50_30'))
    w.combo_vista.setCurrentIndex(3)            # residuo
    esperar_ajuste()
    passo('depois que o ajuste antigo terminou')
    coerente('resultado depois de trocar o filme')
    todas_vistas('apos troca')
    mapa(res=20)
    ajustar('S_50_30 de verdade')
    todas_vistas()


def c_multicamada():
    """TM80 em 2 camadas, vistas, mapa, exportar; depois mono no mesmo filme e
    depois uma monocamada sem 3a coluna."""
    abrir_filme(tm('TM80'))
    montar_stack(['GaN (S_0_60)', 'Al0.37Ga0.63N (S_75_30)'])
    todas_vistas('antes')
    ajustar('TM80 empilhamento')
    todas_vistas('empilhamento')
    exportar('tm80')
    mapa(res=20)
    passo('mesmo filme como desconhecida')
    w.chk_desconhecida.setChecked(True)
    ajustar('TM80 como monocamada')
    todas_vistas()
    mapa(res=20)
    passo('carregar S_50_60 depois do TM80 (sem carregar substrato)')
    abrir_filme(m('S_50_60'))
    checar('TM80' not in w.lbl_sub.text(),
           f'substrato do TM80 nao fica preso ao filme novo (rotulo: {w.lbl_sub.text()})')
    ajustar('S_50_60 apos TM80')


def c_arquivos_ruins():
    """Arquivos invalidos ou estranhos, um depois do outro, sem fechar."""
    for f in sorted(os.listdir(RUINS)):
        p = os.path.join(RUINS, f)
        n0 = len(registro['excecoes'])
        nmsg = len(registro['mensagens'])
        abrir_filme(p)
        recusou = any(x['titulo'] == 'Arquivo invalido' for x in registro['mensagens'][nmsg:])
        registro['checagens'].append({'passo': f, 'ok': True,
            'txt': f'{f}: ' + ('RECUSADO com aviso' if recusou else
                               f'aceito ({0 if w.data_film is None else len(w.data_film)} pts)')})
        todas_vistas(f)
        if w.data_film is not None and len(w.data_film) > 0:
            passo('AJUSTAR ' + f)
            w.btn_fit.click(); app.processEvents()
            esperar_ajuste(400)
            todas_vistas(f + ' apos ajuste')
            if w.resultado is not None:
                mapa(res=20, exportar=False)
        checar(len(registro['excecoes']) == n0, f'{f}: sem excecao')
        # como substrato tambem
        abrir_filme(m('S_50_60'))
        abrir_sub(p)
        passo('AJUSTAR S_50_60 com substrato ' + f)
        w.btn_fit.click(); app.processEvents()
        esperar_ajuste(400)
    passo('volta ao normal')
    abrir_filme(m('S_50_60')); abrir_sub(VIDRO)
    ajustar('normal depois dos ruins')


def c_ferramentas():
    """Botoes sem dados, ferramentas, biblioteca, ajuste manual, mapa cedo."""
    passo('tudo sem dados')
    w.btn_fit.click(); w.btn_csv.click(); w.btn_bib.click()
    fila_salvar.append(os.path.join(TMP, 'vazio.png')); w.btn_png.click()
    w.abrir_mapa_erro(); w.ajuste_manual(); w.abrir_editor_camada()
    w.abrir_lab_virtual(); w.abrir_ajuda(); todas_vistas('sem dados')
    passo('desmarca desconhecida sem camadas e ajusta')
    abrir_filme(m('S_50_60'))
    w.chk_desconhecida.setChecked(False); w.lista_cam.clear(); w.btn_fit.click()
    w.chk_desconhecida.setChecked(True)
    abrir_sub(VIDRO)
    ajustar('S_50_60')
    passo('salvar na biblioteca')
    w.btn_bib.click()
    checar(w.combo_mat.findText('Material teste robo') >= 0, 'material novo aparece no combo')
    passo('salvar de novo com o mesmo nome (substituir)')
    w.btn_bib.click()
    checar(sum(1 for i in range(w.combo_mat.count())
               if w.combo_mat.itemText(i) == 'Material teste robo') == 1, 'sem duplicata')
    passo('editor de camada e ajuste manual')
    w.abrir_editor_camada(); w.ajuste_manual(); esperar_ajuste()
    coerente('manual')
    todas_vistas('manual')
    mapa(res=20)
    passo('mapa: fechar enquanto calcula')
    mapa(res=60, fechar_cedo=True)
    for _ in range(100):
        app.processEvents(); time.sleep(0.05)
    passo('lab virtual duas vezes e ajuda')
    w.abrir_lab_virtual(); w.abrir_lab_virtual(); w.abrir_ajuda()
    passo('usar o material salvo num empilhamento do TM80')
    abrir_filme(tm('TM80'))
    montar_stack(['Material teste robo', 'Al0.37Ga0.63N (S_75_30)'])
    ajustar('TM80 com material salvo')
    mapa(res=20)
    passo('remover e reordenar camadas, limpar')
    w.lista_cam.setCurrentRow(0); w.btn_remc.click(); w.btn_clrc.click()
    w.btn_fit.click()


def c_fechar_durante_ajuste():
    """Fechar a janela no meio de um ajuste."""
    abrir_filme(m('S_100_90')); abrir_sub(VIDRO)
    passo('AJUSTAR e fechar a janela')
    w.btn_fit.click()
    for _ in range(40):
        app.processEvents(); time.sleep(0.05)
    w.close()
    app.processEvents()
    passo('janela fechada; apagando objetos')
    import gc
    w.deleteLater()
    for _ in range(40):
        app.processEvents(); time.sleep(0.05)
    gc.collect()


def _mexer_em_tudo(rotulo):
    """Usa todas as funcoes da janela enquanto o ajuste roda, como um usuario
    (clicando: botao desabilitado nao faz nada). Confere que a barra de
    progresso aparece, que os controles do ajuste ficam travados e que cada
    acao sem sentido durante o ajuste da um aviso em vez de agir."""
    ativo = not ocioso()
    checar(ativo, f'{rotulo}: o ajuste ainda esta rodando quando as acoes comecam')
    checar(w.barra.isVisible() or not w.isVisible(), f'{rotulo}: barra de progresso visivel durante o ajuste')
    checar(not w.barra.isHidden(), f'{rotulo}: barra de progresso ligada durante o ajuste')
    checar(w.btn_fit.text() != 'AJUSTAR' and not w.btn_fit.isEnabled(),
           f'{rotulo}: botao mostra que esta ajustando ({w.btn_fit.text()})')
    travados = [x for x in ('rb_vidro', 'rb_medido', 'spin_nsub', 'chk_desconhecida',
                            'combo_mat', 'btn_addc', 'lista_cam', 'btn_remc', 'btn_clrc')
                if getattr(w, x).isEnabled()]
    checar(not travados, f'{rotulo}: controles do ajuste travados (abertos: {travados})')
    cfg0 = [ly.get('ui_name') for ly in w.layers]
    stack0 = w._camadas_stack(); desc0 = w.chk_desconhecida.isChecked()
    n0 = len(registro['mensagens'])
    esperados = 0
    passo(f'{rotulo}: AJUSTAR de novo (duas vezes)')
    w.btn_fit.click(); w.iniciar_ajuste(); app.processEvents(); esperados += 1
    passo(f'{rotulo}: configurar modelo')
    w.abrir_editor_camada(); app.processEvents(); esperados += 1
    passo(f'{rotulo}: ajuste manual')
    w.ajuste_manual(); app.processEvents(); esperados += 1
    passo(f'{rotulo}: mapa de erro')
    acao_mapa[0] = lambda dlg: dlg.spin_res.setValue(20)
    w.abrir_mapa_erro(); app.processEvents(); esperados += 1
    passo(f'{rotulo}: exportar e biblioteca')
    exportar(rotulo.replace(' ', '_')); esperados += 1
    w.salvar_na_biblioteca(); app.processEvents(); esperados += 1
    passo(f'{rotulo}: clicar no empilhamento e no substrato')
    w.chk_desconhecida.click()
    w.combo_mat.setCurrentIndex(0); w.btn_addc.click(); w.btn_clrc.click(); w.btn_remc.click()
    w.rb_vidro.click(); w.rb_medido.click()
    for i in range(4):
        w.combo_vista.setCurrentIndex(i); app.processEvents()
    w.btn_todos.toggle(); w.btn_todos.toggle()
    checar(not ocioso(), f'{rotulo}: o ajuste ainda rodava ao fim dos cliques')
    checar(w._camadas_stack() == stack0 and w.chk_desconhecida.isChecked() == desc0,
           f'{rotulo}: empilhamento nao mudou durante o ajuste')
    msgs = registro['mensagens'][n0:]
    aguarde = [x for x in msgs if x['titulo'] == 'Aguarde']
    checar(len(aguarde) == esperados,
           f'{rotulo}: {len(aguarde)} avisos "Aguarde" para {esperados} acoes bloqueadas')
    registro['checagens'].append({'passo': _passo[0], 'ok': True,
                                  'txt': f'{rotulo}: {len(msgs)} mensagens durante o ajuste: '
                                         + ' || '.join(f"{x['titulo']}: {x['texto'][:90]}" for x in msgs)})
    checar([ly.get('ui_name') for ly in w.layers] == cfg0,
           f'{rotulo}: o modelo configurado nao foi alterado durante o ajuste')
    passo(f'{rotulo}: laboratorio virtual e ajuda (liberados durante o ajuste)')
    w.abrir_lab_virtual(); w.abrir_ajuda(); app.processEvents()
    return cfg0


def c_tudo_durante_ajuste():
    """Clica em todas as funcoes enquanto um ajuste (mono e empilhamento) roda."""
    abrir_filme(m('S_50_60')); abrir_sub(VIDRO)
    ajustar('primeiro ajuste, para haver resultado')
    passo('AJUSTAR de novo e mexer em tudo durante')
    w.btn_fit.click()
    for _ in range(10):
        app.processEvents(); time.sleep(0.05)
    _mexer_em_tudo('mono')
    esperar_ajuste()
    for _ in range(20):
        app.processEvents(); time.sleep(0.05)
    coerente('mono depois de mexer em tudo')
    _livre('mono')
    passo('empilhamento: AJUSTAR TM80 e mexer em tudo durante')
    w.chk_desconhecida.setChecked(True)
    abrir_filme(tm('TM80'))
    montar_stack(['GaN (S_0_60)', 'Al0.37Ga0.63N (S_75_30)'])
    w.btn_fit.click()
    for _ in range(10):
        app.processEvents(); time.sleep(0.05)
    _mexer_em_tudo('empilhamento')
    passo('trocar de filme durante o empilhamento')
    abrir_filme(m('S_0_60')); abrir_sub(VIDRO)
    esperar_ajuste()
    for _ in range(20):
        app.processEvents(); time.sleep(0.05)
    coerente('depois do empilhamento descartado')
    _livre('empilhamento')
    passo('ajuste final normal, deve funcionar')
    w.chk_desconhecida.setChecked(True)
    ajustar('final')
    todas_vistas('final')


def _livre(rotulo):
    """Depois do ajuste: botao, barra e controles voltam ao normal."""
    checar(w.btn_fit.isEnabled() and w.btn_fit.text() == 'AJUSTAR', f'AJUSTAR ativo no fim ({rotulo})')
    checar(w.barra.isHidden(), f'barra de progresso escondida no fim ({rotulo})')
    checar(w.rb_vidro.isEnabled() and w.chk_desconhecida.isEnabled(),
           f'substrato e tipo de amostra liberados no fim ({rotulo})')
    checar(w.btn_addc.isEnabled() == (not w.chk_desconhecida.isChecked()),
           f'empilhamento liberado conforme a opcao "desconhecida" ({rotulo})')


def c_forcar_simultaneo():
    """Forca a interface: varias acoes seguidas sem esperar, troca de amostra
    no meio do ajuste de outra, responde Nao e Sim nas perguntas, tenta fechar
    a janela, e confere a barra de progresso andando."""
    abrir_filme(m('S_50_60')); abrir_sub(VIDRO)
    passo('AJUSTAR e acompanhar a barra')
    w.btn_fit.click()
    vals = []
    t0 = time.time()
    while not ocioso() and time.time() - t0 < 900:
        app.processEvents(); time.sleep(0.2)
        vals.append(w.barra.value())
        if len(vals) == 15:
            passo('durante o ajuste: carregar outra amostra e responder NAO')
            resposta_pergunta[0] = QMessageBox.No
            n0 = len(registro['mensagens'])
            abrir_filme(m('S_0_60'))
            checar(w.lbl_film.text().startswith('S_50_60'), 'respondendo Nao, o filme nao muda')
            checar(len(fila_abrir) == 1, 'respondendo Nao, nem abre a escolha de arquivo')
            fila_abrir.clear()
            abrir_sub(VIDRO); fila_abrir.clear()
            passo('durante o ajuste: tentar fechar a janela e responder NAO')
            ev = QCloseEvent(); w.closeEvent(ev)
            checar(not ev.isAccepted(), 'respondendo Nao, a janela nao fecha')
            m_ = [x['titulo'] for x in registro['mensagens'][n0:]]
            checar(m_.count('Ajuste em andamento') == 3, f'tres perguntas de confirmacao ({m_})')
            resposta_pergunta[0] = QMessageBox.Yes
            passo('durante o ajuste: 20 cliques seguidos em tudo')
            for _ in range(20):
                w.btn_fit.click(); w.iniciar_ajuste(); w.ajuste_manual(); w.abrir_editor_camada()
                w.abrir_mapa_erro(); w.exportar_csv(); w.salvar_na_biblioteca()
                w.btn_addc.click(); w.chk_desconhecida.click(); w.rb_medido.click()
            app.processEvents()
            checar(w.thread.isRunning(), 'o ajuste segue rodando depois dos cliques')
    checar(ocioso(), 'ajuste terminou')
    for _ in range(20):
        app.processEvents(); time.sleep(0.05)
    sobe = all(b >= a for a, b in zip(vals, vals[1:]) if a >= 0 and b >= 0)
    checar(sobe, 'a barra de progresso so anda para frente')
    checar(max(vals) > 30, f'a barra chega longe antes do fim (max {max(vals)}%)')
    checar(w.lbl_film.text().startswith('S_50_60'), 'o filme continua o mesmo')
    coerente('apos forcar')
    _livre('apos forcar')
    passo('AJUSTAR e trocar de amostra no meio respondendo SIM')
    w.btn_fit.click()
    for _ in range(20):
        app.processEvents(); time.sleep(0.05)
    abrir_filme(m('S_0_60')); abrir_sub(VIDRO)
    checar(w.lbl_film.text().startswith('S_0_60'), 'respondendo Sim, o filme muda')
    checar(w.resultado is None, 'o resultado antigo sai da tela')
    esperar_ajuste()
    for _ in range(20):
        app.processEvents(); time.sleep(0.05)
    checar(w.resultado is None, 'o ajuste da amostra anterior foi descartado')
    _livre('apos descartar')
    passo('ajuste manual: barra ocupada e avisos')
    ajustar('para o manual')
    w.ajuste_manual()
    app.processEvents()
    checar(not w.barra.isHidden() and w.barra.maximum() == 0, 'manual: barra ocupada (sem porcentagem)')
    n0 = len(registro['mensagens'])
    w.abrir_editor_camada(); w.iniciar_ajuste()
    checar(sum(x['titulo'] == 'Aguarde' for x in registro['mensagens'][n0:]) == 2,
           'manual: editor e AJUSTAR avisam para aguardar')
    esperar_ajuste()
    for _ in range(20):
        app.processEvents(); time.sleep(0.05)
    _livre('depois do manual')
    passo('ajuste final normal')
    r = ajustar('final')
    if r:
        d = r['params'].get('espessura')
        checar(d is not None and abs(d - 252) < 3, f'S_0_60 continua dando ~252 nm ({d})')


def c_manual_bordas():
    """Ajuste manual: tudo travado, e troca de filme durante o manual."""
    abrir_filme(m('S_50_60')); abrir_sub(VIDRO)
    ajustar('auto antes do manual')
    passo('travar todos os parametros e rodar o ajuste manual')
    for ly in w.layers:
        ly['locked_params'] = set(k for k, *_ in ly['params_config'])
    w.ajuste_manual()
    esperar(lambda: ocioso(), 120, 'thread do manual')
    for _ in range(20):
        app.processEvents(); time.sleep(0.05)
    checar(w.btn_fit.isEnabled(), 'AJUSTAR volta a ficar ativo depois do manual sem parametros livres')
    checar('manual' not in w.lbl_status.text() or 'concluido' in w.lbl_status.text(),
           f'status nao fica preso em "ajuste manual..." ({w.lbl_status.text()})')
    w.btn_fit.setEnabled(True)
    passo('destravar, rodar manual e trocar de filme no meio')
    for ly in w.layers:
        ly['locked_params'] = set()
    w.ajuste_manual()
    for _ in range(10):
        app.processEvents(); time.sleep(0.05)
    abrir_filme(m('S_75_90'))
    esperar_ajuste()
    for _ in range(20):
        app.processEvents(); time.sleep(0.05)
    coerente('manual apos trocar filme')
    todas_vistas('manual apos trocar filme')
    checar(w.btn_fit.isEnabled(), 'AJUSTAR ativo no fim')


def c_trocar_durante_empilhamento():
    """Trocar para uma monocamada no meio do ajuste do empilhamento."""
    abrir_filme(tm('TM81'))
    montar_stack(['GaN (S_0_60)', 'Al0.37Ga0.63N (S_75_30)'])
    passo('AJUSTAR TM81 e trocar de filme no meio')
    w.btn_fit.click()
    for _ in range(40):
        app.processEvents(); time.sleep(0.05)
    w.chk_desconhecida.setChecked(True)
    abrir_filme(m('S_50_60'))
    abrir_sub(VIDRO)
    w.combo_vista.setCurrentIndex(1)
    esperar_ajuste()
    passo('depois que o empilhamento antigo terminou')
    coerente('empilhamento velho sobre filme novo')
    todas_vistas('apos troca')
    checar(w._campos['egaptauc'].text() == '-' or w.resultado is None or 'espessuras' not in (w.resultado or {}),
           'campos coerentes')
    mapa(res=20)


def c_macaco():
    """Sequencia aleatoria de 70 acoes (semente fixa), sem esperar os ajustes
    terminarem, para achar combinacoes que ninguem pensou."""
    import random
    rnd = random.Random(int(os.environ.get('SEMENTE', '7')))
    filmes = [m(n) for n in ('S_50_60', 'S_0_60', 'S_75_30', 'S_50_30', 'S_100_60')] + \
             [tm('TM80'), tm('TM79')] + [os.path.join(RUINS, f) for f in ('vazio.csv', 'texto.csv', 'fracao_0a1.csv')]
    subs = [VIDRO, VIDRO, os.path.join(RUINS, 'vazio.csv'), os.path.join(RUINS, 'curto_5pts.csv')]
    mats = [w.combo_mat.itemText(i) for i in range(w.combo_mat.count())]

    def acao_fit():
        passo('macaco: AJUSTAR'); w.btn_fit.click()
    acoes = [
        (4, lambda: abrir_filme(rnd.choice(filmes))),
        (3, lambda: abrir_sub(rnd.choice(subs))),
        (5, acao_fit),
        (2, lambda: (passo('macaco: esperar ajuste'), esperar_ajuste(400))),
        (5, lambda: (passo('macaco: trocar grafico'), w.combo_vista.setCurrentIndex(rnd.randrange(4)))),
        (2, lambda: (passo('macaco: alterna desconhecida'), w.chk_desconhecida.setChecked(not w.chk_desconhecida.isChecked()))),
        (2, lambda: (passo('macaco: adiciona camada'), w.chk_desconhecida.setChecked(False),
                     w.combo_mat.setCurrentIndex(rnd.randrange(len(mats))), w.btn_addc.click())),
        (1, lambda: (passo('macaco: limpar camadas'), w.btn_clrc.click())),
        (1, lambda: (passo('macaco: radio vidro'), w.rb_vidro.setChecked(True), w.spin_nsub.setValue(rnd.uniform(1.4, 1.7)))),
        (1, lambda: (passo('macaco: radio medido'), w.rb_medido.setChecked(True))),
        (2, lambda: mapa(res=20, exportar=False)),
        (1, lambda: exportar('macaco')),
        (1, lambda: (passo('macaco: biblioteca'), w.btn_bib.click())),
        (1, lambda: (passo('macaco: editor+manual'), w.abrir_editor_camada(), w.ajuste_manual())),
        (1, lambda: (passo('macaco: lab virtual'), w.abrir_lab_virtual())),
        (1, lambda: (passo('macaco: mostrar todos'), w.btn_todos.toggle())),
    ]
    pesos = [p for p, _ in acoes]
    for k in range(int(os.environ.get('PASSOS', '70'))):
        _, f = rnd.choices(acoes, weights=pesos)[0]
        f()
        for _ in range(rnd.randrange(1, 15)):
            app.processEvents(); time.sleep(0.05)
        coerente(f'macaco passo {k}')
    passo('macaco: fim, espera tudo')
    esperar_ajuste(900)
    for _ in range(40):
        app.processEvents(); time.sleep(0.05)
    coerente('macaco final')
    todas_vistas('final')
    checar(w.btn_fit.isEnabled(), 'AJUSTAR ativo no fim')


def c_exportar_bloqueado():
    """Salvar em arquivo bloqueado (aberto no Excel), pasta inexistente e
    extensao errada: deve avisar, nao derrubar."""
    abrir_filme(m('S_50_60')); abrir_sub(VIDRO)
    ajustar('para exportar')
    ro = os.path.join(TMP, 'somente_leitura.csv')
    open(ro, 'w').close(); os.chmod(ro, 0o444)
    ruim = [ro, '/pasta/que/nao/existe/x.csv']
    for alvo in ruim:
        passo('exportar csv para ' + alvo)
        fila_salvar.append(alvo); w.btn_csv.click(); app.processEvents()
    for alvo in ['/pasta/que/nao/existe/x.png', os.path.join(TMP, 'grafico.txt')]:
        passo('exportar png para ' + alvo)
        fila_salvar.append(alvo); w.btn_png.click(); app.processEvents()
    def acao(dlg):
        dlg.spin_res.setValue(20); dlg.btn_run.click()
        esperar(lambda: dlg.btn_run.isEnabled(), 300, 'mapa')
        fila_salvar.append('/pasta/que/nao/existe/m.png'); dlg.export_png()
        fila_salvar.append(ro); dlg.export_csv()
    acao_mapa[0] = acao
    passo('mapa: exportar para lugares ruins')
    w.abrir_mapa_erro()
    n = sum(1 for x in registro['mensagens'] if 'Nao foi possivel salvar' in x['texto'])
    checar(n == 6 or (os.geteuid() == 0 and n == 4), f'{n} avisos de "nao foi possivel salvar" (esperado 6; root ignora somente-leitura)')


CENARIOS = {k[2:]: v for k, v in globals().items() if k.startswith('c_')}

try:
    CENARIOS[CEN]()
except Exception:
    gancho(*sys.exc_info())
passo('fim')
registro['duracao_s'] = round(time.time() - T0, 1)
with open(SAIDA, 'w', encoding='utf-8') as f:
    json.dump(registro, f, ensure_ascii=False, indent=1)
print('excecoes:', len(registro['excecoes']), '| checagens falhas:',
      sum(not c['ok'] for c in registro['checagens']), flush=True)
os._exit(0)
