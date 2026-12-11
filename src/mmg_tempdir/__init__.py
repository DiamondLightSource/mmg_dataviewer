"""
Writable temporary folders for the data viewers and mmg_jupyter.

The system temp folder (normally /tmp) is used if this user can write to it, otherwise
a cache folder in the home directory. Home directories have small quotas, so only small
files (config, icons, logs, notebook copies) should be written here.

Subfolders are named per user: a shared name such as /tmp/mmg_qt_dataviewer_icons is
owned by whoever made it first, and other users can't write into it.
"""
import os
import getpass
import tempfile
import functools

HOME_FALLBACK = os.path.join(os.path.expanduser('~'), '.cache', 'mmg_dataviewer')


def _writable(folder: str) -> bool:
    try:
        os.makedirs(folder, exist_ok=True)
    except OSError:
        return False
    return os.access(folder, os.W_OK | os.X_OK)


@functools.cache
def base_temp_dir() -> str:
    """The system temp folder if it is writable, otherwise ~/.cache/mmg_dataviewer"""
    system = tempfile.gettempdir()  # falls back to the current directory if no temp folder is writable
    if os.path.abspath(system) != os.path.abspath(os.getcwd()) and _writable(system):
        return system
    if _writable(HOME_FALLBACK):
        return HOME_FALLBACK
    return system  # nothing is writable: the viewers still start, but can't save files


def temp_dir(name: str = '') -> str:
    """Writable temporary folder, or its per-user subfolder '{name}_{user}' if name is given"""
    base = base_temp_dir()
    if not name:
        return base
    folder = os.path.join(base, f"{name}_{getpass.getuser()}")
    if not _writable(folder):
        raise OSError(f"Can't write to temporary folder {folder}")
    return folder
