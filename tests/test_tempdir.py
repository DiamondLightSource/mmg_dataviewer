"""
Temporary folders fall back to the home directory when the system temp folder isn't writable
"""
import os
import getpass
import tempfile

import pytest

import mmg_tempdir


@pytest.fixture
def fresh(monkeypatch, tmp_path):
    """Clear the cached base folder, and use a temporary home fallback"""
    monkeypatch.setattr(mmg_tempdir, 'HOME_FALLBACK', str(tmp_path / 'home' / '.cache' / 'mmg_dataviewer'))
    mmg_tempdir.base_temp_dir.cache_clear()
    yield tmp_path
    mmg_tempdir.base_temp_dir.cache_clear()


def test_system_temp_dir(fresh, monkeypatch):
    monkeypatch.setattr(tempfile, 'gettempdir', lambda: str(fresh / 'tmp'))
    assert mmg_tempdir.temp_dir() == str(fresh / 'tmp')
    folder = mmg_tempdir.temp_dir('icons')
    assert folder == str(fresh / 'tmp' / f'icons_{getpass.getuser()}')
    assert os.path.isdir(folder)


def test_unwritable_system_temp_dir(fresh, monkeypatch):
    (fresh / 'not_a_folder').write_text('')  # can't make folders in a file, even as root
    monkeypatch.setattr(tempfile, 'gettempdir', lambda: str(fresh / 'not_a_folder' / 'tmp'))
    assert mmg_tempdir.temp_dir() == mmg_tempdir.HOME_FALLBACK
    assert mmg_tempdir.temp_dir('icons').startswith(mmg_tempdir.HOME_FALLBACK)


def test_current_directory_not_used(fresh, monkeypatch):
    """tempfile.gettempdir() returns the current directory if no temp folder is writable"""
    monkeypatch.chdir(fresh)
    monkeypatch.setattr(tempfile, 'gettempdir', lambda: str(fresh))
    assert mmg_tempdir.temp_dir() == mmg_tempdir.HOME_FALLBACK


def test_shared_subfolder_not_used(fresh, monkeypatch):
    """A subfolder made by another user, e.g. /tmp/mmg_qt_dataviewer_icons, isn't used"""
    monkeypatch.setattr(tempfile, 'gettempdir', lambda: str(fresh / 'tmp'))
    (fresh / 'tmp' / 'icons').mkdir(parents=True)
    assert mmg_tempdir.temp_dir('icons') != str(fresh / 'tmp' / 'icons')


def test_notebook_html(fresh, monkeypatch):
    nbformat = pytest.importorskip('nbformat')
    import mmg_jupyter
    monkeypatch.setattr(tempfile, 'gettempdir', lambda: str(fresh / 'tmp'))
    notebook = fresh / 'test.ipynb'
    nb = nbformat.v4.new_notebook(cells=[nbformat.v4.new_markdown_cell('# Hello')])
    nbformat.write(nb, str(notebook))
    html = mmg_jupyter.notebook_html(str(notebook))
    assert html.startswith(str(fresh / 'tmp'))
    assert 'Hello' in open(html).read()


def test_old_jupyter_logs_removed(fresh, monkeypatch):
    import mmg_jupyter
    monkeypatch.setattr(tempfile, 'gettempdir', lambda: str(fresh / 'tmp'))
    old = fresh / 'tmp' / f'mmg_jupyter_{getpass.getuser()}_20000101_000000.log'
    new = fresh / 'tmp' / f'mmg_jupyter_{getpass.getuser()}_20990101_000000.log'
    old.parent.mkdir()
    old.write_text('old')
    new.write_text('new')
    os.utime(old, (0, 0))
    log = mmg_jupyter.log_filename()
    assert log.startswith(str(fresh / 'tmp'))
    assert not old.exists() and new.exists()
