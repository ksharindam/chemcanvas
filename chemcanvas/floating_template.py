# -*- coding: utf-8 -*-
# standard 2D chemistry floating ghost preview, drag-and-drop, keyboard rotate/flip, and smart condensation
from math import atan2, cos, sin, radians
from PyQt6.QtCore import Qt, QMimeData, QPoint, QRectF, QObject, QEvent
from PyQt6.QtGui import QDrag, QPainterPath
from PyQt6.QtWidgets import QToolButton, QApplication

from app_data import App, Settings
from atom import Atom
from tool_helpers import move_objs, draw_recursively

MIME_TYPE = "application/x-chemcanvas-template"


def get_active_floater():
    tool = App.tool
    if not tool:
        return None
    if hasattr(tool, "floater"):
        return tool.floater
    sub = getattr(tool, "subtool", None)
    if sub and hasattr(sub, "floater"):
        return sub.floater
    return None


def _is_text_input_focused():
    from PyQt6.QtWidgets import QLineEdit, QTextEdit, QPlainTextEdit, QComboBox
    fw = QApplication.focusWidget()
    if isinstance(fw, (QLineEdit, QTextEdit, QPlainTextEdit, QComboBox)):
        return True
    tool = getattr(App, "tool", None)
    sub = getattr(tool, "subtool", None) if tool else None
    if getattr(sub, "editing_atom", None) is not None:
        return True
    return False


def _transform_selected_objects(ev):
    canvas = getattr(App, "canvas", None)
    if not canvas or not getattr(canvas, "selected_objs", None):
        return False
    mods = ev.modifiers()
    if mods & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier):
        return False
    key = ev.key()
    if key not in (Qt.Key.Key_R, Qt.Key.Key_L, Qt.Key.Key_H, Qt.Key.Key_V):
        return False

    from atom import Atom
    from bond import Bond
    from molecule import Molecule
    from tool_helpers import draw_objs_recursively, get_objs_with_all_children

    selected = list(canvas.selected_objs)
    atoms = set()
    mols = set()
    other_toplevel = set()
    for o in selected:
        if isinstance(o, Atom):
            atoms.add(o)
            if getattr(o, "molecule", None):
                mols.add(o.molecule)
        elif isinstance(o, Bond):
            atoms.add(o.atom1)
            atoms.add(o.atom2)
            if getattr(o, "molecule", None):
                mols.add(o.molecule)
        elif isinstance(o, Molecule):
            atoms.update(o.atoms)
            mols.add(o)
        elif getattr(o, "is_toplevel", False):
            other_toplevel.add(o)

    if not atoms and not other_toplevel:
        return False

    # Expand to whole molecules if any atom/bond of a molecule is selected
    for m in mols:
        atoms.update(m.atoms)

    xs = [a.x for a in atoms]
    ys = [a.y for a in atoms]
    if not xs or not ys:
        return False
    cx = (min(xs) + max(xs)) / 2.0
    cy = (min(ys) + max(ys)) / 2.0

    step = 90.0 if (mods & Qt.KeyboardModifier.ShiftModifier) else 30.0
    angle_deg = 0.0
    flip_h = False
    flip_v = False
    label = "Transform Selection"
    if key == Qt.Key.Key_R:
        angle_deg = step
        label = f"Rotate Selection +{int(step)}°"
    elif key == Qt.Key.Key_L:
        angle_deg = -step
        label = f"Rotate Selection -{int(step)}°"
    elif key == Qt.Key.Key_H:
        flip_h = True
        label = "Flip Selection Horizontally"
    elif key == Qt.Key.Key_V:
        flip_v = True
        label = "Flip Selection Vertically"

    rad = radians(angle_deg)
    c, s = cos(rad), sin(rad)
    for a in atoms:
        dx = a.x - cx
        dy = a.y - cy
        if flip_h:
            dx = -dx
        if flip_v:
            dy = -dy
        a.x = cx + dx * c - dy * s
        a.y = cy + dx * s + dy * c

    for m in mols:
        for o in get_objs_with_all_children([m]):
            if isinstance(o, Atom):
                o.hydrogen_pos = None
            elif isinstance(o, Bond) and getattr(o, "auto_second_line_side", False):
                o.second_line_side = None
        draw_recursively(m)

    if other_toplevel:
        draw_objs_recursively(other_toplevel)
    canvas.save_state_to_undo_stack(label)
    if getattr(App, "window", None):
        App.window.showStatus(label)
    return True


class _FloatingKeyFilter(QObject):
    """ Global event filter so R/L/H/V work on floating templates and selected models (except in text/search inputs) """
    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.Type.KeyPress:
            if _is_text_input_focused():
                return False
            floater = get_active_floater()
            if floater and floater.is_active():
                if floater.handle_key_event(ev):
                    return True
            if _transform_selected_objects(ev):
                return True
        return False


_KEY_FILTER = None


def ensure_key_filter_installed():
    global _KEY_FILTER
    app = QApplication.instance()
    if app and _KEY_FILTER is None:
        _KEY_FILTER = _FloatingKeyFilter(app)
        app.installEventFilter(_KEY_FILTER)


class DraggableTemplateButton(QToolButton):
    """ Right-panel template button supporting both click-to-float and drag-and-drop """
    def __init__(self, parent=None):
        super().__init__(parent)
        self._drag_start_pos = None
        ensure_key_filter_installed()

    def setPixmap(self, pm):
        from PyQt6.QtGui import QIcon
        self._cached_pm = pm
        self.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        self.setIcon(QIcon(pm))
        self.setIconSize(pm.size())
        if self.defaultAction():
            self.defaultAction().setIcon(QIcon(pm))

    def setDefaultAction(self, act):
        super().setDefaultAction(act)
        self.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        if getattr(self, "_cached_pm", None) is not None:
            from PyQt6.QtGui import QIcon
            act.setIcon(QIcon(self._cached_pm))
            self.setIcon(QIcon(self._cached_pm))
            self.setIconSize(self._cached_pm.size())

    def mousePressEvent(self, ev):
        if ev.button() == Qt.MouseButton.LeftButton:
            self._drag_start_pos = ev.position().toPoint()
        super().mousePressEvent(ev)

    def mouseMoveEvent(self, ev):
        if not (ev.buttons() & Qt.MouseButton.LeftButton) or self._drag_start_pos is None:
            return super().mouseMoveEvent(ev)
        if (ev.position().toPoint() - self._drag_start_pos).manhattanLength() < 8:
            return super().mouseMoveEvent(ev)
        act = self.defaultAction()
        if not act:
            return super().mouseMoveEvent(ev)
        # Trigger action to select this template (whether built-in or searched/recent)
        act.trigger()
        from tools import toolsettings
        try:
            t_val = toolsettings["structure"]
        except Exception:
            t_val = getattr(act, "value", None)
        if not t_val:
            return super().mouseMoveEvent(ev)
        mime = QMimeData()
        mime.setData(MIME_TYPE, str(t_val).encode("utf-8"))
        drag = QDrag(self)
        drag.setMimeData(mime)
        pm = act.icon().pixmap(32, 32)
        if not pm.isNull():
            drag.setPixmap(pm)
            drag.setHotSpot(QPoint(pm.width() // 2, pm.height() // 2))
        drag.exec(Qt.DropAction.CopyAction)


def _classify_reactive_atom(atom):
    """ Identify terminal -OH, acyl -OH (from -COOH), or -NH2 group on an atom """
    if not isinstance(atom, Atom) or atom.is_group:
        return None
    heavy_nbs = [n for n in atom.neighbors if n.symbol != "H"]
    if len(heavy_nbs) != 1:
        return None
    anchor = heavy_nbs[0]
    connecting_bonds = [b for b in atom.bonds if b.atom_connected_to(atom) == anchor]
    if not connecting_bonds or getattr(connecting_bonds[0], "order", 1) != 1:
        return None
    if atom.symbol == "O":
        is_acyl = any(
            b.atom_connected_to(anchor).symbol == "O" and getattr(b, "order", 1) == 2
            for b in anchor.bonds if b.atom_connected_to(anchor) != atom
        )
        return ("COOH_OH" if is_acyl else "OH", atom, anchor)
    if atom.symbol == "N":
        return ("NH2", atom, anchor)
    return None


def _find_template_reactive_sites(mol):
    sites = []
    for a in mol.atoms:
        info = _classify_reactive_atom(a)
        if info:
            sites.append(info)
    return sites


def _are_compatible_groups(kind_canvas, kind_tmpl):
    pair = {kind_canvas, kind_tmpl}
    if pair == {"OH", "COOH_OH"}:
        return "esterify (-H2O)"
    if pair == {"NH2", "COOH_OH"}:
        return "condense amide (-H2O)"
    if pair == {"OH", "OH"}:
        return "condense ether/glycosidic (-H2O)"
    return None


def _apply_user_transform(mol, angle_deg, flip_h, flip_v, pivot=None):
    if not mol.atoms:
        return
    if pivot is None:
        xs = [a.x for a in mol.atoms]
        ys = [a.y for a in mol.atoms]
        cx = (min(xs) + max(xs)) / 2.0
        cy = (min(ys) + max(ys)) / 2.0
    else:
        cx, cy = pivot
    rad = radians(angle_deg)
    c, s = cos(rad), sin(rad)
    for a in mol.atoms:
        dx = a.x - cx
        dy = a.y - cy
        if flip_h:
            dx = -dx
        if flip_v:
            dy = -dy
        a.x = cx + dx * c - dy * s
        a.y = cy + dx * s + dy * c


class FloatingTemplateController:
    """ Manages ghost preview, keyboard rotate/flip, smart snapping, condensation, and placement """
    def __init__(self):
        ensure_key_filter_installed()
        self.ghost_item = None
        self.snap_ring_item = None
        self.snap_plan = None
        self.last_pos = None
        self.angle_deg = 0.0
        self.flip_h = False
        self.flip_v = False
        self._last_template_name = None

    def is_active(self):
        return self.ghost_item is not None and self.last_pos is not None

    def reset_transform(self):
        self.angle_deg = 0.0
        self.flip_h = False
        self.flip_v = False

    def clear(self):
        if self.ghost_item and self.ghost_item.scene():
            self.ghost_item.scene().removeItem(self.ghost_item)
        self.ghost_item = None
        if self.snap_ring_item and self.snap_ring_item.scene():
            self.snap_ring_item.scene().removeItem(self.snap_ring_item)
        self.snap_ring_item = None
        self.snap_plan = None

    def handle_key_event(self, ev):
        if not self.is_active():
            return False
        key = ev.key()
        mods = ev.modifiers()
        if mods & Qt.KeyboardModifier.ControlModifier:
            return False
        step = 90.0 if (mods & Qt.KeyboardModifier.ShiftModifier) else 30.0
        changed = False
        if key in (Qt.Key.Key_R, Qt.Key.Key_Right):
            self.angle_deg = (self.angle_deg + step) % 360.0
            changed = True
        elif key in (Qt.Key.Key_L, Qt.Key.Key_Left):
            self.angle_deg = (self.angle_deg - step) % 360.0
            changed = True
        elif key == Qt.Key.Key_H:
            self.flip_h = not self.flip_h
            changed = True
        elif key == Qt.Key.Key_V:
            self.flip_v = not self.flip_v
            changed = True
        elif key == Qt.Key.Key_0:
            self.reset_transform()
            changed = True
        if changed and self.last_pos is not None:
            self.update_preview(self.last_pos[0], self.last_pos[1])
            return True
        return False

    def _build_preview_molecule(self, template, x, y):
        canvas = App.canvas
        snap_r = Settings.bond_length * 1.15
        nearby_atoms = [
            o for o in canvas.objectsInRect([x - snap_r, y - snap_r, x + snap_r, y + snap_r])
            if isinstance(o, Atom)
        ]
        nearby_atoms.sort(key=lambda a: (a.x - x) ** 2 + (a.y - y) ** 2)

        # 1. Check chemical condensation snap (-OH + HOOC-, -NH2 + HOOC-, -OH + -OH)
        tmpl_sites = _find_template_reactive_sites(template)
        if nearby_atoms and tmpl_sites:
            prio = {"COOH_OH": 0, "NH2": 1, "OH": 2}
            tmpl_sites.sort(key=lambda s: prio.get(s[0], 9))
            for c_atom in nearby_atoms:
                c_info = _classify_reactive_atom(c_atom)
                if not c_info:
                    continue
                c_kind, c_leave, c_anchor = c_info
                for t_kind, t_leave, t_anchor in tmpl_sites:
                    rxn_label = _are_compatible_groups(c_kind, t_kind)
                    if not rxn_label:
                        continue
                    if c_kind == "COOH_OH" and t_kind in ("OH", "NH2"):
                        keep_canvas_leave = False
                    else:
                        keep_canvas_leave = True

                    t_leave_idx = template.atoms.index(t_leave)
                    t_anchor_idx = template.atoms.index(t_anchor)
                    t_copy = template.deepcopy()
                    t_leave_cp = t_copy.atoms[t_leave_idx]
                    t_anchor_cp = t_copy.atoms[t_anchor_idx]

                    if self.flip_h or self.flip_v:
                        _apply_user_transform(t_copy, 0.0, self.flip_h, self.flip_v, pivot=(t_leave_cp.x, t_leave_cp.y))

                    src_ang = atan2(t_anchor_cp.y - t_leave_cp.y, t_anchor_cp.x - t_leave_cp.x)
                    dst_ang = atan2(c_leave.y - c_anchor.y, c_leave.x - c_anchor.x)
                    rot = (dst_ang - src_ang) + radians(self.angle_deg)
                    cx0, cy0 = t_leave_cp.x, t_leave_cp.y
                    for a in t_copy.atoms:
                        dx, dy = a.x - cx0, a.y - cy0
                        a.x = cx0 + dx * cos(rot) - dy * sin(rot)
                        a.y = cy0 + dx * sin(rot) + dy * cos(rot)

                    if keep_canvas_leave:
                        bl = Settings.bond_length
                        bond_ang = dst_ang + radians(self.angle_deg)
                        tx = c_leave.x + bl * cos(bond_ang)
                        ty = c_leave.y + bl * sin(bond_ang)
                        move_objs([t_copy], tx - t_anchor_cp.x, ty - t_anchor_cp.y)
                    else:
                        move_objs([t_copy], c_leave.x - t_leave_cp.x, c_leave.y - t_leave_cp.y)

                    plan = {
                        "mode": "condense",
                        "label": rxn_label,
                        "c_leave": c_leave,
                        "c_anchor": c_anchor,
                        "t_leave_idx": t_leave_idx,
                        "t_anchor_idx": t_anchor_idx,
                        "keep_canvas_leave": keep_canvas_leave,
                        "mol": t_copy,
                        "snap_pos": (c_leave.x, c_leave.y),
                    }
                    return t_copy, plan

        # 2. Check standard template_atom snap onto nearby canvas atom
        if nearby_atoms and getattr(template, "template_atom", None):
            c_atom = nearby_atoms[0]
            if c_atom.free_valency >= template.template_atom.occupied_valency:
                x1, y1 = c_atom.x, c_atom.y
                if len(c_atom.neighbors) == 1:
                    x2, y2 = c_atom.neighbors[0].pos
                else:
                    x2, y2 = c_atom.molecule.find_place(c_atom, Settings.bond_length)
                    x2, y2 = (2 * x1 - x2), (2 * y1 - y2)
                t_copy = App.template_manager.get_transformed_template(template, [x1, y1, x2, y2], "Atom")
                if self.angle_deg or self.flip_h or self.flip_v:
                    _apply_user_transform(t_copy, self.angle_deg, self.flip_h, self.flip_v, pivot=(x1, y1))
                plan = {"mode": "merge_atom", "c_atom": c_atom, "mol": t_copy, "snap_pos": (x1, y1)}
                return t_copy, plan
            else:
                x1, y1 = c_atom.molecule.find_place(c_atom, Settings.bond_length)
                x2, y2 = c_atom.pos
                t_copy = App.template_manager.get_transformed_template(template, [x1, y1, x2, y2], "Atom")
                if self.angle_deg or self.flip_h or self.flip_v:
                    _apply_user_transform(t_copy, self.angle_deg, self.flip_h, self.flip_v, pivot=(x1, y1))
                plan = {"mode": "bond_atom", "c_atom": c_atom, "mol": t_copy, "snap_pos": (c_atom.x, c_atom.y)}
                return t_copy, plan

        # 3. Free floating centered at cursor
        t_copy = App.template_manager.get_transformed_template(template, [x, y], "center")
        if self.angle_deg or self.flip_h or self.flip_v:
            _apply_user_transform(t_copy, self.angle_deg, self.flip_h, self.flip_v, pivot=(x, y))
        return t_copy, {"mode": "free", "mol": t_copy, "snap_pos": None}

    def update_preview(self, x, y):
        canvas = App.canvas
        if not canvas:
            return
        from tools import toolsettings
        try:
            t_name = toolsettings["structure"]
        except Exception:
            t_name = getattr(toolsettings, "structure", None)
        if not t_name or t_name not in App.template_manager.templates:
            self.clear()
            return
        if t_name != self._last_template_name:
            self.reset_transform()
            self._last_template_name = t_name
        self.last_pos = (x, y)
        template = App.template_manager.templates[t_name]
        t_copy, plan = self._build_preview_molecule(template, x, y)
        self.clear()
        self.snap_plan = plan

        t_leave_cp = t_copy.atoms[plan["t_leave_idx"]] if plan["mode"] == "condense" else None
        path = QPainterPath()
        for b in t_copy.bonds:
            if t_leave_cp is not None and (b.atom1 is t_leave_cp or b.atom2 is t_leave_cp):
                continue
            path.moveTo(b.atom1.x, b.atom1.y)
            path.lineTo(b.atom2.x, b.atom2.y)
        for a in t_copy.atoms:
            if t_leave_cp is not None and a is t_leave_cp:
                continue
            if a.symbol != "C" or len(a.neighbors) <= 1:
                path.addEllipse(QRectF(a.x - 2.5, a.y - 2.5, 5.0, 5.0))

        is_snapped = plan["mode"] != "free"
        color = (16, 155, 72, 210) if is_snapped else (30, 110, 220, 180)
        style = Qt.PenStyle.SolidLine if is_snapped else Qt.PenStyle.DashLine
        self.ghost_item = canvas.addPath(path, color=color, width=1.8, style=style)
        self.ghost_item.setZValue(9999)

        xf_info = []
        if self.angle_deg:
            xf_info.append(f"{int(self.angle_deg)}°")
        if self.flip_h:
            xf_info.append("Flip-H")
        if self.flip_v:
            xf_info.append("Flip-V")
        xf_tag = f" [{{' '.join(xf_info)}}]" if xf_info else ""

        if plan["snap_pos"]:
            sx, sy = plan["snap_pos"]
            ring_path = QPainterPath()
            ring_path.addEllipse(QRectF(sx - 8, sy - 8, 16, 16))
            self.snap_ring_item = canvas.addPath(ring_path, color=(16, 175, 80, 230), width=2.2, style=Qt.PenStyle.SolidLine)
            self.snap_ring_item.setZValue(10000)
            if App.window:
                if plan["mode"] == "condense":
                    App.window.showStatus(f"Snap ready{xf_tag}: Click/drop to {plan['label']} | Keys: R/L rotate, H/V flip")
                else:
                    App.window.showStatus(f"Snap ready{xf_tag}: Click/drop to attach | Keys: R/L rotate, H/V flip")
        elif App.window:
            App.window.showStatus(f"Floating{xf_tag}: Click/drop to place, approach -OH/-NH2 to attach | Keys: R/L rotate, H/V flip")

    def commit_at(self, x, y):
        self.update_preview(x, y)
        plan = self.snap_plan
        self.clear()
        self.last_pos = None
        if not plan:
            return False
        canvas = App.canvas
        mode = plan["mode"]
        t = plan["mol"]

        if mode == "condense":
            c_leave = plan["c_leave"]
            c_anchor = plan["c_anchor"]
            target_mol = c_leave.molecule
            t_leave = t.atoms[plan["t_leave_idx"]]
            t_anchor = t.atoms[plan["t_anchor_idx"]]

            if plan["keep_canvas_leave"]:
                for b in list(t_leave.bonds):
                    b.disconnect_atoms()
                    t.remove_bond(b)
                t.remove_atom(t_leave)
                target_mol.eat_molecule(t)
                new_b = target_mol.new_bond()
                new_b.connect_atoms(c_leave, t_anchor)
                c_leave.auto_hydrogens = True
                c_leave.update_occupied_valency()
                c_leave._update_hydrogens()
            else:
                for b in list(c_leave.bonds):
                    b.disconnect_atoms()
                    b.delete_from_canvas()
                    target_mol.remove_bond(b)
                c_leave.delete_from_canvas()
                target_mol.remove_atom(c_leave)
                target_mol.eat_molecule(t)
                new_b = target_mol.new_bond()
                new_b.connect_atoms(c_anchor, t_leave)
                t_leave.auto_hydrogens = True
                t_leave.update_occupied_valency()
                t_leave._update_hydrogens()

            target_mol.handle_overlap()
            draw_recursively(target_mol)
            canvas.save_state_to_undo_stack(f"Condense fragment ({plan['label']})")
            if App.window:
                App.window.showStatus(f"Condensed fragment: {plan['label']}")
            return True

        if mode == "merge_atom":
            c_atom = plan["c_atom"]
            c_atom.eat_atom(t.template_atom)
            c_atom.molecule.handle_overlap()
            draw_recursively(c_atom.molecule)
            canvas.save_state_to_undo_stack("Attach template")
            return True

        if mode == "bond_atom":
            c_atom = plan["c_atom"]
            t_atom = t.template_atom
            c_atom.molecule.eat_molecule(t)
            bond = c_atom.molecule.new_bond()
            bond.connect_atoms(c_atom, t_atom)
            c_atom.molecule.handle_overlap()
            draw_recursively(c_atom.molecule)
            canvas.save_state_to_undo_stack("Attach template")
            return True

        canvas.addObject(t)
        draw_recursively(t)
        t.template_atom = None
        t.template_bond = None
        canvas.save_state_to_undo_stack("Add template")
        return True



# --- Peptide / Ester Condensation Helper v2 for FloatingTemplate ---
def _ft_is_carbonyl_c(atom):
    if getattr(atom, "symbol", "") != "C":
        return False
    for b in getattr(atom, "bonds", []):
        other = b.atom2 if b.atom1 is atom else b.atom1
        if getattr(other, "symbol", "") == "O" and getattr(b, "order", 1) == 2:
            return True
    return False

def _ft_carboxyl_carbonyl(oh_atom):
    if getattr(oh_atom, "symbol", "") != "O":
        return None
    heavy = []
    for b in getattr(oh_atom, "bonds", []):
        other = b.atom2 if b.atom1 is oh_atom else b.atom1
        if getattr(other, "symbol", "") != "H":
            heavy.append((other, b))
    if len(heavy) != 1:
        return None
    c_atom, c_bond = heavy[0]
    if getattr(c_bond, "order", 1) == 1 and _ft_is_carbonyl_c(c_atom):
        return c_atom
    return None

def _ft_is_amine_or_alcohol(atom):
    sym = getattr(atom, "symbol", "")
    if sym not in ("N", "O"):
        return False
    heavy = []
    for b in getattr(atom, "bonds", []):
        other = b.atom2 if b.atom1 is atom else b.atom1
        if getattr(other, "symbol", "") != "H":
            heavy.append((other, b))
    if sym == "N" and len(heavy) in (1, 2):
        return all(getattr(b, "order", 1) == 1 for _, b in heavy)
    if sym == "O" and len(heavy) == 1:
        return getattr(heavy[0][1], "order", 1) == 1
    return False

def _ft_clear_items(obj, canvas):
    if canvas is None:
        return
    for attr in ("item", "items", "graphics_items", "label_item", "h_item", "charge_item"):
        val = getattr(obj, attr, None)
        if val is None:
            continue
        if isinstance(val, (list, tuple, set)):
            for it in list(val):
                try:
                    canvas.removeItem(it)
                except Exception:
                    pass
            try:
                val.clear()
            except Exception:
                pass
        else:
            try:
                canvas.removeItem(val)
            except Exception:
                pass
            try:
                setattr(obj, attr, None)
            except Exception:
                pass

def _ft_extract_floater_mol(floater):
    # Search common attribute names and __dict__ for the Molecule being floated
    for attr in ("mol", "molecule", "template_mol", "template", "obj", "data"):
        val = getattr(floater, attr, None)
        if val is not None and hasattr(val, "atoms"):
            return val
    for val in getattr(floater, "__dict__", {}).values():
        if hasattr(val, "atoms") and hasattr(val, "bonds"):
            return val
        if isinstance(val, (list, tuple)):
            for item in val:
                if hasattr(item, "atoms") and hasattr(item, "bonds"):
                    return item
    return None

def _ft_try_peptide_condense(floater):
    import math
    from app_data import App, Settings
    from tool_helpers import draw_recursively
    try:
        from bond import Bond
    except Exception:
        Bond = None

    canvas = getattr(App, "canvas", None)
    if canvas is None:
        return False

    f_mol = _ft_extract_floater_mol(floater)
    f_atoms = list(getattr(f_mol, "atoms", [])) if f_mol is not None else list(getattr(floater, "atoms", []))
    f_bonds = list(getattr(f_mol, "bonds", [])) if f_mol is not None else list(getattr(floater, "bonds", []))
    if not f_atoms:
        return False
    f_set = set(f_atoms)

    c_atoms = []
    for obj in getattr(canvas, "objects", []):
        if obj is f_mol:
            continue
        for a in getattr(obj, "atoms", []):
            if a not in f_set:
                c_atoms.append(a)
    if not c_atoms:
        return False

    thresh = getattr(Settings, "bond_length", 30) * 0.75
    best = None
    best_d = thresh
    for fa in f_atoms:
        for ca in c_atoms:
            d = math.hypot(fa.x - ca.x, fa.y - ca.y)
            if d < best_d:
                c_from_ca = _ft_carboxyl_carbonyl(ca)
                c_from_fa = _ft_carboxyl_carbonyl(fa)
                if c_from_ca is not None and _ft_is_amine_or_alcohol(fa):
                    best_d = d
                    best = (ca, c_from_ca, fa, False)
                elif c_from_fa is not None and _ft_is_amine_or_alcohol(ca):
                    best_d = d
                    best = (fa, c_from_fa, ca, True)

    if best is None:
        return False

    oh_atom, c_atom, nuc_atom, oh_in_floater = best
    target_mol = c_atom.molecule if not oh_in_floater else nuc_atom.molecule
    if target_mol is None:
        return False

    dx = oh_atom.x - nuc_atom.x
    dy = oh_atom.y - nuc_atom.y
    for fa in f_atoms:
        fa.x += dx
        fa.y += dy

    for cancel_name in ("clear", "clear_preview", "remove_preview", "_clear_preview", "hide"):
        fn = getattr(floater, cancel_name, None)
        if callable(fn):
            try:
                fn()
            except Exception:
                pass
    for fa in f_atoms:
        _ft_clear_items(fa, canvas)
    for fb in f_bonds:
        _ft_clear_items(fb, canvas)

    oh_mol = oh_atom.molecule
    for b in list(getattr(oh_atom, "bonds", [])):
        nbr = b.atom2 if b.atom1 is oh_atom else b.atom1
        _ft_clear_items(b, canvas)
        if b in getattr(c_atom, "bonds", []):
            c_atom.bonds.remove(b)
        if oh_mol is not None and b in getattr(oh_mol, "bonds", []):
            oh_mol.bonds.remove(b)
        if b in f_bonds:
            f_bonds.remove(b)
        if getattr(nbr, "symbol", "") == "H":
            _ft_clear_items(nbr, canvas)
            if oh_mol is not None and nbr in getattr(oh_mol, "atoms", []):
                oh_mol.atoms.remove(nbr)
            if nbr in f_atoms:
                f_atoms.remove(nbr)
            nbr.molecule = None

    _ft_clear_items(oh_atom, canvas)
    if oh_mol is not None and oh_atom in getattr(oh_mol, "atoms", []):
        oh_mol.atoms.remove(oh_atom)
    if oh_atom in f_atoms:
        f_atoms.remove(oh_atom)
    oh_atom.molecule = None

    for fa in f_atoms:
        fa.molecule = target_mol
        if fa not in target_mol.atoms:
            target_mol.atoms.append(fa)
    for fb in f_bonds:
        fb.molecule = target_mol
        if fb not in target_mol.bonds:
            target_mol.bonds.append(fb)

    if hasattr(target_mol, "add_bond"):
        target_mol.add_bond(c_atom, nuc_atom, order=1)
    elif Bond is not None:
        nb = Bond(c_atom, nuc_atom)
        nb.molecule = target_mol
        target_mol.bonds.append(nb)
        c_atom.bonds.append(nb)
        nuc_atom.bonds.append(nb)

    if hasattr(target_mol, "_cache"):
        target_mol._cache.clear()
    if hasattr(canvas, "deselect_all"):
        canvas.deselect_all()
    draw_recursively(target_mol)
    if hasattr(canvas, "save_state_to_undo_stack"):
        try:
            canvas.save_state_to_undo_stack()
        except Exception:
            pass
    return True
# --- End FloatingTemplate Condensation Helper v2 ---

try:
    ensure_key_filter_installed()
except Exception:
    pass
