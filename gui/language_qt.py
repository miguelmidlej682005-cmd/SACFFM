"""language_qt.py - Applies core/language.tr() to the texts of the Qt interface and of the plots.

instalar() must be called after creating the QApplication and before opening the
windows. In English it:
  - wraps the methods that receive text (setText, setTitle, addAction,
    QMessageBox.warning etc.) to translate the text passed;
  - installs an event filter that translates, when each widget is shown, the text
    given in the constructor (QLabel('...'), QPushButton('...'), tabs, titles);
  - wraps matplotlib.text.Text.set_text (axes, titles, legends).
In QComboBox the displayed text is translated, but currentText() still
returns the original, because the code uses that text as a key.
The language choice is saved in QSettings('SACFFM', 'SACFFM'), key 'lang'.
"""
import functools

from PyQt5.QtCore import QObject, QEvent, QSettings, Qt
from PyQt5.QtWidgets import (QAbstractButton, QComboBox, QFileDialog, QGroupBox,
                             QInputDialog, QLabel, QMenu, QMessageBox, QTabWidget,
                             QTextEdit, QWidget, QApplication)

from core import language as idioma
from core.language import tr

_ROLE_ORIG = Qt.UserRole + 77
_instalado = False


def idioma_salvo():
    """Language: variable SACFFM_LANG, otherwise the one saved in the preferences, otherwise 'en'."""
    import os
    v = os.environ.get('SACFFM_LANG', '').strip().lower()[:2]
    if v in ('en', 'pt'):
        return v
    v = str(QSettings('SACFFM', 'SACFFM').value('lang', 'en'))
    return 'pt' if v.startswith('pt') else 'en'


def salvar_idioma(v):
    QSettings('SACFFM', 'SACFFM').setValue('lang', v)


def _envolve(cls, nome, pos=0, estatico=False):
    """Replace cls.nome by a version that translates the text argument at position pos
    (not counting self)."""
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
    """When a widget is shown, translate the text it received in the constructor."""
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
            QWidget.setWindowTitle(w, t)          # already wrapped: translates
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
    """Turn the translation on (only has an effect in English). Returns the active language."""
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
