"""start_guide.py - Start guide shown when the program opens.

Explains on one page what SACFFM does, the path of an analysis and the
single-layer library (database vs measured and registered single layer).
The "Do not show again" box is saved in QSettings('SACFFM', 'SACFFM'),
key 'guia_inicial_ocultar'. The guide also opens from "Other tools >
Start guide". The variable SACFFM_SEM_GUIA=1 prevents it from opening automatically
(used in the tests).
"""
import os

from PyQt5.QtCore import QSettings, Qt
from PyQt5.QtGui import QPixmap
from PyQt5.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel, QTextBrowser,
                             QCheckBox, QPushButton)

from core.language import idioma

CHAVE = 'guia_inicial_ocultar'
BANNER = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'banner_lpp.png')

GUIA_PT = """
<h2>Bem-vindo ao SACFFM</h2>
<p>O SACFFM mede filmes finos a partir da transmitancia (UV-Vis-NIR). Com o espectro do
filme sobre o substrato e o espectro do substrato nu, ele ajusta um modelo optico e devolve
a espessura, o indice de refracao n, o coeficiente de extincao k, a absorcao e o gap de
cada camada, com a incerteza de cada valor.</p>

<h3>Como fazer uma analise</h3>
<ol>
<li>Em "1. Dados de entrada", carregue o espectro do filme e o do substrato nu (arquivos
.csv com duas colunas: comprimento de onda em nm ou energia em eV, e transmitancia em %).</li>
<li>Em "2. Indice do substrato", deixe "Derivar do medido" sempre que tiver o substrato nu.</li>
<li>Em "3. Empilhamento da amostra", escolha o tipo de amostra:
  <ul>
  <li>Amostra desconhecida: uma camada so. O programa testa os modelos e escolhe o melhor.</li>
  <li>Estrutura conhecida: desmarque a opcao e adicione as camadas do topo para o substrato,
  escolhendo cada material na lista.</li>
  </ul></li>
<li>Clique AJUSTAR. A barra de progresso mostra o andamento; enquanto o ajuste roda, o que
mudaria o resultado fica travado.</li>
<li>Veja os resultados em "5. Resultados" e nos graficos, e exporte em "6. Exportar".</li>
</ol>

<h3>A lista de camadas (monocamadas conhecidas)</h3>
<p>Para analisar uma amostra de varias camadas, o programa precisa saber como e cada
material sozinho. Por isso a lista do empilhamento tem dois grupos:</p>
<ul>
<li>Monocamadas medidas: materiais ajustados a partir de uma monocamada medida no
laboratorio. Ja vem com as monocamadas de GaN e AlGaN do LPP, e recebe as que voce cadastrar.</li>
<li>Banco de dados: n e k de referencia de {n} materiais da biblioteca do DeltaPsi2
(Horiba), vindos da literatura (Palik, Aspnes, Jellison) e da propria Horiba.</li>
</ul>

<h3>Cadastrar uma monocamada ou usar o banco de dados?</h3>
<p>O banco de dados serve na hora: escolha o material e use. Mas ele descreve o material de
referencia (cristal, filme padrao), e um filme depositado aqui pode ter densidade,
composicao e gap diferentes. Isso aparece como erro maior no ajuste e espessuras menos
confiaveis.</p>
<p>A monocamada medida descreve o seu material, depositado nas suas condicoes. Sempre que
puder, deposite uma monocamada de cada material sobre vidro, meca a transmitancia e
cadastre. Use o banco de dados quando nao houver essa medida, ou para uma primeira
estimativa.</p>

<h3>Como cadastrar uma nova camada</h3>
<ol>
<li>Em "3. Empilhamento da amostra", clique "Cadastrar nova camada (monocamada medida)".</li>
<li>De um nome a camada (por exemplo, o material e a condicao de deposicao).</li>
<li>Carregue o espectro da monocamada e o do substrato nu.</li>
<li>Clique AJUSTAR e confira no grafico se o ajuste acompanha a medida.</li>
<li>Clique "Salvar na biblioteca". A camada passa a aparecer em "Monocamadas medidas".</li>
</ol>
<p>Depois de ajustar uma amostra desconhecida na janela principal, o botao "Salvar material
na biblioteca" faz o mesmo com o ajuste que esta na tela.</p>

<h3>Mais ajuda</h3>
<p>Este guia abre de novo em "7. Avancado &gt; Outras ferramentas &gt; Guia de inicio". A
ajuda completa fica no mesmo menu, em "Ajuda (guia de uso)".</p>
"""

GUIA_EN = """
<h2>Welcome to SACFFM</h2>
<p>SACFFM characterizes thin films from their transmittance (UV-Vis-NIR). From the spectrum
of the film on its substrate and the spectrum of the bare substrate, it fits an optical model
and returns the thickness, the refractive index n, the extinction coefficient k, the
absorption and the band gap of each layer, with the uncertainty of each value.</p>

<h3>How to run an analysis</h3>
<ol>
<li>In "1. Input data", load the film spectrum and the bare substrate spectrum (.csv files
with two columns: wavelength in nm or photon energy in eV, and transmittance in %).</li>
<li>In "2. Substrate index", keep "Derive from measured" whenever you have the bare substrate.</li>
<li>In "3. Sample stack", choose the kind of sample:
  <ul>
  <li>Unknown sample: a single layer. The program tests the models and picks the best one.</li>
  <li>Known structure: uncheck the option and add the layers from the top to the substrate,
  picking each material from the list.</li>
  </ul></li>
<li>Click FIT. The progress bar shows how far it is; while the fit runs, whatever would change
the result is locked.</li>
<li>Read the results in "5. Results" and in the plots, and export them in "6. Export".</li>
</ol>

<h3>The layer list (known single layers)</h3>
<p>To analyse a multilayer sample, the program needs to know how each material behaves on its
own. That is why the stack list has two groups:</p>
<ul>
<li>Measured single layers: materials fitted from a single layer measured in the lab. It comes
with the LPP GaN and AlGaN layers and receives the ones you register.</li>
<li>Database: reference n and k of {n} materials from the DeltaPsi2 library (Horiba), taken
from the literature (Palik, Aspnes, Jellison) and from Horiba itself.</li>
</ul>

<h3>Register a single layer or use the database?</h3>
<p>The database works right away: pick the material and use it. But it describes a reference
material (crystal, standard film), and a film deposited here may have a different density,
composition and band gap. That shows up as a larger fit error and less reliable thicknesses.</p>
<p>A measured single layer describes your own material, deposited under your conditions.
Whenever you can, deposit a single layer of each material on glass, measure its transmittance
and register it. Use the database when there is no such measurement, or for a first estimate.</p>

<h3>How to register a new layer</h3>
<ol>
<li>In "3. Sample stack", click "Register new layer (measured single layer)".</li>
<li>Give the layer a name (for example, the material and the deposition condition).</li>
<li>Load the single-layer spectrum and the bare substrate spectrum.</li>
<li>Click FIT and check in the plot that the fit follows the measurement.</li>
<li>Click "Save to library". The layer now shows up under "Measured single layers".</li>
</ol>
<p>After fitting an unknown sample in the main window, the "Save material to library" button
does the same with the fit on the screen.</p>

<h3>More help</h3>
<p>This guide opens again from "7. Advanced &gt; Other tools &gt; Getting started". The full
help is in the same menu, under "Help (user guide)".</p>
"""


def guia_deve_abrir():
    """True if the guide should open by itself when the program starts."""
    if os.environ.get('SACFFM_SEM_GUIA') == '1':
        return False
    v = QSettings('SACFFM', 'SACFFM').value(CHAVE, False)
    return not (v is True or str(v).lower() == 'true')


def salvar_preferencia(ocultar):
    """Save the choice of the 'Do not show again' box."""
    QSettings('SACFFM', 'SACFFM').setValue(CHAVE, bool(ocultar))


class GuiaInicialDialog(QDialog):
    """Guide window: LPP banner, text and the 'Do not show again' box."""

    def __init__(self, parent=None):
        """Build the window with the text in the active language."""
        super().__init__(parent)
        self.setWindowTitle('Guia de inicio')
        # banner width (760 px): the banner spans the window from edge to edge
        self.setFixedWidth(760)
        self.resize(760, 720)
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 12)
        v.setSpacing(10)
        self.lbl_banner = QLabel()
        self.lbl_banner.setAlignment(Qt.AlignCenter)
        pm = QPixmap(BANNER)
        if not pm.isNull():
            pm.setDevicePixelRatio(2.0)     # the image is generated at 2x scale
            self.lbl_banner.setPixmap(pm)
        v.addWidget(self.lbl_banner)
        self.texto = QTextBrowser()
        self.texto.setOpenExternalLinks(True)
        self.texto.setFrameShape(QTextBrowser.NoFrame)
        self.texto.document().setDocumentMargin(18)
        self.texto.document().setDefaultStyleSheet(
            'h2 { font-weight: normal; font-size: 15pt; margin-bottom: 4px; }'
            'h3 { font-weight: normal; font-size: 12pt; margin-top: 14px; margin-bottom: 2px; }'
            'p, li { line-height: 135%; }')
        from core.library import carregar_tudo, GRUPO_BANCO
        n = sum(m.get('grupo') == GRUPO_BANCO for m in carregar_tudo())
        self.texto.setHtml((GUIA_EN if idioma() == 'en' else GUIA_PT).replace('{n}', str(n)))
        v.addWidget(self.texto, 1)
        h = QHBoxLayout()
        h.setContentsMargins(18, 0, 18, 0)
        self.chk_ocultar = QCheckBox('Nao mostrar novamente')
        self.chk_ocultar.setChecked(not guia_deve_abrir() and
                                    os.environ.get('SACFFM_SEM_GUIA') != '1')
        h.addWidget(self.chk_ocultar)
        h.addStretch(1)
        self.btn_ok = QPushButton('Comecar')
        self.btn_ok.setDefault(True)
        self.btn_ok.clicked.connect(self.accept)
        h.addWidget(self.btn_ok)
        v.addLayout(h)

    def done(self, r):
        """On closing (Start, Esc or X), save the choice of the box."""
        salvar_preferencia(self.chk_ocultar.isChecked())
        super().done(r)
