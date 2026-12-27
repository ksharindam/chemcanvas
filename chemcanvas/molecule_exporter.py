# -*- coding: utf-8 -*-
# Export Selected Molecule(s) to Common Molecular File Formats for ChemCanvas
# Formats: .mol, .sdf, .pdb, .mol2, .xyz (placed directly under Export Image in File menu)
import os
import math
import random
import subprocess
import tempfile
from collections import defaultdict

try:
    from PyQt6.QtWidgets import QFileDialog, QMessageBox
    from PyQt6.QtGui import QAction
    _IS_QT6 = True
except ImportError:
    try:
        from PyQt5.QtWidgets import QFileDialog, QMessageBox, QAction
        _IS_QT6 = False
    except ImportError:
        from PySide6.QtWidgets import QFileDialog, QMessageBox
        from PySide6.QtGui import QAction
        _IS_QT6 = True

from app_data import App, Settings
from molecule import Molecule

try:
    from rdkit import Chem
    from rdkit.Chem import AllChem
    HAS_RDKIT = True
except Exception:
    HAS_RDKIT = False

try:
    from molecule_calculator import compute_molecule_properties
    HAS_CALC = True
except Exception:
    HAS_CALC = False

COVALENT_RADII = {
    'H': 0.31, 'D': 0.31, 'B': 0.84, 'C': 0.76, 'N': 0.71, 'O': 0.66, 'F': 0.57,
    'Si': 1.11, 'P': 1.07, 'S': 1.05, 'Cl': 1.02, 'Br': 1.20, 'I': 1.39,
}

STD_VALENCE = {
    'H': 1, 'D': 1, 'B': 3, 'C': 4, 'N': 3, 'O': 2, 'F': 1,
    'Si': 4, 'P': 3, 'S': 2, 'Cl': 1, 'Br': 1, 'I': 1,
}


def _get_target_molecules(canvas):
    mols = []
    seen = set()
    for obj in getattr(canvas, 'selected_objs', []):
        m = obj if isinstance(obj, Molecule) else getattr(obj, 'molecule', None)
        if isinstance(m, Molecule) and id(m) not in seen:
            seen.add(id(m))
            mols.append(m)
    if not mols:
        for obj in canvas.items():
            m = getattr(obj, 'data_obj', None)
            if isinstance(m, Molecule) and id(m) not in seen:
                seen.add(id(m))
                mols.append(m)
    return mols


def _get_bond_stereo_int(b):
    for attr in ('type', 'style', 'bond_type', 'stereo'):
        val = getattr(b, attr, None)
        if isinstance(val, str):
            low = val.lower()
            if 'wedge' in low or 'up' in low or 'bold' in low:
                return 1
            if 'hash' in low or 'dash' in low or 'down' in low:
                return 6
    return 0


def _extract_2d_graph(mol):
    bond_len = max(1e-3, float(getattr(Settings, 'bond_length', 30.0)))
    scale = 1.54 / bond_len
    atoms = [a for a in mol.atoms]
    if not atoms:
        return [], []
    cx = sum(a.x for a in atoms) / len(atoms)
    cy = sum(a.y for a in atoms) / len(atoms)

    atom_records = []
    idx_map = {}
    for a in atoms:
        sym = getattr(a, 'symbol', 'C')
        if sym not in COVALENT_RADII and len(sym) > 2:
            sym = 'C'
        x = (a.x - cx) * scale
        y = -(a.y - cy) * scale
        z = float(getattr(a, 'z', 0.0)) * scale
        chg = int(getattr(a, 'charge', 0))
        idx_map[a] = len(atom_records) + 1
        atom_records.append([sym, x, y, z, chg])

    bond_records = []
    for b in mol.bonds:
        if b.atom1 in idx_map and b.atom2 in idx_map:
            i1 = idx_map[b.atom1]
            i2 = idx_map[b.atom2]
            order = int(getattr(b, 'order', 1))
            if order not in (1, 2, 3, 4):
                order = 1
            stereo = _get_bond_stereo_int(b)
            bond_records.append((i1, i2, order, stereo))

    return atom_records, bond_records


def _mol_to_v2000_block(mol, title="ChemCanvas_Mol"):
    atom_recs, bond_recs = _extract_2d_graph(mol)
    lines = [
        title,
        "  ChemCanvas2D          2D",
        "Exported from ChemCanvas",
        f"{len(atom_recs):3d}{len(bond_recs):3d}  0  0  0  0  0  0  0  0999 V2000"
    ]
    chg_entries = []
    mdl_chg_map = {3: 1, 2: 2, 1: 3, -1: 5, -2: 6, -3: 7}
    for idx, (sym, x, y, z, chg) in enumerate(atom_recs, 1):
        mdl_c = mdl_chg_map.get(chg, 0)
        if chg != 0:
            chg_entries.append((idx, chg))
        lines.append(f"{x:10.4f}{y:10.4f}{z:10.4f} {sym:<3s} 0  {mdl_c}  0  0  0  0  0  0  0  0  0  0")

    for i1, i2, order, stereo in bond_recs:
        lines.append(f"{i1:3d}{i2:3d}{order:3d}{stereo:3d}  0  0  0")

    for k in range(0, len(chg_entries), 8):
        chunk = chg_entries[k:k + 8]
        parts = "".join(f"{a_idx:4d}{c_val:4d}" for a_idx, c_val in chunk)
        lines.append(f"M  CHG{len(chunk):3d}{parts}")

    lines.append("M  END")
    return "\n".join(lines) + "\n"


def _add_explicit_hydrogens_and_embed_3d(mol):
    mol_block = _mol_to_v2000_block(mol)

    if HAS_RDKIT:
        try:
            rm = Chem.MolFromMolBlock(mol_block, sanitize=True, removeHs=False)
            if rm is not None:
                Chem.AssignStereochemistryFrom3D(rm)
                rm_h = Chem.AddHs(rm, addCoords=True)
                params = AllChem.ETKDGv3() if hasattr(AllChem, 'ETKDGv3') else AllChem.ETKDG()
                params.randomSeed = 42
                if AllChem.EmbedMolecule(rm_h, params) == 0:
                    try:
                        if AllChem.MMFFHasAllMoleculeParams(rm_h):
                            AllChem.MMFFOptimizeMolecule(rm_h, maxIters=300)
                        else:
                            AllChem.UFFOptimizeMolecule(rm_h, maxIters=300)
                    except Exception:
                        pass
                    conf = rm_h.GetConformer()
                    atoms_3d = []
                    for a in rm_h.GetAtoms():
                        pos = conf.GetAtomPosition(a.GetIdx())
                        atoms_3d.append((a.GetSymbol(), float(pos.x), float(pos.y), float(pos.z), int(a.GetFormalCharge())))
                    btype_rev = {
                        Chem.BondType.SINGLE: 1,
                        Chem.BondType.DOUBLE: 2,
                        Chem.BondType.TRIPLE: 3,
                        Chem.BondType.AROMATIC: 4,
                    }
                    bonds_3d = []
                    for b in rm_h.GetBonds():
                        bonds_3d.append((b.GetBeginAtomIdx() + 1, b.GetEndAtomIdx() + 1, btype_rev.get(b.GetBondType(), 1)))
                    return atoms_3d, bonds_3d
        except Exception:
            pass

    try:
        with tempfile.TemporaryDirectory() as tmpd:
            in_mol = os.path.join(tmpd, "in.mol")
            out_mol = os.path.join(tmpd, "out.mol")
            with open(in_mol, "w", encoding="utf-8") as f:
                f.write(mol_block)
            res = subprocess.run(
                ["obabel", in_mol, "-O", out_mol, "--gen3d"],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=10
            )
            if res.returncode == 0 and os.path.exists(out_mol):
                with open(out_mol, "r", encoding="utf-8") as f:
                    ob_lines = f.read().splitlines()
                if len(ob_lines) >= 4:
                    counts_ln = ob_lines[3]
                    na = int(counts_ln[0:3])
                    nb = int(counts_ln[3:6])
                    atoms_3d = []
                    for k in range(4, 4 + na):
                        ln = ob_lines[k]
                        x = float(ln[0:10])
                        y = float(ln[10:20])
                        z = float(ln[20:30])
                        sym = ln[31:34].strip()
                        atoms_3d.append((sym, x, y, z, 0))
                    bonds_3d = []
                    for k in range(4 + na, 4 + na + nb):
                        ln = ob_lines[k]
                        i1 = int(ln[0:3])
                        i2 = int(ln[3:6])
                        bo = int(ln[6:9])
                        bonds_3d.append((i1, i2, bo))
                    if atoms_3d:
                        return atoms_3d, bonds_3d
    except Exception:
        pass

    atom_recs, bond_recs = _extract_2d_graph(mol)
    atoms = [[sym, x, y, z, chg] for sym, x, y, z, chg in atom_recs]
    bonds = [(i1, i2, order) for i1, i2, order, _ in bond_recs]
    stereo_by_pair = {}
    for i1, i2, _, st in bond_recs:
        stereo_by_pair[(i1, i2)] = st
        stereo_by_pair[(i2, i1)] = -st if st in (1, 6) else 0

    n_heavy = len(atoms)
    bo_sum = defaultdict(int)
    adj = defaultdict(list)
    for i1, i2, order in bonds:
        bo_sum[i1] += order
        bo_sum[i2] += order
        adj[i1].append((i2, order))
        adj[i2].append((i1, order))

    rng = random.Random(42)
    for i in range(1, n_heavy + 1):
        sym, x, y, z, chg = atoms[i - 1]
        has_wedge = any(stereo_by_pair.get((i, nb), 0) == 1 for nb, _ in adj[i])
        has_hash = any(stereo_by_pair.get((i, nb), 0) == 6 for nb, _ in adj[i])
        if has_wedge:
            z += 0.65
        elif has_hash:
            z -= 0.65
        else:
            max_bo = max([o for _, o in adj[i]] or [1])
            if max_bo == 1 and len(adj[i]) >= 2:
                z += rng.uniform(-0.45, 0.45)
            else:
                z += rng.uniform(-0.12, 0.12)
        atoms[i - 1][3] = z

    for i in range(1, n_heavy + 1):
        sym, x, y, z, chg = atoms[i - 1]
        if sym == 'H':
            continue
        std_v = STD_VALENCE.get(sym, 0)
        if sym == 'P' and bo_sum[i] > 3:
            std_v = 5
        elif sym == 'S' and bo_sum[i] > 2:
            std_v = 6 if bo_sum[i] > 4 else 4
        adj_v = std_v + chg if sym in ('N', 'O', 'P', 'S') else std_v - abs(chg)
        n_imp_h = max(0, adj_v - bo_sum[i])
        if n_imp_h == 0:
            continue

        vx, vy, vz = 0.0, 0.0, 0.0
        for nb, _ in adj[i]:
            nx, ny, nz = atoms[nb - 1][1:4]
            dx, dy, dz = x - nx, y - ny, z - nz
            d = math.sqrt(dx * dx + dy * dy + dz * dz) or 1.0
            vx += dx / d
            vy += dy / d
            vz += dz / d
        norm = math.sqrt(vx * vx + vy * vy + vz * vz)
        if norm < 1e-4:
            vx, vy, vz = 1.0, 0.0, 0.0
        else:
            vx, vy, vz = vx / norm, vy / norm, vz / norm

        if abs(vx) < 0.8:
            ux, uy, uz = 0.0, -vz, vy
        else:
            ux, uy, uz = -vz, 0.0, vx
        un = math.sqrt(ux * ux + uy * uy + uz * uz) or 1.0
        ux, uy, uz = ux / un, uy / un, uz / un
        wx = vy * uz - vz * uy
        wy = vz * ux - vx * uz
        wz = vx * uy - vy * ux

        r_xh = COVALENT_RADII.get(sym, 0.76) + 0.31
        max_bo = max([o for _, o in adj[i]] or [1])
        is_sp3 = (max_bo == 1 and sym in ('C', 'N', 'O', 'Si', 'P', 'S'))

        for h_k in range(n_imp_h):
            if n_imp_h == 1:
                if is_sp3:
                    z_sign = -1.0 if any(stereo_by_pair.get((i, nb), 0) == 1 for nb, _ in adj[i]) else 1.0
                    hx = x + r_xh * (0.58 * vx + 0.81 * z_sign * wx)
                    hy = y + r_xh * (0.58 * vy + 0.81 * z_sign * wy)
                    hz = z + r_xh * (0.58 * vz + 0.81 * z_sign * wz)
                else:
                    hx = x + r_xh * vx
                    hy = y + r_xh * vy
                    hz = z + r_xh * vz
            elif n_imp_h == 2:
                ang = (0.95 if is_sp3 else 1.05) * (1 if h_k == 0 else -1)
                if is_sp3:
                    hx = x + r_xh * (0.58 * vx + 0.81 * (math.cos(ang) * ux + math.sin(ang) * wx))
                    hy = y + r_xh * (0.58 * vy + 0.81 * (math.cos(ang) * uy + math.sin(ang) * wy))
                    hz = z + r_xh * (0.58 * vz + 0.81 * (math.cos(ang) * uz + math.sin(ang) * wz))
                else:
                    hx = x + r_xh * (math.cos(ang) * vx + math.sin(ang) * ux)
                    hy = y + r_xh * (math.cos(ang) * vy + math.sin(ang) * uy)
                    hz = z + r_xh * (math.cos(ang) * vz + math.sin(ang) * uz)
            else:
                phi = 2.0 * math.pi * h_k / n_imp_h
                hx = x + r_xh * (0.35 * vx + 0.94 * (math.cos(phi) * ux + math.sin(phi) * wx))
                hy = y + r_xh * (0.35 * vy + 0.94 * (math.cos(phi) * uy + math.sin(phi) * wy))
                hz = z + r_xh * (0.35 * vz + 0.94 * (math.cos(phi) * uz + math.sin(phi) * wz))

            atoms.append(['H', hx, hy, hz, 0])
            h_idx = len(atoms)
            bonds.append((i, h_idx, 1))
            adj[i].append((h_idx, 1))
            adj[h_idx].append((i, 1))

    n_tot = len(atoms)
    pair_targets = {}
    for i1, i2, order in bonds:
        r1 = COVALENT_RADII.get(atoms[i1 - 1][0], 0.76)
        r2 = COVALENT_RADII.get(atoms[i2 - 1][0], 0.76)
        shrink = 0.0 if order == 1 else (0.18 if order == 2 else 0.30)
        d0 = max(0.95, r1 + r2 - shrink)
        pair_targets[(min(i1, i2), max(i1, i2))] = (d0, 1.0)

    for center in range(1, n_tot + 1):
        nbs = adj[center]
        if len(nbs) < 2:
            continue
        max_bo = max(o for _, o in nbs)
        deg = len(nbs)
        if max_bo >= 3 or (deg == 2 and sum(o for _, o in nbs) == 4):
            theta = math.pi
        elif max_bo == 2 or (deg == 3 and atoms[center - 1][0] in ('C', 'B')):
            theta = 2.0 * math.pi / 3.0
        else:
            theta = 109.47 * math.pi / 180.0
        for a_k in range(len(nbs)):
            for b_k in range(a_k + 1, len(nbs)):
                u, _ = nbs[a_k]
                v, _ = nbs[b_k]
                if u == v:
                    continue
                du = pair_targets[(min(center, u), max(center, u))][0]
                dv = pair_targets[(min(center, v), max(center, v))][0]
                d_uv = math.sqrt(du * du + dv * dv - 2.0 * du * dv * math.cos(theta))
                key = (min(u, v), max(u, v))
                if key not in pair_targets:
                    pair_targets[key] = (d_uv, 0.35)

    for step in range(180):
        lr = 0.18 * (1.0 - step / 200.0)
        forces = [[0.0, 0.0, 0.0] for _ in range(n_tot)]
        for (i, j), (d0, k_w) in pair_targets.items():
            dx = atoms[j - 1][1] - atoms[i - 1][1]
            dy = atoms[j - 1][2] - atoms[i - 1][2]
            dz = atoms[j - 1][3] - atoms[i - 1][3]
            d = math.sqrt(dx * dx + dy * dy + dz * dz) or 1e-4
            f = k_w * (d - d0) / d
            forces[i - 1][0] += f * dx
            forces[i - 1][1] += f * dy
            forces[i - 1][2] += f * dz
            forces[j - 1][0] -= f * dx
            forces[j - 1][1] -= f * dy
            forces[j - 1][2] -= f * dz

        for i in range(1, n_tot + 1):
            for j in range(i + 1, n_tot + 1):
                if (i, j) in pair_targets:
                    continue
                dx = atoms[j - 1][1] - atoms[i - 1][1]
                dy = atoms[j - 1][2] - atoms[i - 1][2]
                dz = atoms[j - 1][3] - atoms[i - 1][3]
                d = math.sqrt(dx * dx + dy * dy + dz * dz) or 1e-4
                min_d = 2.15 if (atoms[i - 1][0] != 'H' and atoms[j - 1][0] != 'H') else 1.75
                if d < min_d:
                    f = 0.45 * (d - min_d) / d
                    forces[i - 1][0] += f * dx
                    forces[i - 1][1] += f * dy
                    forces[i - 1][2] += f * dz
                    forces[j - 1][0] -= f * dx
                    forces[j - 1][1] -= f * dy
                    forces[j - 1][2] -= f * dz

        for idx in range(n_tot):
            atoms[idx][1] += lr * max(-0.4, min(0.4, forces[idx][0]))
            atoms[idx][2] += lr * max(-0.4, min(0.4, forces[idx][1]))
            atoms[idx][3] += lr * max(-0.4, min(0.4, forces[idx][2]))

    cx = sum(a[1] for a in atoms) / n_tot
    cy = sum(a[2] for a in atoms) / n_tot
    cz = sum(a[3] for a in atoms) / n_tot
    for a in atoms:
        a[1] -= cx
        a[2] -= cy
        a[3] -= cz

    return [(a[0], a[1], a[2], a[3], a[4]) for a in atoms], bonds


def _mol_to_sdf_block(mol, idx=1):
    block = _mol_to_v2000_block(mol, title=f"ChemCanvas_Mol_{idx}")
    if HAS_CALC:
        try:
            props = compute_molecule_properties(mol)
            tag_lines = []
            for k in ("Molecular Formula", "Formula Weight", "Monoisotopic Mass", "RDBE", "cLogP", "TPSA"):
                if k in props:
                    tag_lines.append(f">  <{k}>\n{props[k]}\n")
            block += "".join(tag_lines)
        except Exception:
            pass
    block += "$$$$\n"
    return block


def _mol_to_pdb_block(mol, mol_idx=1):
    atoms_3d, bonds_3d = _add_explicit_hydrogens_and_embed_3d(mol)
    lines = [
        f"COMPND    CHEMCANVAS_MOL_{mol_idx}",
        "AUTHOR    CHEMCANVAS 3D MOLECULAR EXPORTER"
    ]
    elem_counts = defaultdict(int)
    adj_map = defaultdict(list)
    for i1, i2, _ in bonds_3d:
        adj_map[i1].append(i2)
        adj_map[i2].append(i1)

    for idx, (sym, x, y, z, chg) in enumerate(atoms_3d, 1):
        elem = sym.upper()
        elem_counts[elem] += 1
        raw_name = f"{elem}{elem_counts[elem]}"
        if len(elem) == 1 and len(raw_name) <= 3:
            atom_field = f" {raw_name:<3s}"
        else:
            atom_field = f"{raw_name:<4s}"[:4]
        chg_str = f"{abs(chg)}{'+' if chg > 0 else '-'}" if chg != 0 else "  "
        lines.append(
            f"HETATM{idx:5d} {atom_field} LIG A{mol_idx:4d}    "
            f"{x:8.3f}{y:8.3f}{z:8.3f}  1.00  0.00          {elem:>2s}{chg_str}"
        )

    for idx in range(1, len(atoms_3d) + 1):
        nbs = sorted(set(adj_map.get(idx, [])))
        for k in range(0, len(nbs), 4):
            chunk = "".join(f"{n:5d}" for n in nbs[k:k + 4])
            lines.append(f"CONECT{idx:5d}{chunk}")

    lines.append("END")
    return "\n".join(lines) + "\n"


def _mol_to_mol2_block(mol, mol_idx=1):
    atoms_3d, bonds_3d = _add_explicit_hydrogens_and_embed_3d(mol)
    bond_orders_by_atom = defaultdict(list)
    for i1, i2, order in bonds_3d:
        bond_orders_by_atom[i1].append(order)
        bond_orders_by_atom[i2].append(order)

    def _sybyl_type(idx, sym):
        orders = bond_orders_by_atom[idx]
        if sym == 'C':
            if 4 in orders:
                return 'C.ar'
            if 3 in orders:
                return 'C.1'
            if 2 in orders:
                return 'C.2'
            return 'C.3'
        if sym == 'N':
            if 4 in orders:
                return 'N.ar'
            if 3 in orders:
                return 'N.1'
            if 2 in orders:
                return 'N.2'
            return 'N.3'
        if sym == 'O':
            return 'O.2' if 2 in orders else 'O.3'
        if sym == 'S':
            return 'S.2' if 2 in orders else 'S.3'
        if sym == 'P':
            return 'P.3'
        return sym

    lines = [
        "@<TRIPOS>MOLECULE",
        f"ChemCanvas_Mol_{mol_idx}",
        f" {len(atoms_3d)} {len(bonds_3d)} 0 0 0",
        "SMALL",
        "NO_CHARGES",
        "",
        "@<TRIPOS>ATOM"
    ]
    elem_counts = defaultdict(int)
    for idx, (sym, x, y, z, chg) in enumerate(atoms_3d, 1):
        elem_counts[sym] += 1
        aname = f"{sym}{elem_counts[sym]}"
        stype = _sybyl_type(idx, sym)
        lines.append(f"{idx:7d} {aname:<8s} {x:10.4f} {y:10.4f} {z:10.4f} {stype:<8s} 1 LIG1      {float(chg):8.4f}")

    lines.append("@<TRIPOS>BOND")
    mol2_btype = {1: "1", 2: "2", 3: "3", 4: "ar"}
    for b_idx, (i1, i2, order) in enumerate(bonds_3d, 1):
        lines.append(f"{b_idx:6d} {i1:6d} {i2:6d} {mol2_btype.get(order, '1')}")

    return "\n".join(lines) + "\n"


def _mol_to_xyz_block(mol, mol_idx=1):
    atoms_3d, _ = _add_explicit_hydrogens_and_embed_3d(mol)
    lines = [
        str(len(atoms_3d)),
        f"ChemCanvas_Mol_{mol_idx} (3D Angstroms)"
    ]
    for sym, x, y, z, _ in atoms_3d:
        lines.append(f"{sym:<4s} {x:12.6f} {y:12.6f} {z:12.6f}")
    return "\n".join(lines) + "\n"


def export_selected_molecule(default_ext=None):
    canvas = App.canvas
    if not canvas:
        return
    mols = _get_target_molecules(canvas)
    if not mols:
        if App.window:
            App.window.showStatus("No molecule selected or drawn to export")
        return

    filters = [
        "MDL Molfile (*.mol)",
        "Structure-Data File (*.sdf)",
        "Protein Data Bank (*.pdb)",
        "Tripos MOL2 (*.mol2)",
        "XYZ Cartesian Coordinates (*.xyz)",
    ]
    ext_to_filter = {
        ".mol": filters[0],
        ".sdf": filters[1],
        ".pdb": filters[2],
        ".mol2": filters[3],
        ".xyz": filters[4],
    }
    selected_filter = ext_to_filter.get(default_ext, filters[0])
    start_dir = os.path.expanduser("~")
    default_name = os.path.join(start_dir, "molecule" + (default_ext or ".mol"))

    res = QFileDialog.getSaveFileName(
        App.window,
        "Export Selected Molecule",
        default_name,
        ";;".join(filters),
        selected_filter,
    )
    filepath = res[0] if isinstance(res, tuple) else res
    chosen_filter = res[1] if isinstance(res, tuple) and len(res) > 1 else ""
    if not filepath:
        return

    _, ext = os.path.splitext(filepath)
    ext = ext.lower()
    if not ext:
        for cand_ext, flt in ext_to_filter.items():
            if flt == chosen_filter:
                ext = cand_ext
                filepath += ext
                break
        if not ext:
            ext = ".mol"
            filepath += ext

    try:
        if ext == ".mol":
            content = _mol_to_v2000_block(mols[0], title=os.path.splitext(os.path.basename(filepath))[0])
        elif ext == ".sdf":
            content = "".join(_mol_to_sdf_block(m, i) for i, m in enumerate(mols, 1))
        elif ext == ".pdb":
            content = "".join(_mol_to_pdb_block(m, i) for i, m in enumerate(mols, 1))
        elif ext == ".mol2":
            content = "".join(_mol_to_mol2_block(m, i) for i, m in enumerate(mols, 1))
        elif ext == ".xyz":
            content = "".join(_mol_to_xyz_block(m, i) for i, m in enumerate(mols, 1))
        else:
            content = _mol_to_v2000_block(mols[0], title=os.path.splitext(os.path.basename(filepath))[0])

        with open(filepath, "w", encoding="utf-8") as f:
            f.write(content)

        if App.window:
            count_note = f" ({len(mols)} structures)" if len(mols) > 1 and ext != ".mol" else ""
            App.window.showStatus(f"Exported{count_note} to {os.path.basename(filepath)}")
    except Exception as exc:
        QMessageBox.warning(App.window, "Export Molecule Error", f"Failed to export molecule:\n{exc}")


def attach_export_molecule_menu(window):
    if getattr(window, '_has_export_molecule_menu', False):
        return
    file_menu = getattr(window, 'menuFile', None)
    if file_menu is None and hasattr(window, 'menuBar'):
        for act in window.menuBar().actions():
            txt = act.text().replace('&', '').strip().lower()
            if txt == 'file' and act.menu() is not None:
                file_menu = act.menu()
                break
    if file_menu is None:
        return

    menu_exp = file_menu.addMenu("Export Molecule")
    actions = file_menu.actions()

    # Place directly after "Export Image ..." (before Page Setup)
    insert_before_act = None
    for idx, a in enumerate(actions):
        lbl = a.text().replace('&', '').strip().lower()
        if 'export image' in lbl:
            if idx + 1 < len(actions):
                insert_before_act = actions[idx + 1]
            break

    if insert_before_act is None:
        for a in actions:
            lbl = a.text().replace('&', '').strip().lower()
            if 'page setup' in lbl or 'quit' in lbl or 'exit' in lbl:
                insert_before_act = a
                break

    if insert_before_act is not None:
        file_menu.removeAction(menu_exp.menuAction())
        file_menu.insertMenu(insert_before_act, menu_exp)

    exp_formats = [
        ("MDL Molfile (*.mol)...", ".mol"),
        ("Structure-Data File (*.sdf)...", ".sdf"),
        ("Protein Data Bank (*.pdb)...", ".pdb"),
        ("Tripos MOL2 (*.mol2)...", ".mol2"),
        ("XYZ Cartesian (*.xyz)...", ".xyz"),
    ]
    for lbl, ext in exp_formats:
        act = QAction(lbl, window)
        act.triggered.connect(lambda checked=False, e=ext: export_selected_molecule(e))
        menu_exp.addAction(act)

    window.menuExportMolecule = menu_exp
    window._has_export_molecule_menu = True
