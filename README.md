# SACFFM

**Software de Análise e Caracterização de Filmes Finos Multicamadas.**

Programa em Python, com interface gráfica, que extrai espessura, índice de
refração (n, k), coeficiente de absorção e bandgap de filmes finos a partir de
**um único espectro de transmitância** (UV-Vis-NIR). Funciona para monocamadas
de composição desconhecida e para empilhamentos de várias camadas, e deixa
explícito o que a transmitância consegue ou não determinar.

Desenvolvido na Iniciação Científica no Laboratório de Plasmas e Processos
(LPP) do Instituto Tecnológico de Aeronáutica (ITA), com orientação do
Prof. Douglas Leite. Validado em filmes de GaN e AlGaN crescidos por
*magnetron sputtering* reativo.

## O que o programa faz

- **Monocamada desconhecida:** testa vários modelos de dispersão (Cauchy,
  Tauc-Lorentz, Tauc-Lorentz de gap direto, Wemple-DiDomenico) e escolhe o de
  menor erro. A pré-análise de Swanepoel fornece o chute inicial de espessura,
  índice e gap, sem precisar de gabarito.
- **Empilhamento (multicamada):** o usuário informa a sequência de materiais
  (topo → substrato) a partir de uma biblioteca calibrada em monocamadas. O
  ajuste determina a espessura de cada camada e, de forma ancorada, o índice e
  o gap. A espessura óptica total medida no espaçamento das franjas é usada
  como restrição física.
- **Física:** matriz de transferência (Abelès/Macleod), substrato espesso,
  incoerente e absorvente, cauda de Urbach, não-uniformidade de espessura e
  gradiente de índice opcional.
- **Diagnóstico:** incerteza de cada parâmetro (covariância do Jacobiano), erro RMS por região (borda, visível, NIR), aviso de
  parâmetro no limite da busca, trechos em que n/k/α são extrapolação e corte
  do substrato (gap não determinável).
- **Ferramentas:** mapa de erro 2D com cortes 1D, laboratório virtual
  (simulação com sliders), ajuste manual com parâmetros travados, exportação de
  dados (CSV) e figuras (PNG/PDF).

## Como rodar

Requer Python 3.9 ou mais recente.

```bash
cd ProjetoMulticamadaV2
pip install -r requirements.txt
python analisador.py        # ou: python main.py
```

No Windows também dá para abrir com dois cliques em `abrir_SACFFM.bat`.

Uso básico: **Carregar filme** (CSV com λ em nm ou E em eV e %T), **Carregar
substrato** (espectro do substrato nu), marcar **Amostra desconhecida** (ou
montar o empilhamento) e clicar em **Ajustar**.

## Testes

```bash
cd ProjetoMulticamadaV2
pip install pytest tmm
python -m pytest testes
```

Os testes conferem o modelo direto em casos analíticos, contra o pacote
independente `tmm` e o Kramers-Kronig numérico contra a forma fechada.

## Estrutura do código

```
ProjetoMulticamadaV2/
├── analisador.py            ponto de entrada da interface atual
├── main.py                  atalho para analisador.py
├── main_antigo.py           interface antiga (mantida para consulta)
├── core/                    física e motores de ajuste (sem interface)
│   ├── physics.py           modelos de dispersão e matriz de transferência
│   ├── motor_ajuste.py      ajuste automático de monocamada
│   ├── motor_multicamada.py ajuste de empilhamento
│   ├── pre_analysis.py      pré-análise de Swanepoel (chute inicial)
│   ├── incerteza.py         incerteza por parâmetro (Jacobiano)
│   ├── franjas.py           espessura óptica pelas franjas
│   ├── substrato.py         substrato incoerente e absorvente
│   ├── preprocess.py        reamostragem em energia
│   └── recipes.py           receitas por fases (interface antiga)
├── data/
│   ├── materials.py         modelos e limites dos parâmetros
│   └── biblioteca_materiais.json  biblioteca calibrada (GaN/AlGaN)
├── gui/                     janelas PyQt5
│   ├── analisador_novo.py   janela principal atual
│   ├── mapa_erro.py         mapa de erro
│   ├── simulator.py         laboratório virtual
│   ├── layer_editor.py      editor de camada
│   └── ...                  janelas da interface antiga
├── workers/optimizer.py     otimizadores da interface antiga
├── testes/                  testes automaticos (python -m pytest testes)
├── verificacao/             scripts das analises de validacao do artigo
└── experimental/            testes de modelos (não usados pela interface)
```

Os motores de `core/` funcionam sem interface gráfica, por exemplo:

```python
from core.motor_ajuste import ajustar_auto
r = ajustar_auto(lam_nm, T_filme, n_sub, k_sub)
print(r['modelo'], r['params']['espessura'], r['params']['Egap'])
```

## Referências principais

- R. Swanepoel, *J. Phys. E* 16 (1983) 1214.
- G. E. Jellison Jr., F. A. Modine, *Appl. Phys. Lett.* 69 (1996) 371 (Tauc-Lorentz).
- H. A. Macleod, *Thin-Film Optical Filters* (matriz de transferência).
- Horta et al., *Surfaces and Interfaces* 40 (2023) 103023 (amostras de referência de AlGaN).

## Licença

MIT. Veja [LICENSE](LICENSE).
