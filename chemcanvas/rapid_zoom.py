# -*- coding: utf-8 -*-
# Rapid Zoom Dropdown Selector for ChemCanvas Status Bar
import math

try:
    from PyQt6.QtWidgets import QComboBox, QSlider, QLabel
    from PyQt6.QtCore import Qt, QRectF
    _IS_QT6 = True
except ImportError:
    try:
        from PyQt5.QtWidgets import QComboBox, QSlider, QLabel
        from PyQt5.QtCore import Qt, QRectF
        _IS_QT6 = False
    except ImportError:
        from PySide6.QtWidgets import QComboBox, QSlider, QLabel
        from PySide6.QtCore import Qt, QRectF
        _IS_QT6 = True

from app_data import App

ZOOM_PRESETS = [
    ("Full page", "full_page"),
    ("Page width", "page_width"),
    ("Fit selected", "fit_selected"),
    ("Fit all", "fit_all"),
    ("25%", 25),
    ("50%", 50),
    ("100%", 100),
    ("200%", 200),
    ("400%", 400),
]


def _get_view_and_scene():
    canvas = getattr(App, "canvas", None)
    if canvas is None:
        return None, None
    views = canvas.views() if hasattr(canvas, "views") else []
    view = views[0] if views else getattr(App.window, "view", None)
    return view, canvas


def _get_page_rect(scene, view):
    # Try ChemCanvas paper/page rect attributes first, fallback to sceneRect
    for attr in ("paper_rect", "page_rect", "pageRect", "paperRect"):
        val = getattr(scene, attr, None)
        if callable(val):
            try:
                val = val()
            except Exception:
                val = None
        if isinstance(val, QRectF) and val.isValid() and val.width() > 0:
            return val
    # Check for a background paper item in scene
    for item in scene.items():
        name = type(item).__name__.lower()
        if "paper" in name or "page" in name:
            br = item.sceneBoundingRect()
            if br.isValid() and br.width() > 50 and br.height() > 50:
                return br
    sr = scene.sceneRect()
    if sr.isValid() and sr.width() > 0:
        return sr
    return QRectF(0, 0, 794, 1123)


def _get_items_bounding_rect(scene, selected_only=False):
    rect = QRectF()
    if selected_only:
        sel_objs = list(getattr(scene, "selected_objs", []))
        sel_ids = {id(o) for o in sel_objs}
        for o in sel_objs:
            for a in getattr(o, "atoms", []):
                sel_ids.add(id(a))
            for b in getattr(o, "bonds", []):
                sel_ids.add(id(b))
        for item in scene.items():
            is_sel = False
            try:
                is_sel = item.isSelected()
            except Exception:
                pass
            if not is_sel:
                for ref_attr in ("data_obj", "obj", "parent_obj", "chem_obj"):
                    ref = getattr(item, ref_attr, None)
                    if ref is not None and id(ref) in sel_ids:
                        is_sel = True
                        break
            if is_sel:
                br = item.sceneBoundingRect()
                if br.isValid() and not br.isEmpty():
                    rect = rect.united(br) if rect.isValid() else br
    else:
        for item in scene.items():
            name = type(item).__name__.lower()
            if "paper" in name or "page" in name or "grid" in name or "selection" in name:
                continue
            br = item.sceneBoundingRect()
            if br.isValid() and not br.isEmpty():
                rect = rect.united(br) if rect.isValid() else br
    return rect


def _apply_zoom_percentage(window, view, scene, pct):
    pct = max(10, min(800, int(round(pct))))
    # 1. If window or view has a native set_zoom / zoom_to / onZoomChanged method, try it first
    for obj in (window, view, scene):
        if obj is None:
            continue
        for fn_name in ("set_zoom", "setZoom", "zoom_to", "zoomTo"):
            fn = getattr(obj, fn_name, None)
            if callable(fn):
                try:
                    fn(pct)
                    return
                except Exception:
                    pass

    # 2. If there is a status-bar zoom QSlider, setting its value automatically triggers ChemCanvas's zoom slot
    slider = getattr(window, "_rapid_zoom_slider", None)
    if slider is not None:
        try:
            if slider.minimum() <= pct <= slider.maximum():
                slider.setValue(pct)
                return
        except Exception:
            pass

    # 3. Direct QGraphicsView transform fallback
    if view is not None:
        try:
            scale_factor = pct / 100.0
            view.resetTransform()
            view.scale(scale_factor, scale_factor)
            for lbl_attr in ("zoomLabel", "zoom_label", "lblZoom"):
                lbl = getattr(window, lbl_attr, None)
                if lbl is not None and hasattr(lbl, "setText"):
                    lbl.setText(f"{pct}%")
        except Exception:
            pass


def apply_rapid_zoom(window, mode):
    view, scene = _get_view_and_scene()
    if view is None or scene is None:
        return

    vp = view.viewport()
    vp_w = max(50, vp.width() - 24)
    vp_h = max(50, vp.height() - 24)

    if isinstance(mode, int):
        _apply_zoom_percentage(window, view, scene, mode)
        return

    if mode == "full_page":
        rect = _get_page_rect(scene, view)
        scale = min(vp_w / max(1.0, rect.width()), vp_h / max(1.0, rect.height()))
        _apply_zoom_percentage(window, view, scene, scale * 100.0)
        view.centerOn(rect.center())
    elif mode == "page_width":
        rect = _get_page_rect(scene, view)
        scale = vp_w / max(1.0, rect.width())
        _apply_zoom_percentage(window, view, scene, scale * 100.0)
        view.centerOn(rect.center().x(), rect.top() + (vp_h / (2.0 * max(0.1, scale))))
    elif mode == "fit_selected":
        rect = _get_items_bounding_rect(scene, selected_only=True)
        if not rect.isValid() or rect.isEmpty():
            if hasattr(window, "showStatus"):
                window.showStatus("No objects selected for Fit selected")
            return
        pad = 30.0
        rect = rect.adjusted(-pad, -pad, pad, pad)
        scale = min(vp_w / max(1.0, rect.width()), vp_h / max(1.0, rect.height()))
        _apply_zoom_percentage(window, view, scene, min(400.0, scale * 100.0))
        view.centerOn(rect.center())
    elif mode == "fit_all":
        rect = _get_items_bounding_rect(scene, selected_only=False)
        if not rect.isValid() or rect.isEmpty():
            rect = _get_page_rect(scene, view)
        else:
            pad = 30.0
            rect = rect.adjusted(-pad, -pad, pad, pad)
        scale = min(vp_w / max(1.0, rect.width()), vp_h / max(1.0, rect.height()))
        _apply_zoom_percentage(window, view, scene, min(400.0, scale * 100.0))
        view.centerOn(rect.center())


def attach_rapid_zoom_dropdown(window):
    """Insert Rapid Zoom Select QComboBox to the left of the magnifying glass icon in the status bar."""
    if getattr(window, "_has_rapid_zoom_dropdown", False):
        return

    sb = window.statusBar() if hasattr(window, "statusBar") else None
    if sb is None:
        return

    combo = QComboBox(window)
    combo.setObjectName("rapidZoomCombo")
    combo.setToolTip("Rapid Zoom Select")
    combo.setFixedHeight(22)
    combo.setMinimumWidth(105)
    for label, mode in ZOOM_PRESETS:
        combo.addItem(label, mode)
    # Default selection to 100%
    combo.setCurrentIndex(6)

    # Locate existing zoom slider and magnifying glass label in statusBar
    sliders = sb.findChildren(QSlider)
    zoom_slider = sliders[0] if sliders else None
    window._rapid_zoom_slider = zoom_slider

    # Find the leftmost zoom widget (magnifying glass icon label immediately preceding the zoom slider)
    insert_index = -1
    if sb.layout() is not None:
        lay = sb.layout()
        for idx in range(lay.count()):
            item = lay.itemAt(idx)
            w = item.widget() if item else None
            if w is None:
                continue
            if w is zoom_slider:
                # If the widget immediately before the slider is the magnifying glass QLabel, insert before it
                if idx > 0:
                    prev_w = lay.itemAt(idx - 1).widget()
                    if isinstance(prev_w, QLabel) and not prev_w.text().strip():
                        insert_index = idx - 1
                    else:
                        insert_index = idx
                else:
                    insert_index = idx
                break

        if insert_index >= 0:
            lay.insertWidget(insert_index, combo)
        else:
            sb.addPermanentWidget(combo)
    else:
        sb.addPermanentWidget(combo)

    def _on_combo_activated(index):
        mode = combo.itemData(index)
        apply_rapid_zoom(window, mode)

    combo.activated.connect(_on_combo_activated)

    # Keep dropdown text synced when user drags the slider manually
    if zoom_slider is not None:
        def _on_slider_val_changed(val):
            pct_text = f"{int(val)}%"
            idx = combo.findText(pct_text)
            combo.blockSignals(True)
            if idx >= 0:
                combo.setCurrentIndex(idx)
            combo.blockSignals(False)
        zoom_slider.valueChanged.connect(_on_slider_val_changed)

    window.rapidZoomCombo = combo
    window._has_rapid_zoom_dropdown = True
