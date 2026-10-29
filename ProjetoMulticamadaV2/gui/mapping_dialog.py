"""mapping_dialog.py - Mapa de erro da interface ANTIGA (gui/main_window.py).

Varre dois parametros quaisquer das camadas num grid e mostra log10(MSE).
A interface nova usa gui/mapa_erro.py, que tem a mesma fisica do ajuste,
faixas automaticas e cortes 1D.
"""
import numpy as np
import traceback
from PyQt5.QtWidgets import (
    QDialog, QWidget, QVBoxLayout, QHBoxLayout, QLabel, 
    QComboBox, QPushButton, QGroupBox, QDoubleSpinBox, QMessageBox, QProgressBar
)
from PyQt5.QtCore import QThread, pyqtSignal
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.backends.backend_qt5agg import NavigationToolbar2QT as NavigationToolbar
from matplotlib.figure import Figure
#importa a física
from core.physics import transfer_matrix_multilayer

class MappingWorker(QThread):
    """Thread que calcula log10(MSE) num grid de dois parametros."""
    progress=pyqtSignal(int)
    finished=pyqtSignal(object) #retorna X, Y, Z_mse
    error=pyqtSignal(str)       #sinal para avisar se der erro

    def __init__(self, layer_list, nk_sub, lam, target_T, 
                 param1_info, param2_info, resolution=40):
        """param1_info/param2_info: (indice da camada, chave, minimo, maximo)."""
        super().__init__()
        self.layer_list=layer_list
        self.nk_sub=nk_sub
        self.lam=lam
        self.target_T=target_T
        self.p1=param1_info 
        self.p2= param2_info 
        self.res = resolution

    def run(self):
        """Varre o grid, emitindo progress a cada 50 pontos e finished com (X, Y, Z).
        Pontos em que a fisica falha ficam com Z = 0.
        """
        try:
            print("THREAD: Iniciando cálculos...")
            #cria os eixos
            x_vals=np.linspace(self.p1[2], self.p1[3], self.res)
            y_vals=np.linspace(self.p2[2], self.p2[3], self.res)
            X, Y=np.meshgrid(x_vals, y_vals)
            Z=np.zeros_like(X)
            total=self.res * self.res
            count=0
            
            idx1, key1 = self.p1[0], self.p1[1]
            idx2, key2 = self.p2[0], self.p2[1]

            #loop de Varredura
            for i in range(self.res):
                for j in range(self.res):
                    val_x = X[i, j]
                    val_y = Y[i, j]
                    #atualiza os parâmetros na lista de camadas
                    self.layer_list[idx1]['params'][key1] = val_x
                    self.layer_list[idx2]['params'][key2] = val_y
                    try:
                        #roda a simulação
                        T_sim = transfer_matrix_multilayer(self.lam, self.layer_list, self.nk_sub[0], self.nk_sub[1])
                        
                        #verifica NaNs
                        if not np.all(np.isfinite(T_sim)):
                            Z[i, j]=0 #falha na física
                        else:
                            mse=np.mean((T_sim - self.target_T)**2)
                            Z[i, j]=np.log10(mse + 1e-15)
                    except Exception:
                        Z[i, j]=0
                    
                    count+=1
                    if count%50 == 0:
                        self.progress.emit(int(count/total * 100))
            print("THREAD: Cálculo finalizado.")
            self.finished.emit((X, Y, Z))
        except Exception as e:
            print(f"THREAD ERRO: {e}")
            traceback.print_exc()
            self.error.emit(str(e))

class MappingDialog(QDialog):
    """Janela do mapa antigo: escolha dos parametros, faixas e grafico."""
    def __init__(self, parent=None, layers=None, data_film=None, nk_sub=None):
        """Recebe as camadas atuais, o espectro do filme e o substrato."""
        super().__init__(parent)
        self.setWindowTitle("Mapeamento de Erro (Landscape)")
        self.resize(950, 700)
        self.layers=layers if layers else []
        self.data_film=data_film
        self.nk_sub=nk_sub
        self.init_ui()
        
    def init_ui(self):
        """Monta os combos de parametros, as faixas, o botao e o grafico."""
        layout = QHBoxLayout(self)
        #ui do painel lateral
        panel = QWidget()
        panel.setFixedWidth(320)
        l_panel = QVBoxLayout(panel)
        gb_axis = QGroupBox("Configuração dos Eixos")
        l_axis = QVBoxLayout()
        #eixo x
        l_axis.addWidget(QLabel("Variável Eixo X:"))
        self.combo_x = QComboBox()
        self.populate_combo(self.combo_x)
        l_axis.addWidget(self.combo_x)

        h_x = QHBoxLayout()
        self.spin_x_min = QDoubleSpinBox(); self.spin_x_min.setRange(-1000, 10000); self.spin_x_min.setValue(0)
        self.spin_x_max = QDoubleSpinBox(); self.spin_x_max.setRange(-1000, 10000); self.spin_x_max.setValue(1000)
        h_x.addWidget(QLabel("Min:")); h_x.addWidget(self.spin_x_min)
        h_x.addWidget(QLabel("Max:")); h_x.addWidget(self.spin_x_max)
        l_axis.addLayout(h_x)
        l_axis.addWidget(QLabel("----------------"))
        
        #eixo y
        l_axis.addWidget(QLabel("Variável Eixo Y:"))
        self.combo_y = QComboBox()
        self.populate_combo(self.combo_y)
        if self.combo_y.count() > 1: self.combo_y.setCurrentIndex(1)
        l_axis.addWidget(self.combo_y)
        h_y = QHBoxLayout()
        self.spin_y_min = QDoubleSpinBox(); self.spin_y_min.setRange(-1000, 10000); self.spin_y_min.setValue(1.0)
        self.spin_y_max = QDoubleSpinBox(); self.spin_y_max.setRange(-1000, 10000); self.spin_y_max.setValue(3.0)
        h_y.addWidget(QLabel("Min:")); h_y.addWidget(self.spin_y_min)
        h_y.addWidget(QLabel("Max:")); h_y.addWidget(self.spin_y_max)
        l_axis.addLayout(h_y)
        gb_axis.setLayout(l_axis)
        
        self.btn_run = QPushButton("Gerar Mapa")
        self.btn_run.setStyleSheet("background-color: #E0F7FA; font-weight: bold; padding: 10px;")
        self.btn_run.clicked.connect(self.start_mapping)
        self.lbl_status = QLabel("Aguardando...")
        self.progress = QProgressBar()
        
        l_panel.addWidget(gb_axis)
        l_panel.addWidget(self.btn_run)
        l_panel.addWidget(self.lbl_status)
        l_panel.addWidget(self.progress)
        l_panel.addStretch()
        
        #gráfico em si
        self.fig = Figure()
        self.canvas=FigureCanvas(self.fig)
        self.toolbar=NavigationToolbar(self.canvas, self)
        plot_layout=QVBoxLayout()
        plot_layout.addWidget(self.toolbar)
        plot_layout.addWidget(self.canvas)
        layout.addWidget(panel)
        layout.addLayout(plot_layout)

    def populate_combo(self, combo):
        """Lista no combo todos os parametros de todas as camadas."""
        combo.clear()
        if not self.layers: return
        for i, layer in enumerate(self.layers):
            name = layer.get('ui_name', f'Camada {i+1}')
            if 'params' in layer:
                for key in layer['params'].keys():
                    combo.addItem(f"L{i+1} ({name}) - {key}", (i, key))

    def start_mapping(self):
        """Le as escolhas, copia as camadas e dispara o MappingWorker."""
        print("DEBUG: Botão clicado.") 
        
        #essa parte serve para prevenir crashs
        try:
            # Verifica explicitamente se é None, não usa 'not' em array numpy(evita o crash)
            if self.data_film is None or len(self.layers)==0:
                QMessageBox.warning(self, "Erro", "Dados insuficientes ou nenhuma camada adicionada.")
                return
            data_x = self.combo_x.currentData()
            data_y = self.combo_y.currentData()
            if data_x is None or data_y is None:
                QMessageBox.warning(self, "Erro", "Selecione variáveis válidas para X e Y.")
                return

            idx_x, key_x = data_x
            idx_y, key_y = data_y
            self.btn_run.setEnabled(False)
            self.lbl_status.setText("Calculando...")
            self.progress.setValue(0)
            print("DEBUG: Copiando camadas...")
            
            #faz cópia
            layers_copy = []
            for l in self.layers:
                new_l = {}
                new_l['model'] = str(l['model'])
                new_l['params'] = l['params'].copy() 
                layers_copy.append(new_l)
            p1 = (idx_x, key_x, self.spin_x_min.value(), self.spin_x_max.value())
            p2 = (idx_y, key_y, self.spin_y_min.value(), self.spin_y_max.value())
            print("DEBUG: Iniciando Worker...")
            
            self.worker=MappingWorker(
                layers_copy, self.nk_sub, self.data_film[:,0], self.data_film[:,1]/100.0,
                p1, p2, resolution=50 
            )
            self.worker.progress.connect(self.progress.setValue)
            self.worker.finished.connect(self.plot_result)
            self.worker.error.connect(self.on_worker_error)
            self.worker.start()
            
        except Exception as e:
            print(f"CRASH EVITADO:{e}")
            traceback.print_exc()
            QMessageBox.critical(self, "Erro Interno", f"Ocorreu um erro ao preparar o mapa:\n{e}")
            self.btn_run.setEnabled(True)

    def on_worker_error(self, msg):
        """Reabilita o botao e mostra o erro."""
        print(f"DEBUG: Erro no Worker: {msg}")
        QMessageBox.critical(self, "Erro", f"Erro no cálculo:\n{msg}")
        self.btn_run.setEnabled(True)
        self.lbl_status.setText("Erro.")

    def plot_result(self, data):
        """Desenha o mapa de contorno de log10(MSE)."""
        print("DEBUG: Plotando...")
        try:
            X,Y,Z= data
            self.btn_run.setEnabled(True)
            self.lbl_status.setText("Concluído.")
            self.progress.setValue(100)
            
            self.fig.clear()
            ax=self.fig.add_subplot(111)
            
            cp= ax.contourf(X, Y, Z, levels=40, cmap='Spectral_r')
            cbar = self.fig.colorbar(cp)
            cbar.set_label('Log(Erro)')
            
            ax.set_xlabel(self.combo_x.currentText())
            ax.set_ylabel(self.combo_y.currentText())
            ax.set_title("Mapeamento de Soluções")
            
            min_idx = np.unravel_index(np.argmin(Z, axis=None), Z.shape)
            ax.plot(X[min_idx], Y[min_idx], 'w*', markersize=15, markeredgecolor='k')
            
            self.canvas.draw()
            print("DEBUG: Sucesso.")
        except Exception as e:
             print(f"DEBUG ERRO PLOT: {e}")
             QMessageBox.warning(self, "Erro", f"Erro no plot: {e}")