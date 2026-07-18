# Análise: o que a amplitude das franjas por região revela (TM79) — para o relatório

## Contexto
Seguindo **exatamente o diagrama** — TM79 = GaN + Al0.07Ga0.93N, com os materiais
tirados dos filmes de referência corretos (GaN = S_0_60; Al0.07 = S_75_90) — o
ajuste reproduz o **período** das franjas em todo o espectro (a espessura óptica
n·d está correta: d ≈ 398 nm GaN / 871 nm Al0.07). Ou seja, seguir o diagrama
acerta a estrutura; o IR "encaixa". Mesmo assim o RMS total fica ~4,4%, e o
motivo é físico e específico — não é erro de composição.

## Observação-chave: amplitude das franjas (experimental vs modelo)
| Região | Amplitude experimental | Amplitude modelo (sem rugosidade) |
|---|---|---|
| Visível / UV-próximo (400–600 nm) | ~41 % | ~51 % (forte demais) |
| NIR (750–1100 nm) | ~20 % | ~20 % (casa) |

O excesso de amplitude do modelo é **dependente do comprimento de onda**: forte no
UV/visível e desprezível no NIR.

## Interpretação física
Essa dependência é a **assinatura de rugosidade de interface / não-uniformidade
de espessura**. O amortecimento de franjas por rugosidade escala como
`exp(-(2π·σ/λ)²)` (fator tipo Debye-Waller): é forte em λ curto (UV) e some em λ
longo (IR) — exatamente o padrão observado.

**Confirmação:** adicionando um espalhamento de espessura (~1,5 %) ao modelo, a
amplitude no visível cai de 51 % para 45 % (aproximando dos 41 % experimentais)
e o RMS da borda melhora de 3,6 % para 2,7 %. No NIR, um espalhamento *uniforme*
super-amortece (cai para 17 % vs 20 % exp) — sinal de que o modelo correto é a
rugosidade **λ-dependente** (σ de interface), não um Δd uniforme.

**Conclusão:** a discrepância NÃO é erro de material/composição (o período casa
com o diagrama). É a assinatura da rugosidade/não-uniformidade real das amostras
(esperado em empilhamentos espessos de AlGaN/GaN sobre Si). Na prática, a
**dependência da amplitude das franjas com a região está medindo essa
rugosidade**. Trocar o material só "consertou" o período (IR) porque a amplitude
excessiva no UV é um efeito separado — a rugosidade — que nenhum ajuste de
composição corrige.

## Resíduo secundário (a investigar)
No NIR há um offset suave (modelo ~5 % abaixo do experimental) e um leve
batimento no resíduo. Sugere um efeito adicional menor: dispersão do índice no
NIR, uma camada interfacial fina, ou o índice do substrato. Menor que o efeito
de rugosidade, mas anotado.

## Consequência para o software (proposta, geral)
O motor de **monocamada** já modela não-uniformidade via Δd; o motor de
**multicamada não**. Adicionar rugosidade/Δp ao TMM de multicamada (fator
`exp(-(2π·σ/λ)²)` nas interfaces, ou média gaussiana de espessura) é uma melhoria
**geral, válida para qualquer material**, que (a) melhora os fits de empilhamento
e (b) permite **reportar a rugosidade σ como um parâmetro físico extraído** de
cada amostra.

Figura: `VersaoRecenteICLPP/teste_TM79_TM89/TM79_analise_regioes.png`
(experimental vs modelo sem/COM espalhamento + resíduo por região).
