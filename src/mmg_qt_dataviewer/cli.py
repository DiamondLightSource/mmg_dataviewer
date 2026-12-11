"""
Command line interface for the Qt Dataviewer

    $ dataviewer-qt                     # experiment selection window for the default beamline
    $ dataviewer-qt i16                 # experiment selection window for a beamline
    $ dataviewer-qt /path/to/experiment # data viewer for a folder of NeXus files
    $ dataviewer-qt /path/to/scan.nxs   # NeXus viewer for a single file

    $ msmapper-qt                                   # MSMapper window for the current experiment
    $ msmapper-qt /path/to/1234.nxs /path/to/1235.nxs   # MSMapper window with these scans
    $ msmapper-qt /path/to/experiment 1234 1235     # a data folder and scan numbers
    $ msmapper-qt i16 ...                           # use a beamline's config
"""
import os
import sys

from mmg_toolbox.utils.env_functions import get_beamline, get_beamline_from_directory, get_processing_directory
from .config import BEAMLINE_CONFIG, get_config
from .common import get_app, show_window


def run(*args: str):
    if any(arg in ('-h', '--help') for arg in args):
        print(__doc__)
        print(f"Available beamlines: {list(BEAMLINE_CONFIG)}")
        return
    get_app(theme=get_config().get('theme', 'system'))
    beamline = next((arg for arg in args if arg in BEAMLINE_CONFIG), get_beamline())
    for arg in args:
        if os.path.exists(arg):
            path = os.path.abspath(arg)
            config = get_config(beamline=get_beamline_from_directory(path, beamline))
            if os.path.isdir(path):
                from .data_viewer import DataViewer
                return show_window(DataViewer(path, config))
            from .nexus_viewer import NexusViewer
            return show_window(NexusViewer(path, config))
    from .title_window import TitleWindow
    return show_window(TitleWindow(beamline))


def cli_run():
    run(*sys.argv[1:])


def msmapper_args(*args: str) -> tuple[str, str, list[int]]:
    """
    Read msmapper-qt arguments: scan files, or a data folder and scan numbers, and a beamline.
    Returns (beamline, data folder, scan numbers). The scan files must all be in one folder.
    """
    from mmg_toolbox.utils.file_functions import get_scan_number
    beamline, folders, numbers = '', [], []
    for arg in args:
        if arg in BEAMLINE_CONFIG:
            beamline = arg
        elif os.path.isdir(arg):
            folders.append(os.path.abspath(arg))
        elif os.path.isfile(arg):
            folders.append(os.path.dirname(os.path.abspath(arg)))
            numbers.append(get_scan_number(arg))
        elif arg.lstrip('-').isdigit():  # scan numbers, or -1 for the last scan
            numbers.append(int(arg))
        else:
            raise ValueError(f"Not a scan file, folder, scan number or beamline: {arg}")
    if len(set(folders)) > 1:
        raise ValueError(f"The scans must all be in one folder, not: {sorted(set(folders))}")
    return beamline, (folders[0] if folders else ''), numbers


def run_msmapper(*args: str):
    """Open the MSMapper window, with scan files, or a data folder and scan numbers, and a beamline"""
    if any(arg in ('-h', '--help') for arg in args):
        print(__doc__)
        print(f"Available beamlines: {list(BEAMLINE_CONFIG)}")
        return
    beamline, folder, numbers = msmapper_args(*args)
    get_app(theme=get_config().get('theme', 'system'))
    beamline = beamline or get_beamline()
    config = get_config(beamline=get_beamline_from_directory(folder, beamline) if folder else beamline)
    from .msmapper import MsMapperWindow
    window = MsMapperWindow(config, numbers, folder)
    if folder:  # the processing folder of these scans, not the one last used
        window.proc_dir.setText(get_processing_directory(folder))
    return show_window(window)


def cli_msmapper():
    try:
        run_msmapper(*sys.argv[1:])
    except ValueError as e:
        sys.exit(f"msmapper-qt: {e}")
