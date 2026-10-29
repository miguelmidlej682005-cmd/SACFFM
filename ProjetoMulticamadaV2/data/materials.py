"""materials.py - Modelos de dispersao disponiveis e materiais predefinidos.

MODEL_CONFIGS lista, para cada modelo, os parametros com (valor padrao, minimo,
maximo). Esses limites viram os bounds do otimizador e os campos do editor de
camada. MATERIAL_DB traz alguns materiais prontos para o editor de camadas da
interface antiga. A biblioteca calibrada usada no empilhamento fica em
data/biblioteca_materiais.json.
"""
# materials.py
# FORMATO MODEL_CONFIGS: [(key, valor_padrão, mínimo, máximo), ...]
# FORMATO MATERIAL_DB:   [(nome_ui, modelo_key, [(key, val, min, max), ...]), ...]
#
# Nomes de parâmetros correspondem ao que physics.py espera.
# Defaults escolhidos para ser fisicamente razoáveis para semicondutores
# típicos de gap largo (ZnO, GaN, CdS, TiO2, SiN...).

MODEL_CONFIGS = {
    "Cauchy (Transparente)": [
        ("espessura",  500.0,   10.0,  5000.0),
        ("A",          1.5,     1.0,   3.5),
        ("B",          0.01,   -0.5,   0.5),
        ("C",          0.001,  -0.1,   0.1),
        ("k_amp",      0.0,     0.0,   0.1),
        ("k_exp",      0.5,     0.0,   5.0),
    ],

    "Tauc-Lorentz (Semicondutor)": [
        # Defaults e bounds calibrados para semicondutores de gap largo (2–5 eV)
        # fator_plasma e gama_colis estão disponíveis mas partem de zero;
        # para dielétricos puros o usuário deve travá-los em zero.
        ("espessura",       500.0,   10.0,   5000.0),
        ("permissiv_fundo", 4.0,     1.5,    10.0),   # ε∞ típico: 3–6
        ("A",               100.0,   1.0,    500.0),
        ("E0_pico",         5.0,     2.0,    12.0),   # acima do gap
        ("C_alarg",         1.0,     0.15,   8.0),   # piso fisico: bordas de semicondutor tem alargamento minimo (fonon/desordem)
        ("Egap",            3.5,     1.0,    6.5),    # default alto, não 2.0!
        ("fator_plasma",    0.0,     0.0,    3.0),
        ("gama_colis",      0.1,     0.01,   2.0),
    ],

    "Tauc-Lorentz direto (Cristalino)": [
        # Mesma envoltoria do Tauc-Lorentz, mas eps2 ~ (E-Eg)^(1/2) perto do gap
        # (transicao direta em cristal: GaN, AlGaN, ZnO, GaAs, CdS...).
        ("espessura",       500.0,   10.0,   5000.0),
        ("permissiv_fundo", 3.0,     1.0,    10.0),
        ("A",               50.0,    0.5,    800.0),
        ("E0_pico",         6.0,     2.0,    15.0),
        ("C_alarg",         1.5,     0.05,   8.0),    # a nitidez da borda fica em Gamma_borda
        ("Egap",            3.5,     0.5,    6.5),
        ("Gamma_borda",     0.05,    0.01,   0.30),   # alargamento da borda (cauda Eu = 2*Gamma)
    ],

    "Wemple-DiDomenico (Físico)": [
        ("espessura",    500.0,   10.0,   5000.0),
        ("E0_oscilMed",  6.0,     1.0,    20.0),
        ("E_dispers",   15.0,     1.0,    50.0),
        ("k_amp",        0.0,     0.0,    0.5),
    ],

    "Drude-Lorentz (Metal/Condutor)": [
        ("espessura",        100.0,   5.0,    2000.0),
        ("eps_inf",          1.0,     1.0,    10.0),
        ("f",                5.0,     0.1,    30.0),
        ("E0_pico",          3.0,     0.5,    15.0),
        ("alarg_gamma",      0.5,     0.01,   5.0),
        ("fator_plasma",     5.0,     0.1,    20.0),
        ("gama_colis",       0.5,     0.01,   5.0),
    ],
}

MATERIAL_DB = [
    (
        "Vidro (BK7)",
        "Cauchy (Transparente)",
        [
            ("espessura", 1_000_000.0, 100.0,   2_000_000.0),
            ("A",         1.5046,      1.40,    1.65),
            ("B",         0.0042,      0.0,     0.02),
            ("C",         0.0,        -0.01,    0.01),
            ("k_amp",     0.0,         0.0,     0.001),
            ("k_exp",     0.0,         0.0,     1.0),
        ],
    ),
    (
        "SiN (Nitreto de Silício)",
        "Tauc-Lorentz (Semicondutor)",
        [
            ("espessura",       200.0,  10.0,   2000.0),
            ("permissiv_fundo", 2.1,    1.5,    4.0),
            ("A",               150.0,  10.0,   500.0),
            ("E0_pico",         6.5,    4.0,    10.0),
            ("C_alarg",         2.5,    0.1,    8.0),
            ("Egap",            3.1,    2.5,    4.0),
            ("fator_plasma",    0.0,    0.0,    0.1),
            ("gama_colis",      0.1,    0.01,   0.5),
        ],
    ),
    (
        "ZnO (Óxido de Zinco)",
        "Tauc-Lorentz (Semicondutor)",
        [
            ("espessura",       300.0,  10.0,   3000.0),
            ("permissiv_fundo", 3.7,    2.0,    6.0),
            ("A",               120.0,  10.0,   400.0),
            ("E0_pico",         5.5,    4.0,    9.0),
            ("C_alarg",         1.5,    0.1,    6.0),
            ("Egap",            3.37,   2.8,    4.2),
            ("fator_plasma",    0.0,    0.0,    0.1),
            ("gama_colis",      0.1,    0.01,   0.5),
        ],
    ),
    (
        "TiO2 (Rutilo)",
        "Cauchy (Transparente)",
        [
            ("espessura", 150.0,  10.0,  2000.0),
            ("A",         2.488,  2.0,   3.2),
            ("B",         0.013,  0.0,   0.1),
            ("C",         0.0,   -0.05,  0.05),
            ("k_amp",     0.001,  0.0,   0.05),
            ("k_exp",     1.0,    0.0,   5.0),
        ],
    ),
]
