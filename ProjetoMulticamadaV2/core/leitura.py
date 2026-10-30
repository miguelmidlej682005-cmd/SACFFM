"""leitura.py - Leitura e validacao de espectros (sem dependencia de Qt).

Usado pela interface grafica (gui/analisador_novo.py) e pela linha de
comando (cli.py).
"""
import numpy as np


def carregar_csv(path, coluna=1):
    """Le espectro (coluna x, coluna %T) de forma robusta.

    Aceita: cabecalho de texto ou sem cabecalho; delimitador , ; TAB ou espaco;
    virgula OU ponto como decimal; coluna x em COMPRIMENTO DE ONDA (nm) ou em
    ENERGIA (eV) - detecta e converte eV->nm. Usa as duas primeiras colunas
    numericas (x, %T); colunas extras (ex.: substrato no arquivo de multicamada)
    sao ignoradas aqui.
    """
    linhas = open(path, encoding='utf-8', errors='ignore').readlines()
    delim, ini = ',', 0
    for i, ln in enumerate(linhas):
        s = ln.strip()
        if not s:
            continue
        for d in ['\t', ';', ',', ' ']:   # ';' e TAB antes: '1,5;40,2' (virgula decimal)
            p = s.split(d)
            if len(p) < 2:
                continue
            try:
                float(p[0].replace(',', '.'))
                delim, ini = d, i
                break
            except ValueError:
                continue
        else:
            continue
        break
    xs, ys = [], []
    for ln in linhas[ini:]:
        s = ln.strip()
        if not s:
            continue
        p = s.split(delim) if delim != ' ' else s.split()
        if len(p) < 2:
            continue
        try:
            xv = float(p[0].replace(',', '.'))
            yv = float(p[coluna].replace(',', '.'))
            xs.append(xv); ys.append(yv)
        except (ValueError, IndexError):
            continue
    if not xs:
        return np.zeros((0, 2))
    d = np.column_stack([xs, ys])
    d = d[np.isfinite(d[:, 0]) & np.isfinite(d[:, 1])]
    # coluna x em energia (eV, valores ~1-6) em vez de nm (~200-1100)? converte.
    if len(d) and np.nanmax(d[:, 0]) < 50:
        d[:, 0] = 1239.84 / d[:, 0]
    return d[d[:, 0].argsort()]


MIN_PONTOS = 20


def validar_espectro(d, nome):
    """Confere se o arquivo lido e um espectro utilizavel.

    Retorna (ok, msg, em_fracao). ok=False: arquivo recusado (msg diz por que).
    ok=True com msg: avisos (dados estranhos, mas aceitos). em_fracao=True: a
    transmitancia parece estar em 0-1 em vez de 0-100 %."""
    n = 0 if d is None else len(d)
    if n < MIN_PONTOS or np.ptp(d[:, 0]) <= 0:
        return False, (f'"{nome}" nao tem um espectro valido: so {n} linhas com dois '
                       'numeros foram encontradas. O arquivo precisa de duas colunas '
                       'numericas: comprimento de onda (nm) ou energia (eV), e '
                       'transmitancia (%).'), False
    T = d[:, 1]
    avisos = []
    if np.mean(T < 0) > 0.05:
        avisos.append('mais de 5% dos pontos tem transmitancia negativa')
    if np.nanmax(T) > 120:
        avisos.append('ha transmitancias acima de 120%')
    return True, '; '.join(avisos), bool(np.nanmax(T) <= 1.5)


def n_substrato_medido(T_frac):
    """n de lâmina (2 superfícies, sem absorção): n = (1+sqrt(1-T²))/T."""
    T = np.clip(T_frac, 0.02, 0.999)
    return np.clip((1.0 + np.sqrt(np.clip(1 - T ** 2, 0.0, None))) / T, 1.0, 4.0)
