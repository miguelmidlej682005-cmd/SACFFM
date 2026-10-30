"""cadastro_camada.py - Cadastro de uma monocamada medida na biblioteca.

O usuario da um nome, carrega o espectro de transmitancia de uma monocamada
do material (e o do substrato nu) e clica Ajustar. O programa faz o mesmo
ajuste automatico da amostra desconhecida (testa os modelos e escolhe o de
menor erro) e mostra o resultado. Salvar grava o modelo ajustado em
biblioteca_usuario.json (core/biblioteca.py); dali em diante a camada aparece
no seletor do empilhamento, no grupo das monocamadas medidas.
"""
import os

import numpy as np
from PyQt5.QtCore import QThread, QTimer, QElapsedTimer
from PyQt5.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QGridLayout, QGroupBox, QLabel, QLineEdit,
    QPushButton, QFileDialog, QMessageBox, QDoubleSpinBox, QProgressBar,
)
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure

from core import biblioteca as bib
from core.idioma import tr
from core.leitura import carregar_csv
from core.motor_ajuste import MotorWorker
from core.substrato import substrato_do_medido
from gui.espectro_qt import ler_espectro

RMS_RUIM = 1.5      # %T: acima disso o ajuste e ruim para virar referencia


class CadastroCamadaDialog(QDialog):
    """Janela de cadastro: nome, espectros, ajuste e salvar na biblioteca.
    Depois de exec_(), 'material_salvo' tem o material gravado (ou None)."""

    def __init__(self, parent=None, log=lambda s: None):
        """Monta a janela. log: funcao que escreve no registro da janela principal."""
        super().__init__(parent)
        self.setWindowTitle('Cadastrar nova camada')
        self.resize(660, 820)
        self._log = log
        self.data_film = None
        self.data_sub = None
        self.nome_film = ''
        self.nome_sub = ''
        self.resultado = None
        self.material_salvo = None
        self.thread = None
        self.worker = None
        self._montar()

    # ── Interface ───────────────────────────────────────────────────────
    def _montar(self):
        """Constroi os grupos: nome, espectros, ajuste e resultado."""
        v = QVBoxLayout(self)
        info = QLabel('Cadastre aqui uma monocamada que voce mediu: um filme de um so '
                      'material sobre o substrato, depositado nas mesmas condicoes das '
                      'amostras que vai analisar. O programa ajusta o espectro e guarda o '
                      'indice (n, k) e o gap desse material. Depois ele aparece na lista '
                      'do empilhamento, em "Monocamadas medidas".')
        info.setWordWrap(True)
        info.setStyleSheet('color:#555;')
        v.addWidget(info)

        gb1 = QGroupBox('1. Nome da camada')
        g1 = QVBoxLayout(gb1)
        self.ed_nome = QLineEdit()
        self.ed_nome.setMaxLength(bib.TAM_NOME)
        self.ed_nome.setPlaceholderText(tr('ex.: ZnO sputtering 100 W'))
        g1.addWidget(self.ed_nome)
        v.addWidget(gb1)

        gb2 = QGroupBox('2. Espectros medidos')
        g2 = QGridLayout(gb2)
        self.btn_film = QPushButton('Carregar monocamada (.csv)')
        self.btn_film.clicked.connect(self.carregar_filme)
        self.lbl_film = QLabel('nenhum arquivo')
        self.lbl_film.setStyleSheet('color:#555;')
        self.btn_sub = QPushButton('Carregar substrato nu (.csv)')
        self.btn_sub.clicked.connect(self.carregar_substrato)
        self.lbl_sub = QLabel('nenhum arquivo (opcional)')
        self.lbl_sub.setStyleSheet('color:#555;')
        self.spin_nsub = QDoubleSpinBox()
        self.spin_nsub.setRange(1.0, 4.0)
        self.spin_nsub.setSingleStep(0.01)
        self.spin_nsub.setValue(1.51)
        g2.addWidget(self.btn_film, 0, 0); g2.addWidget(self.lbl_film, 0, 1)
        g2.addWidget(self.btn_sub, 1, 0); g2.addWidget(self.lbl_sub, 1, 1)
        g2.addWidget(QLabel('Sem substrato medido, n do substrato ='), 2, 0)
        g2.addWidget(self.spin_nsub, 2, 1)
        dica = QLabel('Use o espectro do substrato nu sempre que tiver: o programa tira '
                      'dele o indice e a absorcao do vidro. Se o arquivo da monocamada '
                      'tiver uma 3a coluna, ela e usada como substrato.')
        dica.setWordWrap(True)
        dica.setStyleSheet('color:#666; font-size:9pt;')
        g2.addWidget(dica, 3, 0, 1, 2)
        v.addWidget(gb2)

        gb3 = QGroupBox('3. Ajuste')
        g3 = QVBoxLayout(gb3)
        self.btn_fit = QPushButton('AJUSTAR')
        self.btn_fit.setStyleSheet('padding:8px;')
        self.btn_fit.clicked.connect(self.iniciar_ajuste)
        self.barra = QProgressBar()
        self.barra.setRange(0, 100)
        self.barra.hide()
        self._relogio = QElapsedTimer()
        self._timer = QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self._atualizar_barra)
        self.lbl_status = QLabel('carregue a monocamada e clique AJUSTAR')
        self.lbl_status.setStyleSheet('color:#555;')
        self.lbl_res = QLabel('')
        self.lbl_res.setWordWrap(True)
        self.fig = Figure(figsize=(5, 2.6), tight_layout=True)
        self.canvas = FigureCanvas(self.fig)
        self.canvas.setMinimumHeight(220)
        for w in (self.btn_fit, self.barra, self.lbl_status, self.lbl_res, self.canvas):
            g3.addWidget(w)
        v.addWidget(gb3, 1)

        h = QHBoxLayout()
        h.addStretch(1)
        self.btn_salvar = QPushButton('Salvar na biblioteca')
        self.btn_salvar.setEnabled(False)
        self.btn_salvar.clicked.connect(self.salvar)
        self.btn_fechar = QPushButton('Fechar')
        self.btn_fechar.clicked.connect(self.reject)
        h.addWidget(self.btn_salvar)
        h.addWidget(self.btn_fechar)
        v.addLayout(h)
        self._desenhar()

    # ── Dados ───────────────────────────────────────────────────────────
    def ajustando(self):
        """True enquanto o ajuste da monocamada roda."""
        return self.thread is not None and self.thread.isRunning()

    def carregar_filme(self):
        """Le o espectro da monocamada (3a coluna, se houver, vira o substrato)."""
        if self.ajustando():
            return
        path, _ = QFileDialog.getOpenFileName(self, 'Abrir monocamada', '', 'CSV (*.csv *.txt)')
        if not path:
            return
        d = ler_espectro(self, path, 'filme', self._log)
        if d is None:
            return
        self.data_film = d
        self.nome_film = os.path.basename(path)
        self.lbl_film.setText(f'{self.nome_film}  ({len(d)} pts)')
        sub = carregar_csv(path, coluna=2)
        if len(sub) > 0.8 * len(d) and np.nanmax(sub[:, 1]) > 20:
            self.data_sub = sub
            self.nome_sub = '3a coluna de ' + self.nome_film
            self.lbl_sub.setText(self.nome_sub)
        if not self.ed_nome.text().strip():
            self.ed_nome.setText(os.path.splitext(self.nome_film)[0][:bib.TAM_NOME])
        self._limpar_resultado()

    def carregar_substrato(self):
        """Le o espectro do substrato nu."""
        if self.ajustando():
            return
        path, _ = QFileDialog.getOpenFileName(self, 'Abrir substrato', '', 'CSV (*.csv *.txt)')
        if not path:
            return
        d = ler_espectro(self, path, 'substrato', self._log)
        if d is None:
            return
        self.data_sub = d
        self.nome_sub = os.path.basename(path)
        self.lbl_sub.setText(f'{self.nome_sub}  ({len(d)} pts)')
        self._limpar_resultado()

    def _limpar_resultado(self):
        """Dados mudaram: o ajuste anterior deixa de valer."""
        self.resultado = None
        self.btn_salvar.setEnabled(False)
        self.lbl_res.setText('')
        self.lbl_status.setText('pronto para ajustar')
        self._desenhar()

    def _n_sub(self, lam):
        """(n, k) do substrato na grade do filme: medido, se houver, senao constante."""
        if self.data_sub is not None and len(self.data_sub) >= 2:
            Ts = np.interp(lam, self.data_sub[:, 0], self.data_sub[:, 1]) / 100.0
            return substrato_do_medido(lam, Ts)
        return np.full_like(lam, self.spin_nsub.value()), np.zeros_like(lam)

    # ── Ajuste ──────────────────────────────────────────────────────────
    def iniciar_ajuste(self):
        """Roda o ajuste automatico de 1 camada (MotorWorker) numa QThread."""
        if self.ajustando():
            QMessageBox.information(self, 'Aguarde', 'O ajuste desta monocamada ainda esta rodando.')
            return
        if self.data_film is None:
            QMessageBox.warning(self, 'Atencao', 'Carregue o espectro da monocamada primeiro.')
            return
        lam = self.data_film[:, 0]
        n_sub, k_sub = self._n_sub(lam)
        self.resultado = None
        self.btn_salvar.setEnabled(False)
        self.lbl_res.setText('')
        self._travar(True)
        self.lbl_status.setText('ajustando (1 camada, testando modelos)...')
        self._log(f'Cadastro de camada: ajustando {self.nome_film}...')
        self.thread = QThread()
        self.worker = MotorWorker(lam, self.data_film[:, 1] / 100.0, n_sub, k_sub)
        self.worker.moveToThread(self.thread)
        self.worker.progresso.connect(self.barra.setValue)
        self.worker.terminado.connect(self._ajuste_ok)
        self.worker.erro.connect(self._ajuste_erro)
        self.thread.started.connect(self.worker.run)
        self.thread.start()

    def _travar(self, rodando):
        """Durante o ajuste: arquivos e botoes travados, barra com o tempo decorrido."""
        for w in (self.btn_film, self.btn_sub, self.spin_nsub, self.btn_fit, self.btn_salvar):
            w.setEnabled(not rodando)
        self.btn_fit.setText('AJUSTANDO...' if rodando else 'AJUSTAR')
        if rodando:
            self.barra.setValue(0)
            self.barra.setFormat('%p%')
            self.barra.show()
            self._relogio.start()
            self._timer.start()
        else:
            self._timer.stop()
            self.barra.hide()
            self.btn_salvar.setEnabled(self.resultado is not None)

    def _atualizar_barra(self):
        """Tempo decorrido dentro da barra, a cada segundo."""
        seg = self._relogio.elapsed() // 1000
        self.barra.setFormat(f'%p%  ({seg // 60}:{seg % 60:02d})')

    def _encerrar_thread(self):
        """Espera a thread terminar de fato e libera a janela."""
        if self.thread is not None:
            self.thread.quit()
            self.thread.wait()
        self._travar(False)

    def _ajuste_ok(self, r):
        """Mostra modelo, espessura, gap e erro do ajuste e libera o Salvar."""
        self.resultado = r if r.get('para_biblioteca') else None
        self._encerrar_thread()
        if self.resultado is None:
            self.lbl_status.setText('o ajuste nao gerou um modelo para guardar')
            return
        p = r['params']
        pb = r['para_biblioteca']
        eg = r.get('Egap_reportado', p.get('Egap'))
        partes = [f"{tr('modelo')}: {pb['modelo']}",
                  f"{tr('espessura')}: {p.get('espessura', 0):.0f} nm"]
        if eg is not None:
            partes.append(f'Egap: {eg:.2f} eV')
        partes.append(f"{tr('erro (RMS)')}: {pb['rms']:.2f} %T")
        self.lbl_res.setText('   '.join(partes))
        self.lbl_status.setText('concluido: confira o grafico e clique Salvar na biblioteca')
        self._log('Cadastro de camada: ' + ' | '.join(partes))
        self._desenhar()

    def _ajuste_erro(self, msg):
        """Falha no ajuste: avisa e libera a janela."""
        self.resultado = None
        self._encerrar_thread()
        self.lbl_status.setText('erro no ajuste')
        self._log('ERRO no ajuste do cadastro: ' + msg)
        QMessageBox.critical(self, 'Erro', 'O ajuste da monocamada falhou. Detalhes no registro '
                                           'da janela principal.')

    def _desenhar(self):
        """Transmitancia medida e ajustada."""
        self.fig.clear()
        ax = self.fig.add_subplot(111)
        if self.data_film is not None:
            ax.plot(self.data_film[:, 0], self.data_film[:, 1], color='0.2', lw=1, label='Medido')
        if self.resultado is not None:
            ax.plot(self.resultado['lam'], np.asarray(self.resultado['T_fit']) * 100,
                    color='#1F3A5F', lw=1.2, ls='--', label='Ajuste')
        ax.set_xlabel('Comprimento de onda (nm)')
        ax.set_ylabel('T (%)')
        if self.data_film is not None:
            ax.legend(fontsize=8)
        else:
            ax.set_xlim(300, 1100); ax.set_ylim(0, 100)
        self.canvas.draw_idle()

    # ── Salvar e fechar ─────────────────────────────────────────────────
    def salvar(self):
        """Valida o nome e grava a camada na biblioteca do usuario."""
        if self.ajustando():
            QMessageBox.information(self, 'Aguarde', 'O ajuste desta monocamada ainda esta rodando.')
            return
        if self.resultado is None:
            QMessageBox.information(self, 'Info', 'Faca o ajuste da monocamada antes de salvar.')
            return
        nome = self.ed_nome.text().strip()
        mats = bib.carregar_tudo()
        erro = bib.validar_nome(nome, mats)
        substituir = False
        if erro and any(m.get('origem') == 'usuario' and m['nome'].strip().lower() == nome.lower()
                        for m in mats):
            if QMessageBox.question(self, 'Camada ja cadastrada',
                                    f'Ja existe uma camada cadastrada com o nome "{nome}".\n\n'
                                    'Substituir pela nova medida?',
                                    QMessageBox.Yes | QMessageBox.No, QMessageBox.No) \
                    != QMessageBox.Yes:
                return
            substituir, erro = True, ''
        if erro:
            QMessageBox.warning(self, 'Nome', erro)
            self.ed_nome.setFocus()
            return
        rms = float(self.resultado['para_biblioteca']['rms'])
        if rms > RMS_RUIM and QMessageBox.question(
                self, 'Ajuste ruim',
                f'O ajuste ficou com erro de {rms:.2f} %T (acima de {RMS_RUIM:.1f} %T). '
                'Uma camada mal ajustada vai dar empilhamentos errados.\n\n'
                'Salvar mesmo assim?',
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return
        try:
            mat = bib.material_de_ajuste(nome, self.resultado,
                                         fonte=f'medida: {self.nome_film}'
                                         + (f' / substrato: {self.nome_sub}' if self.nome_sub else ''))
            self.material_salvo = bib.salvar_material(mat, substituir=substituir)
        except ValueError as e:
            QMessageBox.warning(self, 'Nome', str(e))
            return
        except Exception as e:
            QMessageBox.critical(self, 'Erro', f'Nao foi possivel gravar a biblioteca:\n{e}')
            return
        self._log(f'Camada "{nome}" cadastrada na biblioteca ({mat["modelo"]}, RMS {rms:.2f} %T).')
        QMessageBox.information(self, 'Biblioteca',
                                f'A camada "{nome}" foi cadastrada e ja aparece na lista do '
                                'empilhamento, em "Monocamadas medidas".')
        self.accept()

    def reject(self):
        """Fechar (botao, Esc ou X) com o ajuste rodando: pede para aguardar."""
        if self.ajustando():
            QMessageBox.information(self, 'Aguarde',
                                    'O ajuste desta monocamada ainda esta rodando e nao pode ser '
                                    'interrompido. Feche a janela quando a barra de progresso sumir.')
            return
        super().reject()

    def closeEvent(self, ev):
        """O X da janela passa pelo mesmo controle do botao Fechar."""
        if self.ajustando():
            ev.ignore()
            self.reject()
            return
        super().closeEvent(ev)
