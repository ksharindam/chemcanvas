# -*- coding: utf-8 -*-
# Standard 2D chemistry explicit hydrogen and aromaticity display helpers for ChemCanvas
from math import sin, cos, atan2, radians, pi as PI
import geometry as geo
from app_data import Settings, auto_hydrogen_elements
from atom import Atom
from bond import Bond
from molecule import Molecule
from delocalization import Delocalization
from tool_helpers import (
    calc_average_bond_length,
    draw_objs_recursively,
    find_aromatic_rings_in_molecule,
)


def _normalize_angle(a):
    while a <= -PI:
        a += 2 * PI
    while a > PI:
        a -= 2 * PI
    return a


def _get_h_angles(atom, h_count):
    neighbors = [n for n in atom.neighbors if n.x is not None and n.y is not None]
    if not neighbors:
        if h_count == 1:
            return [0.0]
        if h_count == 2:
            return [-radians(30), -radians(150)]
        if h_count == 3:
            return [radians(90), -radians(30), -radians(150)]
        return [0.0, radians(90), PI, -radians(90)][:h_count]

    in_angles = [atan2(nb.y - atom.y, nb.x - atom.x) for nb in neighbors]

    if len(in_angles) == 1:
        out_angle = _normalize_angle(in_angles[0] + PI)
        if h_count == 1:
            return [out_angle]
        if h_count == 2:
            return [out_angle - radians(60), out_angle + radians(60)]
        if h_count >= 3:
            # Standard chemical drawing cross/T layout for -CH3 / -NH3+
            return [out_angle - PI / 2, out_angle, out_angle + PI / 2][:h_count]

    if len(in_angles) == 2:
        a1, a2 = in_angles[0], in_angles[1]
        # Bisect the larger angle so H atoms point outward from rings and bent chains
        diff = _normalize_angle(a2 - a1)
        mid = _normalize_angle(a1 + diff / 2.0)
        out_angle = _normalize_angle(mid + PI) if abs(diff) < PI else mid
        if h_count == 1:
            return [out_angle]
        if h_count == 2:
            return [out_angle - radians(30), out_angle + radians(30)]
        return [out_angle + (i - (h_count - 1) / 2.0) * radians(35) for i in range(h_count)]

    # 3+ heavy neighbors: place H atoms in the largest open angular gap
    angles = [geo.line_get_angle_from_east([atom.x, atom.y, at.x, at.y]) for at in neighbors]
    angles.append(2 * PI + min(angles))
    angles.sort(reverse=True)
    best_gap = -1.0
    best_mid = 0.0
    for i in range(len(angles) - 1):
        gap = angles[i] - angles[i + 1]
        if gap > best_gap:
            best_gap = gap
            best_mid = (angles[i] + angles[i + 1]) / 2.0
    if h_count == 1:
        return [best_mid]
    span = min(best_gap * 0.6, radians(60))
    return [best_mid + (i - (h_count - 1) / 2.0) * (span / max(1, h_count - 1)) for i in range(h_count)]


def get_selected_molecules(canvas):
    """Return unique Molecule instances containing any currently selected object."""
    selected = getattr(canvas, "selected_objs", []) or []
    mols = []
    seen = set()
    for obj in selected:
        mol = None
        if isinstance(obj, Molecule):
            mol = obj
        elif hasattr(obj, "molecule") and isinstance(obj.molecule, Molecule):
            mol = obj.molecule
        if mol is not None and mol not in seen:
            seen.add(mol)
            mols.append(mol)
    return mols


def _resolve_target_molecules_and_atoms(canvas, selected_only=True):
    selected = getattr(canvas, "selected_objs", []) or []
    target_mols = set()
    target_atoms = set()
    for obj in selected:
        if isinstance(obj, Molecule):
            target_mols.add(obj)
            target_atoms.update(obj.atoms)
        elif isinstance(obj, Atom):
            if obj.molecule:
                target_mols.add(obj.molecule)
            target_atoms.add(obj)
        elif isinstance(obj, Bond):
            if obj.molecule:
                target_mols.add(obj.molecule)
            target_atoms.add(obj.atom1)
            target_atoms.add(obj.atom2)
    if not target_mols and not selected_only:
        for obj in canvas.objects:
            if isinstance(obj, Molecule):
                target_mols.add(obj)
                target_atoms.update(obj.atoms)
    return target_mols, target_atoms


def _normalize_h_mode(mode):
    mapping = {
        "Show All": "All",
        "All": "All",
        "Show Polar": "Polar",
        "Polar": "Polar",
        "Hide Hydrogens": "None",
        "None": "None",
    }
    return mapping.get(mode, "None")


def apply_hydrogen_display_mode(canvas, mode, selected_only=True, target_molecules=None, record_undo=True):
    """Add or remove explicit H atoms/bonds on targeted molecules (selected only by default)."""
    norm_mode = _normalize_h_mode(mode)
    if target_molecules is not None:
        target_mols = set(target_molecules)
        target_atoms = {a for m in target_mols for a in m.atoms}
    else:
        target_mols, target_atoms = _resolve_target_molecules_and_atoms(canvas, selected_only=selected_only)

    if not target_mols:
        return False

    changed = False
    for mol in list(target_mols):
        mol.show_hydrogen = norm_mode
        # 1. Remove existing explicit hydrogens on targeted atoms first
        existing_hs = [
            a for a in list(mol.atoms)
            if a.symbol == "H" and len(a.neighbors) == 1
            and a.neighbors[0].symbol in auto_hydrogen_elements
            and (a in target_atoms or a.neighbors[0] in target_atoms)
        ]
        touched_parents = set()
        for h_atom in existing_hs:
            parent = h_atom.neighbors[0]
            touched_parents.add(parent)
            bond = h_atom.neighbor_edges[0]
            bond.disconnect_atoms()
            bond.delete_from_canvas()
            mol.remove_bond(bond)
            h_atom.delete_from_canvas()
            mol.remove_atom(h_atom)
            changed = True

        for p in touched_parents:
            p.auto_hydrogens = True
            p.update_occupied_valency()
            p._update_hydrogens()
            p.update_visibility()

        # 2. If All or Polar, create explicit H atoms with C-H / X-H bonds
        if norm_mode in ("All", "Polar"):
            heavy_bonds = [b for b in mol.bonds if b.atom1.symbol != "H" and b.atom2.symbol != "H"]
            bond_len = calc_average_bond_length(heavy_bonds) if heavy_bonds else Settings.bond_length
            h_bond_len = bond_len * 0.85

            candidates = [
                a for a in list(mol.atoms)
                if a in target_atoms and not a.is_group and a.symbol != "H" and a.hydrogens > 0
            ]
            for atom in candidates:
                if norm_mode == "Polar" and atom.symbol == "C":
                    continue
                h_count = int(atom.hydrogens)
                angles = _get_h_angles(atom, h_count)
                for ang in angles:
                    h_atom = mol.new_atom("H")
                    h_atom.x = atom.x + h_bond_len * cos(ang)
                    h_atom.y = atom.y + h_bond_len * sin(ang)
                    h_atom.z = getattr(atom, "z", 0) or 0
                    h_atom.show_symbol = True
                    h_atom.auto_hydrogens = False
                    h_atom.hydrogens = 0
                    bond = mol.new_bond()
                    bond.connect_atoms(atom, h_atom)
                atom.update_occupied_valency()
                atom._update_hydrogens()
                atom.update_visibility()
                changed = True

        draw_objs_recursively([mol])

    if changed and record_undo:
        canvas.save_state_to_undo_stack(f"Show Hydrogen: {norm_mode}")
    return changed


def apply_aromaticity_display_mode(canvas, show_aromatic, selected_only=True, target_molecules=None, record_undo=True):
    """Toggle aromatic circle vs. localized Kekule double bonds on targeted molecules."""
    if target_molecules is not None:
        mols = list(target_molecules)
    elif selected_only:
        mols = get_selected_molecules(canvas)
    else:
        mols = [o for o in canvas.objects if isinstance(o, Molecule)]

    if not mols:
        return False

    changed = False
    for mol in mols:
        mol.show_aromaticity = bool(show_aromatic)
        if show_aromatic:
            # Convert Huckel aromatic rings into delocalized ring circles
            aromatic_rings = find_aromatic_rings_in_molecule(mol)
            for ring in aromatic_rings:
                mol.add_delocalization(Delocalization(ring + [ring[0]]))
            if aromatic_rings:
                changed = True
                mol.mark_dirty()
        else:
            # Revert delocalized ring circles back to alternating single/double Kekule bonds
            if mol.delocalizations:
                for deloc in list(mol.delocalizations):
                    mol.destroy_delocalization(deloc)
                mol.localize_aromatic_bonds()
                for b in mol.bonds:
                    b.mark_dirty()
                changed = True
                mol.mark_dirty()

    if changed:
        canvas.redraw_dirty_objects()
        if record_undo:
            label = "Show Aromaticity" if show_aromatic else "Hide Aromaticity"
            canvas.save_state_to_undo_stack(label)
    return changed
