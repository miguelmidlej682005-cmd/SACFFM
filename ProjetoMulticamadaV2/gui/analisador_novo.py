"""
analisador_novo.py — Interface nova (estilo laboratório) para o ajuste de
monocamada. Usa o motor validado (core.motor_ajuste): física corrigida,
Urbach, avaliação por região.

Layout objetivo e sóbrio:
  - painel esquerdo: dados, substrato, ajuste, resultados, exportação;
  - painel direito: seletor de visualização + gráfico (com barra de zoom/salvar);
  - rodapé: log.

Rode a partir da raiz do projeto:  python analisador.py
"""

import os
import numpy as np

from PyQt5.QtCore import QThread, Qt, QTimer, QElapsedTimer
from PyQt5.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel,
    QPushButton, QGroupBox, QComboBox, QDoubleSpinBox, QRadioButton,
    QButtonGroup, QTextEdit, QFileDialog, QMessageBox, QFrame, QSizePolicy,
    QMenu, QListWidget, QListWidgetItem, QAbstractItemView, QScrollArea,
    QCheckBox, QSplitter, QProgressBar,
)
from PyQt5.QtCore import Qt
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.backends.backend_qt5agg import NavigationToolbar2QT as NavigationToolbar
from matplotlib.figure import Figure
import matplotlib
matplotlib.rcParams.update({'font.size': 11, 'axes.labelsize': 12,
                            'axes.titlesize': 12, 'legend.fontsize': 10})

from core.motor_ajuste import MotorWorker, erro_por_regiao
from core.substrato import substrato_do_medido
from core.physics import compute_complex_index
# Ferramentas avancadas (reaproveitadas do app antigo)
from gui.layer_editor import LayerEditorDialog
from gui.simulator import SimulatorWindow
from gui.mapa_erro import MapaErroDialog
from gui.help_dialog import HelpDialog
from gui.espectro_qt import ler_espectro
from gui.cadastro_camada import CadastroCamadaDialog
from gui.guia_inicial import GuiaInicialDialog, guia_deve_abrir
from core import biblioteca as bib
from workers.optimizer import OptimizationWorker
from data.materials import MODEL_CONFIGS
from core.motor_multicamada import carregar_biblioteca, MulticamadaWorker


from core.idioma import idioma, tr
from core.leitura import carregar_csv, validar_espectro, n_substrato_medido, MIN_PONTOS  # noqa: F401


VISTAS = ['Transmitancia', 'Indice (n, k)', 'Absorcao (alfa)', 'Residuo por regiao']

# Onde o filme e opaco (T_modelo < este limiar), a transmitancia NAO restringe
# k/alfa (o dado nao distingue alpha=1e5 de 1e6). Esses trechos sao mostrados
# pontilhados = extrapolacao. Regra geral guiada pelo dado, vale p/ qualquer
# material — nao presume nada sobre a borda de absorcao.
T_THR_OPACO = 0.02


def _plot_dado_extrap(ax, x, y, unc, cor, rotulo=None, lw=1.3):
    """Plota solido onde o dado restringe e pontilhado onde e extrapolacao."""
    import numpy as _np
    if unc is None:
        ax.plot(x, y, '-', color=cor, lw=lw, label=rotulo)
        return
    yc = _np.where(unc, _np.nan, y)
    yu = _np.where(unc, y, _np.nan)
    ax.plot(x, yc, '-', color=cor, lw=lw, label=rotulo)
    ax.plot(x, yu, ':', color=cor, lw=lw, alpha=0.55)


def _mascara_extrap(r):
    """True onde n/k/alfa NAO sao restringidos pelo dado: filme opaco (T~0) ou
    abaixo do comprimento de onda de corte do substrato (sem luz para medir)."""
    import numpy as _np
    if r is None or 'T_fit' not in r:
        return None
    unc = _np.asarray(r['T_fit']) < T_THR_OPACO
    if r.get('E_corte_sub'):
        unc = unc | (_np.asarray(r['lam']) < 1239.84 / r['E_corte_sub'])
    return unc


def _topo_robusto(lam, *ys):
    """Limite superior do eixo y: maximo das curvas acima de 280 nm, com 15% de folga.
    Ignora o UV profundo, onde k/alfa extrapolados explodem e achatariam o grafico.
    """
    import numpy as _np
    m = lam > 280
    return max((_np.nanmax(y[m]) for y in ys if _np.any(m)), default=1.0) * 1.15


class Analisador(QMainWindow):
    """Janela principal do SACFFM (interface nova).

    Fluxo: carregar filme e substrato -> escolher amostra desconhecida (ajuste
    automatico de 1 camada testando modelos) ou montar o empilhamento ->
    ajustar -> ver resultados, graficos e exportar. As ferramentas avancadas
    (editor de modelo, ajuste manual, laboratorio virtual, mapa de erro) ficam
    no menu 'Outras ferramentas'.
    """
    def __init__(self):
        """Inicializa o estado (dados, resultado, thread do ajuste) e carrega a biblioteca."""
        super().__init__()
        self.setWindowTitle('Analisador de Filmes Finos - Transmitancia')
        self.resize(1500, 950)

        self.data_film = None      # array (lam, %T)
        self.data_sub = None       # array (lam, %T)
        self.resultado = None      # dict do motor
        self.layers = []           # camada(s) configurada(s) para ferramentas avancadas
        self.thread = None
        self.worker = None
        self.sim_win = None
        self._dlg_cadastro = None   # janela de cadastro de camada aberta (tem ajuste proprio)
        # True quando os dados mudaram durante um ajuste: o resultado que chegar
        # e de dados antigos e sera descartado (senao seria desenhado sobre o novo)
        self._descartar_ajuste = False
        self._sub_3a_coluna = False   # substrato veio da 3a coluna do filme
        # monocamadas medidas (LPP + cadastradas) e banco de dados (core/biblioteca.py)
        self.biblioteca = bib.carregar_tudo()

        self._montar()

    # ── Construção da interface ─────────────────────────────────────────
    def _montar(self):
        """Monta o layout: painel de controles | grafico (divisoria arrastavel) e log embaixo."""
        central = QWidget()
        self.setCentralWidget(central)
        raiz = QVBoxLayout(central)

        # Paineis redimensionaveis (arraste as divisorias): painel de controles |
        # grafico, e em baixo o log. Nada de largura fixa em pixel, que ficava
        # espremido em telas com escala > 100%.
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setMinimumWidth(420)
        scroll.setWidget(self._painel_esquerdo())
        h_split = QSplitter(Qt.Horizontal)
        h_split.addWidget(scroll)
        h_split.addWidget(self._painel_direito())
        h_split.setStretchFactor(0, 0)
        h_split.setStretchFactor(1, 1)
        h_split.setSizes([460, 1040])

        # Log
        gb_log = QGroupBox('Registro (log)')
        l = QVBoxLayout(gb_log)
        self.log_box = QTextEdit()
        self.log_box.setReadOnly(True)
        self.log_box.setMinimumHeight(80)
        l.addWidget(self.log_box)

        v_split = QSplitter(Qt.Vertical)
        v_split.addWidget(h_split)
        v_split.addWidget(gb_log)
        v_split.setStretchFactor(0, 1)
        v_split.setStretchFactor(1, 0)
        v_split.setSizes([780, 170])
        raiz.addWidget(v_split)

    def _painel_esquerdo(self):
        """Constroi o painel de controles: dados, substrato, tipo de amostra e
        empilhamento, botao de ajuste, campos de resultado, biblioteca e exportacao.
        """
        painel = QFrame()
        painel.setMinimumWidth(400)
        v = QVBoxLayout(painel)

        # 1. Dados
        gb1 = QGroupBox('1. Dados de entrada')
        g = QVBoxLayout(gb1)
        self.btn_film = QPushButton('Carregar filme (.csv)')
        self.btn_film.clicked.connect(self.carregar_filme)
        self.lbl_film = QLabel('nenhum arquivo')
        self.lbl_film.setStyleSheet('color:#555;')
        self.btn_sub = QPushButton('Carregar substrato (.csv)')
        self.btn_sub.clicked.connect(self.carregar_substrato)
        self.lbl_sub = QLabel('nenhum arquivo (opcional)')
        self.lbl_sub.setStyleSheet('color:#555;')
        for wdg in (self.btn_film, self.lbl_film, self.btn_sub, self.lbl_sub):
            g.addWidget(wdg)
        v.addWidget(gb1)

        # 2. Substrato
        gb2 = QGroupBox('2. Indice do substrato')
        g2 = QGridLayout(gb2)
        self.rb_vidro = QRadioButton('Vidro / constante')
        self.rb_vidro.setChecked(True)
        self.rb_medido = QRadioButton('Derivar do medido')
        self.grp_sub = QButtonGroup(self)
        self.grp_sub.addButton(self.rb_vidro)
        self.grp_sub.addButton(self.rb_medido)
        self.spin_nsub = QDoubleSpinBox()
        self.spin_nsub.setRange(1.0, 4.0)
        self.spin_nsub.setSingleStep(0.01)
        self.spin_nsub.setValue(1.51)
        g2.addWidget(self.rb_vidro, 0, 0)
        g2.addWidget(QLabel('n ='), 0, 1)
        g2.addWidget(self.spin_nsub, 0, 2)
        g2.addWidget(self.rb_medido, 1, 0, 1, 3)
        dica = QLabel('Dica: carregue sempre o espectro do substrato nu. O programa '
                      'tira dele o indice e a absorcao do vidro (corte no UV). Use o '
                      'valor constante so se nao tiver essa medida.')
        dica.setWordWrap(True)
        dica.setStyleSheet('color:#666; font-size:9pt;')
        g2.addWidget(dica, 2, 0, 1, 3)
        v.addWidget(gb2)

        # 3. Empilhamento da amostra
        gbc = QGroupBox('3. Empilhamento da amostra')
        gc = QVBoxLayout(gbc)
        self.chk_desconhecida = QCheckBox('Amostra desconhecida (1 camada, testa os modelos)')
        self.chk_desconhecida.setChecked(True)
        self.chk_desconhecida.toggled.connect(self._toggle_desconhecida)
        gc.addWidget(self.chk_desconhecida)
        info = QLabel('Desmarque para informar a estrutura conhecida: adicione os '
                      'materiais do TOPO (ar) para o SUBSTRATO e arraste para '
                      'reordenar. A espessura sai do ajuste (nao precisa informar).')
        info.setWordWrap(True); info.setStyleSheet('color:#666; font-size:9pt;')
        gc.addWidget(info)
        hcam = QHBoxLayout()
        self.combo_mat = QComboBox()
        self.combo_mat.setMaxVisibleItems(25)
        self._preencher_combo_mat()
        hcam.addWidget(self.combo_mat, 1)
        self.btn_addc = QPushButton('Adicionar')
        self.btn_addc.clicked.connect(self.adicionar_camada)
        hcam.addWidget(self.btn_addc)
        gc.addLayout(hcam)
        self.btn_cad = QPushButton('Cadastrar nova camada (monocamada medida)')
        self.btn_cad.setToolTip('Ajusta o espectro de uma monocamada que voce mediu e guarda '
                                'o material na lista, em "Monocamadas medidas".')
        self.btn_cad.clicked.connect(self.cadastrar_camada)
        gc.addWidget(self.btn_cad)
        self.lista_cam = QListWidget()
        self.lista_cam.setDragDropMode(QAbstractItemView.InternalMove)
        self.lista_cam.setMinimumHeight(110)
        gc.addWidget(self.lista_cam)
        hrem = QHBoxLayout()
        self.btn_remc = QPushButton('Remover'); self.btn_remc.clicked.connect(self.remover_camada)
        self.btn_clrc = QPushButton('Limpar'); self.btn_clrc.clicked.connect(self.lista_cam.clear)
        hrem.addWidget(self.btn_remc); hrem.addWidget(self.btn_clrc)
        gc.addLayout(hrem)
        v.addWidget(gbc)
        self._toggle_desconhecida(True)

        # 4. Ajuste
        gb3 = QGroupBox('4. Ajuste')
        g3 = QVBoxLayout(gb3)
        self.btn_fit = QPushButton('AJUSTAR')
        self.btn_fit.setStyleSheet('padding:8px;')
        self.btn_fit.clicked.connect(self.iniciar_ajuste)
        self.lbl_status = QLabel('pronto')
        self.lbl_status.setStyleSheet('color:#555;')
        # barra de progresso: so aparece durante o ajuste
        self.barra = QProgressBar()
        self.barra.setRange(0, 100)
        self.barra.setTextVisible(True)
        self.barra.hide()
        self._relogio = QElapsedTimer()
        self._timer_barra = QTimer(self)
        self._timer_barra.setInterval(1000)
        self._timer_barra.timeout.connect(self._atualizar_barra)
        g3.addWidget(self.btn_fit)
        g3.addWidget(self.barra)
        g3.addWidget(self.lbl_status)
        v.addWidget(gb3)

        # 5. Resultados
        gb4 = QGroupBox('5. Resultados')
        self.g4 = QGridLayout(gb4)
        self._campos = {}
        campos = [('espessura', 'Espessura (nm)'),
                  ('egaptauc', 'Egap Tauc direto (eV)'),
                  ('egap', 'Egap modelo T-L (eV)'),
                  ('n633', 'n (633 nm)'), ('rmsb', 'RMS borda (%T)'),
                  ('rmsv', 'RMS visivel (%T)'), ('rmsn', 'RMS NIR (%T)'),
                  ('rmst', 'RMS total (%T)')]
        for i, (k, lbl) in enumerate(campos):
            self.g4.addWidget(QLabel(lbl + ':'), i, 0)
            val = QLabel('-')
            val.setStyleSheet('font-weight:bold;')
            self.g4.addWidget(val, i, 1)
            self._campos[k] = val
        self.btn_todos = QPushButton('+ Mostrar todos os parametros')
        self.btn_todos.setCheckable(True)
        self.btn_todos.toggled.connect(self._toggle_todos)
        self.g4.addWidget(self.btn_todos, len(campos), 0, 1, 2)
        self.txt_todos = QTextEdit()
        self.txt_todos.setReadOnly(True)
        self.txt_todos.setMinimumHeight(160)
        self.txt_todos.setVisible(False)
        self.g4.addWidget(self.txt_todos, len(campos) + 1, 0, 1, 2)
        v.addWidget(gb4)

        # 5. Exportar
        gb5 = QGroupBox('6. Exportar')
        g5 = QVBoxLayout(gb5)
        self.btn_csv = QPushButton('Exportar dados do ajuste (.csv)')
        self.btn_csv.clicked.connect(self.exportar_csv)
        self.btn_png = QPushButton('Exportar grafico atual (.png)')
        self.btn_png.clicked.connect(self.exportar_png)
        self.btn_bib = QPushButton('Salvar material na biblioteca')
        self.btn_bib.setToolTip('Guarda o ajuste desta MONOCAMADA como material para o '
                                'montador de empilhamento (multicamada).')
        self.btn_bib.clicked.connect(self.salvar_na_biblioteca)
        self.btn_bib.setEnabled(False)
        g5.addWidget(self.btn_csv)
        g5.addWidget(self.btn_png)
        g5.addWidget(self.btn_bib)
        v.addWidget(gb5)

        # 6. Ferramentas avancadas
        gb6 = QGroupBox('7. Avancado')
        g6 = QVBoxLayout(gb6)
        self.btn_tools = QPushButton('Outras ferramentas')
        menu = QMenu(self)
        menu.addAction('Configurar modelo / travar parametros', self.abrir_editor_camada)
        menu.addAction('Ajuste manual (modelo + travas)', self.ajuste_manual)
        menu.addSeparator()
        menu.addAction('Laboratorio Virtual', self.abrir_lab_virtual)
        menu.addAction('Mapa de Erro', self.abrir_mapa_erro)
        menu.addSeparator()
        menu.addAction('Guia de inicio', self.abrir_guia)
        menu.addAction('Ajuda (guia de uso)', self.abrir_ajuda)
        self.btn_tools.setMenu(menu)
        g6.addWidget(self.btn_tools)
        hlang = QHBoxLayout()
        hlang.addWidget(QLabel('Idioma / Language'))
        self.combo_lang = QComboBox()
        self.combo_lang.addItem('English', 'en')
        self.combo_lang.addItem('Português', 'pt')
        self.combo_lang.setCurrentIndex(0 if idioma() == 'en' else 1)
        self.combo_lang.currentIndexChanged.connect(self._mudar_idioma)
        hlang.addWidget(self.combo_lang, 1)
        g6.addLayout(hlang)
        v.addWidget(gb6)

        v.addStretch()
        return painel

    def _mudar_idioma(self, _i):
        """Salva o idioma escolhido; vale a partir da proxima abertura."""
        from gui.idioma_qt import salvar_idioma
        salvar_idioma(self.combo_lang.currentData())
        QMessageBox.information(self, 'SACFFM',
                                'O idioma muda na proxima vez que o programa for aberto.\n'
                                'The language changes the next time the program is opened.')

    def _painel_direito(self):
        """Constroi o seletor de visualizacao e a area do grafico com barra de ferramentas."""
        painel = QWidget()
        v = QVBoxLayout(painel)
        barra = QHBoxLayout()
        barra.addWidget(QLabel('Visualizacao:'))
        self.combo_vista = QComboBox()
        self.combo_vista.addItems(VISTAS)
        self.combo_vista.currentIndexChanged.connect(self.desenhar)
        barra.addWidget(self.combo_vista)
        barra.addStretch()
        v.addLayout(barra)

        self.fig = Figure()
        self.canvas = FigureCanvas(self.fig)
        self.canvas.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.toolbar = NavigationToolbar(self.canvas, self)
        v.addWidget(self.toolbar)
        v.addWidget(self.canvas, 1)
        return painel

    # ── Dados ───────────────────────────────────────────────────────────
    def _ler_espectro(self, path, tipo):
        """Le e valida um espectro. Devolve o array ou None (com aviso na tela)."""
        return ler_espectro(self, path, tipo, self.log)

    def _dados_mudaram(self, o_que):
        """Chamado quando filme ou substrato mudam: um ajuste em andamento
        passa a ser de dados antigos e o resultado dele sera descartado."""
        if self.thread is not None and self.thread.isRunning():
            self._descartar_ajuste = True
            self.lbl_status.setText('ajuste anterior sera descartado...')
            self.log(f'{o_que} mudou durante o ajuste: o resultado em andamento '
                     'sera descartado. Clique AJUSTAR de novo quando ele terminar.')

    def carregar_filme(self):
        """Le o espectro do filme. Se o arquivo tiver uma 3a coluna (formato das
        multicamadas: x, filme, substrato), usa essa coluna como substrato nu.
        """
        if not self._confirmar_troca('outro filme'):
            return
        path, _ = QFileDialog.getOpenFileName(self, 'Abrir filme', '', 'CSV (*.csv *.txt)')
        if not path:
            return
        try:
            d = self._ler_espectro(path, 'filme')
            if d is None:
                return
            self._dados_mudaram('O filme')
            self.data_film = d
            # o ajuste anterior era de OUTRO espectro: descarta, senao ele seria
            # desenhado sobre o filme novo (e o residuo/mapa quebravam ou mentiam)
            self._limpar_resultado()
            self.lbl_film.setText(os.path.basename(path) + f'  ({len(self.data_film)} pts)')
            self.log(f'Filme carregado: {os.path.basename(path)}')
            # arquivo com 3a coluna (ex.: multicamada: E, filme, substrato): usa como substrato
            sub = carregar_csv(path, coluna=2)
            if len(sub) > 0.8 * len(self.data_film) and np.nanmax(sub[:, 1]) > 20:
                self.data_sub = sub
                self._sub_3a_coluna = True
                self.lbl_sub.setText('3a coluna de ' + os.path.basename(path))
                self.rb_medido.setChecked(True)
                self.log('O arquivo tem uma 3a coluna: usada como espectro do substrato nu.')
            elif self._sub_3a_coluna:
                # o substrato era a 3a coluna do filme ANTERIOR: nao vale para este
                self.data_sub = None
                self._sub_3a_coluna = False
                self.lbl_sub.setText('nenhum arquivo (opcional)')
                self.rb_vidro.setChecked(True)
                self.log('O substrato vinha da 3a coluna do filme anterior e foi '
                         'retirado. Carregue o substrato deste filme.')
            self.desenhar()
        except Exception as e:
            QMessageBox.critical(self, 'Erro', f'Falha ao ler o filme:\n{e}')

    def _limpar_resultado(self):
        """Apaga o ajuste anterior e os campos de resultado (ao carregar outro filme)."""
        self.resultado = None
        for c in self._campos.values():
            c.setText('-'); c.setStyleSheet('font-weight:bold;')
        self.txt_todos.clear()
        self.btn_bib.setEnabled(False)

    def carregar_substrato(self):
        """Le o espectro do substrato nu e marca a opcao 'substrato medido'."""
        if not self._confirmar_troca('outro substrato'):
            return
        path, _ = QFileDialog.getOpenFileName(self, 'Abrir substrato', '', 'CSV (*.csv *.txt)')
        if not path:
            return
        try:
            d = self._ler_espectro(path, 'substrato')
            if d is None:
                return
            self._dados_mudaram('O substrato')
            self.data_sub = d
            self._sub_3a_coluna = False
            self.lbl_sub.setText(os.path.basename(path) + f'  ({len(self.data_sub)} pts)')
            self.rb_medido.setChecked(True)
            self.log(f'Substrato carregado: {os.path.basename(path)}')
        except Exception as e:
            QMessageBox.critical(self, 'Erro', f'Falha ao ler o substrato:\n{e}')

    def _n_sub_para(self, lam):
        """Retorna (n_sub, k_sub) na grade do filme conforme a opcao escolhida."""
        if self.rb_medido.isChecked() and self.data_sub is not None and len(self.data_sub) >= 2:
            # n da regiao transparente + absorcao do vidro como k (corte no UV,
            # perda no NIR). Antes: k=0 e indice falso onde o vidro absorve.
            Ts = np.interp(lam, self.data_sub[:, 0], self.data_sub[:, 1]) / 100.0
            return substrato_do_medido(lam, Ts)
        return np.full_like(lam, self.spin_nsub.value()), np.zeros_like(lam)

    # ── Ajuste ──────────────────────────────────────────────────────────
    def iniciar_ajuste(self):
        """Dispara o ajuste numa QThread: MotorWorker (amostra desconhecida, 1 camada)
        ou MulticamadaWorker (empilhamento montado pelo usuario).
        """
        if self._aguarde_ajuste('Um novo ajuste'):
            return
        if self.data_film is None:
            QMessageBox.warning(self, 'Atencao', 'Carregue um filme primeiro.')
            return
        lam = self.data_film[:, 0]
        T_film = self.data_film[:, 1] / 100.0
        n_sub, k_sub = self._n_sub_para(lam)

        if self.chk_desconhecida.isChecked():
            camadas = []
        else:
            camadas = self._camadas_stack()
            if not camadas:
                QMessageBox.information(self, 'Info',
                    'Adicione as camadas do empilhamento ou marque "Amostra desconhecida".')
                return
            if len(camadas) > 4 and QMessageBox.question(
                    self, 'Empilhamento grande',
                    f'O empilhamento tem {len(camadas)} camadas. O ajuste fica muito '
                    'mais lento a cada camada (2 camadas: uns 3 min; 4 camadas: bem '
                    'mais) e nao da para interromper depois de iniciado.\n\nContinuar?') \
                    != QMessageBox.Yes:
                return
        self._descartar_ajuste = False
        self._travar_durante_ajuste(True)
        self.thread = QThread()
        if camadas:
            self.lbl_status.setText(f'ajustando empilhamento ({len(camadas)} camadas)...')
            self.worker = MulticamadaWorker(lam, T_film, n_sub, k_sub, camadas)
            self.worker.terminado.connect(self._empilhamento_ok)
        else:
            self.lbl_status.setText('ajustando (1 camada, testando modelos)...')
            self.worker = MotorWorker(lam, T_film, n_sub, k_sub)
            self.worker.terminado.connect(self._ajuste_ok)
        self.worker.moveToThread(self.thread)
        self.worker.log.connect(self.log)
        self.worker.progresso.connect(self.barra.setValue)
        self.worker.erro.connect(self._ajuste_erro)
        self.thread.started.connect(self.worker.run)
        self.thread.start()

    def _toggle_desconhecida(self, checado):
        """Com 'Amostra desconhecida' marcada, desabilita a montagem do empilhamento."""
        livre = not checado and not self.ajuste_em_andamento()
        for w in (self.combo_mat, self.btn_addc, self.lista_cam,
                  self.btn_remc, self.btn_clrc):
            w.setEnabled(livre)

    def _camadas_stack(self):
        """Camadas do empilhamento na ordem da lista (topo -> substrato)."""
        return [self.lista_cam.item(i).data(Qt.UserRole)
                for i in range(self.lista_cam.count())]

    def _preencher_combo_mat(self, selecionar=None):
        """Lista os materiais em dois grupos, cada um com um titulo que nao pode
        ser escolhido: monocamadas medidas (LPP e cadastradas) e banco de dados."""
        self.combo_mat.blockSignals(True)
        self.combo_mat.clear()
        grupos = [('Monocamadas medidas (LPP e cadastradas)',
                   [m for m in self.biblioteca if m.get('grupo') != bib.GRUPO_BANCO]),
                  ('Banco de dados (Horiba DeltaPsi2)',
                   [m for m in self.biblioteca if m.get('grupo') == bib.GRUPO_BANCO])]
        primeiro = None
        for titulo, mats in grupos:
            if not mats:
                continue
            if self.combo_mat.count():
                self.combo_mat.insertSeparator(self.combo_mat.count())
            self.combo_mat.addItem(f'-- {titulo} --')
            item = self.combo_mat.model().item(self.combo_mat.count() - 1)
            item.setEnabled(False)
            for m in mats:
                self.combo_mat.addItem(m['nome'], m)
                i = self.combo_mat.count() - 1
                dica = m.get('fonte', '')
                if m.get('aviso'):
                    dica += '\n' + m['aviso']
                if dica:
                    self.combo_mat.setItemData(i, tr(dica), Qt.ToolTipRole)
                if primeiro is None:
                    primeiro = i
                if selecionar is not None and m['nome'] == selecionar:
                    primeiro = i
                    selecionar = None
        if primeiro is not None:
            self.combo_mat.setCurrentIndex(primeiro)
        self.combo_mat.blockSignals(False)

    def _recarregar_biblioteca(self, selecionar=None):
        """Le de novo os arquivos da biblioteca e atualiza o seletor."""
        self.biblioteca = bib.carregar_tudo()
        self._preencher_combo_mat(selecionar)

    def cadastrar_camada(self):
        """Abre o cadastro de uma monocamada medida (gui/cadastro_camada.py)."""
        if self._aguarde_ajuste('Cadastrar uma nova camada'):
            return
        dlg = CadastroCamadaDialog(self, log=self.log)
        self._dlg_cadastro = dlg
        try:
            dlg.exec_()
        finally:
            self._dlg_cadastro = None
        if dlg.material_salvo:
            self._recarregar_biblioteca(selecionar=dlg.material_salvo['nome'])

    def adicionar_camada(self):
        """Adiciona ao empilhamento o material escolhido na biblioteca."""
        m = self.combo_mat.currentData()
        if not m:
            return
        faixa = m.get('faixa_nm')
        rot = m['nome'] + (f'  ({faixa[0]:.0f}-{faixa[1]:.0f} nm)' if faixa else '')
        it = QListWidgetItem(rot)
        it.setData(Qt.UserRole, {'material': m, 'faixa': faixa})
        self.lista_cam.addItem(it)
        if m.get('grupo') == bib.GRUPO_BANCO:
            self.log(f'{m["nome"]}: n e k de referencia do banco de dados. Um filme '
                     'depositado no laboratorio pode ser diferente; se tiver uma monocamada '
                     'medida do material, cadastre-a e use-a.')
            if m.get('aviso'):
                self.log(f'  [!] {m["nome"]}: {m["aviso"]}.')

    def remover_camada(self):
        """Remove as camadas selecionadas do empilhamento."""
        for it in self.lista_cam.selectedItems():
            self.lista_cam.takeItem(self.lista_cam.row(it))

    def _egap_biblioteca(self, nome):
        """Egap do material (por nome) na biblioteca; None se nao achar."""
        try:
            for m in self.biblioteca:
                if m.get('nome') == nome:
                    return m.get('params', {}).get('Egap')
        except Exception:
            pass
        return None

    def _n_por_camada(self, r):
        """n@633 de cada camada, a partir de camadas_nk (topo->substrato)."""
        out = []
        for nome, nreal, kimag in r.get('camadas_nk', []):
            out.append(float(np.interp(633, r['lam'], nreal)))
        return out

    def _resultado_velho(self):
        """True (e libera a interface) se o ajuste que terminou e de dados antigos."""
        if not self._descartar_ajuste:
            return False
        self._descartar_ajuste = False
        self.lbl_status.setText('ajuste anterior descartado - clique AJUSTAR')
        self.log('Ajuste dos dados anteriores terminou e foi descartado.')
        self._finalizar_thread()
        return True

    def _empilhamento_ok(self, r):
        """Mostra o resultado do empilhamento: espessura, Egap e n(633) por camada
        (separados por '/'), RMS por regiao e o painel de todos os parametros.
        """
        if self._resultado_velho():
            return
        self.resultado = r
        e = r['erros']
        flags = r.get('no_limite', [False] * len(r['espessuras']))
        def mark(i, s):
            """Acrescenta '*' ao valor da camada i quando ele encostou no limite da busca."""
            return s + ('*' if i < len(flags) and flags[i] else '')
        self._campos['espessura'].setText(
            ' / '.join(mark(i, f'{d:.0f}') for i, d in enumerate(r['espessuras'])))
        # Egap EXTRAIDO de cada camada (ancorado); '*' = encostou no limite (baixa confianca)
        egaps = r.get('egaps') or [self._egap_biblioteca(m) for m in r['materiais']]
        tg = r.get('tem_gap') or [True] * len(egaps)
        egaps = [g if (i >= len(tg) or tg[i]) else None for i, g in enumerate(egaps)]
        self._campos['egap'].setText(
            ' / '.join(mark(i, f'{g:.3f}') if g is not None else '-'
                       for i, g in enumerate(egaps)))
        n633 = self._n_por_camada(r)
        self._campos['n633'].setText(
            ' / '.join(mark(i, f'{v:.3f}') for i, v in enumerate(n633)) if n633 else '-')
        self._campos['rmsb'].setText(f"{e['borda']:.2f}")
        self._campos['rmsv'].setText(f"{e['visivel']:.2f}")
        self._campos['rmsn'].setText(f"{e['NIR']:.2f}")
        self._campos['rmst'].setText(f"{e['total']:.2f}")
        # o Egap Tauc direto e da monocamada; no empilhamento o gap de cada camada
        # esta no campo Egap (senao ficava o valor do ajuste anterior na tela)
        self._campos['egaptauc'].setText('-')
        self._campos['egaptauc'].setStyleSheet('font-weight:bold;')
        self.btn_bib.setEnabled(False)
        self._preencher_todos()
        est = ' | '.join(f"{m}={d:.0f}nm" for m, d in zip(r['materiais'], r['espessuras']))
        self.log('Empilhamento ajustado: ' + est)
        self.lbl_status.setText('concluido (empilhamento)')
        self.layers = []
        self._finalizar_thread()
        self.desenhar()

    def _finalizar_thread(self):
        """Encerra a thread do ajuste e libera a interface (botao, empilhamento,
        substrato e barra de progresso)."""
        if self.thread is not None:
            self.thread.quit()
            self.thread.wait()
        self._travar_durante_ajuste(False)

    # ── Interface durante o ajuste ──────────────────────────────────────
    def ajuste_em_andamento(self):
        """True enquanto um ajuste (automatico, empilhamento, manual ou o do
        cadastro de camada) roda."""
        if self._dlg_cadastro is not None and self._dlg_cadastro.ajustando():
            return True
        return self.thread is not None and self.thread.isRunning()

    def _aguarde_ajuste(self, acao):
        """Se houver ajuste rodando, avisa que a acao fica para depois e
        retorna True (quem chamou para). Sem ajuste, retorna False."""
        if not self.ajuste_em_andamento():
            return False
        QMessageBox.information(
            self, 'Aguarde',
            f'{acao} so pode ser feito depois que o ajuste em andamento terminar.\n\n'
            'Acompanhe pela barra de progresso no painel "4. Ajuste" e tente de novo '
            'quando ela sumir.')
        return True

    def _confirmar_troca(self, o_que):
        """Antes de carregar filme ou substrato com um ajuste rodando, pergunta
        se o usuario quer mesmo trocar (o ajuste atual sera descartado)."""
        if not self.ajuste_em_andamento():
            return True
        return QMessageBox.question(
            self, 'Ajuste em andamento',
            f'Ha um ajuste em andamento. Se carregar {o_que} agora, o resultado '
            'desse ajuste sera descartado quando ele terminar.\n\n'
            'Carregar mesmo assim?',
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No) == QMessageBox.Yes

    def _travar_durante_ajuste(self, rodando, indeterminado=False):
        """Liga (rodando=True) ou desliga o modo 'ajustando': texto do botao,
        barra de progresso com o tempo decorrido e os controles que mudariam o
        ajuste (substrato e empilhamento), que ficam travados ate o fim."""
        self.btn_fit.setEnabled(not rodando)
        self.btn_fit.setText('AJUSTANDO...' if rodando else 'AJUSTAR')
        for w in (self.rb_vidro, self.rb_medido, self.spin_nsub, self.chk_desconhecida):
            w.setEnabled(not rodando)
        if rodando:
            for w in (self.combo_mat, self.btn_addc, self.lista_cam,
                      self.btn_remc, self.btn_clrc):
                w.setEnabled(False)
            # sem progresso medido (ajuste manual): barra 'ocupada' que corre
            self.barra.setRange(0, 0 if indeterminado else 100)
            self.barra.setValue(0)
            self.barra.setFormat('%p%')
            self.barra.show()
            self._relogio.start()
            self._timer_barra.start()
        else:
            self._toggle_desconhecida(self.chk_desconhecida.isChecked())
            self._timer_barra.stop()
            self.barra.hide()

    def _atualizar_barra(self):
        """A cada segundo, mostra o tempo decorrido do ajuste dentro da barra."""
        seg = self._relogio.elapsed() // 1000
        tempo = f'{seg // 60}:{seg % 60:02d}'
        if self.barra.maximum() == 0:
            self.barra.setFormat(tr('ajustando... ') + tempo)
        else:
            self.barra.setFormat(f'%p%  ({tempo})')

    def closeEvent(self, ev):
        """Fechar no meio de um ajuste pede confirmacao (o ajuste se perde)."""
        if self.ajuste_em_andamento() and QMessageBox.question(
                self, 'Ajuste em andamento',
                'Ha um ajuste em andamento e ele sera perdido se a janela for '
                'fechada.\n\nFechar mesmo assim?',
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            ev.ignore()
            return
        self._descartar_ajuste = True
        ev.accept()

    def _ajuste_ok(self, r):
        """Mostra o resultado da monocamada e guarda a camada do modelo vencedor
        para as ferramentas avancadas (editor, ajuste manual, mapa de erro).
        """
        if self._resultado_velho():
            return
        self.resultado = r
        modelo = r.get('modelo', 'Tauc-Lorentz (Semicondutor)')
        # guarda a camada com o modelo VENCEDOR, para as ferramentas
        self.layers = [self._camada_de_params(modelo, r['params'])]
        self._mostrar_resultado(r)
        rk = r.get('ranking')
        if rk:
            self.log('Modelos testados (RMS %T): '
                     + ', '.join(f'{m}={e:.2f}' for m, e in rk))
        self.lbl_status.setText(f'concluido - modelo: {modelo}')
        self.btn_bib.setEnabled(bool(r.get('para_biblioteca')))
        self._finalizar_thread()
        self.desenhar()

    def salvar_na_biblioteca(self):
        """Guarda a monocamada ajustada na biblioteca do usuario (core/biblioteca.py).
        Usa o ajuste HOMOGENEO (o motor multicamada trata cada camada como homogenea)."""
        from PyQt5.QtWidgets import QInputDialog
        r = self.resultado or {}
        pb = r.get('para_biblioteca')
        if self._aguarde_ajuste('Salvar na biblioteca'):
            return
        if not pb:
            QMessageBox.warning(self, 'Biblioteca', 'Faca primeiro o ajuste de uma monocamada.')
            return
        nome, ok = QInputDialog.getText(self, 'Salvar na biblioteca',
                                        'Nome do material (ex.: ZnO (amostra 12)):')
        nome = (nome or '').strip()
        if not ok or not nome:
            return
        erro = bib.validar_nome(nome, self.biblioteca)
        substituir = False
        if erro and any(m.get('origem') == 'usuario' and m['nome'].strip().lower() == nome.lower()
                        for m in self.biblioteca):
            if QMessageBox.question(self, 'Biblioteca', f'"{nome}" ja existe. Substituir?') \
                    != QMessageBox.Yes:
                return
            substituir, erro = True, ''
        if erro:
            QMessageBox.warning(self, 'Biblioteca', erro)
            return
        try:
            mat = bib.material_de_ajuste(nome, r, fonte='medida: ' + self.lbl_film.text().split('  (')[0])
            bib.salvar_material(mat, substituir=substituir)
        except ValueError as e:
            QMessageBox.warning(self, 'Biblioteca', str(e))
            return
        except Exception as e:
            QMessageBox.critical(self, 'Erro', f'Nao foi possivel salvar o arquivo (ele esta aberto em outro programa, como o Excel, ou a pasta nao permite gravar?):\n{e}')
            return
        self._recarregar_biblioteca(selecionar=nome)
        self.log(f'Material "{nome}" salvo na biblioteca ({pb["modelo"]}, RMS {pb["rms"]:.2f} %T).')

    def _mostrar_resultado(self, r):
        """Preenche os campos de resultado da monocamada (espessura, Egap, Egap Tauc,
        n(633) e RMS por regiao), em vermelho quando o valor e pouco confiavel.
        """
        p = r['params']; e = r['erros']
        self._campos['espessura'].setText(f"{p.get('espessura', 0):.1f}")
        lim = r.get('no_limite') or []
        eg_txt = f"{p['Egap']:.3f}" if 'Egap' in p else '-'
        eg_preso = any(x.startswith('Egap') for x in lim)
        self._campos['egap'].setText(eg_txt + ('  (no limite!)' if eg_preso else ''))
        self._campos['egap'].setStyleSheet('font-weight:bold;' + ('color:#b00;' if eg_preso else ''))
        egt = r.get('Egap_tauc')
        indet = r.get('gap_indeterminado')
        self._campos['egaptauc'].setText((f"{egt:.3f}" if egt else '-')
                                         + ('  (>= corte do substrato)' if indet else ''))
        self._campos['egaptauc'].setStyleSheet('font-weight:bold;' + ('color:#b00;' if indet else ''))
        self._campos['n633'].setText(f"{np.interp(633, r['lam'], r['n']):.3f}")
        self._campos['rmsb'].setText(f"{e['borda']:.2f}")
        self._campos['rmsv'].setText(f"{e['visivel']:.2f}")
        self._campos['rmsn'].setText(f"{e['NIR']:.2f}")
        self._campos['rmst'].setText(f"{e['total']:.2f}")
        self._preencher_todos()

    def _toggle_todos(self, aberto):
        """Mostra ou esconde o painel com todos os parametros do ajuste."""
        self.txt_todos.setVisible(aberto)
        self.btn_todos.setText(('- Ocultar' if aberto else '+ Mostrar')
                               + ' todos os parametros')

    def _preencher_todos(self):
        """Preenche o painel expansivel com TODOS os parametros do ajuste."""
        r = self.resultado
        if r is None:
            return
        linhas = []
        if 'params' in r:  # ── monocamada
            modelo = r.get('modelo') or r['params'].get('_modelo', '?')
            linhas.append(f"Modelo: {modelo}")
            if 'delta_d' in r:
                linhas.append(f"Espalhamento de espessura (delta_d): {r['delta_d']:.2f} nm")
            if r.get('Egap_tauc'):
                linhas.append(f"Egap Tauc direto (comparavel a literatura): {r['Egap_tauc']:.3f} eV")
            if r.get('E04'):
                linhas.append(f"Gap optico E04 (alpha = 1e4 cm-1): {r['E04']:.3f} eV")
            if r.get('E_corte_sub'):
                linhas.append(f"Corte do substrato (tau<0,3): {r['E_corte_sub']:.2f} eV"
                              + ('  -> gap NAO determinavel com este substrato' if r.get('gap_indeterminado') else ''))
            if r.get('no_limite'):
                linhas.append('[!] No limite da busca (valor imposto, nao medido): '
                              + ', '.join(r['no_limite']))
            linhas.append('')
            for k, val in r['params'].items():
                if k == '_modelo':
                    continue
                try:
                    linhas.append(f"{k}: {float(val):.4f}")
                except (TypeError, ValueError):
                    linhas.append(f"{k}: {val}")
            if r.get('ranking'):
                linhas.append('')
                linhas.append('Modelos testados (RMS total %T):')
                for m, err in r['ranking']:
                    linhas.append(f"  {m}: {err:.2f}")
        else:  # ── multicamada
            extraido = r.get('extraido')
            linhas.append('Modo: ' + ('EXTRACAO de n/Egap/espessura por camada (ancorado)'
                                       if extraido else 'materiais fixos, so espessura'))
            if 'rugosidade' in r:
                linhas.append('Rugosidade/nao-uniformidade extraida: '
                              f"{r['rugosidade'] * 100:.1f} %  (~{r.get('rugosidade_nm', 0):.0f} nm)")
            linhas.append('')
            linhas.append('CARACTERISTICAS DE CADA CAMADA (topo -> substrato):')
            ns = r.get('n_scale', [1.0] * len(r['materiais']))
            nk = r.get('camadas_nk', [])
            egaps = r.get('egaps', [None] * len(r['materiais']))
            tg = r.get('tem_gap') or [True] * len(egaps)
            egaps = [g if (i >= len(tg) or tg[i]) else None for i, g in enumerate(egaps)]
            egref = r.get('egaps_ref', [None] * len(r['materiais']))
            flags = r.get('no_limite', [False] * len(r['materiais']))
            for i, (nome, d, sc) in enumerate(zip(r['materiais'], r['espessuras'], ns)):
                linhas.append('')
                aviso = '   [!] encostou no limite — baixa confianca' if (i < len(flags) and flags[i]) else ''
                linhas.append(f"  Camada {i+1}: {nome}{aviso}")
                linhas.append(f"    espessura = {d:.1f} nm")
                if i < len(nk):
                    _, nreal, kimag = nk[i]
                    n633 = float(np.interp(633, r['lam'], nreal))
                    k633 = float(np.interp(633, r['lam'], kimag))
                    linhas.append(f"    n (633 nm) = {n633:.3f}")
                    linhas.append(f"    k (633 nm) = {k633:.4f}")
                if i < len(egaps) and egaps[i] is not None:
                    ref = f" (ref. {egref[i]:.3f})" if (i < len(egref) and egref[i] is not None and extraido) else ''
                    linhas.append(f"    Egap = {egaps[i]:.3f} eV{ref}")
                linhas.append(f"    escala de indice (n_scale) = {sc:.3f}")
            if extraido:
                linhas.append('')
                linhas.append('(* / [!] = parametro no limite permitido; leia como estimativa)')
        self.txt_todos.setPlainText('\n'.join(linhas))

    def _ajuste_erro(self, msg):
        """Registra o erro do worker no log e libera a interface."""
        self._descartar_ajuste = False
        self.lbl_status.setText('erro')
        self.log('ERRO no ajuste: ' + msg)
        self._finalizar_thread()

    def _camada_de_params(self, model, params):
        """Monta um dict de camada (com params_config) a partir de parametros ajustados."""
        cfg = MODEL_CONFIGS.get(model, [])
        pc = []
        for (k, v, mn, mx) in cfg:
            val = float(params.get(k, v))
            pc.append((k, val, min(mn, val), max(mx, val)))
        return {'model': model, 'ui_name': model, 'params': dict(params),
                'params_config': pc, 'locked_params': set()}

    # ── Ferramentas avancadas ───────────────────────────────────────────
    def abrir_editor_camada(self):
        """Abre o editor de camada para configurar modelo e travas do ajuste manual."""
        # o fim do ajuste troca o modelo pelo vencedor: configurar agora se perderia
        if self._aguarde_ajuste('Configurar o modelo'):
            return
        atual = self.layers[0] if self.layers else None
        try:
            dlg = LayerEditorDialog(self, layer_data=atual)
            if dlg.exec_():
                self.layers = [dlg.get_layer_data()]
                self.log(f"Modelo configurado: {self.layers[0].get('ui_name')} "
                         f"({len(self.layers[0].get('locked_params', set()))} travados)")
        except Exception as ex:
            QMessageBox.critical(self, 'Erro', str(ex))

    def ajuste_manual(self):
        """Ajuste com o modelo e as travas escolhidos no editor (OptimizationWorker)."""
        if self._aguarde_ajuste('O ajuste manual'):
            return
        if self.data_film is None:
            QMessageBox.warning(self, 'Atencao', 'Carregue um filme primeiro.')
            return
        if not self.layers:
            QMessageBox.information(self, 'Info',
                'Configure um modelo antes (Outras ferramentas -> Configurar modelo / travar parametros).')
            return
        lam = self.data_film[:, 0]
        T_film = self.data_film[:, 1] / 100.0
        n_sub, k_sub = self._n_sub_para(lam)
        frozen = set()
        for idx, ly in enumerate(self.layers):
            for k in ly.get('locked_params', set()):
                frozen.add((idx, k))
        n_total = sum(len(ly.get('params_config', [])) for ly in self.layers)
        if n_total and len(frozen) >= n_total:
            QMessageBox.information(self, 'Info',
                'Todos os parametros estao travados: nao ha nada para ajustar. '
                'Destrave pelo menos um em "Configurar modelo / travar parametros".')
            return
        self._descartar_ajuste = False
        weight = np.ones_like(lam)
        self._travar_durante_ajuste(True, indeterminado=True)
        self.lbl_status.setText('ajuste manual...')
        self.thread = QThread()
        self.worker = OptimizationWorker(T_film, lam, (n_sub, k_sub), self.layers, weight, frozen)
        self.worker.moveToThread(self.thread)
        self.worker.log.connect(self.log)
        self.worker.finished.connect(self._manual_ok)
        self.thread.started.connect(self.worker.run)
        self.thread.start()

    def _manual_ok(self, res):
        """Converte o resultado do ajuste manual para o mesmo formato do motor automatico."""
        if self._resultado_velho():
            return
        if res.get('T_sim') is None:      # o worker falhou (detalhes no registro)
            self.lbl_status.setText('erro no ajuste manual (veja o registro)')
            self._finalizar_thread()
            return
        lam = self.data_film[:, 0]
        self.layers = res['final_layers']
        ly = self.layers[0]
        nk = compute_complex_index(lam, ly['model'], ly['params'])
        alpha = 4 * np.pi * nk.imag / (lam * 1e-7)
        T_fit = res['T_sim']
        erros = erro_por_regiao(lam, T_fit, self.data_film[:, 1] / 100.0)
        self.resultado = {'lam': lam, 'T_fit': T_fit, 'n': nk.real, 'k': nk.imag,
                          'alpha': alpha, 'params': dict(ly['params'], _modelo=ly['model']),
                          'erros': erros}
        self._mostrar_resultado(self.resultado)
        self.lbl_status.setText('concluido (manual)')
        self._finalizar_thread()
        self.desenhar()

    def abrir_lab_virtual(self):
        """Abre o Laboratorio Virtual (simulador com sliders)."""
        try:
            self.sim_win = SimulatorWindow(self)
            self.sim_win.show()
        except Exception as ex:
            QMessageBox.critical(self, 'Erro', str(ex))

    def abrir_mapa_erro(self):
        """Abre o Mapa de Erro em torno do ultimo ajuste, de monocamada (qualquer
        modelo) ou de empilhamento (com o simulador de _mapa_empilhamento)."""
        if self._aguarde_ajuste('O mapa de erro'):
            return
        r = self.resultado
        if r is None or self.data_film is None:
            QMessageBox.information(self, 'Info',
                'Faca um ajuste primeiro (monocamada ou empilhamento). O mapa de erro '
                'explora o espaco de parametros em torno do ajuste.')
            return
        lam = self.data_film[:, 0]
        T_film = self.data_film[:, 1] / 100.0
        n_sub, k_sub = self._n_sub_para(lam)
        try:
            if 'espessuras' in r:            # empilhamento (multicamada)
                params, rotulos, sim = self._mapa_empilhamento(r)
                dlg = MapaErroDialog(self, lam, T_film, n_sub, k_sub, params,
                                     simulador=sim, rotulos=rotulos,
                                     titulo='Mapa de Erro - empilhamento')
            elif 'espessura' in r.get('params', {}):   # monocamada, qualquer modelo
                dlg = MapaErroDialog(self, lam, T_film, n_sub, k_sub,
                                     r['params'], r.get('delta_d', 0.0))
            else:
                QMessageBox.information(self, 'Info',
                    'O ajuste atual nao tem parametros que o mapa de erro consiga usar.')
                return
            dlg.exec_()
        except Exception as ex:
            QMessageBox.critical(self, 'Erro', str(ex))

    def _mapa_empilhamento(self, r):
        """Parametros, rotulos e simulador T(p) do empilhamento ajustado, para o
        mapa de erro. Usa a mesma fisica do ajuste (_tmm do motor multicamada,
        com escala de n, Egap por camada e rugosidade)."""
        from core.motor_multicamada import _tmm
        mats = r.get('mats')
        if not mats:   # resultado antigo, sem os materiais: busca pelo nome
            bib = {m['nome']: m for m in self.biblioteca}
            faltam = [nm for nm in r['materiais'] if nm not in bib]
            if faltam:
                raise ValueError('Materiais do empilhamento nao encontrados na '
                                 'biblioteca: ' + ', '.join(faltam))
            mats = [bib[nm] for nm in r['materiais']]
        nL = len(mats)
        extraido = bool(r.get('extraido'))
        params, rotulos = {}, {}
        for i, nome in enumerate(r['materiais']):
            params[f'd{i + 1}'] = float(r['espessuras'][i])
            rotulos[f'd{i + 1}'] = f'd{i + 1} - {nome} (nm)'
        for i, nome in enumerate(r['materiais']):
            params[f'n_scale{i + 1}'] = float(r['n_scale'][i])
            rotulos[f'n_scale{i + 1}'] = f'escala de n{i + 1} - {nome}'
        if extraido:
            tg = r.get('tem_gap') or [True] * nL
            for i, nome in enumerate(r['materiais']):
                if not tg[i]:
                    continue        # material sem Egap: eixo sem efeito no mapa
                params[f'Egap_{i + 1}'] = float(r['egaps'][i])
                rotulos[f'Egap_{i + 1}'] = f'Egap{i + 1} - {nome} (eV)'
        params['rugosidade'] = float(r.get('rugosidade') or 0.0)
        rotulos['rugosidade'] = 'rugosidade (fracao de d)'

        def sim(lam, ns, ks, p):
            """T do empilhamento para o dict de parametros p do mapa (d, n_scale, Egap, rugosidade)."""
            ds = [p[f'd{i + 1}'] for i in range(nL)]
            scs = [p[f'n_scale{i + 1}'] for i in range(nL)]
            egs = ([p.get(f'Egap_{i + 1}') for i in range(nL)] if extraido else [None] * nL)
            return _tmm(lam, mats, ds, scs, egs, ns, ks, max(0.0, p['rugosidade']), npts=7)
        return params, rotulos, sim

    def abrir_guia(self):
        """Abre o guia de inicio (o mesmo que aparece ao abrir o programa)."""
        try:
            GuiaInicialDialog(self).exec_()
        except Exception as ex:
            QMessageBox.critical(self, 'Erro', str(ex))

    def mostrar_guia_se_preciso(self):
        """Na abertura: mostra o guia, a menos que o usuario tenha marcado
        'Nao mostrar novamente'."""
        if guia_deve_abrir():
            self.abrir_guia()

    def abrir_ajuda(self):
        """Abre a janela de ajuda."""
        try:
            HelpDialog(self).exec_()
        except Exception as ex:
            QMessageBox.critical(self, 'Erro', str(ex))

    # ── Gráficos ────────────────────────────────────────────────────────
    def desenhar(self):
        """Redesenha o grafico conforme a vista escolhida: transmitancia, n/k, alfa
        ou residuo por regiao. Em monocamada e multicamada, os trechos em que o
        dado nao restringe n/k/alfa aparecem pontilhados.
        """
        try:
            self._desenhar()
        except Exception as e:
            # um grafico que nao da para desenhar nao pode derrubar o programa
            import traceback
            self.log(f'Nao foi possivel desenhar o grafico: {e}')
            print(traceback.format_exc())
            self.fig.clear()
            self.canvas.draw()

    def _desenhar(self):
        """Desenho em si (chamado por desenhar, que segura qualquer erro)."""
        self.fig.clear()
        ax = self.fig.add_subplot(111)
        vista = self.combo_vista.currentText()

        if self.data_film is not None:
            lam = self.data_film[:, 0]
            T = self.data_film[:, 1]
        r = self.resultado

        if vista == 'Transmitancia':
            if self.data_film is not None:
                ax.plot(lam, T, 'k.', ms=2, label='Experimental')
            if r is not None:
                ax.plot(r['lam'], r['T_fit'] * 100, 'r-', lw=1.3, label='Ajuste')
            ax.set_ylabel('Transmitancia (%)')
        elif vista == 'Indice (n, k)':
            unc = _mascara_extrap(r)
            if r is not None and 'n' in r:
                _plot_dado_extrap(ax, r['lam'], r['n'], unc, 'b', 'n')   # n tambem pontilhado onde opaco
                ax2 = ax.twinx()
                _plot_dado_extrap(ax2, r['lam'], r['k'], unc, 'r', 'k')
                ax2.set_ylabel('k (: extrapolacao)', color='r')
                ax2.set_ylim(0, _topo_robusto(r['lam'], r['k']))
                ax.set_ylabel('n', color='b')
                ax.set_ylim(0, _topo_robusto(r['lam'], r['n']))
            elif r is not None and 'camadas_nk' in r:
                cols = ['#1f77b4', '#ff7f0e', '#2ca02c', '#d62728', '#9467bd',
                        '#8c564b', '#e377c2', '#7f7f7f', '#bcbd22', '#17becf']
                finas = r.get('camada_fina') or [False] * len(r['camadas_nk'])
                for i, (nome, n, k) in enumerate(r['camadas_nk']):
                    u_i = np.ones_like(n, dtype=bool) if finas[i] else unc   # camada fina: nao determinada
                    _plot_dado_extrap(ax, r['lam'], n, u_i, cols[i % 10],
                                      f'n {nome}' + (' (fina: nao determinada)' if finas[i] else ''))
                ax.set_ylabel('n')
                ax.set_ylim(0, _topo_robusto(r['lam'], *[n for _, n, _ in r['camadas_nk']]))
            else:
                ax.set_ylabel('n')
        elif vista == 'Absorcao (alfa)':
            unc = _mascara_extrap(r)
            if r is not None and 'alpha' in r:
                _plot_dado_extrap(ax, r['lam'], r['alpha'], unc, 'g', 'alfa')
                ax.set_ylim(0, _topo_robusto(r['lam'], r['alpha']))
            elif r is not None and 'camadas_nk' in r:
                cols = ['#1f77b4', '#ff7f0e', '#2ca02c', '#d62728', '#9467bd',
                        '#8c564b', '#e377c2', '#7f7f7f', '#bcbd22', '#17becf']
                als = []
                finas = r.get('camada_fina') or [False] * len(r['camadas_nk'])
                for i, (nome, n, k) in enumerate(r['camadas_nk']):
                    a = 4 * np.pi * k / (r['lam'] * 1e-7); als.append(a)
                    u_i = np.ones_like(a, dtype=bool) if finas[i] else unc
                    _plot_dado_extrap(ax, r['lam'], a, u_i, cols[i % 10],
                                      nome + (' (fina: nao determinada)' if finas[i] else ''))
                ax.set_ylim(0, _topo_robusto(r['lam'], *als))
            ax.set_ylabel('alfa (cm^-1)  (: = extrapolacao, T~0)')
        elif vista == 'Residuo por regiao':
            if r is not None and self.data_film is not None:
                lam_r = np.asarray(r['lam'])
                res = np.interp(lam_r, lam, T) - np.asarray(r['T_fit']) * 100
                ax.plot(lam_r, res, 'm-', lw=0.9)
                ax.axhline(0, color='k', lw=0.6)
                for a, b, c in [(350, 460, '#ffe0b0'), (460, 750, '#d0f0d0'), (750, 1100, '#d0e0ff')]:
                    ax.axvspan(a, b, color=c, alpha=0.4)
                ax.set_ylabel('Residuo T (exp - ajuste) [%]')

        ax.set_xlabel('Comprimento de onda (nm)')
        ax.grid(True, linestyle='--', alpha=0.4)
        h, lb = ax.get_legend_handles_labels()
        if lb:
            ax.legend(loc='best')
        self.fig.tight_layout()
        self.canvas.draw()

    # ── Exportação ──────────────────────────────────────────────────────
    def exportar_csv(self):
        """Exporta lambda, T experimental e ajustada e n, k, alfa (monocamada) ou
        n e k de cada camada (empilhamento).
        """
        if self._aguarde_ajuste('Exportar os dados'):
            return
        if self.resultado is None:
            QMessageBox.information(self, 'Info', 'Rode um ajuste antes de exportar.')
            return
        path, _ = QFileDialog.getSaveFileName(self, 'Salvar dados', 'ajuste.csv', 'CSV (*.csv)')
        if not path:
            return
        r = self.resultado
        lam = r['lam']
        T_exp = np.interp(lam, self.data_film[:, 0], self.data_film[:, 1])
        if 'n' in r:
            dados = np.column_stack([lam, T_exp, r['T_fit'] * 100, r['n'], r['k'], r['alpha']])
            cab = 'lambda_nm,T_exp_%,T_ajuste_%,n,k,alfa_cm-1'
        else:
            cols = [lam, T_exp, r['T_fit'] * 100]
            cab = 'lambda_nm,T_exp_%,T_ajuste_%'
            # empilhamento: n e k de cada camada (topo -> substrato)
            for i, (nome, n_c, k_c) in enumerate(r.get('camadas_nk', [])):
                cols += [n_c, k_c]
                cab += f',n_camada{i + 1},k_camada{i + 1}'
            dados = np.column_stack(cols)
        try:
            np.savetxt(path, dados, delimiter=',', header=cab, comments='')
        except Exception as e:
            QMessageBox.critical(self, 'Erro', f'Nao foi possivel salvar o arquivo (ele esta aberto em outro programa, como o Excel, ou a pasta nao permite gravar?):\n{e}')
            return
        self.log(f'Dados exportados: {os.path.basename(path)}')
        # resumo com parametros, avisos e incerteza (o mesmo JSON da linha de comando)
        try:
            import json
            from core.saida import para_json, resumo_mono, resumo_empilhamento
            res = resumo_mono(r) if 'n' in r else resumo_empilhamento(r)
            pj = os.path.splitext(path)[0] + '_resumo.json'
            with open(pj, 'w', encoding='utf-8') as f:
                json.dump(res, f, default=para_json, indent=2, ensure_ascii=False)
            self.log(f'Resumo com incerteza exportado: {os.path.basename(pj)}')
        except Exception as e:
            self.log(f'Resumo JSON nao exportado ({e})')

    def exportar_png(self):
        """Salva o grafico atual em PNG ou PDF."""
        path, _ = QFileDialog.getSaveFileName(self, 'Salvar grafico', 'grafico.png',
                                              'PNG (*.png);;PDF (*.pdf)')
        if not path:
            return
        try:
            self.fig.savefig(path, dpi=150, bbox_inches='tight')
        except Exception as e:
            QMessageBox.critical(self, 'Erro', f'Nao foi possivel salvar o arquivo (ele esta aberto em outro programa, como o Excel, ou a pasta nao permite gravar?):\n{e}')
            return
        self.log(f'Grafico exportado: {os.path.basename(path)}')

    # ── Log ─────────────────────────────────────────────────────────────
    def log(self, msg):
        """Escreve uma linha com horario no log."""
        import datetime
        ts = datetime.datetime.now().strftime('%H:%M:%S')
        self.log_box.append(f'[{ts}] {msg}')
