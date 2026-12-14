"""
NeXus File Viewer - the structure of a single HDF5/NeXus file
"""
import os
import re

import h5py
import hdfmap
from PySide6 import QtWidgets
from PySide6.QtCore import Qt, QRegularExpression
from PySide6.QtGui import QColor, QTextCharFormat, QTextCursor, QTextDocument

from mmg_toolbox.utils.file_functions import hdfobj_string
from .style import fit_to_screen
from .common import add_menus, show_window, select_hdf_files, monospace, button, run_safely, NumberedText
from .config import C, get_config
from .style import card, row, CURRENT

MAX_HIGHLIGHTS = 2000  # matches highlighted in a text tab, to stay quick on very long text


def text_view() -> QtWidgets.QPlainTextEdit:
    text = QtWidgets.QPlainTextEdit(readOnly=True, font=monospace())
    text.setLineWrapMode(QtWidgets.QPlainTextEdit.NoWrap)
    return text


class NexusViewer(QtWidgets.QMainWindow):
    """
    Tree, HdfMap, summary, NeXus, text and plot views of a file, with search and expression evaluation.
    Each tab reads the file only when it is first opened, and the NexusMap is only made when needed.
    The Plot tab also creates its plots (and imports matplotlib) only when first opened.
    """

    STRING_TABS = {  # tab name: function of the viewer returning the text
        'Summary': lambda v: v.summary(),
        'NeXus': lambda v: v.hdf_map().info_nexus(),
        'Tree String': lambda v: hdfmap.hdf_tree_string(v.filename),
        'NeXus2SRS': lambda v: _nexus2srs(v.hdf_map()),
        'NXtransformations': lambda v: _transformations(v.filename),
    }

    def __init__(self, filename: str = '', config: dict | None = None):
        super().__init__()
        self.setWindowTitle('NeXus File Viewer')
        self.filename = ''
        self.config = config or get_config()
        self.map: hdfmap.NexusMap | None = None  # made when first needed, see hdf_map()
        self.loaded: set[str] = set()  # tabs filled from the current file

        self.path = QtWidgets.QLineEdit(placeholderText='File path: type or paste one and press Enter',
                                        toolTip='Edit the file path and press Enter to load it')
        self.path.returnPressed.connect(lambda: run_safely(self, self.load_file, self.path.text()))
        self.tree = QtWidgets.QTreeWidget()
        self.tree.setHeaderLabels(['Name', 'Type', 'Value'])
        self.tree.itemSelectionChanged.connect(self.show_details)
        self.namespace = QtWidgets.QTreeWidget()
        self.namespace.setHeaderLabels(['Name', 'Path', 'Value'])
        self.namespace.itemSelectionChanged.connect(self.show_details)
        self.tabs = QtWidgets.QTabWidget()
        self.tabs.addTab(self.tree, 'HDF Tree')
        self.tabs.addTab(self.namespace, 'HdfMap')
        self.string_views = {name: text_view() for name in self.STRING_TABS}
        # Summary: the config metadata expression, evaluated (by default) or as text to edit, with line numbers
        self.string_views['Summary'] = NumberedText(readOnly=True)
        self.summary_button = QtWidgets.QPushButton(
            'Summary', checkable=True, autoExclusive=True,
            toolTip='The summary of the file, from the metadata expression')
        self.expression_button = QtWidgets.QPushButton(
            'Expression', checkable=True, autoExclusive=True,
            toolTip='The metadata expression from the config, to edit.\n'
                    'Switch back to Summary to apply the changes.')
        self.summary_button.setChecked(True)
        self.summary_button.toggled.connect(self.show_summary)
        self.expression_edit = NumberedText()
        self.summary_tab = QtWidgets.QWidget()
        summary_layout = QtWidgets.QVBoxLayout(self.summary_tab)
        summary_layout.setContentsMargins(0, 0, 0, 4)
        summary_layout.addWidget(self.string_views['Summary'])
        summary_layout.addWidget(self.expression_edit)
        summary_layout.addLayout(row(self.summary_button, self.expression_button, None))
        self.expression_edit.setHidden(True)
        for name, view in self.string_views.items():
            self.tabs.addTab(self.summary_tab if name == 'Summary' else view, name)
        # Plot: the data viewer's line plot and detector image, created when the tab is first opened
        self.line = self.image = None
        self.plot_tab = QtWidgets.QWidget()
        self.plot_error = QtWidgets.QLabel(objectName='error', wordWrap=True)
        plot_layout = QtWidgets.QVBoxLayout(self.plot_tab)
        plot_layout.setContentsMargins(0, 0, 0, 0)
        plot_layout.addWidget(self.plot_error)
        self.plot_error.setHidden(True)
        self.tabs.addTab(self.plot_tab, 'Plot')
        self.tabs.currentChanged.connect(self.load_tab)

        self.search = QtWidgets.QLineEdit(
            placeholderText='Search…',
            toolTip='Filter the trees by name and path, or highlight the text in the other tabs.\n'
                    'Press Enter to move to the next match in a text tab.')
        self.search.textChanged.connect(self.filter_tree)
        self.search.returnPressed.connect(self.find_next)
        self.match_case = QtWidgets.QCheckBox('Match case')
        self.whole_word = QtWidgets.QCheckBox(
            'Whole word', toolTip="Only match whole words: 'measurement' matches /entry/measurement/x, "
                                  "not measurements")
        for option in (self.match_case, self.whole_word):
            option.toggled.connect(lambda *_: self.filter_tree(self.search.text()))
        self.details = text_view()
        self.expression = QtWidgets.QLineEdit(placeholderText='Expression, e.g. axes, mean(signal)')
        self.expression.returnPressed.connect(self.evaluate)
        self.output = text_view()

        self.tree.setAlternatingRowColors(True)
        self.namespace.setAlternatingRowColors(True)
        self.tree.header().resizeSection(0, 220)
        self.namespace.header().resizeSection(0, 180)
        top = row(self.path, button('Open…', self.browse, self), button('Expand all', self.tree.expandAll),
                  self.search, self.match_case, self.whole_word, stretch=0)
        self.search.setMaximumWidth(260)
        self.search.setClearButtonEnabled(True)
        right = QtWidgets.QSplitter(Qt.Vertical, childrenCollapsible=False)
        right.addWidget(card(self.details, title='Details'))
        right.addWidget(card(self.expression, self.output, title='Evaluate expression'))
        right.setStretchFactor(0, 2)
        right.setStretchFactor(1, 1)
        splitter = QtWidgets.QSplitter(childrenCollapsible=False)
        splitter.addWidget(self.tabs)
        splitter.addWidget(right)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)
        central = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(central)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.addLayout(top)
        layout.addWidget(splitter)
        self.setCentralWidget(central)
        fit_to_screen(self, 1500, 950)

        add_menus(self, {'File': {'New': lambda: show_window(NexusViewer(config=config)), 'Open': self.browse}})
        if filename:
            self.load_file(filename)

    def folder(self) -> str:
        """The folder of the current file, for the Open dialog"""
        if self.filename:
            return os.path.dirname(self.filename)
        return self.config.get(C.current_dir, '')

    def browse(self):
        files = select_hdf_files(self, self.folder())
        if files:
            self.load_file(files[0])

    def load_file(self, filename: str):
        filename = os.path.abspath(os.path.expanduser(filename.strip()))
        if not os.path.isfile(filename):
            self.path.setText(filename)
            raise FileNotFoundError(f"File not found: {filename}")
        self.filename = filename
        self.path.setText(filename)
        self.map = None
        self.loaded.clear()
        self.tree.clear()
        self.namespace.clear()
        for view in self.string_views.values():
            view.clear()
        self.load_tab()

    def hdf_map(self) -> hdfmap.NexusMap:
        """The NexusMap of the current file, made the first time it is needed"""
        if self.map is None:
            self.map = hdfmap.create_nexus_map(self.filename)
        return self.map

    def summary(self) -> str:
        """The scan summary from the config metadata expression, as in the data viewer's Details tab"""
        hdf_map = self.hdf_map()
        with hdfmap.load_hdf(self.filename) as hdf:
            return hdf_map.format_hdf(hdf, self.config.get(C.metadata_string, ''))

    def show_summary(self, summary: bool = True):
        """Switch the Summary tab between the summary and the expression, applying any edits to the expression"""
        if summary:
            expression = self.expression_edit.toPlainText()
            if expression != self.config.get(C.metadata_string, ''):
                self.config[C.metadata_string] = expression
                if 'Summary' in self.loaded:
                    self._fill_tab('Summary')
        else:
            self.expression_edit.setPlainText(self.config.get(C.metadata_string, ''))
        self.string_views['Summary'].setHidden(not summary)
        self.expression_edit.setHidden(summary)
        self.filter_tree(self.search.text())

    def load_tab(self):
        """Fill the current tab from the file the first time it is shown, then apply the search"""
        name = self.tabs.tabText(self.tabs.currentIndex())
        if self.filename and name not in self.loaded:
            self.loaded.add(name)
            self._fill_tab(name)
        self.filter_tree(self.search.text())  # also clears old highlights if the search was cleared

    def _fill_tab(self, name: str):
        QtWidgets.QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            if name == 'HDF Tree':
                with hdfmap.load_hdf(self.filename) as hdf:
                    self._add_group(self.tree.invisibleRootItem(), hdf)
                self.tree.topLevelItem(0) and self.tree.topLevelItem(0).setExpanded(True)
            elif name == 'HdfMap':
                hdf_map = self.hdf_map()
                with hdfmap.load_hdf(self.filename) as hdf:
                    for item_name, path in hdf_map.combined.items():
                        self.namespace.addTopLevelItem(
                            QtWidgets.QTreeWidgetItem([item_name, path, hdf_map.get_string(hdf, item_name)]))
            elif name == 'Plot':
                self._fill_plot()
            else:
                self.string_views[name].setPlainText(self.STRING_TABS[name](self))
        except Exception as e:
            if name == 'Plot':
                self.plot_error.setText(f"Error: {e}")
                self.plot_error.setHidden(False)
            elif name in self.string_views:
                self.string_views[name].setPlainText(f"Error: {e}")
            else:
                tree = self.tree if name == 'HDF Tree' else self.namespace
                tree.addTopLevelItem(QtWidgets.QTreeWidgetItem(['Error', '', str(e)]))
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()

    def _fill_plot(self):
        """Create the line plot and image the first time, then show the current file"""
        if self.line is None:
            from .plots import LinePlot, ImagePlot
            self.line = LinePlot(self.config, axis_list=True)
            self.image = ImagePlot(self.config)
            self.image.indexChanged.connect(self.line.set_index)
            self.image.roisChanged.connect(self.line.update_names)
            plots = QtWidgets.QSplitter(Qt.Vertical, childrenCollapsible=False)
            plots.addWidget(self.line)
            plots.addWidget(self.image)
            self.plot_tab.layout().addWidget(plots, 1)
        self.plot_error.setHidden(True)
        hdf_map = self.hdf_map()
        self.image.update_file(self.filename, hdf_map)  # adds the config ROIs to the map, as in the data viewer
        self.line.update_files([self.filename], hdf_map)

    def _add_group(self, parent: QtWidgets.QTreeWidgetItem, group: h5py.Group):
        for key in group:
            obj = group.get(key)
            if isinstance(obj, h5py.Group):
                nx_class = obj.attrs.get('NX_class', b'')
                nx_class = nx_class.decode() if isinstance(nx_class, bytes) else str(nx_class)
                item = QtWidgets.QTreeWidgetItem(parent, [key, nx_class, ''])
                self._add_group(item, obj)
            elif isinstance(obj, h5py.Dataset):
                value = str(obj[()]) if obj.size < 10 else f"{obj.dtype} {obj.shape}"
                item = QtWidgets.QTreeWidgetItem(parent, [key, 'dataset', value])
            else:
                item = QtWidgets.QTreeWidgetItem(parent, [key, 'missing link', ''])
            item.setData(0, Qt.UserRole, f"{group.name.rstrip('/')}/{key}")

    def show_details(self):
        tree = self.sender()
        item = tree.currentItem()
        if item is None:
            return
        path = item.text(1) if tree is self.namespace else item.data(0, Qt.UserRole)
        self.details.setPlainText(hdfobj_string(self.filename, path))

    def current_view(self) -> QtWidgets.QPlainTextEdit | None:
        """The text view of the current tab, or None for the tree tabs"""
        name = self.tabs.tabText(self.tabs.currentIndex())
        if name == 'Summary' and self.expression_button.isChecked():
            return self.expression_edit
        return self.string_views.get(name)

    def pattern(self, text: str) -> str:
        """Regular expression for the search text: literal, and with Whole word, no word characters either side"""
        pattern = re.escape(text)
        return rf"(?<!\w){pattern}(?!\w)" if self.whole_word.isChecked() else pattern

    def regex(self, text: str) -> re.Pattern:
        """The search as a Python regular expression, for the trees"""
        return re.compile(self.pattern(text), 0 if self.match_case.isChecked() else re.IGNORECASE)

    def qregex(self, text: str) -> QRegularExpression:
        """The same search as a Qt regular expression, for the text tabs"""
        options = QRegularExpression.NoPatternOption if self.match_case.isChecked() \
            else QRegularExpression.CaseInsensitiveOption
        return QRegularExpression(self.pattern(text), options)

    def find(self, view: QtWidgets.QPlainTextEdit, text: str, after: QTextCursor | None = None) -> QTextCursor:
        """
        The next match in a text view, after a cursor or from the start (null if none).
        QTextDocument.find sets the regex's case sensitivity from its flags, so Match case must be passed as a flag.
        """
        regex = self.qregex(text)
        start = after if after is not None else 0
        if self.match_case.isChecked():
            return view.document().find(regex, start, QTextDocument.FindCaseSensitively)
        return view.document().find(regex, start)

    def highlight(self, view: QtWidgets.QPlainTextEdit, text: str) -> int:
        """Highlight every match of the search and select the first one. Returns the number of matches"""
        found = QTextCharFormat()
        found.setBackground(QColor(CURRENT['find']))
        selections = []
        cursor = self.find(view, text) if text else None
        while cursor is not None and not cursor.isNull() and len(selections) < MAX_HIGHLIGHTS:
            selection = QtWidgets.QTextEdit.ExtraSelection()
            selection.cursor, selection.format = cursor, found
            selections.append(selection)
            cursor = self.find(view, text, cursor)
        view.setExtraSelections(selections)
        if selections:
            view.setTextCursor(selections[0].cursor)
            view.centerCursor()
        if text:
            more = '+' if len(selections) == MAX_HIGHLIGHTS else ''
            self.statusBar().showMessage(f"{len(selections)}{more} matches for '{text}'")
        else:
            self.statusBar().clearMessage()
        return len(selections)

    def find_next(self):
        """Move to the next match in the current text tab, going back to the first after the last"""
        view, text = self.current_view(), self.search.text()
        if view is None or not text:
            return
        cursor = self.find(view, text, view.textCursor())
        if cursor.isNull():
            cursor = self.find(view, text)
        if not cursor.isNull():
            view.setTextCursor(cursor)
            view.centerCursor()

    def filter_tree(self, text: str):
        """Hide tree items that don't match, and highlight matches in the current text tab"""
        view = self.current_view()
        if view is not None:
            self.highlight(view, text)
        regex = self.regex(text)

        def visit(item: QtWidgets.QTreeWidgetItem) -> bool:
            children = [visit(item.child(i)) for i in range(item.childCount())]
            match = not text or bool(regex.search(item.text(0))) or any(children)
            item.setHidden(not match)
            if text and match:
                item.setExpanded(True)
            return match
        for n in range(self.tree.topLevelItemCount()):
            visit(self.tree.topLevelItem(n))
        for n in range(self.namespace.topLevelItemCount()):
            item = self.namespace.topLevelItem(n)
            item.setHidden(bool(text) and not regex.search(item.text(0)) and not regex.search(item.text(1)))

    def evaluate(self):
        if not self.filename:
            return
        expression = self.expression.text()
        try:
            hdf_map = self.hdf_map()
            with hdfmap.load_hdf(self.filename) as hdf:
                result = hdf_map.eval(hdf, expression)
        except Exception as e:
            result = e
        self.output.appendPlainText(f">>> {expression}\n{result}\n")


def _nexus2srs(hdf_map: hdfmap.NexusMap) -> str:
    from nexus2srs.nexus2srs import generate_datafile
    with hdf_map.load_hdf() as hdf:
        text, _ = generate_datafile(hdf, hdf_map)
    return text


def _transformations(filename: str) -> str:
    from mmg_toolbox.nexus.nexus_transformations import generate_nxtranformations_string
    with hdfmap.load_hdf(filename) as hdf:
        return generate_nxtranformations_string(hdf)
