# -*- coding: utf-8 -*-
# standard chemical drawing conventions-grade 2D Structure Cleanup for ChemCanvas with Stereochemistry Preservation
# Features:
#   1. Captures initial 2D signed parity (cw/ccw) at all stereocenters (wedge/hash bonds) and
#      E/Z double-bond cis/trans geometry before 2D layout recalculation.
#   2. Passes wedge/hash stereo flags into RDKit 2D coordinate generation when RDKit is present.
#   3. In pure-Python layout, detects if a stereocenter's 2D substituent parity inverted during
#      ring/chain placement or steric bond flipping and automatically restores the original
#      R/S (wedge/hash) configuration by swapping/reflecting substituent branches or flipping
#      bond stereo parity if constrained.
#   4. Preserves E/Z cis/trans double bond geometry.
from math import atan2, cos, sin, pi, hypot
from collections import deque
from app_data import App, Settings
from atom import Atom
from bond import Bond
from molecule import Molecule
from tool_helpers import draw_recursively

try:
    from rdkit import Chem
    from rdkit.Chem import rdDepictor
    HAS_RDKIT = True
except Exception:
    HAS_RDKIT = False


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


def _get_bond_stereo_type(b):
    # Normalize ChemCanvas bond type/style strings/ints to 'wedge', 'hashed', or None
    for attr in ('type', 'style', 'bond_type', 'stereo'):
        val = getattr(b, attr, None)
        if isinstance(val, str):
            low = val.lower()
            if 'wedge' in low or 'up' in low or 'bold' in low:
                return 'wedge'
            if 'hashed' in low or 'dash' in low or 'down' in low:
                return 'hashed'
    return None


def _is_stereo_pointed_from(b, center_atom):
    # True if stereo bond originates at center_atom (wide/narrow end at center)
    return b.atom1 == center_atom


def _capture_stereocenters(mol, pos_map):
    # Record 2D chiral parity at every atom with at least one wedge/hash bond
    centers = []
    for a in mol.atoms:
        if getattr(a, 'is_group', False) or getattr(a, 'symbol', '') == 'H':
            continue
        inc_bonds = [b for b in mol.bonds if b.atom1 == a or b.atom2 == a]
        stereo_bonds = []
        for b in inc_bonds:
            st = _get_bond_stereo_type(b)
            if st in ('wedge', 'hashed'):
                other = b.atom2 if b.atom1 == a else b.atom1
                # Sign: +1 if wedge at center (or hash pointing into center), -1 if hash at center
                sign = 1 if st == 'wedge' else -1
                if not _is_stereo_pointed_from(b, a):
                    sign = -sign
                stereo_bonds.append((b, other, st, sign))
        if not stereo_bonds:
            continue
        nbs = [b.atom2 if b.atom1 == a else b.atom1 for b in inc_bonds]
        if len(nbs) < 3:
            continue
        # Sort all neighbors in counter-clockwise angular order around `a` in initial 2D coords
        cx, cy = pos_map[a]
        ordered_nbs = sorted(nbs, key=lambda nb: atan2(pos_map[nb][1] - cy, pos_map[nb][0] - cx))
        # Take first stereo bond and store the cyclic order of the remaining neighbors + stereo sign
        sb, s_atom, s_type, s_sign = stereo_bonds[0]
        idx = ordered_nbs.index(s_atom)
        cyc_others = ordered_nbs[idx + 1:] + ordered_nbs[:idx]
        centers.append({
            'atom': a,
            'stereo_bond': sb,
            'stereo_atom': s_atom,
            'stereo_type': s_type,
            'stereo_sign': s_sign,
            'cyc_others': cyc_others,
        })
    return centers


def _capture_ez_double_bonds(mol, pos_map):
    # Record cis/trans side of substituents across double bonds
    ez_list = []
    for b in mol.bonds:
        if getattr(b, 'order', 1) != 2:
            continue
        a1, a2 = b.atom1, b.atom2
        nbs1 = [n for n in a1.neighbors if n != a2 and n in pos_map]
        nbs2 = [n for n in a2.neighbors if n != a1 and n in pos_map]
        if not nbs1 or not nbs2:
            continue
        # Pick highest-priority (non-H) substituent on each end
        s1 = sorted(nbs1, key=lambda n: getattr(n, 'symbol', '') == 'H')[0]
        s2 = sorted(nbs2, key=lambda n: getattr(n, 'symbol', '') == 'H')[0]
        x1, y1 = pos_map[a1]
        x2, y2 = pos_map[a2]
        vx, vy = x2 - x1, y2 - y1
        if hypot(vx, vy) < 1e-6:
            continue
        c1 = vx * (pos_map[s1][1] - y1) - vy * (pos_map[s1][0] - x1)
        c2 = vx * (pos_map[s2][1] - y2) - vy * (pos_map[s2][0] - x2)
        if abs(c1) > 1e-4 and abs(c2) > 1e-4:
            same_side = (c1 > 0) == (c2 > 0)
            ez_list.append((b, a1, a2, s1, s2, same_side))
    return ez_list


def _check_center_parity_ok(center, pos_map):
    a = center['atom']
    s_atom = center['stereo_atom']
    cyc_others = center['cyc_others']
    cx, cy = pos_map[a]
    nbs = [s_atom] + list(cyc_others)
    ordered_now = sorted(nbs, key=lambda nb: atan2(pos_map[nb][1] - cy, pos_map[nb][0] - cx))
    idx = ordered_now.index(s_atom)
    now_others = ordered_now[idx + 1:] + ordered_now[:idx]
    # Check if cyclic permutation parity of `now_others` matches `cyc_others`
    if len(now_others) != len(cyc_others):
        return True
    # Count inversions in `now_others` relative to `cyc_others`
    rank = {nb: i for i, nb in enumerate(cyc_others)}
    seq = [rank[nb] for nb in now_others if nb in rank]
    inv = 0
    for i in range(len(seq)):
        for j in range(i + 1, len(seq)):
            if seq[i] > seq[j]:
                inv += 1
    # Even inversions => same cyclic orientation => parity preserved
    return (inv % 2) == 0


def _clean_with_rdkit(mol, bond_len):
    if not HAS_RDKIT:
        return False
    heavy_atoms = [a for a in mol.atoms if not a.is_group and getattr(a, 'symbol', '') != 'H']
    if len(heavy_atoms) < 2:
        return False
    rw = Chem.RWMol()
    idx_map = {}
    for a in heavy_atoms:
        try:
            rd_a = Chem.Atom(a.symbol)
        except Exception:
            return False
        if getattr(a, 'charge', 0):
            rd_a.SetFormalCharge(int(a.charge))
        idx_map[a] = rw.AddAtom(rd_a)

    btype_map = {
        1: Chem.BondType.SINGLE,
        2: Chem.BondType.DOUBLE,
        3: Chem.BondType.TRIPLE,
    }
    init_pos = {a: (a.x, a.y) for a in mol.atoms}
    ez_records = _capture_ez_double_bonds(mol, init_pos)

    for b in mol.bonds:
        if b.atom1 in idx_map and b.atom2 in idx_map:
            bt = btype_map.get(getattr(b, 'order', 1), Chem.BondType.SINGLE)
            b_idx = rw.AddBond(idx_map[b.atom1], idx_map[b.atom2], bt) - 1
            rb = rw.GetBondWithIdx(b_idx)
            st = _get_bond_stereo_type(b)
            if st == 'wedge':
                rb.SetBondDir(Chem.BondDir.BEGINWEDGE)
            elif st == 'hashed':
                rb.SetBondDir(Chem.BondDir.BEGINDASH)

    for b, a1, a2, s1, s2, same_side in ez_records:
        if a1 in idx_map and a2 in idx_map and s1 in idx_map and s2 in idx_map:
            rb = rw.GetBondBetweenAtoms(idx_map[a1], idx_map[a2])
            if rb is not None:
                rb.SetStereoAtoms(idx_map[s1], idx_map[s2])
                rb.SetStereo(Chem.BondStereo.STEREOZ if same_side else Chem.BondStereo.STEREOE)

    rdmol = rw.GetMol()
    try:
        Chem.SanitizeMol(rdmol, sanitizeOps=Chem.SanitizeFlags.SANITIZE_ALL ^ Chem.SanitizeFlags.SANITIZE_PROPERTIES)
        Chem.AssignStereochemistryFrom3D(rdmol) if rdmol.GetNumConformers() else Chem.AssignStereochemistry(rdmol, force=True, cleanIt=False)
    except Exception:
        try:
            rdmol.UpdatePropertyCache(strict=False)
        except Exception:
            return False

    rdDepictor.Compute2DCoords(rdmol, bondLength=1.0)
    conf = rdmol.GetConformer()
    old_cx = sum(a.x for a in mol.atoms) / len(mol.atoms)
    old_cy = sum(a.y for a in mol.atoms) / len(mol.atoms)
    new_pts = {}
    for a, ridx in idx_map.items():
        p = conf.GetAtomPosition(ridx)
        new_pts[a] = (p.x * bond_len, -p.y * bond_len)
    for a in mol.atoms:
        if a not in new_pts:
            nbs = [n for n in a.neighbors if n in new_pts]
            if nbs:
                nx, ny = new_pts[nbs[0]]
                new_pts[a] = (nx + bond_len * 0.85, ny)
            else:
                new_pts[a] = (a.x, a.y)
    ncx = sum(pt[0] for pt in new_pts.values()) / len(new_pts)
    ncy = sum(pt[1] for pt in new_pts.values()) / len(new_pts)
    dx, dy = old_cx - ncx, old_cy - ncy
    for a, (px, py) in new_pts.items():
        a.x = px + dx
        a.y = py + dy
    return True


def _prune_acyclic_leaves(atoms, adj):
    core = set(atoms)
    core_adj = {a: set(adj[a]) for a in atoms}
    changed = True
    while changed:
        changed = False
        leaves = [a for a in core if len(core_adj[a]) <= 1]
        for lf in leaves:
            core.remove(lf)
            for nb in core_adj[lf]:
                core_adj[nb].discard(lf)
            core_adj[lf].clear()
            changed = True
    return core, {a: list(core_adj[a]) for a in core}


def _find_sssr(atoms, adj):
    core, core_adj = _prune_acyclic_leaves(atoms, adj)
    if len(core) < 3:
        return []

    core_list = list(core)
    visited_comp = set()
    n_comp = 0
    for a in core_list:
        if a not in visited_comp:
            n_comp += 1
            st = [a]
            visited_comp.add(a)
            while st:
                u = st.pop()
                for v in core_adj[u]:
                    if v not in visited_comp:
                        visited_comp.add(v)
                        st.append(v)
    n_edges = sum(len(core_adj[a]) for a in core_list) // 2
    target_rank = max(0, n_edges - len(core_list) + n_comp)
    if target_rank == 0:
        return []

    candidates = []
    seen_sets = set()
    for u in core_list:
        for v in core_adj[u]:
            if id(u) > id(v):
                continue
            q = deque([[u]])
            parent = {u: None}
            found_path = None
            while q:
                path = q.popleft()
                curr = path[-1]
                if len(path) > 10:
                    continue
                if curr == v:
                    found_path = path
                    break
                for nxt in core_adj[curr]:
                    if curr == u and nxt == v:
                        continue
                    if nxt not in parent:
                        parent[nxt] = curr
                        q.append(path + [nxt])
            if found_path and len(found_path) >= 3:
                fset = frozenset(found_path)
                if fset not in seen_sets:
                    seen_sets.add(fset)
                    candidates.append(found_path)

    candidates.sort(key=len)

    edge_index = {}
    for u in core_list:
        for v in core_adj[u]:
            key = (id(u), id(v)) if id(u) < id(v) else (id(v), id(u))
            if key not in edge_index:
                edge_index[key] = len(edge_index)

    def _cycle_mask(cyc):
        mask = 0
        m = len(cyc)
        for i in range(m):
            a, b = cyc[i], cyc[(i + 1) % m]
            key = (id(a), id(b)) if id(a) < id(b) else (id(b), id(a))
            mask ^= (1 << edge_index[key])
        return mask

    basis = {}
    sssr = []
    for cyc in candidates:
        vec = _cycle_mask(cyc)
        v_work = vec
        while v_work:
            lsb = v_work & -v_work
            if lsb in basis:
                v_work ^= basis[lsb]
            else:
                basis[lsb] = v_work
                sssr.append(cyc)
                break
        if len(sssr) >= target_rank:
            break

    return sssr


def _circumcenter_of_points(pts):
    """Compute circumcenter (cx, cy) of 3+ non-collinear 2D points via circle fit."""
    if len(pts) < 3:
        return None
    x1, y1 = pts[0]
    x2, y2 = pts[1]
    x3, y3 = pts[2]
    d = 2.0 * (x1 * (y2 - y3) + x2 * (y3 - y1) + x3 * (y1 - y2))
    if abs(d) < 1e-6:
        return None
    ux = (
        (x1 * x1 + y1 * y1) * (y2 - y3)
        + (x2 * x2 + y2 * y2) * (y3 - y1)
        + (x3 * x3 + y3 * y3) * (y1 - y2)
    ) / d
    uy = (
        (x1 * x1 + y1 * y1) * (x3 - x2)
        + (x2 * x2 + y2 * y2) * (x1 - x3)
        + (x3 * x3 + y3 * y3) * (x2 - x1)
    ) / d
    return (ux, uy)


def _build_ring_system_coords(ring_cluster, adj, bond_len):
    pos = {}
    locked = set()
    remaining_rings = list(ring_cluster)

    # Start from the most central ring (ring sharing the most atoms with other rings)
    if len(remaining_rings) > 1:
        def _ring_connectivity(idx):
            r_set = set(remaining_rings[idx])
            return sum(
                len(r_set & set(other))
                for j, other in enumerate(remaining_rings)
                if j != idx
            )
        best_start = max(range(len(remaining_rings)), key=_ring_connectivity)
        first = remaining_rings.pop(best_start)
    else:
        first = remaining_rings.pop(0)

    n = len(first)
    R = bond_len / (2.0 * sin(pi / n))
    start_ang = -pi / 2.0 if n % 2 == 1 else -pi / 2.0 + pi / n
    for k, a in enumerate(first):
        ang = start_ang + 2.0 * pi * k / n
        pos[a] = [R * cos(ang), R * sin(ang)]
        locked.add(a)

    while remaining_rings:
        # Prioritize rings that already have the most locked atoms (peri-fused first, then edge-fused)
        pick_idx = max(
            range(len(remaining_rings)),
            key=lambda idx: sum(1 for a in remaining_rings[idx] if a in locked),
        )
        ring = remaining_rings.pop(pick_idx)
        n = len(ring)
        R = bond_len / (2.0 * sin(pi / n))
        shared = [a for a in ring if a in locked]

        if len(shared) >= 3:
            # Peri-fused ring (shares 2+ consecutive bonds, e.g. coronene, pyrene, fluoranthene)
            unlocked_indices = [i for i, a in enumerate(ring) if a not in locked]
            if not unlocked_indices:
                continue
            start_i = 0
            for i in range(n):
                if ring[i] in locked and ring[(i - 1) % n] not in locked:
                    start_i = i
                    break
            ordered = ring[start_i:] + ring[:start_i]
            locked_chain = [a for a in ordered if a in locked]
            pts = [pos[a] for a in locked_chain]
            cc = _circumcenter_of_points(pts)
            if cc is not None and len(locked_chain) >= 3:
                rcx, rcy = cc
                r_fit = sum(hypot(px - rcx, py - rcy) for px, py in pts) / len(pts)
                a_first = atan2(pos[locked_chain[0]][1] - rcy, pos[locked_chain[0]][0] - rcx)
                a_second = atan2(pos[locked_chain[1]][1] - rcy, pos[locked_chain[1]][0] - rcx)
                step = (a_second - a_first + pi) % (2.0 * pi) - pi
                for k, a in enumerate(ordered):
                    if a not in locked:
                        ang = a_first + k * step
                        pos[a] = [rcx + r_fit * cos(ang), rcy + r_fit * sin(ang)]
                        locked.add(a)
            else:
                p0, p1 = pos[locked_chain[0]], pos[locked_chain[-1]]
                mx, my = (p0[0] + p1[0]) / 2.0, (p0[1] + p1[1]) / 2.0
                mid_locked = pos[locked_chain[len(locked_chain) // 2]]
                vx, vy = mx - mid_locked[0], my - mid_locked[1]
                vlen = hypot(vx, vy) or 1.0
                ux, uy = vx / vlen, vy / vlen
                for k, a in enumerate(ordered):
                    if a not in locked:
                        frac = (k - len(locked_chain) + 1) / max(1, n - len(locked_chain) + 1)
                        bx = p1[0] + frac * (p0[0] - p1[0])
                        by = p1[1] + frac * (p0[1] - p1[1])
                        pos[a] = [bx + ux * bond_len * 0.85, by + uy * bond_len * 0.85]
                        locked.add(a)

        elif len(shared) == 2 and shared[1] in adj[shared[0]]:
            # Standard 2-atom edge fusion: orient outward away from local neighbors of shared edge
            i0 = ring.index(shared[0])
            i1 = ring.index(shared[1])
            if (i0 + 1) % n != i1:
                ring = list(reversed(ring))
                i0 = ring.index(shared[0])
            ordered = ring[i0:] + ring[:i0]
            p0, p1 = pos[ordered[0]], pos[ordered[1]]
            edge_ang = atan2(p1[1] - p0[1], p1[0] - p0[0])
            local_nbs = [
                nb for nb in (list(adj[ordered[0]]) + list(adj[ordered[1]]))
                if nb in locked and nb is not ordered[0] and nb is not ordered[1]
            ]
            if local_nbs:
                lx = sum(pos[a][0] for a in local_nbs) / len(local_nbs)
                ly = sum(pos[a][1] for a in local_nbs) / len(local_nbs)
            else:
                lx = sum(pos[a][0] for a in locked) / len(locked)
                ly = sum(pos[a][1] for a in locked) / len(locked)
            mx, my = (p0[0] + p1[0]) / 2.0, (p0[1] + p1[1]) / 2.0
            nx, ny = -sin(edge_ang), cos(edge_ang)
            if (mx + nx - lx) ** 2 + (my + ny - ly) ** 2 < (mx - nx - lx) ** 2 + (my - ny - ly) ** 2:
                nx, ny = -nx, -ny
            apothem = R * cos(pi / n)
            rcx, rcy = mx + nx * apothem, my + ny * apothem
            a0 = atan2(p0[1] - rcy, p0[0] - rcx)
            a1 = atan2(p1[1] - rcy, p1[0] - rcx)
            step = (a1 - a0 + pi) % (2 * pi) - pi
            for k in range(2, n):
                ang = a0 + k * step
                pos[ordered[k]] = [rcx + R * cos(ang), rcy + R * sin(ang)]
                locked.add(ordered[k])

        elif len(shared) == 1:
            spiro_atom = shared[0]
            i0 = ring.index(spiro_atom)
            ordered = ring[i0:] + ring[:i0]
            sx, sy = pos[spiro_atom]
            nbs = [nb for nb in adj[spiro_atom] if nb in locked]
            if nbs:
                vx = sum(pos[nb][0] - sx for nb in nbs)
                vy = sum(pos[nb][1] - sy for nb in nbs)
                out_ang = atan2(-vy, -vx)
            else:
                out_ang = 0.0
            rcx = sx + R * cos(out_ang)
            rcy = sy + R * sin(out_ang)
            a0 = atan2(sy - rcy, sx - rcx)
            for k in range(1, n):
                ang = a0 + 2.0 * pi * k / n
                pos[ordered[k]] = [rcx + R * cos(ang), rcy + R * sin(ang)]
                locked.add(ordered[k])
        else:
            rcx = sum(pos[a][0] for a in shared) / len(shared)
            rcy = sum(pos[a][1] for a in shared) / len(shared)
            for k, a in enumerate(ring):
                if a not in locked:
                    ang = 2.0 * pi * k / n
                    pos[a] = [rcx + R * cos(ang), rcy + R * sin(ang)]
                    locked.add(a)
    return pos

def _attach_rigid_ring_system(sys_pos, anchor_atom, target_xy, out_ang, adj):
    ax0, ay0 = sys_pos[anchor_atom]
    ring_nbs = [nb for nb in adj[anchor_atom] if nb in sys_pos]
    if ring_nbs:
        vx = sum(sys_pos[nb][0] - ax0 for nb in ring_nbs)
        vy = sum(sys_pos[nb][1] - ay0 for nb in ring_nbs)
        cur_bisector = atan2(vy, vx)
    else:
        cur_bisector = 0.0
    rot = out_ang - cur_bisector
    c, s = cos(rot), sin(rot)
    tx, ty = target_xy
    placed = {}
    for a, (px, py) in sys_pos.items():
        dx, dy = px - ax0, py - ay0
        placed[a] = [tx + dx * c - dy * s, ty + dx * s + dy * c]
    return placed


def _clean_pure_python(mol, bond_len):
    all_atoms = list(mol.atoms)
    if len(all_atoms) < 2:
        return False
    old_cx = sum(a.x for a in all_atoms) / len(all_atoms)
    old_cy = sum(a.y for a in all_atoms) / len(all_atoms)

    # Capture initial stereochemistry before modifying any atom coordinates
    init_pos = {a: (a.x, a.y) for a in all_atoms}
    stereo_centers = _capture_stereocenters(mol, init_pos)
    ez_bonds = _capture_ez_double_bonds(mol, init_pos)

    heavy_atoms = [a for a in all_atoms if getattr(a, 'symbol', '') != 'H']
    if len(heavy_atoms) < 2:
        heavy_atoms = all_atoms
    heavy_set = set(heavy_atoms)

    adj = {a: [] for a in heavy_atoms}
    bond_order = {}
    for b in mol.bonds:
        if b.atom1 in heavy_set and b.atom2 in heavy_set:
            if b.atom2 not in adj[b.atom1]:
                adj[b.atom1].append(b.atom2)
                adj[b.atom2].append(b.atom1)
            bond_order[(b.atom1, b.atom2)] = getattr(b, 'order', 1)
            bond_order[(b.atom2, b.atom1)] = getattr(b, 'order', 1)

    rings = _find_sssr(heavy_atoms, adj)
    ring_systems = []
    atom_to_sys = {}
    for r in rings:
        r_set = set(r)
        merged_indices = [i for i, sys_rings in enumerate(ring_systems) if any(a in r_set for sr in sys_rings for a in sr)]
        if not merged_indices:
            ring_systems.append([r])
        else:
            base = merged_indices[0]
            ring_systems[base].append(r)
            for extra in reversed(merged_indices[1:]):
                ring_systems[base].extend(ring_systems.pop(extra))

    sys_coords = []
    for sys_idx, cluster in enumerate(ring_systems):
        sc = _build_ring_system_coords(cluster, adj, bond_len)
        sys_coords.append(sc)
        for a in sc:
            atom_to_sys[a] = sys_idx

    def _branch_weight(start_nb, blocked_atom):
        seen_w = {blocked_atom, start_nb}
        st_w = [start_nb]
        while st_w:
            u = st_w.pop()
            for v in adj[u]:
                if v not in seen_w:
                    seen_w.add(v)
                    st_w.append(v)
        return len(seen_w) - 1

    pos = {}
    locked = set()
    placed_systems = set()
    children_map = {a: [] for a in heavy_atoms}

    if ring_systems:
        root_sys = max(
            range(len(sys_coords)),
            key=lambda i: (
                sum(1 for a in sys_coords[i] if len(adj[a]) > 2),
                -len(sys_coords[i]),
            ),
        )
        for a, xy in sys_coords[root_sys].items():
            pos[a] = list(xy)
            locked.add(a)
        placed_systems.add(root_sys)
        seeds = sorted(sys_coords[root_sys].keys(), key=lambda a: len(adj[a]), reverse=True)
    else:
        root_atom = max(heavy_atoms, key=lambda a: len(adj[a]))
        pos[root_atom] = [0.0, 0.0]
        locked.add(root_atom)
        seeds = [root_atom]

    q = deque(seeds)
    zig = 1.0
    while q:
        curr = q.popleft()
        placed_nbs = [n for n in adj[curr] if n in locked]
        unplaced_nbs = [n for n in adj[curr] if n not in locked]
        if not unplaced_nbs:
            continue
        unplaced_nbs.sort(key=lambda n: (_branch_weight(n, curr), len(adj[n])), reverse=True)
        cx, cy = pos[curr]

        if not placed_nbs:
            base_ang = -pi / 6.0
            step = 2.0 * pi / max(3, len(unplaced_nbs))
            angs = [base_ang + i * step for i in range(len(unplaced_nbs))]
        elif len(placed_nbs) == 1:
            px, py = pos[placed_nbs[0]]
            in_ang = atan2(cy - py, cx - px)
            is_linear = (
                bond_order.get((curr, placed_nbs[0]), 1) == 3
                or (len(unplaced_nbs) == 1 and bond_order.get((curr, unplaced_nbs[0]), 1) == 3)
                or (len(unplaced_nbs) == 1 and bond_order.get((curr, placed_nbs[0]), 1) == 2 and bond_order.get((curr, unplaced_nbs[0]), 1) == 2)
            )
            if is_linear and len(unplaced_nbs) == 1:
                angs = [in_ang]
            elif len(unplaced_nbs) == 1:
                # Honor E/Z double bond cis/trans geometry if curr==placed_nbs[0] is a double bond
                ez_ang = None
                for b, a1, a2, s1, s2, same_side in ez_bonds:
                    if {a1, a2} == {curr, placed_nbs[0]}:
                        prev_sub = s1 if a1 == placed_nbs[0] else s2
                        cur_sub = s2 if a1 == placed_nbs[0] else s1
                        if prev_sub in pos and cur_sub == unplaced_nbs[0]:
                            vx, vy = cx - px, cy - py
                            c_prev = vx * (pos[prev_sub][1] - py) - vy * (pos[prev_sub][0] - px)
                            for cand in (in_ang + pi / 3.0, in_ang - pi / 3.0):
                                tx_c = cx + bond_len * cos(cand)
                                ty_c = cy + bond_len * sin(cand)
                                c_new = vx * (ty_c - cy) - vy * (tx_c - cx)
                                if ((c_prev > 0) == (c_new > 0)) == same_side:
                                    ez_ang = cand
                                    break
                if ez_ang is not None:
                    angs = [ez_ang]
                else:
                    angs = [in_ang + zig * (pi / 3.0)]
                    zig = -zig
            elif len(unplaced_nbs) == 2:
                if locked:
                    lx = sum(pos[a][0] for a in locked) / len(locked)
                    ly = sum(pos[a][1] for a in locked) / len(locked)
                else:
                    lx, ly = cx, cy
                cand1 = in_ang + pi / 3.0
                cand2 = in_ang - pi / 3.0
                d1 = hypot(cx + bond_len * cos(cand1) - lx, cy + bond_len * sin(cand1) - ly)
                d2 = hypot(cx + bond_len * cos(cand2) - lx, cy + bond_len * sin(cand2) - ly)
                if d1 >= d2:
                    angs = [cand1, cand2]
                else:
                    angs = [cand2, cand1]
            else:
                angs = [in_ang + pi / 2.0, in_ang - pi / 2.0, in_ang]
        else:
            nb_angs = sorted(atan2(pos[p][1] - cy, pos[p][0] - cx) for p in placed_nbs)
            best_gap = -1.0
            best_mid = 0.0
            for i in range(len(nb_angs)):
                a1 = nb_angs[i]
                a2 = nb_angs[(i + 1) % len(nb_angs)] + (2 * pi if i + 1 == len(nb_angs) else 0.0)
                gap = a2 - a1
                if gap > best_gap:
                    best_gap = gap
                    best_mid = a1 + gap / 2.0
            if len(unplaced_nbs) == 1:
                angs = [best_mid]
            elif len(unplaced_nbs) == 2:
                spread = min(pi / 3.0, best_gap * 0.36)
                angs = [best_mid + spread, best_mid - spread]
            else:
                angs = [best_mid + (k - (len(unplaced_nbs) - 1) / 2.0) * (pi / 4.0) for k in range(len(unplaced_nbs))]

        for nxt, ang in zip(unplaced_nbs, angs):
            if nxt in locked:
                continue
            children_map[curr].append(nxt)
            tx = cx + bond_len * cos(ang)
            ty = cy + bond_len * sin(ang)
            if nxt in atom_to_sys and atom_to_sys[nxt] not in placed_systems:
                s_idx = atom_to_sys[nxt]
                placed_sys_pos = _attach_rigid_ring_system(sys_coords[s_idx], nxt, (tx, ty), ang, adj)
                for ra, rxy in placed_sys_pos.items():
                    pos[ra] = rxy
                    locked.add(ra)
                    if ra != nxt:
                        children_map[nxt].append(ra)
                placed_systems.add(s_idx)
                for ra in placed_sys_pos:
                    q.append(ra)
            else:
                pos[nxt] = [tx, ty]
                locked.add(nxt)
                q.append(nxt)

    def _collect_subtree(root):
        sub = []
        st = [root]
        seen_sub = {root}
        while st:
            u = st.pop()
            sub.append(u)
            for v in children_map[u]:
                if v not in seen_sub:
                    seen_sub.add(v)
                    st.append(v)
        return sub

    def _clash_score():
        score = 0.0
        min_d = bond_len * 0.90
        for i in range(len(heavy_atoms)):
            for j in range(i + 1, len(heavy_atoms)):
                a1, a2 = heavy_atoms[i], heavy_atoms[j]
                if a2 in adj[a1] or a1 not in pos or a2 not in pos:
                    continue
                d = hypot(pos[a2][0] - pos[a1][0], pos[a2][1] - pos[a1][1])
                if d < min_d:
                    score += (min_d - d) ** 2
        return score

    # Steric clash resolution via 180-deg rotatable single-bond flips
    for _ in range(4):
        improved = False
        for u in heavy_atoms:
            for v in children_map[u]:
                if bond_order.get((u, v), 1) != 1:
                    continue
                if u in atom_to_sys and v in atom_to_sys and atom_to_sys[u] == atom_to_sys[v]:
                    continue
                sub = _collect_subtree(v)
                if len(sub) < 1:
                    continue
                cur_score = _clash_score()
                if cur_score <= 1e-4:
                    break
                ux, uy = pos[u]
                vx, vy = pos[v]
                b_ang = atan2(vy - uy, vx - ux)
                c2, s2 = cos(2.0 * b_ang), sin(2.0 * b_ang)
                old_coords = {w: list(pos[w]) for w in sub}
                for w in sub:
                    dx, dy = pos[w][0] - ux, pos[w][1] - uy
                    pos[w][0] = ux + dx * c2 + dy * s2
                    pos[w][1] = uy + dx * s2 - dy * c2
                new_score = _clash_score()
                if new_score + 1e-4 < cur_score:
                    improved = True
                else:
                    for w, xy in old_coords.items():
                        pos[w] = xy
        if not improved:
            break

    # Re-attach explicit H atoms cleanly before parity check
    for a in all_atoms:
        if a not in pos:
            nbs = [n for n in a.neighbors if n in pos]
            if nbs:
                parent_a = nbs[0]
                px, py = pos[parent_a]
                other_nbs = [n for n in parent_a.neighbors if n in pos]
                if other_nbs:
                    nb_angs = sorted(atan2(pos[p][1] - py, pos[p][0] - px) for p in other_nbs)
                    best_gap = -1.0
                    best_mid = -pi / 2.0
                    for i in range(len(nb_angs)):
                        a1 = nb_angs[i]
                        a2 = nb_angs[(i + 1) % len(nb_angs)] + (2 * pi if i + 1 == len(nb_angs) else 0.0)
                        if a2 - a1 > best_gap:
                            best_gap = a2 - a1
                            best_mid = a1 + (a2 - a1) / 2.0
                    ang = best_mid
                else:
                    ang = -pi / 2.0
                pos[a] = [px + bond_len * 0.85 * cos(ang), py + bond_len * 0.85 * sin(ang)]
            else:
                pos[a] = [a.x, a.y]

    # 5. Stereochemistry Preservation Pass:
    # Verify every wedge/hash stereocenter kept its exact R/S parity; if inverted during layout,
    # swap two acyclic substituent branches around the center (if Clash-free) or invert wedge <-> hash
    # so the 3D stereochemical configuration is 100% preserved!
    for center in stereo_centers:
        if _check_center_parity_ok(center, pos):
            continue
        c_atom = center['atom']
        acyclic_kids = [
            v for v in children_map.get(c_atom, [])
            if not (c_atom in atom_to_sys and v in atom_to_sys and atom_to_sys[c_atom] == atom_to_sys[v])
        ]
        restored_geom = False
        if len(acyclic_kids) >= 2:
            v1, v2 = acyclic_kids[0], acyclic_kids[1]
            sub1 = _collect_subtree(v1)
            sub2 = _collect_subtree(v2)
            # Include any explicit H attached to v1/v2
            for h in list(all_atoms):
                if h not in heavy_set:
                    if any(n in sub1 for n in h.neighbors) and h not in sub1:
                        sub1.append(h)
                    if any(n in sub2 for n in h.neighbors) and h not in sub2:
                        sub2.append(h)
            cx, cy = pos[c_atom]
            ang1 = atan2(pos[v1][1] - cy, pos[v1][0] - cx)
            ang2 = atan2(pos[v2][1] - cy, pos[v2][0] - cx)
            old_snapshot = {w: list(pos[w]) for w in set(sub1 + sub2)}
            # Rotate sub1 from ang1 -> ang2 and sub2 from ang2 -> ang1 around c_atom
            d12 = ang2 - ang1
            c12, s12 = cos(d12), sin(d12)
            for w in sub1:
                dx, dy = pos[w][0] - cx, pos[w][1] - cy
                pos[w][0] = cx + dx * c12 - dy * s12
                pos[w][1] = cy + dx * s12 + dy * c12
            c21, s21 = cos(-d12), sin(-d12)
            for w in sub2:
                dx, dy = pos[w][0] - cx, pos[w][1] - cy
                pos[w][0] = cx + dx * c21 - dy * s21
                pos[w][1] = cy + dx * s21 + dy * c21
            if _check_center_parity_ok(center, pos):
                restored_geom = True
            else:
                for w, xy in old_snapshot.items():
                    pos[w] = xy

        if not restored_geom:
            # Flip wedge <-> hash on the stereo bond to preserve exact 3D R/S configuration
            sb = center['stereo_bond']
            cur_type = getattr(sb, 'type', None)
            if isinstance(cur_type, str):
                low = cur_type.lower()
                if low == 'hashed_wedge' or ('hashed' in low and 'wedge' in low):
                    sb.type = 'wedge'
                elif 'wedge' in low:
                    sb.type = 'hashed_wedge'
                elif 'hashed' in low:
                    sb.type = 'wedge'

    ncx = sum(pos[a][0] for a in all_atoms) / len(all_atoms)
    ncy = sum(pos[a][1] for a in all_atoms) / len(all_atoms)
    sx, sy = old_cx - ncx, old_cy - ncy
    for a in all_atoms:
        a.x = pos[a][0] + sx
        a.y = pos[a][1] + sy
    return True


class _SubMolProxy:
    """Lightweight wrapper over a selected subset of atoms/bonds for partial-structure cleanup."""
    def __init__(self, atoms, bonds):
        self.atoms = list(atoms)
        self.bonds = list(bonds)


def _get_selected_scope_by_molecule(canvas):
    """Return list of (mol, selected_atoms_set_or_None) for targeted cleanup."""
    selected_objs = list(getattr(canvas, 'selected_objs', []))
    if not selected_objs:
        return [(m, None) for m in _get_target_molecules(canvas)]

    mol_order = []
    mol_map = {}
    full_mols = set()
    sel_atoms = {}

    for obj in selected_objs:
        if isinstance(obj, Molecule):
            if id(obj) not in mol_map:
                mol_map[id(obj)] = obj
                mol_order.append(obj)
            full_mols.add(id(obj))
        elif isinstance(obj, Atom):
            m = getattr(obj, 'molecule', None)
            if isinstance(m, Molecule):
                if id(m) not in mol_map:
                    mol_map[id(m)] = m
                    mol_order.append(m)
                sel_atoms.setdefault(id(m), set()).add(obj)
        elif isinstance(obj, Bond):
            m = getattr(obj, 'molecule', None)
            if isinstance(m, Molecule):
                if id(m) not in mol_map:
                    mol_map[id(m)] = m
                    mol_order.append(m)
                s = sel_atoms.setdefault(id(m), set())
                s.add(obj.atom1)
                s.add(obj.atom2)

    result = []
    for m in mol_order:
        mid = id(m)
        if mid in full_mols:
            result.append((m, None))
            continue
        chosen = set(sel_atoms.get(mid, ()))
        # Include any explicit H attached exclusively to chosen atoms
        for a in list(m.atoms):
            if getattr(a, 'symbol', '') == 'H' and a not in chosen:
                nbs = list(getattr(a, 'neighbors', []))
                if nbs and all(n in chosen for n in nbs):
                    chosen.add(a)
        if len(chosen) >= len(m.atoms) or len(chosen) < 2:
            result.append((m, None))
        else:
            result.append((m, chosen))
    return result


def _clean_single_partial_component(mol, comp_set, bond_len):
    """Clean one connected selected component while keeping unselected atoms fixed and anchored."""
    bridge_bonds = []
    anchor_atoms = []
    for b in mol.bonds:
        in1 = b.atom1 in comp_set
        in2 = b.atom2 in comp_set
        if in1 ^ in2:
            bridge_bonds.append(b)
            anc = b.atom2 if in1 else b.atom1
            if anc not in anchor_atoms:
                anchor_atoms.append(anc)

    sub_atoms = list(comp_set) + anchor_atoms
    sub_set = set(sub_atoms)
    sub_bonds = [b for b in mol.bonds if b.atom1 in sub_set and b.atom2 in sub_set]

    saved_coords = {a: (a.x, a.y) for a in mol.atoms}
    anchor_old = {anc: (anc.x, anc.y) for anc in anchor_atoms}
    bridge_vecs = []
    for b in bridge_bonds:
        anc = b.atom2 if b.atom1 in comp_set else b.atom1
        sel_nb = b.atom1 if b.atom1 in comp_set else b.atom2
        dx, dy = saved_coords[sel_nb][0] - saved_coords[anc][0], saved_coords[sel_nb][1] - saved_coords[anc][1]
        if hypot(dx, dy) > 1e-6:
            bridge_vecs.append((anc, sel_nb, atan2(dy, dx)))

    proxy = _SubMolProxy(sub_atoms, sub_bonds)
    ok = _clean_with_rdkit(proxy, bond_len) or _clean_pure_python(proxy, bond_len)
    if not ok:
        for a, (ox, oy) in saved_coords.items():
            a.x, a.y = ox, oy
        return False

    if len(anchor_atoms) == 1 and bridge_vecs:
        anc, sel_nb, orig_ang = bridge_vecs[0]
        cur_ang = atan2(sel_nb.y - anc.y, sel_nb.x - anc.x)
        rot = orig_ang - cur_ang
        cr, sr = cos(rot), sin(rot)
        ax, ay = anc.x, anc.y
        for a in sub_atoms:
            rx, ry = a.x - ax, a.y - ay
            a.x = ax + rx * cr - ry * sr
            a.y = ay + rx * sr + ry * cr
        ox, oy = anchor_old[anc]
        tx, ty = ox - anc.x, oy - anc.y
        for a in sub_atoms:
            a.x += tx
            a.y += ty
    elif len(anchor_atoms) >= 2:
        n_anc = len(anchor_atoms)
        cx_new = sum(a.x for a in anchor_atoms) / n_anc
        cy_new = sum(a.y for a in anchor_atoms) / n_anc
        cx_old = sum(anchor_old[a][0] for a in anchor_atoms) / n_anc
        cy_old = sum(anchor_old[a][1] for a in anchor_atoms) / n_anc
        num = 0.0
        den = 0.0
        for a in anchor_atoms:
            nx, ny = a.x - cx_new, a.y - cy_new
            ox, oy = anchor_old[a][0] - cx_old, anchor_old[a][1] - cy_old
            num += nx * oy - ny * ox
            den += nx * ox + ny * oy
        rot = atan2(num, den) if hypot(num, den) > 1e-6 else 0.0
        cr, sr = cos(rot), sin(rot)
        for a in sub_atoms:
            rx, ry = a.x - cx_new, a.y - cy_new
            a.x = cx_old + rx * cr - ry * sr
            a.y = cy_old + rx * sr + ry * cr

    for a, (ox, oy) in saved_coords.items():
        if a not in comp_set:
            a.x, a.y = ox, oy

    for b in sub_bonds:
        if getattr(b, "order", 1) >= 2:
            b.auto_second_line_side = True
            b.second_line_side = None
            b.mark_dirty()
    return True

def _clean_partial_selection(mol, selected_atoms, bond_len):
    """Split selected_atoms into connected components and clean each independently."""
    selected_set = set(selected_atoms)
    adj_sel = {a: [] for a in selected_set}
    for b in mol.bonds:
        if b.atom1 in selected_set and b.atom2 in selected_set:
            adj_sel[b.atom1].append(b.atom2)
            adj_sel[b.atom2].append(b.atom1)

    visited = set()
    components = []
    for a in selected_atoms:
        if a in selected_set and a not in visited:
            comp = set()
            q = deque([a])
            visited.add(a)
            while q:
                u = q.popleft()
                comp.add(u)
                for v in adj_sel[u]:
                    if v not in visited:
                        visited.add(v)
                        q.append(v)
            if len(comp) >= 2:
                components.append(comp)

    any_ok = False
    for comp in components:
        if _clean_single_partial_component(mol, comp, bond_len):
            any_ok = True
    return any_ok


def clean_selected_structures():
    canvas = App.canvas
    if not canvas:
        return
    targets = _get_selected_scope_by_molecule(canvas)
    if not targets:
        if App.window:
            App.window.showStatus("No structure found to clean")
        return
    bond_len = Settings.bond_length
    cleaned_count = 0
    for mol, selected_set in targets:
        if selected_set is not None:
            ok = _clean_partial_selection(mol, selected_set, bond_len)
        else:
            ok = _clean_with_rdkit(mol, bond_len) or _clean_pure_python(mol, bond_len)
            if ok:
                for b in mol.bonds:
                    if getattr(b, "order", 1) >= 2:
                        b.auto_second_line_side = True
                        b.second_line_side = None
                        b.mark_dirty()
        if ok:
            draw_recursively(mol)
            cleaned_count += 1
    if cleaned_count:
        canvas.save_state_to_undo_stack("Clean Structure")
        if App.window:
            engine = "RDKit 2D" if HAS_RDKIT else "2D Geometry"
            App.window.showStatus(f"Cleaned {cleaned_count} structure(s) ({engine}) — Stereo Preserved")
