# Notas do projeto — SACFFM

> Arquivo de contexto para eu (Claude) me situar rapidamente em conversas futuras.
> Basta apontar este arquivo num próximo chat.

> **INSTRUÇÃO PERMANENTE PARA O CLAUDE:** Mantenha este arquivo atualizado.
> A cada mudança grande no código feita nesta conversa, adicione uma entrada nova
> na seção "Histórico de mudanças" (no final do arquivo), com data, o que mudou e por quê.
> O objetivo é que o Miguel possa trocar de chat a qualquer momento e o novo chat
> entenda o estado atual e o histórico do projeto só lendo este arquivo.
>
> **SEMPRE que criar uma versão nova (conjunto de mudanças pronto para commit),
> fornecer ao Miguel um "summary de push"**: um título curto + descrição em
> tópicos, pronto para colar no GitHub Desktop. Ele faz commit + push manualmente.

## O projeto

- **Nome do repositório:** SACFFM (privado no GitHub).
- **Tipo:** projeto Python com interface gráfica (pasta `ProjetoMulticamadaV2`).
- **Estrutura principal:** `core/`, `data/`, `gui/`, `workers/`, e `main.py` (arquivo de entrada).

## Onde ficam as coisas

- **Pasta de trabalho oficial (usar esta):** `C:\Users\Miguel\Documents\GITHUB\SACFFM`
  - Foi clonada do GitHub e está conectada — é aqui que o commit/push funciona.
- **Pasta antiga (desconectada, pode ignorar/apagar):** `C:\Users\Miguel\Documents\VersãoRecenteICLPP\ProjetoMulticamadaV2`

## Como eu envio mudanças pro GitHub (fluxo definido)

Uso o **GitHub Desktop** (app com botões, sem terminal). Sempre que mudar o código:

1. Abrir o GitHub Desktop.
2. Escrever um resumo curto da mudança na caixa embaixo à esquerda.
3. Clicar em **Commit to main**.
4. Clicar em **Push origin** (no topo).

## Decisões e configurações já feitas

- **Repositório é privado** — só eu vejo. (Para conferir/mudar: GitHub → Settings → General → Change visibility.)
- **`.gitignore` já configurado** — ignora automaticamente: `__pycache__`, ambientes virtuais (`venv`, `.venv`), pastas de build, a pasta `data/Downloads/` e arquivos de mídia grandes (`.mkv`, `.mp4`, `.avi`).
- **Cache do Python (`__pycache__`) já foi removido** do repositório.

## Coisas que NÃO devem subir pro GitHub

- Cache do Python (`__pycache__`) — já coberto pelo `.gitignore`.
- Arquivos grandes de mídia / a pasta `data/Downloads/` (tinha um arquivo de filme `.mkv` lá) — já coberto pelo `.gitignore`.
- Qualquer senha, chave ou token — nunca colocar direto no código.

## Limitações técnicas conhecidas

- O ambiente do Claude **não consegue rodar git direto** nas pastas do Windows (o "mount" corrompe os arquivos internos do git). Por isso os commits/push são feitos por mim pelo **GitHub Desktop**, não pelo Claude.
- Não existe (por enquanto) um conector oficial do GitHub para o Claude dar push sozinho.

## Como o Claude ajuda neste projeto

- Preparar/editar arquivos na pasta `SACFFM` (código, `.gitignore`, etc.).
- Depois eu (Miguel) faço commit + push pelo GitHub Desktop.

## Histórico de mudanças

> Entrada mais recente em cima. Formato: **data — o que mudou (e por quê).**

### 2026-10-30 — Guia de inicio, cadastro de monocamada, banco de dados e pacote para Windows
- `gui/guia_inicial.py`: guia de inicio ao abrir o programa (banner do LPP, texto simples, caixa
  "Nao mostrar novamente"); reabre em Outras ferramentas > Guia de inicio.
- `gui/cadastro_camada.py`: botao "Cadastrar nova camada" no painel 3. Carrega a medida de uma
  monocamada (e o substrato), ajusta, mostra o grafico e salva com um nome. Durante o ajuste a
  janela trava os arquivos, mostra a barra e nao fecha; a janela principal pede para aguardar.
- `core/biblioteca.py`: camadas em dois grupos no seletor: monocamadas medidas (LPP +
  cadastradas, estas em %APPDATA%/SACFFM/biblioteca_usuario.json) e banco de dados
  (`data/banco_horiba.json`, 89 materiais da biblioteca do DeltaPsi2/Horiba, gerado por
  `data/ferramentas/gerar_banco_horiba.py`). Nomes validados, substituir pergunta, arquivo
  corrompido e guardado como .corrompido.
- `core/motor_multicamada.py`: camadas com n, k tabelados (`_indice_tabela`, Egap desloca a
  tabela); material sem Egap mostra "-" (antes mostrava 3,600).
- `empacotamento/portatil/`: `montar_portatil.py` gera SACFFM_<versao>_Windows.zip com Python
  3.13 e as bibliotecas; o usuario extrai e roda INSTALAR.bat (sem internet nem administrador).
- Testes: `testes/test_biblioteca.py` (6) e cenarios `cadastro` e `cadastro_durante_ajuste` no robo.

### 2026-10-30 — Interface durante o ajuste: avisos, travas e barra de progresso
Teste pedido pelo Miguel: usar todas as funcoes com um ajuste rodando. Nada quebrava, mas
o "Configurar modelo" feito durante o ajuste era apagado sem aviso quando o ajuste
terminava (o fim do ajuste troca o modelo pelo vencedor), e exportar, mapa de erro e
biblioteca agiam sobre o resultado anterior enquanto o novo ainda rodava.
- `gui/analisador_novo.py`: durante o ajuste, configurar modelo, ajuste manual, mapa de erro,
  exportar dados e salvar na biblioteca mostram "Aguarde ... depois que o ajuste terminar" (OK).
  Substrato, tipo de amostra e empilhamento ficam travados. Carregar filme/substrato e fechar
  a janela pedem confirmacao (Sim/Nao). O botao mostra "AJUSTANDO..." e uma barra mostra a
  porcentagem e o tempo decorrido (no ajuste manual, barra ocupada sem porcentagem).
- `core/motor_ajuste.py`, `core/motor_multicamada.py`: parametro `progresso` (fracao 0-1)
  e sinal `progresso` nos workers. Nao muda o resultado (S_0_60 continua 252 nm).
- `analisador.py`: se a janela for fechada no meio de um ajuste, o programa sai direto.
- `testes/estresse/robo.py`: cenarios `tudo_durante_ajuste` e `forcar_simultaneo`.
- Juntada a versao da tarde: `cli.py`, interface em ingles com opcao de portugues
  (`core/idioma.py`, `gui/idioma_qt.py`), `core/leitura.py` (CSV com ponto e virgula e
  virgula decimal), `core/saida.py` (resumo JSON ao exportar), `testes/test_cli_idioma.py`.
  O guia de ajuda reescrito manteve os titulos e o botao no azul do LPP.

### 2026-10-30 — Cores: ajuda no azul do LPP, botao do Lab Virtual sem cor
- `gui/help_dialog.py`: todos os titulos (antes azul, vermelho, verde e cinza) e o botao
  "Entendi, fechar ajuda!" passam a usar um so azul, AZUL_LPP = #1F3A5F (o mesmo do guia).
- `gui/simulator.py`: o botao "Salvar Dados Simulados (.csv)" perdeu o fundo ciano e o texto
  verde-escuro; fica no estilo padrao (so negrito e espacamento).

### 2026-10-30 — Correcao da reflexao na face de tras + incerteza por parametro + testes
- Correcao no modelo direto (`core/motor_ajuste.py`, `core/motor_multicamada.py`, `core/physics.py`, `core/substrato.py`): a reflexao de volta pela face de tras do substrato usava a refletancia da pilha vista do AR; o certo e a vista do SUBSTRATO (difere quando o filme absorve). Erro de ate 0,28 %T perto da borda. Agora bate com o pacote independente `tmm` em 1e-15. Monocamadas sem mudanca; empilhamentos mudaram no maximo 0,01 no RMS e 3 nm na espessura.
- Busca global da monocamada com 3 sementes por modelo (`N_SEMENTES`).
- Novo `core/incerteza.py`: covariancia e SVD do Jacobiano no ponto de ajuste; incerteza de d, n(633) e Egap de Tauc (monocamada) e das espessuras (empilhamento), escritas no log.
- Novos `testes/` (pytest, 8 testes: casos analiticos, comparacao com tmm e Kramers-Kronig) e `verificacao/` (scripts das analises do artigo).

### 2026-10-29 — Mapa de erro funciona em EMPILHAMENTO e em qualquer modelo + 2 bugs da GUI
Bug relatado pelo Miguel: com amostra multicamada, depois do ajuste, "Mapa de Erro" respondia
"Rode o AJUSTE AUTOMATICO primeiro". Causa: `abrir_mapa_erro` so aceitava resultado de
monocamada com `permissiv_fundo` (Tauc-Lorentz). O resultado do empilhamento nao tem `params`,
entao era sempre recusado; o mesmo acontecia na monocamada quando o vencedor era Cauchy ou
Wemple, e no ajuste manual com modelo sem `permissiv_fundo`.
- `gui/mapa_erro.py`: o dialogo aceita qualquer conjunto de parametros. Recebe opcionalmente
  `simulador` (funcao T(p)) e `rotulos`. Lista no combo todos os parametros numericos do
  ajuste; eixos padrao escolhidos pelo nome (espessura x Egap na mono, d1 x d2 no
  empilhamento); trocar o parametro de um eixo recalcula a faixa; faixa automatica vale para
  valores negativos (B, C do Cauchy), escala de n, rugosidade e grad_n.
- `gui/analisador_novo.py`: `abrir_mapa_erro` trata os dois casos. Empilhamento: parametros
  d1..dN, escala de n, Egap por camada (se extraido) e rugosidade, com T calculado pelo mesmo
  `_tmm` do motor multicamada. Ajuste manual: guarda `_modelo` nos parametros (antes o mapa
  calculava Tauc-Lorentz com parametros de Cauchy).
- `core/motor_multicamada.py`: o resultado guarda `mats` (materiais usados). Resultado antigo
  sem `mats` cai na busca pelo nome na biblioteca. Nao muda nenhum numero do ajuste.
- Bug 2: carregar um filme novo com um ajuste antigo na tela dava "Falha ao ler o filme"
  (na vista Residuo) e desenhava o ajuste velho sobre o dado novo; o mapa usava o ajuste velho.
  Agora carregar filme limpa o resultado.
- Bug 3: depois de monocamada -> empilhamento, o campo "Egap Tauc direto" continuava com o
  valor da monocamada. Agora mostra "-" (o gap por camada fica no campo Egap).
Teste completo (motor completo, sem orcamento reduzido): 10 mono + 8 empilhamentos iguais a
rodada R6 (mesmos numeros). Teste de fumaca da GUI (todos os botoes/fluxos) sem excecoes.

### 2026-10-29 — Codigo comentado, README e licenca MIT
- Subida da versao atual completa (inclui `core/franjas.py`, `core/substrato.py`, `core/preprocess.py`, `requirements.txt`, `abrir_SACFFM.bat`, a biblioteca antiga da serie 60 W e `main_antigo.py`, que nao estavam no ultimo commit).
- Todos os modulos, classes e funcoes ganharam docstring em portugues explicando o papel de cada um. Nenhuma linha de logica mudou: o AST de cada arquivo, sem as docstrings, e identico ao original.
- `README.md` reescrito (o que o programa faz, como rodar, estrutura do codigo) e licenca MIT adicionada em `LICENSE`.
- Teste rapido apos a mudanca: S_0_60 com vidro deu Tauc-Lorentz, d = 252 nm, Egap = 3,08 eV, RMS 0,38 %T (igual a rodada anterior).

### 2026-07-17 — Importador robusto (aceita todos os formatos) + teste final de tudo
- **Importador (carregar_csv em gui/analisador_novo.py):** agora aceita os 5
  formatos usados: `;`+virgula-decimal sem cabecalho (S_*.csv); virgula+ponto com
  cabecalho de texto (vidro/TM36); ENERGIA (eV) com 3 colunas (multicamadas);
  eV multicoluna (gabaritos _curvas.txt). Correcao chave: detecta coluna x em eV
  (max < 50) e converte para nm (1239.84/E). Testado nos 5 formatos: todos caem
  em 190-1100nm corretamente.
- **Teste final de TODAS as amostras** (18): 10 monocamadas (S_*) com o auto
  multi-modelo -> RMS 1.0-2.7% (media ~1.6%), modelo escolhido automaticamente
  (Tauc-Lorentz na maioria, Cauchy nas finas/transparentes). 8 multicamadas
  (TM79-89) com as receitas -> RMS 5-9% (biblioteca NAO calibrada; espessuras
  batem nos limites). Graficos + resumos em
  VersaoRecenteICLPP/teste_final_todas_amostras/.
- Conclusao: monocamadas otimas; multicamadas so ficarao boas apos calibrar a
  biblioteca de materiais (proximo passo pendente).

### 2026-07-17 — Biblioteca CALIBRADA a partir das monocamadas (multicamadas melhoram muito)
Calibrei data/biblioteca_materiais.json ajustando as monocamadas de referencia
(GaN=S_0_60, AlGaN_Al50=S_50_60, AlGaN_Al75=S_75_60, AlGaN_Al100=S_100_60, todas
60min) com Tauc-Lorentz e guardando os params. Egap fisico (3.50 GaN -> 3.96
Al100), n cai com Al (2.37 -> 2.21). Re-rodando as multicamadas com a biblioteca
CALIBRADA (antes -> depois): TM80 6.7->2.2%, TM81 8.1->2.7%, TM85 7.4->3.9%,
TM86 9.2->2.5%, TM87 7.1->2.1%, TM79 8.5->5.4%, TM89 8.7->5.5%. Espessuras
deixaram de bater nos limites; os fits passaram a seguir as franjas. As de 2-3
camadas ficaram boas (2-4%); TM79 e TM89 (4 camadas) ainda sao as mais dificeis.
Nomes dos materiais na biblioteca agora: GaN, AlGaN_Al50, AlGaN_Al75, AlGaN_Al100.
Graficos em VersaoRecenteICLPP/teste_final_todas_amostras/multicamadas_calibrado/.

### 2026-07-17 — Resultados POR CAMADA na GUI (n, k, Egap de cada camada)
Antes, no ajuste de empilhamento a secao Resultados so mostrava as espessuras
juntas e deixava n e Egap como '-'. Agora (gui/analisador_novo.py):
- campo "n (633 nm)": mostra o n de CADA camada, ex. "2.37 / 2.23";
- campo "Egap (eV)": Egap de CADA camada (lido da biblioteca), ex. "3.503 / 3.887";
- botao "+ Mostrar todos os parametros": lista por camada espessura, n@633,
  k@633, Egap e o fator de ajuste fino n_scale.
Novos metodos: _egap_biblioteca(nome), _n_por_camada(r) (interpola camadas_nk@633).
OBS p/ o usuario: se so aparece 1 n e 1 espessura, o checkbox "Amostra
desconhecida" esta marcado -> roda como 1 camada (ajuste automatico). Para extrair
caracteristica de cada camada, DESMARCAR e montar o empilhamento (materiais+ordem).
OBS composicao: TM85 foi rodada como GaN + AlGaN_Al75 (nomes da biblioteca sao a
receita, nao a composicao medida Al0.24) -> confirmar mapeamento receita->composicao.

### 2026-07-17 — Re-teste completo pos-calibracao (10 mono + 8 multi) em pasta a parte
Rodei TODAS as amostras com a biblioteca calibrada. Saida em
VersaoRecenteICLPP/teste_pos_calibracao/ (mono_*.png, multi_*.png, 2 paineis,
resumo_monocamadas.csv, resumo_multicamadas.csv).
Monocamadas (auto Cauchy/Tauc/Wemple) RMS total: S_0_60 1.46, S_50_30 2.69,
S_50_60 1.16, S_50_90 1.27, S_75_30 2.11, S_75_60 1.00, S_75_90 3.17,
S_100_30 1.55, S_100_60 1.00, S_100_90 2.31 %T (medias ~1.7%).
Multicamadas (biblioteca calibrada) RMS total: TM88 1.6, TM87 2.1, TM80 2.2,
TM86 2.5, TM81 2.7, TM85 3.9, TM79 5.4, TM89 5.5 %T. Resumo multi agora traz
n@633 por camada. Stacks usados: TM79/80/81/85/86/88 = GaN+AlGaN_Al75;
TM87 = GaN+AlGaN_Al50+AlGaN_Al75; TM89 = GaN+AlGaN_Al75+AlGaN_Al50+AlGaN_Al75.
Substrato = vidro n=1.51 constante (decisao do usuario: descartar vidro.csv medido).
NOTA tecnica: o mount do sandbox trunca arquivos recem-editados; o teste foi
rodado com copias nativas dos motores (identicas ao repo) -> resultados batem
com o run calibrado anterior.

### 2026-07-17 — EXTRACAO de n/Egap/espessura por camada (multicamada) — ancorada
Antes: no ajuste multicamada o Egap e o n(lam) eram TRAVADOS na biblioteca; so a
espessura (+ escala de indice +-12%) era ajustada. O Egap "saia" igual ao
gabarito porque era imposto, nao medido.
Agora (core/motor_multicamada.py): novo modo extrair_material=True (PADRAO) deixa
LIVRES, por camada: espessura, escala de indice e Egap — porem ANCORADOS por
regularizacao (penaliza desvio do valor de referencia: DELTA_EGAP=0.30eV,
SIG_EGAP=0.15, WIN_NSCALE=0.12, W_REG=0.10). Evita a degenerescencia.
O motor agora retorna 'egaps' (extraido por camada), 'egaps_ref' e 'no_limite'
(flag de parametro que encostou no limite = baixa confianca).
GUI (analisador_novo.py): campos Egap e n mostram o valor EXTRAIDO por camada;
'*' marca camada que encostou no limite; o expandir detalha Egap extraido vs ref
e escala de indice. Worker usa extrair_material=True por padrao.
Validacao headless: TM85 (2 cam) RMS 3.9->3.4%, Egap GaN 3.475 (ref 3.503),
Al75 3.769 (ref 3.887); TM89 (4 cam) RMS 5.5->5.05%, Egaps 3.26-4.04 fisicos.
GaN ainda tende ao piso de indice (n633~2.1 vs 2.38 mono) -> sinal real de que o
GaN nas heteroestruturas quer indice menor (composicao/troca com espessura).
Confiavel p/ 1-2 camadas; 3-4 sao estimativas (materiais repetidos = degenerado).

### 2026-07-17 — Correcao da absorcao (Urbach) + teste completo com gabarito
PARA O RELATORIO. Diagnostico: o grafico de absorcao alpha estava estranho
(upturn no UV, subindo a 190nm). Causa: a cauda de Urbach somava k_urbach
CONSTANTE acima do gap (min(exp,1)=1), gerando fundo espurio alpha~1/lam.

Comparacao dos 3 modelos de borda (medido no S_0_60, GUARDAR p/ relatorio):
  1. ANTIGO (k const. acima do gap): RMS ~1.5% MAS alpha com upturn (ERRADO).
  2. Urbach so-abaixo-do-gap (classico): alpha fisico, mas RMS piora p/ ~4.5%
     (Tauc-Lorentz sozinho nao reproduz a borda tao bem).
  3. Broadening SIMETRICO k+=ku*exp(-|E-Egap|/Eu): alpha fisico (sem upturn) E
     RMS ~1.5% (recupera o ajuste). >>> ESCOLHIDO. Aplicado nos 2 motores.

Teste completo (substrato = vidro n=1.51 em tudo, "usando o software"):
MODOS: S_* e AlGaN-ref rodadas em modo DESCONHECIDO (1 camada, auto
Cauchy/Tauc/Wemple); TM79-89 em modo MULTICAMADA (extracao ancorada).
Saida: VersaoRecenteICLPP/teste_final_corrigido/ (T, n, alfa de cada amostra +
9 paineis + 3 resumos). Monocamadas S_* RMS 1.1-2.7% (otimas).
Multicamadas RMS: TM88 1.1, TM87 2.0, TM86 2.2, TM80 2.4, TM81 2.5, TM85 3.4,
TM79 4.9, TM89 5.4 %.

Comparacao com GABARITO (AlGaN-ref, param.txt tem h, gap, n, alfa):
- Espessura minha ~+7% sistematico vs gabarito (efeito do substrato n=1.51; o
  gabarito usa outro substrato) -> vies explicavel, NAO e bug.
- n meu ~0.14 ABAIXO do gabarito, mesma forma (mesmo motivo, substrato).
- Egap: quando o Tauc vence, bate bem (TM36 3.82 vs 3.74; TM44 3.55 vs 3.52;
  TM39 3.52 vs 3.37). PROBLEMA: em 6/10 o Cauchy vence (menor RMS) e NAO extrai
  Egap -> modo desconhecido sacrifica o bandgap quando Cauchy ajusta melhor.

ANOMALIAS ENCONTRADAS (para o relatorio):
- S_50_30 (mono, Cauchy): alpha/k EXPLODEM (~1e10) no UV. Cauchy nao tem gap e
  k cresce exponencial -> alpha/k so validos na regiao transparente.
- S_75_90 (mono, Tauc): n,k estranhos no UV extremo (k=2.6>n=1.0 a 190nm) —
  otimo local ruim; o fit de T e bom (2.1%) mas as constantes extrapoladas na
  borda sao suspeitas.
- TM43 (d=977 vs gab 749) e TM49 (d=1195 vs gab 784): ESPESSURA muito errada
  (erro de ordem de franja), franjas saem de fase no longo-lam, n nao-monotonico.
- TM44 (ref): spike de alpha ~1e6 na borda vs ~1e5 do gabarito -> sobre-
  ajuste/pico de Tauc exagerado. n tambem espeta a ~3.3.
- Cauchy (TM42/45/48): subestimam o pico do NIR e a absorcao real da borda.
- Multi TM79 e TM89: amplitude/fase das franjas erradas (degenerescencia de 4/
  muitas camadas) -> RMS ~5%. Demais multi boas.
- Multi: GaN alpha limpo; AlGaN ainda tem leve residuo de subida em <220nm
  (comportamento do proprio Tauc-Lorentz, nao mais o bug — brando).
- Geral: pico de n na borda as vezes exagerado (GaN chega a ~4.0) com um
  mergulho logo abaixo — artefato de dispersao anomala do Tauc-Lorentz no UV,
  fora da regiao das franjas (nao afeta o ajuste de T).

### 2026-07-17 — 2 FIXES (Cauchy/Egap + ordem de franja) + re-teste completo (v3)
PARA O RELATORIO. Saida: VersaoRecenteICLPP/teste_final_v3/ (T, n/k, alfa de
cada amostra + 9 paineis + 3 resumos).

FIX 1 — Cauchy "roubava" o Egap: no modo desconhecido, ajustar_auto agora
SEMPRE reporta o Egap de um modelo com gap (Tauc), mesmo quando o Cauchy vence
a curva de T (r['Egap_reportado'], r['egap_fonte']). RESULTADO: as 10 ref +
S_50_30 agora TEM Egap. Vs gabarito, diferenca de Egap quase toda em +-0.15 eV
(TM48 +0.004, TM44 +0.029, TM49 -0.035, TM36 +0.078; pior TM43 +0.267).
FUNCIONOU BEM.

FIX 2 — erro de ordem de franja (multi-start em espessura no _ajustar_modelo):
- TM49 CORRIGIDO: d 1195->842 (gab 784, +7%), passou de Cauchy p/ Tauc, Egap
  3.637 (gab 3.672), n voltou a ser monotonico, franjas casam ate 1100nm.
- TM43 NAO corrigido: continua d=977 (gab 749, +30%). Diagnostico (scan RMS x d
  na regiao transparente): d~=765 tem RMS MENOR (6.2 vs 9.4 @977), MAS o Cauchy
  com n LIVRE prefere 977 (ajusta n para compensar) -> degenerescencia real do
  Cauchy livre, nao um simples minimo local. Fica como caso residual conhecido.

Substrato = vidro n=1.51 em tudo (padrao do software). Efeito: espessura +7%
sistematica e n ~0.13 abaixo do gabarito (mesmo motivo). Vies explicavel.

ANALISE DE CADA GRAFICO (v3):
- Mono S_* T: todos otimos (1.1-2.7%). n,k fisicos. alfa fisico (borda no gap,
  decai). S_50_30 (Cauchy, filme fino 110nm): n bom (2.08) mas k/alfa EXPLODEM
  no UV extremo (Cauchy sem gap) -> eixo robusto so p/ leitura; usar Egap do
  Tauc (4.03). S_75_90: n,k estranhos no UV extremo (k>n a 190nm), otimo ruim.
- ref T: 1.1-3.3%, franjas seguidas. n ~0.13 < gabarito (substrato), forma
  ok. k~0 no visivel (bate). TM43 franjas fora de fase no longo-lam + n nao-
  monotonico (nao corrigido). TM42/45/48 (Cauchy) subestimam o pico do NIR.
- ref alfa vs gabarito: acompanha bem a borda na maioria. TM44 e TM49
  (Tauc) SUPER-estimam alfa na borda (~1-1.5e6 vs ~1-2e5 do gabarito) = pico de
  Tauc exagerado. Cauchy subestima a absorcao real (nao tem gap).
- Multi T: TM80/81/86/87/88 boas (1-2.5%); TM79 (4.9%) e TM89 (5.4%) com
  amplitude/fase de franja erradas (degenerescencia 4/muitas camadas).
- Multi n,k por camada: dispersao fisica; k mostra a borda de cada camada. GaN
  com pico de n exagerado (~4.0) na borda (artefato TL). AlGaN: leve residuo de
  alfa em <220nm (proprio TL, brando).

PENDENCIAS conhecidas p/ melhorar depois: (a) TM43 degenerescencia Cauchy-n;
(b) pico de alfa/n exagerado do Tauc na borda (TM44/TM49) — reduzir amplitude
do broadening ou limitar o pico do TL; (c) usar substrato correto p/ ref
removeria o vies de +7%/-0.13; (d) TM79/TM89 multicamada (4 camadas).

### 2026-07-17 — SOLUCOES GERAIS embutidas nos motores (nao remendos por amostra)
Objetivo: o problema nem chega ao usuario quando ele clica em "Ajustar".
Implementado em core/motor_ajuste.py (mono) e core/motor_multicamada.py (multi):

1) TETO FISICO DE k (K_MAX=2.5) no _indice dos dois motores: clip de k. Acima da
   borda o filme e opaco (T~0), entao nao afeta o ajuste; elimina alpha/k
   explodindo no UV (ex.: Cauchy do S_50_30 ia a ~1e10 -> agora limitado).
2) ANCORAGEM DO INDICE ao n do envelope (Swanepoel) no _ajustar_modelo: trava a
   base de indice (Cauchy A, Tauc permissiv_fundo) perto do n medido das franjas
   -> mata a degenerescencia n<->d que dava ordem de franja errada.
   RESULTADO: TM43 977nm -> 806nm (gab 749), virou Tauc, Egap 3.724 vs 3.742
   (quase exato), RMS 2.75->2.31%. Sem regressao: S_0_60 1.52%, TM36 3.29->2.79%.
   Tambem melhorou S_75_90 (2.09->1.42%) — sumiu o n,k estranho no UV.
3) PENALIZACAO SUAVE DE k (Occam, W_K=3e-4) no objetivo: entre ajustes
   equivalentes prefere a menor absorcao -> reduz o pico de alpha exagerado na
   borda (TM44/TM49). Limitacao fisica: onde T~0 o alpha e pouco restringido pela
   transmitancia (dado nao distingue 1e5 de 1e6); o teto+penalizacao o mantem
   fisico/limitado, mas cravar exige reflectancia. NAO e bug — e limite do dado.
4) (ja existiam) Egap SEMPRE de modelo com gap (Tauc) mesmo se Cauchy vence a
   curva; multi-start em espessura.

Multicamada: alem do teto-k, testei amarrar camadas de mesmo material (TM89):
piorou de leve o RMS (5.37->5.65) sem ganho -> NAO adotado. TM79/TM89 seguem
como degenerescencia inerente de 4 camadas (solucao real: fornecer espessuras
nominais do reator ou ajuste conjunto). Substrato do ref (+7%/-0.13) e
escolha de entrada do usuario, nao bug do motor.

Validacao das copias nativas (logica identica ao host, pois o mount trunca
arquivos editados) confirmou todos os itens acima sem regressao.

### 2026-07-17 — Re-teste completo v4 (motores corrigidos) end-to-end
Saida: VersaoRecenteICLPP/teste_final_v4/ (T, n/k, alfa de cada amostra + 9
paineis + 3 resumos). Todas 28 amostras nos modos respectivos.
MONO S_* 1.1-2.7% (todas boas). REF vs gabarito agora MUITO consistente:
espessura +5 a +9% (uniforme, so o vies de substrato) e TODAS tem Egap:
  TM35 Eg 4.073(gab3.911) | TM36 3.822(3.744) | TM38 4.006(3.871) |
  TM39 3.516(3.374) | TM42 4.067(4.159) | TM43 3.724(3.742) d806(gab749) |
  TM44 3.678(3.516) | TM45 4.361(4.186) | TM48 4.235(4.231) | TM49 3.637(3.672)
  d840(gab784). TM43 e TM49 (antes +30%/+52% e sem Egap) -> agora +7% e Egap
  quase exato = fixes funcionaram end-to-end.
MULTI: TM88 1.1 | TM87 2.0 | TM86 2.2 | TM80 2.4 | TM81 2.5 | TM85 3.4 |
  TM79 4.9 | TM89 5.4 %.
Analise das imagens (v4): mono T otimas; mono n/k fisicas (S_50_30 k no teto,
S_75_90 corrigido); mono alfa fisica/limitada. ref T franjas ok (TM43/TM49
sem mais desvio de fase); n ~0.13<gabarito (substrato), TM43/TM49 n monotonico
ok; alfa acompanha gabarito, so TM36/43/44/49 (Tauc) com pico de borda no teto
(~1e6 vs ~1e5 do gabarito = limite do dado, T saturado). Multi n/k por camada
fisicas (k mostra a borda); multi alfa fisica (GaN limpo). Residuais conhecidos:
pico de borda do Tauc (dado nao restringe), Cauchy/Wemple subestimam NIR de
TM42/45/48, degenerescencia TM79/TM89, vies de substrato do ref.

### 2026-07-17 — v5: solucoes GERAIS (material-agnosticas) p/ os residuais
Analise de generalidade (o software deve servir a QUALQUER material):
- REJEITADO piso de C_alarg (assume borda pouco abrupta = hipotese sobre o
  material). REJEITADO preferir Tauc (quebraria dieletrico transparente real,
  ex. SiO2, onde Cauchy e o correto e nao ha gap).
- ACEITO 1) MASCARA DE OPACIDADE (guiada pelo dado): onde T_modelo<2% o filme e
  opaco e a transmitancia NAO restringe k/alfa -> esses trechos sao plotados
  PONTILHADOS (extrapolacao). Vale p/ qualquer material. Resolve o pico de borda
  do alfa (TM44 etc.) e o artefato de UV do Cauchy (S_50_30) de forma honesta:
  o usuario ve o alfa confiavel (solido) separado da extrapolacao (pontilhado).
  Implementado na GUI (gui/analisador_novo.py desenhar: _plot_dado_extrap,
  _topo_robusto, T_THR_OPACO=0.02) E no gerador de graficos do teste.
- ACEITO 2) ESPESSURA NOMINAL por camada (multi): campo opcional no montador de
  stack (QInputDialog); se informada, a busca da camada trava em +-30% (motor
  motor_multicamada usa c['d0'] p/ estreitar faixa). Quebra a degenerescencia de
  TM79/TM89 e de qualquer empilhamento com muitas camadas. Vale p/ qualquer
  material.
IMPORTANTE: essas 2 solucoes sao de EXIBICAO e de ENTRADA opcional — NAO mudam o
ajuste (fit) das amostras. Por isso os fits do v5 sao identicos ao v4 (uma
mudanca de fit p/ 'consertar' o pico seria material-especifica, que o usuario
pediu p/ evitar). Saida v5: VersaoRecenteICLPP/teste_final_v5/ (mesmos fits do
v4, graficos de n/k/alfa com a mascara de extrapolacao).

### 2026-07-17 — Ressalva "sempre semicondutores" reabilita as 2 opcoes rejeitadas
O usuario confirmou que os materiais serao SEMPRE semicondutores. Isso torna
fisicamente aceitaveis as duas opcoes antes rejeitadas (que eram material-
especificas para o caso geral):

OPCAO 2 (preferir modelo com gap) — ACEITA. Semicondutor SEMPRE tem gap, entao o
Tauc-Lorentz e o modelo fisico correto QUANDO a borda esta na faixa medida.
Implementado em ajustar_auto (host+nativo) com salvaguarda: prefere Tauc se
(a) RMS <=15% do melhor E (b) Egap dentro da janela de energia medida. Se a
borda esta fora da faixa (gap largo acima do UV medido), mantem o melhor modelo
(Cauchy/Wemple) — testado: TM48 (Egap~4.3 > Emax~4.0) segue Cauchy corretamente.

OPCAO 1 (piso de C_alarg) — ACEITA (parcial). O piso antigo era 0.05 eV,
absurdo p/ semicondutor (bordas reais tem alargamento minimo por fonon/desordem/
exciton, tipicamente >=0.2-0.5 eV). Elevei p/ 0.15 eV (conservador) em
data/materials.py. Efeito medido: TM44 RMS 2.04->1.97 e Egap 3.678->3.545 (mais
perto do gab 3.516); custo pequeno em alguns (TM36 2.79->3.12%); S_0_60/S_75_60
sem regressao. Trade-off: borda um pouco mais larga -> alfa de pico menor (mais
fisico) com leve aumento de RMS em amostras de borda muito abrupta. 0.15 e o
meio-termo (0.30 baixa mais o alfa mas custa mais RMS).
OBS: os fits agora MUDAM (vs v4/v5) -> re-teste (v6) pendente se desejado.

### 2026-07-17 — v6 completo (as 2 opcoes de semicondutor aplicadas)
Saida: VersaoRecenteICLPP/teste_final_v6/ (T, n/k, alfa + 9 paineis + 3 resumos).
Mono re-ajustada; multi reaproveitado (nao usa ajuste automatico).
Efeito principal (piso de C_alarg + preferir-gap): melhora do Egap sem perder
qualidade. REF Egap (v4 -> v6 vs gabarito):
  TM44 3.678 -> 3.545 (gab 3.516; difEg +0.162 -> +0.029) <- maior ganho
  TM42 4.067 -> 4.112 (gab 4.159; -0.047) | TM48 -> 4.307 (gab 4.231; +0.076)
  demais estaveis: TM36 3.822(+0.078), TM43 3.724(-0.018), TM49 3.637(-0.035),
  TM39 3.516(+0.142), TM35 4.074(+0.163), TM38 4.000(+0.129), TM45 4.336(+0.150).
Espessura +5 a +9% (vies de substrato, uniforme). Custo do piso de C: RMS de
alguns Tauc sobe ~0.2-0.4% (TM36 2.79->3.12, TM43 2.31->2.48) — troca por Egap
melhor e alfa de pico menor. Mono S_* 1.1-2.4% (sem regressao). Salvaguarda da
opcao 2 confirmada: TM42/45/48 (borda fora da faixa) seguem Cauchy/Wemple.
Graficos: alfa solido (confiavel) bate com gabarito; pico pontilhado
(extrapolacao). Multi identico ao v5 (TM88 1.1 .. TM89 5.4%).

### 2026-07-17 — Teste focado TM79/TM89 ("ficaram horriveis") + MULTI-SEMENTE
Diagnostico e ganho geral:
- TM89 (4 camadas): a semente unica (seed=1) caia num minimo local ruim (5.4%).
  Com VARIAS sementes acha 3.4% (d=111|304|727|55) e o fit segue as franjas.
  -> IMPLEMENTADO MULTI-SEMENTE no motor_multicamada (host+nativo): roda a busca
  global com 5 sementes e mantem a melhor. Ganho GERAL (qualquer material), so
  otimizacao. Custo: fit multicamada ~5x mais lento (ok, roda em thread na GUI).
- TM79: com a estrutura ATRIBUIDA (GaN+AlGaN_Al75) trava em ~4.9% em toda
  semente; com GaN+AlGaN_Al50 cai p/ 3.9%; com 3 camadas GaN+Al75+GaN p/ 3.1%.
  => a COMPOSICAO/estrutura que atribui ao TM79 esta provavelmente errada (meu
  mapeamento receita->material era palpite). Alem disso, mesmo na melhor
  estrutura as franjas do modelo ficam com AMPLITUDE FORTE demais vs o
  experimental (mais amortecido) -> sinal de rugosidade/nao-uniformidade de
  espessura que o motor MULTICAMADA nao modela (o de monocamada tem Δd).
  PENDENTE (geral, se desejado): adicionar espalhamento de espessura Δd
  (media gaussiana) ao _tmm multicamada p/ amortecer as franjas — vale p/
  qualquer material. E confirmar a composicao real do TM79 (receita do reator).
Graficos do teste: VersaoRecenteICLPP/teste_TM79_TM89/.

### 2026-07-17 — ACHADO p/ RELATORIO: amplitude das franjas por regiao = rugosidade
Doc dedicado: SACFFM/analise_franjas_rugosidade.md.
Seguindo EXATAMENTE o diagrama (TM79 = GaN + Al0.07, materiais dos filmes certos
S_0_60 e S_75_90), o PERIODO das franjas casa em todo o espectro (n·d correto) —
o IR encaixa. Mas a AMPLITUDE das franjas do modelo e forte demais no
visivel/UV-proximo (400-600nm: exp ~41% vs modelo ~51%) e casa no NIR (750-1100:
~20% vs ~20%). Esse excesso e LAMBDA-DEPENDENTE (forte no UV, some no IR) = a
assinatura de RUGOSIDADE de interface/nao-uniformidade (amortecimento
exp(-(2π σ/λ)²)). Confirmado: espalhamento de espessura ~1.5% baixa a amplitude
do visivel 51->45% (rumo a 41% exp) e a borda de 3.6->2.7%. Uniforme super-
amortece o NIR -> o modelo certo e rugosidade l
## 2026-07-18 — Relatório IEEE: figuras científicas, terminologia Cisneros, autoria

**Figuras (PNG) regeneradas com rótulos científicos** — removidos todos os códigos "TM" e a
palavra "isabela" de dentro dos gráficos; amostras agora nomeadas pela composição
(GaN, Al0,07Ga0,93N, Al0,24Ga0,76N, Al0,37Ga0,63N) ou pelo gap. Arquivos antigos com
rótulo velho apagados (gabarito_algan_*, mono_exemplo, degenerescencia_TM79, etc.).

**Terminologia** — o termo não-científico "gabarito" foi substituído em todo o relatório
por "referência de Cisneros": a aproximação de monocamada pelo método de transmissão de
J. I. Cisneros (Applied Optics 37, 5262, 1998), citada via \cite{cisneros1998}. Também
adicionadas ao .bib as referências do grupo (leite_algan, leite_gan) — com nota para
verificar veículo/ano.

**Reestruturação de figuras** — página 2 do relatório agora abre com um bom ajuste de
monocamada (fit_mono_bom) e um bom ajuste de multicamada (fit_multi_bom), cada um sozinho;
idem para n e k (nk_mono_bom, nk_multi_bom). Demais amostras agrupadas (fits_mono_grupo,
nk_mono_grupo). Figura de índice vs Cisneros (ref_indice) agora em largura total (figure*),
não mais comprimida a uma coluna.

**Texto** — adicionada subseção "Como validar os resultados" (RMS por região, mapa de erro,
comparação externa, máscara de confiança, espessura óptica vs por-camada, coerência de lote).
\cite espalhados nos lugares apropriados. Coesão revista: cada figura aparece logo antes do
parágrafo que a discute, sem quebrar frase.

**Autoria** — autor: Miguel Midlej Cardoso Ferreira; orientador: Dr. Douglas Leite.

Balanço LaTeX conferido (35 \begin / 35 \end); todas as 16 figuras referenciadas existem.

## 2026-07-18 (2) — Ajustes de revisão do relatório

- **Cisneros só uma vez**: o nome aparece uma única vez no texto (definição na Introdução,
  \cite{cisneros1998}); em todo o resto passou a ser "modelagem anterior". Removido de todas
  as imagens (legenda da figura de índice agora diz "modelagem anterior").
- **Sem títulos nos PNG**: removidos os títulos internos de todos os gráficos (patch que anula
  set_title/suptitle na regeneração); o que a figura mostra ficou descrito no caption.
- **Linguagem mais formal**: "venceu o Cauchy"/"o Tauc" → "o modelo de Cauchy obteve o menor
  erro"/"o modelo de Tauc–Lorentz".
- **Justificativa da seleção por ajuste**: novo parágrafo explicando por que escolher o modelo
  só pelo menor erro é legítimo (mesma função dielétrica, nº de parâmetros semelhante,
  salvaguardas contra sobreajuste, KK/analiticidade).
- Corrigida legenda com "\%" literal nos PNG (agora "1.5%").

## 2026-07-18 (3) — Reestruturação do relatório

- **Nova hierarquia**: Resumo → Introdução (subtópicos Modelagem física e Arquitetura do
  programa) → Resultados e discussão (Amostras, Monocamadas, Validação, Empilhamentos e
  rugosidade, Validação pelo usuário, Espessura livre×conhecida, Degenerescência ao fim) →
  Conclusão (absorveu as limitações).
- **Removida a seção "Comparação com o que existe"** (soava a venda); os pontos que
  distinguem o programa foram reescritos de forma factual dentro de Arquitetura.
- **Rugosidade agora explicada**: novo trecho em Modelagem física descreve o modelo de média
  gaussiana sobre a distribuição de espessuras locais (Eq. rug) e por que o amortecimento das
  franjas é dependente de λ.
- **Figuras não quebram frase**: todos os blocos de figura ficam em fronteira de parágrafo,
  logo após período; conferido programaticamente.
- **Linguagem**: retiradas expressões pessoais/informais ("resultado contra-intuitivo",
  "prefiro", etc.); tom uniformizado.
- Balanço LaTeX 35/35; 16 figuras referenciadas existem; uma única citação a Cisneros.

## 2026-07-18 (4) — Posicionamento das figuras

- Causa do problema: excesso de floats de largura dupla (figure*), que só vão ao topo e
  sobravam para a última página (espessura livre e degenerescência ficaram soltas no fim).
- Solução: pacotes float + dblfloatfix. As 11 figuras de coluna única passaram a [H]
  (aparecem exatamente após a frase, sem quebrar parágrafo). As 4 figuras de 2 painéis
  (máscara, bom/limitado, espessura livre, degenerescência) foram regeneradas empilhadas
  na vertical e viraram coluna única [H]. Só 5 continuam figure* (interface, fluxo, grupos
  de monocamadas T e n/k, e o painel de índice de 10 amostras).
- Legendas/texto ajustados de "esquerda/direita" para "acima/abaixo" nas figuras empilhadas.
- Balanço LaTeX 35/35.

## 2026-07-18 (5) — Grupos de monocamadas na vertical

- fits_mono_grupo e nk_mono_grupo (antes 3 painéis lado a lado, largura total) regeneradas
  empilhadas na vertical e convertidas para coluna única [H], mantendo cada uma como figura
  única. Legendas indicam a ordem "de cima para baixo": GaN, Al0,24, Al0,37.
- Restam só 3 figure* (interface, fluxo de dados, painel de índice das 10 amostras).

## 2026-07-18 (6) — Vãos entre parágrafos

- Trocado [H] por [!htb] em todas as figuras de coluna única: elimina os vãos em branco
  que o [H] deixava quando a figura não cabia no resto da coluna. Agora a figura sobe/desce
  na coluna perto do texto, sem buraco. Como são coluna única, não voltam a cair no fim.
- Removido o pacote float (ocioso). Mantido dblfloatfix para as 3 figure*.

## 2026-07-18 (7) — Tamanho e ordem das figuras

- Reintroduzido float + [H] em todas as figuras de coluna única: cada figura fica fixa logo
  após o parágrafo que a cita, na ordem do texto, sem quebrar frase e sem flutuar.
- Imagens reduzidas para eliminar os vãos que o [H] deixava: coluna única a 0,82\columnwidth;
  arquitetura a 0,82\textwidth; índice a 0,92\textwidth. Grupos de 3 painéis regenerados
  menos altos (figsize 5.4x7.0).
- Balanço 35/35.

## 2026-07-18 (8) — Buraco da pág. 6 e linguagem

- Buraco: era a Fig. de grupo (3 monocamadas) alta demais para caber no fim da coluna com [H].
  Grupos regenerados mais baixos (figsize 5.8x5.8) para caberem.
- Linguagem formalizada: "sai de"->"é obtido a partir de"; "casa"->"coincide"; "bate"->
  "concorda"; "mexeu"->"maior efeito"; "rendeu"->"forneceu"; "enxerga"->"registra";
  "fica preso"->"fica retido"; "chega perto"->"aproxima-se"; "acerta"->"ajusta";
  "encosta/encoste no limite"->"atinge/atinja o limite"; "frouxo/frouxas"->"mal determinado(as)";
  "avisa"->"indica"; "sai da transmitância"->"provém da transmitância".

## 2026-07-18 (9) — Fim dos vãos: figuras no topo da coluna

- Decisão final sobre posicionamento: abandonado o [H] (que causava os vãos brancos quando
  figuras altas não cabiam no fim da coluna). Todas as figuras de coluna única passaram a [!t]
  (topo da coluna mais próxima) e as 3 figure* seguem em [t]. Removido o pacote float.
- Resultado: layout padrão IEEE, sem vãos, figuras no topo (nunca no meio de parágrafo),
  perto do texto que as cita. dblfloatfix mantém as 3 full-width no lugar.

## 2026-07-18 (10) — Revisão de linguagem (vícios de fala/IA)

- Removidas aberturas curtas tipo IA e conectores falados ao longo de todo o texto:
  "A razão está na física"->"A origem do fenômeno é física:"; "O ponto físico está na
  rugosidade"->"O resíduo remanescente tem origem física na rugosidade"; "A separação é
  diagnóstica"->integrada; "A divisão em duas fases tem motivo"->"decorre da topografia...";
  "Escolher o modelo... tem justificativa"->"é legítima pelas razões a seguir"; "Convém
  distinguir/reunir", "Cabe uma observação", "Vê-se ali", "o ponto é que", "de fato",
  "na prática", "à mão", "é aí que", "fecha o laço", "dá o gap"->"fornece", "quase só"->
  "quase exclusivamente", "bem piores"->"substancialmente piores", "explodir"->"divergir",
  "essa sim"->"por outro lado", "O quinto vale para"->"aplica-se aos", etc.
- Balanço 35/35.
 headless (roda; qualidade depende da calibracao da
   biblioteca).

Verificacao: todos os arquivos NOVOS compilam (stack_builder, motor_multicamada,
mapa_erro, biblioteca JSON valida); multi-modelo validado headless no TM36. Os
editados (analisador_novo, motor_ajuste) nao compilam pelo mount truncado do
sandbox, mas as edicoes foram conferidas via leitura do host. Testar com
`python analisador.py`.

### 2026-07-16 — Mapa de Erro reformulado (gui/mapa_erro.py)
Novo mapa de erro util de verdade, para a GUI nova (o antigo gui/mapping_dialog.py
segue intacto para o app antigo). MapaErroDialog:
- usa a MESMA fisica do ajuste (matriz corrigida + Urbach, via core.motor_ajuste),
  entao o mapa corresponde ao que o motor ve;
- faixas dos eixos AUTOMATICAS em torno do valor ajustado (editaveis);
- marca o PONTO AJUSTADO (estrela) e o MINIMO do grid (x) -> ve se o ajuste caiu
  no minimo real ou num local;
- metrica selecionavel (RMS total ou por regiao borda/visivel/NIR);
- CORTES 1D pelo ponto ajustado (sensibilidade/incerteza de cada parametro; vale
  estreito=bem determinado, largo=mal determinado, diagonal no 2D=correlacao);
- exportar figura (PNG) e grid (CSV); calculo em thread com barra de progresso.
Validado no TM36: a estrela coincide com o minimo do grid (fit no minimo real),
vale espessura-Egap levemente diagonal (correlacao). Religado na GUI nova
(abrir_mapa_erro passa a usar MapaErroDialog; exige um Ajuste Automatico antes).

### 2026-07-16 — Interface NOVA + motor de ajuste + correção do índice do substrato
- **Bug encontrado e corrigido — índice do substrato:** a fórmula usada era de
  UMA superfície (4s/(s+1)²), que infla o n. O correto para uma lâmina (2
  superfícies) é n = (1+√(1−T²))/T. Corrigido em `experimental/physics_rugosidade.py`.
  Descoberta relacionada: a queda de T do substrato no NIR é PERDA, não índice —
  qualquer inversão a transforma em n subindo (~2.0), o que estraga o ajuste do
  filme. Para vidro, um n constante ~1.51 dá o melhor ajuste (TM36: RMS total 1.9%
  vs 4.1% com o substrato "invertido"). Por isso a GUI deixa isso opcional.
- **Novo motor `core/motor_ajuste.py`:** ajuste de monocamada headless (arrays in,
  resultados out) reunindo física corrigida + Urbach + Δd + avaliação por região.
  Inclui `MotorWorker` (QThread) para a GUI. Testado no TM36: RMS total 1.9%.
- **Nova interface `gui/analisador_novo.py` + `analisador.py` (entrada):** estilo
  laboratório, sóbria, sem emoji. Tem: carregar filme/substrato; escolha do
  substrato (vidro/constante vs derivar do medido); ajuste automático em thread;
  resultados com erro POR REGIÃO; seletor de 4 visualizações (Transmitância,
  Índice n/k, Absorção α, Resíduo por região) com barra de zoom/salvar; log;
  exportar dados (CSV) e gráfico (PNG). A interface antiga (`main.py`) segue intacta.
- Verificação: todos os .py novos compilam; motor validado headless. Não consegui
  RENDERIZAR a janela aqui (sandbox sem PyQt5/tela) — testar rodando `python
  analisador.py`.
- **Ferramentas avancadas religadas** na GUI nova, atras do botao "Outras
  ferramentas" (grupo "6. Avancado"): Configurar modelo / travar parametros
  (LayerEditorDialog — escolher modelo e travar cada parametro), Ajuste manual
  (OptimizationWorker respeitando modelo + travas), Laboratorio Virtual
  (SimulatorWindow), Mapa de Erro (MappingDialog) e Ajuda (HelpDialog). Apos o
  Ajuste Automatico, a camada ajustada fica guardada e alimenta essas ferramentas.
  O resultado do ajuste manual tambem popula as 4 visualizacoes + erro por regiao.

### 2026-07-16 — Multicamadas consolidadas + revisão de bugs
Fechada a frente de multicamadas (heteroestruturas GaN/AlGaN TM79-89).

- Novo módulo `experimental/multicamada.py`: ajuste de multicamada na melhor
  configuração (biblioteca de materiais das monocamadas; por camada ajusta
  espessura + n_scale + k_urbach; E_urbach por amostra; objetivo com peso na
  borda; avaliação por região borda/visível/NIR). Física Abelès/Macleod.
- Resultados finais em `Documents/VersãoRecenteICLPP/fits_multicamadas_FINAL/`
  (fit_*.png + _painel_final.png + resumo_final.csv). RMS por região típico:
  borda ~2.5, visível ~3.3, NIR ~4 (%T).
- Limites documentados (multicamada_experimentos.md): 4 camadas são degeneradas;
  NIR ~5% é piso do modelo (nem peso/Urbach/dispersão/espessura resolvem).
- **Revisão de bugs:** todos os .py compilam; a física corrigida está intacta em
  core/physics.py E experimental/physics_rugosidade.py; teste de consistência
  confirma que as 3 matrizes de transferência (core, physics_rugosidade,
  multicamada) dão resultado IDÊNTICO (diff 0). Pyflakes só achou variáveis
  redundantes cosméticas. Nenhum bug funcional.

### 2026-07-15 — Ajuste fino: filmes finos + dispersão (10/10 amostras boas)
Corrigidos os 3 fits que ainda saíam estranhos:
- Filmes finos de 30min (TM42, TM48): a espessura ia alta demais e inventava uma franja inexistente. Agora, quando a pré-análise não acha franjas, o fallback LIMITA a espessura a [40, 250] nm (filme fino não pode ter franjas). Resultado: TM42 d=112 (gab 113), TM48 d=159 (gab 164).
- Filme espesso TM49: as franjas saíam de fase nos λ longos por dispersão n(λ) levemente errada. Afrouxados os bounds de permissiv_fundo (dispersão) de ±0.5/0.35 para ±0.65/0.5. MSE 7e-3 → 4.1e-4.

Ambas as mudanças em `experimental/ajuste_experimental.py`. Lote completo (fits_monocamadas_v4/): TODAS as 10 monocamadas com erro de espessura ~2%, Egap ~0.12eV do gabarito, MSE médio 8.8e-4 (máx 3.1e-3). Pipeline de monocamadas considerado maduro.

### 2026-07-15 — Cauda de Urbach implementada (fecha a borda de absorção)
Adicionada a cauda de Urbach (absorção exponencial abaixo do gap) em `experimental/physics_rugosidade.py` (`indice_com_urbach`) e como parâmetros de ajuste (`k_urbach`, `E_urbach`) em `ajuste_experimental.py`. Isso adiciona k>0 abaixo do gap, suavizando a borda de absorção e amortecendo as franjas espúrias que sobravam em 300-450nm.

Resultado no lote completo (10 monocamadas AlGaN): as 8 com franjas passaram a MSE médio ~1.4e-3 (era ~1.1e-2, ~8x melhor) com erro de espessura de apenas ~2% e Egap ~0.1eV do gabarito. Ex.: TM36 MSE 3.6e-4 (gabarito 6e-5). As 2 finas de 30min (TM42, TM48) continuam ambíguas (poucas franjas) — caso à parte.

Gráficos salvos em: Documents/VersãoRecenteICLPP/fits_monocamadas_v3/ (fit_*.png + _overview.png + resumo.csv).

Estado atual do modelo de ajuste (experimental): física corrigida (Abeles/Macleod) + índice ancorado em Swanepoel + Egap ancorado na borda + Δd limitado (~18nm) + cauda de Urbach. Este é o pipeline recomendado.

### 2026-07-15 — Δd limitado (evita ajustes "lisos") + Urbach como próximo passo
Alguns ajustes (filmes espessos/GaN: TM39, TM44, TM49 e os finos TM42/TM48) saíam LISOS, ignorando as franjas. Causa: o parâmetro Δd (espalhamento de espessura) estava sem limite e o otimizador o usava para achatar as franjas e esconder uma espessura errada (Δd=40-58nm, d muito fora do gabarito).

Correção: Δd limitado a ~18nm e rugosidade a ~40nm em `experimental/ajuste_experimental.py`. Efeito imediato: TM39 d=364→236 (gab 254), TM44 805→613 (gab 649), TM49 1087→739 (gab 784), e as franjas voltaram a ser reproduzidas em toda a faixa.

Resta o desvio na BORDA DE ABSORÇÃO (300-450nm): o modelo gera franjas espúrias ali porque a absorção do Tauc-Lorentz sobe abrupta demais. Próximo passo: adicionar cauda de Urbach (absorção exponencial abaixo do gap) para suavizar a borda e amortecer as franjas nessa região.

### 2026-07-15 — BUG DE FÍSICA CORRIGIDO na matriz de transferência (importante)
Ao testar as monocamadas AlGaN, os ajustes de transmitância ficaram visivelmente ruins (curva ~20 pontos abaixo do experimental), apesar de Egap/n baterem. Diagnóstico: os bons Egap/n eram artefato das ancoragens; o ajuste real era ruim.

Causa raiz encontrada: a fórmula de transmissão em `core/physics.py` (`transfer_matrix_multilayer`) trocava os fatores de índice n0/ns entre os elementos M11..M22 da matriz. No vale (quarto de onda) ela dava T=0.396 quando o correto (Abeles/Macleod) é 0.691 — **os vales das franjas ficavam ~2x fundos demais e a transmitância média ~20 pontos baixa**. Isso distorcia TODOS os ajustes e forçava o otimizador a compensar com n/espessura errados.

Correção (formulação padrão): B = M11 + M12·ns ; C = M21 + M22·ns ; T = 4·n0·Re(ns)/|n0·B + C|². Aplicada em `core/physics.py` E em `experimental/physics_rugosidade.py`.

Efeito: nos monocamadas o MSE caiu de ~4.5e-2 para ~1.1e-2 (4x), as franjas passaram a ter amplitude correta e o ajuste segue o experimental. Rugosidade deixou de ser necessária (basta Δd ~20nm físico). Resta um desvio na borda de absorção (~350-420nm) e o MSE ainda acima do gabarito (6e-5) — refinamento do modelo de borda é o próximo passo.

Obs.: este fix altera o APP PRINCIPAL (core/physics.py), não só a versão experimental.

### 2026-07-15 — Processamento em lote + tentativa de ler .opju
Contexto: usuário quer testar muitas amostras (TM35-49 monocamada e TM79-89 multicamada), medidas em transmitância sobre substrato transparente.

- Tentativa de ler o projeto Origin `heteroestruturas.opju` de forma headless: compilei o liborigin 3.0.2 do código-fonte, mas esta versão de OPJU (formato Origin "4.3268", recente) usa estrutura interna que o liborigin não decodifica (falha nos blocos de dados). Conclusão: **exportar do Origin como CSV** (um por amostra, λ e %T) é o caminho confiável.
- Novo `experimental/ajuste_lote.py`: processa uma pasta inteira de CSVs contra um substrato comum, gera `resumo.csv` (amostra, espessura, Egap, n, rugosidade, Δd, MSE) e um PNG por amostra. Validado no TM36.
- `carregar()` em `ajuste_experimental.py` agora detecta cabeçalho e delimitador automaticamente (robusto a variações de exportação).

Pendente: as multicamadas (TM79-89) são ajustadas como UMA camada efetiva por enquanto — o ajuste camada-a-camada usando as composições/espessuras conhecidas (Al/Ga das tabelas; Egap do AlGaN via lei de Vegard) é o próximo passo.

### 2026-07-15 — Versão experimental: amortecimento de franjas (pasta experimental/)
Criada a pasta `ProjetoMulticamadaV2/experimental/` (isolada do app) para experimentar melhorias no fitting, a partir do teste com TM36.

Descoberta principal: o desvio vs gabarito **não é do otimizador, é do modelo de transmissão**. Injetando o n/k/d do próprio gabarito na matriz de transferência padrão, as franjas saem profundas demais (~35% vs ~67% do experimental) — a reflexão ar→filme não é amortecida.

Conteúdo:
- `physics_rugosidade.py`: rugosidade de superfície (camada EMA de Bruggeman) + não-uniformidade de espessura (Δd, média sobre espessuras) + substrato por 2 superfícies.
- `ajuste_experimental.py`: script headless que roda pré-análise + ajuste (rugosidade e Δd livres, Egap ancorado) e compara com o gabarito, salvando PNG.
- `README.md`: contexto, como rodar, resultados e próximos passos.

Resultado no TM36: recupera d≈356 nm (gab 342), Egap≈3.83 eV (gab 3.96), n≈2.40 (gab 2.29); franjas ~3× mais amortecidas (MSE ~4.5e-2 vs 2.7e-2 conforme o substrato usado). Ainda não atinge a precisão do gabarito (6e-5) — fechar exigiria replicar o modelo de rugosidade/média exato dele.

Importante: esta pasta é experimental e NÃO é usada pelo app principal.

### 2026-07-15 — Teste no TM36 + correção do substrato e da ancoragem do índice
Testei o pipeline no espectro real TM36 (com substrato) comparando com o gabarito (d=342 nm, gap=3.96 eV, n≈2.29).

Resultado do teste: a **pré-análise de Swanepoel acertou** (d=320 nm, Egap=3.98 eV), mas o **ajuste de 2 fases divergia** para uma solução espúria (d≈254 nm, n≈1.5). Diagnóstico por varredura da superfície de erro: não era bug do otimizador — a Fase 1 (com `A` travado no mínimo, deixando n≈√permissiv_fundo) tinha o mínimo global num canto de baixo n/baixa espessura.

Correções aplicadas:
- **Fórmula do índice do substrato** (`gui/main_window.py`, `load_data`): trocada de `1/T + √(1/T²−1)` (interface única, explodia no UV com média ~221) para a fórmula correta de 2 superfícies `T = 4s/(s+1)²`, com clip de segurança. Agora dá n_sub≈2.1 fisicamente coerente.
- **Ancoragem do índice na estimativa de Swanepoel** (`workers/optimizer.py`, `TwoPhaseWorker.__init__`): usa a mediana de `n_at_fringes` como `n_film_est`. Quando disponível, aperta os bounds da espessura (em torno de nd_óptico/n_est) e do `permissiv_fundo` (em torno de n_est²), impedindo a queda para a solução de baixo n.

Após as correções, o ajuste passou a recuperar **d≈325 nm e n≈2.2-2.4** (vs gabarito 342 nm e 2.29) — fisicamente correto.

Itens ainda em aberto (não corrigidos):
- **Egap** ainda escorrega para o limite inferior na Fase 2 (3.48 vs 3.96 do gabarito) — a pré-análise estima bem, mas a Fase 2 o solta; poderia ser ancorado também.
- **Profundidade das franjas** fica exagerada porque o modelo não tem termo de rugosidade (o gabarito tem `rug`/`Xrug`). É limitação de modelo, não bug.

### 2026-07-15 — Revisão de código: correção de bugs e limpeza
Revisão completa dos ~2.600 linhas do `ProjetoMulticamadaV2`. A sintaxe estava OK e a física funciona; as correções foram de robustez, interface e limpeza:

- **Interface travava ao parar o "Ajuste Automático (2 Fases)"** (`workers/optimizer.py`): o `TwoPhaseWorker` saía sem emitir `finished`, deixando os botões desabilitados para sempre. Agora emite o resultado parcial ao ser interrompido, e também emite `finished` em caso de erro (nos dois workers).
- **Dois ajustes ao mesmo tempo** (`gui/main_window.py`): o botão "Ajuste Automático" não era bloqueado durante um ajuste manual. Adicionado guard `_is_busy()` e desabilitação cruzada dos botões.
- **Thread encerrada sem `wait()`** (`gui/main_window.py`): risco do crash "QThread destroyed while running". Agora chama `quit()` + `wait()`.
- **`done()` robusto**: trata `T_sim = None` (interrupção/erro) sem quebrar o gráfico.
- **Pré-análise** (`core/pre_analysis.py`): `estimate_substrate_n` agora protege contra faixa de dados vazia (evitava `nan` silencioso no índice do substrato).
- **Leitura de CSV separado por espaço** (`gui/main_window.py`): usa `delimiter=None` para tratar múltiplos espaços corretamente.
- **Guia de Ajuda religado** (`gui/help_dialog.py` + `main_window.py`): o texto descrevia uma interface antiga; foi reescrito para a UI atual (fases/pesos) e agora há um botão **Ajuda** no painel 4 (antes o diálogo existia mas era inacessível).
- **Parâmetro renomeado**: `'alarg_$\Gamma$'` → `'alarg_gamma'` (chave com LaTeX embutido era frágil). Alterado de forma consistente em `physics.py`, `materials.py` e `optimizer.py`.
- **Limpeza**: removidos imports não usados (`os`, `QSlider`, `QSizePolicy`, `Qt`, `traceback`, `sys`), variável morta `n_frozen_phase`, f-strings sem placeholder, e `except:` "pelados" viraram `except Exception:`.

Pendências deixadas para o usuário decidir (não alteradas):
- `core/recipes.py` continua sem uso (código morto) — pode ser apagado no Explorador. Não consegui apagá-lo daqui (limitação do sistema de arquivos).
- Modelo Wemple: `k` cresce exponencialmente no UV (fisicamente estranho, mas não quebra).

Nota técnica: a verificação por `py_compile` no ambiente do Claude não roda de forma confiável porque o mount serve versões truncadas dos arquivos recém-editados; a validação foi feita lendo os arquivos direto no host e testando a física isoladamente.

### 2026-07-14 — Configuração inicial do controle de versão
- Repositório GitHub **SACFFM** definido como privado.
- Projeto (`ProjetoMulticamadaV2`) clonado para `Documents\GITHUB\SACFFM` via GitHub Desktop — passou a ser a pasta de trabalho oficial.
- Criado o `.gitignore` (ignora `__pycache__`, ambientes virtuais, builds, `data/Downloads/` e mídia grande).
- Removido o `__pycache__` que estava versionado por engano.
- Definido o fluxo de trabalho: editar código → **Commit to main** → **Push origin** no GitHub Desktop.
- Criado este arquivo `NOTAS.md` como memória do projeto entre chats.
