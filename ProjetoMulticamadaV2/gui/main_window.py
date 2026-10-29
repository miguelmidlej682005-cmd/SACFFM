"""main_window.py - Janela principal da interface ANTIGA (python main_antigo.py).

Otimizador generico: o usuario monta as camadas no editor, escolhe a estrategia
(livre, Fase 1 com foco no IR para ancorar a espessura, Fase 2 com foco no UV
para o bandgap, ou pesos personalizados) e roda o ajuste. Tambem ha um botao de
otimizacao automatica em duas fases. Mantida para consulta e comparacao; a
interface atual e gui/analisador_novo.py.
"""
import numpy as np
import datetime
import traceback
from PyQt5.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QGroupBox, QFrame, QTextEdit,
    QFileDialog, QTabWidget, QMessageBox, QListWidget,
    QDoubleSpinBox, QComboBox
)
from PyQt5.QtCore import QThread
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.backends.backend_qt5agg import NavigationToolbar2QT as NavigationToolbar
from matplotlib.figure import Figure
from scipy.interpolate import interp1d

from workers.optimizer import OptimizationWorker, ABSORPTION_PARAM_NAMES, TwoPhaseWorker
from gui.layer_editor import LayerEditorDialog
from core.physics import compute_complex_index
from core.pre_analysis import estimate_initial_params
from gui.mapping_dialog import MappingDialog
from gui.simulator import SimulatorWindow
from gui.help_dialog import HelpDialog


# ══════════════════════════════════════════════════════════════════════════════
# Constantes de Estratégia
# ══════════════════════════════════════════════════════════════════════════════
PHASE_FREE   = "Livre (sem pesos)"
PHASE_1      = "Fase 1 — IR Focus (Espessura)"
PHASE_2      = "Fase 2 — UV Focus (Bandgap)"
PHASE_CUSTOM = "Personalizado"

PHASE_DESCRIPTIONS = {
    PHASE_FREE  : "MSE uniforme em todo o espectro. Todos os parâmetros livres (salvo travas manuais).",
    PHASE_1     : ("Peso máximo na região IR/visível (λ > corte).\n"
                   "Parâmetros de absorção UV travados automaticamente.\n"
                   "→ Ancora espessura via franjas de interferência."),
    PHASE_2     : ("Peso máximo na região UV (λ < corte).\n"
                   "Espessura travada automaticamente em todas as camadas.\n"
                   "→ Extrai bandgap e força do oscilador."),
    PHASE_CUSTOM: "Configure manualmente os pesos UV e IR e execute.",
}


class AnalisadorMulticamada(QMainWindow):
    """Janela principal da interface antiga (ajuste generico com pesos espectrais)."""
    def __init__(self):
        """Inicializa o estado (dados, substrato, camadas, worker) e monta a interface."""
        super().__init__()
        self.setWindowTitle("Analisador Multicamadas Pro v2.0 (Pesos Espectrais)")
        self.setGeometry(100, 100, 1380, 900)
        self.setStyleSheet("""
            * { font-size: 9pt; }
            QPushButton { padding: 5px; }
            QGroupBox { font-weight: bold; }
        """)
        self.data_film          = None
        self.data_sub           = None
        self.substrate_nk_cache = None
        self.worker             = None
        self.worker_thread      = None
        self.last_results       = None
        self.layers             = []
        self._weight_line       = None   # linha de pesos no gráfico T
        self._pre_analysis      = None   # resultado da pré-análise de Swanepoel
        self.init_ui()

    # ──────────────────────────────────────────────────────────────────
    def init_ui(self):
        """Monta o painel de controles a esquerda e as abas de graficos a direita."""
        main_widget = QWidget()
        self.setCentralWidget(main_widget)
        main_layout = QHBoxLayout(main_widget)

        # ─── Painel esquerdo ──────────────────────────────────────────
        left_panel = QFrame()
        left_panel.setFixedWidth(440)
        left_layout = QVBoxLayout(left_panel)

        left_layout.addWidget(self._build_gb_files())
        left_layout.addWidget(self._build_gb_layers())
        left_layout.addWidget(self._build_gb_strategy())   # NOVO
        left_layout.addWidget(self._build_gb_actions())
        left_layout.addWidget(self._build_log_box(), 1)

        # ─── Painel direito (abas de gráfico) ────────────────────────
        self.tabs     = QTabWidget()
        self.tab_T    = self._create_plot_tab()
        self.tab_nk   = self._create_plot_tab()
        self.tab_alpha = self._create_plot_tab()
        self.tabs.addTab(self.tab_T['widget'],     "Transmissão")
        self.tabs.addTab(self.tab_nk['widget'],    "Índice de Refração")
        self.tabs.addTab(self.tab_alpha['widget'], "Absorção")

        main_layout.addWidget(left_panel)
        main_layout.addWidget(self.tabs)
        self._setup_axes()

    # ──────────────────────────────────────────────────────────────────
    # Builders de sub-painéis
    # ──────────────────────────────────────────────────────────────────
    def _build_gb_files(self):
        """Grupo 'Arquivos': botoes para carregar filme e substrato."""
        gb = QGroupBox("1. Importar Dados")
        l  = QVBoxLayout()
        self.btn_load_film = QPushButton("Carregar Filme (.csv)")
        self.btn_load_film.clicked.connect(lambda: self.load_data('film'))
        self.btn_load_sub  = QPushButton("Carregar Substrato (.csv)")
        self.btn_load_sub.clicked.connect(lambda: self.load_data('sub'))
        l.addWidget(self.btn_load_film)
        l.addWidget(self.btn_load_sub)
        gb.setLayout(l)
        return gb

    def _build_gb_layers(self):
        """Grupo 'Camadas': lista e botoes de adicionar, editar e remover."""
        gb = QGroupBox("2. Pilha de Camadas")
        l  = QVBoxLayout()
        self.list_layers = QListWidget()
        self.list_layers.setStyleSheet("font-size:10pt;")
        self.list_layers.doubleClicked.connect(self.edit_layer)
        l.addWidget(self.list_layers)
        h = QHBoxLayout()
        for lbl, slot in [("Adicionar", self.add_layer),
                           ("Remover",   self.remove_layer),
                           ("Editar",     self.edit_layer)]:
            btn = QPushButton(lbl)
            btn.clicked.connect(slot)
            h.addWidget(btn)
        l.addLayout(h)
        gb.setLayout(l)
        return gb

    def _build_gb_strategy(self):
        """Painel central: Estratégia de Pesos Espectrais."""
        gb = QGroupBox("3. Estratégia de Pesos Espectrais")
        l  = QVBoxLayout()

        # ── Seletor de fase ──────────────────────────────────────────
        h_phase = QHBoxLayout()
        h_phase.addWidget(QLabel("Estratégia:"))
        self.combo_phase = QComboBox()
        self.combo_phase.addItems([PHASE_FREE, PHASE_1, PHASE_2, PHASE_CUSTOM])
        self.combo_phase.currentTextChanged.connect(self._on_phase_changed)
        h_phase.addWidget(self.combo_phase)
        l.addLayout(h_phase)

        # ── Corte UV/IR ──────────────────────────────────────────────
        h_cut = QHBoxLayout()
        h_cut.addWidget(QLabel("Corte λ (nm):"))
        self.spin_cutoff = QDoubleSpinBox()
        self.spin_cutoff.setRange(300, 2500)
        self.spin_cutoff.setValue(500.0)
        self.spin_cutoff.setSuffix(" nm")
        self.spin_cutoff.valueChanged.connect(self._refresh_strategy_label)
        h_cut.addWidget(self.spin_cutoff)
        l.addLayout(h_cut)

        # ── Pesos customizados (visíveis só em modo custom) ──────────
        self.gb_custom = QGroupBox("Pesos Personalizados")
        h_w = QHBoxLayout()
        h_w.addWidget(QLabel("W (UV, λ < corte):"))
        self.spin_w_uv = QDoubleSpinBox()
        self.spin_w_uv.setRange(0.0, 100.0); self.spin_w_uv.setValue(1.0); self.spin_w_uv.setSingleStep(0.1)
        h_w.addWidget(self.spin_w_uv)
        h_w.addWidget(QLabel("W (IR, λ > corte):"))
        self.spin_w_ir = QDoubleSpinBox()
        self.spin_w_ir.setRange(0.0, 100.0); self.spin_w_ir.setValue(1.0); self.spin_w_ir.setSingleStep(0.1)
        h_w.addWidget(self.spin_w_ir)
        self.gb_custom.setLayout(h_w)
        self.gb_custom.setVisible(False)
        l.addWidget(self.gb_custom)

        # ── Botões de fase rápida ────────────────────────────────────
        h_btns = QHBoxLayout()
        for txt, phase, color in [
            ("Fase 1 (IR/Espessura)", PHASE_1, "#FFF9C4"),
            ("Fase 2 (UV/Bandgap)",  PHASE_2, "#E1F5FE"),
            ("Livre",                 PHASE_FREE, "#E8F5E9"),
        ]:
            btn = QPushButton(txt)
            btn.setStyleSheet(f"background-color:{color}; padding:6px;")
            btn.clicked.connect(lambda _, p=phase: self._quick_set_phase(p))
            h_btns.addWidget(btn)
        l.addLayout(h_btns)

        # ── Botão preview pesos ──────────────────────────────────────
        btn_preview = QPushButton("Visualizar Pesos no Grafico")
        btn_preview.setStyleSheet(" padding:5px;")
        btn_preview.clicked.connect(self._preview_weights)
        l.addWidget(btn_preview)

        # ── Label descritivo ─────────────────────────────────────────
        self.lbl_strategy = QLabel()
        self.lbl_strategy.setWordWrap(True)
        self.lbl_strategy.setStyleSheet(
            "color:#333; "
            "border-radius:4px; padding:5px;"
        )
        l.addWidget(self.lbl_strategy)

        gb.setLayout(l)
        self._on_phase_changed(PHASE_FREE)   # inicializa label
        return gb

    def _build_gb_actions(self):
        """Grupo de acoes: ajustar, ajuste automatico, parar, mapa, simulador e ajuda."""
        gb = QGroupBox("4. Execução & Ferramentas")
        l  = QVBoxLayout()

        self.btn_auto = QPushButton("AJUSTE AUTOMATICO (2 Fases)")
        self.btn_auto.setStyleSheet("font-weight:bold; padding:10px;")
        self.btn_auto.clicked.connect(self.start_auto_optimization)

        self.btn_fit = QPushButton("Ajuste Manual (fase selecionada)")
        self.btn_fit.setStyleSheet("padding:8px;")
        self.btn_fit.clicked.connect(self.start_optimization)

        h_tools = QHBoxLayout()
        self.btn_map = QPushButton("Mapa de Erro")
        self.btn_map.setStyleSheet("")
        self.btn_map.clicked.connect(self.open_mapping)
        self.btn_sim = QPushButton("Lab Virtual")
        self.btn_sim.setStyleSheet("")
        self.btn_sim.clicked.connect(self.open_simulator)
        self.btn_help = QPushButton("Ajuda")
        self.btn_help.setStyleSheet("")
        self.btn_help.clicked.connect(self.open_help)
        h_tools.addWidget(self.btn_map)
        h_tools.addWidget(self.btn_sim)
        h_tools.addWidget(self.btn_help)

        self.btn_stop = QPushButton("Parar")
        self.btn_stop.clicked.connect(self.stop_optimization)

        l.addWidget(self.btn_auto)
        l.addWidget(self.btn_fit)
        l.addLayout(h_tools)
        l.addWidget(self.btn_stop)
        gb.setLayout(l)
        return gb

    def _build_log_box(self):
        """Caixa de texto do log de execucao."""
        self.log_box = QTextEdit()
        self.log_box.setReadOnly(True)
        return self.log_box

    # ──────────────────────────────────────────────────────────────────
    # Lógica de estratégia espectral
    # ──────────────────────────────────────────────────────────────────
    def _on_phase_changed(self, phase_text):
        """Atualiza a descricao e o grafico de pesos quando a fase muda."""
        self.gb_custom.setVisible(phase_text == PHASE_CUSTOM)
        self._refresh_strategy_label()

    def _quick_set_phase(self, phase):
        """Atalho: seleciona uma fase no combo."""
        self.combo_phase.setCurrentText(phase)

    def _refresh_strategy_label(self):
        """Mostra o texto explicativo da fase escolhida."""
        phase = self.combo_phase.currentText()
        desc  = PHASE_DESCRIPTIONS.get(phase, "")
        cut   = self.spin_cutoff.value()
        self.lbl_strategy.setText(
            f"<b>Estratégia:</b> {phase}\n"
            f"<b>Corte λ:</b> {cut:.0f} nm\n\n{desc}"
        )

    def build_weight_vector(self, lam: np.ndarray) -> np.ndarray:
        """Constrói o vetor de pesos por comprimento de onda."""
        phase = self.combo_phase.currentText()
        cut   = self.spin_cutoff.value()
        w     = np.ones(len(lam), dtype=float)

        if phase == PHASE_FREE:
            pass  # uniforme

        elif phase == PHASE_1:
            # Pesos altos no IR (λ > corte), baixos no UV
            w = np.where(lam >= cut, 10.0, 0.1)

        elif phase == PHASE_2:
            # Pesos altos no UV (λ < corte), baixos no IR
            w = np.where(lam <= cut, 10.0, 0.1)

        elif phase == PHASE_CUSTOM:
            w_uv = max(self.spin_w_uv.value(), 1e-6)
            w_ir = max(self.spin_w_ir.value(), 1e-6)
            w    = np.where(lam <= cut, w_uv, w_ir)

        # Suavização de transição (janela Hann de 30 pontos)
        w = self._smooth_transition(lam, w, cut, width_nm=30.0)
        return w

    @staticmethod
    def _smooth_transition(lam, w, cut, width_nm=30.0):
        """Suaviza a transição no ponto de corte para evitar artefatos."""
        w_out = w.copy()
        mask  = np.abs(lam - cut) < width_nm
        if mask.sum() < 2:
            return w_out
        x    = lam[mask]
        t    = (x - x.min()) / (x.max() - x.min() + 1e-9)   # 0 → 1
        w_lo = w[lam <= cut - width_nm / 2]
        w_hi = w[lam >= cut + width_nm / 2]
        v_lo = w_lo[-1] if len(w_lo) else w.min()
        v_hi = w_hi[0]  if len(w_hi) else w.max()
        # Interpolação cossenoidal
        w_out[mask] = v_lo + (v_hi - v_lo) * (0.5 - 0.5 * np.cos(np.pi * t))
        return w_out

    def build_frozen_set(self) -> set:
        """
        Retorna o conjunto de (layer_idx, param_key) completamente travados.
        Combina:
          1. Travas manuais definidas no LayerEditorDialog (por parâmetro)
          2. Travas automáticas da fase selecionada

        Regra especial da Fase 1: permissiv_fundo e eps_inf sao SEMPRE liberados,
        mesmo se o usuario os travou manualmente. Eles controlam a amplitude das
        franjas e precisam ser livres para que o otimizador encontre a espessura
        correta. Sem isso, o modelo gera franja com amplitude errada e o algoritmo
        converge para um d incorreto.
        """
        frozen = set()
        phase  = self.combo_phase.currentText()

        for layer_idx, layer in enumerate(self.layers):
            # 1) Travas manuais do editor
            for key in layer.get('locked_params', set()):
                frozen.add((layer_idx, key))

            # 2) Travas automaticas por fase
            if phase == PHASE_1:
                for key in layer.get('params', {}).keys():
                    if key in ABSORPTION_PARAM_NAMES:
                        frozen.add((layer_idx, key))
                # Garante que permissiv_fundo/eps_inf ficam livres na Fase 1
                for bg_key in ('permissiv_fundo', 'eps_inf'):
                    frozen.discard((layer_idx, bg_key))

            elif phase == PHASE_2:
                frozen.add((layer_idx, 'espessura'))

        return frozen

    def _preview_weights(self):
        """Sobrepõe o vetor de pesos normalizado no gráfico de Transmissão."""
        if self.data_film is None:
            QMessageBox.information(self, "Info", "Carregue um arquivo de filme primeiro.")
            return
        lam = self.data_film[:, 0]
        w   = self.build_weight_vector(lam)
        # Normaliza para escala 0–100 para ficar legível junto com T(%)
        w_norm = w / w.max() * 100.0

        # Remove linha anterior se existir
        if self._weight_line is not None:
            try:
                self._weight_line.remove()
            except Exception:
                pass

        self._weight_line, = self.ax_T.plot(
            lam, w_norm, 'b--', alpha=0.6, linewidth=1.5,
            label=f"Pesos ({self.combo_phase.currentText()})"
        )
        self.ax_T.legend()
        self.tab_T['canvas'].draw()
        self.log("Pesos visualizados no gráfico de transmissão.")

    # ──────────────────────────────────────────────────────────────────
    # Utilitários de layout
    # ──────────────────────────────────────────────────────────────────
    def _create_plot_tab(self):
        """Cria uma aba com figura matplotlib e barra de ferramentas."""
        w   = QWidget()
        l   = QVBoxLayout(w)
        fig = Figure()
        canvas  = FigureCanvas(fig)
        toolbar = NavigationToolbar(canvas, self)
        l.addWidget(toolbar)
        l.addWidget(canvas)
        return {'widget': w, 'fig': fig, 'canvas': canvas}

    def _setup_axes(self):
        """Cria os eixos de T, n, k e alfa e seus rotulos."""
        self.ax_T = self.tab_T['fig'].add_subplot(111)
        self.ax_T.set_title("Ajuste Multicamadas")
        self.ax_T.set_ylabel("Transmissão (%)")
        self.ax_T.set_xlabel("Comprimento de Onda (nm)")
        self.ax_T.grid(True, linestyle='--')

        self.ax_n = self.tab_nk['fig'].add_subplot(211)
        self.ax_k = self.tab_nk['fig'].add_subplot(212, sharex=self.ax_n)
        self.ax_n.set_ylabel("n"); self.ax_n.grid(True)
        self.ax_k.set_ylabel("k"); self.ax_k.grid(True)

        self.ax_a = self.tab_alpha['fig'].add_subplot(111)
        self.ax_a.set_title("Coeficiente de Absorção")
        self.ax_a.set_xlabel("Comprimento de Onda (nm)")
        self.ax_a.set_ylabel("α (cm⁻¹)")
        self.ax_a.grid(True)

    # ──────────────────────────────────────────────────────────────────
    # Janelas auxiliares
    # ──────────────────────────────────────────────────────────────────
    def open_mapping(self):
        """Abre o mapa de erro antigo com as camadas atuais."""
        if self.data_film is None or not self.layers:
            QMessageBox.warning(self, "Atenção", "Carregue filme e adicione camadas primeiro.")
            return
        lam    = self.data_film[:, 0]
        nk_sub = self._interpolated_nk_sub(lam)
        try:
            dlg = MappingDialog(self, self.layers, self.data_film, nk_sub)
            dlg.exec_()
        except Exception as e:
            self.log(f"Erro ao abrir mapa: {e}")

    def open_simulator(self):
        """Abre o Laboratorio Virtual."""
        try:
            self.sim_window = SimulatorWindow(self)
            self.sim_window.show()
        except Exception as e:
            self.log(f"Erro ao abrir simulador: {e}")

    def open_help(self):
        """Abre o guia passo a passo."""
        try:
            dlg = HelpDialog(self)
            dlg.exec_()
        except Exception as e:
            self.log(f"Erro ao abrir ajuda: {e}")

    # ──────────────────────────────────────────────────────────────────
    # Gerenciamento de camadas
    # ──────────────────────────────────────────────────────────────────
    def add_layer(self):
        """Abre o editor para uma camada nova e a adiciona a lista."""
        try:
            dlg = LayerEditorDialog(self, pre_analysis=self._pre_analysis)
            if dlg.exec_():
                new_layer = dlg.get_layer_data()
                if not new_layer or 'params' not in new_layer:
                    return
                self.layers.append(new_layer)
                self.update_layer_list()
                self.log(f"Camada adicionada: {new_layer.get('ui_name')}")
        except Exception as e:
            self.log(f"Erro add: {e}")

    def remove_layer(self):
        """Remove a camada selecionada."""
        row = self.list_layers.currentRow()
        if row >= 0:
            del self.layers[row]
            self.update_layer_list()

    def edit_layer(self):
        """Abre o editor com a camada selecionada e salva as mudancas."""
        try:
            row = self.list_layers.currentRow()
            if row >= 0:
                dlg = LayerEditorDialog(self, self.layers[row])
                if dlg.exec_():
                    self.layers[row] = dlg.get_layer_data()
                    self.update_layer_list()
                    self.log(f"Camada {row+1} editada.")
        except Exception as e:
            self.log(f"Erro edit: {e}")

    def update_layer_list(self):
        """Redesenha a lista de camadas (nome, espessura e numero de travas)."""
        self.list_layers.clear()
        for i, l in enumerate(self.layers):
            thick  = l.get('params', {}).get('espessura', '?')
            name   = l.get('ui_name', 'Camada')
            locked = l.get('locked_params', set())
            lock_indicator = f" [trav.]×{len(locked)}" if locked else ""
            try:
                self.list_layers.addItem(
                    f"{i+1}. {name} ({thick:.1f} nm){lock_indicator}"
                )
            except Exception:
                self.list_layers.addItem(f"{i+1}. {name}{lock_indicator}")

    # ──────────────────────────────────────────────────────────────────
    # Carregamento de dados
    # ──────────────────────────────────────────────────────────────────
    def load_data(self, ftype):
        """Le um CSV/TXT de filme (ftype='film') ou de substrato.

        Detecta sozinho o separador e a primeira linha numerica. Para o substrato,
        calcula n(lambda) invertendo a formula de lamina com duas superficies.
        Depois tenta a pre-analise de Swanepoel.
        """
        path, _ = QFileDialog.getOpenFileName(
            self, "Abrir", "", "CSV (*.csv *.txt)"
        )
        if not path:
            return
        try:
            with open(path, 'r', encoding='utf-8', errors='ignore') as f:
                lines = f.readlines()
            delimiter, start_row = None, 0
            for i, line in enumerate(lines):
                line = line.strip()
                if not line:
                    continue
                for d in [',', '\t', ';', ' ']:
                    parts = line.split(d)
                    if len(parts) < 2:
                        continue
                    try:
                        v = parts[0].strip().replace(',', '.')
                        float(v)
                        delimiter = d
                        start_row = i
                        break
                    except Exception:
                        continue
                if delimiter:
                    break
            # Para arquivos separados por espaco, delimiter=None faz o numpy
            # tratar qualquer sequencia de espacos como um unico separador.
            load_delim = None if delimiter == ' ' else delimiter
            data = np.loadtxt(path, delimiter=load_delim, skiprows=start_row)
            data = data[data[:, 0].argsort()]

            if ftype == 'film':
                self.data_film = data
                # Remove linha de pesos anterior
                self._weight_line = None
                self.ax_T.clear()
                self.ax_T.set_title("Ajuste Multicamadas")
                self.ax_T.set_ylabel("Transmissão (%)")
                self.ax_T.set_xlabel("Comprimento de Onda (nm)")
                self.ax_T.grid(True, linestyle='--')
                self.ax_T.plot(data[:, 0], data[:, 1], 'k.', ms=3, label='Exp.')
                self.line_fit, = self.ax_T.plot([], [], 'r-', linewidth=2, label='Ajuste')
                self.ax_T.legend()
                self.tab_T['canvas'].draw()
                self.log(f"Filme carregado: {len(data)} pontos.")
                self._try_pre_analysis()   # tenta estimativa automática
            else:
                self.data_sub = data
                lam = data[:, 0]
                T   = np.clip(data[:, 1] / 100, 0.02, 0.999)
                # Índice do substrato pela fórmula de 2 superfícies (T = 4s/(s+1)²),
                # invertida: resolve s² + (2 - 4/T)·s + 1 = 0, raiz física s > 1.
                # (A fórmula antiga 1/T + sqrt(1/T²-1) era de interface única e
                #  explodia no UV onde T→0.)
                b    = -(4.0 / T - 2.0)
                disc = np.clip(b ** 2 - 4.0, 0.0, None)
                ns   = (-b + np.sqrt(disc)) / 2.0
                ns   = np.clip(ns, 1.0, 4.0)   # limita picos no UV onde T→0
                self.substrate_nk_cache = (lam, ns, np.zeros_like(ns))
                self.log("Substrato carregado e n(λ) calculado.")
                self._try_pre_analysis()   # tenta estimativa automática
        except Exception as e:
            self.log(f"Erro load: {e}\n{traceback.format_exc()}")

    # ──────────────────────────────────────────────────────────────────
    # Pré-análise automática (Swanepoel/Cisneros)
    # ──────────────────────────────────────────────────────────────────
    def _try_pre_analysis(self):
        """
        Roda a estimativa de Swanepoel assim que filme e substrato estiverem
        disponíveis. Salva o resultado em self._pre_analysis e loga um resumo.
        É seguro chamar várias vezes — roda de novo sempre que um novo arquivo
        for carregado.
        """
        if self.data_film is None or self.data_sub is None:
            return   # ainda falta um dos dois

        try:
            lam    = self.data_film[:, 0]
            T_film = self.data_film[:, 1] / 100.0

            # Interpola o substrato na mesma grade de λ do filme
            lam_sub = self.data_sub[:, 0]
            T_sub   = self.data_sub[:, 1] / 100.0
            T_sub_i = np.interp(lam, lam_sub, T_sub)

            r = estimate_initial_params(lam, T_film, T_sub_i)
            self._pre_analysis = r

            self.log("--- Pre-analise de Swanepoel ---")
            if r['success']:
                self.log(
                    f"  Espessura estimada : {r['d_estimate']} nm  "
                    f"(bounds sugeridos: [{r['d_min']}, {r['d_max']}] nm)"
                )
                if r['egap_estimate'] is not None:
                    self.log(
                        f"  Egap estimado      : {r['egap_estimate']} eV  "
                        f"(borda em {r['lam_edge']} nm | "
                        f"bounds: [{r['egap_min']}, {r['egap_max']}] eV)"
                    )
                self.log(
                    f"  n_substrato estimado : {r['n_sub']:.4f}  |  "
                    f"Picos em {[int(x) for x in r['peaks_lam']]} nm  |  "
                    f"Vales em {[int(x) for x in r['valleys_lam']]} nm"
                )
                if r['n_at_fringes']:
                    for lam_f, n_f in r['n_at_fringes'].items():
                        self.log(f"  n({lam_f} nm) ≈ {n_f:.4f}")
                self.log(
                    "  ✅ Esses valores serão usados como chute inicial "
                    "ao adicionar uma nova camada."
                )
            else:
                self.log(f"  ⚠ {r['message']}")
            self.log("---")

        except Exception as e:
            self.log(f"Pre-analise falhou: {e}")

    # ──────────────────────────────────────────────────────────────────
    # Otimização
    # ──────────────────────────────────────────────────────────────────
    def _interpolated_nk_sub(self, lam):
        """n, k do substrato interpolados na grade lam (vidro n = 1,5 se nao houver)."""
        if self.substrate_nk_cache:
            try:
                nk = self.substrate_nk_cache
                fn = interp1d(nk[0], nk[1], fill_value="extrapolate")
                fk = interp1d(nk[0], nk[2], fill_value="extrapolate")
                return (fn(lam), fk(lam))
            except Exception:
                pass
        return (np.full_like(lam, 1.5), np.zeros_like(lam))

    def _is_busy(self):
        """True se ja existe uma otimizacao rodando."""
        return self.worker_thread is not None and self.worker_thread.isRunning()

    def start_optimization(self):
        """Monta pesos e travas da estrategia escolhida e roda o OptimizationWorker."""
        if self.data_film is None or not self.layers:
            QMessageBox.warning(self, "Erro", "Carregue o filme e adicione camadas.")
            return
        if self._is_busy():
            QMessageBox.information(self, "Aguarde", "Ja existe um ajuste em andamento.")
            return

        lam    = self.data_film[:, 0]
        nk_sub = self._interpolated_nk_sub(lam)

        # ── Constrói vetor de pesos e conjunto de parâmetros travados ──
        weight_vector = self.build_weight_vector(lam)
        frozen_set    = self.build_frozen_set()

        # Informa ao usuário quais travas estão ativas
        phase = self.combo_phase.currentText()
        n_frozen_manual = sum(len(l.get('locked_params', set())) for l in self.layers)
        self.log(f"Estratégia: {phase}")
        self.log(f"Travados manual: {n_frozen_manual} | Por fase: {len(frozen_set)-n_frozen_manual}")

        self.btn_fit.setEnabled(False)
        self.btn_auto.setEnabled(False)
        self.worker_thread = QThread()
        self.worker = OptimizationWorker(
            target_T           = self.data_film[:, 1] / 100.0,
            lam                = lam,
            nk_sub             = nk_sub,
            layers_to_optimize = self.layers,
            weight_vector      = weight_vector,
            frozen_set         = frozen_set,
        )
        self.worker.moveToThread(self.worker_thread)
        self.worker.log.connect(self.log)
        self.worker.update_plot.connect(self.update_live_plot)
        self.worker.finished.connect(self.done)
        self.worker_thread.started.connect(self.worker.run)
        self.worker_thread.start()

    def stop_optimization(self):
        """Pede ao worker que pare (a DE para no proximo callback)."""
        if self.worker:
            self.worker.is_running = False

    def start_auto_optimization(self):
        """Roda as duas fases automaticamente, sem intervencao do usuario."""
        if self.data_film is None or not self.layers:
            QMessageBox.warning(self, "Erro", "Carregue o filme e adicione camadas.")
            return
        if self._is_busy():
            QMessageBox.information(self, "Aguarde", "Ja existe um ajuste em andamento.")
            return

        lam    = self.data_film[:, 0]
        nk_sub = self._interpolated_nk_sub(lam)

        self.btn_auto.setEnabled(False)
        self.btn_fit.setEnabled(False)

        self.worker_thread = QThread()
        self.worker = TwoPhaseWorker(
            target_T     = self.data_film[:, 1] / 100.0,
            lam          = lam,
            nk_sub       = nk_sub,
            layers       = self.layers,
            pre_analysis = self._pre_analysis,
        )
        self.worker.moveToThread(self.worker_thread)
        self.worker.log.connect(self.log)
        self.worker.update_plot.connect(self.update_live_plot)
        self.worker.finished.connect(self.done)
        self.worker_thread.started.connect(self.worker.run)
        self.worker_thread.start()


    def update_live_plot(self, d):
        """Atualiza a curva de ajuste durante a otimizacao."""
        if self.data_film is not None:
            self.line_fit.set_data(self.data_film[:, 0], d['T'] * 100)
            self.tab_T['canvas'].draw()

    def done(self, res):
        """Recebe o resultado: atualiza camadas, graficos de T, n, k e alfa e o log,
        e encerra a thread do worker.
        """
        self.layers = res['final_layers']
        self.update_layer_list()

        # T_sim pode vir None quando a otimizacao foi interrompida ou deu erro.
        if res.get('T_sim') is not None:
            self.line_fit.set_data(self.data_film[:, 0], res['T_sim'] * 100)
            self.tab_T['canvas'].draw()

        self.ax_n.clear(); self.ax_k.clear(); self.ax_a.clear()
        lam = self.data_film[:, 0]
        for i, layer in enumerate(self.layers):
            nk    = compute_complex_index(lam, layer['model'], layer['params'])
            n, k  = nk.real, nk.imag
            alpha = 4 * np.pi * k / (lam * 1e-7)
            lbl   = f"L{i+1}: {layer.get('ui_name','?')}"
            self.ax_n.plot(lam, n, label=lbl)
            self.ax_k.plot(lam, k, label=lbl)
            self.ax_a.plot(lam, alpha, label=lbl)

        for ax in (self.ax_n, self.ax_k, self.ax_a):
            ax.legend()
            ax.grid(True)
        self.tab_nk['canvas'].draw()
        self.tab_alpha['canvas'].draw()

        self.log(f"Ajuste concluido. MSE ponderado: {res['mse']:.6e}")
        for l in self.layers:
            locked = l.get('locked_params', set())
            lock_str = f" [{len(locked)} travados]" if locked else ""
            self.log(f"  {l.get('ui_name')}{lock_str}")
            for k, v in l['params'].items():
                lock_mark = " [trav.]" if k in locked else ""
                self.log(f"      {k}: {v:.4f}{lock_mark}")

        # Encerra a thread de forma limpa (evita "QThread destroyed while running").
        if self.worker_thread is not None:
            self.worker_thread.quit()
            self.worker_thread.wait()
        self.btn_fit.setEnabled(True)
        if hasattr(self, 'btn_auto'):
            self.btn_auto.setEnabled(True)

    def log(self, m):
        """Escreve uma linha com horario na caixa de log."""
        ts = datetime.datetime.now().strftime('%H:%M:%S')
        self.log_box.append(f"[{ts}] {m}")
