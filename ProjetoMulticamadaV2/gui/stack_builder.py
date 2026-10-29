"""
stack_builder.py — Montador de empilhamento (multicamada) para a GUI nova.

O pesquisador monta a estrutura conhecida da amostra:
  - escolhe cada camada por MATERIAL (da biblioteca editavel) e uma espessura;
  - a lista representa o stack do TOPO (ar) para o SUBSTRATO;
  - arrasta os itens para reordenar conforme fabricou;
  - ajusta: o software conhece material, numero e ordem, e ajusta as espessuras
    (na faixa de cada material) + um pequeno fator de indice por camada.
Avaliacao de erro por regiao. Exporta dados e figura.
"""

import os
import numpy as np

from PyQt5.QtCore import Qt, QThread
from PyQt5.QtWidgets import (
    QDialog, QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel,
    QComboBox, QDoubleSpinBox, QPushButton, QListWidget, QListWidgetItem,
    QAbstractItemView, QCheckBox, QProgressBar, QGroupBox, QMessageBox,
    QFileDialog,
)
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.backends.backend_qt5agg import NavigationToolbar2QT as NavigationToolbar
from matplotlib.figure import Figure

from core.motor_multicamada import carregar_biblioteca, MulticamadaWorker


class MontadorStack(QDialog):
    """Dialogo do montador de empilhamento (ainda acessivel em 'Outras ferramentas')."""
    def __init__(self, parent, lam, T_film, n_sub, k_sub):
        """Recebe o espectro do filme e o substrato (n, k) ja na mesma grade de lambda."""
        super().__init__(parent)
        self.setWindowTitle('Montar empilhamento (multicamada)')
        self.resize(1080, 700)
        self.lam = np.asarray(lam, float)
        self.T_film = np.asarray(T_film, float)
        self.n_sub = np.asarray(n_sub, float)
        self.k_sub = np.asarray(k_sub, float)
        self.resultado = None
        self.thread = None
        try:
            self.biblioteca = carregar_biblioteca()
        except Exception as e:
            self.biblioteca = []
            QMessageBox.warning(self, 'Biblioteca',
                                f'Nao consegui ler a biblioteca de materiais:\n{e}')
        self._montar()

    def _montar(self):
        """Monta a lista de camadas (reordenavel por arrastar), os controles e o grafico."""
        lay = QHBoxLayout(self)
        painel = QWidget(); painel.setFixedWidth(360)
        v = QVBoxLayout(painel)

        # adicionar camada
        gb = QGroupBox('Adicionar camada')
        g = QGridLayout(gb)
        g.addWidget(QLabel('Material:'), 0, 0)
        self.combo_mat = QComboBox()
        for m in self.biblioteca:
            self.combo_mat.addItem(m['nome'], m)
        g.addWidget(self.combo_mat, 0, 1)
        self.btn_add = QPushButton('Adicionar')
        self.btn_add.clicked.connect(self.adicionar)
        g.addWidget(self.btn_add, 0, 2)
        nota = QLabel('Nao precisa informar a espessura: o ajuste a determina '
                      '(dentro da faixa do material definida na biblioteca).')
        nota.setWordWrap(True); nota.setStyleSheet('color:#666; font-size:8pt;')
        g.addWidget(nota, 1, 0, 1, 3)
        v.addWidget(gb)

        # lista (stack)
        gb2 = QGroupBox('Empilhamento (arraste para reordenar)')
        g2 = QVBoxLayout(gb2)
        g2.addWidget(QLabel('Topo (lado do ar) em cima; substrato embaixo.'))
        self.lista = QListWidget()
        self.lista.setDragDropMode(QAbstractItemView.InternalMove)
        g2.addWidget(self.lista)
        h = QHBoxLayout()
        btn_rem = QPushButton('Remover selecionada'); btn_rem.clicked.connect(self.remover)
        btn_clr = QPushButton('Limpar'); btn_clr.clicked.connect(self.lista.clear)
        h.addWidget(btn_rem); h.addWidget(btn_clr)
        g2.addLayout(h)
        v.addWidget(gb2, 1)

        # ajuste
        gb3 = QGroupBox('Ajuste')
        g3 = QVBoxLayout(gb3)
        self.chk_indice = QCheckBox('Ajustar indice fino (+-12%)')
        self.chk_indice.setChecked(True)
        g3.addWidget(self.chk_indice)
        self.btn_fit = QPushButton('Ajustar empilhamento')
        self.btn_fit.setStyleSheet('font-weight:bold; padding:6px;')
        self.btn_fit.clicked.connect(self.ajustar)
        g3.addWidget(self.btn_fit)
        self.prog = QProgressBar()
        g3.addWidget(self.prog)
        self.lbl_res = QLabel('Monte o stack e ajuste.')
        self.lbl_res.setWordWrap(True)
        g3.addWidget(self.lbl_res)
        v.addWidget(gb3)

        gb4 = QGroupBox('Exportar')
        g4 = QVBoxLayout(gb4)
        b1 = QPushButton('Exportar dados (.csv)'); b1.clicked.connect(self.export_csv)
        b2 = QPushButton('Exportar figura (.png)'); b2.clicked.connect(self.export_png)
        g4.addWidget(b1); g4.addWidget(b2)
        v.addWidget(gb4)

        lay.addWidget(painel)

        right = QWidget(); rv = QVBoxLayout(right)
        self.fig = Figure(); self.canvas = FigureCanvas(self.fig)
        self.toolbar = NavigationToolbar(self.canvas, self)
        rv.addWidget(self.toolbar); rv.addWidget(self.canvas, 1)
        lay.addWidget(right, 1)

        self._desenhar()

    def adicionar(self):
        """Adiciona ao fim da lista o material escolhido no combo."""
        m = self.combo_mat.currentData()
        if not m:
            return
        faixa = m.get('faixa_nm')
        rot = m['nome'] + (f"  (faixa {faixa[0]:.0f}-{faixa[1]:.0f} nm)" if faixa else '')
        it = QListWidgetItem(rot)
        it.setData(Qt.UserRole, {'material': m, 'faixa': faixa})
        self.lista.addItem(it)

    def remover(self):
        """Remove da lista as camadas selecionadas."""
        for it in self.lista.selectedItems():
            self.lista.takeItem(self.lista.row(it))

    def _camadas(self):
        """Camadas na ordem atual da lista (topo -> substrato)."""
        cam = []
        for i in range(self.lista.count()):
            cam.append(self.lista.item(i).data(Qt.UserRole))
        return cam

    def ajustar(self):
        """Roda o MulticamadaWorker numa QThread com as camadas da lista."""
        cam = self._camadas()
        if not cam:
            QMessageBox.information(self, 'Info', 'Adicione pelo menos uma camada.')
            return
        if self.thread is not None and self.thread.isRunning():
            return
        self.btn_fit.setEnabled(False); self.prog.setValue(0)
        self.lbl_res.setText('Ajustando...')
        self.thread = QThread()
        self.worker = MulticamadaWorker(self.lam, self.T_film, self.n_sub, self.k_sub,
                                        cam, self.chk_indice.isChecked())
        self.worker.moveToThread(self.thread)
        self.worker.log.connect(lambda s: self.lbl_res.setText(s))
        self.worker.terminado.connect(self._ok)
        self.worker.erro.connect(self._erro)
        self.thread.started.connect(self.worker.run)
        self.thread.start()

    def _ok(self, r):
        """Recebe o resultado, mostra espessuras e RMS por regiao e redesenha."""
        self.resultado = r
        self.prog.setValue(100)
        e = r['erros']
        linhas = ' | '.join(f"{m}={d:.0f}nm" for m, d in zip(r['materiais'], r['espessuras']))
        self.lbl_res.setText(
            f"{linhas}\nRMS: borda={e['borda']:.1f}  vis={e['visivel']:.1f}  "
            f"NIR={e['NIR']:.1f}  total={e['total']:.1f} %T")
        self._finalizar()
        self._desenhar()

    def _erro(self, msg):
        """Encerra a thread e mostra o erro."""
        self._finalizar()
        QMessageBox.critical(self, 'Erro', msg)

    def _finalizar(self):
        """Encerra a thread do ajuste e reabilita o botao."""
        if self.thread is not None:
            self.thread.quit(); self.thread.wait()
        self.btn_fit.setEnabled(True)

    def _desenhar(self):
        """Plota o espectro experimental e, se houver, o ajuste."""
        self.fig.clear()
        ax = self.fig.add_subplot(111)
        ax.plot(self.lam, self.T_film * 100, 'k.', ms=2, label='Experimental')
        if self.resultado is not None:
            ax.plot(self.lam, self.resultado['T_fit'] * 100, 'r-', lw=1.3, label='Ajuste')
        ax.set_xlabel('Comprimento de onda (nm)')
        ax.set_ylabel('Transmitancia (%)')
        ax.grid(True, linestyle='--', alpha=0.4)
        ax.legend(fontsize=8)
        self.fig.tight_layout()
        self.canvas.draw()

    def export_csv(self):
        """Salva lambda, T experimental e T ajustada (%) em CSV."""
        if self.resultado is None:
            return
        path, _ = QFileDialog.getSaveFileName(self, 'Salvar dados', 'stack_ajuste.csv', 'CSV (*.csv)')
        if not path:
            return
        r = self.resultado
        dados = np.column_stack([self.lam, self.T_film * 100, r['T_fit'] * 100])
        np.savetxt(path, dados, delimiter=',',
                   header='lambda_nm,T_exp_%,T_ajuste_%', comments='')

    def export_png(self):
        """Salva a figura em PNG (150 dpi)."""
        path, _ = QFileDialog.getSaveFileName(self, 'Salvar figura', 'stack_ajuste.png', 'PNG (*.png)')
        if path:
            self.fig.savefig(path, dpi=150, bbox_inches='tight')
