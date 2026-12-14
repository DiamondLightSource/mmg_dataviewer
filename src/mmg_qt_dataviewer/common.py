"""
Shared Qt helpers: application, menus, plot canvas, dialogs
"""
import sys
import webbrowser

from PySide6 import QtWidgets
from PySide6.QtCore import Qt, QSize
from PySide6.QtGui import QColor, QFont, QFontDatabase, QGuiApplication, QPainter
from matplotlib.figure import Figure
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg, NavigationToolbar2QT

from mmg_toolbox import version_info
from .style import apply_theme, setup_fonts, style_axes, fit_to_screen, CURRENT

DOCS_URL = 'https://diamondlightsource.github.io/mmg_toolbox'
WINDOWS = []  # keep references to open windows so they aren't garbage collected


def get_app(theme: str = 'system') -> QtWidgets.QApplication:
    """Return the running QApplication, creating and styling it if required"""
    app = QtWidgets.QApplication.instance()
    if app is None:
        # crisp rendering at fractional scaling, e.g. 125% or 150% laptop screens
        QGuiApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
        app = QtWidgets.QApplication(sys.argv)
        app.setApplicationName('MMG Data Viewer')
        setup_fonts(app)
        apply_theme(app, theme)
    return app


def show_window(window: QtWidgets.QWidget) -> QtWidgets.QWidget:
    """Show a window, starting the event loop if this is the first one"""
    app = get_app()
    WINDOWS.append(window)
    window.destroyed.connect(lambda *_: WINDOWS.remove(window) if window in WINDOWS else None)
    window.setAttribute(Qt.WA_DeleteOnClose)
    window.show()
    if len(WINDOWS) == 1 and not app.property('running'):
        app.setProperty('running', True)
        app.exec()
    return window


def monospace() -> QFont:
    font = QFontDatabase.systemFont(QFontDatabase.FixedFont)
    font.setFamilies(['JetBrains Mono', 'Cascadia Mono', 'Consolas', 'DejaVu Sans Mono', 'Liberation Mono',
                      'Noto Sans Mono', font.family()])
    font.setStyleHint(QFont.Monospace)
    return font


class NumberedText(QtWidgets.QPlainTextEdit):
    """Monospace text without line wrapping, with line numbers down the left side"""

    def __init__(self, **kwargs):
        super().__init__(font=monospace(), **kwargs)
        self.setLineWrapMode(QtWidgets.QPlainTextEdit.NoWrap)
        self.numbers = _LineNumbers(self)
        self.blockCountChanged.connect(self.update_margin)
        self.updateRequest.connect(self.update_numbers)
        self.update_margin()

    def number_width(self) -> int:
        return 10 + self.fontMetrics().horizontalAdvance('9') * len(str(self.blockCount()))

    def update_margin(self, *_):
        self.setViewportMargins(self.number_width(), 0, 0, 0)

    def update_numbers(self, rect, dy: int):
        if dy:
            self.numbers.scroll(0, dy)
        else:
            self.numbers.update(0, rect.y(), self.numbers.width(), rect.height())

    def resizeEvent(self, event):
        super().resizeEvent(event)
        rect = self.contentsRect()
        self.numbers.setGeometry(rect.left(), rect.top(), self.number_width(), rect.height())

    def paint_numbers(self, event):
        painter = QPainter(self.numbers)
        painter.fillRect(event.rect(), QColor(CURRENT['alt']))
        painter.setPen(QColor(CURRENT['muted']))
        painter.setFont(self.font())
        height = self.fontMetrics().height()
        block = self.firstVisibleBlock()
        top = round(self.blockBoundingGeometry(block).translated(self.contentOffset()).top())
        while block.isValid() and top <= event.rect().bottom():
            if block.isVisible():
                painter.drawText(0, top, self.numbers.width() - 5, height, Qt.AlignRight, str(block.blockNumber() + 1))
            top += round(self.blockBoundingRect(block).height())
            block = block.next()
        painter.end()


class _LineNumbers(QtWidgets.QWidget):
    """The line number margin of a NumberedText, painted by the text widget"""

    def paintEvent(self, event):
        self.parent().paint_numbers(event)


def about_text() -> str:
    """Text for Help › About: the dataviewer and mmg_toolbox versions"""
    from . import __version__
    return f"mmg_qt_dataviewer version {__version__}\n{version_info()}"


def add_menus(window: QtWidgets.QMainWindow, menus: dict, config: dict | None = None):
    """
    Add menus to a main window from a nested dict
        {'File': {'Open': open_fn, 'Recent': {'a': fn_a}}}
    The standard View, Config and Help menus are added at the end.
    """
    def set_theme(theme: str):
        apply_theme(get_app(), theme)
        if config is not None:  # remember the choice for next time
            from .config import save_config
            config['theme'] = theme
            save_config(config)
    menus['View'] = {**menus.get('View', {}), 'Theme': {
        'System': lambda: set_theme('system'),
        'Light': lambda: set_theme('light'),
        'Dark': lambda: set_theme('dark'),
    }}
    if config is not None:
        from .config_editor import ConfigEditor
        from .config import save_config
        menus['Config'] = {
            'Edit Config.': lambda: show_window(ConfigEditor(config)),
            'Save Config.': lambda: save_config(config),
        }
    menus['Help'] = {
        'Docs': lambda: webbrowser.open(DOCS_URL),
        'About': lambda: QtWidgets.QMessageBox.about(window, 'About', about_text()),
    }

    def add(menu: QtWidgets.QMenu, items: dict):
        for name, item in items.items():
            if isinstance(item, dict):
                add(menu.addMenu(name), item)
            else:
                menu.addAction(name).triggered.connect(lambda *_, fn=item: run_safely(window, fn))
    add(window.menuBar(), menus)


def run_safely(parent: QtWidgets.QWidget, fn, *args, **kwargs):
    """Run a function, showing any exception in a message box"""
    try:
        return fn(*args, **kwargs)
    except Exception as e:
        show_error(parent, e)


def show_error(parent: QtWidgets.QWidget | None, message):
    QtWidgets.QMessageBox.warning(parent, 'Error', str(message))


def select_folder(parent, directory: str = '') -> str:
    return QtWidgets.QFileDialog.getExistingDirectory(parent, 'Select folder', directory)


def select_hdf_files(parent, directory: str = '') -> list[str]:
    files, _ = QtWidgets.QFileDialog.getOpenFileNames(
        parent, 'Select files', directory, 'NeXus files (*.nxs *.h5 *.hdf *.hdf5);;All files (*)')
    return files


def open_terminal(directory: str):
    from mmg_jupyter import open_terminal as _open
    _open(directory)


def labelled(label: str, widget: QtWidgets.QWidget, *extra: QtWidgets.QWidget) -> QtWidgets.QHBoxLayout:
    """Horizontal layout with a label, a widget and optional extras"""
    row = QtWidgets.QHBoxLayout()
    row.addWidget(QtWidgets.QLabel(label))
    row.addWidget(widget, stretch=1)
    for w in extra:
        row.addWidget(w)
    return row


def button(text: str, fn, parent=None, primary: bool = False) -> QtWidgets.QPushButton:
    btn = QtWidgets.QPushButton(text)
    btn.setProperty('primary', primary)
    btn.clicked.connect(lambda *_: run_safely(parent or btn, fn))
    return btn


def tool_button(text: str, fn, tooltip: str = '') -> QtWidgets.QToolButton:
    btn = QtWidgets.QToolButton(text=text, toolTip=tooltip)
    btn.clicked.connect(lambda *_: run_safely(btn, fn))
    return btn


class PlotCanvas(QtWidgets.QFrame):
    """
    Matplotlib figure in a rounded panel, with a compact navigation toolbar.
    Other widgets can be added to the toolbar row with plot.toolbar_row.addWidget(...)
    """

    def __init__(self, parent=None, nrows: int = 1, ncols: int = 1, toolbar: bool = True, **subplot_kw):
        super().__init__(parent, objectName='plot')
        self.figure = Figure(figsize=(5, 3), layout='constrained')
        self.axes = self.figure.subplots(nrows, ncols, squeeze=False, **subplot_kw).flatten()
        self.ax = self.axes[0]
        self.canvas = FigureCanvasQTAgg(self.figure)
        self.canvas.setMinimumSize(200, 150)
        self.toolbar_row = QtWidgets.QHBoxLayout()
        self.toolbar_row.setContentsMargins(4, 2, 4, 0)
        if toolbar:
            bar = NavigationToolbar2QT(self.canvas, self, coordinates=False)
            bar.setIconSize(QSize(18, 18))
            self.toolbar_row.addWidget(bar)
        self.toolbar_row.addStretch()
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(2, 2, 2, 2)
        layout.setSpacing(0)
        layout.addLayout(self.toolbar_row)
        layout.addWidget(self.canvas, stretch=1)
        self.style_axes()

    def style_axes(self):
        style_axes(self.figure, self.axes)

    def clear(self):
        for ax in self.axes:
            ax.clear()
        self.style_axes()

    def draw(self):
        self.canvas.draw_idle()


def popout(title: str, draw, nrows: int = 1, ncols: int = 1, **subplot_kw) -> QtWidgets.QMainWindow:
    """
    Open a larger copy of a plot in its own window
    :param draw: function draw(axes) that plots onto a list of matplotlib axes
    """
    window = QtWidgets.QMainWindow()
    window.setWindowTitle(title)
    plot = PlotCanvas(window, nrows, ncols, **subplot_kw)
    draw(plot.axes)
    plot.style_axes()
    plot.draw()
    window.setCentralWidget(plot)
    fit_to_screen(window, 1100, 750)
    return show_window(window)


class TextWindow(QtWidgets.QMainWindow):
    """Window showing (optionally editable) text"""

    def __init__(self, text: str, title: str = 'Text', editable: bool = False):
        super().__init__()
        self.setWindowTitle(title)
        self.text = QtWidgets.QPlainTextEdit(text)
        self.text.setFont(monospace())
        self.text.setReadOnly(not editable)
        self.text.setLineWrapMode(QtWidgets.QPlainTextEdit.NoWrap)
        self.setCentralWidget(self.text)
        fit_to_screen(self, 700, 500)


def edit_text(parent, text: str, title: str = 'Edit text') -> str | None:
    """Modal dialog to edit text, returns new text or None if cancelled"""
    dialog = QtWidgets.QDialog(parent)
    dialog.setWindowTitle(title)
    edit = QtWidgets.QPlainTextEdit(text)
    edit.setFont(monospace())
    buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
    buttons.accepted.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)
    layout = QtWidgets.QVBoxLayout(dialog)
    layout.addWidget(edit)
    layout.addWidget(buttons)
    fit_to_screen(dialog, 600, 400)
    return edit.toPlainText() if dialog.exec() else None
