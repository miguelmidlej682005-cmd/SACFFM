"""recipes.py - Receitas de otimizacao por fases (usadas pela interface antiga).

get_recipe() olha os modelos das camadas e decide a estrategia: com semicondutor
e dieletrico juntos, primeiro ancora a espessura na regiao transparente (NIR) com
os parametros de absorcao travados e depois libera a absorcao para extrair o gap.
apply_weights() gera o vetor de pesos por regiao espectral para o erro.
"""
import numpy as np

# Lista de parâmetros que controlam a absorção (K)
ABSORBING_PARAMS = [
    'Egap', 'k_amp', 'k_exp', 'C_alarg', 'E0_pico', 
    'A', 'fator_plasma', 'gama_colis'
]

def get_recipe(layers):
    """Lê a composição da amostra e retorna as fases de otimização"""
    models = [l['model'] for l in layers]
    has_semiconductor = any("Tauc" in m or "Wemple" in m for m in models)
    has_dielectric = any("Cauchy" in m for m in models)
    
    if has_semiconductor and has_dielectric:
        return [
            {
                "nome": "Fase 1: Transparência (Ancorar Espessura)", 
                "peso_nir": 10.0, "peso_uv": 0.1, 
                "travar_absorventes": True, "max_iter": 40
            },
            {
                "nome": "Fase 2: Absorção (Extrair Bandgap)", 
                "peso_nir": 1.0, "peso_uv": 10.0, 
                "travar_absorventes": False, "max_iter": 60
            }
        ]
    else:
        return [
            {
                "nome": "Otimização Global Padrão", 
                "peso_nir": 1.0, "peso_uv": 1.0, 
                "travar_absorventes": False, "max_iter": 80
            }
        ]

def apply_weights(lam, peso_nir, peso_uv):
    """Gera o vetor de pesos para a função de erro (MSE)"""
    weights = np.ones_like(lam)
    weights[lam >= 600] = peso_nir
    weights[lam <= 500] = peso_uv
    return weights