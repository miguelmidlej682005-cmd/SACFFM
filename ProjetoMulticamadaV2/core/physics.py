"""physics.py - Fisica optica do SACFFM: modelos de dispersao e matriz de transferencia.

Modelos de constantes opticas (n + ik em funcao de lambda ou de E):
  - Cauchy (dieletrico transparente, com cauda de absorcao exponencial opcional);
  - Wemple-DiDomenico (oscilador unico);
  - Tauc-Lorentz (semicondutor amorfo, Kramers-Kronig analitico);
  - Tauc-Lorentz direto (cristal de gap direto, borda (E-Eg)^(1/2) suavizada);
  - Drude-Lorentz (metal/condutor) e termo de Drude de portadores livres.

transfer_matrix_multilayer() calcula a transmitancia do empilhamento de filmes
finos (coerentes) sobre um substrato espesso (incoerente), na formulacao de
Abeles/Macleod com incidencia normal.

Convencoes: lambda em nm, energia em eV (E = 1239,84 / lambda).
"""
import numpy as np

# FUNÇÕES DIELÉTRICAS
def dielectric_cauchy(lam_nm,params):
    """Indice complexo de Cauchy: n = A + B/lam^2 + C/lam^4 (lam em um) e
    k = k_amp*exp(k_exp*(E - 4 eV)), uma cauda de absorcao exponencial simples.
    """
    lam_um= lam_nm/1000.0
    n =params['A'] +params['B']/(lam_um**2)+params['C']/(lam_um**4)
    k =params['k_amp']* np.exp(params['k_exp']*(1240.0/lam_nm - 4.0))
    return n + 1j * k

def dielectric_wemple(lam_nm, params):
    """Indice de Wemple-DiDomenico (oscilador unico):
    n^2 = 1 + Ed*E0 / (E0^2 - E^2), com E0 = energia media do oscilador e
    Ed = energia de dispersao. k e uma cauda exponencial empirica (k_amp).
    """
    E = 1239.84 /(lam_nm + 1e-9)
    E0 = params['E0_oscilMed']
    Ed = params['E_dispers']
    n_sq = 1 + (Ed * E0) / (E0**2 - E**2 + 1e-9)
    n = np.sqrt(np.abs(n_sq))
    k = params['k_amp'] * np.exp(2.0 * (E - E0/1.5))
    return n + 1j * k

def dielectric_drude(E, fator_plasma, gama_colis):
    """Contribuicao de Drude (portadores livres) para a permissividade:
    eps = -wp^2 / (E^2 + i*gama*E). Retorna 0 quando nao ha plasma.
    """
    if fator_plasma <= 1e-6: return 0j
    return - (fator_plasma**2) / (E**2 + 1j * gama_colis * E)

def dielectric_tauc_lorentz(E, A, E0_pico, C_alarg, Egap):
    """Tauc-Lorentz (Jellison & Modine, APL 69, 371, 1996 + errata).

    eps2 da forma usual e eps1 pela expressao ANALITICA de Kramers-Kronig.
    A versao anterior integrava KK numericamente sobre a PROPRIA grade pedida,
    so dentro da faixa medida: o indice mudava com a grade (n(633) do GaN
    saia 2,455 na grade completa e 2,11 avaliado em 3 pontos) e a absorcao
    acima da faixa medida era ignorada. A forma analitica e exata e nao
    depende da grade (validada contra KK numerico fino ate a 4a casa).
    """
    E = np.asarray(E, float)
    A, E0, C, Eg = float(A), float(E0_pico), float(C_alarg), float(Egap)
    eps2 = np.zeros_like(E)
    m = E > Eg
    if np.any(m):
        Ev = E[m]
        eps2[m] = A * E0 * C * (Ev - Eg) ** 2 / ((Ev ** 2 - E0 ** 2) ** 2 + C ** 2 * Ev ** 2) / Ev
    C = max(C, 1e-6)
    a_ln = (Eg ** 2 - E0 ** 2) * E ** 2 + Eg ** 2 * C ** 2 - E0 ** 2 * (E0 ** 2 + 3 * Eg ** 2)
    a_at = (E ** 2 - E0 ** 2) * (E0 ** 2 + Eg ** 2) + Eg ** 2 * C ** 2
    al = np.sqrt(max(4 * E0 ** 2 - C ** 2, 1e-12))
    ga = np.sqrt(max(E0 ** 2 - C ** 2 / 2, 1e-12))
    z4 = (E ** 2 - ga ** 2) ** 2 + al ** 2 * C ** 2 / 4
    with np.errstate(divide='ignore', invalid='ignore'):
        t1 = A * C * a_ln / (2 * np.pi * z4 * al * E0) * np.log(
            (E0 ** 2 + Eg ** 2 + al * Eg) / (E0 ** 2 + Eg ** 2 - al * Eg))
        t2 = -A * a_at / (np.pi * z4 * E0) * (
            np.pi - np.arctan((2 * Eg + al) / C) + np.arctan((al - 2 * Eg) / C))
        t3 = 4 * A * E0 * Eg * (E ** 2 - ga ** 2) / (np.pi * z4 * al) * (
            np.arctan((al + 2 * Eg) / C) + np.arctan((al - 2 * Eg) / C))
        t4 = -A * E0 * C * (E ** 2 + Eg ** 2) / (np.pi * z4 * E) * np.log(np.abs(E - Eg) / (E + Eg))
        t5 = 2 * A * E0 * C * Eg / (np.pi * z4) * np.log(
            np.abs(E - Eg) * (E + Eg) / np.sqrt((E0 ** 2 - Eg ** 2) ** 2 + Eg ** 2 * C ** 2))
    eps1 = np.nan_to_num(t1 + t2 + t3 + t4 + t5)
    return eps1 + 1j * eps2

# ── Gap DIRETO (cristalino) ──────────────────────────────────────────────────
# O Tauc-Lorentz parte de eps2 ~ (E-Eg)^2, forma deduzida para AMORFOS. Em
# semicondutores cristalinos de gap direto (GaN, AlGaN, ZnO, GaAs, CdS...) a
# absorcao interbanda sobe como (E-Eg)^(1/2): a borda e mais abrupta.
# Num filme real a borda e alargada (desordem, flutuacao de composicao, fonons).
# Usa-se a raiz SUAVIZADA  g = sqrt(G*ln(1+exp((E-Eg)/G))):
#   E-Eg >> G  ->  sqrt(E-Eg)              (transicao direta)
#   E-Eg << -G ->  sqrt(G)*exp((E-Eg)/2G)  (cauda exponencial de Urbach, Eu = 2G)
# continua e suave em Eg (sem degrau em alfa nem bico em n). Envoltoria Lorentz
# igual a do T-L. eps1 por Kramers-Kronig NUMERICO numa grade FIXA (independe da
# grade pedida), metodo da subtracao no polo.
def _g_borda(xi, Eg, G):
    """Raiz suavizada da borda direta: sqrt(G*ln(1+exp((E-Eg)/G))).
    O corte em x > 30 evita overflow da exponencial.
    """
    x = (xi - Eg) / G
    sp = np.where(x > 30, x, np.log1p(np.exp(np.minimum(x, 30))))
    return np.sqrt(G * sp)

def _eps2_direto(xi, A, E0, C, Eg, G):
    """eps2 do modelo de gap direto: borda suavizada _g_borda vezes a envoltoria Lorentz."""
    return A * E0 * E0 * C * _g_borda(xi, Eg, G) / (((xi ** 2 - E0 ** 2) ** 2 + C ** 2 * xi ** 2) * xi)

def _grade_kk(Eg, G, Emax):
    """Grade fixa de integracao para o Kramers-Kronig numerico do modelo direto.
    Densa (passo <= G/6) perto da borda e geometrica (esparsa) ate Emax no UV.
    Retorna (pontos medios, pesos de integracao, limite inferior).
    """
    lo = max(0.02, Eg - 25 * G)
    h = min(G / 6, 0.02)
    a = np.arange(lo + h / 2, Eg + 2.0, h)                     # densa na borda
    b = np.geomspace(Eg + 2.0, Emax, 400)                       # esparsa no UV
    xb = 0.5 * (b[1:] + b[:-1]); wb = np.diff(b)
    return np.concatenate([a, xb]), np.concatenate([np.full(a.size, h), wb]), lo

def dielectric_direto(E, A, E0_pico, C_alarg, Egap, Gamma_borda=0.05, Emax=200.0):
    """Permissividade do Tauc-Lorentz de gap DIRETO (cristalino).

    eps2 vem de _eps2_direto e eps1 de Kramers-Kronig numerico na grade fixa de
    _grade_kk, usando o metodo da subtracao no polo (subtrai f(E) no integrando e
    soma a parte analitica pv), para nao depender da grade pedida pelo usuario.
    """
    E = np.asarray(E, float)
    A, E0, C, Eg = float(A), float(E0_pico), max(float(C_alarg), 1e-3), float(Egap)
    G = max(float(Gamma_borda), 0.005)
    eps2 = _eps2_direto(E, A, E0, C, Eg, G)
    xi, w, lo = _grade_kk(Eg, G, Emax)
    f = xi * _eps2_direto(xi, A, E0, C, Eg, G)
    fE = E * eps2
    den = xi[None, :] ** 2 - E[:, None] ** 2
    with np.errstate(divide='ignore', invalid='ignore'):
        integ = np.where(np.abs(den) > 1e-12, (f[None, :] - fE[:, None]) / den, 0.0)
        I = integ @ w
        pv = np.log(np.abs((Emax - E) * (lo + E) / ((Emax + E) * (lo - E)))) / (2 * E)
    eps1 = (2 / np.pi) * (I + fE * np.nan_to_num(pv))
    return np.nan_to_num(eps1) + 1j * eps2

def compute_complex_index(lam_nm, model_type, p):
    """Indice complexo N = n + ik do modelo pedido, avaliado em lam_nm.

    O modelo e escolhido pelo nome (substring): 'Cauchy', 'Wemple', 'direto',
    'Tauc' ou 'Drude'. Para os modelos de permissividade retorna sqrt(eps).
    Se a conta falhar (parametro invalido), devolve N = 1,5 (vidro) para o
    otimizador nao quebrar; o erro grande desse ponto o descarta naturalmente.
    """
    E_ev = 1239.84 / (lam_nm + 1e-9)
    # Tratamento de erro para evitar Nulos
    try:
        if "Cauchy" in model_type: return dielectric_cauchy(lam_nm, p)
        elif "Wemple" in model_type: return dielectric_wemple(lam_nm, p)
        elif "direto" in model_type:
            eps = p['permissiv_fundo'] + 0j
            eps += dielectric_direto(E_ev, p['A'], p['E0_pico'], p['C_alarg'], p['Egap'], p.get('Gamma_borda', 0.05))
            return np.sqrt(eps)
        elif "Tauc" in model_type:
            eps = p['permissiv_fundo'] + 0j
            eps += dielectric_tauc_lorentz(E_ev, p['A'], p['E0_pico'], p['C_alarg'], p['Egap'])
            if p['fator_plasma'] > 0: eps += dielectric_drude(E_ev, p['fator_plasma'], p['gama_colis'])
            return np.sqrt(eps)
        elif "Drude" in model_type:
            eps = p['eps_inf'] + 0j
            num = p['f']**2
            den = (p['E0_pico']**2 - E_ev**2) - 1j * p['alarg_gamma'] * E_ev
            eps += num/den
            eps += dielectric_drude(E_ev, p['fator_plasma'], p['gama_colis'])
            return np.sqrt(eps)
    except Exception:
        return np.ones_like(lam_nm, dtype=complex) * 1.5 #retorna vidro em caso de erro matemático
    return np.ones_like(lam_nm, dtype=complex)

#matriz de transferência
def transfer_matrix_multilayer(wavelengths_nm, layer_list, n_sub, k_sub):
    """Transmitancia de um empilhamento de filmes sobre substrato espesso.

    layer_list: lista de dicts {'model': nome do modelo, 'params': {... 'espessura'}},
    na ordem ar -> substrato. Cada camada entra com sua matriz caracteristica 2x2
    (filmes coerentes). O substrato e tratado como lamina INCOERENTE: soma em
    intensidade das reflexoes multiplas entre a interface filme/substrato e a face
    traseira substrato/ar. Retorna T (0-1) por comprimento de onda.
    """
    n0 = 1.0 #ar
    
    M11 = np.ones_like(wavelengths_nm, dtype=complex)
    M12 = np.zeros_like(wavelengths_nm, dtype=complex)
    M21 = np.zeros_like(wavelengths_nm, dtype=complex)
    M22 = np.ones_like(wavelengths_nm, dtype=complex)
    # produto na ordem inversa (pilha vista do substrato), para a reflexao de volta
    P11 = np.ones_like(wavelengths_nm, dtype=complex)
    P12 = np.zeros_like(wavelengths_nm, dtype=complex)
    P21 = np.zeros_like(wavelengths_nm, dtype=complex)
    P22 = np.ones_like(wavelengths_nm, dtype=complex)
    
    for layer in layer_list:
        model = layer['model']
        params = layer['params']
        d = params['espessura']
        n_complex = compute_complex_index(wavelengths_nm, model, params)
        #se n for muito pequeno (metal perfeito) adiciona um epsilon
        n_complex = np.where(np.abs(n_complex) < 1e-9, 1e-9+0j, n_complex)
        phi = 2 * np.pi * n_complex * d / wavelengths_nm
        
        # CORREÇÃO AQUI: Limita apenas a componente imaginária para não travar a matriz (Não zera mais o gráfico inteiro)
        phi = phi.real + 1j * np.clip(phi.imag, None, 50.0)
        
        cos_phi = np.cos(phi)
        sin_phi = np.sin(phi)
        
        m11 = cos_phi
        m12 = -1j * sin_phi / n_complex 
        m21 = -1j * n_complex * sin_phi
        m22 = cos_phi
        
        new_M11 = M11 * m11 + M12 * m21
        new_M12 = M11 * m12 + M12 * m22
        new_M21 = M21 * m11 + M22 * m21
        new_M22 = M21 * m12 + M22 * m22
        
        M11, M12, M21, M22 = new_M11, new_M12, new_M21, new_M22
        P11, P12, P21, P22 = (m11 * P11 + m12 * P21, m11 * P12 + m12 * P22,
                              m21 * P11 + m22 * P21, m21 * P12 + m22 * P22)

    ns_complex = n_sub + 1j * k_sub

    # Formulacao padrao (Abeles/Macleod): [B;C] = M[1; ns]; T = 4 n0 Re(ns)/|n0 B + C|^2.
    # (A versao anterior trocava os fatores n0/ns entre M11..M22, deixando os vales
    #  das franjas ~2x fundos demais e a transmitancia media baixa demais.)
    B = M11 + M12 * ns_complex
    C = M21 + M22 * ns_complex
    den = n0 * B + C
    #segurança final
    den = np.where(np.abs(den) < 1e-15, 1e-15, den)
    t_sys = 2 * n0 / den
    T_film_sub = np.abs(t_sys)**2 * np.real(ns_complex) / n0
    # refletancia da pilha vista do SUBSTRATO (a luz refletida na face de tras
    # volta por esse lado; difere da vista do ar quando o filme absorve)
    Bp = P11 + P12 * n0
    Cp = P21 + P22 * n0
    dp = ns_complex * Bp + Cp
    dp = np.where(np.abs(dp) < 1e-15, 1e-15, dp)
    R_sub_film = np.abs((ns_complex * Bp - Cp) / dp)**2
    R_sub_air = np.abs((ns_complex - 1)/(ns_complex + 1))**2
    # substrato espesso, incoerente e absorvente (tau = transmitancia interna)
    from core.substrato import tau as _tau_sub
    tq = _tau_sub(wavelengths_nm, k_sub)
    #denominador da reflexão interna
    den_final = 1 - R_sub_film * R_sub_air * tq ** 2
    den_final = np.where(np.abs(den_final) < 1e-9, 1e-9, den_final)
    T_final = (T_film_sub * tq * (1 - R_sub_air)) / den_final
    #garante que não retorna NaNs
    return np.nan_to_num(T_final, nan=0.0, posinf=0.0, neginf=0.0)