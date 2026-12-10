"""
Jupyter Notebook commands: open notebooks in Jupyter, showing a window with the server's status, address and log
"""
import os
import webbrowser
import tkinter as tk
from tkinter import ttk
from tkinter.messagebox import showerror, showinfo, askyesno

import mmg_jupyter


class JupyterWindow:
    """Status of a Jupyter server: starting, running (with its address) or failed (with its log)"""

    def __init__(self, parent: tk.Misc | None, server: mmg_jupyter.JupyterServer | None = None,
                 url: str = '', path: str = ''):
        self.server = server
        self.url = url
        self.root = tk.Toplevel(parent)
        self.root.wm_title('Jupyter Notebook')
        self.status = tk.StringVar(self.root, '')
        self.address = tk.StringVar(self.root, url or 'waiting for the server…')
        log = server.log_file if server else 'already running'

        frm = ttk.Frame(self.root, padding=10)
        frm.pack(fill=tk.BOTH, expand=True)
        ttk.Label(frm, text='Jupyter Notebook', font=('TkDefaultFont', 14, 'bold')).pack(anchor='w')
        ttk.Label(frm, textvariable=self.status, wraplength=600).pack(anchor='w', pady=6)

        grid = ttk.Frame(frm)
        grid.pack(fill=tk.X)
        grid.columnconfigure(1, weight=1)
        for n, (label, value) in enumerate([('Opening', tk.StringVar(self.root, path)), ('Address', self.address),
                                            ('Log', tk.StringVar(self.root, log))]):
            ttk.Label(grid, text=label).grid(row=n, column=0, sticky='e', padx=4, pady=2)
            ttk.Entry(grid, textvariable=value, state='readonly', width=70).grid(row=n, column=1, sticky='ew')
        if server:
            ttk.Button(grid, text='Show log', command=self.show_log).grid(row=2, column=2, padx=2)
            if mmg_jupyter.terminal_command():
                ttk.Button(grid, text='Follow log in terminal',
                           command=lambda: mmg_jupyter.follow_log_in_terminal(log)).grid(row=2, column=3, padx=2)

        ttk.Label(frm, wraplength=600, text='The server keeps running when this window or the viewer is closed. '
                                            'Stop it here or with Processing > Stop Jupyter servers.'
                  ).pack(anchor='w', pady=6)
        buttons = ttk.Frame(frm)
        buttons.pack(fill=tk.X)
        self.stop_btn = ttk.Button(buttons, text='Stop server', command=self.stop)
        self.stop_btn.pack(side=tk.LEFT)
        self.open_btn = ttk.Button(buttons, text='Open in browser', command=self.open_browser)
        self.open_btn.pack(side=tk.RIGHT)
        self.copy_btn = ttk.Button(buttons, text='Copy address', command=self.copy_url)
        self.copy_btn.pack(side=tk.RIGHT, padx=4)

        if server:
            self.set_status(f"Starting Jupyter in {server.root_dir} …", ready=False)
            self.root.after(300, self.check)
        else:
            self.set_status('Jupyter is already running in this folder. Opened it in your browser.', ready=True)
            self.stop_btn.configure(state='disabled')  # not started by this window

    def set_status(self, text: str, ready: bool):
        self.status.set(text)
        state = 'normal' if ready else 'disabled'
        self.open_btn.configure(state=state)
        self.copy_btn.configure(state=state)

    def check(self):
        """Poll the server until it is ready, has failed or has taken too long"""
        if not self.root.winfo_exists():
            return
        if self.server.failed():
            self.set_status('Jupyter failed to start. See the log.', ready=False)
            self.stop_btn.configure(state='disabled')
            showerror('Jupyter', f"Jupyter failed to start:\n\n{self.server.log(15)}\n\n"
                                 f"Full log: {self.server.log_file}", parent=self.root)
        elif url := self.server.url():
            self.url = url
            self.address.set(url)
            self.set_status('Jupyter is running. The notebook was opened in your browser.', ready=True)
            self.open_browser()
        elif self.server.timed_out():
            self.set_status('Jupyter is taking a long time to start. Check the log for problems.', ready=False)
        else:
            self.root.after(300, self.check)

    def open_browser(self):
        if self.url:
            webbrowser.open(self.url)

    def copy_url(self):
        self.root.clipboard_clear()
        self.root.clipboard_append(self.url)

    def show_log(self):
        window = tk.Toplevel(self.root)
        window.wm_title('Jupyter log')
        text = tk.Text(window, wrap=tk.NONE, width=100, height=30)
        text.insert('1.0', self.server.log())
        text.configure(state='disabled')
        text.pack(fill=tk.BOTH, expand=True)

    def stop(self):
        if self.server:
            self.server.stop()
        self.set_status('Jupyter server stopped.', ready=False)
        self.stop_btn.configure(state='disabled')


def open_in_jupyter(path: str, parent: tk.Misc | None = None) -> JupyterWindow | None:
    """Open a notebook file or a folder in Jupyter, using a running server if one contains it"""
    try:
        server, url = mmg_jupyter.start_or_find(path)
    except Exception as e:
        showerror('Jupyter', str(e), parent=parent)
        return None
    if url:
        webbrowser.open(url)
    return JupyterWindow(parent, server, url, path)


def ask_open_notebook(filename: str, parent: tk.Misc | None = None):
    """After creating a notebook, ask whether to open it in Jupyter"""
    if askyesno(title='Notebook', parent=parent,
                message=f"Created {os.path.basename(filename)}\n\nOpen it in Jupyter?",
                detail="Jupyter will start in the background and open the notebook in your web browser. "
                       "A window will show the server's address and log."):
        open_in_jupyter(filename, parent)


def view_notebook(notebook: str, parent: tk.Misc | None = None):
    """Open a notebook's html (exported to the temp folder if there isn't one beside it) in the browser"""
    html = os.path.splitext(notebook)[0] + '.html'
    try:
        if not os.path.isfile(html):
            html = mmg_jupyter.notebook_html(notebook)
    except Exception as e:
        showerror('Notebook', f"Can't create html for {notebook}:\n{e}", parent=parent)
        return
    webbrowser.open_new_tab('file://' + os.path.abspath(html))


def stop_jupyter(parent: tk.Misc | None = None):
    """Stop the user's Jupyter servers, after confirming"""
    servers = mmg_jupyter.running_servers()
    if not servers:
        showinfo('Jupyter', 'No Jupyter servers are running.', parent=parent)
        return
    listing = '\n'.join(f"{s.get('url', '')}  ({s.get('root_dir', '')})" for s in servers)
    if askyesno('Jupyter', f"Stop these Jupyter servers?\n\n{listing}", parent=parent):
        n = mmg_jupyter.stop_servers(servers)
        showinfo('Jupyter', f"Stopped {n} Jupyter server(s).", parent=parent)


def open_terminal(directory: str, parent: tk.Misc | None = None):
    """Open a terminal window in a folder"""
    try:
        mmg_jupyter.open_terminal(directory)
    except Exception as e:
        showerror('Terminal', str(e), parent=parent)
