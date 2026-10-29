"""layer_editor.py - Editor de camada: escolhe o modelo/material e edita os parametros.

Para cada parametro o usuario define valor inicial, minimo, maximo e se ele fica
travado (fora da otimizacao). Quando ha pre-analise de Swanepoel, os valores
estimados (espessura, Egap) podem ser usados como ponto de partida.
"""
from PyQt5.QtWidgets import (
    QDialog, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QGroupBox, QGridLayout, QComboBox, QMessageBox, QCheckBox
)
from PyQt5.QtCore import Qt
from data.materials import MODEL_CONFIGS, MATERIAL_DB


class LayerEditorDialog(QDialog):
    """Dialogo de edicao de uma camada (modelo, parametros, limites e travas)."""
    def __init__(self, parent=None, layer_data=None, pre_analysis=None):
        """layer_data: camada existente a editar (ou None para nova);
        pre_analysis: dict da pre-analise de Swanepoel, se houver.
        """
        super().__init__(parent)
        self.setWindowTitle("Editor de Camada")
        self.resize(620, 500)
        self.layer_data       = layer_data
        self._pre_analysis    = pre_analysis   # estimativa de Swanepoel
        self.current_model_key = ""
        self.current_ui_name   = ""
        self.init_ui()

    # ------------------------------------------------------------------
    def init_ui(self):
        """Monta o seletor de modelo/material, o grid de parametros e os botoes.
        Se layer_data foi dado, carrega os valores atuais dessa camada.
        """
        layout = QVBoxLayout(self)

        # ── Seletor de modelo ──────────────────────────────────────────
        h_model = QHBoxLayout()
        h_model.addWidget(QLabel("Escolha o Tipo de Camada:"))
        self.combo_model = QComboBox()

        self.combo_model.addItem("    MODELOS    ", "HEADER")
        for model in MODEL_CONFIGS.keys():
            self.combo_model.addItem(f" {model}", model)

        self.combo_model.insertSeparator(self.combo_model.count())
        self.combo_model.addItem("--- MATERIAIS CONHECIDOS (PRESETS) ---", "HEADER")
        for name, model, _ in MATERIAL_DB:
            self.combo_model.addItem(f"MATERIAL: {name}", name)

        model_item = self.combo_model.model()
        if model_item.item(0):
            model_item.item(0).setEnabled(False)

        self.combo_model.currentIndexChanged.connect(self.on_model_change)
        h_model.addWidget(self.combo_model)
        layout.addLayout(h_model)

        # ── Legenda de trava ──────────────────────────────────────────
        lbl_hint = QLabel(
            "Marque Lock para travar um parametro e excluí-lo da otimizacao."
        )
        lbl_hint.setStyleSheet("color: #555; font-style: italic;")
        layout.addWidget(lbl_hint)

        # ── Grid de parâmetros ────────────────────────────────────────
        self.gb_params = QGroupBox("Parâmetros (Valores Iniciais, Limites e Trava)")
        self.grid = QGridLayout()
        self.gb_params.setLayout(self.grid)
        layout.addWidget(self.gb_params)
        self.inputs = {}   # key -> (QLineEdit val, QLineEdit min, QLineEdit max, QCheckBox lock)

        # ── Botões OK / Cancelar ──────────────────────────────────────
        h_btn = QHBoxLayout()
        btn_ok = QPushButton("Confirmar")
        btn_ok.setStyleSheet("background-color: #C8E6C9; font-weight: bold; padding: 8px;")
        btn_ok.clicked.connect(self.validate_and_accept)
        btn_cancel = QPushButton("Cancelar")
        btn_cancel.setStyleSheet("padding: 8px;")
        btn_cancel.clicked.connect(self.reject)

        # Botões de conveniência para travar/destravar tudo
        btn_lock_all   = QPushButton("Travar Todos")
        btn_unlock_all = QPushButton("Destravar Todos")
        btn_lock_all.clicked.connect(lambda: self._set_all_locks(True))
        btn_unlock_all.clicked.connect(lambda: self._set_all_locks(False))

        h_btn.addWidget(btn_lock_all)
        h_btn.addWidget(btn_unlock_all)
        h_btn.addStretch()
        h_btn.addWidget(btn_ok)
        h_btn.addWidget(btn_cancel)
        layout.addLayout(h_btn)

        # ── Carrega dados iniciais ────────────────────────────────────
        if self.layer_data:
            idx = self.combo_model.findText(self.layer_data.get('ui_name', ''))
            if idx >= 0:
                self.combo_model.setCurrentIndex(idx)
            else:
                idx = self.combo_model.findData(self.layer_data.get('model_key', ''))
                if idx >= 0:
                    self.combo_model.setCurrentIndex(idx)
            if 'params_config' in self.layer_data:
                self.build_grid(
                    self.layer_data['params_config'],
                    locked_params=self.layer_data.get('locked_params', set()),
                    layer_data_mode=True   # editando camada existente — não sobrescreve
                )
        else:
            self.combo_model.setCurrentIndex(1)

    # ------------------------------------------------------------------
    def on_model_change(self):
        """Ao trocar o item do combo, monta a configuracao de parametros: material
        da MATERIAL_DB (valores dele sobre os limites do modelo) ou modelo generico.
        """
        data_key = self.combo_model.currentData()
        if data_key == "HEADER":
            return
        self.current_ui_name = self.combo_model.currentText()
        config = None

        # Procura no banco de materiais
        for name, model, params in MATERIAL_DB:
            if name == data_key:
                base_config = MODEL_CONFIGS[model]
                full_config = []
                for k, v, vmin, vmax in base_config:
                    ov_val, ov_min, ov_max = v, vmin, vmax
                    for ok, ov, omin, omax in params:
                        if ok == k:
                            ov_val, ov_min, ov_max = ov, omin, omax
                    full_config.append((k, ov_val, ov_min, ov_max))
                config = full_config
                self.current_model_key = model
                break

        # Modelo genérico
        if config is None:
            if data_key in MODEL_CONFIGS:
                config = MODEL_CONFIGS[data_key]
                self.current_model_key = data_key
            else:
                return

        self.build_grid(config)

    # ------------------------------------------------------------------
    def build_grid(self, config, locked_params=None, layer_data_mode=False):
        """Reconstrói o grid de parâmetros.

        Parameters
        ----------
        config          : list of (key, val, vmin, vmax)
        locked_params   : set of param keys que devem começar travados
        layer_data_mode : True quando estamos editando uma camada já existente
                          (desativa o pré-preenchimento de Swanepoel)
        """
        if locked_params is None:
            locked_params = set()

        # Limpa grid anterior
        while self.grid.count():
            child = self.grid.takeAt(0)
            if child.widget():
                child.widget().deleteLater()
        self.inputs = {}

        # Cabeçalhos
        headers = ["<b>Parâmetro</b>", "<b>Valor Inicial</b>",
                   "<b>Mínimo</b>", "<b>Máximo</b>", "<b>Travar</b>"]
        for col, txt in enumerate(headers):
            lbl = QLabel(txt)
            lbl.setAlignment(Qt.AlignCenter)
            self.grid.addWidget(lbl, 0, col)

        for i, entry in enumerate(config):
            key, val, vmin, vmax = entry[0], entry[1], entry[2], entry[3]

            # Se for espessura e temos uma estimativa de Swanepoel, usa ela
            if (key == 'espessura'
                    and self._pre_analysis is not None
                    and self._pre_analysis.get('success')
                    and layer_data_mode is False):
                val  = self._pre_analysis['d_estimate']
                vmin = self._pre_analysis['d_min']
                vmax = self._pre_analysis['d_max']

            # Se for Egap e temos estimativa da borda de absorção, usa ela
            if (key == 'Egap'
                    and self._pre_analysis is not None
                    and self._pre_analysis.get('egap_estimate') is not None
                    and layer_data_mode is False):
                val  = self._pre_analysis['egap_estimate']
                vmin = self._pre_analysis['egap_min']
                vmax = self._pre_analysis['egap_max']

            r = i + 1

            l_val  = QLineEdit(str(val))
            l_min  = QLineEdit(str(vmin))
            l_max  = QLineEdit(str(vmax))
            l_lock = QCheckBox()
            l_lock.setToolTip(
                f"Travar '{key}' — mantém este valor fixo durante a otimizacao."
            )
            l_lock.setChecked(key in locked_params)
            # Esmaecer campos quando travado
            l_lock.stateChanged.connect(
                lambda state, lv=l_val, lmn=l_min, lmx=l_max:
                    self._on_lock_changed(state, lv, lmn, lmx)
            )
            self._on_lock_changed(l_lock.checkState(), l_val, l_min, l_max)

            self.grid.addWidget(QLabel(key), r, 0)
            self.grid.addWidget(l_val,  r, 1)
            self.grid.addWidget(l_min,  r, 2)
            self.grid.addWidget(l_max,  r, 3)

            # Centraliza o checkbox
            w_chk = QWidget()
            h_chk = QHBoxLayout(w_chk)
            h_chk.setContentsMargins(0, 0, 0, 0)
            h_chk.setAlignment(Qt.AlignCenter)
            h_chk.addWidget(l_lock)
            self.grid.addWidget(w_chk, r, 4)

            self.inputs[key] = (l_val, l_min, l_max, l_lock)

    # ------------------------------------------------------------------
    @staticmethod
    def _on_lock_changed(state, l_val, l_min, l_max):
        """Deixa os campos de um parametro cinza e somente leitura quando travado."""
        locked = bool(state)
        for w in (l_val, l_min, l_max):
            w.setStyleSheet("color: #888; background: #f0f0f0;" if locked else "")
            w.setReadOnly(locked)

    def _set_all_locks(self, locked: bool):
        """Trava ou destrava todos os parametros de uma vez."""
        for key, (l_val, l_min, l_max, l_lock) in self.inputs.items():
            l_lock.setChecked(locked)

    # ------------------------------------------------------------------
    def validate_and_accept(self):
        """Confere se todos os campos sao numeros (aceita virgula) e fecha com OK."""
        try:
            for key, (l_val, l_min, l_max, _) in self.inputs.items():
                float(l_val.text().replace(',', '.'))
                float(l_min.text().replace(',', '.'))
                float(l_max.text().replace(',', '.'))
            self.accept()
        except ValueError:
            QMessageBox.warning(
                self, "Erro de Valor",
                "Preencha todos os campos com números válidos (use ponto ou vírgula)."
            )
        except Exception as e:
            QMessageBox.critical(self, "Erro", f"Erro desconhecido: {e}")

    # ------------------------------------------------------------------
    def get_layer_data(self):
        """Retorna dicionário completo da camada, incluindo parâmetros travados."""
        params_config  = []
        params_dict    = {}
        locked_params  = set()

        if not self.current_model_key:
            self.current_model_key = "Cauchy (Transparente)"
        if not self.current_ui_name:
            self.current_ui_name = "Desconhecido"

        for key, (l_val, l_min, l_max, l_lock) in self.inputs.items():
            try:
                val  = float(l_val.text().replace(',', '.'))
                vmin = float(l_min.text().replace(',', '.'))
                vmax = float(l_max.text().replace(',', '.'))
            except Exception:
                val, vmin, vmax = 0.0, 0.0, 1.0

            params_config.append((key, val, vmin, vmax))
            params_dict[key] = val
            if l_lock.isChecked():
                locked_params.add(key)

        return {
            'model'        : self.current_model_key,
            'ui_name'      : self.current_ui_name,
            'params'       : params_dict,
            'params_config': params_config,
            'locked_params': locked_params,   # novo campo
        }
