"""help_dialog.py - Help window with the user guide of the interface (Portuguese or English)."""
from PyQt5.QtWidgets import QDialog, QVBoxLayout, QTextBrowser, QPushButton

from core.language import idioma

# LPP blue (the same as in the SACFFM guide): titles and help button
AZUL_LPP = "#1F3A5F"

AJUDA_PT = """
<h2>Como usar o SACFFM</h2>
<p>O programa ajusta a transmitancia medida de um filme sobre substrato e devolve espessura,
n, k, alfa e gap, com incerteza. Siga os paineis da esquerda, de cima para baixo.</p>
<h3>1. Dados de entrada</h3>
<ul>
<li>Carregar filme: arquivo com duas colunas, comprimento de onda (nm) ou energia (eV)
e transmitancia (%). Aceita virgula ou ponto decimal e cabecalho de texto.</li>
<li>Carregar substrato: transmitancia do substrato nu. Se o arquivo do filme tiver uma
3a coluna, ela e usada como substrato.</li>
</ul>
<h3>2. Indice do substrato</h3>
<p>Derivar do medido tira o indice e a absorcao do substrato do espectro carregado.
Use Vidro / constante so se nao houver essa medida.</p>
<h3>3. Empilhamento</h3>
<ul>
<li>Amostra desconhecida: uma camada; o programa testa Cauchy, Tauc-Lorentz,
Tauc-Lorentz de gap direto e Wemple-DiDomenico e escolhe pelo erro.</li>
<li>Estrutura conhecida: desmarque a opcao e adicione os materiais da biblioteca do topo
(ar) para o substrato. As espessuras, a escala de indice e o gap de cada camada saem do ajuste.
Um material entra na biblioteca pelo botao <i>Cadastrar nova camada</i> (carrega a medida de
uma monocamada, ajusta e salva com um nome) ou por <i>Salvar material na biblioteca</i>, depois
do ajuste de uma monocamada dele.</li>
<li>A lista tem dois grupos: monocamadas medidas (as do LPP e as cadastradas) e o banco de
dados (n e k de referencia da biblioteca do DeltaPsi2, Horiba). Prefira a monocamada medida:
o banco descreve o material de referencia, que pode ser diferente do filme depositado.</li>
</ul>
<h3>4 e 5. Ajuste e resultados</h3>
<p>O registro mostra o andamento, o erro por regiao, os parametros no limite da busca e a
incerteza (1 sigma). Valores marcados com [!] estao no limite e devem ser lidos como estimativa.
A vista <i>Residuo por regiao</i> mostra onde o modelo falha.</p>
<h3>6. Exportar</h3>
<p>Dados do ajuste em CSV (transmitancia medida e ajustada, n, k, alfa) e o grafico atual.</p>
<h3>7. Avancado</h3>
<ul>
<li>Configurar modelo / Ajuste manual: escolher o modelo, os limites e travar parametros.</li>
<li>Mapa de Erro: RMS em funcao de dois parametros em torno do ajuste. Vale diagonal indica
parametros correlacionados; vale largo, parametro mal determinado.</li>
<li>Laboratorio Virtual: simula a transmitancia mexendo nos parametros.</li>
</ul>
<p>Sem interface grafica: <code>python cli.py --help</code>.</p>
"""

AJUDA_EN = """
<h2>How to use SACFFM</h2>
<p>The program fits the measured transmittance of a film on a substrate and returns thickness,
n, k, alpha and gap, with uncertainties. Follow the panels on the left from top to bottom.</p>
<h3>1. Input data</h3>
<ul>
<li>Load film: file with two columns, wavelength (nm) or photon energy (eV) and
transmittance (%). Decimal comma or point and a text header are accepted.</li>
<li>Load substrate: transmittance of the bare substrate. If the film file has a third
column, it is used as the substrate.</li>
</ul>
<h3>2. Substrate index</h3>
<p>Derive from measured takes the index and the absorption of the substrate from the
loaded spectrum. Use Glass / constant only if this measurement is not available.</p>
<h3>3. Sample stack</h3>
<ul>
<li>Unknown sample: one layer; the program tests Cauchy, Tauc-Lorentz, direct-gap
Tauc-Lorentz and Wemple-DiDomenico and picks the one with the lowest error.</li>
<li>Known structure: uncheck the option and add library materials from the top (air)
to the substrate. The thicknesses, the index scale and the gap of each layer come out of the
fit. A material enters the library through <i>Register new layer</i> (loads the measurement
of a single layer, fits it and saves it under a name) or through <i>Save material to library</i>,
after a single-layer fit of it.</li>
<li>The list has two groups: measured single layers (the LPP ones and the registered ones) and
the database (reference n and k from the DeltaPsi2 library, Horiba). Prefer the measured layer:
the database describes the reference material, which may differ from the deposited film.</li>
</ul>
<h3>4 and 5. Fit and results</h3>
<p>The log shows the progress, the error by region, the parameters at the search bound and the
uncertainty (1 sigma). Values marked [!] are at the bound and should be read as estimates.
The <i>Residual by region</i> view shows where the model fails.</p>
<h3>6. Export</h3>
<p>Fit data as CSV (measured and fitted transmittance, n, k, alpha) and the current plot.</p>
<h3>7. Advanced</h3>
<ul>
<li>Configure model / Manual fit: choose the model and the bounds, and lock parameters.</li>
<li>Error Map: RMS as a function of two parameters around the fit. A diagonal valley
means correlated parameters; a wide valley, a poorly determined parameter.</li>
<li>Virtual Lab: simulates the transmittance while the parameters are changed.</li>
</ul>
<p>Without the graphical interface: <code>python cli.py --help</code>.</p>
"""


class HelpDialog(QDialog):
    """Dialog with the user guide in HTML (QTextBrowser)."""
    def __init__(self, parent=None):
        """Build the guide text and the close button."""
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
        btn_close.setStyleSheet(f"background-color: {AZUL_LPP}; color: white; padding: 10px;")
        btn_close.clicked.connect(self.accept)
        layout.addWidget(btn_close)
