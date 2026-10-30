"""
mapa_erro.py — Mapa de erro (landscape) util de verdade, para a interface nova.

Melhorias sobre o mapa antigo:
  - usa a MESMA fisica do ajuste (matriz corrigida + Urbach, via core.motor_ajuste),
    entao o mapa corresponde ao que o motor ve;
  - faixas dos eixos definidas AUTOMATICAMENTE em torno do valor ajustado
    (editaveis), em vez de valores arbitrarios;
  - marca o PONTO AJUSTADO (estrela) e o MINIMO do grid (x), para ver se o ajuste
    caiu no minimo ou num minimo local;
  - metrica de erro selecionavel: RMS total ou por regiao (borda/visivel/NIR);
  - CORTES 1D pelo ponto ajustado (mostra a sensibilidade/incerteza de cada
    parametro; vale estreito = bem determinado, vale largo/chato = mal determinado;
    vale diagonal no 2D = parametros correlacionados/degenerados);
  - exportar figura (PNG) e dados do grid (CSV).

Recebe do chamador: lam, T_film[0-1], n_sub, k_sub, params (dict do ajuste) e delta_d.

Serve para QUALQUER ajuste: monocamada (qualquer modelo: Tauc-Lorentz, Cauchy,
Wemple...) e empilhamento (multicamada). Para o empilhamento o chamador passa
'simulador' (funcao que calcula T a partir do dict de parametros) e 'rotulos'
(nome legivel de cada parametro: espessura da camada 1, escala de n, Egap...).
Antes o mapa so aceitava Tauc-Lorentz de monocamada e recusava o resto com a
mensagem "rode o ajuste automatico primeiro", mesmo com um ajuste ja feito.
"""

import numpy as np

from PyQt5.QtCore import QThread, pyqtSignal
from PyQt5.QtWidgets import (
    QDialog, QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel,
    QComboBox, QDoubleSpinBox, QSpinBox, QPushButton, QGroupBox,
    QProgressBar, QMessageBox, QFileDialog,
)
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.backends.backend_qt5agg import NavigationToolbar2QT as NavigationToolbar
from matplotlib.figure import Figure

from core.motor_ajuste import _T as calcular_T, erro_por_regiao

# Parametros mapeaveis e um rotulo amigavel
PARAMS = [
    ('espessura', 'Espessura (nm)'),
    ('permissiv_fundo', 'permissiv_fundo (~n^2)'),
    ('Egap', 'Egap (eV)'),
    ('A', 'A (oscilador)'),
    ('E0_pico', 'E0_pico (eV)'),
    ('C_alarg', 'C_alarg'),
    ('gama_colis', 'gama_colis'),
    ('k_urbach', 'k_urbach'),
    ('E_urbach', 'E_urbach (eV)'),
]
METRICAS = [('total', 'RMS total'), ('borda', 'RMS borda (350-460)'),
            ('visivel', 'RMS visivel (460-750)'), ('NIR', 'RMS NIR (750-1100)')]


def parametros_mapeaveis(params, rotulos=None):
    """Lista (chave, rotulo) dos parametros numericos do ajuste, na ordem de
    PARAMS quando conhecidos; chaves internas ('_modelo') ficam de fora."""
    rotulos = rotulos or {}
    conhecidos = dict(PARAMS)
    chaves = [k for k, v in params.items()
              if not str(k).startswith('_') and not isinstance(v, bool)
              and isinstance(v, (int, float, np.floating))
              and np.isfinite(float(v))]
    ordem = [k for k, _ in PARAMS if k in chaves] + [k for k in chaves if k not in conhecidos]
    return [(k, rotulos.get(k) or conhecidos.get(k) or k) for k in ordem]


def faixa_auto(chave, valor):
    """Faixa (min, max) razoavel em torno do valor ajustado."""
    v = float(valor)
    if chave == 'Egap' or chave.startswith('Egap_'):
        return max(0.5, v - 0.5), v + 0.5
    if chave == 'E_urbach':
        return 0.03, max(0.6, v * 1.8)
    if chave == 'k_urbach':
        return 0.0, max(0.15, v * 2.0)
    if chave.startswith('n_scale'):     # escala do indice da camada (empilhamento)
        return v - 0.08, v + 0.08
    if chave == 'rugosidade':           # nao-uniformidade fracionaria (empilhamento)
        return 0.0, max(0.08, v * 2.0)
    if chave == 'grad_n':
        return v - 0.3, v + 0.3
    if v == 0:
        return -1.0, 1.0
    # vale para valores negativos tambem (ex.: B e C do Cauchy)
    return v - 0.5 * abs(v), v + 0.5 * abs(v)


class MapaErroWorker(QThread):
    """Thread que calcula o mapa de erro 2D e os dois cortes 1D.

    Sinais: progresso (0-100 %), pronto ((X, Y, Z, corte_x, corte_y)) e erro (texto).
    """
    progresso = pyqtSignal(int)
    pronto = pyqtSignal(object)   # (X, Y, Z, corte_x, corte_y)
    erro = pyqtSignal(str)

    def __init__(self, lam, Texp, nsub, ksub, params, delta_d,
                 px, py, xr, yr, res, metrica, simulador=None):
        """px/py: nomes dos parametros dos eixos; xr/yr: faixas (min, max);
        res: pontos por eixo; metrica: 'total', 'borda', 'visivel' ou 'NIR'.
        simulador: funcao T(lam, n_sub, k_sub, params) do empilhamento; se None,
        usa a fisica da monocamada (core.motor_ajuste._T com delta_d).
        """
        super().__init__()
        self.simulador = simulador
        self.lam, self.Texp = lam, Texp
        self.nsub, self.ksub = nsub, ksub
        self.params, self.delta_d = params, delta_d
        self.px, self.py = px, py
        self.xr, self.yr = xr, yr
        self.res, self.metrica = res, metrica

    def _rms(self, ld, td, nds, kds, p):
        """RMS (%T) da metrica escolhida para um conjunto de parametros p."""
        if self.simulador is not None:
            T = self.simulador(ld, nds, kds, p)
        else:
            T = calcular_T(ld, p, nds, kds, self.delta_d, 7)
        if not np.all(np.isfinite(T)):
            return np.nan
        return erro_por_regiao(ld, T, td)[self.metrica]

    def run(self):
        """Varre o grid res x res (grade espectral reduzida a ~150 pontos), depois
        calcula os cortes 1D pelo ponto ajustado e emite pronto.
        """
        try:
            step = max(1, len(self.lam) // 150)
            ld = self.lam[::step]; td = self.Texp[::step]
            nds = self.nsub[::step]; kds = self.ksub[::step]

            xs = np.linspace(self.xr[0], self.xr[1], self.res)
            ys = np.linspace(self.yr[0], self.yr[1], self.res)
            X, Y = np.meshgrid(xs, ys)
            Z = np.full_like(X, np.nan)
            total = self.res
            for i, yv in enumerate(ys):
                for j, xv in enumerate(xs):
                    p = dict(self.params)
                    p[self.px] = xv
                    p[self.py] = yv
                    Z[i, j] = self._rms(ld, td, nds, kds, p)
                self.progresso.emit(int((i + 1) / total * 100))

            # cortes 1D passando pelo valor AJUSTADO do outro eixo
            vx0 = float(self.params[self.px]); vy0 = float(self.params[self.py])
            corte_x = np.array([self._rms(ld, td, nds, kds, dict(self.params, **{self.px: xv, self.py: vy0})) for xv in xs])
            corte_y = np.array([self._rms(ld, td, nds, kds, dict(self.params, **{self.py: yv, self.px: vx0})) for yv in ys])
            self.pronto.emit((X, Y, Z, (xs, corte_x), (ys, corte_y)))
        except Exception as e:
            import traceback
            self.erro.emit(f"{e}\n{traceback.format_exc()}")


class MapaErroDialog(QDialog):
    """Janela do Mapa de Erro: escolha dos eixos, faixas, metrica, grafico e exportacao."""
    def __init__(self, parent, lam, Texp, nsub, ksub, params, delta_d=0.0,
                 simulador=None, rotulos=None, titulo=None):
        """Recebe os dados e o resultado do ajuste (params + delta_d) que serao mapeados.
        Para empilhamento: simulador (T a partir dos parametros), rotulos (nome
        legivel de cada parametro) e titulo da janela."""
        super().__init__(parent)
        self.setWindowTitle(titulo or 'Mapa de Erro')
        self.resize(1050, 720)
        self.lam, self.Texp = np.asarray(lam, float), np.asarray(Texp, float)
        self.nsub, self.ksub = np.asarray(nsub, float), np.asarray(ksub, float)
        self.params = dict(params)
        self.delta_d = delta_d
        self.simulador = simulador
        self.lista_params = parametros_mapeaveis(self.params, rotulos)
        self.rotulo = dict(self.lista_params)
        if len(self.lista_params) < 2:
            raise ValueError('O ajuste tem menos de dois parametros para mapear.')
        self.dados = None       # (X, Y, Z, corte_x, corte_y)
        self.worker = None
        self._montar()

    def _combo_param(self, preferidos, evitar=None):
        """Combo com os parametros do ajuste; comeca no primeiro de 'preferidos'
        que existir (senao no primeiro parametro diferente de 'evitar')."""
        c = QComboBox()
        for k, lbl in self.lista_params:
            c.addItem(lbl, k)
        chaves = [k for k, _ in self.lista_params]
        alvo = next((k for k in preferidos if k in chaves and k != evitar), None)
        if alvo is None:
            alvo = next(k for k in chaves if k != evitar)
        c.setCurrentIndex(chaves.index(alvo))
        return c

    def _montar(self):
        """Monta o painel de controles (eixos, calculo, exportar) e a area do grafico."""
        lay = QHBoxLayout(self)
        painel = QWidget(); painel.setFixedWidth(300)
        v = QVBoxLayout(painel)

        gb = QGroupBox('Eixos e faixa')
        g = QGridLayout(gb)
        g.addWidget(QLabel('Eixo X:'), 0, 0)
        self.cx = self._combo_param(['espessura', 'd1'])
        g.addWidget(self.cx, 0, 1, 1, 2)
        self.xmin = QDoubleSpinBox(); self.xmax = QDoubleSpinBox()
        for s in (self.xmin, self.xmax):
            s.setRange(-1e6, 1e6); s.setDecimals(3)
        g.addWidget(QLabel('min/max:'), 1, 0)
        g.addWidget(self.xmin, 1, 1); g.addWidget(self.xmax, 1, 2)

        g.addWidget(QLabel('Eixo Y:'), 2, 0)
        self.cy = self._combo_param(['Egap', 'd2', 'permissiv_fundo', 'A'],
                                    evitar=self.cx.currentData())
        g.addWidget(self.cy, 2, 1, 1, 2)
        self.ymin = QDoubleSpinBox(); self.ymax = QDoubleSpinBox()
        for s in (self.ymin, self.ymax):
            s.setRange(-1e6, 1e6); s.setDecimals(3)
        g.addWidget(QLabel('min/max:'), 3, 0)
        g.addWidget(self.ymin, 3, 1); g.addWidget(self.ymax, 3, 2)

        self.btn_auto = QPushButton('Faixas automaticas')
        self.btn_auto.clicked.connect(self._auto_faixas)
        g.addWidget(self.btn_auto, 4, 0, 1, 3)
        # trocar o parametro de um eixo recalcula a faixa daquele eixo
        self.cx.currentIndexChanged.connect(lambda _: self._auto_faixas('x'))
        self.cy.currentIndexChanged.connect(lambda _: self._auto_faixas('y'))
        v.addWidget(gb)

        gb2 = QGroupBox('Calculo')
        g2 = QGridLayout(gb2)
        g2.addWidget(QLabel('Metrica:'), 0, 0)
        self.combo_met = QComboBox()
        for k, lbl in METRICAS:
            self.combo_met.addItem(lbl, k)
        g2.addWidget(self.combo_met, 0, 1)
        g2.addWidget(QLabel('Resolucao:'), 1, 0)
        self.spin_res = QSpinBox(); self.spin_res.setRange(20, 120); self.spin_res.setValue(60)
        g2.addWidget(self.spin_res, 1, 1)
        self.btn_run = QPushButton('Gerar mapa')
        self.btn_run.setStyleSheet('font-weight:bold; padding:6px;')
        self.btn_run.clicked.connect(self.gerar)
        g2.addWidget(self.btn_run, 2, 0, 1, 2)
        self.prog = QProgressBar()
        g2.addWidget(self.prog, 3, 0, 1, 2)
        v.addWidget(gb2)

        self.lbl_info = QLabel('Rode o ajuste, escolha dois parametros e gere o mapa.')
        self.lbl_info.setWordWrap(True)
        self.lbl_info.setStyleSheet('color:#444; font-size:8pt;')
        v.addWidget(self.lbl_info)

        gb3 = QGroupBox('Exportar')
        g3 = QVBoxLayout(gb3)
        b1 = QPushButton('Exportar figura (.png)'); b1.clicked.connect(self.export_png)
        b2 = QPushButton('Exportar grid (.csv)'); b2.clicked.connect(self.export_csv)
        g3.addWidget(b1); g3.addWidget(b2)
        v.addWidget(gb3)
        v.addStretch()
        lay.addWidget(painel)

        # area de grafico
        right = QWidget(); rv = QVBoxLayout(right)
        self.fig = Figure()
        self.canvas = FigureCanvas(self.fig)
        self.toolbar = NavigationToolbar(self.canvas, self)
        rv.addWidget(self.toolbar)
        rv.addWidget(self.canvas, 1)
        lay.addWidget(right, 1)

        self._auto_faixas()

    def _auto_faixas(self, eixo='xy'):
        """Preenche as faixas dos eixos em torno dos valores ajustados (faixa_auto)."""
        if 'x' in eixo:
            px = self.cx.currentData()
            xlo, xhi = faixa_auto(px, self.params[px])
            self.xmin.setValue(xlo); self.xmax.setValue(xhi)
        if 'y' in eixo:
            py = self.cy.currentData()
            ylo, yhi = faixa_auto(py, self.params[py])
            self.ymin.setValue(ylo); self.ymax.setValue(yhi)

    def gerar(self):
        """Valida os eixos e dispara o MapaErroWorker."""
        px = self.cx.currentData(); py = self.cy.currentData()
        if px == py:
            QMessageBox.information(self, 'Info', 'Escolha dois parametros diferentes.')
            return
        self.btn_run.setEnabled(False); self.prog.setValue(0)
        self.lbl_info.setText('Calculando...')
        self.worker = MapaErroWorker(
            self.lam, self.Texp, self.nsub, self.ksub, self.params, self.delta_d,
            px, py, (self.xmin.value(), self.xmax.value()),
            (self.ymin.value(), self.ymax.value()),
            self.spin_res.value(), self.combo_met.currentData(), self.simulador)
        self.worker.progresso.connect(self.prog.setValue)
        self.worker.pronto.connect(self._plotar)
        self.worker.erro.connect(self._erro)
        self.worker.start()

    def _erro(self, msg):
        """Reabilita o botao e mostra o erro do worker."""
        self.btn_run.setEnabled(True)
        QMessageBox.critical(self, 'Erro', msg)

    def _plotar(self, dados):
        """Desenha o mapa 2D (com minimo do grid e ponto ajustado), os cortes 1D
        nas laterais e um texto que ajuda a interpretar o resultado.
        """
        X, Y, Z, (xs, cx), (ys, cy) = dados
        if not np.isfinite(Z).any():
            self.btn_run.setEnabled(True)
            self.lbl_info.setText('Nenhum ponto da faixa escolhida pode ser calculado. '
                                  'Use "Faixas automaticas" ou estreite a faixa.')
            return
        self.dados = dados
        px = self.cx.currentData(); py = self.cy.currentData()
        lblx = self.rotulo[px]; lbly = self.rotulo[py]
        vx0 = float(self.params[px]); vy0 = float(self.params[py])

        self.fig.clear()
        gs = self.fig.add_gridspec(2, 2, width_ratios=[3, 1], height_ratios=[3, 1],
                                   wspace=0.05, hspace=0.05)
        ax = self.fig.add_subplot(gs[0, 0])
        axcx = self.fig.add_subplot(gs[1, 0], sharex=ax)   # corte ao longo de X
        axcy = self.fig.add_subplot(gs[0, 1], sharey=ax)   # corte ao longo de Y

        Zsafe = np.where(np.isfinite(Z), Z, np.nanmax(Z))
        cf = ax.contourf(X, Y, Zsafe, levels=30, cmap='viridis_r')
        ax.contour(X, Y, Zsafe, levels=12, colors='k', linewidths=0.3, alpha=0.4)
        # minimo do grid
        i, j = np.unravel_index(np.nanargmin(Zsafe), Zsafe.shape)
        ax.plot(X[i, j], Y[i, j], 'kx', ms=11, mew=2, label='minimo do grid')
        # ponto ajustado
        ax.plot(vx0, vy0, marker='*', color='white', ms=16, mec='k', mew=1.2, label='ajuste atual')
        ax.legend(loc='upper right', fontsize=7)
        ax.set_ylabel(lbly)
        ax.tick_params(labelbottom=False)
        cbar = self.fig.colorbar(cf, ax=axcy, fraction=0.15, pad=0.05)
        cbar.set_label(f'{self.combo_met.currentText()} (%T)')

        # cortes 1D
        axcx.plot(xs, cx, 'b-'); axcx.axvline(vx0, color='k', ls='--', lw=0.8)
        axcx.set_xlabel(lblx); axcx.set_ylabel('RMS'); axcx.grid(alpha=.3)
        axcy.plot(cy, ys, 'b-'); axcy.axhline(vy0, color='k', ls='--', lw=0.8)
        axcy.set_xlabel('RMS'); axcy.grid(alpha=.3); axcy.tick_params(labelleft=False)

        self.canvas.draw()
        self.btn_run.setEnabled(True)
        self.lbl_info.setText(
            f'Ajuste: {px}={vx0:.4g}, {py}={vy0:.4g}.\n'
            f'Minimo do grid: {X[i,j]:.3g}, {Y[i,j]:.3g} (RMS={Zsafe[i,j]:.2f}%).\n'
            f'Se a estrela nao esta no minimo, o ajuste pode estar num minimo local. '
            f'Vale diagonal = parametros correlacionados; vale largo = mal determinado.')

    def export_png(self):
        """Salva a figura atual em PNG (150 dpi)."""
        if self.dados is None:
            return
        path, _ = QFileDialog.getSaveFileName(self, 'Salvar figura', 'mapa_erro.png', 'PNG (*.png)')
        if path:
            try:
                self.fig.savefig(path, dpi=150, bbox_inches='tight')
            except Exception as e:
                QMessageBox.critical(self, 'Erro', f'Nao foi possivel salvar o arquivo (ele esta aberto em outro programa, como o Excel, ou a pasta nao permite gravar?):\n{e}')

    def export_csv(self):
        """Salva o grid como tabela de tres colunas: X, Y, RMS."""
        if self.dados is None:
            return
        path, _ = QFileDialog.getSaveFileName(self, 'Salvar grid', 'mapa_erro.csv', 'CSV (*.csv)')
        if not path:
            return
        X, Y, Z, _, _ = self.dados
        dados = np.column_stack([X.ravel(), Y.ravel(), Z.ravel()])
        cab = f'{self.cx.currentData()},{self.cy.currentData()},RMS_{self.combo_met.currentData()}'
        try:
            np.savetxt(path, dados, delimiter=',', header=cab, comments='')
        except Exception as e:
            QMessageBox.critical(self, 'Erro', f'Nao foi possivel salvar o arquivo (ele esta aberto em outro programa, como o Excel, ou a pasta nao permite gravar?):\n{e}')
