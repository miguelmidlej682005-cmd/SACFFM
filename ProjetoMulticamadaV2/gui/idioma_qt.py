"""idioma_qt.py - Aplica core/idioma.tr() aos textos da interface Qt e dos graficos.

instalar() deve ser chamada depois de criar o QApplication e antes de abrir as
janelas. Em ingles ela:
  - envolve os metodos que recebem texto (setText, setTitle, addAction,
    QMessageBox.warning etc.) para traduzir o texto passado;
  - instala um filtro de eventos que traduz, quando cada widget aparece, o texto
    dado no construtor (QLabel('...'), QPushButton('...'), abas, titulos);
  - envolve matplotlib.text.Text.set_text (eixos, titulos, legendas).
Nos QComboBox o texto mostrado e traduzido, mas currentText() continua
devolvendo o original, porque o codigo usa esse texto como chave.
A escolha do idioma fica salva em QSettings('SACFFM', 'SACFFM'), chave 'lang'.
"""
import functools

from PyQt5.QtCore import QObject, QEvent, QSettings, Qt
from PyQt5.QtWidgets import (QAbstractButton, QComboBox, QFileDialog, QGroupBox,
                             QInputDialog, QLabel, QMenu, QMessageBox, QTabWidget,
                             QTextEdit, QWidget, QApplication)

from core import idioma
from core.idioma import tr

_ROLE_ORIG = Qt.UserRole + 77
_instalado = False


def idioma_salvo():
    """Idioma: variavel SACFFM_LANG, senao o salvo nas preferencias, senao 'en'."""
    import os
    v = os.environ.get('SACFFM_LANG', '').strip().lower()[:2]
    if v in ('en', 'pt'):
        return v
    v = str(QSettings('SACFFM', 'SACFFM').value('lang', 'en'))
    return 'pt' if v.startswith('pt') else 'en'


def salvar_idioma(v):
    QSettings('SACFFM', 'SACFFM').setValue('lang', v)


def _envolve(cls, nome, pos=0, estatico=False):
    """Troca cls.nome por uma versao que traduz o argumento de texto na posicao pos
    (sem contar self)."""
    orig = getattr(cls, nome)

    @functools.wraps(orig)
    def novo(*a, **kw):
        a = list(a)
        i = pos if estatico else pos + 1
        if len(a) > i and isinstance(a[i], str):
            a[i] = tr(a[i])
        return orig(*a, **kw)
    setattr(cls, nome, staticmethod(novo) if estatico else novo)


def _combo_add(orig):
    def novo(self, *a, **kw):
        a = list(a)
        k = 0 if (a and isinstance(a[0], str)) else 1   # addItem(icon, text, ...)
        if len(a) > k and isinstance(a[k], str):
            original = a[k]
            a[k] = tr(original)
            orig(self, *a, **kw)
            self.setItemData(self.count() - 1, original, _ROLE_ORIG)
            return
        orig(self, *a, **kw)
    return novo


def _combo_add_items(self, textos):
    for t in textos:
        self.addItem(t)


_combo_current_text = QComboBox.currentText


def _combo_current(self):
    o = self.itemData(self.currentIndex(), _ROLE_ORIG) if self.currentIndex() >= 0 else None
    return o if isinstance(o, str) else _combo_current_text(self)


class _FiltroMostrar(QObject):
    """Ao mostrar um widget, traduz o texto que ele recebeu no construtor."""
    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.Show and isinstance(obj, QWidget):
            try:
                _traduz_widget(obj)
            except Exception:
                pass
        return False


def _traduz_widget(w):
    if w.isWindow():
        t = w.windowTitle()
        if t:
            QWidget.setWindowTitle(w, t)          # ja envolvido: traduz
    if isinstance(w, (QLabel, QAbstractButton)):
        t = w.text()
        if t:
            n = tr(t)
            if n != t:
                w.setText(n)
    elif isinstance(w, QGroupBox):
        t = w.title()
        if t:
            w.setTitle(t)
    elif isinstance(w, QTabWidget):
        for i in range(w.count()):
            w.setTabText(i, w.tabText(i))
    elif isinstance(w, QComboBox):
        for i in range(w.count()):
            if w.itemData(i, _ROLE_ORIG) is None:
                t = w.itemText(i)
                n = tr(t)
                if n != t:
                    w.setItemData(i, t, _ROLE_ORIG)
                    w.setItemText(i, n)
    tt = w.toolTip()
    if tt:
        n = tr(tt)
        if n != tt:
            w.setToolTip(n)


def instalar(app=None):
    """Liga a traducao (so tem efeito em ingles). Retorna o idioma ativo."""
    global _instalado
    lang = idioma_salvo()
    idioma.definir_idioma(lang)
    if lang != 'en' or _instalado:
        return lang
    _instalado = True
    for cls, nome in [(QLabel, 'setText'), (QAbstractButton, 'setText'),
                      (QGroupBox, 'setTitle'), (QWidget, 'setWindowTitle'),
                      (QWidget, 'setToolTip'), (QTextEdit, 'append'),
                      (QTextEdit, 'setPlainText'), (QComboBox, 'setItemText')]:
        _envolve(cls, nome, 1 if nome == 'setItemText' else 0)
    _envolve(QTabWidget, 'addTab', 1)
    _envolve(QTabWidget, 'setTabText', 1)
    _envolve(QMenu, 'addAction', 0)
    _envolve(QMenu, 'addMenu', 0)
    for nome in ('warning', 'information', 'critical', 'question'):
        orig = getattr(QMessageBox, nome)

        def novo(*a, _o=orig, **kw):
            a = [tr(x) if isinstance(x, str) else x for x in a]
            return _o(*a, **kw)
        setattr(QMessageBox, nome, staticmethod(novo))
    for nome in ('getOpenFileName', 'getSaveFileName'):
        _envolve(QFileDialog, nome, 1, estatico=True)
    for nome in ('getText', 'getItem', 'getDouble', 'getInt'):
        orig = getattr(QInputDialog, nome)

        def novo(*a, _o=orig, **kw):
            a = list(a)
            for i in (1, 2):
                if len(a) > i and isinstance(a[i], str):
                    a[i] = tr(a[i])
            return _o(*a, **kw)
        setattr(QInputDialog, nome, staticmethod(novo))
    QComboBox.addItem = _combo_add(QComboBox.addItem)
    QComboBox.addItems = _combo_add_items
    QComboBox.currentText = _combo_current

    import matplotlib.text as mtext
    _set_text = mtext.Text.set_text

    def set_text(self, s):
        return _set_text(self, tr(s) if isinstance(s, str) else s)
    mtext.Text.set_text = set_text

    app = app or QApplication.instance()
    if app is not None:
        app._filtro_idioma = _FiltroMostrar(app)
        app.installEventFilter(app._filtro_idioma)
    return lang
