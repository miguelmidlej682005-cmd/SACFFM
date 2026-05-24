from PyQt5.QtWidgets import QDialog, QVBoxLayout, QTextBrowser, QPushButton

class HelpDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Guia Passo a Passo - Como usar o Software")
        self.resize(700, 600)
        
        layout = QVBoxLayout(self)
        
        browser = QTextBrowser()
        browser.setOpenExternalLinks(True)
        
        html_content = """
        <h2 style='color: #2c3e50;'>🚀 O Pipeline de Engenharia Reversa (Como Usar)</h2>
        <p>A engenharia reversa de filmes finos não tenta adivinhar tudo de uma vez. O computador precisa da sua ajuda para quebrar o problema em partes. Siga esta receita:</p>

        <h3 style='color: #2980b9;'>Passo 1: Preparar os Dados</h3>
        <ul>
            <li><b>1. Carregue o Filme:</b> O seu espectro de Transmitância (%) medido.</li>
            <li><b>2. Carregue o Substrato (Opcional):</b> Se você sabe que o filme está em um vidro específico, carregue as constantes dele aqui para maior precisão. Senão, o software usará um vidro genérico (n=1.5).</li>
        </ul>

        <h3 style='color: #2980b9;'>Passo 2: O Chute Inicial</h3>
        <ul>
            <li>Clique em <b>Adicionar Camada</b>.</li>
            <li>Escolha o modelo físico (ex: Cauchy para transparentes, Tauc-Lorentz para semicondutores).</li>
            <li>Coloque um "chute" aproximado da espessura (ex: se você acha que tem 200nm, coloque 200).</li>
        </ul>

        <h3 style='color: #c0392b;'>Passo 3: O Segredo dos Cadeados (Locks) e Sliders</h3>
        <p><i>Por que não posso ajustar tudo de uma vez?</i> Porque o algoritmo entra em colapso. Se a espessura e a absorção estiverem soltas ao mesmo tempo, ele não sabe qual das duas causou a mudança no gráfico.</p>
        
        <b>Fase A: Descobrir a Espessura (Apenas Região Transparente)</b>
        <ul>
            <li>Abra a camada e clique no botão <b>"Macro: Ajustar Apenas Espessura"</b>. Isso <b>Travará (Lock)</b> todos os outros parâmetros, deixando só a espessura livre.</li>
            <li>Mova os <b>Sliders (Região do Espectro)</b> apenas para a região transparente da luz (geralmente do Vermelho ao Infravermelho, ex: <b>600 nm a 1000 nm</b>).</li>
            <li>Clique em <b>Iniciar Otimização</b>.</li>
        </ul>

        <b>Fase B: Descobrir a Absorção e o Bandgap</b>
        <ul>
            <li>Agora que o software achou a espessura perfeita, abra a camada novamente.</li>
            <li>Marque a caixinha "Lock" na Espessura (para o software não estragá-la) e desmarque os outros parâmetros (E0, Eg, A, etc).</li>
            <li>Mova os <b>Sliders</b> para abranger o espectro inteiro (ex: <b>300 nm a 1000 nm</b>). O algoritmo agora vai focar em encaixar a curva de absorção no ultravioleta/azul.</li>
            <li>Clique em <b>Iniciar Otimização</b>.</li>
        </ul>

        <hr>
        <h3 style='color: #27ae60;'>💡 Resumo Visual</h3>
        <p><b>Slider:</b> É a sua Lupa. Diz ao computador "ignore o resto e olhe só para essa parte do gráfico para fazer as contas".</p>
        <p><b>Cadeado (Lock):</b> Diz ao computador "este número já está perfeito, não altere ele enquanto tenta melhorar o resto".</p>
        """
        
        browser.setHtml(html_content)
        layout.addWidget(browser)
        
        btn_close = QPushButton("Entendi, fechar ajuda!")
        btn_close.setStyleSheet("background-color: #3498db; color: white; font-weight: bold; padding: 10px;")
        btn_close.clicked.connect(self.accept)
        layout.addWidget(btn_close)