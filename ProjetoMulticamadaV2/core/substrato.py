"""
substrato.py - Substrato espesso tratado como lamina INCOERENTE e ABSORVENTE.

Por que existe: a versao anterior convertia a transmitancia medida do substrato
nu em indice pela formula de lamina transparente, n = (1+sqrt(1-T^2))/T, com
k = 0. Onde o vidro ABSORVE (borossilicato corta abaixo de ~320 nm, isto e,
acima de ~3,9 eV) essa formula inventa um indice falso (n -> 2,5 ... 4,0) e o
modelo passa a ver um substrato transparente: a queda de T causada pelo vidro
era atribuida ao FILME, o que prendia o gap das amostras ricas em Al perto de
4,0 eV (a borda do vidro, nao a do AlGaN).

Agora:
  - n_sub vem da regiao em que o vidro transmite (onde a formula vale);
  - a perda medida (corte no UV e queda no NIR) vira transmitancia interna tau,
    guardada como k_sub equivalente para uma lamina de espessura SUB_ESPESSURA_NM:
        tau = exp(-4*pi*k_sub*D/lambda)
  - os motores usam  T = T_fs * tau * (1 - R_sa) / (1 - R_sf * R_sa * tau^2),
    com R_sf a refletancia da pilha vista do substrato.
Onde tau ~ 0 o vidro nao deixa passar luz: o modelo da T ~ 0 independentemente
do filme, e esses pontos deixam de influenciar os parametros do filme.
"""
import numpy as np

SUB_ESPESSURA_NM = 1.2e6      # 1,2 mm (borossilicato 13x13x1,2 mm, Horta et al. 2023)


def tau(lam, k_sub):
    """Transmitancia interna da lamina de substrato (1 = sem absorcao)."""
    k = np.asarray(k_sub, float)
    if not np.any(k > 0):
        return np.ones_like(np.asarray(lam, float))
    return np.exp(-4.0 * np.pi * np.clip(k, 0.0, None) * SUB_ESPESSURA_NM / np.asarray(lam, float))


def substrato_do_medido(lam, T_sub, frac_transparente=0.97, n_fixo=None):
    """(n_sub, k_sub) a partir da transmitancia medida do substrato nu (0-1).

    n: mediana da formula de lamina transparente nos pontos com T >= 97% do
       maximo (onde o vidro de fato nao absorve), usado como constante.
    k: da transmitancia interna tau que reproduz a T medida com esse n:
       T = (1-R)^2 tau / (1 - R^2 tau^2)  ->  resolve tau  ->  k equivalente.
    """
    lam = np.asarray(lam, float)
    T = np.clip(np.asarray(T_sub, float), 0.0, 0.999)
    Tm = T.max()
    sel = T >= frac_transparente * Tm
    n_pts = (1.0 + np.sqrt(np.clip(1 - T[sel] ** 2, 0, None))) / np.clip(T[sel], 1e-3, None)
    n = float(np.clip(np.median(n_pts), 1.3, 2.2)) if n_fixo is None else float(n_fixo)
    R = ((n - 1) / (n + 1)) ** 2
    a = R ** 2 * T; b = (1 - R) ** 2
    with np.errstate(divide='ignore', invalid='ignore'):
        t = np.where(a > 1e-12, (-b + np.sqrt(b * b + 4 * a * T)) / (2 * a), T / b)
    t = np.clip(np.nan_to_num(t, nan=0.0), 1e-8, 1.0)
    k = -lam * np.log(t) / (4.0 * np.pi * SUB_ESPESSURA_NM)
    return np.full_like(lam, n), k
