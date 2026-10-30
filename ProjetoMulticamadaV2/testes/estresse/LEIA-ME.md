# Testes de estresse da interface

`robo.py` abre a janela do SACFFM (sem mostrar na tela) e faz o que um usuário
faria sem fechar o programa: carrega várias amostras seguidas, troca a ordem
filme/substrato, clica AJUSTAR várias vezes, troca de gráfico durante o
ajuste, carrega arquivos inválidos, exporta para pastas bloqueadas e, no
cenário `macaco`, faz ações aleatórias. Ele grava um JSON com cada passo,
cada checagem (por exemplo, se o resultado mostrado é do filme carregado) e
qualquer exceção.

Uso (na pasta ProjetoMulticamadaV2):

    set SACFFM_AMOSTRAS=C:\caminho\Amostras_SACFFM     (pastas 1_monocamadas e 2_multicamadas)
    python testes/estresse/gerar_arquivos_ruins.py . %SACFFM_AMOSTRAS%\1_monocamadas\S_50_60.csv
    python testes/estresse/robo.py . sequencia_mono saida.json
    set SEMENTE=4 & set PASSOS=150 & python testes/estresse/robo.py . macaco saida.json

Cenários: sequencia_mono, ordem_substrato, ajuste_repetido,
trocar_filme_durante_ajuste, multicamada, arquivos_ruins, ferramentas,
fechar_durante_ajuste, manual_bordas, trocar_durante_empilhamento, macaco,
exportar_bloqueado.
