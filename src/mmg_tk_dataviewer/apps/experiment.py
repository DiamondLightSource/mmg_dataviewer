
from tkinter.messagebox import askokcancel

from mmg_toolbox.beamline_metadata.default_scripts import create_beamline_scripts

from ..misc.config import get_config, C
from ..misc.functions import topmenu
from ..misc.styles import create_root
from ..misc.jupyter import open_in_jupyter, stop_jupyter, open_terminal


def create_title_window(beamline: str | None = None):
    """Title Window"""
    from ..widgets.title_window import TitleWindow
    from .log_viewer import create_gda_terminal_log_viewer
    from .file_browser import create_nexus_file_browser, create_file_browser, create_jupyter_browser
    from .scans import create_range_selector
    from .nexus import create_nexus_viewer
    from .data_viewer import create_data_viewer
    from .python_editor import create_python_editor
    from .visit_viewer import create_visit_viewer
    from ..xmcd_visualiser import create_xmcd_visualiser


    root = create_root(window_title='Beamline Data Viewer')
    config = get_config(beamline=beamline)

    widget = TitleWindow(root, config)

    def create_scripts():
        instrument = widget.config.get(C.beamline, beamline)
        folder = widget.proc_dir.get()
        response = askokcancel(
            title=f"Create Example Scripts",
            message=f"Create Example Scripts for {instrument.upper()} in folder:",
            detail=folder,
            parent=root,
        )
        if response:
            create_beamline_scripts(instrument, folder)

    menu = {
        'File': {
            'File Browser': lambda: create_file_browser(root, config.get(C.default_directory, None)),
            'NeXus File Browser': lambda: create_nexus_file_browser(root, config.get(C.default_directory, None)),
            'NeXus File Viewer': lambda: create_nexus_viewer('', root, config),
            'Jupyter Browser': lambda: create_jupyter_browser(root, widget.notebook_dir.get()),
            'Data Viewer': lambda: create_data_viewer(widget.data_dir.get(), root, config),
            'Range selector': lambda: create_range_selector(widget.data_dir.get(), root, config),
            'Log viewer': lambda: create_gda_terminal_log_viewer(widget.data_dir.get(), root),
            'Visit Viewer': lambda: create_visit_viewer(config),
        },
        'Processing': {
            'Script Editor': lambda: create_python_editor(None, root, config),
            'XMCD Visualiser': lambda: create_xmcd_visualiser(data_directory=widget.data_dir.get(), parent=root, config=config),
            'Create Example Scripts': create_scripts,
            'Open a terminal': lambda: open_terminal(widget.data_dir.get(), root),
            'Start Jupyter (processing)': lambda: open_in_jupyter(widget.proc_dir.get(), root),
            'Start Jupyter (notebooks)': lambda: open_in_jupyter(widget.notebook_dir.get(), root),
            'Stop Jupyter servers': lambda: stop_jupyter(root),
        }
    }
    menu.update(widget.menu_items())

    topmenu(root, menu, add_themes=True, add_about=True, config=config)

    root.mainloop()
    return root
