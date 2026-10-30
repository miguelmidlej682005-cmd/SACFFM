"""idioma.py - Traducao da interface e das mensagens (portugues -> ingles).

O codigo do programa continua escrevendo os textos em portugues. Quando o
idioma ativo e o ingles, tr() troca cada trecho conhecido pela versao em
ingles (FRASES, aplicadas da mais longa para a mais curta). Trechos sem
traducao ficam como estao.

O idioma vem, nesta ordem, da variavel de ambiente SACFFM_LANG ('en' ou 'pt'),
da escolha salva pela interface e, por fim, do padrao 'en'.
Nao depende de Qt; os ganchos da interface ficam em gui/idioma_qt.py.
"""
import os
import re

_IDIOMA = None


def idioma():
    """'en' ou 'pt'."""
    global _IDIOMA
    if _IDIOMA is None:
        v = os.environ.get('SACFFM_LANG', '').strip().lower()[:2]
        _IDIOMA = v if v in ('en', 'pt') else 'en'
    return _IDIOMA


def definir_idioma(v):
    global _IDIOMA
    _IDIOMA = 'pt' if str(v).lower().startswith('pt') else 'en'


# Nomes de modelos, parametros e regioes (tambem usados na saida JSON da linha de comando)
MODELOS = {
    'Cauchy (Transparente)': 'Cauchy (transparent)',
    'Tauc-Lorentz (Semicondutor)': 'Tauc-Lorentz (semiconductor)',
    'Tauc-Lorentz direto (Cristalino)': 'Tauc-Lorentz direct gap (crystalline)',
    'Wemple-DiDomenico (Físico)': 'Wemple-DiDomenico (single oscillator)',
    'Wemple-DiDomenico (Fisico)': 'Wemple-DiDomenico (single oscillator)',
}
PARAMETROS = {
    'espessura': 'thickness', 'permissiv_fundo': 'eps_inf', 'C_alarg': 'C_broadening',
    'delta_d': 'thickness_spread', 'grad_n': 'index_gradient',
    'rugosidade': 'roughness', 'borda': 'edge', 'visivel': 'visible',
}

FRASES = {
    # --- janela principal: titulos e paineis
    'Analisador de Filmes Finos - Transmitancia': 'Thin Film Analyzer - Transmittance',
    'Registro (log)': 'Log',
    '1. Dados de entrada': '1. Input data',
    'Carregar filme (.csv)': 'Load film (.csv)',
    'Carregar substrato (.csv)': 'Load substrate (.csv)',
    'nenhum arquivo (opcional)': 'no file (optional)',
    'nenhum arquivo': 'no file',
    '2. Indice do substrato': '2. Substrate index',
    'Vidro / constante': 'Glass / constant',
    'Derivar do medido': 'Derive from measured',
    'Dica: carregue sempre o espectro do substrato nu. O programa tira dele o indice e a absorcao do vidro (corte no UV). Use o valor constante so se nao tiver essa medida.':
        'Tip: always load the spectrum of the bare substrate. The program takes from it the '
        'index and the absorption of the glass (UV cut-off). Use the constant value only if '
        'you do not have this measurement.',
    '3. Empilhamento da amostra': '3. Sample stack',
    'Amostra desconhecida (1 camada, testa os modelos)': 'Unknown sample (1 layer, tests the models)',
    'Desmarque para informar a estrutura conhecida: adicione os materiais do TOPO (ar) para o SUBSTRATO e arraste para reordenar. A espessura sai do ajuste (nao precisa informar).':
        'Uncheck to enter a known structure: add the materials from the TOP (air) to the '
        'SUBSTRATE and drag to reorder. The thickness comes out of the fit (no need to enter it).',
    '4. Ajuste': '4. Fit',
    '5. Resultados': '5. Results',
    'Egap Tauc direto (eV)': 'Tauc gap, direct (eV)',
    'Egap modelo T-L (eV)': 'Egap, T-L model (eV)',
    'RMS borda (%T)': 'RMS edge (%T)',
    'RMS visivel (%T)': 'RMS visible (%T)',
    '+ Mostrar todos os parametros': '+ Show all parameters',
    '- Ocultar todos os parametros': '- Hide all parameters',
    '6. Exportar': '6. Export',
    'Exportar dados do ajuste (.csv)': 'Export fit data (.csv)',
    'Exportar grafico atual (.png)': 'Export current plot (.png)',
    'Salvar material na biblioteca': 'Save material to library',
    'Guarda o ajuste desta MONOCAMADA como material para o montador de empilhamento (multicamada).':
        'Stores the fit of this SINGLE LAYER as a material for the stack builder (multilayer).',
    '7. Avancado': '7. Advanced',
    'Outras ferramentas': 'Other tools',
    'Configurar modelo / travar parametros': 'Configure model / lock parameters',
    'Ajuste manual (modelo + travas)': 'Manual fit (model + locks)',
    'Laboratorio Virtual': 'Virtual Lab',
    'Mapa de Erro - empilhamento': 'Error Map - stack',
    'Mapa de Erro': 'Error Map',
    'Ajuda (guia de uso)': 'Help (user guide)',
    'Idioma / Language': 'Language / Idioma',
    'O idioma muda na proxima vez que o programa for aberto.':
        'The language changes the next time the program is opened.',
    'AJUSTAR': 'FIT', 'pronto': 'ready', 'erro': 'error',
    'camadas': 'layers', 'camada': 'layer',
    'Adicionar': 'Add', 'Remover': 'Remove', 'Limpar': 'Clear',
    'Material:': 'Material:',
    'Vista:': 'View:', 'alfa': 'alpha', 'Visualizacao:': 'View:',
    # nomes internos de parametros, quando aparecem na tela
    'espessura': 'thickness', 'permissiv_fundo': 'eps_inf', 'C_alarg': 'C_broad',
    'E0_pico': 'E0_peak', 'fator_plasma': 'plasma_factor', 'gama_colis': 'collision_gamma',
    # vistas do grafico
    'Transmitancia (%)': 'Transmittance (%)',
    'Transmitancia': 'Transmittance',
    'Indice (n, k)': 'Index (n, k)',
    'Absorcao (alfa)': 'Absorption (alpha)',
    'Residuo por regiao': 'Residual by region',
    'Residuo T (exp - ajuste) [%]': 'Residual T (meas - fit) [%]',
    'Comprimento de onda (nm)': 'Wavelength (nm)',
    'Comprimento de Onda (nm)': 'Wavelength (nm)',
    'k (: extrapolacao)': 'k (dotted: extrapolation)',
    'alfa (cm^-1)  (: = extrapolacao, T~0)': 'alpha (cm^-1)  (dotted = extrapolation, T~0)',
    ' (fina: nao determinada)': ' (thin: not determined)',
    'Medido': 'Measured', 'medido': 'measured', 'Ajuste': 'Fit', 'ajuste atual': 'current fit',
    'minimo do grid': 'grid minimum',
    'Substrato': 'Substrate', 'substrato': 'substrate',
    # mensagens de arquivo
    'Arquivo invalido': 'Invalid file',
    'Transmitancia em fracao?': 'Transmittance as a fraction?',
    'O programa espera porcentagem (0 a 100).\n\nMultiplicar por 100?':
        'The program expects a percentage (0 to 100).\n\nMultiply by 100?',
    'transmitancia convertida de fracao para %.': 'transmittance converted from fraction to %.',
    'a transmitancia vai so ate': 'the transmittance only goes up to',
    'Confira o arquivo.': 'Check the file.',
    'Aviso em ': 'Warning in ',
    'nao tem um espectro valido: so': 'is not a valid spectrum: only',
    'linhas com dois numeros foram encontradas. O arquivo precisa de duas colunas numericas: comprimento de onda (nm) ou energia (eV), e transmitancia (%).':
        'lines with two numbers were found. The file needs two numeric columns: wavelength '
        '(nm) or photon energy (eV), and transmittance (%).',
    'mais de 5% dos pontos tem transmitancia negativa': 'more than 5% of the points have negative transmittance',
    'ha transmitancias acima de 120%': 'there are transmittances above 120%',
    'recusado:': 'rejected:', 'pontos validos': 'valid points',
    'Falha ao ler o filme': 'Could not read the film',
    'Falha ao ler o substrato': 'Could not read the substrate',
    'Falha ao ler o': 'Could not read the',
    'ajuste anterior sera descartado...': 'previous fit will be discarded...',
    'mudou durante o ajuste: o resultado em andamento sera descartado. Clique AJUSTAR de novo quando ele terminar.':
        'changed during the fit: the running result will be discarded. Click FIT again when it finishes.',
    'O filme': 'The film', 'O substrato': 'The substrate',
    'Abrir filme': 'Open film', 'Abrir substrato': 'Open substrate',
    'Filme carregado: ': 'Film loaded: ', 'Substrato carregado: ': 'Substrate loaded: ',
    '3a coluna de ': '3rd column of ',
    'O arquivo tem uma 3a coluna: usada como espectro do substrato nu.':
        'The file has a 3rd column: used as the spectrum of the bare substrate.',
    'O substrato vinha da 3a coluna do filme anterior e foi retirado. Carregue o substrato deste filme.':
        'The substrate came from the 3rd column of the previous film and was removed. Load the substrate of this film.',
    # ajuste
    'Atencao': 'Attention', 'Aguarde': 'Please wait', 'Erro': 'Error', 'Aviso': 'Warning',
    'Carregue um filme primeiro.': 'Load a film first.',
    'Ja existe um ajuste em andamento.': 'A fit is already running.',
    'Adicione as camadas do empilhamento ou marque "Amostra desconhecida".':
        'Add the layers of the stack or check "Unknown sample".',
    'Empilhamento grande': 'Large stack',
    'O empilhamento tem': 'The stack has',
    'camadas. O ajuste fica muito mais lento a cada camada (2 camadas: uns 3 min; 4 camadas: bem mais) e nao da para interromper depois de iniciado.\n\nContinuar?':
        'layers. The fit gets much slower with each layer (2 layers: about 3 min; 4 layers: much '
        'longer) and cannot be interrupted once started.\n\nContinue?',
    'ajustando empilhamento': 'fitting stack',
    'ajustando (1 camada, testando modelos)...': 'fitting (1 layer, testing models)...',
    'ajuste anterior descartado - clique AJUSTAR': 'previous fit discarded - click FIT',
    'Ajuste dos dados anteriores terminou e foi descartado.': 'The fit of the previous data finished and was discarded.',
    'Empilhamento ajustado: ': 'Stack fitted: ',
    'concluido (empilhamento)': 'done (stack)',
    'concluido (manual)': 'done (manual)',
    'concluido - modelo: ': 'done - model: ',
    'Modelos testados (RMS total %T):': 'Models tested (total RMS %T):',
    'Modelos testados (RMS %T): ': 'Models tested (RMS %T): ',
    'Faca primeiro o ajuste de uma monocamada.': 'First fit a single layer.',
    'Salvar na biblioteca': 'Save to library',
    'Nome do material (ex.: ZnO (amostra 12)):': 'Material name (e.g. ZnO (sample 12)):',
    'ja existe. Substituir?': 'already exists. Replace?',
    'Nao foi possivel salvar o arquivo (ele esta aberto em outro programa, como o Excel, ou a pasta nao permite gravar?):':
        'Could not save the file (is it open in another program, such as Excel, or is the folder read-only?):',
    'salvo na biblioteca': 'saved to the library',
    '  (no limite!)': '  (at bound!)',
    '  (>= corte do substrato)': '  (>= substrate cut-off)',
    'Espalhamento de espessura (delta_d): ': 'Thickness spread (delta_d): ',
    'Egap Tauc direto (comparavel a literatura): ': 'Tauc gap, direct (comparable to literature): ',
    'Gap optico E04 (alpha = 1e4 cm-1): ': 'Optical gap E04 (alpha = 1e4 cm-1): ',
    'Corte do substrato (tau<0,3): ': 'Substrate cut-off (tau<0.3): ',
    '  -> gap NAO determinavel com este substrato': '  -> gap NOT determinable with this substrate',
    '[!] No limite da busca (valor imposto, nao medido): ': '[!] At the search bound (value imposed, not measured): ',
    'Modo: ': 'Mode: ',
    'EXTRACAO de n/Egap/espessura por camada (ancorado)': 'EXTRACTION of n/Egap/thickness per layer (anchored)',
    'materiais fixos, so espessura': 'fixed materials, thickness only',
    'Rugosidade/nao-uniformidade extraida: ': 'Extracted roughness/non-uniformity: ',
    'CARACTERISTICAS DE CADA CAMADA (topo -> substrato):': 'PROPERTIES OF EACH LAYER (top -> substrate):',
    '   [!] encostou no limite — baixa confianca': '   [!] hit the bound - low confidence',
    '    espessura = ': '    thickness = ',
    '    escala de indice (n_scale) = ': '    index scale (n_scale) = ',
    '(* / [!] = parametro no limite permitido; leia como estimativa)':
        '(* / [!] = parameter at the allowed bound; read as an estimate)',
    'ERRO no ajuste: ': 'ERROR in the fit: ',
    'Modelo configurado: ': 'Configured model: ', ' travados)': ' locked)',
    'Configure um modelo antes (Outras ferramentas -> Configurar modelo / travar parametros).':
        'Configure a model first (Other tools -> Configure model / lock parameters).',
    'Todos os parametros estao travados: nao ha nada para ajustar. Destrave pelo menos um em "Configurar modelo / travar parametros".':
        'All parameters are locked: there is nothing to fit. Unlock at least one in "Configure model / lock parameters".',
    'ajuste manual...': 'manual fit...',
    'erro no ajuste manual (veja o registro)': 'error in the manual fit (see the log)',
    'Faca um ajuste primeiro (monocamada ou empilhamento). O mapa de erro explora o espaco de parametros em torno do ajuste.':
        'Run a fit first (single layer or stack). The error map explores the parameter space around the fit.',
    'O ajuste atual nao tem parametros que o mapa de erro consiga usar.':
        'The current fit has no parameters the error map can use.',
    'Materiais do empilhamento nao encontrados na biblioteca: ': 'Stack materials not found in the library: ',
    'escala de n': 'n scale', 'rugosidade (fracao de d)': 'roughness (fraction of d)',
    'Nao foi possivel desenhar o grafico: ': 'Could not draw the plot: ',
    'Rode um ajuste antes de exportar.': 'Run a fit before exporting.',
    'Salvar dados': 'Save data', 'Salvar grafico': 'Save plot',
    'Dados exportados: ': 'Data exported: ',
    'Resumo com incerteza exportado: ': 'Summary with uncertainties exported: ',
    'Resumo JSON nao exportado': 'JSON summary not exported', 'Grafico exportado: ': 'Plot exported: ',
    'SACFFM - erro inesperado': 'SACFFM - unexpected error',
    'O programa continua aberto. Detalhes:': 'The program is still open. Details:',
    'Modelo: ': 'Model: ',
    'Camada ': 'Layer ',
    # mapa de erro
    'Espessura (nm)': 'Thickness (nm)',
    'permissiv_fundo (~n^2)': 'eps_inf (~n^2)',
    'A (oscilador)': 'A (oscillator)',
    'RMS borda (350-460)': 'RMS edge (350-460)',
    'RMS visivel (460-750)': 'RMS visible (460-750)',
    'O ajuste tem menos de dois parametros para mapear.': 'The fit has fewer than two parameters to map.',
    'Eixos e faixa': 'Axes and range', 'Eixo X:': 'X axis:', 'Eixo Y:': 'Y axis:',
    'Faixas automaticas': 'Automatic ranges', 'Gerar mapa': 'Compute map',
    'Metrica:': 'Metric:', 'Pontos:': 'Points:',
    'Rode o ajuste, escolha dois parametros e gere o mapa.': 'Run the fit, pick two parameters and compute the map.',
    'Exportar figura (.png)': 'Export figure (.png)', 'Exportar grid (.csv)': 'Export grid (.csv)',
    'Escolha dois parametros diferentes.': 'Choose two different parameters.',
    'Nenhum ponto da faixa escolhida pode ser calculado. Use "Faixas automaticas" ou estreite a faixa.':
        'No point of the chosen range could be computed. Use "Automatic ranges" or narrow the range.',
    'Minimo do grid: ': 'Grid minimum: ',
    'Se a estrela nao esta no minimo, o ajuste pode estar num minimo local. ':
        'If the star is not at the minimum, the fit may be in a local minimum. ',
    'Vale diagonal = parametros correlacionados; vale largo = mal determinado.':
        'Diagonal valley = correlated parameters; wide valley = poorly determined.',
    'Salvar figura': 'Save figure', 'Salvar grid': 'Save grid',
    # laboratorio virtual
    'Laboratório Virtual de Materiais': 'Virtual Materials Lab',
    '1. Escolha o Modelo Físico': '1. Choose the physical model',
    '2. Ajuste os Parâmetros': '2. Adjust the parameters',
    '3. Ações': '3. Actions',
    'Salvar Dados Simulados (.csv)': 'Save simulated data (.csv)',
    'Transmissão Simulada (%)': 'Simulated transmittance (%)',
    'Índice de Refração (n, k)': 'Refractive index (n, k)',
    'Coeficiente de Absorção': 'Absorption coefficient',
    'Constantes (n, k)': 'Constants (n, k)',
    'n (Índice)': 'n (index)', 'k (Extinção)': 'k (extinction)',
    'Erro simulador: ': 'Simulator error: ', 'Dados salvos.': 'Data saved.', 'Falha: ': 'Failed: ',
    # editor de camada
    'Editor de Camada': 'Layer Editor',
    'Escolha o Tipo de Camada:': 'Choose the layer type:',
    '    MODELOS    ': '    MODELS    ',
    '--- MATERIAIS CONHECIDOS (PRESETS) ---': '--- KNOWN MATERIALS (PRESETS) ---',
    'Marque Lock para travar um parametro e excluí-lo da otimizacao.':
        'Check Lock to fix a parameter and exclude it from the optimization.',
    'Parâmetros (Valores Iniciais, Limites e Trava)': 'Parameters (initial values, bounds and lock)',
    'Travar Todos': 'Lock all', 'Destravar Todos': 'Unlock all',
    'Parâmetro': 'Parameter', 'Valor Inicial': 'Initial value', 'Mínimo': 'Minimum',
    'Máximo': 'Maximum', 'Travar': 'Lock',
    'mantém este valor fixo durante a otimizacao.': 'keeps this value fixed during the optimization.',
    'Erro de Valor': 'Value error',
    'Preencha todos os campos com números válidos (use ponto ou vírgula).':
        'Fill all fields with valid numbers (decimal point or comma).',
    'Erro desconhecido: ': 'Unknown error: ',
    'Salvar': 'Save', 'Cancelar': 'Cancel', 'Aplicar': 'Apply', 'Fechar': 'Close',
    'Resolucao:': 'Resolution:', 'Calculo': 'Computation', 'Exportar': 'Export',
    'Transmissão': 'Transmittance', 'Absorção': 'Absorption', 'Confirmar': 'OK',
    'Drude-Lorentz (Metal/Condutor)': 'Drude-Lorentz (metal/conductor)',
    'Vidro (BK7)': 'Glass (BK7)', 'SiN (Nitreto de Silício)': 'SiN (silicon nitride)',
    'ZnO (Óxido de Zinco)': 'ZnO (zinc oxide)', 'TiO2 (Rutilo)': 'TiO2 (rutile)',
    'Info': 'Info',
    # ajuda
    'Guia Passo a Passo - Como usar o Software': 'User guide',
    'Entendi, fechar ajuda!': 'Close',
    # --- mensagens do motor (registro e linha de comando)
    'Pre-analise sem franjas (filme fino): ': 'Pre-analysis without fringes (thin film): ',
    'Pre-analise: ': 'Pre-analysis: ', ', d em [': ', d in [',
    'Busca global (evolucao diferencial)...': 'Global search (differential evolution)...',
    'Refino local (TRF)...': 'Local refinement (TRF)...',
    'Concluido. ': 'Done. ',
    'gradiente de indice: falhou': 'index gradient: failed',
    'gradiente de indice: sem ganho': 'index gradient: no gain',
    'filme tratado como homogeneo': 'film treated as homogeneous',
    'gradiente de indice adotado: n varia ': 'index gradient adopted: n changes by ',
    ' % do topo a base; ': ' % from top to bottom; ',
    '(n, k relatados = media na espessura)': '(reported n, k = average over the thickness)',
    ': falhou (': ': failed (',
    'O gap esta no corte do substrato': 'The gap is at the substrate cut-off',
    'o substrato nao deixa passar luz ali, entao o gap NAO e determinavel com este substrato (valor e limite inferior). Use quartzo/safira para medi-lo.':
        'the substrate transmits no light there, so the gap is NOT determinable with this substrate (the value is a lower bound). Use quartz or sapphire to measure it.',
    'incerteza: nao calculada': 'uncertainty: not computed',
    'Encostaram no limite da busca (valor imposto pela faixa, nao medido): ':
        'At the search bound (value imposed by the range, not measured): ',
    'Melhor modelo: ': 'Best model: ',
    ' | Egap de ': ' | Egap from ',
    'Egap Tauc direto=': 'Tauc gap direct=',
    'Franjas: ': 'Fringes: ', ' extremos, ': ' extrema, ',
    ' -> usado como restricao da espessura optica total': ' -> used as a constraint on the total optical thickness',
    'Ajustando ': 'Fitting ', ' camada(s) — ': ' layer(s) - ',
    'extraindo n/Egap/espessura (ancorado)': 'extracting n/Egap/thickness (anchored)',
    'so espessura (+indice)': 'thickness only (+index)',
    'Empilhamento: ': 'Stack: ', 'rugosidade=': 'roughness=',
    'e fina demais para o espectro determinar seu indice e gap (espessura optica < lambda/8).':
        'is too thin for the spectrum to determine its index and gap (optical thickness < lambda/8).',
    'Testando SEM ajuste fino de indice...': 'Testing WITHOUT index fine-tuning...',
    'Testando COM ajuste fino de indice...': 'Testing WITH index fine-tuning...',
    'Incerteza estatistica (1 sigma, residuos correlacionados: fator ':
        'Statistical uncertainty (1 sigma, correlated residuals: factor ',
    'SVD do Jacobiano: numero de condicao ': 'Jacobian SVD: condition number ',
    'a direcao menos determinada envolve ': 'the least determined direction involves ',
    'correlacao d1-d2 = ': 'correlation d1-d2 = ',
    'direcao mais mole das espessuras: ': 'softest direction of the thicknesses: ',
    'Incerteza estatistica': 'Statistical uncertainty',
    'fator de correlacao ': 'correlation factor ',
    # interface durante o ajuste (avisos, barra de progresso, fechar a janela)
    'AJUSTANDO...': 'FITTING...', 'ajustando... ': 'fitting... ',
    ' so pode ser feito depois que o ajuste em andamento terminar.':
        ' can only be done after the running fit finishes.',
    'Acompanhe pela barra de progresso no painel "4. Ajuste" e tente de novo quando ela sumir.':
        'Follow the progress bar in panel "4. Fit" and try again when it disappears.',
    'Um novo ajuste': 'A new fit', 'Configurar o modelo': 'Configuring the model',
    'O ajuste manual': 'The manual fit', 'O mapa de erro': 'The error map',
    'Exportar os dados': 'Exporting the data', 'Salvar na biblioteca': 'Saving to the library',
    'Ajuste em andamento': 'Fit in progress',
    'Ha um ajuste em andamento. Se carregar ': 'A fit is running. If you load ',
    'outro filme': 'another film', 'outro substrato': 'another substrate',
    ' agora, o resultado desse ajuste sera descartado quando ele terminar.':
        ' now, the result of that fit will be discarded when it finishes.',
    'Carregar mesmo assim?': 'Load anyway?',
    'Ha um ajuste em andamento e ele sera perdido se a janela for fechada.':
        'A fit is running and it will be lost if the window is closed.',
    'Fechar mesmo assim?': 'Close anyway?',
    # biblioteca de camadas, cadastro de monocamada e guia de inicio
    '-- Monocamadas medidas (LPP e cadastradas) --': '-- Measured single layers (LPP and registered) --',
    '-- Banco de dados (Horiba DeltaPsi2) --': '-- Database (Horiba DeltaPsi2) --',
    'Cadastrar nova camada (monocamada medida)': 'Register new layer (measured single layer)',
    'Ajusta o espectro de uma monocamada que voce mediu e guarda o material na lista, em "Monocamadas medidas".':
        'Fits the spectrum of a single layer you measured and keeps the material in the list, under "Measured single layers".',
    'Cadastrar uma nova camada': 'Registering a new layer',
    'Cadastrar nova camada': 'Register new layer',
    'Cadastre aqui uma monocamada que voce mediu: um filme de um so material sobre o substrato, depositado nas mesmas condicoes das amostras que vai analisar. O programa ajusta o espectro e guarda o indice (n, k) e o gap desse material. Depois ele aparece na lista do empilhamento, em "Monocamadas medidas".':
        'Register here a single layer you measured: a film of one material on the substrate, deposited under the same conditions as the samples you will analyse. The program fits the spectrum and keeps the index (n, k) and the band gap of that material. It then shows up in the stack list, under "Measured single layers".',
    '1. Nome da camada': '1. Layer name', '2. Espectros medidos': '2. Measured spectra',
    '3. Ajuste': '3. Fit',
    'ex.: ZnO sputtering 100 W': 'e.g. ZnO sputtering 100 W',
    'Carregar monocamada (.csv)': 'Load single layer (.csv)',
    'Carregar substrato nu (.csv)': 'Load bare substrate (.csv)',
    'Sem substrato medido, n do substrato =': 'Without a measured substrate, substrate n =',
    'Use o espectro do substrato nu sempre que tiver: o programa tira dele o indice e a absorcao do vidro. Se o arquivo da monocamada tiver uma 3a coluna, ela e usada como substrato.':
        'Use the bare substrate spectrum whenever you have it: the program takes the glass index and absorption from it. If the single-layer file has a 3rd column, it is used as the substrate.',
    'carregue a monocamada e clique AJUSTAR': 'load the single layer and click FIT',
    'pronto para ajustar': 'ready to fit',
    'Abrir monocamada': 'Open single layer',
    'O ajuste desta monocamada ainda esta rodando.': 'The fit of this single layer is still running.',
    'Carregue o espectro da monocamada primeiro.': 'Load the single-layer spectrum first.',
    'Cadastro de camada: ajustando ': 'Layer registration: fitting ',
    'Cadastro de camada: ': 'Layer registration: ',
    'o ajuste nao gerou um modelo para guardar': 'the fit did not produce a model to keep',
    'concluido: confira o grafico e clique Salvar na biblioteca': 'done: check the plot and click Save to library',
    'erro no ajuste': 'fit error', 'erro (RMS)': 'error (RMS)', 'modelo': 'model',
    'ERRO no ajuste do cadastro: ': 'ERROR in the registration fit: ',
    'O ajuste da monocamada falhou. Detalhes no registro da janela principal.':
        'The single-layer fit failed. Details in the log of the main window.',
    'Faca o ajuste da monocamada antes de salvar.': 'Fit the single layer before saving.',
    'Camada ja cadastrada': 'Layer already registered',
    'Ja existe uma camada cadastrada com o nome ': 'There is already a registered layer named ',
    'Substituir pela nova medida?': 'Replace it with the new measurement?',
    'Ajuste ruim': 'Poor fit',
    'O ajuste ficou com erro de ': 'The fit has an error of ',
    'Uma camada mal ajustada vai dar empilhamentos errados.': 'A poorly fitted layer will give wrong stacks.',
    'Salvar mesmo assim?': 'Save anyway?',
    'Nao foi possivel gravar a biblioteca:': 'Could not write the library:',
    ' foi cadastrada e ja aparece na lista do empilhamento, em "Monocamadas medidas".':
        ' was registered and already shows up in the stack list, under "Measured single layers".',
    'A camada ': 'The layer ', 'Camada ': 'Layer ',
    ' cadastrada na biblioteca (': ' registered in the library (',
    'O ajuste desta monocamada ainda esta rodando e nao pode ser interrompido. Feche a janela quando a barra de progresso sumir.':
        'The fit of this single layer is still running and cannot be interrupted. Close the window when the progress bar disappears.',
    'Digite um nome para a camada.': 'Type a name for the layer.',
    'O nome pode ter no maximo ': 'The name can have at most ', ' caracteres.': ' characters.',
    'Ja existe uma camada cadastrada com o nome': 'There is already a registered layer named',
    ' ja e um material do ': ' is already a material of the ',
    'banco de dados.': 'database.', 'laboratorio.': 'laboratory.',
    ' Escolha outro nome.': ' Choose another name.',
    'O ajuste nao tem um modelo de monocamada para guardar.': 'The fit has no single-layer model to keep.',
    ': n e k de referencia do banco de dados. Um filme depositado no laboratorio pode ser diferente; se tiver uma monocamada medida do material, cadastre-a e use-a.':
        ': reference n and k from the database. A film deposited in the lab may differ; if you have a measured single layer of the material, register it and use it.',
    'a tabela tem k = 0 em toda a faixa (sem borda de absorcao): vale so na regiao transparente do material':
        'the table has k = 0 over the whole range (no absorption edge): valid only in the transparent region of the material',
    'Guia de inicio': 'Getting started', 'Nao mostrar novamente': 'Do not show again',
    'Comecar': 'Start',
}
FRASES.update(MODELOS)

_PADRAO = None
_LETRA = 'A-Za-z\u00c0-\u00ff_'


def _padrao():
    """Uma unica expressao com todas as frases (mais longas primeiro), aplicada
    numa passada so: o texto ja traduzido nao e traduzido de novo. Frases que
    comecam/terminam em letra so casam com a palavra inteira."""
    global _PADRAO
    if _PADRAO is None:
        partes = []
        for k in sorted(FRASES, key=len, reverse=True):
            p = re.escape(k)
            if re.match(f'[{_LETRA}]', k[0]):
                p = f'(?<![{_LETRA}])' + p
            if re.match(f'[{_LETRA}]', k[-1]):
                p = p + f'(?![{_LETRA}])'
            partes.append(p)
        _PADRAO = re.compile('|'.join(partes))
    return _PADRAO


def tr(texto):
    """Traduz o texto para o idioma ativo (nada muda em portugues)."""
    if idioma() != 'en' or not isinstance(texto, str) or not texto:
        return texto
    s = FRASES.get(texto)
    if s is not None:
        return s
    return _padrao().sub(lambda m: FRASES[m.group(0)], texto)


def renomear(d):
    """Traduz as chaves de um dict de parametros/erros (saida da linha de comando)."""
    return {PARAMETROS.get(k, k): v for k, v in d.items()}
