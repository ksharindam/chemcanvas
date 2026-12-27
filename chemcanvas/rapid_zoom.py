# -*- coding: utf-8 -*-
# Rapid Zoom Dropdown Selector for ChemCanvas Status Bar
try:
    from PyQt6.QtWidgets import QComboBox, QSlider, QLabel
    from PyQt6.QtCore import Qt, QRectF, QTimer
except ImportError:
    try:
        from PyQt5.QtWidgets import QComboBox, QSlider, QLabel
        from PyQt5.QtCore import Qt, QRectF, QTimer
    except ImportError:
        from PySide6.QtWidgets import QComboBox, QSlider, QLabel
        from PySide6.QtCore import Qt, QRectF, QTimer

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
    for attr in ("paper_rect", "page_rect", "pageRect", "paperRect"):
        val = getattr(scene, attr, None)
        if callable(val):
            try:
                val = val()
            except Exception:
                val = None
        if isinstance(val, QRectF) and val.isValid() and val.width() > 0:
            return val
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


def _collect_object_rect(obj, visited=None):
    """Recursively compute the scene QRectF for any ChemCanvas object or group of objects."""
    rect = QRectF()
    if obj is None:
        return rect
    if visited is None:
        visited = set()
    oid = id(obj)
    if oid in visited:
        return rect
    visited.add(oid)

    # 1. Inspect underlying QGraphicsItem(s) attached to the object
    for attr in ("item", "graphics_item", "rect_item", "path_item", "text_item", "line_item"):
        it = getattr(obj, attr, None)
        if it is not None and hasattr(it, "sceneBoundingRect"):
            br = it.sceneBoundingRect()
            if br.isValid() and not br.isEmpty():
                rect = rect.united(br) if rect.isValid() else br
    for it in getattr(obj, "items", []) or []:
        if hasattr(it, "sceneBoundingRect"):
            br = it.sceneBoundingRect()
            if br.isValid() and not br.isEmpty():
                rect = rect.united(br) if rect.isValid() else br

    # 2. Recursively gather bounds from child collections (e.g., Molecule atoms/bonds)
    for child_attr in ("atoms", "bonds", "delocalizations", "children", "objects"):
        children = getattr(obj, child_attr, None)
        if children:
            for ch in children:
                cbr = _collect_object_rect(ch, visited)
                if cbr.isValid():
                    rect = rect.united(cbr) if rect.isValid() else cbr

    # 3. Direct geometric coordinate attributes
    if all(hasattr(obj, k) and getattr(obj, k) is not None for k in ("x1", "y1", "x2", "y2")):
        x1, y1, x2, y2 = float(obj.x1), float(obj.y1), float(obj.x2), float(obj.y2)
        br = QRectF(min(x1, x2), min(y1, y2), abs(x2 - x1), abs(y2 - y1))
        rect = rect.united(br) if rect.isValid() else br
    pts = getattr(obj, "points", None)
    if pts:
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        if xs and ys:
            br = QRectF(min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys))
            rect = rect.united(br) if rect.isValid() else br
    if getattr(obj, "x", None) is not None and getattr(obj, "y", None) is not None:
        px, py = float(obj.x), float(obj.y)
        br = QRectF(px - 6.0, py - 6.0, 12.0, 12.0)
        rect = rect.united(br) if rect.isValid() else br

    return rect


def _get_items_bounding_rect(scene, selected_only=False):
    rect = QRectF()
    if selected_only:
        sel_objs = list(getattr(scene, "selected_objs", []) or [])
        for o in sel_objs:
            br = _collect_object_rect(o)
            if br.isValid():
                rect = rect.united(br) if rect.isValid() else br
        if rect.isValid():
            return rect
        for item in scene.items():
            try:
                if item.isSelected():
                    br = item.sceneBoundingRect()
                    if br.isValid() and not br.isEmpty():
                        rect = rect.united(br) if rect.isValid() else br
            except Exception:
                pass
    else:
        for o in getattr(scene, "objects", []) or []:
            br = _collect_object_rect(o)
            if br.isValid():
                rect = rect.united(br) if rect.isValid() else br
        if rect.isValid():
            return rect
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

    slider = getattr(window, "_rapid_zoom_slider", None)
    if slider is not None:
        try:
            if slider.minimum() <= pct <= slider.maximum():
                slider.setValue(pct)
                return
        except Exception:
            pass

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


def _zoom_and_center_rect(window, view, scene, rect, pad=24.0):
    vp = view.viewport()
    vp_w = max(50, vp.width() - 24)
    vp_h = max(50, vp.height() - 24)
    padded = rect.adjusted(-pad, -pad, pad, pad)
    scale = min(vp_w / max(1.0, padded.width()), vp_h / max(1.0, padded.height()))
    _apply_zoom_percentage(window, view, scene, min(400.0, scale * 100.0))
    center_pt = padded.center()
    view.centerOn(center_pt)
    try:
        QTimer.singleShot(0, lambda: view.centerOn(center_pt))
    except Exception:
        pass


def apply_rapid_zoom(window, mode):
    view, scene = _get_view_and_scene()
    if view is None or scene is None:
        return

    if isinstance(mode, int):
        _apply_zoom_percentage(window, view, scene, mode)
        return

    if mode == "full_page":
        rect = _get_page_rect(scene, view)
        _zoom_and_center_rect(window, view, scene, rect, pad=0.0)
    elif mode == "page_width":
        vp = view.viewport()
        vp_w = max(50, vp.width() - 24)
        vp_h = max(50, vp.height() - 24)
        rect = _get_page_rect(scene, view)
        scale = vp_w / max(1.0, rect.width())
        _apply_zoom_percentage(window, view, scene, scale * 100.0)
        view.centerOn(rect.center().x(), rect.top() + (vp_h / (2.0 * max(0.1, scale))))
    elif mode == "fit_selected":
        rect = _get_items_bounding_rect(scene, selected_only=True)
        if not rect.isValid():
            if hasattr(window, "showStatus"):
                window.showStatus("No objects selected for Fit selected")
            return
        _zoom_and_center_rect(window, view, scene, rect, pad=24.0)
    elif mode == "fit_all":
        rect = _get_items_bounding_rect(scene, selected_only=False)
        if not rect.isValid():
            rect = _get_page_rect(scene, view)
            _zoom_and_center_rect(window, view, scene, rect, pad=0.0)
        else:
            _zoom_and_center_rect(window, view, scene, rect, pad=24.0)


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
    combo.setCurrentIndex(6)

    sliders = sb.findChildren(QSlider)
    zoom_slider = sliders[0] if sliders else None
    window._rapid_zoom_slider = zoom_slider

    # Locate the QBoxLayout that holds zoom_slider / Page label and insert combo right before Page label
    placed = False
    page_label = None
    pct_label = None
    for lbl in sb.findChildren(QLabel):
        t = lbl.text().strip()
        if t.startswith('Page'):
            page_label = lbl
        elif t.endswith('%') and t[:-1].isdigit():
            pct_label = lbl
    try:
        from PyQt6.QtWidgets import QBoxLayout
    except ImportError:
        from PyQt5.QtWidgets import QBoxLayout
    for lay in sb.findChildren(QBoxLayout):
        if page_label is not None and lay.indexOf(page_label) >= 0:
            lay.insertWidget(lay.indexOf(page_label), combo)
            placed = True
            break
        if pct_label is not None and lay.indexOf(pct_label) >= 0:
            lay.insertWidget(lay.indexOf(pct_label) + 1, combo)
            placed = True
            break
        if zoom_slider is not None and lay.indexOf(zoom_slider) >= 0:
            lay.insertWidget(lay.indexOf(zoom_slider) + 1, combo)
            placed = True
            break
    if not placed and sb.layout() is not None:
        lay = sb.layout()
        for i in range(lay.count()):
            w = lay.itemAt(i).widget() if lay.itemAt(i) else None
            if w is page_label and page_label is not None:
                lay.insertWidget(i, combo)
                placed = True
                break
    if not placed:
        sb.addPermanentWidget(combo)
    def _on_combo_activated(index):
        mode = combo.itemData(index)
        apply_rapid_zoom(window, mode)

    combo.activated.connect(_on_combo_activated)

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
