# -*- coding: utf-8 -*-
# Automatically switch active tool to Select/Move whenever an existing file is opened
try:
    from PyQt6.QtCore import QTimer
except ImportError:
    try:
        from PyQt5.QtCore import QTimer
    except ImportError:
        from PySide6.QtCore import QTimer

from app_data import App


def activate_select_move_tool(window=None):
    """Switch ChemCanvas active tool to Select/Move without disturbing startup blank-canvas defaults."""
    win = window or getattr(App, "window", None)
    canvas = getattr(App, "canvas", None)

    # 1. Try triggering the Select/Move toolbar/menu QAction directly (updates button checked state too)
    if win is not None:
        for attr_name in (
            "actionSelect",
            "actionMove",
            "actionSelectMove",
            "action_select",
            "action_move",
            "selectAction",
            "moveAction",
        ):
            act = getattr(win, attr_name, None)
            if act is not None and hasattr(act, "trigger"):
                try:
                    if not act.isChecked():
                        act.trigger()
                    return
                except Exception:
                    pass

        # Search all QActions on window by tooltip / text
        try:
            for act in win.findChildren(type(win.actionGenSmiles)):
                label = f"{act.text()} {act.toolTip()}".lower()
                if "select" in label and ("move" in label or "object" in label or label.strip() == "select"):
                    if not act.isChecked():
                        act.trigger()
                    return
        except Exception:
            pass

    # 2. Fallback: switch tool directly on window or canvas
    for target in (win, canvas):
        if target is None:
            continue
        for fn_name in ("select_tool", "set_tool", "change_tool", "activate_tool"):
            fn = getattr(target, fn_name, None)
            if callable(fn):
                for tool_key in ("select", "move", "MoveTool", "SelectTool"):
                    try:
                        fn(tool_key)
                        return
                    except Exception:
                        pass


def hook_open_file_select_tool(window):
    """Wrap file-open / CLI-load entry points on MainWindow so opening an existing file
    defaults to the Select/Move tool instead of Draw Molecule."""
    if getattr(window, "_has_open_select_hook", False):
        return

    open_methods = (
        "openFile",
        "open_file",
        "openDocument",
        "open_document",
        "loadFile",
        "load_file",
        "readFile",
        "read_file",
        "importFile",
        "import_file",
        "openRecentFile",
        "open_recent_file",
    )

    for m_name in open_methods:
        orig = getattr(window, m_name, None)
        if callable(orig):
            def _make_wrapper(fn):
                def _wrapped(*args, **kwargs):
                    res = fn(*args, **kwargs)
                    canvas = getattr(App, "canvas", None)
                    has_objs = False
                    if canvas is not None:
                        has_objs = bool(getattr(canvas, "objects", None)) or len(canvas.items()) > 1
                    if has_objs:
                        QTimer.singleShot(0, lambda: activate_select_move_tool(window))
                    return res
                return _wrapped
            setattr(window, m_name, _make_wrapper(orig))

    # Also handle files passed directly at startup (e.g., double-clicking a .mol/.ccv file in Thunar)
    def _check_initial_loaded_file():
        canvas = getattr(App, "canvas", None)
        if canvas is not None:
            has_objs = bool(getattr(canvas, "objects", None)) or len(canvas.items()) > 1
            if has_objs:
                activate_select_move_tool(window)

    QTimer.singleShot(150, _check_initial_loaded_file)
    window._has_open_select_hook = True
