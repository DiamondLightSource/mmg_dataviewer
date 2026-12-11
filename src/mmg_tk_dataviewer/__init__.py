"""
mmg_toolbox tkinter dataviewer
"""

from importlib.metadata import version, PackageNotFoundError

try:
    __version__ = version('mmg-tk-dataviewer')
except PackageNotFoundError:
    __version__ = 'unknown'

from .apps.experiment import create_title_window
from .apps.data_viewer import create_data_viewer
from .apps.nexus import create_nexus_viewer
from .apps.file_browser import create_nexus_file_browser
from .cli import cli_run, run

__all__ = [
    '__version__',
    'create_nexus_file_browser',
    'create_nexus_viewer',
    'create_data_viewer',
    'create_title_window',
    'cli_run',
    'run'
]

