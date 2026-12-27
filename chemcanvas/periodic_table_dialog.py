# -*- coding: utf-8 -*-
"""Lightweight Periodic Table dialog for ChemCanvas (Qt6 / PySide6 / Qt5)."""

try:
    from PyQt6.QtWidgets import (
        QDialog, QVBoxLayout, QHBoxLayout, QGridLayout, QPushButton,
        QLineEdit, QLabel, QScrollArea, QWidget, QButtonGroup, QFrame
    )
    from PyQt6.QtCore import Qt
    _IS_QT6 = True
except ImportError:
    try:
        from PyQt5.QtWidgets import (
            QDialog, QVBoxLayout, QHBoxLayout, QGridLayout, QPushButton,
            QLineEdit, QLabel, QScrollArea, QWidget, QButtonGroup, QFrame
        )
        from PyQt5.QtCore import Qt
        _IS_QT6 = False
    except ImportError:
        from PySide6.QtWidgets import (
            QDialog, QVBoxLayout, QHBoxLayout, QGridLayout, QPushButton,
            QLineEdit, QLabel, QScrollArea, QWidget, QButtonGroup, QFrame
        )
        from PySide6.QtCore import Qt
        _IS_QT6 = True

from app_data import App

# (atomic_number, symbol, name, period, group, category, state, metal_class, radioactive, mass)
ELEMENTS = [
    (1, "H", "Hydrogen", 1, 1, "nonmetal", "gas", "nonmetal", False, 1.008),
    (2, "He", "Helium", 1, 18, "noble", "gas", "nonmetal", False, 4.003),
    (3, "Li", "Lithium", 2, 1, "metal", "solid", "metal", False, 6.94),
    (4, "Be", "Beryllium", 2, 2, "metal", "solid", "metal", False, 9.012),
    (5, "B", "Boron", 2, 13, "metalloid", "solid", "metalloid", False, 10.81),
    (6, "C", "Carbon", 2, 14, "nonmetal", "solid", "nonmetal", False, 12.011),
    (7, "N", "Nitrogen", 2, 15, "nonmetal", "gas", "nonmetal", False, 14.007),
    (8, "O", "Oxygen", 2, 16, "nonmetal", "gas", "nonmetal", False, 15.999),
    (9, "F", "Fluorine", 2, 17, "halogen", "gas", "nonmetal", False, 18.998),
    (10, "Ne", "Neon", 2, 18, "noble", "gas", "nonmetal", False, 20.180),
    (11, "Na", "Sodium", 3, 1, "metal", "solid", "metal", False, 22.990),
    (12, "Mg", "Magnesium", 3, 2, "metal", "solid", "metal", False, 24.305),
    (13, "Al", "Aluminium", 3, 13, "metal", "solid", "metal", False, 26.982),
    (14, "Si", "Silicon", 3, 14, "metalloid", "solid", "metalloid", False, 28.086),
    (15, "P", "Phosphorus", 3, 15, "nonmetal", "solid", "nonmetal", False, 30.974),
    (16, "S", "Sulfur", 3, 16, "nonmetal", "solid", "nonmetal", False, 32.06),
    (17, "Cl", "Chlorine", 3, 17, "halogen", "gas", "nonmetal", False, 35.45),
    (18, "Ar", "Argon", 3, 18, "noble", "gas", "nonmetal", False, 39.948),
    (19, "K", "Potassium", 4, 1, "metal", "solid", "metal", False, 39.098),
    (20, "Ca", "Calcium", 4, 2, "metal", "solid", "metal", False, 40.078),
    (21, "Sc", "Scandium", 4, 3, "metal", "solid", "metal", False, 44.956),
    (22, "Ti", "Titanium", 4, 4, "metal", "solid", "metal", False, 47.867),
    (23, "V", "Vanadium", 4, 5, "metal", "solid", "metal", False, 50.942),
    (24, "Cr", "Chromium", 4, 6, "metal", "solid", "metal", False, 51.996),
    (25, "Mn", "Manganese", 4, 7, "metal", "solid", "metal", False, 54.938),
    (26, "Fe", "Iron", 4, 8, "metal", "solid", "metal", False, 55.845),
    (27, "Co", "Cobalt", 4, 9, "metal", "solid", "metal", False, 58.933),
    (28, "Ni", "Nickel", 4, 10, "metal", "solid", "metal", False, 58.693),
    (29, "Cu", "Copper", 4, 11, "metal", "solid", "metal", False, 63.546),
    (30, "Zn", "Zinc", 4, 12, "metal", "solid", "metal", False, 65.38),
    (31, "Ga", "Gallium", 4, 13, "metal", "solid", "metal", False, 69.723),
    (32, "Ge", "Germanium", 4, 14, "metalloid", "solid", "metalloid", False, 72.630),
    (33, "As", "Arsenic", 4, 15, "metalloid", "solid", "metalloid", False, 74.922),
    (34, "Se", "Selenium", 4, 16, "nonmetal", "solid", "nonmetal", False, 78.971),
    (35, "Br", "Bromine", 4, 17, "halogen", "liquid", "nonmetal", False, 79.904),
    (36, "Kr", "Krypton", 4, 18, "noble", "gas", "nonmetal", False, 83.798),
    (37, "Rb", "Rubidium", 5, 1, "metal", "solid", "metal", False, 85.468),
    (38, "Sr", "Strontium", 5, 2, "metal", "solid", "metal", False, 87.62),
    (39, "Y", "Yttrium", 5, 3, "metal", "solid", "metal", False, 88.906),
    (40, "Zr", "Zirconium", 5, 4, "metal", "solid", "metal", False, 91.224),
    (41, "Nb", "Niobium", 5, 5, "metal", "solid", "metal", False, 92.906),
    (42, "Mo", "Molybdenum", 5, 6, "metal", "solid", "metal", False, 95.95),
    (43, "Tc", "Technetium", 5, 7, "metal", "solid", "metal", True, 98.0),
    (44, "Ru", "Ruthenium", 5, 8, "metal", "solid", "metal", False, 101.07),
    (45, "Rh", "Rhodium", 5, 9, "metal", "solid", "metal", False, 102.91),
    (46, "Pd", "Palladium", 5, 10, "metal", "solid", "metal", False, 106.42),
    (47, "Ag", "Silver", 5, 11, "metal", "solid", "metal", False, 107.87),
    (48, "Cd", "Cadmium", 5, 12, "metal", "solid", "metal", False, 112.41),
    (49, "In", "Indium", 5, 13, "metal", "solid", "metal", False, 114.82),
    (50, "Sn", "Tin", 5, 14, "metal", "solid", "metal", False, 118.71),
    (51, "Sb", "Antimony", 5, 15, "metalloid", "solid", "metalloid", False, 121.76),
    (52, "Te", "Tellurium", 5, 16, "metalloid", "solid", "metalloid", False, 127.60),
    (53, "I", "Iodine", 5, 17, "halogen", "solid", "nonmetal", False, 126.90),
    (54, "Xe", "Xenon", 5, 18, "noble", "gas", "nonmetal", False, 131.29),
    (55, "Cs", "Cesium", 6, 1, "metal", "solid", "metal", False, 132.91),
    (56, "Ba", "Barium", 6, 2, "metal", "solid", "metal", False, 137.33),
    (57, "La", "Lanthanum", 8, 3, "fblock", "solid", "metal", False, 138.91),
    (58, "Ce", "Cerium", 8, 4, "fblock", "solid", "metal", False, 140.12),
    (59, "Pr", "Praseodymium", 8, 5, "fblock", "solid", "metal", False, 140.91),
    (60, "Nd", "Neodymium", 8, 6, "fblock", "solid", "metal", False, 144.24),
    (61, "Pm", "Promethium", 8, 7, "fblock", "solid", "metal", True, 145.0),
    (62, "Sm", "Samarium", 8, 8, "fblock", "solid", "metal", False, 150.36),
    (63, "Eu", "Europium", 8, 9, "fblock", "solid", "metal", False, 151.96),
    (64, "Gd", "Gadolinium", 8, 10, "fblock", "solid", "metal", False, 157.25),
    (65, "Tb", "Terbium", 8, 11, "fblock", "solid", "metal", False, 158.93),
    (66, "Dy", "Dysprosium", 8, 12, "fblock", "solid", "metal", False, 162.50),
    (67, "Ho", "Holmium", 8, 13, "fblock", "solid", "metal", False, 164.93),
    (68, "Er", "Erbium", 8, 14, "fblock", "solid", "metal", False, 167.26),
    (69, "Tm", "Thulium", 8, 15, "fblock", "solid", "metal", False, 168.93),
    (70, "Yb", "Ytterbium", 8, 16, "fblock", "solid", "metal", False, 173.05),
    (71, "Lu", "Lutetium", 8, 17, "fblock", "solid", "metal", False, 174.97),
    (72, "Hf", "Hafnium", 6, 4, "metal", "solid", "metal", False, 178.49),
    (73, "Ta", "Tantalum", 6, 5, "metal", "solid", "metal", False, 180.95),
    (74, "W", "Tungsten", 6, 6, "metal", "solid", "metal", False, 183.84),
    (75, "Re", "Rhenium", 6, 7, "metal", "solid", "metal", False, 186.21),
    (76, "Os", "Osmium", 6, 8, "metal", "solid", "metal", False, 190.23),
    (77, "Ir", "Iridium", 6, 9, "metal", "solid", "metal", False, 192.22),
    (78, "Pt", "Platinum", 6, 10, "metal", "solid", "metal", False, 195.08),
    (79, "Au", "Gold", 6, 11, "metal", "solid", "metal", False, 196.97),
    (80, "Hg", "Mercury", 6, 12, "metal", "liquid", "metal", False, 200.59),
    (81, "Tl", "Thallium", 6, 13, "metal", "solid", "metal", False, 204.38),
    (82, "Pb", "Lead", 6, 14, "metal", "solid", "metal", False, 207.2),
    (83, "Bi", "Bismuth", 6, 15, "metal", "solid", "metal", False, 208.98),
    (84, "Po", "Polonium", 6, 16, "metalloid", "solid", "metalloid", True, 209.0),
    (85, "At", "Astatine", 6, 17, "halogen", "solid", "nonmetal", True, 210.0),
    (86, "Rn", "Radon", 6, 18, "noble", "gas", "nonmetal", True, 222.0),
    (87, "Fr", "Francium", 7, 1, "metal", "solid", "metal", True, 223.0),
    (88, "Ra", "Radium", 7, 2, "metal", "solid", "metal", True, 226.0),
    (89, "Ac", "Actinium", 9, 3, "fblock", "solid", "metal", True, 227.0),
    (90, "Th", "Thorium", 9, 4, "fblock", "solid", "metal", True, 232.04),
    (91, "Pa", "Protactinium", 9, 5, "fblock", "solid", "metal", True, 231.04),
    (92, "U", "Uranium", 9, 6, "fblock", "solid", "metal", True, 238.03),
    (93, "Np", "Neptunium", 9, 7, "fblock", "solid", "metal", True, 237.0),
    (94, "Pu", "Plutonium", 9, 8, "fblock", "solid", "metal", True, 244.0),
    (95, "Am", "Americium", 9, 9, "fblock", "solid", "metal", True, 243.0),
    (96, "Cm", "Curium", 9, 10, "fblock", "solid", "metal", True, 247.0),
    (97, "Bk", "Berkelium", 9, 11, "fblock", "solid", "metal", True, 247.0),
    (98, "Cf", "Californium", 9, 12, "fblock", "solid", "metal", True, 251.0),
    (99, "Es", "Einsteinium", 9, 13, "fblock", "solid", "metal", True, 252.0),
    (100, "Fm", "Fermium", 9, 14, "fblock", "solid", "metal", True, 257.0),
    (101, "Md", "Mendelevium", 9, 15, "fblock", "solid", "metal", True, 258.0),
    (102, "No", "Nobelium", 9, 16, "fblock", "solid", "metal", True, 259.0),
    (103, "Lr", "Lawrencium", 9, 17, "fblock", "solid", "metal", True, 266.0),
    (104, "Rf", "Rutherfordium", 7, 4, "metal", "solid", "metal", True, 267.0),
    (105, "Db", "Dubnium", 7, 5, "metal", "solid", "metal", True, 268.0),
    (106, "Sg", "Seaborgium", 7, 6, "metal", "solid", "metal", True, 269.0),
    (107, "Bh", "Bohrium", 7, 7, "metal", "solid", "metal", True, 270.0),
    (108, "Hs", "Hassium", 7, 8, "metal", "solid", "metal", True, 277.0),
    (109, "Mt", "Meitnerium", 7, 9, "metal", "solid", "metal", True, 278.0),
    (110, "Ds", "Darmstadtium", 7, 10, "metal", "solid", "metal", True, 281.0),
    (111, "Rg", "Roentgenium", 7, 11, "metal", "solid", "metal", True, 282.0),
    (112, "Cn", "Copernicium", 7, 12, "metal", "liquid", "metal", True, 285.0),
    (113, "Nh", "Nihonium", 7, 13, "metal", "solid", "metal", True, 286.0),
    (114, "Fl", "Flerovium", 7, 14, "metal", "solid", "metal", True, 289.0),
    (115, "Mc", "Moscovium", 7, 15, "metal", "solid", "metal", True, 290.0),
    (116, "Lv", "Livermorium", 7, 16, "metal", "solid", "metal", True, 293.0),
    (117, "Ts", "Tennessine", 7, 17, "halogen", "solid", "nonmetal", True, 294.0),
    (118, "Og", "Oganesson", 7, 18, "noble", "gas", "nonmetal", True, 294.0),
]


ELEMENT_EXTRAS = {
    "H":   ("+1, -1", "2.20"),
    "He":  ("0", "—"),
    "Li":  ("+1", "0.98"),
    "Be":  ("+2", "1.57"),
    "B":   ("+3", "2.04"),
    "C":   ("+4, +2, -4", "2.55"),
    "N":   ("+5, +4, +3, +2, +1, -3", "3.04"),
    "O":   ("-2, -1", "3.44"),
    "F":   ("-1", "3.98"),
    "Ne":  ("0", "—"),
    "Na":  ("+1", "0.93"),
    "Mg":  ("+2", "1.31"),
    "Al":  ("+3", "1.61"),
    "Si":  ("+4, -4", "1.90"),
    "P":   ("+5, +3, -3", "2.19"),
    "S":   ("+6, +4, -2", "2.58"),
    "Cl":  ("+7, +5, +3, +1, -1", "3.16"),
    "Ar":  ("0", "—"),
    "K":   ("+1", "0.82"),
    "Ca":  ("+2", "1.00"),
    "Sc":  ("+3", "1.36"),
    "Ti":  ("+4, +3, +2", "1.54"),
    "V":   ("+5, +4, +3, +2", "1.63"),
    "Cr":  ("+2, +3, +6", "1.66"),
    "Mn":  ("+2, +4, +7", "1.55"),
    "Fe":  ("+2, +3", "1.83"),
    "Co":  ("+2, +3", "1.88"),
    "Ni":  ("+2, +3", "1.91"),
    "Cu":  ("+1, +2", "1.90"),
    "Zn":  ("+2", "1.65"),
    "Ga":  ("+3", "1.81"),
    "Ge":  ("+4, +2", "2.01"),
    "As":  ("+5, +3, -3", "2.18"),
    "Se":  ("+6, +4, -2", "2.55"),
    "Br":  ("+5, +1, -1", "2.96"),
    "Kr":  ("0, +2", "3.00"),
    "Rb":  ("+1", "0.82"),
    "Sr":  ("+2", "0.95"),
    "Y":   ("+3", "1.22"),
    "Zr":  ("+4", "1.33"),
    "Nb":  ("+5, +3", "1.60"),
    "Mo":  ("+6, +4", "2.16"),
    "Tc":  ("+7, +4", "1.90"),
    "Ru":  ("+3, +4, +8", "2.20"),
    "Rh":  ("+3", "2.28"),
    "Pd":  ("+2, +4", "2.20"),
    "Ag":  ("+1", "1.93"),
    "Cd":  ("+2", "1.69"),
    "In":  ("+3", "1.78"),
    "Sn":  ("+4, +2", "1.96"),
    "Sb":  ("+5, +3, -3", "2.05"),
    "Te":  ("+6, +4, -2", "2.10"),
    "I":   ("+7, +5, +1, -1", "2.66"),
    "Xe":  ("0, +2, +4, +6", "2.60"),
    "Cs":  ("+1", "0.79"),
    "Ba":  ("+2", "0.89"),
    "La":  ("+3", "1.10"),
    "Ce":  ("+3, +4", "1.12"),
    "Pr":  ("+3", "1.13"),
    "Nd":  ("+3", "1.14"),
    "Pm":  ("+3", "1.13"),
    "Sm":  ("+3, +2", "1.17"),
    "Eu":  ("+3, +2", "1.20"),
    "Gd":  ("+3", "1.20"),
    "Tb":  ("+3", "1.10"),
    "Dy":  ("+3", "1.22"),
    "Ho":  ("+3", "1.23"),
    "Er":  ("+3", "1.24"),
    "Tm":  ("+3", "1.25"),
    "Yb":  ("+3, +2", "1.10"),
    "Lu":  ("+3", "1.27"),
    "Hf":  ("+4", "1.30"),
    "Ta":  ("+5", "1.50"),
    "W":   ("+6, +4", "2.36"),
    "Re":  ("+7, +4", "1.90"),
    "Os":  ("+4, +8", "2.20"),
    "Ir":  ("+3, +4", "2.20"),
    "Pt":  ("+2, +4", "2.28"),
    "Au":  ("+1, +3", "2.54"),
    "Hg":  ("+1, +2", "2.00"),
    "Tl":  ("+1, +3", "1.62"),
    "Pb":  ("+2, +4", "2.33"),
    "Bi":  ("+3, +5", "2.02"),
    "Po":  ("+2, +4", "2.00"),
    "At":  ("+7, +5, +3, +1, -1", "2.20"),
    "Rn":  ("0, +2", "2.20"),
    "Fr":  ("+1", "0.70"),
    "Ra":  ("+2", "0.89"),
    "Ac":  ("+3", "1.10"),
    "Th":  ("+4", "1.30"),
    "Pa":  ("+5, +4", "1.50"),
    "U":   ("+3, +4, +5, +6", "1.38"),
    "Np":  ("+5, +4, +6, +3", "1.36"),
    "Pu":  ("+4, +5, +6, +3", "1.28"),
    "Am":  ("+3, +4, +5, +6", "1.30"),
    "Cm":  ("+3", "1.30"),
    "Bk":  ("+3, +4", "1.30"),
    "Cf":  ("+3", "1.30"),
    "Es":  ("+3", "1.30"),
    "Fm":  ("+3", "1.30"),
    "Md":  ("+3, +2", "1.30"),
    "No":  ("+2, +3", "1.30"),
    "Lr":  ("+3", "1.30"),
    "Rf":  ("+4", "—"),
    "Db":  ("+5", "—"),
    "Sg":  ("+6", "—"),
    "Bh":  ("+7", "—"),
    "Hs":  ("+8", "—"),
    "Mt":  ("—", "—"),
    "Ds":  ("—", "—"),
    "Rg":  ("—", "—"),
    "Cn":  ("+2", "—"),
    "Nh":  ("—", "—"),
    "Fl":  ("—", "—"),
    "Mc":  ("—", "—"),
    "Lv":  ("—", "—"),
    "Ts":  ("—", "—"),
    "Og":  ("—", "—"),
}


CLASSIC_COLORS = {
    "nonmetal": "#c9e265",
    "halogen": "#b7df5e",
    "noble": "#d8ec8a",
    "metalloid": "#a8d568",
    "metal": "#f2a692",
    "fblock": "#e0a5d6",
}

STATE_COLORS = {
    "solid": "#8d99ae",
    "liquid": "#5bc0be",
    "gas": "#f4d35e",
}

METAL_COLORS = {
    "metal": "#8d99ae",
    "metalloid": "#b8c4d0",
    "nonmetal": "#f4d35e",
}

RADIOACTIVE_BG = "#2ec4b6"
NEUTRAL_BG = "#3a3f4b"


def _button_style(bg_color):
    return (
        f"QPushButton {{ background-color: {bg_color}; color: #111318; "
        f"font-weight: 600; border: 1px solid #2b2f38; border-radius: 3px; }}"
        f"QPushButton:hover {{ border: 2px solid #ffffff; }}"
    )


def apply_element_to_app(symbol):
    """Best-effort hook to set active element symbol on ChemCanvas tools/window."""
    win = getattr(App, "window", None)
    canvas = getattr(App, "canvas", None)

    for target in (win, canvas, getattr(canvas, "current_tool", None) if canvas else None):
        if target is None:
            continue
        for attr in ("current_element", "element_symbol", "active_element", "atom_symbol"):
            if hasattr(target, attr):
                try:
                    setattr(target, attr, symbol)
                except Exception:
                    pass
        for method in ("set_element", "setElement", "selectElement"):
            fn = getattr(target, method, None)
            if callable(fn):
                try:
                    fn(symbol)
                    break
                except Exception:
                    pass

    if win and hasattr(win, "showStatus"):
        try:
            win.showStatus(f"Selected element: {symbol}")
        except Exception:
            pass


class PeriodicTableDialog(QDialog):
    def __init__(self, parent=None, initial_filter="all"):
        super().__init__(parent)
        self.setWindowTitle("Periodic Table")
        self.resize(960, 480)
        self.selected_symbol = None
        self._active_filter = initial_filter
        self._color_mode = "classic"
        self._last_element = ELEMENTS[5]  # Carbon default preview

        root = QVBoxLayout(self)

        top_bar = QHBoxLayout()
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Filter by symbol or name (e.g. Fe, Al, U)...")
        self.search_input.textChanged.connect(self._rebuild_grid)
        top_bar.addWidget(self.search_input)

        self.filter_group = QButtonGroup(self)
        self.filter_group.setExclusive(True)
        for key, label in [
            ("all", "All"),
            ("nonmetal", "Nonmetals"),
            ("halogen", "Halogens"),
            ("metalloid", "Metalloids"),
            ("metal", "Metals"),
            ("fblock", "f-Block (U)"),
        ]:
            btn = QPushButton(label)
            btn.setCheckable(True)
            btn.setChecked(key == initial_filter)
            btn.clicked.connect(lambda _checked=False, k=key: self._set_filter(k))
            self.filter_group.addButton(btn)
            top_bar.addWidget(btn)
        root.addLayout(top_bar)

        color_bar = QHBoxLayout()
        color_bar.addWidget(QLabel("Coloration:"))
        self.color_group = QButtonGroup(self)
        self.color_group.setExclusive(True)
        for key, label in [
            ("classic", "Classic"),
            ("state", "Physical state"),
            ("metal", "Metallicity"),
            ("radioactive", "Radioactive"),
        ]:
            btn = QPushButton(label)
            btn.setCheckable(True)
            btn.setChecked(key == self._color_mode)
            btn.clicked.connect(lambda _checked=False, k=key: self._set_color_mode(k))
            self.color_group.addButton(btn)
            color_bar.addWidget(btn)
        color_bar.addStretch(1)
        root.addLayout(color_bar)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        self.grid_container = QWidget()
        self.grid_layout = QGridLayout(self.grid_container)
        self.grid_layout.setSpacing(3)
        scroll.setWidget(self.grid_container)
        root.addWidget(scroll)

        self.info_card = QFrame(self.grid_container)
        self.info_card.setFrameShape(QFrame.Shape.Box)
        self.info_card.setLineWidth(1)
        card_layout = QVBoxLayout(self.info_card)
        card_layout.setContentsMargins(12, 8, 12, 8)
        card_layout.setSpacing(6)

        header_row = QHBoxLayout()
        self.card_symbol = QLabel()
        self.card_symbol.setStyleSheet("font-weight: 700; font-size: 16px;")
        self.card_name = QLabel()
        self.card_name.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.card_name.setStyleSheet("font-weight: 600; font-size: 15px;")
        self.card_z = QLabel()
        self.card_z.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.card_z.setStyleSheet("font-weight: 700; font-size: 15px;")
        header_row.addWidget(self.card_symbol, 1)
        header_row.addWidget(self.card_name, 3)
        header_row.addWidget(self.card_z, 1)
        card_layout.addLayout(header_row)

        body_row = QHBoxLayout()
        left_col = QGridLayout()
        left_col.setHorizontalSpacing(6)
        left_col.setVerticalSpacing(2)
        self.lbl_mass = QLabel()
        self.lbl_state = QLabel()
        self.lbl_ox = QLabel()
        self.lbl_en = QLabel()
        left_col.addWidget(QLabel("Mass :"), 0, 0)
        left_col.addWidget(self.lbl_mass, 0, 1)
        left_col.addWidget(QLabel("State:"), 1, 0)
        left_col.addWidget(self.lbl_state, 1, 1)
        left_col.addWidget(QLabel("Oxidation state :"), 2, 0)
        left_col.addWidget(self.lbl_ox, 2, 1)
        left_col.addWidget(QLabel("Electronegativity :"), 3, 0)
        left_col.addWidget(self.lbl_en, 3, 1)

        right_col = QGridLayout()
        right_col.setHorizontalSpacing(6)
        right_col.setVerticalSpacing(2)
        self.lbl_class = QLabel()
        self.lbl_radio = QLabel()
        right_col.addWidget(QLabel("Class :"), 0, 0)
        right_col.addWidget(self.lbl_class, 0, 1)
        right_col.addWidget(QLabel("Radioactive :"), 1, 0)
        right_col.addWidget(self.lbl_radio, 1, 1)

        body_row.addLayout(left_col, 3)
        body_row.addStretch(1)
        body_row.addLayout(right_col, 2)
        card_layout.addLayout(body_row)

        self._update_info_card(self._last_element)

        bottom = QHBoxLayout()
        bottom.addStretch(1)
        cancel_btn = QPushButton("Cancel")
        cancel_btn.clicked.connect(self.reject)
        bottom.addWidget(cancel_btn)
        root.addLayout(bottom)

        self._rebuild_grid()

    def _color_for_element(self, elem):
        _z, _sym, _name, _p, _g, cat, state, metal_cls, radio, _mass = elem
        if self._color_mode == "state":
            return STATE_COLORS.get(state, NEUTRAL_BG)
        if self._color_mode == "metal":
            return METAL_COLORS.get(metal_cls, NEUTRAL_BG)
        if self._color_mode == "radioactive":
            return RADIOACTIVE_BG if radio else NEUTRAL_BG
        return CLASSIC_COLORS.get(cat, NEUTRAL_BG)

    def _update_info_card(self, elem):
        self._last_element = elem
        z, sym, name, _p, _g, cat, state, metal_cls, radio, mass = elem
        ox_states, en = ELEMENT_EXTRAS.get(sym, ("—", "—"))
        class_label = "f-Block Metal" if cat == "fblock" else (
            metal_cls.title() if metal_cls != cat else cat.title()
        )

        self.card_symbol.setText(sym)
        self.card_name.setText(name)
        self.card_z.setText(str(z))

        self.lbl_mass.setText(f"{mass:.3f} u")
        self.lbl_state.setText(state.title())
        self.lbl_ox.setText(ox_states)
        self.lbl_en.setText(en)
        self.lbl_class.setText(class_label)
        self.lbl_radio.setText("Yes" if radio else "No")

    def _set_filter(self, key):
        self._active_filter = key
        self._rebuild_grid()

    def _set_color_mode(self, mode):
        self._color_mode = mode
        self._rebuild_grid()

    def _clear_grid(self):
        while self.grid_layout.count():
            item = self.grid_layout.takeAt(0)
            w = item.widget()
            if w is not None and w is not self.info_card:
                w.deleteLater()

    def _rebuild_grid(self):
        self._clear_grid()
        query = self.search_input.text().strip().lower()
        filtered_mode = bool(query) or (self._active_filter != "all")

        matches = [
            elem for elem in ELEMENTS
            if (self._active_filter == "all" or elem[5] == self._active_filter)
            and (
                not query
                or query in elem[1].lower()
                or query in elem[2].lower()
                or query == str(elem[0])
            )
        ]

        if filtered_mode:
            self.info_card.setVisible(False)
            cols = 9
            for idx, elem in enumerate(matches):
                r, c = divmod(idx, cols)
                self.grid_layout.addWidget(self._make_button(elem), r, c)
        else:
            self.info_card.setVisible(True)
            # ChemSketch-style void box between Be (col 1, row 1) and B (col 12, row 1)
            self.grid_layout.addWidget(self.info_card, 0, 2, 3, 10)
            for elem in matches:
                z, _sym, _name, period, group, *_ = elem
                row = period - 1
                col = group - 1
                self.grid_layout.addWidget(self._make_button(elem), row, col)

    def _make_button(self, elem):
        z, sym, name, _p, _g, _cat, state, _m, radio, mass = elem
        btn = QPushButton(f"{z}\n{sym}")
        btn.setToolTip(f"{name} ({sym}, Z={z}, {mass:.3f} u, {state}, {'radioactive' if radio else 'stable'})")
        btn.setMinimumSize(44, 42)
        btn.setStyleSheet(_button_style(self._color_for_element(elem)))
        btn.clicked.connect(lambda _checked=False, e=elem: self._pick(e))
        btn.enterEvent = lambda _ev, e=elem: self._update_info_card(e)
        return btn

    def _pick(self, elem):
        _z, sym, name, *_ = elem
        self.selected_symbol = sym
        self._update_info_card(elem)
        apply_element_to_app(sym)
        self.accept()


def open_periodic_table_dialog(parent=None):
    dlg = PeriodicTableDialog(parent=parent or getattr(App, "window", None))
    exec_fn = getattr(dlg, "exec", None) or getattr(dlg, "exec_")
    accepted = QDialog.DialogCode.Accepted if _IS_QT6 else QDialog.Accepted
    if exec_fn() == accepted:
        return dlg.selected_symbol
    return None
