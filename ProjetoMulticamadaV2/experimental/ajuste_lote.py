"""
ajuste_lote.py — Processa uma PASTA inteira de espectros de uma vez.

Para cada arquivo .csv de filme na pasta, roda o ajuste experimental
(rugosidade + Δd + Egap ancorado) contra um substrato comum e junta tudo
numa tabela-resumo, além de salvar um gráfico por amostra.

Uso:
    python experimental/ajuste_lote.py PASTA_FILMES SUBSTRATO.csv [--saida PASTA_RESULTADOS]

Formato dos CSV: 3 linhas de cabeçalho, colunas λ(nm), %T (igual ao TM36).
Rode a partir da raiz do projeto (ProjetoMulticamadaV2).

Observação: este script ajusta cada amostra como UMA camada efetiva. Para as
heteroestruturas multicamada (TM79-89), o resultado é um "índice/espessura
efetivos" — útil como primeira aproximação, mas o ajuste camada-a-camada com
as composições conhecidas é um passo à parte.
"""

import sys, os, glob, csv, traceback

_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
if _ROOT not in sys.path:
    sys.path.append(_ROOT)

from experimental.ajuste_experimental import ajustar


def rodar_lote(pasta_filmes, substrato_csv, pasta_saida='resultados_lote'):
    """Ajusta todos os CSV de pasta_filmes contra o mesmo substrato e grava
    um PNG por amostra e o resumo.csv em pasta_saida.
    """
    os.makedirs(pasta_saida, exist_ok=True)
    sub_abs = os.path.abspath(substrato_csv)

    arquivos = sorted(glob.glob(os.path.join(pasta_filmes, '*.csv')))
    # não trata o próprio substrato como amostra
    arquivos = [a for a in arquivos if os.path.abspath(a) != sub_abs]

    if not arquivos:
        print(f'Nenhum CSV encontrado em {pasta_filmes}')
        return

    print(f'{len(arquivos)} amostras encontradas. Substrato: {os.path.basename(substrato_csv)}\n')
    linhas = []
    for i, film in enumerate(arquivos, 1):
        nome = os.path.splitext(os.path.basename(film))[0]
        print(f'[{i}/{len(arquivos)}] {nome} ...')
        png = os.path.join(pasta_saida, f'{nome}.png')
        try:
            r = ajustar(film, substrato_csv, gabarito_csv=None, saida=png)
            if r:
                r['amostra'] = nome
                linhas.append(r)
                print(f'    d={r["espessura_nm"]:.0f}nm Egap={r["Egap_eV"]:.2f}eV '
                      f'n={r["n_633"]:.2f} MSE={r["MSE"]:.2e}')
        except Exception as e:
            print(f'    FALHOU: {e}')
            traceback.print_exc()

    # tabela-resumo
    if linhas:
        cols = ['amostra', 'espessura_nm', 'Egap_eV', 'n_633',
                'rugosidade_nm', 'delta_d_nm', 'MSE']
        resumo = os.path.join(pasta_saida, 'resumo.csv')
        with open(resumo, 'w', newline='') as f:
            w = csv.DictWriter(f, fieldnames=cols, extrasaction='ignore')
            w.writeheader()
            for l in linhas:
                w.writerow(l)
        print(f'\nResumo salvo em: {resumo}')
        print(f'Gráficos por amostra em: {pasta_saida}/')
    else:
        print('\nNenhum ajuste concluído com sucesso.')


if __name__ == '__main__':
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument('pasta_filmes')
    ap.add_argument('substrato')
    ap.add_argument('--saida', default='resultados_lote')
    a = ap.parse_args()
    rodar_lote(a.pasta_filmes, a.substrato, a.saida)
