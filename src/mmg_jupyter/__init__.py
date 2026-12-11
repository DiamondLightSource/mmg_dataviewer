"""
Start, find and stop Jupyter Notebook servers for the data viewers.

No GUI code here: the Qt and tk viewers both use these functions and poll
JupyterServer.url() from a timer until the server is ready, then open the browser.

Servers run in their own session with their output written to a log file, so
startup errors can be shown to the user and servers survive the viewer closing.
"""
import os
import sys
import time
import shutil
import glob
import json
import socket
import urllib.request
import getpass
import subprocess
import importlib.util
from urllib.parse import quote, urlparse

from mmg_tempdir import temp_dir

INSTALL_MESSAGE = (
    "Jupyter Notebook is not installed in the Python environment running the data viewer:\n"
    f"{sys.executable}\n\n"
    "Install it with:\n"
    f"{sys.executable} -m pip install notebook"
)
STARTUP_TIMEOUT = 60  # seconds
SERVERS: list['JupyterServer'] = []  # servers started by this process


class JupyterError(RuntimeError):
    pass


def notebook_installed() -> bool:
    return importlib.util.find_spec('notebook') is not None


def _request(info: dict, api: str, method: str = 'GET', timeout: float = 2):
    """Call a server's REST API, bypassing any http proxy (servers are on this machine)"""
    request = urllib.request.Request(info['url'].rstrip('/') + api, method=method, data=b'' if method == 'POST' else None,
                                     headers={'Authorization': f"token {info.get('token', '')}"})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(request, timeout=timeout) as response:
        return response.status


def _is_local(info: dict) -> bool:
    """True if the server runs on this machine and answers"""
    host = urlparse(info.get('url', '')).hostname or ''
    if host not in {'localhost', '127.0.0.1', '::1', socket.gethostname(), socket.getfqdn()}:
        return False
    try:
        return _request(info, '/api/status', timeout=1) == 200
    except OSError:
        return False


def running_servers() -> list[dict]:
    """
    Return info dicts (url, token, root_dir, pid, port...) of the user's Jupyter servers running on this machine.

    The runtime folder is often in the (shared) home directory, so it also lists servers on other machines,
    e.g. JupyterHub. Those can't see this machine's files, and their pid may match an unrelated local process,
    so only servers on this host that answer are returned. Unlike jupyter_server's list_running_servers,
    no runtime files are deleted.
    """
    if importlib.util.find_spec('jupyter_core') is None:
        return []
    from jupyter_core.paths import jupyter_runtime_dir
    servers = []
    for filename in sorted(glob.glob(os.path.join(jupyter_runtime_dir(), 'jpserver-*.json'))):
        try:
            with open(filename) as f:
                info = json.load(f)
        except (OSError, ValueError):
            continue
        if _is_local(info):
            servers.append(info)
    return servers


def _contains(folder: str, path: str) -> bool:
    folder, path = os.path.realpath(folder), os.path.realpath(path)
    return os.path.commonpath([folder, path]) == folder


def server_for(path: str) -> dict | None:
    """Return a running server whose root folder contains path, or None"""
    for info in running_servers():
        if info.get('root_dir') and _contains(info['root_dir'], path):
            return info
    return None


def server_url(info: dict, path: str | None = None) -> str:
    """URL, with token, of a file or folder in a running server (the server's root if path is None)"""
    page = 'tree'
    relpath = ''
    if path:
        relpath = os.path.relpath(os.path.realpath(path), os.path.realpath(info['root_dir']))
        relpath = '' if relpath == '.' else quote(relpath.replace(os.sep, '/'))
        if path.endswith('.ipynb'):
            page = 'notebooks'
    url = info['url'].rstrip('/') + f"/{page}/{relpath}".rstrip('/')
    return url + (f"?token={info['token']}" if info.get('token') else '')


def log_filename(keep_days: float = 30) -> str:
    """New log file name in the temp folder, removing this user's logs older than keep_days"""
    prefix = os.path.join(temp_dir(), f"mmg_jupyter_{getpass.getuser()}_")
    for old_log in glob.glob(prefix + '*.log'):
        try:
            if time.time() - os.path.getmtime(old_log) > keep_days * 24 * 3600:
                os.remove(old_log)
        except OSError:
            pass
    return prefix + time.strftime('%Y%m%d_%H%M%S') + '.log'


class JupyterServer:
    """A Jupyter Notebook server started in the background, with output written to a log file"""

    def __init__(self, root_dir: str, open_path: str | None = None):
        if not notebook_installed():
            raise JupyterError(INSTALL_MESSAGE)
        if not os.path.isdir(root_dir):
            raise JupyterError(f"Folder does not exist:\n{root_dir}")
        self.root_dir = root_dir
        self.open_path = open_path or root_dir
        self.log_file = log_filename()
        command = [sys.executable, '-m', 'jupyter', 'notebook', '--no-browser',
                   f'--ServerApp.root_dir={root_dir}']
        if hasattr(os, 'geteuid') and os.geteuid() == 0:
            command.append('--allow-root')  # e.g. in containers
        with open(self.log_file, 'w') as log:
            log.write(f"$ {' '.join(command)}\n")
            log.flush()
            self.process = subprocess.Popen(
                command, cwd=root_dir, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                start_new_session=True,  # keep running if the viewer closes
            )
        self.started = time.time()
        self._info = None
        SERVERS.append(self)

    def info(self) -> dict | None:
        """Server info once the server is ready, else None"""
        if self._info is None:
            self._info = next((s for s in running_servers() if s.get('pid') == self.process.pid), None)
        return self._info

    def url(self) -> str | None:
        """URL of open_path once the server is ready, else None"""
        info = self.info()
        return server_url(info, self.open_path) if info else None

    def failed(self) -> bool:
        return self.process.poll() is not None

    def timed_out(self) -> bool:
        return time.time() - self.started > STARTUP_TIMEOUT

    def log(self, lines: int = 0) -> str:
        try:
            with open(self.log_file, errors='replace') as f:
                text = f.readlines()
        except OSError:
            return ''
        return ''.join(text[-lines:] if lines else text)

    def stop(self):
        if not self.failed():
            self.process.terminate()


def start_or_find(path: str) -> tuple[JupyterServer | None, str | None]:
    """
    Open a notebook file or folder in Jupyter.
    Returns (None, url) if a running server already contains path,
    otherwise starts a server in the folder and returns (server, None): poll server.url() until it is ready.
    """
    if not notebook_installed():
        raise JupyterError(INSTALL_MESSAGE)
    info = server_for(path)
    if info:
        return None, server_url(info, path)
    root_dir = path if os.path.isdir(path) else os.path.dirname(os.path.abspath(path))
    return JupyterServer(root_dir, path), None


def stop_servers(servers: list[dict] | None = None) -> int:
    """
    Stop running Jupyter servers (default: all of the user's servers on this machine), returning the number stopped.
    Uses the server's shutdown API rather than its pid, so an unrelated process can't be killed.
    """
    servers = running_servers() if servers is None else servers
    stopped = 0
    for info in servers:
        try:
            _request(info, '/api/shutdown', method='POST')
            stopped += 1
        except (OSError, KeyError):
            pass
    return stopped


def copy_for_reprocessing(notebook: str, output_folder: str | None = None) -> str:
    """Copy a processed notebook to output_folder (default: the visit's processing folder), returning the copy"""
    path, name = os.path.split(notebook)
    if output_folder is None:
        if not path.endswith(os.path.join('processed', 'notebooks')):
            raise JupyterError(f"Can't find the processing folder for {notebook}")
        output_folder = os.path.join(os.path.dirname(os.path.dirname(path)), 'processing')
    new_filename = os.path.join(output_folder, name)
    if not os.path.isfile(new_filename):
        shutil.copy(notebook, new_filename)
    return new_filename


def notebook_html(notebook: str) -> str:
    """Export a notebook, without running it, to an html file in the temp folder, returning its name.
    The same file is overwritten each time, as notebooks with plots can be large."""
    import nbformat
    from nbconvert import HTMLExporter
    body, _ = HTMLExporter().from_notebook_node(nbformat.read(notebook, as_version=4))
    filename = os.path.join(temp_dir('mmg_notebook_html'), 'notebook.html')
    with open(filename, 'w', encoding='utf-8') as f:
        f.write(body)
    return filename


def terminal_command() -> list[str] | None:
    """Command prefix that opens a terminal window running a command, or None if no terminal is found"""
    for terminal, prefix in [('gnome-terminal', ['--']), ('konsole', ['-e']), ('xfce4-terminal', ['-x']),
                             ('xterm', ['-e'])]:
        if shutil.which(terminal):
            return [terminal, *prefix]
    return None


def follow_log_in_terminal(log_file: str):
    """Open a terminal window showing the log file as it is written"""
    terminal = terminal_command()
    if terminal is None:
        raise JupyterError('No terminal program found (gnome-terminal, konsole, xfce4-terminal or xterm)')
    subprocess.Popen([*terminal, 'tail', '-n', '+1', '-f', log_file], start_new_session=True)


def open_terminal(directory: str):
    """Open a terminal window in a folder"""
    terminal = terminal_command()
    if terminal is None:
        raise JupyterError('No terminal program found (gnome-terminal, konsole, xfce4-terminal or xterm)')
    subprocess.Popen(terminal[:1], cwd=directory, start_new_session=True)
