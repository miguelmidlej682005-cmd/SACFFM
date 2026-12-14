"""optimizer.py - Optimization workers written for the OLD interface (not included).

OptimizationWorker: generic fit of any stack (global differential
evolution + weighted TRF refinement), with parameters locked by the user.
TwoPhaseWorker: automatic optimization in two phases (1: thickness and dielectric
background in the transparent region; 2: absorption/bandgap), with bounds taken from the
Swanepoel pre-analysis.

The current interface (gui/main_window.py) uses the engines in core/ instead of these.
"""
import numpy as np
import traceback
from PyQt5.QtCore import QObject, pyqtSignal
from scipy.optimize import differential_evolution, least_squares
from core.physics import transfer_matrix_multilayer, compute_complex_index

# Parameters considered "UV absorption" ones — locked in Phase 1 (IR Focus)
ABSORPTION_PARAM_NAMES = {
    'A', 'Egap', 'C_alarg', 'k_amp', 'k_exp',
    'fator_plasma', 'gama_colis', 'f', 'alarg_gamma'
}

class OptimizationWorker(QObject):
    """Generic multilayer fit in a single phase.

    Signals: update_plot (partial T for the live plot), finished (final
    layers, simulated T and MSE) and log (progress messages).
    """
    update_plot = pyqtSignal(dict)
    finished    = pyqtSignal(dict)
    log         = pyqtSignal(str)

    def __init__(self, target_T, lam, nk_sub, layers_to_optimize,
                 weight_vector=None, frozen_set=None):
        """
        Parameters
        ----------
        target_T      : np.ndarray — normalized measured transmission [0-1]
        lam           : np.ndarray — wavelengths (nm)
        nk_sub        : tuple (n_sub, k_sub)
        layers_to_optimize : list of layer dicts (with 'params_config')
        weight_vector : np.ndarray or None — weights per spectral point (len == len(lam))
        frozen_set    : set of (layer_idx, param_key) — parameters NOT optimized
        """
        super().__init__()
        self.target_T   = target_T
        self.lam        = lam
        self.nk_sub     = nk_sub
        self.layers     = layers_to_optimize
        self.is_running = True
        self.frozen_set = frozen_set if frozen_set is not None else set()

        # Downsampling for the DE: uses ~150 points instead of 911
        # With vectorized KK, N=150 is ~100x faster than a loop with N=911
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

        # Vector of weights for the final evaluation (TRF, full resolution)
        if weight_vector is not None:
            w = np.asarray(weight_vector, dtype=float)
        else:
            w = np.ones(len(lam), dtype=float)
        w_sum = w.sum()
        self.weight_vector = (w / w_sum * len(lam)) if w_sum > 1e-12 else np.ones_like(w)

        # Builds the map of the FREE parameters only (not locked)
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
        """Rebuild the list of layers applying the free parameters."""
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
        """Penalty for a causal violation of Kramers-Kronig."""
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
        """Weighted MSE on the reduced array (used by the DE)."""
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
        """Run the differential evolution and the TRF refinement. Always emits finished,
        even in case of error, so that the interface re-enables the buttons.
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
                # signal the end anyway, otherwise the interface waits forever
                self.finished.emit({'final_layers': self.layers, 'T_sim': None,
                                    'mse': float('nan')})
                return

            # ---- Global Differential Evolution ----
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

            # ---- Weighted residuals for Levenberg-Marquardt / TRF ----
            w_sqrt = np.sqrt(self.weight_vector)

            def residuals_fn(flat_params):
                """Weighted residuals (square root of the spectral weights) for least_squares."""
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
            # Signal the end even on error, to re-enable the interface.
            self.finished.emit({
                'final_layers': self.layers, 'T_sim': None, 'mse': float('nan')
            })

    # ------------------------------------------------------------------
    def callback_de(self, xk, convergence=None):
        """Differential Evolution callback — updates the plot in real time."""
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
        """Describe the weight vector as text for the log."""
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
# Automatic optimization in two phases
# ══════════════════════════════════════════════════════════════════════════════

# Parameters that belong to the absorption (locked in Phase 1, free in Phase 2)
_ABSORB = {'A', 'Egap', 'C_alarg', 'k_amp', 'k_exp',
           'fator_plasma', 'gama_colis', 'f', 'alarg_gamma'}

# Dielectric background parameters (free in Phase 1, locked in Phase 2)
_BACKGROUND = {'permissiv_fundo', 'eps_inf'}


class TwoPhaseWorker(QObject):
    """
    Runs the two optimization phases automatically in sequence.

    Phase 1 — Thickness + dielectric background
      Free parameters   : espessura, permissiv_fundo
      Spectral weights  : high for λ > (lam_edge + 50 nm)   [transparent region]
      Goal              : anchors the period and amplitude of the fringes

    Phase 2 — Absorption / Bandgap
      Free parameters   : all except espessura and permissiv_fundo
      Spectral weights  : high for λ < (lam_edge + 120 nm)  [absorption region]
      Goal              : fits the absorption edge, E0, C, k

    The cuts are computed automatically from the pre-analysis (lam_edge).
    The bounds are tightened using physical constraints (E0 > Egap, etc.).
    """

    update_plot = pyqtSignal(dict)
    finished    = pyqtSignal(dict)
    log         = pyqtSignal(str)

    # ------------------------------------------------------------------
    def __init__(self, target_T, lam, nk_sub, layers, pre_analysis=None):
        """Read the pre-analysis (edge, Egap, thickness, n from the fringes) and build, for each
        layer, tight physical bounds: thickness anchored to n*d from the fringes,
        Egap in the estimated range and E0 always above the gap.
        """
        super().__init__()
        self.target_T   = target_T
        self.lam        = lam
        self.nk_sub     = nk_sub
        self.is_running = True
        self.pre        = pre_analysis or {}

        # Values from the pre-analysis (with conservative fallbacks)
        self.lam_edge  = float(self.pre.get('lam_edge')       or 350.0)
        self.egap_est  = float(self.pre.get('egap_estimate')  or 3.5)
        self.egap_min  = float(self.pre.get('egap_min')       or max(0.5, self.egap_est - 0.6))
        self.egap_max  = float(self.pre.get('egap_max')       or self.egap_est + 1.2)
        d_est          = float(self.pre.get('d_estimate')     or 300.0)

        # Physical bounds for d derived from the optical product n*d of the fringes.
        # nd_optical = lambda1*lambda2 / (2*(lambda2-lambda1)) and does not depend on n.
        # With n_min_fisico = 2.0 (film n >= substrate n for this material):
        #   d_max_fisico = nd_optical / n_min
        # This keeps the optimizer from finding d=480nm with n=1.5 (physically impossible).
        nd_optical = self.pre.get('nd_optical')
        n_min_fis  = 2.0   # minimum physical n for a wide-gap semiconductor
        n_max_fis  = 3.8   # n maximo fisico

        # Film index estimated by Swanepoel (median over the fringes).
        # When available, it anchors the thickness AND the index, keeping the
        # optimizer from falling into a spurious low-n / low-thickness solution.
        n_fr = list(self.pre.get('n_at_fringes', {}).values())
        self.n_film_est = float(np.median(n_fr)) if n_fr else None

        if nd_optical and self.n_film_est:
            # d anchored to the optical product n*d using the estimated n (robust)
            d_center = nd_optical / self.n_film_est
            d_min = d_center * 0.75
            d_max = d_center * 1.25
        elif nd_optical:
            d_min = nd_optical / n_max_fis
            d_max = nd_optical / n_min_fis
        else:
            d_min = float(self.pre.get('d_min') or max(50.0, d_est * 0.5))
            d_max = float(self.pre.get('d_max') or d_est * 1.6)

        # Make sure d_est is inside the physical bounds
        d_est = np.clip(d_est, d_min, d_max)

        # permissiv_fundo (~ n^2 in the transparent region, with A locked at the minimum).
        # If we have the Swanepoel n, we tighten the bounds around n_est^2;
        # otherwise, we use the conservative physical lower bound.
        if self.n_film_est:
            eps_inf_center = self.n_film_est ** 2
            eps_inf_min    = max(2.5, (self.n_film_est - 0.25) ** 2)
            eps_inf_max    = min(12.0, (self.n_film_est + 0.35) ** 2)
        else:
            eps_inf_center = None
            eps_inf_min = max(2.5, n_min_fis**2 - 1.5)   # = max(2.5, 2.5) = 2.5
            eps_inf_max = 12.0

        # Deep copy and apply the given bounds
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
                    # Phase 1 uses A=minimum to decouple KK from permissiv_fundo.
                    # With A~0: eps1_KK~0 and n~sqrt(permissiv_fundo).
                    # This lets the optimizer find the correct permissiv_fundo
                    # without interference from the Tauc-Lorentz oscillator.
                    v = mn
                    l['params']['A'] = mn
                new_pc.append((k, v, mn, mx))
            l['params_config'] = new_pc
            self.layers.append(l)

    # ------------------------------------------------------------------
    def _run_de_trf(self, layers, frozen_set, weight_vector, phase_label):
        """
        Runs global DE + TRF refinement for a set of layers/parameters.
        Returns (final_layers, final_T, mse).
        """
        # Downsampling for the DE
        step      = max(1, len(self.lam) // 150)
        lam_de    = self.lam[::step]
        tgt_de    = self.target_T[::step]
        ns_de     = (self.nk_sub[0][::step], self.nk_sub[1][::step])
        w_de      = weight_vector[::step]
        w_sum     = w_de.sum()
        w_de_norm = (w_de / w_sum * len(w_de)) if w_sum > 1e-12 else np.ones_like(w_de)

        # Map of the free parameters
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
            """Copy the layers and write into them the free values of flat (via param_map)."""
            cl = []
            for l in layers:
                nl = l.copy(); nl['params'] = l['params'].copy(); cl.append(nl)
            for i, val in enumerate(flat):
                li, key = param_map[i]
                cl[li]['params'][key] = val
            return cl

        def obj_de(flat):
            """Weighted MSE on the reduced grid, used by the differential evolution."""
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
            """DE callback: sends the current T to the plot; returning True stops it."""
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

        # TRF refinement at full resolution
        w_full     = weight_vector
        w_sum_f    = w_full.sum()
        w_full_n   = (w_full / w_sum_f * len(w_full)) if w_sum_f > 1e-12 else np.ones_like(w_full)
        w_sqrt     = np.sqrt(w_full_n)

        def residuals(flat):
            """Weighted residuals at full resolution for the TRF refinement."""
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
        """Short text saying whether the weights favour the IR or the UV (for the log)."""
        mid = len(self.lam) // 2
        if w[:mid].mean() < w[mid:].mean():
            return f"IR dominante (λ>{self.lam[mid]:.0f}nm)"
        return f"UV dominante (λ<{self.lam[mid]:.0f}nm)"

    # ------------------------------------------------------------------
    def _log_layer(self, layers):
        """Write the final parameters of each layer to the log."""
        for i, l in enumerate(layers):
            self.log.emit(f"  Camada {i+1}: {l.get('ui_name','?')}")
            for k, v in l['params'].items():
                self.log.emit(f"    {k}: {v:.4f}")

    # ------------------------------------------------------------------
    def run(self):
        """Run Phase 1 (high weights above lam_edge + 50 nm, only thickness and
        background free) and then Phase 2 (uniform weights, only absorption free) and
        emit finished with the final result.
        """
        try:
            # Cuts computed from the absorption edge
            # Phase 1: includes ALL fringes (above the edge + 50nm)
            # e.g. lam_edge=328 → cut1=378 → peaks at 417,532,772nm fall inside
            cut1 = self.lam_edge + 50.0
            # Phase 2: covers the absorption edge + visible (a uniform weight is enough
            # because the thickness is already locked)
            w1 = np.where(self.lam >= cut1, 10.0, 0.1)
            w2 = np.ones_like(self.lam)   # uniform: no risk of fringe/absorption confusion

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

            # ── Phase 1: geometry ─────────────────────────────────────
            # Frozen: everything except espessura and permissiv_fundo/eps_inf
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
                # Interrupted by the user: emit the partial result of Phase 1
                # so that the interface goes back to normal (otherwise the buttons stay locked).
                self.log.emit("Interrompido pelo usuario apos a Fase 1.")
                self.finished.emit({
                    'final_layers': layers1, 'T_sim': T1, 'mse': mse1
                })
                return

            # ── Phase 2: optical model ────────────────────────────────
            # Frozen: only espessura. permissiv_fundo FREE to readjust
            # as A grows (n² = permissiv_fundo + eps1_KK(A)).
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
            # Even in case of error, signal the end to re-enable the interface.
            self.finished.emit({
                'final_layers': self.layers, 'T_sim': None, 'mse': float('nan')
            })
