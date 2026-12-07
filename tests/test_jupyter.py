"""
Tests of the Jupyter launcher shared by the Qt and tk viewers (mmg_jupyter): no GUI needed
"""
import os
import time
import urllib.request

import pytest

import mmg_jupyter


def make_notebook(folder) -> str:
    nbformat = pytest.importorskip('nbformat')
    filename = os.path.join(folder, 'my notebook.ipynb')
    nbformat.write(nbformat.v4.new_notebook(), filename)
    return filename


def test_server_url(tmp_path):
    info = {'url': 'http://localhost:8888/', 'token': 'abc', 'root_dir': str(tmp_path)}
    os.makedirs(tmp_path / 'sub dir')
    assert mmg_jupyter.server_url(info) == 'http://localhost:8888/tree?token=abc'
    assert mmg_jupyter.server_url(info, str(tmp_path)) == 'http://localhost:8888/tree?token=abc'
    assert mmg_jupyter.server_url(info, str(tmp_path / 'sub dir')) == 'http://localhost:8888/tree/sub%20dir?token=abc'
    assert (mmg_jupyter.server_url(info, str(tmp_path / 'sub dir' / 'a.ipynb'))
            == 'http://localhost:8888/notebooks/sub%20dir/a.ipynb?token=abc')


def test_reuses_running_server(tmp_path, monkeypatch):
    info = {'url': 'http://localhost:8888/', 'token': '', 'root_dir': str(tmp_path), 'pid': 1}
    monkeypatch.setattr(mmg_jupyter, 'running_servers', lambda: [info])
    monkeypatch.setattr(mmg_jupyter, 'notebook_installed', lambda: True)
    notebook = str(tmp_path / 'a.ipynb')
    assert mmg_jupyter.server_for(notebook) == info
    assert mmg_jupyter.server_for(os.path.dirname(tmp_path)) is None
    assert mmg_jupyter.start_or_find(notebook) == (None, 'http://localhost:8888/notebooks/a.ipynb')


def test_not_installed(tmp_path, monkeypatch):
    monkeypatch.setattr(mmg_jupyter, 'notebook_installed', lambda: False)
    with pytest.raises(mmg_jupyter.JupyterError, match='pip install notebook'):
        mmg_jupyter.start_or_find(str(tmp_path))


def test_copy_for_reprocessing(tmp_path):
    notebooks = tmp_path / 'processed' / 'notebooks'
    os.makedirs(notebooks)
    os.makedirs(tmp_path / 'processing')
    original = make_notebook(notebooks)
    copy = mmg_jupyter.copy_for_reprocessing(original)
    assert copy == str(tmp_path / 'processing' / 'my notebook.ipynb') and os.path.isfile(copy)
    assert mmg_jupyter.copy_for_reprocessing(original, str(tmp_path)) == str(tmp_path / 'my notebook.ipynb')


def test_ignores_other_machines(tmp_path, monkeypatch):
    """Runtime files of servers on other hosts (e.g. JupyterHub in a shared home) are ignored, not deleted"""
    import json
    monkeypatch.setenv('JUPYTER_RUNTIME_DIR', str(tmp_path))
    hub = tmp_path / f'jpserver-{os.getpid()}.json'  # pid of a live local process, as can happen
    hub.write_text(json.dumps({'url': 'http://jupyter-someone:8888/user/someone/', 'token': 'x',
                               'root_dir': '/', 'pid': os.getpid()}))
    assert mmg_jupyter.running_servers() == []
    assert mmg_jupyter.server_for(str(tmp_path)) is None
    assert hub.exists()


def test_start_and_stop_server(tmp_path, monkeypatch):
    """Start a real server, wait until the notebook page loads, then stop it"""
    if not mmg_jupyter.notebook_installed():
        pytest.skip('notebook not installed')
    # own runtime folder, so the user's running servers aren't found or stopped
    monkeypatch.setenv('JUPYTER_RUNTIME_DIR', str(tmp_path / 'runtime'))
    os.makedirs(tmp_path / 'nb')
    notebook = make_notebook(tmp_path / 'nb')
    server, url = mmg_jupyter.start_or_find(notebook)
    assert url is None
    try:
        while not (url := server.url()):
            assert not server.failed(), server.log()
            assert not server.timed_out(), server.log()
            time.sleep(0.2)
        assert '/notebooks/my%20notebook.ipynb?token=' in url
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        assert opener.open(url).status == 200
        assert mmg_jupyter.start_or_find(str(tmp_path / 'nb'))[0] is None, 'running server not reused'
        assert mmg_jupyter.stop_servers() == 1
        server.process.wait(15)
    finally:
        server.stop()
    assert 'ServerApp' in server.log()
