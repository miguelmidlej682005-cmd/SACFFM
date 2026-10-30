# Verificação e análises do artigo

Scripts usados para as análises de validação do artigo (versão de 30/10/2026).
Não são usados pela interface. Rode a partir da pasta `ProjetoMulticamadaV2`.

| arquivo | o que faz |
|---|---|
| `verif_tmm.py` | compara o modelo direto com o pacote independente `tmm` (1 a 4 camadas) |
| `jac.py` | covariância e SVD do Jacobiano (mesma lógica de `core/incerteza.py`) |
| `run_jac_mono.py`, `run_jac_multi.py` | incerteza nas 10 monocamadas e nos 8 empilhamentos reais |
| `synth_mono.py` | benchmark de monocamadas sintéticas com parâmetros conhecidos |
| `identif.py`, `mapa.py`, `mc2.py`, `fig_mapa.py` | mapa de identificabilidade das bicamadas sintéticas |
| `*.json` | casos e resultados usados nas tabelas e figuras |

Alguns scripts ainda apontam para pastas da sessão em que foram escritos
(por exemplo `/home/claude/w/...` para os dados das amostras e os ajustes
salvos). Troque esses caminhos pelos da sua máquina antes de rodar.
