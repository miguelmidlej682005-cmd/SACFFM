"""Ponto de entrada do SACFFM: abre a interface atual (analisador.py).
A interface antiga continua em main_antigo.py."""
import os
import sys

sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from analisador import main

if __name__ == "__main__":
    main()
