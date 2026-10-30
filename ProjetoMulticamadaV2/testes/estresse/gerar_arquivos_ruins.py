"""Gera os arquivos invalidos/estranhos usados pelo robo (pasta ruins/)."""
import os, sys
import numpy as np
SRC = sys.argv[1]; S5060 = sys.argv[2]
sys.path.insert(0, SRC)
from gui.analisador_novo import carregar_csv
out = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'ruins'); os.makedirs(out, exist_ok=True)
d = carregar_csv(S5060); x, y = d[:, 0], d[:, 1]
def w(n, xx, yy, sep=','):
    with open(os.path.join(out, n), 'w') as f:
        for a, b in zip(xx, yy): f.write(f'{a:.6f}{sep}{b:.6f}\n')
open(os.path.join(out, 'vazio.csv'), 'w').close()
open(os.path.join(out, 'texto.csv'), 'w').write('isto nao e um espectro\nola\n')
open(os.path.join(out, 'uma_coluna.csv'), 'w').write('\n'.join(str(i) for i in range(300, 1101)) + '\n')
w('com_nan.csv', x, np.where(np.arange(len(y)) % 50 == 0, np.nan, y))
w('curto_5pts.csv', x[:5], y[:5]); w('fracao_0a1.csv', x, y / 100); w('negativos.csv', x, y - 80)
w('x_repetido.csv', np.repeat(x[::2], 2)[:len(y)], y); w('em_eV.csv', 1239.84 / x, y)
w('constante.csv', x, np.full_like(y, 85.0)); w('tab.csv', x, y, sep='\t'); w('zero_no_x.csv', np.r_[0.0, x[1:]], y)
open(os.path.join(out, 'lixo_binario.csv'), 'wb').write(os.urandom(20000))
print('ok', sorted(os.listdir(out)))
