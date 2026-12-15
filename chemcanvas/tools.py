# -*- coding: utf-8 -*-
# This file is a part of ChemCanvas Program which is GNU GPLv3 licensed
# Copyright (C) 2022-2026 Arindam Chaudhuri <arindamsoft94@gmail.com>
from functools import reduce
import operator
from math import sin, cos, asin, atan2
from math import pi as PI

from app_data import App, Settings
from drawing_parents import Color, Align, PenStyle
from tool_helpers import *
from molecule import Molecule
from atom import Atom
from bond import Bond
from delocalization import Delocalization
from text import Text, Plus
from arrow import Arrow
from bracket import Bracket
from shapes import Shape, Line, Rectangle, Ellipse, Orbital
import geometry as geo
from common import bbox_of_bboxes, flatten
from fileformat_smiles import Smiles
from coords_generator import CoordsGenerator


class Tool:
    def __init__(self):
        pass

    @property
    def class_name(self):
        return self.__class__.__name__

    def on_mouse_press(self, x, y):
        pass

    def on_mouse_release(self, x, y):
        pass
    def on_mouse_move(self, x, y):
        pass

    def on_mouse_double_click(self, x, y):
        pass

    def on_key_press(self, key, text):
        """ key is a string """
        pass

    def on_right_click(self, x,y):
        menu = self.get_default_context_menu()
        if menu:
            App.canvas.showMenu(menu, (x,y))

    def get_default_context_menu(self):
        focused = App.canvas.focused_obj
        menu = create_object_property_menu(focused)
        if isinstance(focused, (Atom,Bond)):
            if not menu:
                menu = App.canvas.createMenu()
            if isinstance(focused, Atom) and focused.is_group:
                action = menu.addAction("Expand Group")
                action.data = {"object":focused, "callback":expand_functional_group}
            else:
                template_menu = menu.addMenu("Template")
                for title in (f"Set as Template-{focused.class_name}", "Save Molecule as Template"):
                    action = template_menu.addAction(title)
                    action.data = {"object":focused, "title": title,
                                    "callback":on_template_menu_click}
        if menu:
            menu.triggered.connect(on_object_context_menu_click)
        return menu

    def on_property_change(self, key, value):
        """ this is called when a tool settings is changed in settingsbar """
        pass

    def clear(self):
        """ clear graphics temporarily created by itself"""
        # clear temp graphics and the variables initially required in on_mouse_press(),
        # on_mouse_move() (without dragging) and on_key_press().
        # This is required in cases like, (1) not finished text editing and then doing undo.
        # (2) doing undo while scale tool bounding box is there.
        pass

    def show_status(self, msg):
        App.window.showStatus(msg)

    def clear_status(self):
        App.window.clearStatus()


def on_object_context_menu_click(action):
    action.data["callback"](action.data)

# Menu Template Format -> ("Action1", SubMenu1, ...)
# Menu = a tuple of actions and submenus.
# Action = a string of "Action Name"
# SubMenu = another menu, i.e a tuple of actions and more submenus

def create_object_property_menu(obj):
    if obj and isinstance(obj, (Atom,Bond,Shape,Orbital)):
        menu_template = obj.menu_template
        if not menu_template:
            return
        menu = App.canvas.createMenu()
        for submenu_template in menu_template:
            submenu = create_object_property_submenu(obj, menu, submenu_template)
        return menu

def create_object_property_submenu(obj, menu, submenu_template):
    """ Creates object property submenu from template """
    submenu_title, action_titles = submenu_template
    submenu = menu.addMenu(submenu_title)
    curr_val = obj.get_property(submenu_title)
    for title in action_titles:
        action = submenu.addAction(title)
        action.data = {"object":obj, "key":submenu_title, "value":title,
                        "callback": set_object_property}
        if title==curr_val:
            action.setCheckable(True)
            action.setChecked(True)
    return submenu


def set_object_property(data):
    obj = data["object"]
    obj.set_property(data["key"], data["value"])
    # redraw required objects
    obj.draw()
    if isinstance(obj, Atom):
        [bond.draw() for bond in obj.bonds]
    App.canvas.save_state_to_undo_stack("Object Property Change")


def on_template_menu_click(data):
    obj = data["object"]
    title = data["title"]
    if title == "Save Molecule as Template":
        App.template_manager.save_template(obj.molecule)
    elif title == "Set as Template-Atom":
        obj.molecule.template_atom = obj
    elif title == "Set as Template-Bond":
        obj.molecule.template_bond = obj



def expand_functional_group(data):
    group_atom = data["object"]
    mol = group_atom.molecule
    if group_atom.symbol not in group_smiles_dict:
        return
    smiles = group_smiles_dict[group_atom.symbol]
    reader = Smiles()
    new_mol = reader.get_molecule(smiles)
    if not new_mol:
        return
    group_atom.copy_from(new_mol.atoms[0], keep=["molecule", "x","y"])
    group_atom.eat_atom(new_mol.atoms[0])
    g = CoordsGenerator()
    g.calculate_coords(mol, bond_length=Settings.bond_length)
    draw_recursively(mol)
    App.canvas.save_state_to_undo_stack("Expand Group")




class SelectTool(Tool):
    def __init__(self):
        Tool.__init__(self)
        self._selection_item = None

    def on_mouse_press(self, x, y):
        self.mouse_press_pos = (x, y)
        self._polygon = [(x,y)]

    def on_mouse_release(self, x, y):
        if not App.canvas.dragging:
            self.on_mouse_click(x, y)
            return
        if self._selection_item:
            App.canvas.removeItem(self._selection_item)
            self._selection_item = None

    def on_mouse_click(self, x, y):
        App.canvas.deselectAll()
        if App.canvas.focused_obj:
            App.canvas.selectObject(App.canvas.focused_obj)

    def on_mouse_move(self, x, y):
        if not App.canvas.dragging:
            return
        if self._selection_item:
            App.canvas.removeItem(self._selection_item)
        if toolsettings['selection_mode'] == 'lasso':
            self._polygon.append((x,y))
            self._selection_item = App.canvas.addPolygon(self._polygon, style=PenStyle.dashed)
            objs = App.canvas.objectsInPolygon(self._polygon)
        else: # toolsettings["selection_mode"] == 'rectangular'
            rect = geo.rect_normalize(self.mouse_press_pos + (x,y))
            self._selection_item = App.canvas.addRect(rect, style=PenStyle.dashed)
            objs = App.canvas.objectsInRect(rect)
        # bond is dependent to two atoms, so select bond only if their atoms are selected
        not_selected_bonds = set()
        for obj in objs:
            if type(obj)==Bond and (obj.atom1 not in objs or obj.atom2 not in objs):
                not_selected_bonds.add(obj)
        objs = set(objs) - not_selected_bonds
        App.canvas.deselectAll()
        for obj in objs:
            App.canvas.selectObject(obj)

    def clear(self):
        App.canvas.deselectAll()

# ------------------------- END SELECTION TOOL -------------------------




def _to_subscript(num):
    sub_map = str.maketrans("0123456789", "₀₁₂₃₄₅₆₇₈₉")
    return str(num).translate(sub_map)

def _parse_formula_counts(text):
    import re
    counts = {}
    for el, cnt in re.findall(r"([A-Z][a-z]?)(\d*)", text):
        counts[el] = counts.get(el, 0) + (int(cnt) if cnt else 1)
    return counts

def get_selection_formula_info(selected_objs):
    """ Calculate fragment count, Hill formula, and formula weight for selected objects """
    from app_data import periodic_table
    selected_set = set(selected_objs)
    atoms = set()
    for obj in selected_set:
        if isinstance(obj, Atom):
            atoms.add(obj)
        elif isinstance(obj, Bond):
            atoms.add(obj.atom1)
            atoms.add(obj.atom2)
        elif isinstance(obj, Molecule):
            atoms.update(obj.atoms)

    if not atoms:
        return None

    # Count connected fragments among selected atoms
    visited = set()
    fragments = 0
    for a in atoms:
        if a not in visited:
            fragments += 1
            stack = [a]
            visited.add(a)
            while stack:
                curr = stack.pop()
                for nb in curr.neighbors:
                    if nb in atoms and nb not in visited:
                        visited.add(nb)
                        stack.append(nb)

    elem_counts = {}
    total_mass = 0.0
    total_charge = 0

    def add_element(sym, count=1, isotope=None):
        nonlocal total_mass
        if count <= 0:
            return
        elem_counts[sym] = elem_counts.get(sym, 0) + count
        if isotope:
            total_mass += float(isotope) * count
        elif sym in periodic_table:
            total_mass += periodic_table[sym]["weight"] * count

    for atom in atoms:
        total_charge += getattr(atom, "charge", 0) or 0
        # Open valences from bonds to unselected atoms (for partial structure selection)
        cut_valency = 0
        for b in atom.bonds:
            other = b.atom_connected_to(atom)
            if other not in atoms:
                cut_valency += int(round(b.order)) if hasattr(b, "order") else 1

        if not atom.is_group and atom.symbol in periodic_table:
            add_element(atom.symbol, 1, getattr(atom, "isotope", None))
            h_count = (getattr(atom, "hydrogens", 0) or 0) + cut_valency
            add_element("H", h_count)
        else:
            # Expand functional group abbreviation (e.g. CH3, Ph, Et, COOH, Ts)
            expanded = False
            if atom.symbol in group_smiles_dict:
                try:
                    mol = Smiles().get_molecule(group_smiles_dict[atom.symbol])
                    if mol and mol.atoms:
                        for ga in mol.atoms:
                            add_element(ga.symbol, 1)
                            add_element("H", getattr(ga, "hydrogens", 0) or 0)
                        net_cut_h = cut_valency - 1
                        if net_cut_h != 0:
                            add_element("H", net_cut_h)
                        expanded = True
                except Exception:
                    expanded = False
            if not expanded:
                for sym, cnt in _parse_formula_counts(atom.symbol).items():
                    add_element(sym, cnt)
                add_element("H", (getattr(atom, "hydrogens", 0) or 0) + cut_valency)

    if not elem_counts:
        return None

    # Format according to Hill System (C first, H second if C present, then alphabetical)
    parts = []
    if "C" in elem_counts:
        c_cnt = elem_counts.pop("C")
        parts.append("C" + (_to_subscript(c_cnt) if c_cnt > 1 else ""))
        if "H" in elem_counts:
            h_cnt = elem_counts.pop("H")
            parts.append("H" + (_to_subscript(h_cnt) if h_cnt > 1 else ""))

    for sym in sorted(elem_counts.keys()):
        cnt = elem_counts[sym]
        parts.append(sym + (_to_subscript(cnt) if cnt > 1 else ""))

    formula_str = "".join(parts)
    if total_charge > 0:
        formula_str += "⁺" if total_charge == 1 else f"({total_charge}⁺)"
    elif total_charge < 0:
        formula_str += "⁻" if total_charge == -1 else f"({abs(total_charge)}⁻)"

    return f"Selected fragments : {fragments}   {formula_str}   FW: {total_mass:.5f}"


class MoveTool(SelectTool):
    """ Selection or Move tool. Used to select or move molecules, atoms, bonds etc """
    tips = {
        "on_init": "Drag an object to move it ; Click to select an object ; Press-and-drag to select multiple objects",
        "on_select": "Drag selected objects to move them",
        "on_move": "To move single atom or bond, click to select and then drag",
    }

    def __init__(self):
        SelectTool.__init__(self)
        self.reset()
        self.show_status(self.tips["on_init"])

    def reset(self):
        self.drag_to_select = False
        self.objs_moved = False
        # self.objs_to_move = set()
        # self.objs_to_redraw = set() # Bonds need to redraw

    def on_mouse_press(self, x, y):
        self.reset()
        # if we have pressed on blank area, we are going to draw selection rect, and select objs
        if not App.canvas.focused_obj:
            SelectTool.on_mouse_press(self, x,y)
            self.drag_to_select = True
            return
        self._prev_pos = [x,y]

        to_move = []
        to_redraw = set()
        self.redraw_on_finish = set()
        # if we drag a selected obj, all selected objs are moved
        if App.canvas.focused_obj in App.canvas.selected_objs:
            to_move = App.canvas.selected_objs[:]
            [to_move.extend(obj.atoms) for obj in to_move if isinstance(obj,Bond)]
            to_move = set(to_move)
            # redraw bonds which are not selected but attached to selected atoms
            bonds_to_redraw = flatten( [o.bonds for o in to_move if isinstance(o,Atom)])
            bonds_to_redraw = set(bonds_to_redraw)-to_move
            to_redraw |= bonds_to_redraw
            # to rearrange marks if not all neighbors are moved along
            self.redraw_on_finish = set(flatten([b.atoms for b in bonds_to_redraw]))
            # delocalizations need to redraw if related atoms are moved
            atoms = [o for o in to_move if isinstance(o,Atom)]
            to_redraw |= set(get_delocalizations_having_atoms([a for a in atoms if getattr(a, 'molecule', None) is not None]))
        else:
            # when we try to move atom or bond, whole molecule is moved
            if isinstance(App.canvas.focused_obj.parent, Molecule):# atom or bond
                to_move = set(App.canvas.focused_obj.parent.atoms)
                to_move |= App.canvas.focused_obj.parent.bonds
                to_move |= set(App.canvas.focused_obj.parent.delocalizations)
            else:
                to_move = set([App.canvas.focused_obj])

        self.objs_to_move = to_move
        self.objs_to_redraw = to_redraw

        # handle anchored arrows
        self.anchor_dict = {}
        for o in [o for o in App.canvas.objects if isinstance(o,Arrow)]:
            tail_pos = o.points[0]  if o.e_src else None
            head_pos = o.points[-1] if o.e_dst else None
            if tail_pos or head_pos:
                self.anchor_dict[o] = [tail_pos, o.e_src in self.objs_to_move,
                                       head_pos, o.e_dst in self.objs_to_move]
                self.objs_to_redraw.add(o)


    def on_mouse_move(self, x, y):
        if self.drag_to_select:
            SelectTool.on_mouse_move(self, x, y)
            return
        if not (App.canvas.dragging and self.objs_to_move):
            return
        dx, dy = x-self._prev_pos[0], y-self._prev_pos[1]
        for obj in self.objs_to_move:
            obj.move_by(dx, dy)
        for obj in self.objs_to_move - self.objs_to_redraw:
            App.canvas.moveItemsBy(obj.all_items, dx, dy)

        for o,vals in self.anchor_dict.items():
            tail_pos, tail_moving, head_pos, head_moving = vals
            if tail_pos:# tail anchored
                if tail_moving:
                    tail_pos = (tail_pos[0]+dx, tail_pos[1]+dy)
                self.anchor_dict[o][0] = tail_pos
                o.points[0] = tail_pos
            if head_pos:# head anchored
                if head_moving:
                    head_pos = (head_pos[0]+dx, head_pos[1]+dy)
                self.anchor_dict[o][2] = head_pos
                o.points[-1] = head_pos

        [obj.draw() for obj in self.objs_to_redraw]
        self.objs_moved = True
        self._prev_pos = [x,y]


    def on_mouse_release(self, x, y):
        # if not moving objects
        if self.drag_to_select or not App.canvas.dragging:
            SelectTool.on_mouse_release(self, x, y)
            if App.canvas.selected_objs:
                info = get_selection_formula_info(App.canvas.selected_objs)
                msg = f"{self.tips['on_select']}   |   {info}" if info else self.tips["on_select"]
                self.show_status(msg)
            else:
                self.clear_status()
            return
        if self.objs_moved:
            # marks position on atoms need to be updated
            [o.draw() for o in self.redraw_on_finish if getattr(o, 'molecule', True) is not None]
            for arrow in [o for o in self.anchor_dict if o.e_src in self.redraw_on_finish]:
                arrow.adjust_anchored_points()
                arrow.draw()
            App.canvas.save_state_to_undo_stack("Move Object(s)")
            self.show_status(self.tips["on_move"])


    def on_key_press(self, key, text):
        if key in (16777216, getattr(Qt, 'Key_Escape', 16777216), getattr(getattr(Qt, 'Key', None), 'Key_Escape', 16777216)):
            if getattr(self, 'dragging', False):
                self.dragging = False
            _activate_select_move_tool()
            return
        if key=="Delete":
            self.delete_selected()
        elif key=="Escape":
            App.canvas.deselectAll()
            self.clear_status()
        if "Ctrl" in App.canvas.modifier_keys:
            if key=="A":
                App.canvas.selectAll()
                if App.canvas.selected_objs:
                    info = get_selection_formula_info(App.canvas.selected_objs)
                    msg = f"{self.tips['on_select']}   |   {info}" if info else self.tips["on_select"]
                    self.show_status(msg)
            elif key=="D":
                self.duplicate_selected()


    def on_property_change(self, key, value):
        if key=="action":
            if value=="Duplicate":
                self.duplicate_selected()
            elif value=="Convert to Aromatic Form":
                self.convert_to_aromatic_form()

    def delete_selected(self):
        delete_objects(App.canvas.selected_objs)# it has every object types, except Molecule
        App.canvas.save_state_to_undo_stack("Delete Selected")
        # if there is no object left on canvas, nothing to do with MoveTool
        if len(App.canvas.objects)==0:
            App.window.selectToolByName("StructureTool")


    def duplicate_selected(self):
        if not App.canvas.selected_objs:
            self.show_status("Error ! Select a molecule or part of molecule first")
            return
        objs = duplicate_objects(App.canvas.selected_objs)# it has every object types, except Molecule
        if not objs:# if selection does not contain molecules
            return
        bboxes = [obj.bounding_box() for obj in objs]
        bbox = bbox_of_bboxes(bboxes)
        x, y = App.canvas.find_place_for_obj_size(bbox[2]-bbox[0], bbox[3]-bbox[1])
        move_objs(objs, x-bbox[0], y-bbox[1])
        draw_objs_recursively(objs)
        App.canvas.redraw_dirty_objects()
        App.canvas.save_state_to_undo_stack("Duplicate Selected")


    def convert_to_aromatic_form(self):
        mols = set(o.molecule for o in App.canvas.selected_objs if isinstance(o,Atom))
        if not mols:
            mols = set(o for o in App.canvas.objects if isinstance(o,Molecule))
        aromaticity_found = False
        for mol in mols:
            aromatic_rings = find_aromatic_rings_in_molecule(mol)
            for ring in aromatic_rings:
                mol.add_delocalization(Delocalization(ring+[ring[0]]))
            if aromatic_rings:
                aromaticity_found = True
                mol.mark_dirty()

        if aromaticity_found:
            App.canvas.redraw_dirty_objects()
            App.canvas.save_state_to_undo_stack("Convert To Aromatic")
        else:
            self.show_status("Aromaticity detection done")

    def clear(self):
        SelectTool.clear(self)


def delete_objects(objects):
    objects = set(objects)
    # separate objects that need to be handled specially (eg- atoms, bonds)
    bonds = set(o for o in objects if isinstance(o,Bond))
    objects -= bonds
    atoms = set(o for o in objects if isinstance(o,Atom))
    objects -= atoms
    for atom in atoms:
        bonds |= set(atom.bonds)

    # need to redraw atoms whose bonds are deleted, and occupied valency changed
    to_redraw = set()
    for bond in bonds:
        to_redraw |= set(bond.atoms)
    to_redraw -= atoms
    # in "Show Terminal Carbon" mode, atom symbol may become visible and bonds need to be redrawn
    bonds_to_redraw = set()
    for atom in to_redraw:
        bonds_to_redraw |= set(atom.bonds)
    to_redraw |= bonds_to_redraw - bonds

    while objects:
        obj = objects.pop()
        obj.delete_from_canvas()

    modified_molecules = set(bond.molecule for bond in bonds)
    # break delocalizations
    for mol in modified_molecules:
        for deloc in mol.delocalizations[:]:
            if set(deloc.bonds) & bonds:
                mol.destroy_delocalization(deloc)
                to_redraw |= (set(deloc.bonds) - bonds)
    # first delete bonds
    while bonds:
        bond = bonds.pop()
        bond.disconnect_atoms()
        bond.molecule.remove_bond(bond)
        bond.delete_from_canvas()
    # then delete atoms
    while atoms:
        atom = atoms.pop()
        if not atom.bonds:# helps to delete single atom molecule
            modified_molecules.add(atom.molecule)
        atom.molecule.remove_atom(atom)
        atom.delete_from_canvas()
    # split molecule
    while modified_molecules:
        mol = modified_molecules.pop()
        if len(mol.bonds)==0:# delete lone atom
            to_redraw -= set(mol.atoms)
            for child in mol.children:
                child.delete_from_canvas()
            mol.canvas.removeObject(mol)
        else:
            new_mols = mol.split_fragments()
            # delete lone atoms
            [modified_molecules.add(mol) for mol in new_mols if len(mol.bonds)==0]

    draw_objs_recursively(to_redraw)


def duplicate_objects(objects):
    """ Currently it only duplicates molecules """
    objects = set(objects)
    bonds = [o for o in objects if isinstance(o,Bond)]
    atoms = set(o for o in objects if isinstance(o,Atom))
    for bond in bonds:
        atoms |= set(bond.atoms)
    mols = set(atom.molecule for atom in atoms)

    obj_map = {}

    # copy molecules
    new_mols = []
    for mol in mols:
        new_mol = Molecule()
        App.canvas.addObject(new_mol)
        obj_map[mol.id] = new_mol
        new_mols.append(new_mol)

    # copy atoms
    for atom in atoms:
        new_atom = atom.copy()
        obj_map[atom.molecule.id].add_atom(new_atom)
        obj_map[atom.id] = new_atom
    # copy bonds
    for bond in bonds:
        new_bond = bond.copy()
        obj_map[bond.molecule.id].add_bond(new_bond)
        new_bond.connect_atoms(obj_map[bond.atom1.id], obj_map[bond.atom2.id])
        obj_map[bond.id] = new_bond

    # copy delocalizations
    delocalized_bonds = set()# that are being copied
    for deloc in get_delocalizations_having_atoms(atoms):
        # if all bonds of delocalization are copied, copy delocalization
        if set(deloc.bonds).issubset(bonds):
            new_deloc = deloc.copy()
            new_deloc.atoms = [obj_map[a.id] for a in deloc.atoms]
            obj_map[deloc.molecule.id].add_delocalization(new_deloc)
            obj_map[deloc.id] = new_deloc
            delocalized_bonds |= set(new_deloc.bonds)
        # if some of the atoms are copied, delocalization is removed
        # and each bond is displayed as aromatic (one and half) bond
        else:
            for bond in deloc.bonds:# when all bonds are not copied
                if bond.id in obj_map:
                    obj_map[bond.id].show_delocalization = True
                    # above line shows dashed line even if the bond is part of
                    # another delocalocaized ring, though it should not

    # this part is used to hide the dashed line again
    for bond in delocalized_bonds:
        bond.show_delocalization = False

    # split molecules
    new_mols2 = []
    for mol in new_mols:
        new_mols2 += mol.split_fragments()

    return new_mols + new_mols2



# ---------------------------- END MOVE TOOL ---------------------------



class RotateTool(SelectTool):
    """ Rotate objects tools """
    tips = {
        "on_init": "Drag molecule to rotate",
        "2d": "You can select an Atom to rotate around",
        "3d": "You can select an Atom or Bond to rotate around",
    }
    def __init__(self):
        SelectTool.__init__(self)
        self.show_status(self.tips[toolsettings['rotation_type']])

    def reset(self):
        self.mol_to_rotate = None
        self.rot_center = None
        self.rot_axis = None

    def on_mouse_press(self, x, y):
        SelectTool.on_mouse_press(self, x, y)
        self.reset()
        focused = App.canvas.focused_obj
        if not focused or not isinstance(focused.parent, Molecule):
            return
        self.mol_to_rotate = focused.parent
        # backup initial positions
        self.initial_positions = []
        for atom in self.mol_to_rotate.atoms:
            self.initial_positions.append(atom.pos3d)
        # find rotation center
        selected_obj = len(App.canvas.selected_objs) and App.canvas.selected_objs[0] or None

        if selected_obj and selected_obj.parent is focused.parent:
            if isinstance(selected_obj, Atom):
                self.rot_center = selected_obj.pos3d
            elif isinstance(selected_obj, Bond) and toolsettings['rotation_type']=='3d':
                self.rot_axis = selected_obj.atom1.pos3d + selected_obj.atom2.pos3d

        if not self.rot_center and not self.rot_axis:
            self.rot_center = geo.rect_get_center(focused.parent.bounding_box()) + (0,)

        # initial angle
        if self.rot_center:
            self.start_angle = geo.line_get_angle_from_east([self.rot_center[0], self.rot_center[1], x,y])

    def on_mouse_move(self, x, y):
        if not App.canvas.dragging or not self.mol_to_rotate:
            return
        is_2D = toolsettings['rotation_type'] == '2d'

        # create 2D or 3D transformation
        if is_2D:
            angle = geo.line_get_angle_from_east([self.rot_center[0], self.rot_center[1], x,y])
            tr = geo.Transform()
            tr.translate( -self.rot_center[0], -self.rot_center[1])
            tr.rotate( angle-self.start_angle)
            tr.translate( self.rot_center[0], self.rot_center[1])
            # rotate atoms
            for i, atom in enumerate(self.mol_to_rotate.atoms):
                ax, ay, az = self.initial_positions[i]
                atom.x, atom.y = tr.transform(ax, ay)

        else: # 3D
            dx = x - self.mouse_press_pos[0]
            dy = y - self.mouse_press_pos[1]
            angle = round((abs( dx) +abs( dy)) / 50, 2)
            if self.rot_axis:
                tr = geo.create_transformation_to_rotate_around_line( self.rot_axis, angle)
            else: # rotate around center
                tr = geo.Transform3D()
                tr.translate( -self.rot_center[0], -self.rot_center[1], -self.rot_center[2])
                tr.rotate_x(round(dy/50, 2))
                tr.rotate_y(round(dx/50, 2))
                tr.translate( self.rot_center[0], self.rot_center[1], self.rot_center[2])
            # Rotate atoms
            for i, atom in enumerate(self.mol_to_rotate.atoms):
                atom.x, atom.y, atom.z = tr.transform(*self.initial_positions[i])

        # redraw whole molecule recursively
        draw_recursively(self.mol_to_rotate)

    def on_mouse_release(self, x, y):
        SelectTool.on_mouse_release(self, x ,y)
        App.canvas.save_state_to_undo_stack("Rotate Objects")

    def clear(self):
        SelectTool.clear(self)

    def on_property_change(self, key, val):
        if key=="rotation_type":
            self.show_status(self.tips[val])

# -------------------------- END ROTATE TOOL ---------------------------



class ScaleTool(SelectTool):
    """ Scale Objects """
    tips = {
        "on_init": "Select objects and then drag corner to scale",
    }

    def __init__(self):
        SelectTool.__init__(self)
        self.bbox_items = []
        self.bbox = None
        self.objs_to_scale = []
        #self.mode = "selection"# vals : selection | resize-top-left | resize-bottom-right
        self._backup = {}
        self.show_status(self.tips["on_init"])

    def on_mouse_press(self, x,y):
        SelectTool.on_mouse_press(self, x, y)
        self.mode = "selection"
        if self.bbox:
            if geo.points_within_range(self.bbox[2:], (x,y), 10):
                self.mode = "resize-bottom-right"
            elif geo.points_within_range(self.bbox[:2], (x,y), 10):
                self.mode = "resize-top-left"
        # resize mode
        if self.mode.startswith("resize"):
            for obj in self.objs_to_scale:
                self.backup_position_and_size(obj)
            return
        # selection mode
        self._backup.clear()
        self.clear()

    def on_mouse_release(self, x,y):
        if self.mode=="selection":
            SelectTool.on_mouse_release(self, x,y)
            self.get_objs_to_scale(App.canvas.selected_objs)
            App.canvas.deselectAll()
            self.create_bbox()
            return
        # resizing done, recalc and redraw bbox
        self.clear()
        self.create_bbox()
        App.canvas.save_state_to_undo_stack("Scale Objects")

    def on_mouse_move(self, x,y):
        """ drag modes : resizing, drawing selection bbox"""
        if not App.canvas.dragging:
            return
        if self.mode=="selection":
            # draws selection box
            SelectTool.on_mouse_move(self, x,y)
            return
        # calculate scale
        dx, dy = x-self.mouse_press_pos[0], y-self.mouse_press_pos[1]
        bbox_w, bbox_h = self.bbox[2]-self.bbox[0], self.bbox[3]-self.bbox[1]

        if self.mode=="resize-top-left":
            rect_w, rect_h = bbox_w-dx, bbox_h-dy
        else:# "resize-bottom-right"
            rect_w, rect_h = bbox_w+dx, bbox_h+dy
        if rect_w < 0 or rect_h < 0:# width, heigt can not be negative
            return

        scaled_w, scaled_h = geo.get_size_to_fit(bbox_w, bbox_h, rect_w, rect_h)
        if self.mode=="resize-top-left":
            scaled_bbox = [self.bbox[2]-scaled_w, self.bbox[3]-scaled_h] + self.bbox[2:]
            fixed_pt = self.bbox[2:]
        else:
            scaled_bbox = self.bbox[:2] + [self.bbox[0]+scaled_w, self.bbox[1]+scaled_h]
            fixed_pt = self.bbox[:2]
        scale = scaled_w/bbox_w if rect_w==scaled_w else scaled_h/bbox_h

        # calculate transformation
        tr = geo.Transform()
        tr.translate(-fixed_pt[0], -fixed_pt[1])
        tr.scale(scale)
        tr.translate(fixed_pt[0], fixed_pt[1])

        # clear prev bbox item, resize objs, and draw new scaled bbox item
        for item in self.bbox_items:
            App.canvas.removeItem(item)
        self.bbox_items = []
        for obj in self.objs_to_scale:
            self.restore_position_and_size(obj)
            obj.transform(tr)
            obj.scale(scale)
        objs = sorted(self.objs_to_scale, key=lambda obj : obj.redraw_priority)
        [obj.draw() for obj in objs]
        self.bbox_items = [App.canvas.addRect(scaled_bbox, color=Color.blue)]


    def get_objs_to_scale(self, selected):
        """ get toplevel objects from selected """
        objs = set(filter(lambda o: o.is_toplevel, selected))
        objs |= set([obj.parent for obj in selected if not obj.is_toplevel and obj.parent.is_toplevel])
        self.objs_to_scale = get_objs_with_all_children(objs)

    def create_bbox(self):
        items = flatten([obj.all_items for obj in self.objs_to_scale])
        bboxes = [App.canvas.itemBoundingBox(item) for item in items]
        if not bboxes:
            self.bbox = None
            return
        self.bbox = bbox_of_bboxes( bboxes)
        if self.bbox:
            topleft = App.canvas.addRect(self.bbox[:2] + [self.bbox[0]+8, self.bbox[1]+8], fill=Color.blue)
            btmright = App.canvas.addRect([self.bbox[2]-8, self.bbox[3]-8] + self.bbox[2:], fill=Color.blue)
            self.bbox_items = [App.canvas.addRect(self.bbox, color=Color.blue), topleft, btmright]

    def clear(self):
        for item in self.bbox_items:
            App.canvas.removeItem(item)
        self.bbox_items = []
        self.bbox = None

    def backup_position_and_size(self, obj):
        props = {}
        for attr in obj.meta__scalables:
            props[attr] = getattr(obj, attr)
        self._backup[obj] = props

    def restore_position_and_size(self, obj):
        props = self._backup[obj]
        for attr in obj.meta__scalables:
            setattr(obj, attr, props[attr])

# -------------------------- END SCALE TOOL ---------------------------




class AlignTool(Tool):
    """ Align or Transform molecules """
    tips = {
        "horizontal_align": "Click on bond to align horizontally",
        "vertical_align": "Click on bond to align vertically",
        "mirror": "Click on Bond to mirror around",
        "inversion": "Click on Atom or Bond for inversion",
        "freerotation": "Click on bond for Cis-Trans conversion or 180° freerotation",
    }

    def __init__(self):
        Tool.__init__(self)
        self.show_status(self.tips[toolsettings['mode']])

    def on_mouse_press(self, x,y):
        # get focused atom or bond
        self.focused = App.canvas.focused_obj
        if not self.focused:
            return
        if not isinstance(self.focused, (Atom, Bond)):
            return
        elif isinstance(self.focused, Atom):
            if toolsettings['mode']!='inversion':
                return
            coords = self.focused.pos
        else:# Bond
            coords = self.focused.atom1.pos + self.focused.atom2.pos
        mol = self.focused.parent
        self.__class__.__dict__['_apply_'+toolsettings['mode']](self, coords, mol)
        # after mirror or inversion, hydrogen pos, double bond side etc need to be updated
        for o in get_objs_with_all_children([mol]):
            if isinstance(o,Atom):
                o.hydrogen_pos = None
            elif isinstance(o,Bond):
                if o.auto_second_line_side:
                    o.second_line_side = None
        draw_recursively(mol)
        App.canvas.save_state_to_undo_stack("Transform : %s" % toolsettings['mode'])


    def _apply_horizontal_align(self, coords, mol):
        x1,y1, x2,y2 = coords
        centerx = ( x1 + x2) / 2
        centery = ( y1 + y2) / 2
        angle0 = geo.line_get_angle_from_east( [x1, y1, x2, y2])
        if angle0 >= PI :
            angle0 = angle0 - PI
        if (angle0 > -0.005) and (angle0 < 0.005):# angle0 = 0
            # bond is already horizontal => horizontal "flip"
            angle = PI
        elif angle0 <= PI/2:
            angle = -angle0
        else:# PI/2 < angle < PI
            angle = PI - angle0
        tr = geo.Transform()
        tr.translate( -centerx, -centery)
        tr.rotate( angle)
        tr.translate(centerx, centery)
        transform_recursively(mol, tr)


    def _apply_vertical_align( self, coords, mol):
        x1,y1, x2,y2 = coords
        centerx = ( x1 + x2) / 2
        centery = ( y1 + y2) / 2
        angle0 = geo.line_get_angle_from_east([x1, y1, x2, y2])
        if angle0 >= PI :
            angle0 = angle0 - PI
        if (angle0 > PI/2 - 0.005) and (angle0 < PI/2 + 0.005):# angle0 = 90 degree
            # bond is already vertical => vertical "flip"
            angle = PI
        else:
            angle = PI/2 - angle0
        tr = geo.Transform()
        tr.translate( -centerx, -centery)
        tr.rotate( angle)
        tr.translate(centerx, centery)
        transform_recursively(mol, tr)

    def _get_mirror_transformation(self, coords):
        x1, y1, x2, y2 = coords
        centerx = ( x1 + x2) / 2
        centery = ( y1 + y2) / 2
        angle0 = geo.line_get_angle_from_east( [x1, y1, x2, y2])
        if angle0 >= PI :
            angle0 = angle0 - PI
        tr = geo.Transform()
        tr.translate( -centerx, -centery)
        tr.rotate( -angle0)
        tr.scale_xy( 1, -1)
        tr.rotate( angle0)
        tr.translate(centerx, centery)
        return tr

    def _apply_mirror( self, coords, mol):
        tr = self._get_mirror_transformation(coords)
        transform_recursively(mol, tr)

    def _apply_freerotation( self, coords, mol):
        b = self.focused
        a1, a2 = b.atoms
        b.disconnect_atoms()
        cc = list( mol.get_connected_components())
        b.connect_atoms(a1, a2)
        if len( cc) == 1:
            print("Bond is part of a ring, there is no possiblity for rotation!")
            return
        to_rotate = list( len( cc[0]) < len( cc[1]) and cc[0] or cc[1])
        to_rotate += [b for b in mol.bonds if b.atom1 in to_rotate and b.atom2 in to_rotate]
        tr = self._get_mirror_transformation(coords)
        [o.transform(tr) for o in to_rotate]

    def _apply_inversion( self, coords, mol):
        if len( coords) == 4:
            x1, y1, x2, y2 = coords
            x = ( x1 +x2) /2.0
            y = ( y1 +y2) /2.0
        else:
            x, y = coords
        tr = geo.Transform()
        tr.translate( -x, -y)
        tr.scale(-1)
        tr.translate( x, y)
        transform_recursively(mol, tr)

    def on_property_change(self, key, value):
        if key=="mode":
            self.show_status(self.tips[value])


# --------------------------- END ALIGN TOOL ---------------------------



class StructureTool(Tool):

    def __init__(self):
        Tool.__init__(self)
        self.mode = None
        self.subtool = None
        self.init_subtool(toolsettings['mode'])

    def init_subtool(self, mode):
        if mode=='group':
            mode='atom'
        if self.mode==mode:
            return
        if self.subtool:
            self.subtool.clear()
        if mode=='chain':
            self.subtool = ChainTool()
        elif mode=='ring':
            self.subtool = RingTool()
        elif mode=='template':
            self.subtool = TemplateTool()
        else:
            self.subtool = AtomTool()
        self.subtool.parent = self
        self.mode = mode

    def on_mouse_press(self, x,y):
        self.subtool.on_mouse_press(x,y)

    def on_mouse_move(self, x,y):
        self.subtool.on_mouse_move(x,y)

    def on_mouse_release(self, x,y):
        self.subtool.on_mouse_release(x,y)

    def on_mouse_double_click(self, x, y):
        self.subtool.on_mouse_double_click(x,y)

    def on_key_press(self, key, text):
        # if select all, then switch to movetool
        if "Ctrl" in App.canvas.modifier_keys and key=="A":
            App.window.selectToolByName("MoveTool")
            App.canvas.selectAll()
            return
        self.subtool.on_key_press(key, text)

    def clear(self):
        self.subtool.clear()

    def on_property_change(self, key, value):
        if key=='mode':# atom, group and template
            App.window.change_StructureTool_mode(value)
            self.init_subtool(value)
        if key=='bond_type':
            toolsettings[key] = value
            if toolsettings['mode']!='atom':
                App.window.selectStructure("C")


class AtomTool(Tool):

    tips = {
        "over_empty_place": "Click → Place new atom ; Press-and-Drag → Draw new Bond",
        "over_atom": "Click/Drag → New bond ; Shit+Click → Show/Hide Carbon ; Ctrl+Click → edit atom text",
        "over_different_atom": "Click → change Symbol/Formula ; Drag → Add new Bond",
        "clicked_atom": "Click on different type of atom to change atom type",
        "over_bond": "Click on Bond to change bond type",
        "moving_bond": "Press Shift → free bond length",
        "editing_text": "Type symbol or formula, then Press Enter → accept",
    }

    def __init__(self):
        Tool.__init__(self)
        self.editing_atom = None
        self.preview_item = None
        self.atom_with_preview_bond = None
        self.reset()
        self.show_tip("over_empty_place")

    def show_tip(self, tip_name):
        self.show_status(self.tips[tip_name])

    def reset(self):
        self.atom1 = None
        self.atom2 = None
        self.bond = None

    def on_mouse_press(self, x, y):
        #print("press   : %i, %i" % (x,y))
        self.mouse_press_pos = (x,y)
        if self.editing_atom:
            return

        if not App.canvas.focused_obj:
            mol = Molecule()
            App.canvas.addObject(mol)
            self.atom1 = mol.new_atom(toolsettings['structure'])
            self.atom1.set_pos(x,y)
            self.atom1.draw()
        elif type(App.canvas.focused_obj) is Atom:
            # we have clicked on existing atom, use this atom to make new bond
            self.atom1 = App.canvas.focused_obj


    def on_mouse_move(self, x, y):
        if self.editing_atom:
            return
        focused = App.canvas.focused_obj
        if not focused:
            self.show_tip("over_empty_place")
        if isinstance(focused, Bond):
            self.show_tip("over_bond")
        # on hover atom preview a new bond
        if not App.canvas.mouse_pressed and focused!=self.atom_with_preview_bond:
            if self.atom_with_preview_bond:
                self.clear_preview()
            if isinstance(focused, Atom):
                if focused.symbol == toolsettings['structure']:
                    if not App.canvas.modifier_keys:
                        self.show_preview(focused)
                    self.show_tip("over_atom")
                else:
                    self.show_tip("over_different_atom")
        if not App.canvas.dragging:
            return
        self.clear_preview()
        if [x,y] == self.mouse_press_pos:# can not calculate atom pos in such situation
            return
        if not self.atom1: # in case we have clicked on object other than atom
            return
        # we are dragging an atom
        if "Shift" in App.canvas.modifier_keys:
            atom2_pos = (x,y)
        else:
            angle = int(toolsettings['bond_angle'])
            bond_length = Settings.bond_length * self.atom1.molecule.scale_val
            atom2_pos = geo.circle_get_point( self.atom1.pos, bond_length, [x,y], angle)
        # we are clicking and dragging mouse
        if not self.atom2:
            self.atom2 = self.atom1.molecule.new_atom(toolsettings['structure'])
            self.atom2.set_pos(*atom2_pos)
            self.bond = self.atom1.molecule.new_bond()
            if toolsettings['mode']=='atom':# for functional group use default single bond
                self.bond.set_type(toolsettings['bond_type'])
            self.bond.connect_atoms(self.atom1, self.atom2)
            if self.atom1.redraw_needed():# because, hydrogens may be changed
                self.atom1.draw()
                [bond.draw() for bond in self.atom1.bonds]# atoms visibility change

            self.atom2.draw()
            self.bond.draw()
            App.canvas.do_not_focus.add(self.atom2)
        else: # move atom2
            if type(App.canvas.focused_obj) is Atom and App.canvas.focused_obj is not self.atom1:
                self.atom2.set_pos(*App.canvas.focused_obj.pos)
            else:
                self.atom2.set_pos(*atom2_pos)
            self.atom2.draw()
            [bond.draw() for bond in self.atom2.bonds]

        self.show_tip("moving_bond")


    def on_mouse_release(self, x, y):
        if self.editing_atom:
            self.exit_formula_edit_mode()
            return
        #print("release : %i, %i" % (x,y))
        if not App.canvas.dragging:
            self.on_mouse_click(x,y)
            return
        #print("mouse dragged")
        if not self.atom2:
            return
        App.canvas.do_not_focus.remove(self.atom2)
        touched_atom = App.canvas.touchedAtom(self.atom2)
        if touched_atom:
            if touched_atom is self.atom1 or touched_atom in self.atom1.neighbors:
                # we can not create another bond over an existing bond
                self.bond.disconnect_atoms()
                self.bond.molecule.remove_bond(self.bond)
                self.bond.delete_from_canvas()
                self.atom2.molecule.remove_atom(self.atom2)
                self.atom2.delete_from_canvas()
                self.reset()
                return
            touched_atom.eat_atom(self.atom2)
            self.atom2 = touched_atom

        # these two lines must be after handling touched atom, not before.
        self.atom1.on_bonds_reposition()
        self.atom1.draw()

        self.atom2.on_bonds_reposition()
        self.atom2.draw()
        self.bond.draw()
        refresh_attached_double_bonds(self.atom1)
        if touched_atom:
            refresh_attached_double_bonds(self.atom2)
            [bond.draw() for bond in self.atom2.bonds]
        self.reset()
        App.canvas.save_state_to_undo_stack()


    def on_mouse_click(self, x, y):
        #print("click   : %i, %i" % (x,y))
        focused_obj = App.canvas.focused_obj
        if not focused_obj:
            if self.atom1:# atom1 is None when previous mouse press finished editing atom text
                # when we try to click over atom or bond but mouse got accidentally
                # unfocued. we should prevent placing atom too close.
                d = Settings.bond_length/3
                objs = App.canvas.objectsInRect([x-d, y-d, x+d, y+d])
                objs = list(filter(lambda o : isinstance(o, (Atom,Bond)), objs))
                if len(objs)>1:# objs always contains self.atom1
                    mol = self.atom1.molecule
                    self.atom1.delete_from_canvas()
                    mol.canvas.removeObject(mol)
                    self.atom1 = None
                    return
                self.atom1.draw()

        elif isinstance(focused_obj, Atom):
            atom1 = focused_obj
             # Shift+Click shows/hides carbon symbol
            if App.canvas.modifier_keys == {"Shift"}:
                if atom1.symbol == "C":
                    atom1.show_symbol = not atom1.show_symbol
                    atom1.draw()
                    [bond.draw() for bond in atom1.bonds]
            # Ctrl+Click enters text edit mode
            elif App.canvas.modifier_keys == {"Ctrl"}:
                self.clear_preview()
                self.editing_atom = atom1
                self.text = self.editing_atom.symbol
                # show text cursor
                self.redraw_editing_atom()
                return# prevents from adding to undo stack
            else:
                if atom1.symbol != toolsettings['structure']:
                    atom1.set_symbol(toolsettings['structure'])
                    atom1.draw()
                    [bond.draw() for bond in atom1.bonds]
                else:
                    atom2 = atom1.molecule.new_atom(toolsettings['structure'])
                    atom2.set_pos(*self.next_atom_pos)
                    bond = atom1.molecule.new_bond()
                    if toolsettings['mode']=='atom':# for functional group use default single bond
                        bond.set_type(toolsettings['bond_type'])
                    bond.connect_atoms(atom1, atom2)
                    touched_atom = App.canvas.touchedAtom(atom2)
                    if touched_atom:
                        touched_atom.eat_atom(atom2)
                        atom2 = touched_atom
                    self.clear_preview()
                    atom1.draw()# because, hydrogens may be changed
                    atom2.draw()
                    #bond.draw()
                    [bond.draw() for bond in atom1.bonds]# carbon visibility may change
                    refresh_attached_double_bonds(atom1)
                    if touched_atom:
                        refresh_attached_double_bonds(atom2)
                        [bond.draw() for bond in atom2.bonds]

                # for next bond to be added on same atom, without mouse movement
                self.show_preview(atom1)
                self.show_tip("clicked_atom")

        elif isinstance(focused_obj, Bond):
            bond = focused_obj
            selected_bond_type = toolsettings['bond_type']
            # switch between normal-double-triple
            bond_modes = ('single', 'double', 'triple')
            if selected_bond_type=='single' and bond.type in bond_modes:
                next_mode_index = (bond_modes.index(bond.type)+1) % 3
                bond.set_type(bond_modes[next_mode_index])
            elif selected_bond_type not in (bond.type, None):
                bond.set_type(selected_bond_type)
            # when selected type is either same as bond.type or None
            elif bond.type in ('double', 'delocalized', 'bold2'):
                bond.change_double_bond_alignment()
            elif bond.type in ('coordinate', 'wedge', 'hashed_wedge'):
                # reverse bond direction
                bond.reverse_direction()
            # if bond order changes, hydrogens of atoms will be changed, so redraw
            [atom.draw() for atom in bond.atoms if atom.redraw_needed()]
            bond.draw()

        App.canvas.redraw_dirty_objects()
        self.reset()
        App.canvas.save_state_to_undo_stack()


    def on_mouse_double_click(self, x, y):
        """ treat double click event as single click """
        self.on_mouse_click(x,y)


    def on_key_press(self, key, text):
        if not self.editing_atom:
            return
        if text.isalnum() or text in ("(", ")"):
            self.text += text
        else:
            if key == "Backspace":
                if self.text:
                    self.text = self.text[:-1]
            elif key in ("Enter", "Return", "Esc"):
                self.clear()
                return
        self.redraw_editing_atom()


    def redraw_editing_atom(self):
        # append a cursor symbol
        self.editing_atom.set_symbol(self.text+"|")
        self.editing_atom.draw()
        [bond.draw() for bond in self.editing_atom.bonds]
        self.show_tip("editing_text")
        self.update_tip = False # prevent changing tip while mouse move

    def exit_formula_edit_mode(self):
        if not self.editing_atom:
            return
        self.editing_atom.set_symbol(self.text or "C")
        # prevent automatically adding hydrogen if symbol has one atom
        self.editing_atom.auto_hydrogens = False
        self.editing_atom.hydrogens = 0
        self.editing_atom.draw()
        [bond.draw() for bond in self.editing_atom.bonds]
        self.editing_atom = None
        self.text = ""
        App.canvas.save_state_to_undo_stack("Edit Atom Text")
        self.update_tip = True

    def clear(self):
        self.exit_formula_edit_mode()
        self.clear_preview()

    def show_preview(self, atom):
        """ Show preview bond while mouse hovered on atom """
        bond_length = Settings.bond_length * atom.molecule.scale_val
        self.next_atom_pos = atom.molecule.find_place(atom, bond_length)
        self.preview_item = App.canvas.addLine(atom.pos+self.next_atom_pos, style=PenStyle.dashed)
        self.atom_with_preview_bond = atom

    def clear_preview(self):
        if self.preview_item:
            App.canvas.removeItem(self.preview_item)
            self.preview_item = None
            self.atom_with_preview_bond = None



def refresh_attached_double_bonds(obj):
    """ refresh double bonds side attached to obj """
    if isinstance(obj, Atom):
        bonds = obj.neighbor_edges
    elif isinstance(obj, Bond):
        bonds = set(obj.atom1.neighbor_edges + obj.atom2.neighbor_edges)
    [b.redraw() for b in bonds if b.type in ('double','delocalized','bold2')]



class TemplateTool(Tool):
    tips = {
        "on_init": "Move cursor to float template (R/L rotate, H/V flip); click or drop to place/condense",
    }
    def __init__(self):
        Tool.__init__(self)
        from floating_template import FloatingTemplateController
        self.floater = FloatingTemplateController()
        self.show_status(self.tips["on_init"])

    def clear(self):
        if getattr(self, "floater", None) is not None:
            self.floater.clear()

    def on_mouse_move(self, x, y):
        # FLOATER_NONE_GUARD
        if getattr(self, 'floater', None) is None:
            return
        self.floater.update_preview(x, y)

    def on_mouse_release(self, x, y):
        if not App.canvas.dragging:
            # FLOATER_RELEASE_GUARD
            if getattr(self, 'floater', None) is None:
                return
            if self.floater.commit_at(x, y):
                return
            self.on_mouse_click(x,y)

    def on_mouse_click(self, x,y):
        focused = App.canvas.focused_obj
        template = App.template_manager.templates[toolsettings['structure']]
        if isinstance(focused, Atom) and template.template_atom:
            # (x1,y1) is the point where template-atom is placed, (x2,y2) is the point
            # for aligning and scaling the template molecule
            if focused.free_valency >= template.template_atom.occupied_valency:# merge atom
                x1, y1 = focused.x, focused.y
                if len(focused.neighbors)==1:# terminal atom
                    x2, y2 = focused.neighbors[0].pos
                else:
                    x2, y2 = focused.molecule.find_place(focused, Settings.bond_length)
                    x2, y2 = (2*x1 - x2), (2*y1 - y2)# to opposite side of x1, y1
                t = App.template_manager.get_transformed_template(template, [x1,y1,x2,y2], "Atom")
                focused.eat_atom(t.template_atom)
            else: # connect template-atom and focused atom with bond
                x1, y1 = focused.molecule.find_place(focused, Settings.bond_length)
                x2, y2 = focused.pos
                t = App.template_manager.get_transformed_template(template, [x1,y1,x2,y2], "Atom")
                t_atom = t.template_atom
                focused.molecule.eat_molecule(t)
                bond = focused.molecule.new_bond()
                bond.connect_atoms(focused, t_atom)
            focused.molecule.handle_overlap()
            draw_recursively(focused.molecule)
        elif isinstance(focused, Bond) and template.template_bond:
            x1, y1 = focused.atom1.pos
            x2, y2 = focused.atom2.pos
            # template is attached to the left side of the passed coordinates,
            atms = focused.atom1.neighbors + focused.atom2.neighbors
            atms = set(atms) - set(focused.atoms)
            coords = [a.pos for a in atms]
            # so if most atoms are at the left side, switch start and end point
            if reduce( operator.add, [geo.line_get_side_of_point( (x1,y1,x2,y2), xy) for xy in coords], 0) > 0:
                x1, y1, x2, y2 = x2, y2, x1, y1
            t = App.template_manager.get_transformed_template(template, (x1,y1,x2,y2), "Bond")
            focused.molecule.eat_molecule(t)
            focused.molecule.handle_overlap()
            draw_recursively(focused.molecule)
        else:
            # when we try to click over atom or bond but mouse got accidentally
            # unfocued. we should prevent placing template too close.
            d = Settings.bond_length/2
            objs = App.canvas.objectsInRect([x-d, y-d, x+d, y+d])
            objs = list(filter(lambda o : isinstance(o, (Atom,Bond)), objs))
            if objs:
                return
            t = App.template_manager.get_transformed_template(template, [x,y], "center")
            App.canvas.addObject(t)
            draw_recursively(t)
            t.template_atom = None
            t.template_bond = None
        App.canvas.save_state_to_undo_stack("add template : %s"% template.name)

# ------------------------ END STRUCTURE TOOL -------------------------




class ChainTool(Tool):
    """ Create chain of varying size """
    tips = {
        "on_init": "Click and drag to draw carbon chain of varying size",
    }

    def __init__(self):
        Tool.__init__(self)
        self.coords = []
        self.polyline_item = None
        self.count_item = None
        self.show_status(self.tips["on_init"])

    def on_mouse_press(self, x,y):
        self.mouse_press_pos = (x, y)
        self.start_atom = None
        focused = App.canvas.focused_obj
        if focused and isinstance(focused, Atom):
            self.start_atom = focused

    def on_mouse_move(self, x,y):
        if not App.canvas.dragging:
            return
        if (x,y)==self.mouse_press_pos:
            return
        self.clear()
        bond_len = Settings.bond_length
        d = bond_len*0.866025404 # cos(pi/6) = sqrt(3)/2
        h = bond_len*0.5 # sin(pi/6) = 0.5
        bond_count = int(geo.point_distance(self.mouse_press_pos, (x,y))//d) or 1
        center = self.start_atom and self.start_atom.pos or self.mouse_press_pos
        # find on which side zigzag chain will be placed
        last_pt = geo.circle_get_point( center, d*bond_count, (x,y), 15)
        side = geo.line_get_side_of_point(center+last_pt, (x,y)) or 1

        self.coords = [center]
        for n in range(1, bond_count+1):
            pos = geo.circle_get_point( center, d*n, (x,y), 15)
            if n%2==1:# odd
                pos = geo.line_get_point_at_distance(center+pos, side*h)
            self.coords.append(pos)

        self.polyline_item = App.canvas.addPolyline(self.coords)
        chain_size = self.start_atom and bond_count or bond_count+1
        self.count_item = App.canvas.addHtmlText(str(chain_size), (self.mouse_press_pos[0],self.mouse_press_pos[1]-10))

    def on_mouse_release(self, x,y):
        self.clear()
        if self.coords:
            mol = create_carbon_chain_from_coordinates(self.coords, self.start_atom)
            if not self.start_atom:# if start_atom, molecule already exists on canvas
                App.canvas.addObject(mol)
            draw_recursively(mol)
            self.coords = []
            App.canvas.save_state_to_undo_stack("Chain Added")

    def clear(self):
        if self.polyline_item:
            App.canvas.removeItem(self.polyline_item)
            App.canvas.removeItem(self.count_item)
            self.polyline_item = None
            self.count_item = None


def create_carbon_chain_from_coordinates(coords, start_atom=None):
    """ if start_atom is provided, first coordinate is ignored """
    start_pos = coords.pop(0)
    if start_atom:
        mol = start_atom.molecule
        last_atom = start_atom
    else:
        mol = Molecule()
        last_atom = mol.new_atom()
        last_atom.set_pos(*start_pos)

    for pt in coords:
        atom = mol.new_atom()
        atom.set_pos(*pt)
        bond = mol.new_bond()
        bond.connect_atoms(last_atom, atom)
        last_atom = atom
    return mol


# ------------------------ END CHAIN TOOL -------------------------




class RingTool(Tool):
    """ Create ring of varying size """
    tips = {
        "on_init": "Click and drag to draw ring of varying size",
    }

    def __init__(self):
        Tool.__init__(self)
        self.coords = []
        self.polygon_item = None
        self.count_item = None
        self.attach_to = None
        self.show_status(self.tips["on_init"])

    def on_mouse_press(self, x,y):
        self.mouse_press_pos = (x, y)
        focused = App.canvas.focused_obj
        self.attach_to = isinstance(focused, (Atom,Bond)) and focused or None
        # the focused atom must have one neighbor
        if isinstance(focused, Atom) and len(focused.neighbors)!=1:
            self.attach_to = None

    def on_mouse_move(self, x,y):
        if not App.canvas.dragging:
            return
        self.clear()
        center = self.mouse_press_pos
        l = Settings.bond_length
        r = geo.point_distance(center, (x,y))
        if r==0:
            return
        # formula of circum radius, r = l/(2*sin(pi/n))
        # so, n = pi/asin(l/(2*r))
        f = l/(2*r)
        if f<0.866:
            sides = int(PI/asin(f))
        else:
            sides = 3
        # previous radius can be different for same polygon depending on mouse pos.
        # recalculating radius, so that we have fixed size for same type polygon
        r = l/(2*sin(PI/sides))
        self.coords = geo.calc_polygon_coords(sides, center, r)

        if self.attach_to:
            if isinstance(self.attach_to, Atom):
                x1,y1, x2,y2 = self.attach_to.neighbors[0].pos + self.attach_to.pos
                xt1,yt1, xt2,yt2 = self.coords[0] + self.mouse_press_pos #self.coords[1]
                tr = geo.Transform()
                tr.translate(-xt1,-yt1)
                tr.rotate(atan2( xt1-xt2, yt1-yt2) - atan2( x1-x2, y1-y2))
                tr.translate(x2,y2)

            elif isinstance(self.attach_to, Bond):
                line1 = self.coords[0]+self.coords[1]
                line2 = self.attach_to.atom1.pos + self.attach_to.atom2.pos
                if geo.line_get_side_of_point(line2, (x,y))==1:
                    line2 = line2[2:] + line2[:2]
                tr = geo.create_transformation_to_coincide_two_lines(line1, line2)
            self.coords = tr.transform_points(self.coords)
            center = tr.transform(*center)

        self.polygon_item = App.canvas.addPolygon(self.coords)
        self.count_item = App.canvas.addHtmlText(str(sides), center, align=Align.HCenter|Align.VCenter)

    def on_mouse_release(self, x,y):
        self.clear()
        if self.coords:
            mol = create_cyclic_molecule_from_coordinates(self.coords)
            App.canvas.addObject(mol)
            draw_recursively(mol)
            if self.attach_to:
                self.attach_to.molecule.eat_molecule(mol)
                self.attach_to.molecule.handle_overlap()
                draw_recursively(self.attach_to.molecule)
                self.attach_to = None
            self.coords = []
            App.canvas.save_state_to_undo_stack("Ring Added")

    def clear(self):
        if self.polygon_item:
            App.canvas.removeItem(self.polygon_item)
            App.canvas.removeItem(self.count_item)
            self.polygon_item = None
            self.count_item = None

def create_cyclic_molecule_from_coordinates(coords):
    mol = Molecule()
    atoms = []
    for pt in coords:
        atom = mol.new_atom()
        atom.set_pos(*pt)
        if atoms:
            bond = mol.new_bond()
            bond.connect_atoms(atoms[-1], atom)
        atoms.append(atom)
    bond = mol.new_bond()
    bond.connect_atoms(atoms[-1], atoms[0])# to form a ring
    return mol


# ------------------------ END RING TOOL -------------------------




class ArrowPlusTool(Tool):
    tips = {
        "on_init": "Click to draw Plus (+); Press and drag to draw an Arrow",
    }

    def __init__(self):
        Tool.__init__(self)
        self.show_status(self.tips["on_init"])
        self.init_subtool(toolsettings['arrow_type'])

    def init_subtool(self, type_):
        if type_ in ('electron_flow', 'fishhook'):
            self.subtool = SplineArrowTool()
        elif type_ == 'circular':
            self.subtool = CircularArrowTool()
        else:
            self.subtool = NormalArrowTool()
        self.subtool.parent = self

    def on_mouse_press(self, x,y):
        self.mouse_press_pos = (x,y)
        self.subtool.on_mouse_press(x,y)

    def on_mouse_move(self, x,y):
        self.subtool.on_mouse_move(x,y)

    def on_mouse_release(self, x,y):
        self.subtool.on_mouse_release(x,y)

    def on_mouse_click(self, x, y):
        """ draw plus """
        plus = Plus()
        plus.set_pos(*self.mouse_press_pos)
        App.canvas.addObject(plus)
        plus.draw()
        App.canvas.save_state_to_undo_stack("Add Plus")

    def clear(self):
        self.subtool.clear()

    def on_property_change(self, key, value):
        if key=='arrow_type':
            self.subtool.clear()
            self.init_subtool(value)


class NormalArrowTool:
    def __init__(self):
        self.focus_item = None
        self.head_focused_arrow = None
        self.reset()

    def reset(self):
        self.arrow = None # working arrow
        self.mouse_press_pos = None

    def on_mouse_press(self, x,y):
        self.mouse_press_pos = (x,y)

    def on_mouse_move(self, x,y):
        # on mouse hover focus the arrow head
        if not App.canvas.dragging:
            # check here if we have entered/left the head
            head_focused_arrow = None
            focused = App.canvas.focused_obj
            if focused and isinstance(focused, Arrow):
                if geo.rect_contains_point(focused.head_bounding_box(), (x,y)):
                    head_focused_arrow = focused
            # draw head bounding box
            if head_focused_arrow!=self.head_focused_arrow:
                if self.head_focused_arrow:
                    App.canvas.removeItem(self.focus_item)
                    self.focus_item = None
                    self.head_focused_arrow = None
                if head_focused_arrow:
                    self.head_focused_arrow = head_focused_arrow
                    rect = focused.head_bounding_box()
                    self.focus_item = App.canvas.addRect(rect)
            return
        # on mouse drag
        if not self.arrow:
            if self.head_focused_arrow:
                self.arrow = self.head_focused_arrow
                # other arrows (e.g equilibrium) can not have more than two points
                if 'normal' in self.arrow.type:
                    self.arrow.points.append(self.mouse_press_pos)
                self.head_focused_arrow = None
                if self.focus_item:
                    # remove focus item while dragging head, otherwise it stucks in prev position
                    App.canvas.removeItem(self.focus_item)
                    self.focus_item = None
            else:
                # dragging on empty area, create new arrow
                self.arrow = Arrow(toolsettings['arrow_type'])
                self.arrow.set_points([self.mouse_press_pos]*2)
                App.canvas.addObject(self.arrow)

        angle = int(toolsettings['angle'])
        d = max(Settings.min_arrow_length, geo.point_distance(self.arrow.points[-2], (x,y)))
        pos = geo.circle_get_point(self.arrow.points[-2], d, (x,y), angle)
        self.arrow.points[-1] = pos
        self.arrow.draw()

    def on_mouse_release(self, x, y):
        if not App.canvas.dragging:
            self.parent.on_mouse_click(x,y)
            return
        # if two lines are linear, merge them to single line
        if len(self.arrow.points)>2:
            a,b,c = self.arrow.points[-3:]
            if 'normal' in self.arrow.type:# normal and normal_simple
                if abs(geo.line_get_angle_from_east([a[0], a[1], b[0], b[1]]) - geo.line_get_angle_from_east([a[0], a[1], c[0], c[1]])) < 0.02:
                    self.arrow.points.pop(-2)
                    self.arrow.draw()
        self.reset()
        App.canvas.save_state_to_undo_stack("Add Arrow")

    def clear(self):
        if self.focus_item:
            App.canvas.removeItem(self.focus_item)


class CircularArrowTool:
    def __init__(self):
        self.reset()

    def reset(self):
        self.arrow = None # working arrow
        self.mouse_press_pos = None
        # for curved arrow
        self.start_point = None
        self.end_point = None

    def on_mouse_press(self, x,y):
        self.mouse_press_pos = (x,y)

    def on_mouse_move(self, x,y):
        # dragging or not dragging, both cases
        if self.start_point and self.end_point:
            # draw curved arrow
            self.arrow.set_points([self.start_point, (x,y), self.end_point])
            self.arrow.draw()
            return

        if App.canvas.dragging:
            if not self.start_point:# drag just started after mouse press
                self.start_point = self.mouse_press_pos
                self.arrow = Arrow(toolsettings['arrow_type'])
                App.canvas.addObject(self.arrow)
            # draw straight arrow
            self.arrow.set_points([self.start_point, (x,y)])
            self.arrow.draw()

    def on_mouse_release(self, x,y):
        if self.start_point and self.end_point:
            App.canvas.save_state_to_undo_stack("Add Arrow")
            self.reset()
        elif self.start_point:# first time release after dragging
            self.end_point = (x,y)
        elif not App.canvas.dragging:
            self.parent.on_mouse_click(x,y)

    def clear(self):
        pass



class SplineArrowTool:
    def __init__(self):
        self.reset()

    def reset(self):
        self.arrow = None # working arrow
        self.mouse_press_pos = None
        # for curved arrow
        self.start_point = None
        self.end_point = None

    def on_mouse_press(self, x,y):
        self.mouse_press_pos = (x,y)
        self.focused_on_press = App.canvas.focused_obj

    def on_mouse_move(self, x,y):
        # dragging or not dragging, both cases
        if self.start_point and self.end_point:
            # draw curved arrow
            knots = [self.start_point, (x,y), self.end_point]
            quad = geo.quad_bezier_through_points(knots)
            self.arrow.set_points(geo.quad_to_cubic_bezier(quad))
            self.arrow.adjust_anchored_points()
            self.arrow.draw()
            return

        if App.canvas.dragging:
            if not self.start_point:# drag just started after mouse press
                self.start_point = self.mouse_press_pos
                self.arrow = Arrow(toolsettings['arrow_type'])
                App.canvas.addObject(self.arrow)
                if focused := self.focused_on_press:
                    if (focused.class_name=="Atom" and focused.electron_src_marks_pos) \
                        or focused.class_name == "Bond":
                        self.arrow.e_src = focused
            # draw straight arrow
            # here we represent a straight line with cubic bezier, by dividing
            # straight line into three parts and use the points as control points
            p1 = (x+2*self.start_point[0])/3, (y+2*self.start_point[1])/3
            p2 = (2*x+self.start_point[0])/3, (2*y+self.start_point[1])/3
            self.arrow.set_points([self.start_point, p1, p2, (x,y)])
            self.arrow.draw()

    def on_mouse_release(self, x,y):
        if self.start_point and self.end_point:
            App.canvas.save_state_to_undo_stack("Add Arrow")
            self.reset()
        elif self.start_point:# first time release after dragging
            self.end_point = (x,y)
            # set electron destination
            if (focused:=App.canvas.focused_obj) and focused.class_name in ("Atom","Bond"):
                self.arrow.e_dst = focused
        elif not App.canvas.dragging:
            self.parent.on_mouse_click(x,y)

    def clear(self):
        pass


# --------------------------- END ARROW-PLUS TOOL ---------------------------


class PlusChargeTool(Tool):
    tips = {
        "on_init": "Left click to increase +ve charge; Right click to remove charge",
    }

    def __init__(self):
        Tool.__init__(self)
        self.show_status(self.tips["on_init"])

    def on_mouse_release(self, x, y):
        if not App.canvas.dragging:
            self.on_mouse_click(x,y)

    def increase_charge(self, increase):
        focused = App.canvas.focused_obj
        if not isinstance(focused, Atom):
            return
        charge = focused.charge+1 if increase else 0
        circle = toolsettings['type'] == 'circled'
        # if type changed between normal and circled, do not change charge value
        if not (increase and focused.charge and circle!=focused.circle_charge):
            focused.set_charge(charge)
        elif circle==focused.circle_charge:# nothing is changed
            return
        focused.circle_charge = circle
        focused.draw()
        App.canvas.save_state_to_undo_stack("Set Charge")

    def on_mouse_click(self, x, y):
        self.increase_charge(True)

    def on_right_click(self, x, y):
        self.increase_charge(False)

    def on_mouse_double_click(self, x,y):
        self.on_mouse_click(x,y)


class MinusChargeTool(Tool):
    tips = {
        "on_init": "Left click to increase -ve charge; Right click to remove charge",
    }

    def __init__(self):
        Tool.__init__(self)
        self.show_status(self.tips["on_init"])

    def on_mouse_release(self, x, y):
        if not App.canvas.dragging:
            self.on_mouse_click(x,y)

    def decrease_charge(self, decrease):
        focused = App.canvas.focused_obj
        if not isinstance(focused, Atom):
            return
        charge = focused.charge-1 if decrease else 0
        circle = toolsettings['type'] == 'circled'
        # if type changed between normal and circled, do not change charge value
        if not (decrease and focused.charge and circle!=focused.circle_charge):
            focused.set_charge(charge)
        elif circle==focused.circle_charge:# nothing is changed
            return
        focused.circle_charge = circle
        focused.draw()
        App.canvas.save_state_to_undo_stack("Set Charge")

    def on_mouse_click(self, x, y):
        self.decrease_charge(True)

    def on_right_click(self, x, y):
        self.decrease_charge(False)

    def on_mouse_double_click(self, x,y):
        self.on_mouse_click(x,y)


class LonepairTool(Tool):
    tips = {
        "on_init": "Left Click to add Lone-pair; Right click to remove Lone-pair",
    }

    def __init__(self):
        Tool.__init__(self)
        self.show_status(self.tips["on_init"])

    def on_mouse_release(self, x, y):
        if not App.canvas.dragging:
            self.on_mouse_click(x,y)

    def increase_lonepair_count(self, change):
        focused = App.canvas.focused_obj
        if not isinstance(focused, Atom):
            return
        # if type changed between dotted and dashed, do not change lonepair number
        if focused.lonepairs and focused.lonepair_type!=toolsettings['type']:
            focused.lonepair_type = toolsettings['type']
            focused.draw()
            return
        count = max(focused.lonepairs+change, 0)
        if count != focused.lonepairs:
            focused.set_lonepairs(count)
            focused.lonepair_type = toolsettings['type']
            focused.draw()
            App.canvas.save_state_to_undo_stack("Set Lonepairs")

    def on_mouse_click(self, x, y):
        self.increase_lonepair_count(1)

    def on_right_click(self, x, y):
        self.increase_lonepair_count(-1)

    def on_mouse_double_click(self, x,y):
        self.on_mouse_click(x,y)



class RadicalTool(Tool):
    tips = {
        "on_init": "Left click to add or change radical; Right click to remove radical",
    }

    def __init__(self):
        Tool.__init__(self)
        self.show_status(self.tips["on_init"])

    def on_mouse_release(self, x, y):
        if not App.canvas.dragging:
            self.on_mouse_click(x,y)

    def add_radical(self, add):
        focused = App.canvas.focused_obj
        if not isinstance(focused, Atom):
            return
        if add:
            next_vals = {0:2, 2:3, 3:1, 1:2}
            radical = next_vals[focused.radical]
        else:
            radical = 0
        if radical != focused.radical:
            focused.set_radical(radical)
            focused.draw()
            App.canvas.save_state_to_undo_stack("Set Radical")

    def on_mouse_click(self, x, y):
        self.add_radical(True)

    def on_right_click(self, x, y):
        self.add_radical(False)

    def on_mouse_double_click(self, x,y):
        self.on_mouse_click(x,y)


# ---------------------------- END MARK TOOLS ---------------------------


class TextTool(Tool):
    tips = {
        "on_init": "Click on emply place to add text; Double click to Edit Text; Right click to deselect",
    }

    def __init__(self):
        Tool.__init__(self)
        self.selected = None
        self.selection_item = None
        self.new_text = None
        self.pressed_text = None
        # font info for new text object
        self.orig_font_info = [toolsettings['font_name'], toolsettings['font_size']]
        self.show_status(self.tips["on_init"])

    def on_mouse_press(self, x,y):
        if (focused := App.canvas.focused_obj) and isinstance(focused, Text):
            self.prev_pos = (x,y)
            self.pressed_text = focused

    def on_mouse_move(self, x,y):
        if not self.pressed_text or not App.canvas.dragging:
            return
        dx, dy = x-self.prev_pos[0], y-self.prev_pos[1]
        self.pressed_text.move_by(dx, dy)
        App.canvas.moveItemsBy(self.pressed_text.all_items, dx, dy)
        self.prev_pos = (x,y)
        if self.selected:# either dragging obj, or any other obj may be selected
            self.clearSelection()

    def on_mouse_release(self, x,y):
        if not App.canvas.dragging:
            self.on_mouse_click(x,y)
        self.pressed_text = None

    def on_mouse_click(self, x,y):
        self.clearSelection()
        if focused := App.canvas.focused_obj:
            if isinstance(focused, Text):
                self.select(focused)
        else:
            # clicked on empty place, create new text obj
            dlg = App.window.getTextEditor()
            #dlg.popupAt(x,y)
            dlg.exec()
            if text := dlg.getText():
                text_obj = Text()
                text_obj.text = text
                text_obj.set_pos(x,y)
                text_obj.font_name = self.orig_font_info[0]
                text_obj.font_size = self.orig_font_info[1]
                App.canvas.addObject(text_obj)
                text_obj.draw()
                self.select(text_obj)
                self.new_text = text_obj
                App.canvas.save_state_to_undo_stack("Add Text")

    def on_mouse_double_click(self, x,y):
        focused = App.canvas.focused_obj
        if not isinstance(focused, Text):
            return
        dlg = App.window.getTextEditor()
        dlg.setText(focused.text)
        #dlg.popupAt(x,y)
        dlg.exec()
        if (text := dlg.getText()) and text!=focused.text:
            focused.set_text(text)
            focused.draw()
            self.clearSelection()
            self.select(focused)
            App.canvas.save_state_to_undo_stack("Edit Text")

    def on_right_click(self, x,y):
        self.clearSelection()

    def select(self, text_obj):
        self.selected = text_obj
        self.selection_item = App.canvas.addRect(text_obj.bounding_box())
        # get font settings from selected text object, and set in settingsbar
        App.window.set_tool_property('font_name', text_obj.font_name)
        App.window.set_tool_property('font_size', text_obj.font_size)

    def clearSelection(self):
        if self.selection_item:
            App.canvas.removeItem(self.selection_item)
            self.selection_item = None
        self.selected = None
        # restore original font settings
        App.window.set_tool_property('font_name', self.orig_font_info[0])
        App.window.set_tool_property('font_size', self.orig_font_info[1])

    def on_property_change(self, key, val):
        if key in ("font_name", "font_size"):
            if self.selected:
                setattr(self.selected, key, val)
                self.selected.draw()
                # redraw selection after text size and boundary changed
                App.canvas.removeItem(self.selection_item)
                self.selection_item = App.canvas.addRect(self.selected.bounding_box())
            if not self.selected or self.selected == self.new_text:
                self.orig_font_info[["font_name", "font_size"].index(key)] = val

    def clear(self):
        self.clearSelection()

# ---------------------------- END TEXT TOOL ---------------------------


class ColorTool(SelectTool):

    def __init__(self):
        SelectTool.__init__(self)

    def on_mouse_press(self, x,y):
        SelectTool.on_mouse_press(self, x, y)

    def on_mouse_release(self, x,y):
        SelectTool.on_mouse_release(self, x,y)
        selected = App.canvas.selected_objs.copy()
        App.canvas.deselectAll()
        if selected:
            set_objects_color(selected, toolsettings['color'])
            App.canvas.save_state_to_undo_stack("Color Changed")

    def on_mouse_move(self, x,y):
        if not App.canvas.dragging:
            return
        # draws selection area
        SelectTool.on_mouse_move(self, x,y)

def set_objects_color(objs, color):
    for obj in objs:
        obj.color = color
    draw_objs_recursively(objs)


# ---------------------------- END COLOR TOOL ---------------------------


class BracketTool(Tool):

    def __init__(self):
        Tool.__init__(self)
        self.reset()

    def on_mouse_press(self, x,y):
        SelectTool.on_mouse_press(self, x, y)

    def on_mouse_release(self, x,y):
        App.canvas.save_state_to_undo_stack("Bracket Added")
        self.reset()

    def on_mouse_move(self, x,y):
        if not App.canvas.dragging:
            return
        if not self.bracket:
            self.bracket = Bracket(toolsettings['bracket_type'])
            App.canvas.addObject(self.bracket)
        rect = geo.rect_normalize(self.mouse_press_pos + (x,y))
        self.bracket.set_points([(rect[0], rect[1]), (rect[2], rect[3])])
        self.bracket.draw()

    def reset(self):
        self.bracket = None

# ---------------------------- END BRACKET TOOL ---------------------------



class ShapeTool(Tool):

    modes = ('Line', 'Rectangle', 'Ellipse')

    def __init__(self):
        Tool.__init__(self)
        self.init_subtool(toolsettings['subtool'])

    def init_subtool(self, name):
        self.subtool = globals()[name+'Tool']()
        self.subtool.parent = self

    def on_mouse_press(self, x,y):
        self.mouse_press_pos = (x,y)
        self.subtool.on_mouse_press(x,y)

    def on_mouse_move(self, x,y):
        self.subtool.on_mouse_move(x,y)

    def on_mouse_release(self, x,y):
        self.subtool.on_mouse_release(x,y)

    def on_mouse_click(self, x, y):
        pass

    def on_object_clicked(self, obj):
        """ called when different shape is clicked. then mode is changed
        to that shape and drag handles are shown """
        if obj.class_name in self.modes:
            App.window.set_tool_property('subtool', obj.class_name)
            self.on_property_change('subtool', obj.class_name)
            self.subtool.create_handles(obj)

    def clear(self):
        self.subtool.clear()

    def on_property_change(self, key, value):
        if key=='subtool':
            self.subtool.clear()
            # remove toolbar actions for subtool settings
            App.window.remove_settingsbar_actions(self.subtool.toolbar_actions)
            self.subtool.toolbar_actions.clear()
            # init new subtool
            self.init_subtool(value)



class LineTool:
    tips = {
        "on_init": "Press and drag to draw a Line",
    }
    template = [
        ["Label", "Width : ", None],
        ["DoubleSpinBox", 'line_width', (1.0, 20, 0.5)],
        ["Label", "Color : ", None],
        ["ColorButton", 'color', None],
        ["Label", "Fill : ", None],
        ["FillColorButton", 'fill', None],
    ]

    def __init__(self):
        self.reset()
        self.handles = {}
        App.window.showStatus(self.tips["on_init"])
        self.toolbar_actions = App.window.create_settingsbar_from_template(self.template)

    def reset(self):
        self.line = None # newly created
        self.dragging_handle = None
        self.mouse_press_pos = None

    def on_mouse_press(self, x,y):
        self.mouse_press_pos = (x,y)
        if (item:=App.canvas.item_at(x,y)) and item in self.handles:
            self.dragging_handle = item
            self.prev_pos = x,y

    def on_mouse_move(self, x,y):
        if not App.canvas.dragging:
            return
        if self.dragging_handle:
            line, i = self.handles[self.dragging_handle]
            px, py = line.points[i]
            dx, dy = x-self.prev_pos[0], y-self.prev_pos[1]
            line.points[i] = (px+dx, py+dy)
            line.draw()
            self.create_handles(line)# redraw handles
            self.dragging_handle = list(self.handles.keys())[i]
            self.prev_pos = x,y
            return
        # on mouse drag
        if not self.line:
            start = self.mouse_press_pos
            self.line = Line([start, (x,y)])
            self.line.line_width = toolsettings['line_width']
            self.line.color = toolsettings['color']
            App.canvas.addObject(self.line)

        self.line.points[-1] = (x,y)
        self.line.draw()

    def on_mouse_release(self, x, y):
        if not App.canvas.dragging:
            self.on_mouse_click(*self.mouse_press_pos)
            return
        if self.line:
            self.create_handles(self.line)
        self.reset()
        App.canvas.save_state_to_undo_stack("Add Line")

    def on_mouse_click(self, x,y):
        if focused:=App.canvas.focused_obj:
            if focused.class_name=="Line":
                self.create_handles(focused)
                return
            else:
                self.parent.on_object_clicked(focused)# switch mode to another shape
                return
        self.clear_handles()

    def create_handles(self, line):
        self.clear_handles()
        r = max(line.line_width, 3)
        for i,p in enumerate(line.points):
            handle_item = App.canvas.addEllipse([p[0]-r,p[1]-r,p[0]+r,p[1]+r],
                        color=Color.black, fill=Color.cyan)
            self.handles[handle_item] = [line, i]

    def clear_handles(self):
        for item in self.handles.keys():
            App.canvas.removeItem(item)
        self.handles = {}
        self.dragging_handle = None

    def clear(self):
        self.clear_handles()



class RectangleTool:
    tips = {
        "on_init": "Drag to draw a Rectangle; Hold Shift for Square",
    }
    template = [
        ["Label", "Width : ", None],
        ["DoubleSpinBox", 'line_width', (1.0, 20, 0.5)],
        ["Label", "Color : ", None],
        ["ColorButton", 'color', None],
        ["Label", "Fill : ", None],
        ["FillColorButton", 'fill', None],
        #["Label", "Opacity (%) : ", None],
        #["SpinBox", 'opacity', (20,100,10)],
    ]

    def __init__(self):
        self.reset()
        self.handles = {}
        App.window.showStatus(self.tips["on_init"])
        self.toolbar_actions = App.window.create_settingsbar_from_template(self.template)

    def reset(self):
        self.rect = None # newly created
        self.dragging_handle = None
        self.mouse_press_pos = None

    def on_mouse_press(self, x,y):
        self.mouse_press_pos = (x,y)
        if (item:=App.canvas.item_at(x,y)) and item in self.handles:
            self.dragging_handle = item
            self.prev_pos = x,y

    def on_mouse_move(self, x,y):
        if not App.canvas.dragging:
            return
        if self.dragging_handle:
            rect, i = self.handles[self.dragging_handle]
            if App.canvas.modifier_keys == set(["Shift"]):
                p1_x, p1_y = rect.points[i-1]
                w, h = x-p1_x, y-p1_y
                l = max(w,h)
                px, py = p1_x+l, p1_y+l
            else:
                px, py = rect.points[i]
                px, py = px+(x-self.prev_pos[0]), py+(y-self.prev_pos[1])
            rect.points[i] = (px, py)
            rect.draw()
            self.create_handles(rect)# redraw handles
            self.dragging_handle = list(self.handles.keys())[i]
            self.prev_pos = x,y
            return
        # on mouse drag
        if not self.rect:
            start = self.mouse_press_pos
            if geo.point_distance(start, (x,y)) < 6:
                return
            self.rect = Rectangle([start, (x,y)])
            self.rect.line_width = toolsettings['line_width']
            self.rect.color = toolsettings['color']
            self.rect.fill = toolsettings['fill']
            #if self.rect.fill and toolsettings['opacity']!=100:
            #    alpha = int(round(toolsettings['opacity']*255/100))
            #    self.rect.color += (alpha,)
            #    if self.rect.fill:
            #        self.rect.fill += (alpha,)
            App.canvas.addObject(self.rect)

        if App.canvas.modifier_keys == set(["Shift"]):
            p1_x, p1_y = self.rect.points[0]
            w, h = x-p1_x, y-p1_y
            l = max(abs(w),abs(h))
            w = -l if w<0 else l
            h = -l if h<0 else l
            x, y = p1_x+w, p1_y+h
        self.rect.points[-1] = (x,y)
        self.rect.draw()

    def on_mouse_release(self, x, y):
        if not App.canvas.dragging:
            self.on_mouse_click(*self.mouse_press_pos)
            return
        if self.rect:
            self.rect.normalize()
            self.create_handles(self.rect)
        # normalize rect
        if self.handles:
            rect, i = self.handles[list(self.handles.keys())[0]]
            rect.normalize()
            self.create_handles(rect)
        self.reset()
        App.canvas.save_state_to_undo_stack("Add Rectangle")

    def on_mouse_click(self, x,y):
        if focused:=App.canvas.focused_obj:
            if focused.class_name=="Rectangle":
                self.create_handles(focused)
                return
            else:
                self.parent.on_object_clicked(focused)# switch mode to another shape
                return
        self.clear_handles()

    def create_handles(self, rect):
        self.clear_handles()
        r = max(rect.line_width, 3)
        for i,p in enumerate(rect.points):
            handle_item = App.canvas.addEllipse([p[0]-r,p[1]-r,p[0]+r,p[1]+r],
                        color=Color.black, fill=Color.cyan)
            self.handles[handle_item] = [rect, i]

    def clear_handles(self):
        for item in self.handles.keys():
            App.canvas.removeItem(item)
        self.handles = {}
        self.dragging_handle = None

    def clear(self):
        self.clear_handles()



class EllipseTool:
    tips = {
        "on_init": "Drag to draw an Ellipse; Hold Shift for Circle",
    }
    template = [
        ["Label", "Width : ", None],
        ["DoubleSpinBox", 'line_width', (1.0, 20, 0.5)],
        ["Label", "Color : ", None],
        ["ColorButton", 'color', None],
        ["Label", "Fill : ", None],
        ["FillColorButton", 'fill', None],
    ]

    def __init__(self):
        self.reset()
        self.handles = {}
        App.window.showStatus(self.tips["on_init"])
        self.toolbar_actions = App.window.create_settingsbar_from_template(self.template)

    def reset(self):
        self.ellipse = None # newly created
        self.dragging_handle = None
        self.mouse_press_pos = None

    def on_mouse_press(self, x,y):
        self.mouse_press_pos = (x,y)
        if (item:=App.canvas.item_at(x,y)) and item in self.handles:
            self.dragging_handle = item
            self.prev_pos = x,y

    def on_mouse_move(self, x,y):
        if not App.canvas.dragging:
            return
        if self.dragging_handle:
            ellipse, i = self.handles[self.dragging_handle]
            if App.canvas.modifier_keys == set(["Shift"]):
                p1_x, p1_y = ellipse.points[i-1]
                w, h = x-p1_x, y-p1_y
                l = max(w,h)
                px, py = p1_x+l, p1_y+l
            else:
                px, py = ellipse.points[i]
                px, py = px+(x-self.prev_pos[0]), py+(y-self.prev_pos[1])
            ellipse.points[i] = (px, py)
            ellipse.draw()
            self.create_handles(ellipse)# redraw handles
            self.dragging_handle = list(self.handles.keys())[i]
            self.prev_pos = x,y
            return
        # on mouse drag
        if not self.ellipse:
            start = self.mouse_press_pos
            if geo.point_distance(start, (x,y)) < 6:
                return
            self.ellipse = Ellipse([start, (x,y)])
            self.ellipse.line_width = toolsettings['line_width']
            self.ellipse.color = toolsettings['color']
            self.ellipse.fill = toolsettings['fill']
            App.canvas.addObject(self.ellipse)

        if App.canvas.modifier_keys == set(["Shift"]):
            p1_x, p1_y = self.ellipse.points[0]
            w, h = x-p1_x, y-p1_y
            l = max(abs(w),abs(h))
            w = -l if w<0 else l
            h = -l if h<0 else l
            x, y = p1_x+w, p1_y+h
        self.ellipse.points[-1] = (x,y)
        self.ellipse.draw()

    def on_mouse_release(self, x, y):
        if not App.canvas.dragging:
            self.on_mouse_click(*self.mouse_press_pos)
            return
        if self.ellipse:
            self.ellipse.normalize()
            self.create_handles(self.ellipse)
        # normalize ellipse rect
        if self.handles:
            ellipse, i = self.handles[list(self.handles.keys())[0]]
            ellipse.normalize()
            self.create_handles(ellipse)
        self.reset()
        App.canvas.save_state_to_undo_stack("Add Ellipse")

    def on_mouse_click(self, x,y):
        if focused:=App.canvas.focused_obj:
            if focused.class_name=="Ellipse":
                self.create_handles(focused)
                return
            else:
                self.parent.on_object_clicked(focused)# switch mode to another shape
                return
        self.clear_handles()

    def create_handles(self, ellipse):
        self.clear_handles()
        r = max(ellipse.line_width, 3)
        for i,p in enumerate(ellipse.points):
            handle_item = App.canvas.addEllipse([p[0]-r,p[1]-r,p[0]+r,p[1]+r],
                        color=Color.black, fill=Color.cyan)
            self.handles[handle_item] = [ellipse, i]

    def clear_handles(self):
        for item in self.handles.keys():
            App.canvas.removeItem(item)
        self.handles = {}
        self.dragging_handle = None

    def clear(self):
        self.clear_handles()



class OrbitalTool:
    tips = {
        "on_init": "Click to draw Orbital; [Shift]+drag to resize; [Ctrl]+drag to rotate;",
    }
    template = [
        ["ButtonGroup", 'orbital_type',
            [('s', "s Orbital", "s-orbital"),
            ('p', "p Orbital", "p-orbital"),
            ('dxy', "d-xy Orbital", "dxy-orbital"),
            ('dz2', "d-z2 Orbital", "dz2-orbital")],
        ],
        ["Label", "Size : ", None],
        ["SpinBox", 'lobe_size', (6, 100, 2)],
    ]

    def __init__(self):
        self.reset()
        self.handles = {}
        App.window.showStatus(self.tips["on_init"])
        self.toolbar_actions = App.window.create_settingsbar_from_template(self.template)

    def reset(self):
        self.orbital = None
        self.mouse_press_pos = None
        self.mode = None

    def on_mouse_press(self, x,y):
        self.mouse_press_pos = (x,y)
        focused = App.canvas.focused_obj
        if focused and focused.class_name=="Orbital":
            if App.canvas.modifier_keys == set(["Shift"]):
                self.orbital = focused
                self.orbital_size = self.orbital.lobe_size
                self.mode = "resize"
            elif App.canvas.modifier_keys == set(["Ctrl"]):
                self.orbital = focused
                self.mode = "rotate"
        if not self.orbital:
            self.mode = "new"
            self.orbital = Orbital(toolsettings['orbital_type'])
            self.orbital.set_pos(x,y)
            if focused and focused.class_name=="Atom":
                self.orbital.set_pos(focused.x, focused.y)
            self.orbital.lobe_size = toolsettings['lobe_size']
            App.canvas.addObject(self.orbital)
            self.orbital.draw()


    def on_mouse_move(self, x,y):
        if not App.canvas.dragging:
            return
        if not self.orbital:
            return
        if self.mode=="resize":
            d1 = geo.point_distance(self.orbital.pos, self.mouse_press_pos)
            d2 = geo.point_distance(self.orbital.pos, (x,y))
            self.orbital.lobe_size = int(round(self.orbital_size * d2/d1))
            self.orbital.draw()
        elif self.mode in ("new", "rotate"):
            self.rotate_orbital(self.orbital, (x,y))


    def on_mouse_release(self, x, y):
        if self.mode:
            App.canvas.save_state_to_undo_stack(self.mode + " Orbital")
        self.orbital = None
        self.mode = None


    def rotate_orbital(self, orbital, mouse_pos):
        """ rotate the orbital towards the direction of mouse_pos """
        if geo.point_distance(orbital.pos, mouse_pos) > 0.4*orbital.lobe_size:
            angle = geo.line_get_angle_from_east(orbital.pos+mouse_pos)*180/PI
            angle = round(angle/15)*15 + 270 # +270 makes hollow lobe point towards cursor
            orbital.rotation = angle%360
            orbital.draw()

    def create_handles(self,orbital):
        pass

    def clear_handles(self):
        pass

    def clear(self):
        self.clear_handles()


# ---------------------------- END SHAPE TOOL ---------------------------





# --------------------------- For Creating GUI ------------------------

# get tool class from name
def tool_class(name):
    return globals()[name]


atomtools_template = [
    "C",  "N",  "O",  "F",
    "Si", "P",  "S",  "Cl",
    "H",  "B",  "Mg", "Br",
    "Li", "Na", "K",  "I"
]
grouptools_template = [
    "R", "Ph",
    "NO2", "CN",
    "CHO", "COOH",
    "CONH2", "COCH3",
    "COCl", "COBr",
    "OCH3", "OEt",
    "OAc", "SO3H",
    "OTs", "OBs",
]
# alphabetically sorted
group_smiles_dict = {
    "CHO": "C=O",
    "CN": "C#N",
    "COBr": "C(=O)Br",
    "COCH3": "C(=O)C",
    "COCl": "C(=O)Cl",
    "CONH2": "C(=O)N",
    "COOH": "C(O=)O",
    "NO2": "N(=O)O",
    "OAc": "OC(=O)C",
    "OBs": "OS(=O)(=O)C1=CC=C(Br)C=C1",
    "OCH3": "OC",
    "OEt": "OCC",
    "OTs": "OS(=O)(=O)C1=CC=C(C)C=C1",
    "Ph" : "C1=CC=CC=C1",
    "SO3H": "S(=O)(=O)O",
}


# required only once when main tool bar is created
tools_template = {
    # name         title          icon_name
    "MoveTool" :  ("Select/Move",     "move"),
    "RotateTool" : ("Rotate Molecule",  "rotate"),
    "ScaleTool" : ("Resize Objects",  "scale"),
    "AlignTool" : ("Align or Transform Molecule",  "align"),
    "StructureTool" : ("Draw Molecular Structure", "bond"),
    "ArrowPlusTool" : ("Plus and Arrow Tool", "plus-arrow"),
    "PlusChargeTool" : ("Increase +ve Charge", "charge-circledplus"),
    "MinusChargeTool" : ("Increase -ve Charge", "charge-circledminus"),
    "LonepairTool" : ("Add Lonepair", "lonepair"),
    "RadicalTool" : ("Add Radical", "radical"),
    "BracketTool" : ("Bracket Tool", "bracket-square"),
    "TextTool" : ("Write Text", "text"),
    "ShapeTool" : ("Draw shapes", "shapes"),
    "ColorTool" : ("Color Tool", "color"),
}

# ordered tools that appears on toolbar
toolbar_tools = ["MoveTool", "ScaleTool", "RotateTool", "AlignTool", "StructureTool",
    "PlusChargeTool", "MinusChargeTool", "LonepairTool",
    "RadicalTool", "ArrowPlusTool", "BracketTool", "TextTool", "ShapeTool", "ColorTool"
]

# in each settings mode, items will be shown in settings bar as same order as here.
# single quotes are used for settins keys and values, which makes easier to search
settings_template = {
    "StructureTool" : [# mode
        ["ButtonGroup", "bond_angle",# key/category
            # value   title         icon_name
            [('30', "30 degree", "angle-30"),
            ('15', "15 degree", "angle-15"),
            ('1', "1 degree", "angle-1"),
        ]],
        ["ButtonGroup", 'bond_type', [
            ('single', "Single Bond", "bond"),
            ('double', "Double Bond", "bond-double"),
            ('triple', "Triple Bond", "bond-triple"),
            ('delocalized', "Delocalized Bond", "bond-delocalized"),
            ('partial', "Partial Bond", "bond-partial"),
            ('hbond', "H-Bond", "bond-hydrogen"),
            ('coordinate', "Coordinate Bond", "bond-coordinate"),
            ('E_or_Z', "Cis or Trans Bond", "bond-EZ"),
            ('wavy', "Wavy (Up or Down) Bond", "bond-wavy"),
            ('wedge', "Solid Wedge Bond", "bond-wedge"),
            ('hashed_wedge', "Hashed Wedge Bond", "bond-hashed-wedge"),
            ('bold', "Bold (Above) Bond", "bond-bold"),
            ('hashed', "Hashed (Below) Bond", "bond-hashed"),
            ('bold2', "Bold Double Bond", "bond-bold2"),
            ('1_or_2', "Single or Double", "bond-SD"),
            ('1_or_a', "Single or Aromatic", "bond-SA"),
            ('2_or_a', "Double or Aromatic", "bond-DA"),
            ('any', "Any Bond", "bond-any"),
        ]],
        ["ButtonGroup", 'mode', [
            ('chain', "Draw Chain of varying size", "variable-chain"),
            ('ring', "Draw Ring of varying size", "variable-ring"),
        ]],
    ],
    "MoveTool" : [
        ["ButtonGroup", 'selection_mode',
            [('rectangular', "Rectangular Selection", "select-rectangular"),
            ('lasso', "Lasso Selection", "select-lasso"),
        ]],
        ["Button", "action", ("Duplicate", "duplicate")],
        ["Button", "action", ("Convert to Aromatic Form", "benzene-aromatic")],
    ],
    "ScaleTool" : [
        ["ButtonGroup", 'selection_mode',
            [('rectangular', "Rectangular Selection", "select-rectangular"),
            ('lasso', "Lasso Selection", "select-lasso"),
        ]],
    ],
    "RotateTool" : [
        ["ButtonGroup", 'rotation_type',
            [('2d', "2D Rotation", "rotate"),
            ('3d', "3D Rotation", "rotate3d"),
        ]]
    ],
    "AlignTool" : [
        ["ButtonGroup", 'mode', [
            ('horizontal_align', "Horizontal Align", "align-horizontal"),
            ('vertical_align', "Vertical Align", "align-vertical"),
            ('mirror', "Mirror", "transform-mirror"),
            ('inversion', "Inversion", "transform-inversion"),
            ('freerotation', "180° freerotation", "transform-freerotation"),
        ]]
    ],
    "PlusChargeTool" : [
        ["ButtonGroup", 'type',
            [('normal', "Normal", "charge-plus"),
            ('circled', "Circled", "charge-circledplus"),
        ]]
    ],
    "MinusChargeTool" : [
        ["ButtonGroup", 'type',
            [('normal', "Normal", "charge-minus"),
            ('circled', "Circled", "charge-circledminus"),
        ]]
    ],
    "LonepairTool" : [
        ["ButtonGroup", 'type',
            [('dots', "Dotted Lonepair", "lonepair"),
            ('dash', "Dashed Lonepair", "charge-minus"),
        ]]
    ],
    "RadicalTool" : [
    ],
    "ArrowPlusTool" : [
        ["ButtonGroup", 'angle',
            [('15', "15 degree", "angle-15"),
            ('1', "1 degree", "angle-1")],
        ],
        ["ButtonGroup", 'arrow_type',
            [('normal', "Normal", "arrow"),
            ('resonance', "Resonance", "arrow-resonance"),
            ('reversible', "Reversible", "arrow-reversible"),
            ('equilibrium', "Equilibrium", "arrow-equilibrium"),
            ('unbal_eqm', "Unbalanced Equilibrium", "arrow-unbalanced-eqm"),
            ('hollow', "Hollow", "arrow-hollow"),
            ('retrosynthetic', "Retrosynthetic", "arrow-retrosynthetic"),
            ('dashed', "Dashed (Theoretical Step)", "arrow-dashed"),
            ('crossed', "No Reaction (Crossed)", "arrow-crossed"),
            ('hashed', "No Reaction (Hashed)", "arrow-hashed"),
            ('harpoon_l', "Harpoon (Left)", "arrow-harpoon-left"),
            ('harpoon_r', "Harpoon (Right)", "arrow-harpoon-right"),
            ('circular', "Circular", "arrow-circular"),
            ('electron_flow', "Electron Pair Shift", "arrow-electron-shift"),
            ('fishhook', "Fishhook - Single electron shift", "arrow-fishhook"),
        ]],
    ],
    "BracketTool" : [
        ["ButtonGroup", 'bracket_type',
            [('square', "Square Bracket", "bracket-square"),
            ('curly', "Curly Bracket", "bracket-curly"),
            ('round', "Round Bracket", "bracket-round"),
        ]]
    ],
    "TextTool" : [
        ["Label", "Font : ", None],
        ["FontComboBox", 'font_name', []],
        ["Label", "Size : ", None],
        ["SpinBox", 'font_size', (6, 72, 2)],
    ],
    "ShapeTool" : [
        ["ButtonGroup", 'subtool',
            [('Line', "Line", "bond"),
            ('Rectangle', "Rectangle", "rect"),
            ('Ellipse', "Ellipse", "ellipse"),
            ('Orbital', "Orbital", "p-orbital"),
        ]],
    ],
    "ColorTool" : [
        ["ButtonGroup", 'selection_mode',
            [('rectangular', "Rectangular Selection", "select-rectangular"),
            ('lasso', "Lasso Selection", "select-lasso"),
        ]],
        ["PaletteWidget", 'color', []],
    ],
}

# tool settings manager
class ToolSettings:
    def __init__(self):
        self._dict = { # initialize with default values
            "MoveTool" : {'selection_mode': 'rectangular'},
            "ScaleTool" : {'selection_mode': 'rectangular'},
            "RotateTool" : {'rotation_type': '2d'},
            "AlignTool" : {'mode': 'horizontal_align'},# mode is atom, group or template
            "StructureTool" :  {'mode': 'atom', 'bond_angle': '30', 'bond_type': 'single', 'structure': 'C'},
            "ArrowPlusTool" : {'angle': '15', 'arrow_type':'normal'},
            "PlusChargeTool" : {'type': 'normal'},
            "MinusChargeTool" : {'type': 'normal'},
            "LonepairTool" : {'type': 'dots'},
            "TextTool" : {'font_name': 'Sans Serif', 'font_size': Settings.text_size},
            "ShapeTool" : {'subtool': 'Rectangle', 'line_width': 2, 'color': (0,0,0),
                            'fill': None,
                            'orbital_type': 'p', 'lobe_size': Settings.bond_length},
            "ColorTool" : {'color': (240,2,17), 'selection_mode': 'rectangular'},
            "BracketTool" : {'bracket_type': 'square'},
        }
        self._scope = "StructureTool"

    def setScope(self, scope):
        self._scope = scope

    def getValue(self, scope, key):
        return self._dict[scope][key]

    def setValue(self, scope, key, value):
        self._dict[scope][key] = value

    def __getitem__(self, key):
        return self._dict[self._scope][key]

    def __setitem__(self, key, value):
        self._dict[self._scope][key] = value

    def __delitem__(self, key):
        del self._dict[key]

# global tool settings container
toolsettings = ToolSettings()


# --- Peptide / Ester Condensation Helper for MoveTool ---
def _try_condense_overlapping_groups(moved_objs, all_mols):
    import math
    from app_data import Settings
    try:
        from bond import Bond
    except Exception:
        Bond = None

    moved_atoms = []
    for obj in moved_objs:
        if hasattr(obj, "atoms"):
            moved_atoms.extend(obj.atoms)
        elif hasattr(obj, "symbol") and hasattr(obj, "molecule"):
            moved_atoms.append(obj)
    moved_set = set(moved_atoms)
    if not moved_set:
        return False

    static_atoms = []
    for m in all_mols:
        for a in getattr(m, "atoms", []):
            if a not in moved_set:
                static_atoms.append(a)
    if not static_atoms:
        return False

    def _is_carbonyl_c(atom):
        if getattr(atom, "symbol", "") != "C":
            return False
        for b in getattr(atom, "bonds", []):
            other = b.atom2 if b.atom1 is atom else b.atom1
            if getattr(other, "symbol", "") == "O" and getattr(b, "order", 1) == 2:
                return True
        return False

    def _carboxyl_carbonyl(oh_atom):
        if getattr(oh_atom, "symbol", "") != "O":
            return None
        heavy_nbrs = [
            (b.atom2 if b.atom1 is oh_atom else b.atom1, b)
            for b in getattr(oh_atom, "bonds", [])
            if getattr((b.atom2 if b.atom1 is oh_atom else b.atom1), "symbol", "") != "H"
        ]
        if len(heavy_nbrs) != 1:
            return None
        c_atom, c_bond = heavy_nbrs[0]
        if getattr(c_bond, "order", 1) == 1 and _is_carbonyl_c(c_atom):
            return c_atom
        return None

    def _is_terminal_amine_or_alcohol(atom):
        sym = getattr(atom, "symbol", "")
        if sym not in ("N", "O"):
            return False
        heavy_nbrs = [
            (b.atom2 if b.atom1 is atom else b.atom1, b)
            for b in getattr(atom, "bonds", [])
            if getattr((b.atom2 if b.atom1 is atom else b.atom1), "symbol", "") != "H"
        ]
        if sym == "N" and len(heavy_nbrs) in (1, 2):
            return all(getattr(b, "order", 1) == 1 for _, b in heavy_nbrs)
        if sym == "O" and len(heavy_nbrs) == 1:
            return getattr(heavy_nbrs[0][1], "order", 1) == 1
        return False

    thresh = getattr(Settings, "bond_length", 30) * 0.65
    best_pair = None
    best_dist = thresh
    for ma in moved_atoms:
        for sa in static_atoms:
            d = math.hypot(ma.x - sa.x, ma.y - sa.y)
            if d < best_dist:
                c1 = _carboxyl_carbonyl(ma)
                c2 = _carboxyl_carbonyl(sa)
                if c1 is not None and _is_terminal_amine_or_alcohol(sa):
                    best_dist = d
                    best_pair = (ma, c1, sa)
                elif c2 is not None and _is_terminal_amine_or_alcohol(ma):
                    best_dist = d
                    best_pair = (sa, c2, ma)

    if best_pair is None:
        return False

    oh_atom, c_atom, nuc_atom = best_pair
    mol_c = c_atom.molecule
    mol_nuc = nuc_atom.molecule
    if mol_c is None or mol_nuc is None:
        return False

    # Position nucleophile (N or O) at the departing -OH coordinates for clean geometry
    dx = oh_atom.x - nuc_atom.x
    dy = oh_atom.y - nuc_atom.y
    for a in getattr(mol_nuc, "atoms", []):
        a.x += dx
        a.y += dy

    # Remove departing -OH oxygen and any explicit hydrogens attached to it
    for b in list(getattr(oh_atom, "bonds", [])):
        nbr = b.atom2 if b.atom1 is oh_atom else b.atom1
        if getattr(nbr, "symbol", "") == "H":
            if hasattr(mol_c, "del_atom"):
                mol_c.del_atom(nbr)
    if hasattr(mol_c, "del_atom"):
        mol_c.del_atom(oh_atom)
    elif oh_atom in mol_c.atoms:
        mol_c.atoms.remove(oh_atom)
    oh_atom.molecule = None
    try:
        from app_data import App
        if getattr(App, 'canvas', None) and hasattr(App.canvas, 'deselect_all'):
            App.canvas.deselect_all()
    except Exception:
        pass

    # Merge molecules into mol_c if separate
    if mol_nuc is not mol_c:
        for a in list(getattr(mol_nuc, "atoms", [])):
            a.molecule = mol_c
            if a not in mol_c.atoms:
                mol_c.atoms.append(a)
        for b in list(getattr(mol_nuc, "bonds", [])):
            b.molecule = mol_c
            if b not in mol_c.bonds:
                mol_c.bonds.append(b)
        canvas = getattr(mol_c, "canvas", None)
        if canvas is not None and mol_nuc in getattr(canvas, "objects", []):
            canvas.objects.remove(mol_nuc)

    # Create C-N peptide/amide bond or C-O ester bond
    if hasattr(mol_c, "add_bond"):
        mol_c.add_bond(c_atom, nuc_atom, order=1)
    elif Bond is not None:
        new_b = Bond(c_atom, nuc_atom)
        new_b.molecule = mol_c
        mol_c.bonds.append(new_b)
        c_atom.bonds.append(new_b)
        nuc_atom.bonds.append(new_b)

    try:
        from tool_helpers import draw_recursively
        draw_recursively(mol_c)
    except Exception:
        pass
    return True
# --- End Condensation Helper ---



# --- Esc Key Cancel Drag / Floating Mode -> Select/Move ---
def _activate_select_move_tool():
    try:
        from app_data import App
        win = getattr(App, "window", None)
        canvas = getattr(App, "canvas", None)
        tool = getattr(App, "tool", None)
        if canvas is not None:
            canvas.dragging = False
            canvas.mouse_pressed = False
        if tool is not None:
            tool.clear()
            subtool = getattr(tool, "subtool", None)
            if subtool is not None:
                subtool.clear()
                if getattr(subtool, "floater", None) is not None:
                    subtool.floater = None
        if win is not None and hasattr(win, "selectToolByName"):
            win.selectToolByName("MoveTool")
    except Exception:
        pass
# --- End Esc Key Helper ---

