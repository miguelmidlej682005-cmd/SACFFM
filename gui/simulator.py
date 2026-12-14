"""simulator.py - Virtual Materials Laboratory.

Window in which the user chooses a dispersion model and moves the parameters
with sliders, seeing at once the transmittance, n/k and alpha of a single layer on
a generic glass (n = 1.5). Meant to build intuition about the effect of each
parameter before fitting real data. The results can be exported as CSV.
"""
import sys
import os
import numpy as np
from PyQt5.QtWidgets import (
    QDialog, QWidget, QVBoxLayout, QHBoxLayout, QLabel, 
    QComboBox, QSlider, QGroupBox, QScrollArea, QTabWidget,
    QPushButton, QFileDialog, QMessageBox
)
from PyQt5.QtCore import Qt
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.backends.backend_qt5agg import NavigationToolbar2QT as NavigationToolbar
from matplotlib.figure import Figure

#imports from core and data
#path fix to make sure core is found
current_dir = os.path.dirname(os.path.abspath(__file__))
root_dir = os.path.abspath(os.path.join(current_dir, '..'))
if root_dir not in sys.path: sys.path.append(root_dir)

from core.physics import transfer_matrix_multilayer, compute_complex_index
from data.materials import MODEL_CONFIGS

class SimulatorWindow(QDialog):
    """Virtual Laboratory window (sliders -> instant simulation)."""
    def __init__(self, parent=None):
        """Set the simulated range (300-1000 nm) and the generic substrate and build the interface."""
        super().__init__(parent)
        self.setWindowTitle("Laboratório Virtual de Materiais")
        self.resize(1150, 750)
        
        #simulation range
        self.lam_sim=np.linspace(300, 1000, 500)
        #generic substrate (glass n=1.5)
        self.n_sub=np.full_like(self.lam_sim, 1.5)
        self.k_sub=np.zeros_like(self.lam_sim)
        self.sliders = {}
        self.sim_data = None
        self.init_ui()
        
    def init_ui(self):
        """Build the left panel (model + sliders + export) and the plot tabs."""
        layout = QHBoxLayout(self)
        
        #left side of the ui
        left_panel = QWidget()
        left_panel.setFixedWidth(380)
        left_layout = QVBoxLayout(left_panel)
        #ui for the model choice
        gb_model=QGroupBox("1. Escolha o Modelo Físico")
        l_model=QVBoxLayout()
        self.combo_model=QComboBox()
        self.combo_model.addItems(MODEL_CONFIGS.keys())
        self.combo_model.currentIndexChanged.connect(self.load_sliders)
        l_model.addWidget(self.combo_model)
        gb_model.setLayout(l_model)
        #parameter sliders
        self.gb_params=QGroupBox("2. Ajuste os Parâmetros")
        self.scroll=QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll_content=QWidget()
        self.slider_layout=QVBoxLayout(self.scroll_content)
        self.scroll.setWidget(self.scroll_content)
        l_params_container = QVBoxLayout()
        l_params_container.addWidget(self.scroll)
        self.gb_params.setLayout(l_params_container)
        #xxportar
        gb_actions=QGroupBox("3. Ações")
        l_act=QVBoxLayout()
        self.btn_export=QPushButton("Salvar Dados Simulados (.csv)")
        self.btn_export.setStyleSheet("font-weight: bold; padding: 10px;")
        self.btn_export.clicked.connect(self.export_csv)
        l_act.addWidget(self.btn_export)
        gb_actions.setLayout(l_act)
        
        left_layout.addWidget(gb_model)
        left_layout.addWidget(self.gb_params)
        left_layout.addWidget(gb_actions)
        #right side of the ui
        self.tabs = QTabWidget()
        self.tab_T = self.create_plot_tab("Transmissão Simulada (%)", "%")
        self.tab_nk = self.create_plot_tab("Índice de Refração (n, k)", "Valor")
        self.tab_alpha = self.create_plot_tab("Coeficiente de Absorção", "cm⁻¹")
        self.tabs.addTab(self.tab_T['widget'], "Transmissão")
        self.tabs.addTab(self.tab_nk['widget'], "Constantes (n, k)")
        self.tabs.addTab(self.tab_alpha['widget'], "Absorção")
        layout.addWidget(left_panel)
        layout.addWidget(self.tabs)
        self.init_lines()
        self.load_sliders()

    def create_plot_tab(self, title, ylabel):
        """Create a tab with a matplotlib figure, toolbar and labelled axes."""
        w=QWidget()
        l=QVBoxLayout(w)
        fig=Figure()
        canvas=FigureCanvas(fig)
        toolbar=NavigationToolbar(canvas, self)
        ax = fig.add_subplot(111)
        ax.set_title(title)
        ax.set_ylabel(ylabel)
        ax.set_xlabel("Comprimento de Onda (nm)")
        ax.grid(True, linestyle='--', alpha=0.6)
        l.addWidget(toolbar)
        l.addWidget(canvas)
        return{'widget': w, 'fig': fig, 'canvas': canvas, 'ax': ax}

    def init_lines(self):
        #initial lines
        """Create the empty T, n, k and alpha curves that the simulation keeps updating."""
        self.line_T,=self.tab_T['ax'].plot([], [], 'r-', linewidth=2)
        self.line_n,=self.tab_nk['ax'].plot([], [], 'b-', label='n (Índice)')
        self.line_k,=self.tab_nk['ax'].plot([], [], 'r-', label='k (Extinção)')
        self.tab_nk['ax'].legend()
        self.line_a, = self.tab_alpha['ax'].plot([], [], 'g-', linewidth=2)

    def load_sliders(self):
        #clear old sliders
        """Recreate the sliders with the parameters of the chosen model.
        Each slider goes from 0 to 1000 and is mapped linearly to [minimum, maximum].
        """
        for i in reversed(range(self.slider_layout.count())): 
            item= self.slider_layout.itemAt(i)
            if item.widget(): item.widget().setParent(None)
        self.sliders={}
        model_name=self.combo_model.currentText()
        config=MODEL_CONFIGS[model_name]
        for key, default, vmin, vmax in config:
            container=QWidget()
            l_row =QVBoxLayout(container)
            l_row.setContentsMargins(0, 5, 0, 5)
            lbl= QLabel(f"{key}: {default:.4f}")
            lbl.setStyleSheet("font-weight: bold;")
            slider =QSlider(Qt.Horizontal)
            slider.setMinimum(0)
            slider.setMaximum(1000)
            if vmax > vmin:
                pos = int(((default - vmin) / (vmax - vmin)) * 1000)
            else:
                pos = 0
            slider.setValue(pos)
            slider.valueChanged.connect(
                lambda val, k=key, mi=vmin, ma=vmax, lb=lbl: self.on_slider_change(val, k, mi, ma, lb)
            )
            l_row.addWidget(lbl)
            l_row.addWidget(slider)
            self.slider_layout.addWidget(container)
            self.sliders[key] = default
        self.update_simulation()

    def on_slider_change(self, value, key, vmin, vmax, label_widget):
        """Convert the slider position into the real value and redo the simulation."""
        real_value= vmin+(value / 1000.0)*(vmax-vmin)
        label_widget.setText(f"{key}: {real_value:.4f}")
        self.sliders[key] =real_value
        self.update_simulation()

    def update_simulation(self):
        """Compute T (transfer matrix), n, k and alpha and redraw the plots."""
        model_name= self.combo_model.currentText()
        try:
            #adapts the simulation to the multilayer form
            layer_temp={
                'model':model_name,
                'params':self.sliders
            }
            layer_list =[layer_temp]
            #calls the multilayer physics
            T_sim= transfer_matrix_multilayer(
                self.lam_sim, layer_list, 
                self.n_sub, self.k_sub
            )
            #n and k must be computed separately (the matrix only returns T)
            n_complex = compute_complex_index(self.lam_sim, model_name, self.sliders)
            n_sim =n_complex.real
            k_sim =n_complex.imag
            alpha_sim = 4 * np.pi * k_sim / (self.lam_sim * 1e-7)
            self.sim_data={
                'lam':self.lam_sim,'T':T_sim * 100,
                'n':n_sim,'k':k_sim,'alpha':alpha_sim
            }
            #update the plots
            self.line_T.set_data(self.lam_sim, self.sim_data['T'])
            self.tab_T['ax'].relim(); self.tab_T['ax'].autoscale_view()
            self.tab_T['canvas'].draw()
            self.line_n.set_data(self.lam_sim, self.sim_data['n'])
            self.line_k.set_data(self.lam_sim, self.sim_data['k'])
            self.tab_nk['ax'].relim(); self.tab_nk['ax'].autoscale_view()
            self.tab_nk['canvas'].draw()
            self.line_a.set_data(self.lam_sim, self.sim_data['alpha'])
            self.tab_alpha['ax'].relim(); self.tab_alpha['ax'].autoscale_view()
            self.tab_alpha['canvas'].draw()
        except Exception as e:
            print(f"Erro simulador: {e}")

    def export_csv(self):
        """Save lambda, T (%), n, k and alpha (cm^-1) of the current simulation as CSV."""
        if self.sim_data is None:return
        path, _ = QFileDialog.getSaveFileName(self, "Salvar", "simulacao.csv", "CSV (*.csv)")
        if not path: return
        try:
            data = np.column_stack((
                self.sim_data['lam'], self.sim_data['T'],
                self.sim_data['n'], self.sim_data['k'], self.sim_data['alpha']
            ))
            header = "ComprimentoOnda(nm),Transmitancia(%),n,k,Alfa(cm-1)"
            np.savetxt(path, data, delimiter=',', header=header, comments='')
            QMessageBox.information(self, "Sucesso", "Dados salvos.")
        except Exception as e:
            QMessageBox.critical(self, "Erro", f"Falha: {e}")