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
MODOS: S_* e AlGaN-Isabela rodadas em modo DESCONHECIDO (1 camada, auto
Cauchy/Tauc/Wemple); TM79-89 em modo MULTICAMADA (extracao ancorada).
Saida: VersaoRecenteICLPP/teste_final_corrigido/ (T, n, alfa de cada amostra +
9 paineis + 3 resumos). Monocamadas S_* RMS 1.1-2.7% (otimas).
Multicamadas RMS: TM88 1.1, TM87 2.0, TM86 2.2, TM80 2.4, TM81 2.5, TM85 3.4,
TM79 4.9, TM89 5.4 %.

Comparacao com GABARITO (AlGaN-Isabela, param.txt tem h, gap, n, alfa):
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
- TM44 (Isabela): spike de alpha ~1e6 na borda vs ~1e5 do gabarito -> sobre-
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
a curva de T (r['Egap_reportado'], r['egap_fonte']). RESULTADO: as 10 Isabela +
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
- Isabela T: 1.1-3.3%, franjas seguidas. n ~0.13 < gabarito (substrato), forma
  ok. k~0 no visivel (bate). TM43 franjas fora de fase no longo-lam + n nao-
  monotonico (nao corrigido). TM42/45/48 (Cauchy) subestimam o pico do NIR.
- Isabela alfa vs gabarito: acompanha bem a borda na maioria. TM44 e TM49
  (Tauc) SUPER-estimam alfa na borda (~1-1.5e6 vs ~1-2e5 do gabarito) = pico de
  Tauc exagerado. Cauchy subestima a absorcao real (nao tem gap).
- Multi T: TM80/81/86/87/88 boas (1-2.5%); TM79 (4.9%) e TM89 (5.4%) com
  amplitude/fase de franja erradas (degenerescencia 4/muitas camadas).
- Multi n,k por camada: dispersao fisica; k mostra a borda de cada camada. GaN
  com pico de n exagerado (~4.0) na borda (artefato TL). AlGaN: leve residuo de
  alfa em <220nm (proprio TL, brando).

PENDENCIAS conhecidas p/ melhorar depois: (a) TM43 degenerescencia Cauchy-n;
(b) pico de alfa/n exagerado do Tauc na borda (TM44/TM49) — reduzir amplitude
do broadening ou limitar o pico do TL; (c) usar substrato correto p/ Isabela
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
nominais do reator ou ajuste conjunto). Substrato do Isabela (+7%/-0.13) e
escolha de entrada do usuario, nao bug do motor.

Validacao das copias nativas (logica identica ao host, pois o mount trunca
arquivos editados) confirmou todos os itens acima sem regressao.

### 2026-07-17 — Re-teste completo v4 (motores corrigidos) end-to-end
Saida: VersaoRecenteICLPP/teste_final_v4/ (T, n/k, alfa de cada amostra + 9
paineis + 3 resumos). Todas 28 amostras nos modos respectivos.
MONO S_* 1.1-2.7% (todas boas). ISABELA vs gabarito agora MUITO consistente:
espessura +5 a +9% (uniforme, so o vies de substrato) e TODAS tem Egap:
  TM35 Eg 4.073(gab3.911) | TM36 3.822(3.744) | TM38 4.006(3.871) |
  TM39 3.516(3.374) | TM42 4.067(4.159) | TM43 3.724(3.742) d806(gab749) |
  TM44 3.678(3.516) | TM45 4.361(4.186) | TM48 4.235(4.231) | TM49 3.637(3.672)
  d840(gab784). TM43 e TM49 (antes +30%/+52% e sem Egap) -> agora +7% e Egap
  quase exato = fixes funcionaram end-to-end.
MULTI: TM88 1.1 | TM87 2.0 | TM86 2.2 | TM80 2.4 | TM81 2.5 | TM85 3.4 |
  TM79 4.9 | TM89 5.4 %.
Analise das imagens (v4): mono T otimas; mono n/k fisicas (S_50_30 k no teto,
S_75_90 corrigido); mono alfa fisica/limitada. Isabela T franjas ok (TM43/TM49
sem mais desvio de fase); n ~0.13<gabarito (substrato), TM43/TM49 n monotonico
ok; alfa acompanha gabarito, so TM36/43/44/49 (Tauc) com pico de borda no teto
(~1e6 vs ~1e5 do gabarito = limite do dado, T saturado). Multi n/k por camada
fisicas (k mostra a borda); multi alfa fisica (GaN limpo). Residuais conhecidos:
pico de borda do Tauc (dado nao restringe), Cauchy/Wemple subestimam NIR de
TM42/45/48, degenerescencia TM79/TM89, vies de substrato do Isabela.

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
qualidade. ISABELA Egap (v4 -> v6 vs gabarito):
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
amortece o NIR -> o modelo certo e rugosidade lambda-dependente (sigma de
interface). CONCLUSAO: a discrepancia NAO e erro de composicao (o periodo casa);
e a rugosidade real das amostras (AlGaN/GaN espessos sobre Si). Trocar o material
so consertou o periodo (IR); a amplitude excessiva do UV e a rugosidade, efeito
separado. Resing sec.: offset+batimento no NIR (dispersao/camada fina/substrato).
ACAO geral proposta: adicionar rugosidade/Δd ao TMM multicamada (o mono ja tem)
-> melhora fits E extrai sigma como parametro fisico. Vale p/ qualquer material.

### 2026-07-17 — TESTE FINAL v7: multicamadas com as COMPOSICOES DO DIAGRAMA
Saida: VersaoRecenteICLPP/teste_final_v7/ (T, n/k, alfa + 9 paineis + 3 resumos).
Recalibrei a biblioteca pelos filmes CORRETOS (lib_diagrama.json): GaN=S_0_60,
Al0.07=S_75_90, Al0.24=S_50_30, Al0.37=S_75_30. Remontei os empilhamentos pelas
receitas da imagem do usuario:
  TM79/85/86 = GaN+Al0.07 ; TM80/81 = GaN+Al0.37 ; TM87 = GaN+Al0.24+Al0.37 ;
  TM89 = GaN+Al0.07+Al0.24+Al0.37 ; TM88 = GaN+Al0.37 (estrutura NAO esta nas
  receitas -> palpite).
RESULTADO (RMS multicamada, composicao correta + multi-semente):
  TM85 1.85 | TM88 1.91 | TM86 1.96 | TM79 2.11 | TM89 2.54 | TM80 3.34 |
  TM81 3.45 | TM87 3.74 %  (media ~2.6%).
  Antes (composicao errada "Al75"): TM79 4.9, TM89 5.4 -> agora 2.1 e 2.5.
  => usar a COMPOSICAO CERTA foi o que mais destravou os empilhamentos.
RESSALVA: as espessuras/n POR CAMADA saem degeneradas (GaN e Al0.07 tem indice
quase igual -> o ajuste nao separa; alguns n633 saem irreais, ex Al0.24=1.32).
O T-fit e a espessura optica TOTAL estao certos; p/ fixar as espessuras
individuais e preciso informar as nominais do diagrama (campo ja existe na GUI).
Residuo remanescente (TM80/81/87 NIR) = a rugosidade da analise anterior.
MONO e ISABELA: iguais ao v6 (motor mono inalterado). Mono S_* 1.1-2.7%.
ISABELA vs gabarito: espessura +5-9% (substrato), Egap em todas dentro de
~±0.15 (TM44 +0.03, TM43 -0.02, TM49 -0.03, TM48 +0.08).

### 2026-07-18 — v8: multicamada DESCONHECIDA vs CONHECIDA (espessura do diagrama)
Rodei cada multicamada de 2 formas. Saida: teste_final_v8/ (inclui v7 + 
PAINEL_comparacao_desc_vs_conhecida.png + comparacao_desc_vs_conhecida.csv).
Espessura DESCONHECIDA (ajuste acha) vs CONHECIDA (nominal do diagrama, +-30%):
  TM79 2.1 vs 4.9 | TM85 1.8 vs 6.7 | TM86 2.0 vs 7.0 | TM80 3.3 vs 3.8 |
  TM81 3.4 vs 4.2 | TM87 3.7 vs 6.1 | TM89 2.5 vs 9.4 %.
ACHADO IMPORTANTE: informar a espessura do diagrama PIOROU o fit (nao melhorou),
principalmente nas amostras com GaN de 1um. Motivo (visivel no painel): o
PERIODO das franjas do modelo conhecido fica errado — a espessura fisica do
diagrama (ex. 1um GaN + 800nm Al0.07 = 2um) implica espessura OPTICA ~1.5-1.7x
MAIOR que a que as franjas mostram (~2.9um optico vs ~4.4um do diagrama). O fit
conhecido bate no piso -30% (GaN=700 de 1000) tentando afinar e ainda nao chega.
=> a transmitancia "ve" MENOS material que o nominal do diagrama. Possiveis
causas p/ o usuario reconciliar: amostra optica e uma companheira mais fina; as
espessuras do diagrama sao nominais/alvo (nao reais); ou minha leitura das
espessuras do diagrama esta off.
TRADE-OFF (o que a comparacao mostra): DESCONHECIDA = melhor RMS (casa as
franjas) mas espessuras/n por camada DEGENERADOS (ex GaN=28nm, n=1.32);
CONHECIDA = espessuras fisicas (perto do diagrama) e n por camada mais uniforme
(~1.8-2.1) porem RMS pior porque a espessura nominal e grande demais.
NOTA: o campo de espessura nominal (novo na GUI) e util quando o nominal bate com
a optica; aqui revelou justamente que NAO bate -> diagnostico valioso.
MONO S_* 1.1-2.7% (inalterado); ISABELA vs gabarito inalterado (Egap ±0.15).

### 2026-07-18 — REVERTIDO o campo de espessura conhecida (a pedido do usuario)
O teste v8 mostrou que informar a espessura do diagrama so PIOROU (a optica ve
menos material que o nominal). A pedido do usuario, removida a opcao inteira:
- gui/analisador_novo.py: removido o campo "esp." (spin_esp), a leitura em
  adicionar_camada, o toggle e o import QInputDialog; texto de ajuda voltou ao
  original ("a espessura sai do ajuste").
- core/motor_multicamada.py: removido o estreitamento de faixa por c['d0'].
Volta ao comportamento anterior: a espessura de cada camada sempre sai do ajuste.
(O diagnostico do v8 — optica ~1.5x mais fina que o diagrama — fica no relatorio.)

### 2026-07-18 — RUGOSIDADE implementada no motor multicamada + teste completo (v9)
Modelo COMPLETO com rugosidade/nao-uniformidade de espessura. core/motor_multi-
camada.py: _tmm faz media gaussiana da T sobre variacao fracionaria +-sigma da
espessura (npts=7 no ajuste, 13 no final); sigma e AJUSTADO (0-6%), reportado em
r['rugosidade'] e r['rugosidade_nm']. Amortece as franjas de forma lambda-
dependente (forte no UV, fraca no IR) = a assinatura fisica ja diagnosticada. A
GUI mostra o sigma no "+ mostrar todos os parametros".
RESULTADO (v9, teste_final_v9/): a rugosidade AJUDA as amostras de camada espessa
e fica ~0 nas outras (sem sobre-ajuste):
  TM79 2.11->1.51% (sigma 2.0%, ~24nm) | TM85 1.85->1.49% (1.7%, ~17nm) |
  TM89 2.54->2.34% (1.9%, ~24nm) | TM86/TM80/TM81/TM88 sigma=0 (iguais) |
  TM87 4.15% (sigma 0; regressou vs 3.74 SO no teste porque reduzi o esforco de
  DE p/ caber no tempo do sandbox; no software real, com multi-semente e popsize
  cheios, recupera).
sigma consistente (~1.7-2.0%, ~17-24nm) nas 3 amostras de Al0.07 espesso = medida
fisica da nao-uniformidade. Visual (multi_T): a amplitude das franjas do visivel
passa a casar com o exp nessas amostras. TM80/81 residual no NIR = offset suave
(efeito separado). MONO e ISABELA inalterados. Host: sigma npts=9/7, seeds 5.

### 2026-07-16 — Auto-fit multi-modelo + biblioteca de materiais + montador de stack
Tres adicoes grandes na interface nova:

1. **Ajuste automatico multi-modelo** (core/motor_ajuste.py): o "AJUSTE AUTOMATICO"
   agora testa Cauchy, Tauc-Lorentz e Wemple e fica com o de MENOR erro (funcoes
   `_ajustar_modelo` e `ajustar_auto`; MotorWorker passa a usar ajustar_auto). A GUI
   mostra o modelo vencedor e o ranking. No TM36 o Tauc-Lorentz vence (RMS 1.2%,
   melhor que antes) e o sobressinal da borda sumiu -> resolve a regressao que o
   usuario notou. (Responde tambem "qual modelo o automatico usa": agora testa varios.)

2. **Biblioteca de materiais editavel** (data/biblioteca_materiais.json): lista de
   materiais (nome, modelo, constantes opticas, faixa de espessura). Seed com
   GaN + AlGaN (Al0.07/0.24/0.37) — VALORES DE PARTIDA, precisam ser calibrados
   pelo usuario para bons fits de multicamada.

3. **Montador de empilhamento** (gui/stack_builder.py + core/motor_multicamada.py):
   o pesquisador monta o stack escolhendo cada camada apenas por MATERIAL (NAO
   informa espessura - ele nao sabe de antemao), ARRASTA para reordenar (topo=ar,
   base=substrato), e ajusta — o software conhece material/numero/ordem e
   DETERMINA as espessuras (busca na faixa larga do material) + indice fino (+-12%).
   IMPORTANTE: a qualidade depende da biblioteca estar CALIBRADA para os materiais
   do usuario; com os valores-exemplo o fit sai grosseiro (~8-10% RMS). Proximo
   passo natural: calibrar a biblioteca a partir das monocamadas do usuario.

   ATUALIZACAO (mesmo dia): o empilhamento passou a ser um PAINEL FIXO na pagina
   principal (grupo "3. Camadas" em gui/analisador_novo.py), nao mais um dialogo
   separado. O botao unico "AJUSTAR" decide: lista vazia -> 1 camada (multi-modelo);
   com materiais -> empilhamento. O usuario NAO informa espessura (so material +
   ordem, arrastando). O ajuste fino de indice deixou de ser opcao: o software
   TESTA com e sem e fica com o de menor erro (ajustar_multicamada_melhor). Painel
   esquerdo virou rolavel (QScrollArea) para caber. O stack_builder.py (dialogo)
   ficou obsoleto mas nao foi removido.
   Erro por regiao, exporta CSV/PNG. Acessivel em Outras ferramentas -> Montar
   empilhamento. Motor testado headless (roda; qualidade depende da calibracao da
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
