# -*- coding: utf-8 -*-
# standard chemical drawing conventions-calibrated Tools -> Calculate submenu for ChemCanvas
# Calibrated against standard chemical drawing conventions standard atomic weights & additive bond/group increments
from collections import defaultdict
from math import sqrt

from property_info_helper import get_property_info_text

try:
    from PyQt6.QtWidgets import (
        QDialog, QVBoxLayout, QHBoxLayout, QTextEdit, QPushButton,
        QCheckBox, QScrollArea, QWidget, QLabel, QApplication
    )
    _IS_QT6 = True
except ImportError:
    try:
        from PyQt5.QtWidgets import (
            QDialog, QVBoxLayout, QHBoxLayout, QTextEdit, QPushButton,
            QCheckBox, QScrollArea, QWidget, QLabel, QApplication
        )
        _IS_QT6 = False
    except ImportError:
        from PySide6.QtWidgets import (
            QDialog, QVBoxLayout, QHBoxLayout, QTextEdit, QPushButton,
            QCheckBox, QScrollArea, QWidget, QLabel, QApplication
        )
        _IS_QT6 = True

from app_data import App, Settings
from molecule import Molecule

try:
    from text import Text
    HAS_TEXT_ITEM = True
except Exception:
    HAS_TEXT_ITEM = False

try:
    from rdkit import Chem
    from rdkit.Chem import Crippen, rdMolDescriptors
    HAS_RDKIT = True
except Exception:
    HAS_RDKIT = False

# Periodic table data calibrated to standard chemical drawing conventions standard atomic weights & additive increments:
# symbol -> (atomic_num, atomic_weight, monoisotopic_mass, nominal_mass, valence, atomic_mv, atomic_mr, atomic_parachor)
PTABLE = {
    'H':  (1,   1.00794,  1.007825032,   1,  1,  3.15,  1.028,  15.5),
    'D':  (1,   2.01410,  2.014101778,   2,  1,  3.15,  1.028,  15.5),
    'B':  (5,   10.811,   11.00930536,   11, 3,  11.0,  3.50,   25.0),
    'C':  (6,   12.0107,  12.00000000,   12, 4,  10.9,  2.503,  9.0),
    'N':  (7,   14.0067,  14.003074004,  14, 3,  9.2,   2.376,  17.5),
    'O':  (8,   15.9994,  15.994914620,  16, 2,  7.4,   1.643,  20.0),
    'F':  (9,   18.9984,  18.998403163,  19, 1,  9.5,   0.81,   25.0),
    'Na': (11,  22.9898,  22.98976928,   23, 1,  14.0,  1.50,   35.0),
    'Mg': (12,  24.3050,  23.98504170,   24, 2,  14.0,  2.50,   40.0),
    'Al': (13,  26.9815,  26.9815385,    27, 3,  15.0,  5.50,   45.0),
    'Si': (14,  28.0855,  27.976926535,  28, 4,  21.0,  7.40,   31.0),
    'P':  (15,  30.9738,  30.973761998,  31, 3,  18.5,  6.50,   40.5),
    'S':  (16,  32.065,   31.972071174,  32, 2,  16.5,  7.69,   49.1),
    'Cl': (17,  35.453,   34.968852682,  35, 1,  19.5,  5.844,  55.2),
    'K':  (19,  39.0983,  38.96370649,   39, 1,  22.0,  2.50,   45.0),
    'Ca': (20,  40.078,   39.9625906,    40, 2,  16.0,  4.70,   50.0),
    'Cr': (24,  51.9961,  51.9405062,    52, 3,  11.5,  4.50,   30.0),
    'Mn': (25,  54.9380,  54.9380439,    55, 2,  11.5,  4.50,   30.0),
    'Fe': (26,  55.845,   55.9349363,    56, 2,  11.0,  4.50,   30.0),
    'Co': (27,  58.9332,  58.9331943,    59, 2,  11.0,  4.50,   30.0),
    'Ni': (28,  58.6934,  57.9353424,    58, 2,  11.0,  4.60,   31.0),
    'Cu': (29,  63.546,   62.9295975,    63, 2,  11.0,  4.80,   32.0),
    'Zn': (30,  65.38,    63.9291422,    64, 2,  11.5,  4.60,   33.0),
    'Br': (35,  79.904,   78.9183376,    79, 1,  23.5,  8.741,  68.8),
    'Pd': (46,  106.42,   105.903486,    106, 2, 11.5,  5.20,   34.0),
    'Ag': (47,  107.8682, 106.9050916,   107, 1, 10.3,  4.90,   33.0),
    'I':  (53,  126.9045, 126.9044719,   127, 1, 29.5,  13.954, 90.0),
    'Au': (79,  196.9666, 196.9665687,   197, 3, 10.5,  5.50,   35.0),
    'Hg': (80,  200.592,  201.9706430,   202, 2, 14.8,  5.80,   42.0),
    'Pb': (82,  207.2,    207.9766525,   208, 2, 18.0,  7.50,   55.0),
}

METAL_SYMBOLS = {
    'Li', 'Be', 'Na', 'Mg', 'Al', 'K', 'Ca', 'Sc', 'Ti', 'V', 'Cr', 'Mn',
    'Fe', 'Co', 'Ni', 'Cu', 'Zn', 'Ga', 'Rb', 'Sr', 'Pd', 'Ag', 'Cd', 'In',
    'Sn', 'Sb', 'Cs', 'Ba', 'Pt', 'Au', 'Hg', 'Pb', 'Bi',
}

GROUP_FORMULAS = {
    'Me': {'C': 1, 'H': 3}, 'CH3': {'C': 1, 'H': 3},
    'Et': {'C': 2, 'H': 5}, 'C2H5': {'C': 2, 'H': 5},
    'Pr': {'C': 3, 'H': 7}, 'iPr': {'C': 3, 'H': 7},
    'Bu': {'C': 4, 'H': 9}, 'tBu': {'C': 4, 'H': 9}, 'iBu': {'C': 4, 'H': 9}, 'sBu': {'C': 4, 'H': 9},
    'Ph': {'C': 6, 'H': 5}, 'C6H5': {'C': 6, 'H': 5},
    'Bn': {'C': 7, 'H': 7},
    'Ac': {'C': 2, 'H': 3, 'O': 1}, 'COCH3': {'C': 2, 'H': 3, 'O': 1}, 'OAc': {'C': 2, 'H': 3, 'O': 2},
    'CHO': {'C': 1, 'H': 1, 'O': 1},
    'COOH': {'C': 1, 'H': 1, 'O': 2}, 'CO2H': {'C': 1, 'H': 1, 'O': 2},
    'COOMe': {'C': 2, 'H': 3, 'O': 2}, 'CO2Me': {'C': 2, 'H': 3, 'O': 2},
    'COOEt': {'C': 3, 'H': 5, 'O': 2}, 'CO2Et': {'C': 3, 'H': 5, 'O': 2},
    'CONH2': {'C': 1, 'H': 2, 'N': 1, 'O': 1},
    'CN': {'C': 1, 'N': 1},
    'NO2': {'N': 1, 'O': 2},
    'OH': {'O': 1, 'H': 1},
    'OCH3': {'C': 1, 'H': 3, 'O': 1}, 'OMe': {'C': 1, 'H': 3, 'O': 1},
    'OEt': {'C': 2, 'H': 5, 'O': 1}, 'OC2H5': {'C': 2, 'H': 5, 'O': 1},
    'NH2': {'N': 1, 'H': 2},
    'NMe2': {'C': 2, 'H': 6, 'N': 1},
    'SO3H': {'S': 1, 'O': 3, 'H': 1},
    'OTs': {'C': 7, 'H': 7, 'O': 3, 'S': 1}, 'Ts': {'C': 7, 'H': 7, 'O': 2, 'S': 1},
    'OBs': {'C': 6, 'H': 4, 'Br': 1, 'O': 3, 'S': 1},
    'OMs': {'C': 1, 'H': 3, 'O': 3, 'S': 1}, 'Ms': {'C': 1, 'H': 3, 'O': 2, 'S': 1},
    'CF3': {'C': 1, 'F': 3},
    'CCl3': {'C': 1, 'Cl': 3},
}

ELECTRON_MASS = 0.00054858
PROTON_MASS = 1.00727647

ALL_PROPERTY_KEYS = [
    ("Molecular Formula", "Molecular Formula"),
    ("Formula Weight", "Formula Weight"),
    ("Composition", "Composition"),
    ("Molar Refractivity", "Molar Refractivity"),
    ("Molar Volume", "Molar Volume"),
    ("Parachor", "Parachor"),
    ("Index of Refraction", "Index of Refraction"),
    ("Surface Tension", "Surface Tension"),
    ("Density", "Density"),
    ("Dielectric Constant", "Dielectric Constant"),
    ("Polarizability", "Polarizability"),
    ("RDBE", "RDBE"),
    ("Monoisotopic Mass", "Monoisotopic Mass"),
    ("Nominal Mass", "Nominal Mass"),
    ("Average Mass", "Average Mass"),
    ("M+", "M+"),
    ("M-", "M-"),
    ("[M+H]+", "[M+H]+"),
    ("[M+H]-", "[M+H]-"),
    ("[M-H]+", "[M-H]+"),
    ("[M-H]-", "[M-H]-"),
    ("cLogP", "LogP (Crippen / RDKit)"),
    ("TPSA", "Topological PSA (TPSA)"),
    ("HBD / HBA", "H-Bond Donors / Acceptors"),
    ("Rotatable Bonds", "Rotatable Bonds"),
]

DEFAULT_SELECTED = {
    "Molecular Formula", "Formula Weight", "Composition",
    "Monoisotopic Mass", "Nominal Mass", "RDBE",
    "Molar Refractivity", "Polarizability",
    "cLogP", "TPSA", "HBD / HBA", "Rotatable Bonds",
}


def _compute_rdbe(counts):
    has_metal = any(el in METAL_SYMBOLS and counts.get(el, 0) > 0 for el in counts)
    c_cnt = counts.get('C', 0) + counts.get('Si', 0)
    if has_metal or c_cnt == 0:
        return "N/A (organic only)"
    h_cnt = counts.get('H', 0) + counts.get('D', 0)
    x_cnt = counts.get('F', 0) + counts.get('Cl', 0) + counts.get('Br', 0) + counts.get('I', 0)
    n_cnt = counts.get('N', 0) + counts.get('P', 0)
    rdbe = c_cnt - 0.5 * (h_cnt + x_cnt) + 0.5 * n_cnt + 1.0
    return f"{int(round(rdbe))}" if abs(rdbe - round(rdbe)) < 1e-6 else f"{rdbe:.1f}"


def _exec_dialog(dlg):
    return dlg.exec() if _IS_QT6 else dlg.exec_()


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


def _format_hill_formula(counts, net_charge=0):
    parts = []
    if counts.get('C', 0) > 0:
        c = counts['C']
        parts.append(f"C{c if c > 1 else ''}")
        if counts.get('H', 0) > 0:
            h = counts['H']
            parts.append(f"H{h if h > 1 else ''}")
        for el in sorted(k for k in counts if k not in ('C', 'H') and counts[k] > 0):
            n = counts[el]
            parts.append(f"{el}{n if n > 1 else ''}")
    else:
        for el in sorted(k for k in counts if counts[k] > 0):
            n = counts[el]
            parts.append(f"{el}{n if n > 1 else ''}")
    s = "".join(parts)
    if net_charge > 0:
        s += f" (+{net_charge})" if net_charge > 1 else " (+)"
    elif net_charge < 0:
        s += f" ({net_charge})" if net_charge < -1 else " (-)"
    return s


def _build_rdkit_mol(mol):
    if not HAS_RDKIT:
        return None
    if any(getattr(a, 'is_group', False) for a in mol.atoms):
        return None
    rw = Chem.RWMol()
    idx_map = {}
    for a in mol.atoms:
        sym = getattr(a, 'symbol', '')
        if sym == 'H' or sym in METAL_SYMBOLS:
            continue
        try:
            rd_a = Chem.Atom(sym)
        except Exception:
            return None
        if getattr(a, 'charge', 0):
            rd_a.SetFormalCharge(int(a.charge))
        idx_map[a] = rw.AddAtom(rd_a)
    if not idx_map:
        return None
    btype_map = {1: Chem.BondType.SINGLE, 2: Chem.BondType.DOUBLE, 3: Chem.BondType.TRIPLE}
    for b in mol.bonds:
        if b.atom1 in idx_map and b.atom2 in idx_map:
            rw.AddBond(
                idx_map[b.atom1],
                idx_map[b.atom2],
                btype_map.get(getattr(b, 'order', 1), Chem.BondType.SINGLE),
            )
    rm = rw.GetMol()
    try:
        Chem.SanitizeMol(rm)
        return rm
    except Exception:
        return None


def _count_rotatable_bonds_fixed(mol):
    """Count single non-ring bonds between two non-terminal heavy atoms."""
    atoms = list(getattr(mol, "atoms", []))
    bonds = list(getattr(mol, "bonds", []))
    if not atoms or not bonds:
        return 0

    heavy_atoms = [a for a in atoms if getattr(a, "symbol", "C") not in ("H", "D")]
    heavy_set = set(heavy_atoms)

    adj = {a: [] for a in heavy_atoms}
    bond_list = []
    for b in bonds:
        a1 = getattr(b, "atom1", None)
        a2 = getattr(b, "atom2", None)
        if a1 in heavy_set and a2 in heavy_set and a1 is not a2:
            adj[a1].append(a2)
            adj[a2].append(a1)
            bond_list.append(b)

    def _in_ring(u, v):
        visited = {u}
        stack = [u]
        while stack:
            curr = stack.pop()
            for nxt in adj[curr]:
                if (curr is u and nxt is v) or (curr is v and nxt is u):
                    continue
                if nxt is v:
                    return True
                if nxt not in visited:
                    visited.add(nxt)
                    stack.append(nxt)
        return False

    rot_count = 0
    for b in bond_list:
        a1, a2 = b.atom1, b.atom2
        order = getattr(b, "order", 1)
        btype = str(getattr(b, "type", "")).lower()
        if order != 1 or btype in ("double", "triple", "aromatic", "delocalized"):
            continue
        if len(adj[a1]) < 2 or len(adj[a2]) < 2:
            continue
        sp1 = any(getattr(ob, "order", 1) == 3 for ob in bonds if getattr(ob, "atom1", None) is a1 or getattr(ob, "atom2", None) is a1)
        sp2 = any(getattr(ob, "order", 1) == 3 for ob in bonds if getattr(ob, "atom1", None) is a2 or getattr(ob, "atom2", None) is a2)
        if sp1 or sp2 or _in_ring(a1, a2):
            continue
        rot_count += 1

    return rot_count


def _intramolecular_hbond_correction(mol, adj, bond_order_sum):
    """Optional XLogP3-style intramolecular H-bond motif counter (not added to cLogP by default)."""
    oh_or_nh_carbons = set()
    carbonyl_carbons = set()

    for b in mol.bonds:
        if int(getattr(b, 'order', 1)) == 2:
            s1 = getattr(b.atom1, 'symbol', '')
            s2 = getattr(b.atom2, 'symbol', '')
            if s1 == 'C' and s2 in ('O', 'N'):
                carbonyl_carbons.add(b.atom1)
            elif s2 == 'C' and s1 in ('O', 'N'):
                carbonyl_carbons.add(b.atom2)

    for a in mol.atoms:
        sym = getattr(a, 'symbol', '')
        if sym in ('O', 'N') and len(adj.get(a, [])) == 1:
            nb = adj[a][0]
            if getattr(nb, 'symbol', '') == 'C' and nb not in carbonyl_carbons and bond_order_sum[a] == 1:
                oh_or_nh_carbons.add(nb)

    motifs = 0
    seen_pairs = set()
    for c1 in oh_or_nh_carbons:
        for c2 in adj.get(c1, []):
            pair = (min(id(c1), id(c2)), max(id(c1), id(c2)))
            if pair in seen_pairs:
                continue
            if c2 in oh_or_nh_carbons or c2 in carbonyl_carbons:
                seen_pairs.add(pair)
                motifs += 1

    return 0.50 * min(motifs, 3)


def compute_molecule_properties(mol):
    counts = defaultdict(int)
    net_charge = 0
    bond_order_sum = defaultdict(int)
    n_double = 0
    n_triple = 0

    heavy_atoms = [a for a in mol.atoms if getattr(a, 'symbol', '') != 'H']
    heavy_set = set(heavy_atoms)

    for b in mol.bonds:
        o = int(getattr(b, 'order', 1))
        bond_order_sum[b.atom1] += o
        bond_order_sum[b.atom2] += o
        if o == 2:
            n_double += 1
        elif o == 3:
            n_triple += 1

    visited = set()
    n_comp = 0
    adj = defaultdict(list)
    for b in mol.bonds:
        if b.atom1 in heavy_set and b.atom2 in heavy_set:
            adj[b.atom1].append(b.atom2)
            adj[b.atom2].append(b.atom1)
    for a in heavy_atoms:
        if a not in visited:
            n_comp += 1
            st = [a]
            visited.add(a)
            while st:
                u = st.pop()
                for v in adj[u]:
                    if v not in visited:
                        visited.add(v)
                        st.append(v)
    n_heavy_edges = sum(len(adj[a]) for a in heavy_atoms) // 2
    n_rings = max(0, n_heavy_edges - len(heavy_atoms) + n_comp)

    for a in mol.atoms:
        sym = getattr(a, 'symbol', 'C')
        chg = int(getattr(a, 'charge', 0))
        net_charge += chg
        if getattr(a, 'is_group', False) or sym in GROUP_FORMULAS:
            grp = GROUP_FORMULAS.get(sym)
            if grp:
                for el, cnt in grp.items():
                    counts[el] += cnt
                continue
        counts[sym] += 1
        if sym != 'H' and sym not in METAL_SYMBOLS:
            bo = bond_order_sum[a]
            std_val = {'B': 3, 'C': 4, 'N': 3, 'O': 2, 'F': 1, 'Si': 4, 'P': 3, 'S': 2, 'Cl': 1, 'Br': 1, 'I': 1}.get(sym, 0)
            if sym == 'P' and bo > 3:
                std_val = 5
            elif sym == 'S' and bo > 2:
                std_val = 6 if bo > 4 else 4
            adj_val = std_val + chg if sym in ('N', 'O', 'P', 'S') else std_val - abs(chg)
            counts['H'] += max(0, adj_val - bo)

    has_metal = any(el in METAL_SYMBOLS and counts.get(el, 0) > 0 for el in counts)
    c_cnt = counts.get('C', 0) + counts.get('Si', 0)

    fw = 0.0
    mono = 0.0
    nominal = 0
    mv = 0.0
    mr = 0.0
    parachor = 0.0

    for el, cnt in counts.items():
        info = PTABLE.get(el)
        if info:
            _, aw, mm, nm, _, a_mv, a_mr, a_para = info
            fw += aw * cnt
            mono += mm * cnt
            nominal += nm * cnt
            mv += a_mv * cnt
            mr += a_mr * cnt
            parachor += a_para * cnt

    n_carbonyl = sum(
        1 for b in mol.bonds
        if int(getattr(b, 'order', 1)) == 2
        and {getattr(b.atom1, 'symbol', ''), getattr(b.atom2, 'symbol', '')} == {'C', 'O'}
    )

    mv = max(10.0, mv - 3.2 * n_rings - 1.5 * n_double - 3.0 * n_triple - 0.15 * n_carbonyl)
    parachor = max(10.0, parachor + 19.0 * n_double + 38.0 * n_triple + 8.5 * n_rings - 9.5 * n_carbonyl)
    mr_add = max(1.0, mr + 1.58 * n_double + 2.35 * n_triple - 0.15 * n_rings - 0.98 * n_carbonyl)

    comp_parts = []
    if fw > 0:
        ordered_els = []
        if 'C' in counts:
            ordered_els.append('C')
        if 'H' in counts:
            ordered_els.append('H')
        for el in sorted(k for k in counts if k not in ('C', 'H') and counts[k] > 0):
            ordered_els.append(el)
        for el in ordered_els:
            info = PTABLE.get(el)
            if info:
                pct = (info[1] * counts[el] / fw) * 100.0
                comp_parts.append(f"{el}({pct:.2f}%)")

    rm = _build_rdkit_mol(mol)
    if rm is not None and not has_metal:
        clogp = Crippen.MolLogP(rm)
        tpsa = rdMolDescriptors.CalcTPSA(rm)
        hbd = rdMolDescriptors.CalcNumHBD(rm)
        hba = rdMolDescriptors.CalcNumHBA(rm)
        rot_b = rdMolDescriptors.CalcNumRotatableBonds(rm)
        mr = Crippen.MolMR(rm)
        clogp_str = f"{clogp:.2f} (RDKit)"
        tpsa_str = f"{tpsa:.2f} Å² (RDKit)"
        hbd_hba_str = f"{hbd} / {hba} (RDKit)"
        mr_str = f"{mr:.2f} cm³ (RDKit)"
    else:
        o_cnt = counts.get('O', 0)
        n_cnt = counts.get('N', 0)
        s_cnt = counts.get('S', 0)
        mr = mr_add
        clogp_str = "N/A (RDKit/organic only)" if has_metal or c_cnt == 0 else (
            f"{0.45 * c_cnt - 0.85 * o_cnt - 0.95 * n_cnt + 0.65 * (counts.get('Cl', 0) + counts.get('Br', 0)) + 0.35 * s_cnt:.2f} (est.)"
        )
        tpsa_str = "N/A (inorganic)" if has_metal or c_cnt == 0 else f"{20.23 * o_cnt + 23.79 * n_cnt:.2f} Å² (est.)"
        hbd_atoms = sum(
            1 for a in mol.atoms
            if getattr(a, 'symbol', '') in ('N', 'O', 'S') and bond_order_sum[a] < 3
        )
        hbd_hba_str = f"{hbd_atoms} / {o_cnt + n_cnt}"
        rot_b = _count_rotatable_bonds_fixed(mol)
        mr_str = f"{mr:.2f} cm³ (est.)"

    polarizability = 0.39643 * mr
    if has_metal or c_cnt == 0:
        na_bulk = "N/A (inorganic/2D)"
        mv_str = parachor_str = n_refrac_str = surf_str = dens_str = dielectric_str = na_bulk
    else:
        ratio = min(0.85, max(0.05, mr / mv))
        n_refrac = sqrt((1.0 + 2.0 * ratio) / (1.0 - ratio))
        density = fw / mv
        surf_tension = (parachor / mv) ** 4
        mv_str = f"{mv:.1f} ± 3.0 cm³ (est.)"
        parachor_str = f"{parachor:.1f} ± 4.0 cm³ (est.)"
        n_refrac_str = f"{n_refrac:.3f} ± 0.02 (est.)"
        surf_str = f"{surf_tension:.1f} ± 3.0 dyne/cm (est.)"
        dens_str = f"{density:.3f} ± 0.06 g/cm³ (est.)"
        if counts.get('O', 0) == 0 and counts.get('N', 0) == 0 and counts.get('S', 0) == 0:
            dielectric_str = f"{n_refrac ** 2:.2f} ± 0.05 (est.)"
        else:
            dielectric_str = "Not available"

    return {
        "Molecular Formula": _format_hill_formula(counts, net_charge),
        "Formula Weight": f"{fw:.4f}",
        "Composition": " ".join(comp_parts) if comp_parts else "N/A",
        "Molar Refractivity": mr_str,
        "Molar Volume": mv_str,
        "Parachor": parachor_str,
        "Index of Refraction": n_refrac_str,
        "Surface Tension": surf_str,
        "Density": dens_str,
        "Dielectric Constant": dielectric_str,
        "Polarizability": f"{polarizability:.2f} ± 0.5 10⁻²⁴cm³",
        "RDBE": _compute_rdbe(counts),
        "Monoisotopic Mass": f"{mono:.6f} Da",
        "Nominal Mass": f"{nominal} Da",
        "Average Mass": f"{fw:.4f} Da",
        "M+": f"{mono - ELECTRON_MASS:.6f} Da",
        "M-": f"{mono + ELECTRON_MASS:.6f} Da",
        "[M+H]+": f"{mono + PROTON_MASS:.6f} Da",
        "[M+H]-": f"{mono + PROTON_MASS + 2 * ELECTRON_MASS:.6f} Da",
        "[M-H]+": f"{mono - PROTON_MASS - 2 * ELECTRON_MASS:.6f} Da",
        "[M-H]-": f"{mono - PROTON_MASS:.6f} Da",
        "cLogP": clogp_str,
        "TPSA": tpsa_str,
        "HBD / HBA": hbd_hba_str,
        "Rotatable Bonds": rot_b,
    }


class PropertyResultDialog(QDialog):
    def __init__(self, title_text, body_text, mol=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle(title_text)
        self.resize(520, 480)
        self.body_text = body_text
        self.mol = mol

        layout = QVBoxLayout(self)
        self.editor = QTextEdit()
        self.editor.setReadOnly(True)
        self.editor.setPlainText(body_text)
        layout.addWidget(self.editor)

        btn_row = QHBoxLayout()
        copy_btn = QPushButton("Copy to Clipboard")
        copy_btn.clicked.connect(self._copy_text)
        btn_row.addWidget(copy_btn)

        insert_btn = QPushButton("Info", self)
        self._showing_prop_info = False
        self._cached_prop_result = ""

        def _toggle_info_view():
            if not getattr(self, '_showing_prop_info', False):
                self._cached_prop_result = self.editor.toPlainText()
                info_txt = get_property_info_text(self.windowTitle(), self._cached_prop_result)
                self.editor.setPlainText(info_txt)
                insert_btn.setText('Back to Result')
                self._showing_prop_info = True
            else:
                self.editor.setPlainText(getattr(self, '_cached_prop_result', ''))
                insert_btn.setText('Info')
                self._showing_prop_info = False

        insert_btn.clicked.connect(_toggle_info_view)
        btn_row.addWidget(insert_btn)

        close_btn = QPushButton("Close")
        close_btn.clicked.connect(self.accept)
        btn_row.addWidget(close_btn)
        layout.addLayout(btn_row)

    def _copy_text(self):
        QApplication.clipboard().setText(self.body_text)
        if App.window:
            App.window.showStatus("Calculated properties copied to clipboard")

    def _paste_to_canvas(self):
        canvas = App.canvas
        if not canvas or not HAS_TEXT_ITEM:
            self._copy_text()
            return
        try:
            if self.mol and self.mol.atoms:
                cx = sum(a.x for a in self.mol.atoms) / len(self.mol.atoms)
                cy = max(a.y for a in self.mol.atoms) + Settings.bond_length * 1.4
            else:
                cx, cy = 150.0, 150.0
            txt_item = Text(cx, cy, self.body_text)
            canvas.addItem(txt_item)
            canvas.save_state_to_undo_stack("Insert Calculated Properties")
            if App.window:
                App.window.showStatus("Inserted properties onto canvas")
        except Exception:
            self._copy_text()


class SelectPropertiesDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Select Properties to Calculate")
        self.resize(380, 500)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Choose properties included in 'Selected Properties':"))

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        inner = QWidget()
        v = QVBoxLayout(inner)
        self.checks = {}
        for key, label in ALL_PROPERTY_KEYS:
            cb = QCheckBox(label)
            cb.setChecked(key in DEFAULT_SELECTED)
            v.addWidget(cb)
            self.checks[key] = cb
        scroll.setWidget(inner)
        layout.addWidget(scroll)

        row = QHBoxLayout()
        all_btn = QPushButton("Select All")
        all_btn.clicked.connect(lambda: [cb.setChecked(True) for cb in self.checks.values()])
        row.addWidget(all_btn)

        none_btn = QPushButton("Clear All")
        none_btn.clicked.connect(lambda: [cb.setChecked(False) for cb in self.checks.values()])
        row.addWidget(none_btn)

        ok_btn = QPushButton("Calculate Now")
        ok_btn.clicked.connect(self._save_and_run)
        row.addWidget(ok_btn)
        layout.addLayout(row)

    def _save_and_run(self):
        DEFAULT_SELECTED.clear()
        for k, cb in self.checks.items():
            if cb.isChecked():
                DEFAULT_SELECTED.add(k)
        self.accept()
        calculate_property_mode("Selected Properties")


def calculate_property_mode(mode_key):
    canvas = App.canvas
    if not canvas:
        return
    mols = _get_target_molecules(canvas)
    if not mols:
        if App.window:
            App.window.showStatus("No structure found to calculate properties")
        return

    if mode_key == "Select Properties to Calculate...":
        dlg = SelectPropertiesDialog(App.window)
        _exec_dialog(dlg)
        return

    blocks = []
    for idx, mol in enumerate(mols, 1):
        props = compute_molecule_properties(mol)
        header = f"=== Structure {idx} ===" if len(mols) > 1 else ""
        if mode_key == "All Properties":
            lines = [f"{k} = {props[k]}" for k, _ in ALL_PROPERTY_KEYS if k in props]
        elif mode_key == "Selected Properties":
            lines = [f"{k} = {props[k]}" for k, _ in ALL_PROPERTY_KEYS if k in DEFAULT_SELECTED and k in props]
        else:
            lines = [f"{mode_key} = {props.get(mode_key, 'N/A')}"]
        block = (header + "\n" if header else "") + "\n".join(lines)
        blocks.append(block)

    full_text = "\n\n".join(blocks)
    if App.window and len(blocks) == 1 and mode_key not in ("All Properties", "Selected Properties"):
        App.window.showStatus(full_text)
    dlg = PropertyResultDialog(f"Calculate: {mode_key}", full_text, mol=mols[0], parent=App.window)
    _exec_dialog(dlg)
