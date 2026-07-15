# Versão experimental — amortecimento de franjas

Esta pasta é um **laboratório de experimentação**, separado do app principal.
Nada aqui é importado pela interface — você pode mexer à vontade sem risco de
quebrar o programa estável.

## Por que existe

Testando o TM36 contra o gabarito, descobrimos que o problema **não estava no
otimizador**, e sim no **modelo de transmissão**: alimentando a matriz de
transferência padrão (`core/physics.py`) com o `n`, `k` e espessura exatos do
gabarito, as franjas saíam **profundas demais** (mínimo ~35%) contra o
experimental (~67%). A causa é a forte reflexão da interface ar→filme (o índice
salta de 1 para ~2.3), que o modelo padrão não amortece.

O gabarito usa parâmetros de rugosidade (`rug`, `Xrug`) justamente para isso.

## O que esta versão adiciona (`physics_rugosidade.py`)

1. **Rugosidade de superfície** via camada EMA de Bruggeman (mistura filme+ar no
   topo): suaviza a transição de índice e reduz a reflexão, amortecendo as franjas.
2. **Não-uniformidade de espessura (Δd)**: integra T sobre uma distribuição de
   espessuras — mecanismo clássico de Swanepoel que "lava" as franjas.
3. **Substrato pela fórmula correta de 2 superfícies** (`T = 4s/(s+1)²`).

## Como rodar

A partir da raiz do projeto (`ProjetoMulticamadaV2`):

```
python experimental/ajuste_experimental.py FILME.csv SUBSTRATO.csv --gabarito GABARITO.csv --saida saida.png
```

Ele faz pré-análise + ajuste (com rugosidade e Δd livres, Egap ancorado) e salva
um PNG comparando com o gabarito.

## Resultado atual no TM36

| Grandeza | Este modelo | Gabarito |
|---|---|---|
| Espessura | ~356 nm | 342 nm |
| Egap | 3.83 eV | 3.96 eV |
| n (633 nm) | ~2.40 | 2.29 |
| MSE (T) | ~4.5e-2 | 6.1e-5 |

O **índice e a espessura ficam próximos do gabarito** e as franjas são bem mais
amortecidas que no modelo padrão (MSE ~3× melhor). Ainda **não** chega na
precisão do gabarito — fechar essa diferença exigiria replicar o modelo de
rugosidade/média exato dele (convolução específica), o que é um passo maior.

## Ideias para continuar experimentando

- Rugosidade com gradiente de vários passos (em vez de uma camada EMA única).
- Ancorar o Egap com faixa ainda mais estreita, ou estimá-lo por Tauc plot.
- Modelar a absorção do substrato no NIR (o T do substrato cai para ~85% em
  1100 nm, o que hoje é lido erroneamente como índice alto).
- Convolução com a função de fenda do espectrômetro (largura de banda).
