"""
Open notebooks in Jupyter, showing a window with the server's status, address and log
"""
import os
import webbrowser

from PySide6 import QtWidgets
from PySide6.QtCore import QTimer

import mmg_jupyter
from .style import card, form, row, heading, fit_to_screen
from .common import show_window, show_error, button, TextWindow


class JupyterWindow(QtWidgets.QWidget):
    """Status of a Jupyter server: starting, running (with its address) or failed (with its log)"""

    def __init__(self, server: mmg_jupyter.JupyterServer | None = None, url: str = '', path: str = ''):
        super().__init__()
        self.setWindowTitle('Jupyter Notebook')
        self.server = server
        self.url = url
        self.status = QtWidgets.QLabel(wordWrap=True)
        self.address = QtWidgets.QLineEdit(readOnly=True, placeholderText='waiting for the server…')
        log = server.log_file if server else ''
        self.open_btn = button('Open in browser', self.open_browser, self, primary=True)
        self.copy_btn = button('Copy address', lambda: QtWidgets.QApplication.clipboard().setText(self.url), self)
        self.stop_btn = button('Stop server', self.stop, self)
        log_buttons = [button('Show log', self.show_log, self)]
        if server and mmg_jupyter.terminal_command():
            log_buttons.append(button('Follow log in terminal',
                                      lambda: mmg_jupyter.follow_log_in_terminal(log), self))
        note = QtWidgets.QLabel(
            'The server keeps running when this window or the viewer is closed. '
            'Stop it here or with Processing › Stop Jupyter servers.', objectName='muted', wordWrap=True)

        layout = QtWidgets.QVBoxLayout(self)
        layout.addWidget(heading('Jupyter Notebook', 1.3))
        layout.addWidget(self.status)
        layout.addWidget(card(layout=form(
            ('Opening', QtWidgets.QLineEdit(path or (server.open_path if server else ''), readOnly=True)),
            ('Address', self.address),
            ('Log', row(QtWidgets.QLineEdit(log or 'already running', readOnly=True), *log_buttons, stretch=0)),
        )))
        layout.addWidget(note)
        layout.addStretch()
        layout.addLayout(row(self.stop_btn, None, self.copy_btn, self.open_btn))
        fit_to_screen(self, 720, 320)

        self.timer = QTimer(self, interval=300)
        self.timer.timeout.connect(self.check)
        if server:
            self.set_status(f"Starting Jupyter in {server.root_dir} …", ready=False)
            self.timer.start()
        else:
            self.set_status('Jupyter is already running in this folder. Opened it in your browser.', ready=True)
            self.address.setText(url)
            self.stop_btn.setEnabled(False)  # not started by this window

    def set_status(self, text: str, ready: bool):
        self.status.setText(text)
        self.open_btn.setEnabled(ready)
        self.copy_btn.setEnabled(ready)

    def check(self):
        """Poll the server until it is ready, has failed or has taken too long"""
        if self.server.failed():
            self.timer.stop()
            self.set_status('Jupyter failed to start. The end of its log is shown below.', ready=False)
            self.stop_btn.setEnabled(False)
            show_error(self, f"Jupyter failed to start:\n\n{self.server.log(15)}\n\nFull log: {self.server.log_file}")
        elif url := self.server.url():
            self.timer.stop()
            self.url = url
            self.address.setText(url)
            self.set_status('Jupyter is running. The notebook was opened in your browser.', ready=True)
            self.open_browser()
        elif self.server.timed_out():
            self.timer.stop()
            self.set_status('Jupyter is taking a long time to start. Check the log for problems.', ready=False)

    def open_browser(self):
        if self.url:
            webbrowser.open(self.url)

    def show_log(self):
        text = self.server.log() if self.server else ''
        show_window(TextWindow(text, 'Jupyter log'))

    def stop(self):
        self.timer.stop()
        if self.server:
            self.server.stop()
        self.set_status('Jupyter server stopped.', ready=False)
        self.stop_btn.setEnabled(False)


def open_in_jupyter(parent: QtWidgets.QWidget | None, path: str) -> JupyterWindow | None:
    """Open a notebook file or a folder in Jupyter, using a running server if one contains it"""
    try:
        server, url = mmg_jupyter.start_or_find(path)
    except Exception as e:
        show_error(parent, e)
        return None
    if url:
        webbrowser.open(url)
    return show_window(JupyterWindow(server, url, path))


def ask_open_notebook(parent: QtWidgets.QWidget | None, filename: str):
    """After creating a notebook, ask whether to open it in Jupyter"""
    answer = QtWidgets.QMessageBox.question(
        parent, 'Notebook',
        f"Created {os.path.basename(filename)}\n\nOpen it in Jupyter?\n\n"
        "Jupyter will start in the background and open the notebook in your web browser. "
        "A window will show the server's address and log.")
    if answer == QtWidgets.QMessageBox.Yes:
        open_in_jupyter(parent, filename)


def open_notebook_file(parent: QtWidgets.QWidget | None, filename: str):
    """Open .ipynb files in Jupyter and .html files in the web browser"""
    if filename.endswith('.html'):
        webbrowser.open(f"file://{filename}")
    else:
        open_in_jupyter(parent, filename)


def stop_jupyter(parent: QtWidgets.QWidget | None = None):
    """Stop the user's Jupyter servers, after confirming"""
    servers = mmg_jupyter.running_servers()
    if not servers:
        QtWidgets.QMessageBox.information(parent, 'Jupyter', 'No Jupyter servers are running.')
        return
    listing = '\n'.join(f"{s.get('url', '')}  ({s.get('root_dir', '')})" for s in servers)
    answer = QtWidgets.QMessageBox.question(parent, 'Jupyter', f"Stop these Jupyter servers?\n\n{listing}")
    if answer == QtWidgets.QMessageBox.Yes:
        n = mmg_jupyter.stop_servers(servers)
        QtWidgets.QMessageBox.information(parent, 'Jupyter', f"Stopped {n} Jupyter server(s).")
