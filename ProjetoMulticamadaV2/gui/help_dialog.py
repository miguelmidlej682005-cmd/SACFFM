"""help_dialog.py - Janela de ajuda com o guia de uso da interface (portugues ou ingles)."""
from PyQt5.QtWidgets import QDialog, QVBoxLayout, QTextBrowser, QPushButton

from core.idioma import idioma

# Azul do LPP (o mesmo do guia do SACFFM): titulos e botao da ajuda
AZUL_LPP = "#1F3A5F"

AJUDA_PT = """
<h2>Como usar o SACFFM</h2>
<p>O programa ajusta a transmitancia medida de um filme sobre substrato e devolve espessura,
n, k, alfa e gap, com incerteza. Siga os paineis da esquerda, de cima para baixo.</p>
<h3>1. Dados de entrada</h3>
<ul>
<li><b>Carregar filme:</b> arquivo com duas colunas, comprimento de onda (nm) ou energia (eV)
e transmitancia (%). Aceita virgula ou ponto decimal e cabecalho de texto.</li>
<li><b>Carregar substrato:</b> transmitancia do substrato nu. Se o arquivo do filme tiver uma
3a coluna, ela e usada como substrato.</li>
</ul>
<h3>2. Indice do substrato</h3>
<p><b>Derivar do medido</b> tira o indice e a absorcao do substrato do espectro carregado.
Use <b>Vidro / constante</b> so se nao houver essa medida.</p>
<h3>3. Empilhamento</h3>
<ul>
<li><b>Amostra desconhecida:</b> uma camada; o programa testa Cauchy, Tauc-Lorentz,
Tauc-Lorentz de gap direto e Wemple-DiDomenico e escolhe pelo erro.</li>
<li><b>Estrutura conhecida:</b> desmarque a opcao e adicione os materiais da biblioteca do topo
(ar) para o substrato. As espessuras, a escala de indice e o gap de cada camada saem do ajuste.
Um material entra na biblioteca pelo botao <i>Salvar material na biblioteca</i>, depois do
ajuste de uma monocamada dele.</li>
</ul>
<h3>4 e 5. Ajuste e resultados</h3>
<p>O registro mostra o andamento, o erro por regiao, os parametros no limite da busca e a
incerteza (1 sigma). Valores marcados com [!] estao no limite e devem ser lidos como estimativa.
A vista <i>Residuo por regiao</i> mostra onde o modelo falha.</p>
<h3>6. Exportar</h3>
<p>Dados do ajuste em CSV (transmitancia medida e ajustada, n, k, alfa) e o grafico atual.</p>
<h3>7. Avancado</h3>
<ul>
<li><b>Configurar modelo / Ajuste manual:</b> escolher o modelo, os limites e travar parametros.</li>
<li><b>Mapa de Erro:</b> RMS em funcao de dois parametros em torno do ajuste. Vale diagonal indica
parametros correlacionados; vale largo, parametro mal determinado.</li>
<li><b>Laboratorio Virtual:</b> simula a transmitancia mexendo nos parametros.</li>
</ul>
<p>Sem interface grafica: <code>python cli.py --help</code>.</p>
"""

AJUDA_EN = """
<h2>How to use SACFFM</h2>
<p>The program fits the measured transmittance of a film on a substrate and returns thickness,
n, k, alpha and gap, with uncertainties. Follow the panels on the left from top to bottom.</p>
<h3>1. Input data</h3>
<ul>
<li><b>Load film:</b> file with two columns, wavelength (nm) or photon energy (eV) and
transmittance (%). Decimal comma or point and a text header are accepted.</li>
<li><b>Load substrate:</b> transmittance of the bare substrate. If the film file has a third
column, it is used as the substrate.</li>
</ul>
<h3>2. Substrate index</h3>
<p><b>Derive from measured</b> takes the index and the absorption of the substrate from the
loaded spectrum. Use <b>Glass / constant</b> only if this measurement is not available.</p>
<h3>3. Sample stack</h3>
<ul>
<li><b>Unknown sample:</b> one layer; the program tests Cauchy, Tauc-Lorentz, direct-gap
Tauc-Lorentz and Wemple-DiDomenico and picks the one with the lowest error.</li>
<li><b>Known structure:</b> uncheck the option and add library materials from the top (air)
to the substrate. The thicknesses, the index scale and the gap of each layer come out of the
fit. A material enters the library through <i>Save material to library</i>, after a
single-layer fit of it.</li>
</ul>
<h3>4 and 5. Fit and results</h3>
<p>The log shows the progress, the error by region, the parameters at the search bound and the
uncertainty (1 sigma). Values marked [!] are at the bound and should be read as estimates.
The <i>Residual by region</i> view shows where the model fails.</p>
<h3>6. Export</h3>
<p>Fit data as CSV (measured and fitted transmittance, n, k, alpha) and the current plot.</p>
<h3>7. Advanced</h3>
<ul>
<li><b>Configure model / Manual fit:</b> choose the model and the bounds, and lock parameters.</li>
<li><b>Error Map:</b> RMS as a function of two parameters around the fit. A diagonal valley
means correlated parameters; a wide valley, a poorly determined parameter.</li>
<li><b>Virtual Lab:</b> simulates the transmittance while the parameters are changed.</li>
</ul>
<p>Without the graphical interface: <code>python cli.py --help</code>.</p>
"""


class HelpDialog(QDialog):
    """Dialogo com o guia de uso em HTML (QTextBrowser)."""
    def __init__(self, parent=None):
        """Monta o texto do guia e o botao de fechar."""
        super().__init__(parent)
        self.setWindowTitle("Guia Passo a Passo - Como usar o Software")
        self.resize(700, 600)
        layout = QVBoxLayout(self)
        browser = QTextBrowser()
        browser.setOpenExternalLinks(True)
        browser.document().setDefaultStyleSheet(f"h2, h3 {{ color: {AZUL_LPP}; }}")
        browser.setHtml(AJUDA_EN if idioma() == 'en' else AJUDA_PT)
        layout.addWidget(browser)
        btn_close = QPushButton("Fechar")
        btn_close.setStyleSheet(f"background-color: {AZUL_LPP}; color: white; font-weight: bold; padding: 10px;")
        btn_close.clicked.connect(self.accept)
        layout.addWidget(btn_close)
