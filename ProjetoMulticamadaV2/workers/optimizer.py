"""optimizer.py - Workers de otimizacao da interface ANTIGA (gui/main_window.py).

OptimizationWorker: ajuste generico de um empilhamento qualquer (evolucao
diferencial global + refino TRF ponderado), com parametros travados pelo usuario.
TwoPhaseWorker: otimizacao automatica em duas fases (1: espessura e fundo
dieletrico na regiao transparente; 2: absorcao/bandgap), com limites tirados da
pre-analise de Swanepoel.

A interface nova (gui/analisador_novo.py) usa os motores de core/ no lugar destes.
"""
import numpy as np
import traceback
from PyQt5.QtCore import QObject, pyqtSignal
from scipy.optimize import differential_evolution, least_squares
from core.physics import transfer_matrix_multilayer, compute_complex_index

# Parâmetros considerados "de absorção UV" — travados na Fase 1 (IR Focus)
ABSORPTION_PARAM_NAMES = {
    'A', 'Egap', 'C_alarg', 'k_amp', 'k_exp',
    'fator_plasma', 'gama_colis', 'f', 'alarg_gamma'
}

class OptimizationWorker(QObject):
    """Ajuste generico de multicamadas em uma unica fase.

    Sinais: update_plot (T parcial para o grafico ao vivo), finished (camadas
    finais, T simulada e MSE) e log (mensagens de progresso).
    """
    update_plot = pyqtSignal(dict)
    finished    = pyqtSignal(dict)
    log         = pyqtSignal(str)

    def __init__(self, target_T, lam, nk_sub, layers_to_optimize,
                 weight_vector=None, frozen_set=None):
        """
        Parameters
        ----------
        target_T      : np.ndarray — transmissão experimental normalizada [0-1]
        lam           : np.ndarray — comprimentos de onda (nm)
        nk_sub        : tuple (n_sub, k_sub)
        layers_to_optimize : list of layer dicts (com 'params_config')
        weight_vector : np.ndarray ou None — pesos por ponto espectral (len == len(lam))
        frozen_set    : set of (layer_idx, param_key) — parâmetros NÃO otimizados
        """
        super().__init__()
        self.target_T   = target_T
        self.lam        = lam
        self.nk_sub     = nk_sub
        self.layers     = layers_to_optimize
        self.is_running = True
        self.frozen_set = frozen_set if frozen_set is not None else set()

        # Downsampling para a DE: usa ~150 pontos em vez de 911
        # Com KK vetorizado, N=150 é ~100x mais rapido que loop N=911
        step = max(1, len(lam) // 150)
        self._lam_de   = lam[::step]
        self._tgt_de   = target_T[::step]
        self._ns_de    = (nk_sub[0][::step], nk_sub[1][::step])
        if weight_vector is not None:
            self._wt_de = np.asarray(weight_vector, dtype=float)[::step]
        else:
            self._wt_de = np.ones(len(self._lam_de), dtype=float)
        w_sum = self._wt_de.sum()
        self._wt_de = (self._wt_de / w_sum * len(self._lam_de)) if w_sum > 1e-12 else np.ones_like(self._wt_de)

        # Vetor de pesos para a avaliacao final (TRF, full resolution)
        if weight_vector is not None:
            w = np.asarray(weight_vector, dtype=float)
        else:
            w = np.ones(len(lam), dtype=float)
        w_sum = w.sum()
        self.weight_vector = (w / w_sum * len(lam)) if w_sum > 1e-12 else np.ones_like(w)

        # Constrói mapa apenas dos parâmetros LIVRES (não travados)
        self.flat_bounds = []
        self.param_map   = []
        for idx, layer in enumerate(self.layers):
            if 'params_config' not in layer:
                continue
            for entry in layer['params_config']:
                key, val, vmin, vmax = entry[0], entry[1], entry[2], entry[3]
                if (idx, key) not in self.frozen_set:
                    self.flat_bounds.append((vmin, vmax))
                    self.param_map.append((idx, key))

    # ------------------------------------------------------------------
    def reconstruct_layers(self, flat_params):
        """Recria lista de camadas aplicando os parâmetros livres."""
        current_layers = []
        for l in self.layers:
            new_l = l.copy()
            new_l['params'] = l['params'].copy()
            current_layers.append(new_l)
        for i, val in enumerate(flat_params):
            layer_idx, key = self.param_map[i]
            current_layers[layer_idx]['params'][key] = val
        return current_layers

    # ------------------------------------------------------------------
    def kk_auditor(self, flat_params):
        """Penalidade por violação causal de Kramers-Kronig."""
        try:
            layers = self.reconstruct_layers(flat_params)
            total_penalty = 0
            for layer in layers:
                nk = compute_complex_index(self.lam, layer['model'], layer['params'])
                n, k = nk.real, nk.imag
                dn = np.gradient(n)
                dk = np.gradient(k)
                violation = np.sum(np.where((dk > 0) & (dn > 0.1), 1, 0))
                total_penalty += violation
            return total_penalty
        except Exception:
            return 1e6

    # ------------------------------------------------------------------
    def objective_function(self, flat_params):
        """MSE ponderado no array reduzido (usado pela DE)."""
        if not self.is_running:
            return 1e6
        try:
            current_layers = self.reconstruct_layers(flat_params)
            T_sim = transfer_matrix_multilayer(
                self._lam_de, current_layers, self._ns_de[0], self._ns_de[1]
            )
            if not np.all(np.isfinite(T_sim)):
                return 1e9
            residuals_sq = (T_sim - self._tgt_de) ** 2
            wmse = np.average(residuals_sq, weights=self._wt_de)
            penalty = self.kk_auditor(flat_params) * 1e-6
            return wmse + penalty
        except Exception:
            return 1e9

    # ------------------------------------------------------------------
    def run(self):
        """Roda a evolucao diferencial e o refino TRF. Sempre emite finished,
        mesmo em caso de erro, para a interface reabilitar os botoes.
        """
        try:
            n_free   = len(self.flat_bounds)
            n_total  = sum(len(l.get('params_config', [])) for l in self.layers)
            n_frozen = n_total - n_free

            active_regions = self._describe_weights()
            self.log.emit(
                f"Iniciando ajuste multicamadas ({len(self.layers)} camadas) | "
                f"{n_free} livres, {n_frozen} travados | {active_regions}"
            )

            if n_free == 0:
                self.log.emit("⚠ Nenhum parâmetro livre! Destrave parâmetros ou mude a fase.")
                # avisa o fim mesmo assim, senao a interface fica esperando para sempre
                self.finished.emit({'final_layers': self.layers, 'T_sim': None,
                                    'mse': float('nan')})
                return

            # ---- Evolução Diferencial Global ----
            res_global = differential_evolution(
                self.objective_function,
                bounds   = self.flat_bounds,
                maxiter  = 25,
                popsize  = 15,
                disp     = False,
                callback = self.callback_de,
                strategy = 'best1bin',
                polish   = False
            )

            # ---- Resíduos ponderados para Levenberg-Marquardt / TRF ----
            w_sqrt = np.sqrt(self.weight_vector)

            def residuals_fn(flat_params):
                """Residuos ponderados (raiz dos pesos espectrais) para o least_squares."""
                current_layers = self.reconstruct_layers(flat_params)
                T_sim = transfer_matrix_multilayer(
                    self.lam, current_layers, self.nk_sub[0], self.nk_sub[1]
                )
                diff = (T_sim - self.target_T) * w_sqrt
                return np.where(np.isfinite(diff), diff, 1e6)

            try:
                self.log.emit("Refinando solução localmente (TRF ponderado)...")
                bounds_lo = np.array(self.flat_bounds)[:, 0]
                bounds_hi = np.array(self.flat_bounds)[:, 1]
                res_local = least_squares(
                    residuals_fn, x0=res_global.x,
                    bounds=(bounds_lo, bounds_hi),
                    method='trf', loss='soft_l1'
                )
                final_flat = res_local.x
                final_mse  = float(np.mean(res_local.fun ** 2))
            except Exception as e:
                self.log.emit(f"Aviso: Refinamento local falhou ({e}). Usando resultado global.")
                final_flat = res_global.x
                final_mse  = float(res_global.fun)

            final_layers = self.reconstruct_layers(final_flat)
            final_T = transfer_matrix_multilayer(
                self.lam, final_layers, self.nk_sub[0], self.nk_sub[1]
            )
            self.finished.emit({
                'final_layers': final_layers,
                'T_sim'       : final_T,
                'mse'         : final_mse
            })

        except Exception as e:
            self.log.emit(f"Erro Crítico no Worker: {e}")
            self.log.emit(traceback.format_exc())
            # Sinaliza o fim mesmo com erro, para reabilitar a interface.
            self.finished.emit({
                'final_layers': self.layers, 'T_sim': None, 'mse': float('nan')
            })

    # ------------------------------------------------------------------
    def callback_de(self, xk, convergence=None):
        """Callback da Evolução Diferencial — atualiza gráfico em tempo real."""
        if not self.is_running:
            return True
        try:
            current_layers = self.reconstruct_layers(xk)
            T_sim = transfer_matrix_multilayer(
                self.lam, current_layers, self.nk_sub[0], self.nk_sub[1]
            )
            if np.all(np.isfinite(T_sim)):
                self.update_plot.emit({'T': T_sim})
        except Exception:
            pass

    # ------------------------------------------------------------------
    def _describe_weights(self):
        """Descreve o vetor de pesos em texto para o log."""
        w = self.weight_vector
        if np.allclose(w, 1.0):
            return "Pesos: UNIFORME"
        mid = len(self.lam) // 2
        w_uv = w[:mid].mean()
        w_ir = w[mid:].mean()
        if w_ir > w_uv * 1.5:
            return f"Pesos: IR DOMINANTE (λ>{self.lam[mid]:.0f}nm)"
        elif w_uv > w_ir * 1.5:
            return f"Pesos: UV DOMINANTE (λ<{self.lam[mid]:.0f}nm)"
        return "Pesos: PERSONALIZADO"


# ══════════════════════════════════════════════════════════════════════════════
# Otimizacao automatica em duas fases
# ══════════════════════════════════════════════════════════════════════════════

# Parametros que pertencem a absorcao (travados na Fase 1, livres na Fase 2)
_ABSORB = {'A', 'Egap', 'C_alarg', 'k_amp', 'k_exp',
           'fator_plasma', 'gama_colis', 'f', 'alarg_gamma'}

# Parametros de fundo dielétrico (livres na Fase 1, travados na Fase 2)
_BACKGROUND = {'permissiv_fundo', 'eps_inf'}


class TwoPhaseWorker(QObject):
    """
    Executa as duas fases de otimizacao automaticamente em sequencia.

    Fase 1 — Espessura + fundo dielétrico
      Parametros livres : espessura, permissiv_fundo
      Pesos espectrais  : alto para λ > (lam_edge + 50 nm)   [região transparente]
      Objetivo          : ancora o periodo e a amplitude das franjas

    Fase 2 — Absorcao / Bandgap
      Parametros livres : todos exceto espessura e permissiv_fundo
      Pesos espectrais  : alto para λ < (lam_edge + 120 nm)  [regiao de absorcao]
      Objetivo          : ajusta borda de absorcao, E0, C, k

    Os cortes sao calculados automaticamente a partir da pre-analise (lam_edge).
    Os bounds sao apertados usando restricoes fisicas (E0 > Egap, etc.).
    """

    update_plot = pyqtSignal(dict)
    finished    = pyqtSignal(dict)
    log         = pyqtSignal(str)

    # ------------------------------------------------------------------
    def __init__(self, target_T, lam, nk_sub, layers, pre_analysis=None):
        """Le a pre-analise (borda, Egap, espessura, n das franjas) e monta, para cada
        camada, limites fisicos apertados: espessura ancorada em n*d das franjas,
        Egap na faixa estimada e E0 sempre acima do gap.
        """
        super().__init__()
        self.target_T   = target_T
        self.lam        = lam
        self.nk_sub     = nk_sub
        self.is_running = True
        self.pre        = pre_analysis or {}

        # Valores da pre-analise (com fallbacks conservadores)
        self.lam_edge  = float(self.pre.get('lam_edge')       or 350.0)
        self.egap_est  = float(self.pre.get('egap_estimate')  or 3.5)
        self.egap_min  = float(self.pre.get('egap_min')       or max(0.5, self.egap_est - 0.6))
        self.egap_max  = float(self.pre.get('egap_max')       or self.egap_est + 1.2)
        d_est          = float(self.pre.get('d_estimate')     or 300.0)

        # Bounds fisicos para d derivados do produto optico n*d das franjas.
        # nd_optical = lambda1*lambda2 / (2*(lambda2-lambda1)) e independe de n.
        # Com n_min_fisico = 2.0 (n do filme >= n do substrato para este material):
        #   d_max_fisico = nd_optical / n_min
        # Isso impede que o otimizador encontre d=480nm com n=1.5 (fisicamente impossivel).
        nd_optical = self.pre.get('nd_optical')
        n_min_fis  = 2.0   # n minimo fisico para semicondutor de gap largo
        n_max_fis  = 3.8   # n maximo fisico

        # Indice do filme estimado por Swanepoel (mediana das franjas).
        # Quando disponivel, ancora a espessura E o indice, evitando que o
        # otimizador caia numa solucao espuria de baixo n / baixa espessura.
        n_fr = list(self.pre.get('n_at_fringes', {}).values())
        self.n_film_est = float(np.median(n_fr)) if n_fr else None

        if nd_optical and self.n_film_est:
            # d ancorado no produto optico n*d usando o n estimado (robusto)
            d_center = nd_optical / self.n_film_est
            d_min = d_center * 0.75
            d_max = d_center * 1.25
        elif nd_optical:
            d_min = nd_optical / n_max_fis
            d_max = nd_optical / n_min_fis
        else:
            d_min = float(self.pre.get('d_min') or max(50.0, d_est * 0.5))
            d_max = float(self.pre.get('d_max') or d_est * 1.6)

        # Garante que d_est esta dentro dos bounds fisicos
        d_est = np.clip(d_est, d_min, d_max)

        # permissiv_fundo (~ n^2 na regiao transparente, com A travado no minimo).
        # Se temos o n de Swanepoel, apertamos os bounds em torno de n_est^2;
        # senao, usamos o lower bound fisico conservador.
        if self.n_film_est:
            eps_inf_center = self.n_film_est ** 2
            eps_inf_min    = max(2.5, (self.n_film_est - 0.25) ** 2)
            eps_inf_max    = min(12.0, (self.n_film_est + 0.35) ** 2)
        else:
            eps_inf_center = None
            eps_inf_min = max(2.5, n_min_fis**2 - 1.5)   # = max(2.5, 2.5) = 2.5
            eps_inf_max = 12.0

        # Copia profunda e aplica bounds informados
        self.layers = []
        for layer in layers:
            l = layer.copy()
            l['params']       = layer['params'].copy()
            l['locked_params'] = set(layer.get('locked_params', set()))
            new_pc = []
            for entry in layer.get('params_config', []):
                k, v, mn, mx = entry[0], entry[1], entry[2], entry[3]
                if k == 'espessura':
                    v, mn, mx = d_est, d_min, d_max
                    l['params']['espessura'] = d_est
                elif k == 'Egap':
                    v, mn, mx = self.egap_est, self.egap_min, self.egap_max
                    l['params']['Egap'] = self.egap_est
                elif k == 'E0_pico':
                    mn = self.egap_est + 0.3
                    mx = self.egap_est + 6.0
                    v  = max(mn, min(v, mx))
                    l['params']['E0_pico'] = v
                elif k in ('permissiv_fundo', 'eps_inf'):
                    mn = eps_inf_min
                    mx = eps_inf_max
                    if eps_inf_center is not None:
                        v = float(np.clip(eps_inf_center, mn, mx))
                    else:
                        v = max(mn, min(v, mx))
                    l['params'][k] = v
                elif k == 'fator_plasma':
                    mx = min(mx, 1.5)
                elif k == 'gama_colis':
                    mx = min(mx, 1.0)
                elif k == 'A':
                    mx = min(mx, 300.0)
                    # Fase 1 usa A=minimo para desacoplar KK de permissiv_fundo.
                    # Com A~0: eps1_KK~0 e n~sqrt(permissiv_fundo).
                    # Isso permite ao otimizador encontrar permissiv_fundo correto
                    # sem interferencia do oscilador de Tauc-Lorentz.
                    v = mn
                    l['params']['A'] = mn
                new_pc.append((k, v, mn, mx))
            l['params_config'] = new_pc
            self.layers.append(l)

    # ------------------------------------------------------------------
    def _run_de_trf(self, layers, frozen_set, weight_vector, phase_label):
        """
        Executa DE global + refinamento TRF para um conjunto de camadas/parametros.
        Retorna (final_layers, final_T, mse).
        """
        # Downsampling para DE
        step      = max(1, len(self.lam) // 150)
        lam_de    = self.lam[::step]
        tgt_de    = self.target_T[::step]
        ns_de     = (self.nk_sub[0][::step], self.nk_sub[1][::step])
        w_de      = weight_vector[::step]
        w_sum     = w_de.sum()
        w_de_norm = (w_de / w_sum * len(w_de)) if w_sum > 1e-12 else np.ones_like(w_de)

        # Mapa de parametros livres
        flat_bounds, param_map = [], []
        for idx, layer in enumerate(layers):
            for entry in layer.get('params_config', []):
                k, v, mn, mx = entry[0], entry[1], entry[2], entry[3]
                if (idx, k) not in frozen_set:
                    flat_bounds.append((mn, mx))
                    param_map.append((idx, k))

        n_free = len(flat_bounds)
        if n_free == 0:
            self.log.emit(f"  {phase_label}: nenhum parametro livre.")
            T_sim = transfer_matrix_multilayer(
                self.lam, layers, self.nk_sub[0], self.nk_sub[1])
            mse = float(np.mean((T_sim - self.target_T) ** 2))
            return layers, T_sim, mse

        self.log.emit(f"  {phase_label}: {n_free} livres | "
                      f"corte={self._cutoff_desc(weight_vector)}")

        def reconstruct(flat):
            """Copia as camadas e escreve nelas os valores livres de flat (via param_map)."""
            cl = []
            for l in layers:
                nl = l.copy(); nl['params'] = l['params'].copy(); cl.append(nl)
            for i, val in enumerate(flat):
                li, key = param_map[i]
                cl[li]['params'][key] = val
            return cl

        def obj_de(flat):
            """MSE ponderado na grade reduzida, usado pela evolucao diferencial."""
            if not self.is_running:
                return 1e6
            try:
                cl   = reconstruct(flat)
                Tsim = transfer_matrix_multilayer(lam_de, cl, ns_de[0], ns_de[1])
                if not np.all(np.isfinite(Tsim)):
                    return 1e9
                return float(np.average((Tsim - tgt_de) ** 2, weights=w_de_norm))
            except Exception:
                return 1e9

        def cb_de(xk, convergence=None):
            """Callback da DE: envia a T atual para o grafico; retornar True interrompe."""
            if not self.is_running:
                return True
            try:
                cl   = reconstruct(xk)
                Tsim = transfer_matrix_multilayer(
                    self.lam, cl, self.nk_sub[0], self.nk_sub[1])
                if np.all(np.isfinite(Tsim)):
                    self.update_plot.emit({'T': Tsim})
            except Exception:
                pass

        res_de = differential_evolution(
            obj_de, bounds=flat_bounds,
            maxiter=25, popsize=15,
            disp=False, callback=cb_de,
            strategy='best1bin', polish=False,
            seed=42
        )

        # Refinamento TRF em resolucao completa
        w_full     = weight_vector
        w_sum_f    = w_full.sum()
        w_full_n   = (w_full / w_sum_f * len(w_full)) if w_sum_f > 1e-12 else np.ones_like(w_full)
        w_sqrt     = np.sqrt(w_full_n)

        def residuals(flat):
            """Residuos ponderados na resolucao completa para o refino TRF."""
            try:
                cl   = reconstruct(flat)
                Tsim = transfer_matrix_multilayer(
                    self.lam, cl, self.nk_sub[0], self.nk_sub[1])
                diff = (Tsim - self.target_T) * w_sqrt
                return np.where(np.isfinite(diff), diff, 1e6)
            except Exception:
                return np.full(len(self.lam), 1e6)

        try:
            self.log.emit(f"  {phase_label}: refinamento TRF...")
            blo = np.array(flat_bounds)[:, 0]
            bhi = np.array(flat_bounds)[:, 1]
            res_trf = least_squares(residuals, x0=res_de.x,
                                    bounds=(blo, bhi),
                                    method='trf', loss='soft_l1')
            final_flat = res_trf.x
            mse = float(np.mean(res_trf.fun ** 2))
        except Exception as e:
            self.log.emit(f"  TRF falhou ({e}), usando resultado DE.")
            final_flat = res_de.x
            mse = float(res_de.fun)

        final_layers = reconstruct(final_flat)
        final_T = transfer_matrix_multilayer(
            self.lam, final_layers, self.nk_sub[0], self.nk_sub[1])
        return final_layers, final_T, mse

    # ------------------------------------------------------------------
    def _cutoff_desc(self, w):
        """Texto curto dizendo se os pesos favorecem o IR ou o UV (para o log)."""
        mid = len(self.lam) // 2
        if w[:mid].mean() < w[mid:].mean():
            return f"IR dominante (λ>{self.lam[mid]:.0f}nm)"
        return f"UV dominante (λ<{self.lam[mid]:.0f}nm)"

    # ------------------------------------------------------------------
    def _log_layer(self, layers):
        """Escreve no log os parametros finais de cada camada."""
        for i, l in enumerate(layers):
            self.log.emit(f"  Camada {i+1}: {l.get('ui_name','?')}")
            for k, v in l['params'].items():
                self.log.emit(f"    {k}: {v:.4f}")

    # ------------------------------------------------------------------
    def run(self):
        """Executa a Fase 1 (pesos altos acima de lam_edge + 50 nm, so espessura e
        fundo livres) e depois a Fase 2 (pesos uniformes, so absorcao livre) e
        emite finished com o resultado final.
        """
        try:
            # Cortes calculados a partir da borda de absorcao
            # Fase 1: inclui TODAS as franjas (acima da borda + 50nm)
            # ex. lam_edge=328 → cut1=378 → picos em 417,532,772nm ficam dentro
            cut1 = self.lam_edge + 50.0
            # Fase 2: cobre borda de absorcao + visivel (peso uniforme é suficiente
            # porque espessura já esta travada)
            w1 = np.where(self.lam >= cut1, 10.0, 0.1)
            w2 = np.ones_like(self.lam)   # uniforme: sem risco de confusao franja/absorcao

            self.log.emit(
                f"Otimizacao automatica | "
                f"lam_edge={self.lam_edge:.0f}nm | "
                f"Egap_est={self.egap_est:.3f}eV | "
                f"Fase 1: λ>{cut1:.0f}nm alto peso"
            )
            self.log.emit(
                "  Fase 1 parametros livres: espessura, permissiv_fundo  "
                "(A=minimo para desacoplar KK)"
            )

            # ── Fase 1: geometria ─────────────────────────────────────
            # Frozen: tudo exceto espessura e permissiv_fundo/eps_inf
            frozen1 = set()
            for idx, layer in enumerate(self.layers):
                for entry in layer.get('params_config', []):
                    k = entry[0]
                    if k not in ('espessura', 'permissiv_fundo', 'eps_inf'):
                        frozen1.add((idx, k))

            layers1, T1, mse1 = self._run_de_trf(
                self.layers, frozen1, w1, "Fase 1")

            d1   = layers1[0]['params'].get('espessura', float('nan'))
            pf1  = layers1[0]['params'].get('permissiv_fundo', float('nan'))
            n1   = pf1 ** 0.5 if pf1 > 0 else float('nan')
            self.log.emit(
                f"Fase 1 concluida | MSE={mse1:.4e} | "
                f"espessura={d1:.1f}nm | "
                f"permissiv_fundo={pf1:.4f} (n_eff={n1:.3f})"
            )

            if not self.is_running:
                # Interrompido pelo usuario: emite o resultado parcial da Fase 1
                # para que a interface volte ao normal (senao os botoes ficam travados).
                self.log.emit("Interrompido pelo usuario apos a Fase 1.")
                self.finished.emit({
                    'final_layers': layers1, 'T_sim': T1, 'mse': mse1
                })
                return

            # ── Fase 2: modelo optico ─────────────────────────────────
            # Frozen: apenas espessura. permissiv_fundo LIVRE para reajustar
            # conforme A cresce (n² = permissiv_fundo + eps1_KK(A)).
            self.log.emit(
                "  Fase 2 parametros livres: permissiv_fundo, A, E0_pico, "
                "C_alarg, Egap, fator_plasma, gama_colis"
            )
            frozen2 = set()
            for idx in range(len(layers1)):
                frozen2.add((idx, 'espessura'))

            layers2, T2, mse2 = self._run_de_trf(
                layers1, frozen2, w2, "Fase 2")

            self.log.emit(f"Fase 2 concluida | MSE={mse2:.4e}")
            self._log_layer(layers2)

            self.finished.emit({
                'final_layers': layers2,
                'T_sim'       : T2,
                'mse'         : mse2,
            })

        except Exception as e:
            self.log.emit(f"Erro no TwoPhaseWorker: {e}")
            self.log.emit(traceback.format_exc())
            # Mesmo em caso de erro, sinaliza o fim para reabilitar a interface.
            self.finished.emit({
                'final_layers': self.layers, 'T_sim': None, 'mse': float('nan')
            })
