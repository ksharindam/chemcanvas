# -*- coding: utf-8 -*-
# Standard Edit menu actions (Cut, Copy, Paste, Duplicate, Delete, Select All, Invert, Deselect)
from PyQt6.QtWidgets import QApplication
from app_data import App
from atom import Atom
from bond import Bond
from molecule import Molecule
from delocalization import Delocalization
from common import bbox_of_bboxes
from tool_helpers import move_objs, draw_objs_recursively
from tools import delete_objects, get_selection_formula_info

_CLIPBOARD_MOLS = []
_PASTE_COUNT = 0


def _clone_selection_to_detached_mols(selected_objs):
    objects = set(selected_objs)
    bonds = [o for o in objects if isinstance(o, Bond)]
    atoms = set(o for o in objects if isinstance(o, Atom))
    for bond in bonds:
        atoms |= set(bond.atoms)
    for obj in objects:
        if isinstance(obj, Molecule):
            atoms.update(obj.atoms)
            bonds.extend([b for b in obj.bonds if b not in bonds])
    if not atoms:
        return []

    bond_set = set(bonds)
    for a in atoms:
        for b in a.bonds:
            if b.atom1 in atoms and b.atom2 in atoms:
                bond_set.add(b)
    bonds = list(bond_set)

    mols = set(atom.molecule for atom in atoms if atom.molecule is not None)
    obj_map = {}
    cloned_mols = []
    for mol in mols:
        new_mol = Molecule()
        obj_map[mol.id] = new_mol
        cloned_mols.append(new_mol)

    for atom in atoms:
        new_atom = atom.copy()
        obj_map[atom.molecule.id].add_atom(new_atom)
        obj_map[atom.id] = new_atom

    for bond in bonds:
        if bond.atom1.id in obj_map and bond.atom2.id in obj_map:
            new_bond = bond.copy()
            new_bond.connect_atoms(obj_map[bond.atom1.id], obj_map[bond.atom2.id])
            obj_map[bond.molecule.id].add_bond(new_bond)

    for mol in mols:
        for deloc in getattr(mol, "delocalizations", []):
            if all(a.id in obj_map for a in deloc.atoms):
                new_atoms = [obj_map[a.id] for a in deloc.atoms]
                obj_map[mol.id].add_delocalization(Delocalization(new_atoms))

    return [m for m in cloned_mols if m.atoms]


def update_selection_status(canvas):
    if not App.window:
        return
    if canvas.selected_objs:
        info = get_selection_formula_info(canvas.selected_objs)
        tip = "Drag selected objects to move them"
        msg = f"{tip}   |   {info}" if info else tip
        App.window.showStatus(msg)
    else:
        App.window.clearStatus()


def edit_copy(canvas=None):
    global _CLIPBOARD_MOLS, _PASTE_COUNT
    canvas = canvas or App.canvas
    if not canvas or not canvas.selected_objs:
        if App.window:
            App.window.showStatus("Nothing selected to copy")
        return False
    cloned = _clone_selection_to_detached_mols(canvas.selected_objs)
    if not cloned:
        if App.window:
            App.window.showStatus("Select atoms, bonds, or molecules to copy")
        return False
    _CLIPBOARD_MOLS = cloned
    _PASTE_COUNT = 0
    try:
        from fileformat_smiles import Smiles
        smiles_list = [Smiles().get_smiles(m) for m in cloned]
        smiles_str = ".".join([s for s in smiles_list if s])
        if smiles_str:
            QApplication.clipboard().setText(smiles_str)
    except Exception:
        pass
    if App.window:
        App.window.showStatus("Copied selection to clipboard")
    return True


def edit_cut(canvas=None):
    canvas = canvas or App.canvas
    if not edit_copy(canvas):
        return False
    delete_objects(canvas.selected_objs)
    canvas.deselectAll()
    canvas.save_state_to_undo_stack("Cut")
    if App.window:
        App.window.showStatus("Cut selection to clipboard")
    return True


def edit_paste(canvas=None):
    global _PASTE_COUNT
    canvas = canvas or App.canvas
    if not canvas or not _CLIPBOARD_MOLS:
        if App.window:
            App.window.showStatus("Clipboard is empty")
        return False
    if App.tool:
        App.tool.clear()
    fresh_mols = _clone_selection_to_detached_mols(_CLIPBOARD_MOLS)
    if not fresh_mols:
        return False

    _PASTE_COUNT += 1
    for mol in fresh_mols:
        canvas.addObject(mol)

    all_atoms = [a for m in fresh_mols for a in m.atoms]
    all_bonds = [b for m in fresh_mols for b in m.bonds]
    bboxes = [a.bounding_box() for a in all_atoms if a.x is not None]
    if bboxes:
        bbox = bbox_of_bboxes(bboxes)
        w, h = max(10.0, bbox[2] - bbox[0]), max(10.0, bbox[3] - bbox[1])
        x, y = canvas.find_place_for_obj_size(w, h)
        move_objs(fresh_mols, x - bbox[0], y - bbox[1])

    draw_objs_recursively(fresh_mols)
    canvas.redraw_dirty_objects()
    canvas.deselectAll()
    for a in all_atoms:
        canvas.selectObject(a)
    for b in all_bonds:
        canvas.selectObject(b)
    canvas.save_state_to_undo_stack("Paste")
    if App.window:
        App.window.selectToolByName("MoveTool")
    update_selection_status(canvas)
    return True


def edit_duplicate(canvas=None):
    canvas = canvas or App.canvas
    if not canvas or not canvas.selected_objs:
        if App.window:
            App.window.showStatus("Select objects to duplicate first")
        return False
    saved = list(_CLIPBOARD_MOLS)
    ok = edit_copy(canvas) and edit_paste(canvas)
    _CLIPBOARD_MOLS[:] = saved
    return ok


def edit_delete(canvas=None):
    canvas = canvas or App.canvas
    if not canvas or not canvas.selected_objs:
        return False
    delete_objects(canvas.selected_objs)
    canvas.deselectAll()
    canvas.save_state_to_undo_stack("Delete Selected")
    update_selection_status(canvas)
    if len(canvas.objects) == 0 and App.window:
        App.window.selectToolByName("StructureTool")
    return True


def edit_select_all(canvas=None):
    canvas = canvas or App.canvas
    if not canvas:
        return
    if App.window:
        App.window.selectToolByName("MoveTool")
    canvas.selectAll()
    update_selection_status(canvas)


def edit_invert_selection(canvas=None):
    canvas = canvas or App.canvas
    if not canvas:
        return
    if App.window:
        App.window.selectToolByName("MoveTool")
    gfx_items = set(canvas.items())
    all_selectable = set(itm.object for itm in gfx_items & canvas.focusable_items)
    currently_selected = set(canvas.selected_objs)
    canvas.deselectAll()
    for obj in all_selectable - currently_selected:
        canvas.selectObject(obj)
    update_selection_status(canvas)


def edit_deselect_all(canvas=None):
    canvas = canvas or App.canvas
    if not canvas:
        return
    canvas.deselectAll()
    update_selection_status(canvas)
