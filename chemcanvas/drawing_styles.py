# -*- coding: utf-8 -*-
# Publication Drawing Style Presets for ChemCanvas (Settings -> Drawing Style)
import os
import json

try:
    from PyQt6.QtGui import QAction, QActionGroup
    _IS_QT6 = True
except ImportError:
    try:
        from PyQt5.QtWidgets import QAction, QActionGroup
        _IS_QT6 = False
    except ImportError:
        from PySide6.QtGui import QAction, QActionGroup
        _IS_QT6 = True

from app_data import App, Settings
from molecule import Molecule

try:
    from tool_helpers import draw_recursively
except Exception:
    draw_recursively = None

STATE_FILE = os.path.join(os.path.expanduser("~"), ".config", "chemcanvas_drawing_style.json")

DRAWING_STYLES = [
    (
        "Normal (Default)",
        {
            "bond_length": 30,
            "bond_width": 1.5,
            "bond_spacing_ratio": 0.18,
            "wedge_width": 5,
            "font_family": "Sans",
            "font_size": 12,
        },
    ),
    (
        "ACS Style",
        {
            "bond_length": 22,
            "bond_width": 0.9,
            "bond_spacing_ratio": 0.18,
            "wedge_width": 3,
            "font_family": "Arial",
            "font_size": 10,
        },
    ),
    (
        "RSC Style",
        {
            "bond_length": 21,
            "bond_width": 1.05,
            "bond_spacing_ratio": 0.16,
            "wedge_width": 3,
            "font_family": "Arial",
            "font_size": 9,
        },
    ),
    (
        "Wiley / Eur. J. Org. Chem.",
        {
            "bond_length": 26,
            "bond_width": 1.15,
            "bond_spacing_ratio": 0.17,
            "wedge_width": 3,
            "font_family": "Arial",
            "font_size": 10,
        },
    ),
    (
        "Elsevier / Phytochemistry",
        {
            "bond_length": 26,
            "bond_width": 1.05,
            "bond_spacing_ratio": 0.18,
            "wedge_width": 3,
            "font_family": "Arial",
            "font_size": 10,
        },
    ),
]

STYLE_MAP = dict(DRAWING_STYLES)


def _cast_like_existing(obj, attr, val):
    cur = getattr(obj, attr, None)
    if isinstance(cur, bool):
        return bool(val)
    if isinstance(cur, int):
        return int(round(float(val)))
    if isinstance(cur, float):
        return float(val)
    return val


def _load_saved_style_name():
    try:
        if os.path.exists(STATE_FILE):
            with open(STATE_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                name = data.get("style", "")
                if name in STYLE_MAP:
                    return name
    except Exception:
        pass
    return "Normal (Default)"


def _save_style_name(name):
    try:
        os.makedirs(os.path.dirname(STATE_FILE), exist_ok=True)
        with open(STATE_FILE, "w", encoding="utf-8") as f:
            json.dump({"style": name}, f)
    except Exception:
        pass


def _purge_all_graphics_for_molecules(canvas, target_mols):
    """Completely remove every QGraphicsItem (drawings + selection highlights) for target_mols
    and reset internal item lists on Atom/Bond/Molecule so repeated redraws never leave ghosts.
    """
    # 1. Clear selection state via every available canvas API
    for fn_name in ("deselect_all", "unselect_all", "clear_selection"):
        fn = getattr(canvas, fn_name, None)
        if callable(fn):
            try:
                fn()
            except Exception:
                pass
    try:
        canvas.clearSelection()
    except Exception:
        pass

    # Clear any selection tracking containers on canvas
    for sel_attr in ("selected_objs", "selection_items", "selected_items", "highlight_items"):
        cont = getattr(canvas, sel_attr, None)
        if isinstance(cont, (list, set, dict)):
            if sel_attr != "selected_objs":
                for it in list(cont.values() if isinstance(cont, dict) else cont):
                    try:
                        if hasattr(it, "scene") and it.scene() is canvas:
                            canvas.removeItem(it)
                    except Exception:
                        pass
            try:
                cont.clear()
            except Exception:
                pass

    # 2. Collect every QGraphicsItem referenced anywhere on target_mols, their atoms, or their bonds
    all_objs = []
    for m in target_mols:
        all_objs.append(m)
        all_objs.extend(getattr(m, "atoms", []))
        all_objs.extend(getattr(m, "bonds", []))

    target_ids = {id(o) for o in all_objs}

    for obj in all_objs:
        # Call native delete/undraw methods first
        for m_name in ("delete_from_paper", "clear_graphics", "remove_items", "undraw"):
            fn = getattr(obj, m_name, None)
            if callable(fn):
                try:
                    fn()
                except Exception:
                    pass

        # Inspect all attributes on obj for QGraphicsItem / list of QGraphicsItems and remove them
        for attr, val in list(getattr(obj, "__dict__", {}).items()):
            if val is None:
                continue
            if hasattr(val, "scene") and callable(getattr(val, "scene")):
                try:
                    if val.scene() is canvas:
                        canvas.removeItem(val)
                except Exception:
                    pass
                try:
                    setattr(obj, attr, None)
                except Exception:
                    pass
            elif isinstance(val, (list, set)) and "item" in attr.lower():
                for it in list(val):
                    try:
                        if hasattr(it, "scene") and it.scene() is canvas:
                            canvas.removeItem(it)
                    except Exception:
                        pass
                try:
                    val.clear()
                except Exception:
                    pass

    # 3. Sweep the entire QGraphicsScene for any leftover item (such as blue selection polygons/ellipses)
    # that still points to one of our molecules/atoms/bonds
    for item in list(canvas.items()):
        for ref_attr in ("data_obj", "obj", "parent_obj", "chem_obj", "target_obj"):
            ref = getattr(item, ref_attr, None)
            if ref is not None and id(ref) in target_ids:
                try:
                    canvas.removeItem(item)
                except Exception:
                    pass
                break


def _redraw_molecules_cleanly(canvas, target_mols):
    _purge_all_graphics_for_molecules(canvas, target_mols)

    # Redraw cleanly using ChemCanvas's native draw_recursively
    if callable(draw_recursively):
        for m in target_mols:
            try:
                draw_recursively(m)
            except Exception:
                pass
    else:
        for m in target_mols:
            for a in getattr(m, "atoms", []):
                if hasattr(a, "draw"):
                    try:
                        a.draw()
                    except Exception:
                        pass
            for b in getattr(m, "bonds", []):
                if hasattr(b, "draw"):
                    try:
                        b.draw()
                    except Exception:
                        pass
            if hasattr(m, "draw"):
                try:
                    m.draw()
                except Exception:
                    pass

    # Ensure newly drawn items are deselected and have no stale selection halo
    for fn_name in ("deselect_all", "unselect_all", "clear_selection"):
        fn = getattr(canvas, fn_name, None)
        if callable(fn):
            try:
                fn()
            except Exception:
                pass

    if hasattr(canvas, "save_state_to_undo_stack"):
        try:
            canvas.save_state_to_undo_stack("Change Drawing Style")
        except Exception:
            pass

    try:
        canvas.update()
        for v in canvas.views():
            v.viewport().update()
    except Exception:
        pass


def apply_drawing_style(style_name, rescale_existing=True, announce=True):
    spec = STYLE_MAP.get(style_name)
    if not spec:
        return

    old_bl = float(getattr(Settings, "bond_length", 30)) or 30.0
    new_bl = int(spec["bond_length"])
    new_bw = float(spec["bond_width"])
    new_gap = round(new_bl * float(spec["bond_spacing_ratio"]), 2)
    new_ww = int(spec["wedge_width"])
    new_ff = spec["font_family"]
    new_fs = int(spec["font_size"])

    attr_updates = {
        "bond_length": new_bl,
        "bondLength": new_bl,
        "bond_width": new_bw,
        "bondWidth": new_bw,
        "bond_spacing": new_gap,
        "bondSpacing": new_gap,
        "double_bond_spacing": new_gap,
        "wedge_width": new_ww,
        "wedgeWidth": new_ww,
        "atom_font_family": new_ff,
        "font_family": new_ff,
        "atom_font_size": new_fs,
        "font_size": new_fs,
    }
    for attr, val in attr_updates.items():
        if hasattr(Settings, attr):
            try:
                setattr(Settings, attr, _cast_like_existing(Settings, attr, val))
            except Exception:
                pass

    canvas = App.canvas
    if canvas and rescale_existing:
        scale = new_bl / old_bl if abs(old_bl) > 1e-6 else 1.0
        target_mols = []
        seen = set()
        for obj in getattr(canvas, "selected_objs", []):
            m = obj if isinstance(obj, Molecule) else getattr(obj, "molecule", None)
            if isinstance(m, Molecule) and id(m) not in seen:
                seen.add(id(m))
                target_mols.append(m)
        if not target_mols:
            for item in canvas.items():
                for ref_attr in ("data_obj", "obj", "parent_obj"):
                    d_obj = getattr(item, ref_attr, None)
                    m = d_obj if isinstance(d_obj, Molecule) else getattr(d_obj, "molecule", None)
                    if isinstance(m, Molecule) and id(m) not in seen:
                        seen.add(id(m))
                        target_mols.append(m)

        if target_mols:
            for m in target_mols:
                if m.atoms and abs(scale - 1.0) > 1e-4:
                    cx = sum(a.x for a in m.atoms) / len(m.atoms)
                    cy = sum(a.y for a in m.atoms) / len(m.atoms)
                    for a in m.atoms:
                        a.x = cx + (a.x - cx) * scale
                        a.y = cy + (a.y - cy) * scale
                for a in m.atoms:
                    for fa in ("font_size", "fontSize"):
                        if hasattr(a, fa):
                            try:
                                setattr(a, fa, _cast_like_existing(a, fa, new_fs))
                            except Exception:
                                pass
                    for ff in ("font_family", "fontFamily"):
                        if hasattr(a, ff):
                            try:
                                setattr(a, ff, new_ff)
                            except Exception:
                                pass
                for b in m.bonds:
                    for wa in ("width", "bond_width", "line_width"):
                        if hasattr(b, wa):
                            try:
                                setattr(b, wa, _cast_like_existing(b, wa, new_bw))
                            except Exception:
                                pass
                    for ga in ("spacing", "bond_spacing"):
                        if hasattr(b, ga):
                            try:
                                setattr(b, ga, _cast_like_existing(b, ga, new_gap))
                            except Exception:
                                pass

            _redraw_molecules_cleanly(canvas, target_mols)

    _save_style_name(style_name)
    if announce and App.window:
        App.window.showStatus(
            f"Drawing Style: {style_name} (Bond: {new_bl}px, Width: {new_bw:.2f}px, Font: {new_ff} {new_fs}pt)"
        )


def attach_drawing_style_menu(window):
    if getattr(window, "_has_drawing_style_menu", False):
        return

    settings_menu = getattr(window, "menuSettings", None)
    if settings_menu is None and hasattr(window, "menuBar"):
        for act in window.menuBar().actions():
            txt = act.text().replace("&", "").strip().lower()
            if txt in ("settings", "options", "preferences") and act.menu() is not None:
                settings_menu = act.menu()
                break

    if settings_menu is None and hasattr(window, "menuBar"):
        settings_menu = window.menuBar().addMenu("&Settings")
        for act in window.menuBar().actions():
            if act.text().replace("&", "").strip().lower() == "help":
                window.menuBar().removeAction(settings_menu.menuAction())
                window.menuBar().insertMenu(act, settings_menu)
                break

    if settings_menu is None:
        return

    style_menu = settings_menu.addMenu("Drawing Style")
    group = QActionGroup(window)
    group.setExclusive(True)

    active_name = _load_saved_style_name()
    for name, _ in DRAWING_STYLES:
        act = QAction(name, window)
        act.setCheckable(True)
        if name == active_name:
            act.setChecked(True)
        act.triggered.connect(lambda checked=False, s=name: apply_drawing_style(s, rescale_existing=True, announce=True))
        group.addAction(act)
        style_menu.addAction(act)

    apply_drawing_style(active_name, rescale_existing=False, announce=False)

    window.menuDrawingStyle = style_menu
    window._drawingStyleGroup = group
    window._has_drawing_style_menu = True
