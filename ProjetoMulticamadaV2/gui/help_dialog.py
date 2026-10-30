"""help_dialog.py - Janela de ajuda com o guia passo a passo da interface antiga."""
from PyQt5.QtWidgets import QDialog, QVBoxLayout, QTextBrowser, QPushButton

# Azul do LPP (o mesmo do guia do SACFFM): titulos e botao da ajuda
AZUL_LPP = "#1F3A5F"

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
        
        html_content = """
        <h2 style='color: #1F3A5F;'>Como usar o Analisador Multicamadas</h2>
        <p>A engenharia reversa de filmes finos é feita por etapas. Siga esta receita:</p>

        <h3 style='color: #1F3A5F;'>Passo 1: Importar Dados (painel "1. Importar Dados")</h3>
        <ul>
            <li><b>Carregar Filme (.csv):</b> o espectro de Transmitância (%) medido do seu filme.</li>
            <li><b>Carregar Substrato (.csv):</b> o espectro do substrato sozinho. Com os dois carregados, o programa roda automaticamente a <b>pré-análise de Swanepoel</b> e estima espessura, índice e bandgap iniciais (veja o log).</li>
        </ul>

        <h3 style='color: #1F3A5F;'>Passo 2: Montar a Pilha de Camadas (painel "2. Pilha de Camadas")</h3>
        <ul>
            <li>Clique em <b>Adicionar</b> e escolha o modelo físico: <b>Cauchy</b> para transparentes, <b>Tauc-Lorentz</b> para semicondutores, <b>Wemple-DiDomenico</b> ou <b>Drude-Lorentz</b> para metais/condutores. Há também presets de materiais conhecidos.</li>
            <li>Se a pré-análise teve sucesso, a espessura e o Egap já vêm pré-preenchidos com o chute estimado.</li>
            <li>No editor da camada você pode <b>Travar (Lock)</b> qualquer parâmetro para mantê-lo fixo durante o ajuste.</li>
        </ul>

        <h3 style='color: #1F3A5F;'>Passo 3: Ajustar</h3>
        <p><b>Caminho recomendado — automático:</b> clique em <b>"AJUSTE AUTOMATICO (2 Fases)"</b> (painel 4). O programa executa sozinho as duas fases: primeiro ancora a espessura pelas franjas na região transparente, depois extrai a absorção/bandgap na região UV.</p>
        <p><b>Caminho manual — painel "3. Estratégia de Pesos Espectrais":</b> escolha uma estratégia e clique em <b>"Ajuste Manual (fase selecionada)"</b>:</p>
        <ul>
            <li><b>Fase 1 (IR/Espessura):</b> dá peso alto ao IR/visível e trava os parâmetros de absorção. Serve para achar a espessura.</li>
            <li><b>Fase 2 (UV/Bandgap):</b> dá peso alto ao UV e trava a espessura. Serve para achar a absorção e o bandgap.</li>
            <li><b>Livre:</b> peso uniforme, todos os parâmetros livres (salvo travas manuais).</li>
            <li><b>Corte λ (nm):</b> define a fronteira entre as regiões UV e IR. Use <b>"Visualizar Pesos no Grafico"</b> para ver onde o corte cai.</li>
        </ul>

        <h3 style='color: #1F3A5F;'>Ferramentas de apoio (painel 4)</h3>
        <ul>
            <li><b>Mapa de Erro:</b> mostra o "vale" de erro para dois parâmetros do ajuste atual (monocamada de qualquer modelo ou empilhamento: espessura de cada camada, escala de n, Egap, rugosidade). Ajuda a enxergar mínimos locais e parâmetros correlacionados.</li>
            <li><b>Lab Virtual:</b> brinque com os modelos e sliders para ver como cada parâmetro muda o espectro.</li>
        </ul>

        <hr>
        <h3 style='color: #1F3A5F;'>Resumo dos conceitos</h3>
        <p><b>Pesos espectrais:</b> dizem ao otimizador em qual região do espectro focar as contas.</p>
        <p><b>Cadeado (Lock):</b> diz ao otimizador "este número já está bom, não altere enquanto ajusta o resto".</p>
        """
        
        browser.setHtml(html_content.replace("#1F3A5F", AZUL_LPP))
        layout.addWidget(browser)
        
        btn_close = QPushButton("Entendi, fechar ajuda!")
        btn_close.setStyleSheet(f"background-color: {AZUL_LPP}; color: white; font-weight: bold; padding: 10px;")
        btn_close.clicked.connect(self.accept)
        layout.addWidget(btn_close)