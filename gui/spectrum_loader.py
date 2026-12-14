"""spectrum_loader.py - Reading of a spectrum with the on-screen warnings, used by the main
window and by the single-layer registration."""
import os

import numpy as np
from PyQt5.QtWidgets import QMessageBox

from core.reader import carregar_csv, validar_espectro


def ler_espectro(parent, path, tipo, log=lambda s: None):
    """Read and validate a spectrum. Returns the array (lambda, %T) or None, after
    warning the user (invalid file, transmittance as a fraction, odd data)."""
    nome = os.path.basename(path)
    try:
        d = carregar_csv(path)
    except Exception as e:
        QMessageBox.critical(parent, 'Erro', f'Falha ao ler o {tipo}:\n{e}')
        return None
    ok, msg, em_fracao = validar_espectro(d, nome)
    if not ok:
        QMessageBox.critical(parent, 'Arquivo invalido', msg)
        log(f'{tipo.capitalize()} recusado: {nome} ({len(d)} pontos validos).')
        return None
    if em_fracao and QMessageBox.question(
            parent, 'Transmitancia em fracao?',
            f'Em "{nome}" a transmitancia vai so ate {np.nanmax(d[:, 1]):.2f}. '
            'O programa espera porcentagem (0 a 100).\n\nMultiplicar por 100?') \
            == QMessageBox.Yes:
        d = d.copy(); d[:, 1] *= 100.0
        log(f'{nome}: transmitancia convertida de fracao para %.')
    elif msg:
        QMessageBox.warning(parent, 'Atencao', f'"{nome}": {msg}. Confira o arquivo.')
        log(f'Aviso em {nome}: {msg}.')
    return d
