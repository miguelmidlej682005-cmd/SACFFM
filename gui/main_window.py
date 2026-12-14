"""
main_window.py — Current interface (laboratory style) for the single-layer
fit. Uses the validated engine (core.fit_engine): corrected physics,
Urbach, evaluation per region.

Plain, objective layout:
  - left panel: data, substrate, fit, results, export;
  - right panel: view selector + plot (with zoom/save bar);
  - bottom: log.

Run from the project root:  python main.py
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

from core.fit_engine import MotorWorker, erro_por_regiao
from core.substrate import substrato_do_medido
from core.physics import compute_complex_index
# Advanced tools (reused from the old app)
from gui.layer_editor import LayerEditorDialog
from gui.simulator import SimulatorWindow
from gui.error_map import MapaErroDialog
from gui.help_dialog import HelpDialog
from gui.spectrum_loader import ler_espectro
from gui.layer_registration import CadastroCamadaDialog
from gui.start_guide import GuiaInicialDialog, guia_deve_abrir
from core import library as bib
from workers.optimizer import OptimizationWorker
from data.materials import MODEL_CONFIGS
from core.multilayer_engine import carregar_biblioteca, MulticamadaWorker


from core.language import idioma, tr
from core.reader import carregar_csv, validar_espectro, n_substrato_medido, MIN_PONTOS  # noqa: F401


VISTAS = ['Transmitancia', 'Indice (n, k)', 'Absorcao (alfa)', 'Residuo por regiao']

# Where the film is opaque (T_model < this threshold), the transmittance does NOT constrain
# k/alpha (the data cannot tell alpha=1e5 from 1e6). Those stretches are shown
# dotted = extrapolation. General data-driven rule, valid for any
# material — it assumes nothing about the absorption edge.
T_THR_OPACO = 0.02


def _plot_dado_extrap(ax, x, y, unc, cor, rotulo=None, lw=1.3):
    """Plot solid where the data constrain and dotted where it is an extrapolation."""
    import numpy as _np
    if unc is None:
        ax.plot(x, y, '-', color=cor, lw=lw, label=rotulo)
        return
    yc = _np.where(unc, _np.nan, y)
    yu = _np.where(unc, y, _np.nan)
    ax.plot(x, yc, '-', color=cor, lw=lw, label=rotulo)
    ax.plot(x, yu, ':', color=cor, lw=lw, alpha=0.55)


def _mascara_extrap(r):
    """True where n/k/alpha are NOT constrained by the data: opaque film (T~0) or
    below the cutoff wavelength of the substrate (no light to measure)."""
    import numpy as _np
    if r is None or 'T_fit' not in r:
        return None
    unc = _np.asarray(r['T_fit']) < T_THR_OPACO
    if r.get('E_corte_sub'):
        unc = unc | (_np.asarray(r['lam']) < 1239.84 / r['E_corte_sub'])
    return unc


def _topo_robusto(lam, *ys):
    """Upper limit of the y axis: maximum of the curves above 280 nm, with a 15% margin.
    Ignores the deep UV, where the extrapolated k/alpha blow up and would flatten the plot.
    """
    import numpy as _np
    m = lam > 280
    return max((_np.nanmax(y[m]) for y in ys if _np.any(m)), default=1.0) * 1.15


class Analisador(QMainWindow):
    """Main window of SACFFM (current interface).

    Flow: load film and substrate -> choose unknown sample (automatic
    1-layer fit testing models) or build the stack ->
    fit -> see results, plots and export. The advanced tools
    (model editor, manual fit, virtual laboratory, error map) are
    in the 'Outras ferramentas' (Other tools) menu.
    """
    def __init__(self):
        """Initialize the state (data, result, fit thread) and load the library."""
        super().__init__()
        self.setWindowTitle('Analisador de Filmes Finos - Transmitancia')
        self.resize(1500, 950)

        self.data_film = None      # array (lam, %T)
        self.data_sub = None       # array (lam, %T)
        self.resultado = None      # engine dict
        self.layers = []           # layer(s) configured for the advanced tools
        self.thread = None
        self.worker = None
        self.sim_win = None
        self._dlg_cadastro = None   # layer registration window open (it has its own fit)
        # True when the data changed during a fit: the result that arrives
        # is from old data and will be discarded (otherwise it would be drawn over the new one)
        self._descartar_ajuste = False
        self._sub_3a_coluna = False   # substrate came from the 3rd column of the film file
        # measured single layers (LPP + registered) and database (core/library.py)
        self.biblioteca = bib.carregar_tudo()

        self._montar()

    # ── Building the interface ──────────────────────────────────────────
    def _montar(self):
        """Build the layout: control panel | plot (draggable splitter) and log below."""
        central = QWidget()
        self.setCentralWidget(central)
        raiz = QVBoxLayout(central)

        # Resizable panels (drag the splitters): control panel |
        # plot, and the log below. No fixed pixel width, which used to be
        # squeezed on screens with scaling > 100%.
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
        """Build the control panel: data, substrate, sample type and
        stack, fit button, result fields, library and export.
        """
        painel = QFrame()
        painel.setMinimumWidth(400)
        v = QVBoxLayout(painel)

        # 1. Data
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

        # 2. Substrate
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

        # 3. Stack of the sample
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

        # 4. Fit
        gb3 = QGroupBox('4. Ajuste')
        g3 = QVBoxLayout(gb3)
        self.btn_fit = QPushButton('AJUSTAR')
        self.btn_fit.setStyleSheet('padding:8px;')
        self.btn_fit.clicked.connect(self.iniciar_ajuste)
        self.lbl_status = QLabel('pronto')
        self.lbl_status.setStyleSheet('color:#555;')
        # progress bar: only shown during the fit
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

        # 6. Advanced tools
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
        """Save the chosen language; it applies from the next start."""
        from gui.language_qt import salvar_idioma
        salvar_idioma(self.combo_lang.currentData())
        QMessageBox.information(self, 'SACFFM',
                                'O idioma muda na proxima vez que o programa for aberto.\n'
                                'The language changes the next time the program is opened.')

    def _painel_direito(self):
        """Build the view selector and the plot area with its toolbar."""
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

    # ── Data ────────────────────────────────────────────────────────────
    def _ler_espectro(self, path, tipo):
        """Read and validate a spectrum. Returns the array or None (with a warning on screen)."""
        return ler_espectro(self, path, tipo, self.log)

    def _dados_mudaram(self, o_que):
        """Called when the film or substrate changes: a fit in progress
        now belongs to old data and its result will be discarded."""
        if self.thread is not None and self.thread.isRunning():
            self._descartar_ajuste = True
            self.lbl_status.setText('ajuste anterior sera descartado...')
            self.log(f'{o_que} mudou durante o ajuste: o resultado em andamento '
                     'sera descartado. Clique AJUSTAR de novo quando ele terminar.')

    def carregar_filme(self):
        """Read the film spectrum. If the file has a 3rd column (multilayer
        format: x, film, substrate), that column is used as the bare substrate.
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
            # the previous fit was of ANOTHER spectrum: discard it, otherwise it would be
            # drawn over the new film (and the residual/map would break or mislead)
            self._limpar_resultado()
            self.lbl_film.setText(os.path.basename(path) + f'  ({len(self.data_film)} pts)')
            self.log(f'Filme carregado: {os.path.basename(path)}')
            # file with a 3rd column (e.g. multilayer: E, film, substrate): use it as the substrate
            sub = carregar_csv(path, coluna=2)
            if len(sub) > 0.8 * len(self.data_film) and np.nanmax(sub[:, 1]) > 20:
                self.data_sub = sub
                self._sub_3a_coluna = True
                self.lbl_sub.setText('3a coluna de ' + os.path.basename(path))
                self.rb_medido.setChecked(True)
                self.log('O arquivo tem uma 3a coluna: usada como espectro do substrato nu.')
            elif self._sub_3a_coluna:
                # the substrate was the 3rd column of the PREVIOUS film: not valid for this one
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
        """Clear the previous fit and the result fields (when another film is loaded)."""
        self.resultado = None
        for c in self._campos.values():
            c.setText('-'); c.setStyleSheet('font-weight:bold;')
        self.txt_todos.clear()
        self.btn_bib.setEnabled(False)

    def carregar_substrato(self):
        """Read the spectrum of the bare substrate and tick the 'measured substrate' option."""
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
        """Return (n_sub, k_sub) on the film grid according to the chosen option."""
        if self.rb_medido.isChecked() and self.data_sub is not None and len(self.data_sub) >= 2:
            # n from the transparent region + absorption of the glass as k (UV cutoff,
            # NIR loss). Before: k=0 and a false index where the glass absorbs.
            Ts = np.interp(lam, self.data_sub[:, 0], self.data_sub[:, 1]) / 100.0
            return substrato_do_medido(lam, Ts)
        return np.full_like(lam, self.spin_nsub.value()), np.zeros_like(lam)

    # ── Fit ─────────────────────────────────────────────────────────────
    def iniciar_ajuste(self):
        """Start the fit in a QThread: MotorWorker (unknown sample, 1 layer)
        or MulticamadaWorker (stack built by the user).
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
        """With 'Unknown sample' ticked, disables building the stack."""
        livre = not checado and not self.ajuste_em_andamento()
        for w in (self.combo_mat, self.btn_addc, self.lista_cam,
                  self.btn_remc, self.btn_clrc):
            w.setEnabled(livre)

    def _camadas_stack(self):
        """Layers of the stack in the order of the list (top -> substrate)."""
        return [self.lista_cam.item(i).data(Qt.UserRole)
                for i in range(self.lista_cam.count())]

    def _preencher_combo_mat(self, selecionar=None):
        """List the materials in two groups, each with a title that cannot be
        selected: measured single layers (LPP and registered) and database."""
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
        """Read the library files again and update the selector."""
        self.biblioteca = bib.carregar_tudo()
        self._preencher_combo_mat(selecionar)

    def cadastrar_camada(self):
        """Open the registration of a measured single layer (gui/layer_registration.py)."""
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
        """Add the material chosen in the library to the stack."""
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
        """Remove the selected layers from the stack."""
        for it in self.lista_cam.selectedItems():
            self.lista_cam.takeItem(self.lista_cam.row(it))

    def _egap_biblioteca(self, nome):
        """Egap of the material (by name) in the library; None if not found."""
        try:
            for m in self.biblioteca:
                if m.get('nome') == nome:
                    return m.get('params', {}).get('Egap')
        except Exception:
            pass
        return None

    def _n_por_camada(self, r):
        """n@633 of each layer, from camadas_nk (top->substrate)."""
        out = []
        for nome, nreal, kimag in r.get('camadas_nk', []):
            out.append(float(np.interp(633, r['lam'], nreal)))
        return out

    def _resultado_velho(self):
        """True (and releases the interface) if the fit that finished is of old data."""
        if not self._descartar_ajuste:
            return False
        self._descartar_ajuste = False
        self.lbl_status.setText('ajuste anterior descartado - clique AJUSTAR')
        self.log('Ajuste dos dados anteriores terminou e foi descartado.')
        self._finalizar_thread()
        return True

    def _empilhamento_ok(self, r):
        """Show the stack result: thickness, Egap and n(633) per layer
        (separated by '/'), RMS per region and the panel with all the parameters.
        """
        if self._resultado_velho():
            return
        self.resultado = r
        e = r['erros']
        flags = r.get('no_limite', [False] * len(r['espessuras']))
        def mark(i, s):
            """Append '*' to the value of layer i when it hit the search bound."""
            return s + ('*' if i < len(flags) and flags[i] else '')
        self._campos['espessura'].setText(
            ' / '.join(mark(i, f'{d:.0f}') for i, d in enumerate(r['espessuras'])))
        # EXTRACTED Egap of each layer (anchored); '*' = hit the bound (low confidence)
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
        # the direct Tauc Egap belongs to the single layer; in the stack the gap of each layer
        # is in the Egap field (otherwise the value of the previous fit stayed on screen)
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
        """End the fit thread and release the interface (button, stack,
        substrate and progress bar)."""
        if self.thread is not None:
            self.thread.quit()
            self.thread.wait()
        self._travar_durante_ajuste(False)

    # ── Interface during the fit ────────────────────────────────────────
    def ajuste_em_andamento(self):
        """True while a fit (automatic, stack, manual or the one of the
        layer registration) is running."""
        if self._dlg_cadastro is not None and self._dlg_cadastro.ajustando():
            return True
        return self.thread is not None and self.thread.isRunning()

    def _aguarde_ajuste(self, acao):
        """If a fit is running, warn that the action has to wait and
        return True (the caller stops). Without a fit, return False."""
        if not self.ajuste_em_andamento():
            return False
        QMessageBox.information(
            self, 'Aguarde',
            f'{acao} so pode ser feito depois que o ajuste em andamento terminar.\n\n'
            'Acompanhe pela barra de progresso no painel "4. Ajuste" e tente de novo '
            'quando ela sumir.')
        return True

    def _confirmar_troca(self, o_que):
        """Before loading a film or substrate with a fit running, ask
        whether the user really wants to switch (the current fit will be discarded)."""
        if not self.ajuste_em_andamento():
            return True
        return QMessageBox.question(
            self, 'Ajuste em andamento',
            f'Ha um ajuste em andamento. Se carregar {o_que} agora, o resultado '
            'desse ajuste sera descartado quando ele terminar.\n\n'
            'Carregar mesmo assim?',
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No) == QMessageBox.Yes

    def _travar_durante_ajuste(self, rodando, indeterminado=False):
        """Turn on (rodando=True) or off the 'fitting' mode: button text,
        progress bar with the elapsed time and the controls that would change the
        fit (substrate and stack), which stay locked until the end."""
        self.btn_fit.setEnabled(not rodando)
        self.btn_fit.setText('AJUSTANDO...' if rodando else 'AJUSTAR')
        for w in (self.rb_vidro, self.rb_medido, self.spin_nsub, self.chk_desconhecida):
            w.setEnabled(not rodando)
        if rodando:
            for w in (self.combo_mat, self.btn_addc, self.lista_cam,
                      self.btn_remc, self.btn_clrc):
                w.setEnabled(False)
            # no measured progress (manual fit): a running 'busy' bar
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
        """Every second, show the elapsed time of the fit inside the bar."""
        seg = self._relogio.elapsed() // 1000
        tempo = f'{seg // 60}:{seg % 60:02d}'
        if self.barra.maximum() == 0:
            self.barra.setFormat(tr('ajustando... ') + tempo)
        else:
            self.barra.setFormat(f'%p%  ({tempo})')

    def closeEvent(self, ev):
        """Closing in the middle of a fit asks for confirmation (the fit is lost)."""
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
        """Show the single-layer result and keep the layer of the winning model
        for the advanced tools (editor, manual fit, error map).
        """
        if self._resultado_velho():
            return
        self.resultado = r
        modelo = r.get('modelo', 'Tauc-Lorentz (Semicondutor)')
        # keep the layer with the WINNING model, for the tools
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
        """Save the fitted single layer to the user library (core/library.py).
        Uses the HOMOGENEOUS fit (the multilayer engine treats each layer as homogeneous)."""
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
        """Fill in the single-layer result fields (thickness, Egap, Tauc Egap,
        n(633) and RMS per region), in red when the value is unreliable.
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
        """Show or hide the panel with all the fit parameters."""
        self.txt_todos.setVisible(aberto)
        self.btn_todos.setText(('- Ocultar' if aberto else '+ Mostrar')
                               + ' todos os parametros')

    def _preencher_todos(self):
        """Fill in the expandable panel with ALL the fit parameters."""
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
        """Record the worker error in the log and release the interface."""
        self._descartar_ajuste = False
        self.lbl_status.setText('erro')
        self.log('ERRO no ajuste: ' + msg)
        self._finalizar_thread()

    def _camada_de_params(self, model, params):
        """Build a layer dict (with params_config) from fitted parameters."""
        cfg = MODEL_CONFIGS.get(model, [])
        pc = []
        for (k, v, mn, mx) in cfg:
            val = float(params.get(k, v))
            pc.append((k, val, min(mn, val), max(mx, val)))
        return {'model': model, 'ui_name': model, 'params': dict(params),
                'params_config': pc, 'locked_params': set()}

    # ── Advanced tools ───────────────────────────────────────────
    def abrir_editor_camada(self):
        """Open the layer editor to configure the model and locks of the manual fit."""
        # the end of the fit replaces the model by the winner: configuring now would be lost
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
        """Fit with the model and locks chosen in the editor (OptimizationWorker)."""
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
        """Convert the result of the manual fit to the same format as the automatic engine."""
        if self._resultado_velho():
            return
        if res.get('T_sim') is None:      # the worker failed (details in the log)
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
        """Open the Virtual Laboratory (simulator with sliders)."""
        try:
            self.sim_win = SimulatorWindow(self)
            self.sim_win.show()
        except Exception as ex:
            QMessageBox.critical(self, 'Erro', str(ex))

    def abrir_mapa_erro(self):
        """Open the Error Map around the last fit, single layer (any
        model) or stack (with the simulator from _mapa_empilhamento)."""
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
            if 'espessuras' in r:            # stack (multilayer)
                params, rotulos, sim = self._mapa_empilhamento(r)
                dlg = MapaErroDialog(self, lam, T_film, n_sub, k_sub, params,
                                     simulador=sim, rotulos=rotulos,
                                     titulo='Mapa de Erro - empilhamento')
            elif 'espessura' in r.get('params', {}):   # single layer, any model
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
        """Parameters, labels and simulator T(p) of the fitted stack, for the
        error map. Uses the same physics as the fit (_tmm of the multilayer engine,
        with n scale, Egap per layer and roughness)."""
        from core.multilayer_engine import _tmm
        mats = r.get('mats')
        if not mats:   # old result, without the materials: look them up by name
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
                    continue        # material without Egap: axis has no effect on the map
                params[f'Egap_{i + 1}'] = float(r['egaps'][i])
                rotulos[f'Egap_{i + 1}'] = f'Egap{i + 1} - {nome} (eV)'
        params['rugosidade'] = float(r.get('rugosidade') or 0.0)
        rotulos['rugosidade'] = 'rugosidade (fracao de d)'

        def sim(lam, ns, ks, p):
            """T of the stack for the parameter dict p of the map (d, n_scale, Egap, roughness)."""
            ds = [p[f'd{i + 1}'] for i in range(nL)]
            scs = [p[f'n_scale{i + 1}'] for i in range(nL)]
            egs = ([p.get(f'Egap_{i + 1}') for i in range(nL)] if extraido else [None] * nL)
            return _tmm(lam, mats, ds, scs, egs, ns, ks, max(0.0, p['rugosidade']), npts=7)
        return params, rotulos, sim

    def abrir_guia(self):
        """Open the start guide (the same one shown when the program starts)."""
        try:
            GuiaInicialDialog(self).exec_()
        except Exception as ex:
            QMessageBox.critical(self, 'Erro', str(ex))

    def mostrar_guia_se_preciso(self):
        """At start-up: show the guide, unless the user has ticked
        'Do not show again'."""
        if guia_deve_abrir():
            self.abrir_guia()

    def abrir_ajuda(self):
        """Open the help window."""
        try:
            HelpDialog(self).exec_()
        except Exception as ex:
            QMessageBox.critical(self, 'Erro', str(ex))

    # ── Plots ───────────────────────────────────────────────────────────
    def desenhar(self):
        """Redraw the plot according to the chosen view: transmittance, n/k, alpha
        or residual per region. For single layers and multilayers, the stretches where the
        data do not constrain n/k/alpha are drawn dotted.
        """
        try:
            self._desenhar()
        except Exception as e:
            # a plot that cannot be drawn must not bring the program down
            import traceback
            self.log(f'Nao foi possivel desenhar o grafico: {e}')
            print(traceback.format_exc())
            self.fig.clear()
            self.canvas.draw()

    def _desenhar(self):
        """The drawing itself (called by desenhar, which catches any error)."""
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
                _plot_dado_extrap(ax, r['lam'], r['n'], unc, 'b', 'n')   # n also dotted where opaque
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
                    u_i = np.ones_like(n, dtype=bool) if finas[i] else unc   # thin layer: not determined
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

    # ── Export ──────────────────────────────────────────────────────────
    def exportar_csv(self):
        """Export lambda, measured and fitted T and n, k, alpha (single layer) or
        n and k of each layer (stack).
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
            # stack: n and k of each layer (top -> substrate)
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
        # summary with parameters, warnings and uncertainty (the same JSON as the command line)
        try:
            import json
            from core.output import para_json, resumo_mono, resumo_empilhamento
            res = resumo_mono(r) if 'n' in r else resumo_empilhamento(r)
            pj = os.path.splitext(path)[0] + '_resumo.json'
            with open(pj, 'w', encoding='utf-8') as f:
                json.dump(res, f, default=para_json, indent=2, ensure_ascii=False)
            self.log(f'Resumo com incerteza exportado: {os.path.basename(pj)}')
        except Exception as e:
            self.log(f'Resumo JSON nao exportado ({e})')

    def exportar_png(self):
        """Save the current plot as PNG or PDF."""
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
        """Write a time-stamped line to the log."""
        import datetime
        ts = datetime.datetime.now().strftime('%H:%M:%S')
        self.log_box.append(f'[{ts}] {msg}')
