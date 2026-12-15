"""Register the frozen Qt DLL locations before importing PySide6."""

import os
import sys
import ctypes


if sys.platform == "win32":
    _runtime_root = getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
    _dll_dirs = (
        os.path.join(_runtime_root, "PySide6"),
        os.path.join(_runtime_root, "shiboken6"),
    )
    # Keep the returned handles on sys for the process lifetime. On Windows,
    # dropping a handle removes that directory from LoadLibraryEx searches.
    sys._embedded_qt_dll_directory_handles = [
        os.add_dll_directory(_dll_dir)
        for _dll_dir in _dll_dirs
        if os.path.isdir(_dll_dir)
    ]
    # QtCore needs ICU and other sibling runtime DLLs collected at _MEIPASS.
    # Keep the bundle root on PATH, but do not register it as a user DLL dir:
    # unrelated bundled system DLLs there can shadow Windows' own runtimes.
    os.environ["PATH"] = os.pathsep.join(
        (*_dll_dirs, _runtime_root, os.environ.get("PATH", ""))
    )
    _qtcore_path = os.path.join(_dll_dirs[0], "Qt6Core.dll")
    if os.path.isfile(_qtcore_path):
        sys._embedded_qtcore_handle = ctypes.WinDLL(_qtcore_path)
