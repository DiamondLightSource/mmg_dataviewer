"""
mmg_toolbox Qt dataviewer
"""

from importlib.metadata import version, PackageNotFoundError

try:
    __version__ = version('mmg-tk-dataviewer')
except PackageNotFoundError:
    __version__ = 'unknown'

from .cli import run, cli_run, run_msmapper, cli_msmapper

__all__ = ['__version__', 'run', 'cli_run', 'run_msmapper', 'cli_msmapper']
