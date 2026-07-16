import numpy as np

# FUNÇÕES DIELÉTRICAS
def dielectric_cauchy(lam_nm,params):
    lam_um= lam_nm/1000.0
    n =params['A'] +params['B']/(lam_um**2)+params['C']/(lam_um**4)
    k =params['k_amp']* np.exp(params['k_exp']*(1240.0/lam_nm - 4.0))
    return n + 1j * k

def dielectric_wemple(lam_nm, params):
    E = 1239.84 /(lam_nm + 1e-9)
    E0 = params['E0_oscilMed']
    Ed = params['E_dispers']
    n_sq = 1 + (Ed * E0) / (E0**2 - E**2 + 1e-9)
    n = np.sqrt(np.abs(n_sq))
    k = params['k_amp'] * np.exp(2.0 * (E - E0/1.5))
    return n + 1j * k

def dielectric_drude(E, fator_plasma, gama_colis):
    if fator_plasma <= 1e-6: return 0j
    return - (fator_plasma**2) / (E**2 + 1j * gama_colis * E)

def dielectric_tauc_lorentz(E,A,E0_pico,C_alarg,Egap):
    eps2 = np.zeros_like(E)
    mask = E > Egap
    if np.any(mask):
        E_valid=E[mask]
        num=A * E0_pico * C_alarg * (E_valid - Egap)**2
        den = (E_valid**2 - E0_pico**2)**2 + C_alarg**2 * E_valid**2
        eps2[mask] = num / (den + 1e-15) / E_valid
        
    # Kramers-Kronig vetorizado — broadcasting (N,N), substitui loop O(N^2) em Python
    dE = np.abs(np.gradient(E))                        # pesos de integração
    E_i   = E[:, np.newaxis]                           # (N,1) pontos de avaliação
    E_j   = E[np.newaxis, :]                           # (1,N) variável de integração
    eps2j = eps2[np.newaxis, :]                        # (1,N)
    dEj   = dE[np.newaxis, :]                          # (1,N)
    diff_sq = E_j**2 - E_i**2                          # (N,N)
    safe    = np.abs(diff_sq) > 1e-5
    integrand = np.where(safe, E_j * eps2j / (diff_sq + 1e-30), 0.0)
    eps1 = (2.0 / np.pi) * np.sum(integrand * dEj, axis=1)
        
    return eps1 + 1j * eps2

def compute_complex_index(lam_nm, model_type, p):
    E_ev = 1239.84 / (lam_nm + 1e-9)
    # Tratamento de erro para evitar Nulos
    try:
        if "Cauchy" in model_type: return dielectric_cauchy(lam_nm, p)
        elif "Wemple" in model_type: return dielectric_wemple(lam_nm, p)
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
    n0 = 1.0 #ar
    
    M11 = np.ones_like(wavelengths_nm, dtype=complex)
    M12 = np.zeros_like(wavelengths_nm, dtype=complex)
    M21 = np.zeros_like(wavelengths_nm, dtype=complex)
    M22 = np.ones_like(wavelengths_nm, dtype=complex)
    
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
    r_sys = (n0 * B - C) / den
    R_film_sub = np.abs(r_sys)**2
    R_sub_air = np.abs((ns_complex - 1)/(ns_complex + 1))**2
    #denominador da reflexão interna
    den_final = 1 - R_film_sub * R_sub_air
    den_final = np.where(np.abs(den_final) < 1e-9, 1e-9, den_final)
    T_final = (T_film_sub * (1 - R_sub_air)) / den_final
    #garante que não retorna NaNs
    return np.nan_to_num(T_final, nan=0.0, posinf=0.0, neginf=0.0)