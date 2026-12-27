#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# This file is a part of ChemCanvas Program which is GNU GPLv3 licensed
# Copyright (C) 2022-2026 Arindam Chaudhuri <arindamsoft94@gmail.com>

import sys, os
import io
import platform
import re
from datetime import datetime
import traceback

from PyQt6.QtCore import (qVersion, Qt, QSettings, QEventLoop, QTimer, QThread,
    QSize, QDir, QStandardPaths, QMarginsF, QRectF)
from PyQt6.QtGui import (QIcon, QPainter, QPixmap, QPalette, QPdfWriter,
    QPageSize, QAction, QActionGroup)

from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QStyleFactory, QGridLayout, QGraphicsView, QSpacerItem, QVBoxLayout,
    QFileDialog, QToolButton, QInputDialog, QPushButton, QWidget,
    QSpinBox, QFontComboBox, QSizePolicy, QLabel, QMessageBox, QSlider, QDialog, QDoubleSpinBox,
)

sys.path.insert(0, os.path.dirname(__file__)) # for enabling python 2 like import

from __init__ import __version__, COPYRIGHT_YEAR, AUTHOR_NAME, AUTHOR_EMAIL
from ui_mainwindow import Ui_MainWindow

from canvas import Canvas
from tools import *
from tool_helpers import draw_recursively, get_objs_with_all_children
from app_data import App, get_icon, basic_colors, fill_colors
from fileformats import *
from managers import AutosaveManager
from template_manager import (TemplateManager, find_template_icon,
    TemplateChooserDialog, TemplateManagerDialog, TemplateSearchWidget)
from fileformat_smiles import Smiles
from rulers import PageRuler, RulerCornerWidget
from hydrogen_tools import (
    apply_hydrogen_display_mode,
    apply_aromaticity_display_mode,
    get_selected_molecules,
)
from edit_tools import (
    edit_cut, edit_copy, edit_paste, edit_duplicate,
    edit_delete, edit_select_all, edit_invert_selection, edit_deselect_all,
)
from PyQt6.QtGui import QShortcut, QKeySequence
from floating_template import DraggableTemplateButton, MIME_TYPE, get_active_floater
from structure_cleaner import clean_selected_structures
from molecule_calculator import calculate_property_mode
from periodic_table_dialog import open_periodic_table_dialog
from molecule_exporter import attach_export_molecule_menu
from drawing_styles import attach_drawing_style_menu
from rapid_zoom import attach_rapid_zoom_dropdown
from open_select_hook import hook_open_file_select_tool
from widgets import (PaletteWidget, TextBoxDialog, UpdateDialog, UpdateChecker,
    PixmapButton, FlowLayout, SearchBox, wait, ErrorDialog, ColorButton, TextEdit)
from settings_ui import (SettingsDialog, ImageExportSettingsDialog, PageSetupDialog,
    PageGridDialog)
from reagent_label_tool import LabelPrintDialog
from common import str_to_tuple


DEBUG = False
def debug(*args):
    if DEBUG: print(*args)



class Window(QMainWindow, Ui_MainWindow):

    def __init__(self, filename=""):
        QMainWindow.__init__(self)
        self.setupUi(self)
        App.window = self

        self.default_title = "ChemCanvas - " + __version__
        self.setWindowTitle(self.default_title)
        self.setWindowIcon(QIcon(":/icons/chemcanvas.png"))

        # Load settings
        self.settings = QSettings("chemcanvas", "chemcanvas", self)
        width = int(self.settings.value("WindowWidth", 840))
        height = int(self.settings.value("WindowHeight", 540))
        maximized = self.settings.value("WindowMaximized", "false") == "true"
        curr_dir = self.settings.value("WorkingDir", "")
        self.recent_files = self.settings.value("RecentFiles", None) or []
        Settings.show_carbon = self.settings.value("ShowCarbon", "Terminal")
        Settings.show_hydrogen = self.settings.value("ShowHydrogen", "None")
        Settings.show_aromaticity = self.settings.value("ShowAromaticity", "false") == "true"
        # load global Settings
        self.loadSettings()
        # init some variables
        basic_scale = max(self.physicalDpiX(), self.physicalDpiY())/Settings.render_dpi
        Settings.basic_scale = basic_scale>1.05 and basic_scale or 1.0
        self.new_tab_id = 1
        if not curr_dir or not os.path.isdir(curr_dir):
            curr_dir = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation)
        QDir.setCurrent(curr_dir)

        # setup layout and other widgets
        self.vertexGrid = QGridLayout(self.leftFrame)
        self.rightGrid = QGridLayout(self.rightFrame)

        # add zoom icon
        icon = get_icon(":/icons/zoom-in")
        pm = QPixmap(":/icons/zoom-in.png")
        icon_pm = icon.pixmap(icon.availableSizes()[0])
        zoom_icon = QLabel(self)
        zoom_icon.setPixmap(icon_pm)
        self.statusbar.addPermanentWidget(zoom_icon)
        # add zoom slider
        self.zoom_levels = [25,30,40,45,50,55,60,65,75,80,90,100,110,120,140,160,180,200,300,400]
        self.slider = QSlider(Qt.Orientation.Horizontal, self)
        self.slider.setRange(0,len(self.zoom_levels)-1)
        #slider.setSingleStep(1)# does not work
        self.slider.setPageStep(1)
        self.slider.setValue(self.zoom_levels.index(100))
        self.slider.setTickPosition(QSlider.TickPosition.TicksBelow)
        self.slider.setMaximumWidth(100)
        self.statusbar.addPermanentWidget(self.slider)
        self.slider.valueChanged.connect(self.onZoomSliderMoved)
        self.zoomLabel = QLabel("100%", self)
        self.statusbar.addPermanentWidget(self.zoomLabel)
        # add page indicator
        self.pageIndicator = QLabel("", self)
        self.pageIndicator.setCursor(Qt.CursorShape.PointingHandCursor)
        self.pageIndicator.setToolTip("Page Setup")
        self.pageIndicator.mousePressEvent = lambda ev: self.pageSetup() if ev.button() == Qt.MouseButton.LeftButton else None
        self.statusbar.addPermanentWidget(self.pageIndicator)

        # menu actions
        self.showCarbonActionGroup = QActionGroup(self)
        self.showCarbonActionGroup.addAction(self.actionShowNone)
        self.showCarbonActionGroup.addAction(self.actionShowTerminal)
        self.showCarbonActionGroup.addAction(self.actionShowAll)
        for action in self.showCarbonActionGroup.actions():
            if action.text()==Settings.show_carbon:
                action.setChecked(True)
        self.showCarbonActionGroup.triggered.connect(self.onShowCarbonModeChange)

        # Uniform Show Hydrogen radio group (None / Polar / All)
        self.showHydrogenActionGroup = QActionGroup(self)
        self.showHydrogenActionGroup.addAction(self.actionHydrogenNone)
        self.showHydrogenActionGroup.addAction(self.actionHydrogenPolar)
        self.showHydrogenActionGroup.addAction(self.actionHydrogenAll)
        for action in self.showHydrogenActionGroup.actions():
            if action.text() == Settings.show_hydrogen:
                action.setChecked(True)
        self.showHydrogenActionGroup.triggered.connect(self.onShowHydrogenModeChange)

        # Reversible Show Aromaticity toggle
        self.actionShowAromaticity.setChecked(Settings.show_aromaticity)
        self.actionShowAromaticity.toggled.connect(self.onShowAromaticityToggle)

        self.toolBar.setIconSize(QSize(22,22))
        # add main actions
        self.toolBar.addAction(self.actionNewTab)
        self.toolBar.addAction(self.actionOpen)
        self.toolBar.addAction(self.actionSave)
        self.toolBar.addAction(self.actionUndo)
        self.toolBar.addAction(self.actionRedo)

        self.toolBar.addSeparator()

        # add toolbar actions
        self.toolGroup = QActionGroup(self.toolBar)# also needed to manually check the buttons
        self.toolGroup.triggered.connect(self.onToolClick)
        for tool_name in toolbar_tools:
            title, icon_name = tools_template[tool_name]
            action = self.toolBar.addAction(get_icon(f":/icons/{icon_name}"), title)
            action.name = tool_name
            action.setCheckable(True)
            self.toolGroup.addAction(action)

        spacer = QWidget(self.toolBar)
        spacer.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.toolBar.addWidget(spacer)
        self.searchBox = SearchBox(self.toolBar)
        self.searchBox.setPlaceholderText("Search Molecules ...")
        self.searchBox.setMaximumWidth(240)
        self.toolBar.addWidget(self.searchBox)
        self.templateSearchBtn = PixmapButton(self.toolBar)
        self.templateSearchBtn.setPixmap(QPixmap(":/icons/pubchem.png"))
        self.templateSearchBtn.setToolTip("Search molecules online")
        self.toolBar.addWidget(self.templateSearchBtn)

        # create atomtool actions
        atomsLabel = QLabel("Elements :", self)
        self.vertexGrid.addWidget(atomsLabel, 0, 0, 1,4)
        # contains atom, group and template button actions
        self.structureGroup = QActionGroup(self.leftFrame)
        self.structureGroup.triggered.connect(self.onVertexTypeChange)

        for i, atom_symbol in enumerate(atomtools_template):
            action = QAction(atom_symbol, self)
            action.key = 'atom'
            action.value = atom_symbol
            action.setCheckable(True)
            self.structureGroup.addAction(action)
            # create tool button
            btn = QToolButton(self.leftFrame)
            btn.setDefaultAction(action)
            self.vertexGrid.addWidget(btn, 1+i//4, i%4, 1,1)
            btn.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)

        # 5th row: Fe, Zn, Cu, + (opens Periodic Table dialog)
        extra_row = 1 + (i + 1) // 4
        for col, atom_symbol in enumerate(('Fe', 'Zn', 'Cu')):
            action = QAction(atom_symbol, self)
            action.key = 'atom'
            action.value = atom_symbol
            action.setCheckable(True)
            self.structureGroup.addAction(action)
            btn = QToolButton(self.leftFrame)
            btn.setDefaultAction(action)
            self.vertexGrid.addWidget(btn, extra_row, col, 1, 1)
            btn.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)

        ptable_btn = QToolButton(self.leftFrame)
        ptable_btn.setText("+")
        ptable_btn.setToolTip("More elements (Periodic Table)")
        ptable_btn.clicked.connect(self.onOpenPeriodicTable)
        self.vertexGrid.addWidget(ptable_btn, extra_row, 3, 1, 1)
        ptable_btn.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)

        next_row = extra_row + 1
        groupsLabel = QLabel("Functional Groups :", self)
        self.vertexGrid.addWidget(groupsLabel, next_row, 0, 1, 4)
        next_row += 1

        # add functional groups
        for j, group_formula in enumerate(grouptools_template):
            action = QAction("-"+group_formula, self)
            action.key = 'group'
            action.value = group_formula
            action.setCheckable(True)
            self.structureGroup.addAction(action)
            # create tool button
            btn = QToolButton(self.leftFrame)
            btn.setDefaultAction(action)
            row, col = j//2, j%2
            self.vertexGrid.addWidget(btn, next_row+row, 2*col, 1,2) # each button occupies 2 columns
            btn.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        # stretch last row, to align buttons to top
        self.vertexGrid.setRowStretch(next_row + j, 1)

        templatesLabel = QLabel("Templates :", self.rightFrame)
        # prevent it to expand vertically
        templatesLabel.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)
        self.rightGrid.addWidget(templatesLabel, 0, 0, 1,2)
        # add templates
        App.template_manager = TemplateManager()
        cols = 3
        for i, template_name in enumerate(App.template_manager.basic_templates):
            template = App.template_manager.templates[template_name]
            action = QAction(template.name, self)
            action.key = 'template'
            action.value = template.name
            action.setCheckable(True)
            self.structureGroup.addAction(action)
            # create toolbutton
            btn = DraggableTemplateButton(self.rightFrame)
            btn.setDefaultAction(action)
            row, col = i//cols+1, i%cols
            self.rightGrid.addWidget(btn, row, col, 1,1)
            icon_path = find_template_icon(template.name)
            if icon_path:
                action.setIcon(get_icon(icon_path))
                btn.setIconSize(QSize(32,32))

        templatesBtn = QPushButton("More...", self.rightFrame)
        self.rightGrid.addWidget(templatesBtn, self.rightGrid.rowCount(), 0, 1,cols)

        widget = QWidget(self.rightFrame)
        self.rightGrid.addWidget(widget, self.rightGrid.rowCount(), 0, 1,cols)
        self.templateLayout = FlowLayout(widget)
        self.templateLayout.setContentsMargins(0,0,0,0)

        # add template search widget
        self.templateSearchWidget = None
        self.searchBox.textChanged.connect(self.onSearchTextChange)
        self.searchBox.escapePressed.connect(self.searchBox.clear)
        self.templateSearchBtn.clicked.connect(self.onWebSearchClick)

        # select structure tool
        self.selectToolByName("StructureTool")
        self.structureGroup.actions()[0].setChecked(True)# select carbon atom

        # Connect signals
        self.openRecentMenu.aboutToShow.connect(self.updateOpenRecentMenu)
        self.actionQuit.triggered.connect(self.close)
        self.actionNewTab.triggered.connect(self.newTab)
        self.actionOpen.triggered.connect(self.openFile)
        self.actionOpenInNewTab.triggered.connect(self.openFileInNewTab)
        self.actionSave.triggered.connect(self.overwrite)
        self.actionSaveAs.triggered.connect(self.saveFileAs)
        self.actionSaveAsPDF.triggered.connect(self.exportAsPDF)
        self.actionPNG.triggered.connect(self.exportAsPNG)
        self.actionSVG.triggered.connect(self.exportAsSVG)
        self.actionSvgEditable.triggered.connect(self.exportAsSvgEditable)
        self.actionImageExportSettings.triggered.connect(self.imageExportSettings)
        self.actionPageSetup.triggered.connect(self.pageSetup)
        self.actionTemplateManager.triggered.connect(self.manageTemplates)

        self.actionUndo.triggered.connect(self.undo)
        self.actionRedo.triggered.connect(self.redo)
        self.actionCut.triggered.connect(lambda: edit_cut())
        self.actionCopy.triggered.connect(lambda: edit_copy())
        self.actionPaste.triggered.connect(lambda: edit_paste())
        self.actionDuplicate.triggered.connect(lambda: edit_duplicate())
        self.actionDelete.triggered.connect(lambda: edit_delete())
        self.actionSelectAll.triggered.connect(lambda: edit_select_all())
        self.actionInvertSelection.triggered.connect(lambda: edit_invert_selection())
        self.actionDeselectAll.triggered.connect(lambda: edit_deselect_all())
        self.actionShowGrid.triggered.connect(self.showPageGrid)
        self.actionGridSettings.triggered.connect(self.setupPageGrid)
        self.actionShowRulers.triggered.connect(self.showPageRulers)
        self.rulerUnitActionGroup = QActionGroup(self)
        self.rulerUnitActionGroup.addAction(self.actionRulerMM)
        self.rulerUnitActionGroup.addAction(self.actionRulerInch)
        self.actionRulerMM.setChecked(Settings.ruler_unit == "mm")
        self.actionRulerInch.setChecked(Settings.ruler_unit == "in")
        self.rulerUnitActionGroup.triggered.connect(self.onRulerUnitChange)
        self.actionRedo.triggered.connect(self.redo)
        self.actionCleanStructure = QAction('Clean Structure', self)
        self.actionCleanStructure.setShortcut('Ctrl+Shift+K')
        self.actionCleanStructure.setStatusTip('Clean and standardize 2D bond lengths and angles of selected structure')
        self.actionCleanStructure.triggered.connect(clean_selected_structures)
        _tools_menus = [w for w in self.actionGenSmiles.associatedObjects() if hasattr(w, 'insertAction')]
        if _tools_menus:
            _tools_menus[0].insertAction(self.actionGenSmiles, self.actionCleanStructure)
            _tools_menus[0].insertSeparator(self.actionGenSmiles)
        else:
            self.addAction(self.actionCleanStructure)
        self.actionGenSmiles.triggered.connect(self.generateSmiles)
        hook_open_file_select_tool(self)
        attach_rapid_zoom_dropdown(self)
        attach_drawing_style_menu(self)
        attach_export_molecule_menu(self)
        _calc_menus = [w for w in self.actionGenSmiles.associatedObjects() if hasattr(w, 'addMenu')]
        if _calc_menus:
            self.menuCalculate = _calc_menus[0].addMenu('Calculate')
            _calc_items = [
                'Molecular Formula', 'Formula Weight', None,
                'Composition', 'Molar Refractivity', 'Molar Volume', 'Parachor',
                'Index of Refraction', 'Surface Tension', 'Density', 'Polarizability',
                'RDBE', 'Monoisotopic Mass', 'Nominal Mass', 'Average Mass',
                'M+', 'M-', '[M+H]+', '[M+H]-', '[M-H]+', '[M-H]-', None,
                'cLogP', 'TPSA', 'HBD / HBA', 'Rotatable Bonds', None,
                'Select Properties to Calculate...', 'Selected Properties', 'All Properties'
            ]
            for _item_label in _calc_items:
                if _item_label is None:
                    self.menuCalculate.addSeparator()
                else:
                    _act = QAction(_item_label, self)
                    _act.triggered.connect(lambda checked=False, k=_item_label: calculate_property_mode(k))
                    self.menuCalculate.addAction(_act)
        self.actionReadSmiles.triggered.connect(self.readSmiles)
        self.actionPrintLabel.triggered.connect(self.printLabel)
        self.actionDrawingSettings.triggered.connect(self.drawingSettings)
        self.actionCheckForUpdate.triggered.connect(self.checkForUpdate)
        self.actionAbout.triggered.connect(self.showAbout)

        templatesBtn.clicked.connect(self.showTemplateChooserDialog)
        self.tabWidget.tabCloseRequested.connect(self.closeTab)
        self.tabWidget.currentChanged.connect(self.onTabChanged)

        # other things to initialize
        self.actionShowGrid.setChecked(Settings.show_page_grid)
        self.actionShowRulers.setChecked(Settings.show_rulers)
        self.newTab()
        self.updatePageIndicator()
        self.actionSave.setEnabled(False)
        # show window
        self.resize(width, height)
        if maximized:
            self.showMaximized()
        else:
            self.show()

        # _esc_qshortcut_installed
        try:
            from PyQt6.QtGui import QShortcut, QKeySequence
            from canvas import _global_escape_to_select_move
            self._esc_shortcut = QShortcut(QKeySequence("Escape"), self)
            self._esc_shortcut.activated.connect(_global_escape_to_select_move)
        except Exception:
            pass

        wait(50) # wait for window to appear, to position any popup dialogs correctly
        # first open the file passed at commandline, then try crash recovery
        if filename:
            self.openFile(filename)
        # AutoSave manager for crash recovery
        self.autosave_manager = AutosaveManager(self)
        self.actionAutosaveSettings.triggered.connect(self.autosave_manager.show_settings)
        # Offer restore if autosave files exist (e.g. after a crash)
        self.autosave_manager.check_and_offer_restore()
        if not self.tabs[0].canvas.objects:# first tab is empty if restored session
            self.closeTab(0)
        # check for update in background
        last_check_date = self.settings.value("UpdateCheckDate", "20250101")
        last = datetime.strptime(last_check_date, "%Y%m%d")
        today = datetime.now()
        if last>today or (today-last).days>=7:# last>today happens if system date is incorrect
            self.thread = QThread(self)
            self.updater = UpdateChecker(__version__)
            self.updater.moveToThread(self.thread)# must be moved before connecting signals
            self.updater.updateCheckFinished.connect(self.onUpdateCheckFinish)
            self.thread.started.connect(self.updater.checkForUpdate)
            self.thread.finished.connect(self.thread.deleteLater)
            QTimer.singleShot(1000, self.thread.start)

    def loadSettings(self):
        """ load global Settings """
        settings = QSettings("chemcanvas", "chemcanvas", self)
        # autosave settings
        Settings.autosave = settings.value("AutoSave", "true")=="true"
        Settings.autosave_interval = int(settings.value("AutoSaveInterval", 60))
        # page settings
        new_page_size = settings.value("NewPageSize", "826,1169") # default A4
        Settings.new_page_size = tuple(map(float, new_page_size.split(",")))
        new_page_margins = settings.value("NewPageMargins", "0,0,0,0")
        Settings.new_page_margins = tuple(map(float, new_page_margins.split(",")))
        Settings.show_page_grid = settings.value("ShowPageGrid", "false")=="true"
        Settings.show_rulers = settings.value("ShowRulers", "false")=="true"
        Settings.ruler_unit = settings.value("RulerUnit", "mm")
        Settings.page_grid_spacing = int(settings.value("PageGridSpacing", Settings.page_grid_spacing))
        Settings.page_grid_major_every = int(settings.value("PageGridSpacing", Settings.page_grid_major_every))
        # image export settings
        Settings.image_export_dpi = int(self.settings.value("ImageExportDpi", Settings.image_export_dpi))
        Settings.image_export_margin = int(self.settings.value("ImageExportMargin", Settings.image_export_margin))
        Settings.image_export_background = self.settings.value("ImageExportBackground", Settings.image_export_background)
        Settings.svg_atom_text_as_path = self.settings.value("SvgAtomTextAsPath", "false")=="true"
        # drawing settings
        settings.beginGroup("Custom_Style")
        Settings.atom_font_size = int(settings.value("atom_font_size", Settings.atom_font_size))
        Settings.bond_length = int(settings.value("bond_length", Settings.bond_length))
        Settings.bond_width = float(settings.value("bond_width", Settings.bond_width))
        Settings.bond_spacing = float(settings.value("bond_spacing", Settings.bond_spacing))
        Settings.bold_width = float(settings.value("bold_width", Settings.bold_width))
        Settings.hash_spacing = float(settings.value("hash_spacing", Settings.hash_spacing))
        Settings.electron_dot_size = float(settings.value("electron_dot_size", Settings.electron_dot_size))
        Settings.arrow_line_width = float(settings.value("arrow_line_width", Settings.arrow_line_width))
        Settings.arrow_head_dimensions = str_to_tuple(settings.value("arrow_head_dimensions",
                                        str(Settings.arrow_head_dimensions)))
        Settings.plus_size = int(settings.value("plus_size", Settings.plus_size))
        settings.endGroup()

    @property
    def tabs(self):
        return [self.tabWidget.widget(i) for i in range(self.tabWidget.count())]

    @property
    def curr_tab(self):
        return self.tabWidget.currentWidget()

    def newTab(self):
        tab = CanvasTab(self.tabWidget, self.new_tab_id)
        self.new_tab_id += 1
        index = self.tabWidget.addTab(tab, "Untitled")
        self.tabWidget.setCurrentIndex(index)
        self.onTabChanged(index)
        self.tabWidget.tabBar().setVisible(self.tabWidget.count()>1)
        return tab

    def closeTab(self, index):
        if self.tabWidget.count() == 1:
            # Don't allow closing the last tab
            return False
        if self.tabWidget.widget(index).canvas.objects:
            if QMessageBox.question(self, "Close Tab ?", "Close this non-empty tab ?",
                QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No, QMessageBox.StandardButton.Yes) != QMessageBox.StandardButton.Yes:
                return
        # delete autosaves
        self.autosave_manager.remove_backup_for_tab( self.tabWidget.widget(index))
        if App.tool:
            App.tool.clear()
        self.tabWidget.removeTab(index)
        # Auto hide tab bar, when no. of tab widget is one
        self.tabWidget.tabBar().setVisible(self.tabWidget.count()>1)
        return True

    def closeCurrentTab(self, index):
        """Close current tab"""
        self.tabWidget.closeTab(self.tabWidget.currentIndex())

    def onTabChanged(self, index):
        """Called when active tab changes"""
        if App.tool:
            App.tool.clear()
        tab = self.tabWidget.widget(index)
        App.canvas = tab.canvas
        self.updatePageIndicator()
        self.setDocumentSaved(App.canvas.is_saved)


    def onWebSearchClick(self):
        if not self.searchBox.text():
            QMessageBox.warning(self, "SearchBox Empty !", "First type compound name in search box, then click this button")
            return
        self.templateSearchWidget.webSearchTemplate()

    def onSearchTextChange(self, text):
        if text and not self.templateSearchWidget:
            self.templateSearchWidget = TemplateSearchWidget(self)
            self.templateSearchWidget.setSearchBox(self.searchBox)
            self.templateSearchWidget.templateSelected.connect(self.useTemplate)
        # show or hide
        self.templateSearchWidget.setVisible(bool(text))


    def useTemplate(self, title):
        """ Select searched template as floating candidate without auto-placing on canvas """
        self.searchBox.clear()
        btn = self.addToRecentTemplates(title)
        btn.defaultAction().trigger()
        if hasattr(self, "selectToolByName"):
            self.selectToolByName("StructureTool")
        from tools import toolsettings
        toolsettings["mode"] = "template"
        toolsettings["structure"] = title
        if getattr(App, "tool", None) and hasattr(App.tool, "init_subtool"):
            App.tool.init_subtool("template")
        floater = get_active_floater()
        if floater and getattr(App, "canvas", None):
            try:
                from PyQt6.QtGui import QCursor
                pt = App.canvas.mapToScene(App.canvas.mapFromGlobal(QCursor.pos()))
                floater.update_preview(pt.x(), pt.y())
            except Exception:
                pass

    def addToRecentTemplates(self, title):
        """ show template in recent templates list """
        template = App.template_manager.templates[title]
        for i in range(self.templateLayout.count()):
            widget = self.templateLayout.itemAt(i).widget()
            if widget.defaultAction().value == title:# template already exists in recents
                return widget
        btn = DraggableTemplateButton(self)
        canvas = Canvas()
        thumbnail = canvas.renderObjects([template]).scaledToHeight(48, Qt.TransformationMode.SmoothTransformation)
        btn.setPixmap(QPixmap.fromImage(thumbnail))
        self.templateLayout.addWidget(btn)
        action = QAction(title, self)
        action.key = "template"
        action.value = title
        action.setCheckable(True)
        self.structureGroup.addAction(action)
        btn.setDefaultAction(action)
        btn.setToolTip(title)
        # if added template Button is not properly visible, remove least used Buttons
        key = lambda t: App.template_manager.templates_usage_count[t]
        recents = sorted(App.template_manager.recent_templates, key=key)
        for template in recents:
            wait(30)# give time to have visible changes
            if btn.visibleRegion().boundingRect().height() >= btn.size().height():
                break
            # remove template btn
            i = App.template_manager.recent_templates.index(template)
            App.template_manager.recent_templates.pop(i)
            widget = self.templateLayout.itemAt(i).widget()
            self.templateLayout.removeWidget(widget)
            widget.deleteLater()
        App.template_manager.recent_templates.append(title)
        App.template_manager.templates_usage_count[title] = 0
        return btn

    def showTemplateChooserDialog(self):
        """ On clicking More templates button, show template chooser dialog """
        dlg = TemplateChooserDialog(self)
        if dlg.exec()==QDialog.DialogCode.Accepted:
            title = dlg.selected_template
            btn = self.addToRecentTemplates(title)
            btn.defaultAction().trigger()# select the button

    def manageTemplates(self):
        """ manage template files and its templates """
        dlg = TemplateManagerDialog(self)
        dlg.exec()


    def onZoomSliderMoved(self, index):
        scale = self.zoom_levels[index] / 100
        for view_tab in self.tabs:
            view_tab.resetTransform()
            view_tab.scale(Settings.basic_scale*scale, Settings.basic_scale*scale)
        for view_tab in self.tabs:
            view_tab.updateRulers()
        self.zoomLabel.setText("%i%%"%int(scale*100))

    def updatePageIndicator(self):
        # curr page index starts from zero
        curr, total = App.canvas.curr_page_no+1, App.canvas.pages_count
        self.pageIndicator.setText("Page %i/%i" % (curr, total))

    def selectToolByName(self, tool_name):
        """ with this we can switch tool type """
        if App.tool and App.tool.class_name == tool_name:
            return
        for action in self.toolGroup.actions():
            if action.name == tool_name:
                action.trigger()
                return

    def onToolClick(self, action):
        """ a slot which is called when tool is clicked """
        tool_name = action.name
        if App.tool:
            if App.tool.class_name == tool_name:# already selected
                return
            App.tool.clear()
        self.clearStatus()
        self.remove_settingsbar_actions(self.subToolBar.actions())# remove all
        toolsettings.setScope(tool_name)
        self.createSettingsBar(tool_name)
        App.tool = tool_class(tool_name)()

    def remove_settingsbar_actions(self, actions):
        """ pass QToolBar.actions() as argument to remove all actions """
        action_groups = set()

        for action in actions:
            self.subToolBar.removeAction(action)
            if grp := action.actionGroup():
                action_groups.add(grp)
                grp.removeAction(action)
            action.deleteLater()

        [grp.deleteLater() for grp in action_groups]


    def createSettingsBar(self, tool_name):
        """ called when tool changes """
        if not tool_name in settings_template:
            return
        groups = settings_template[tool_name]
        self.create_settingsbar_from_template(groups)

    def create_settingsbar_from_template(self, template):
        prev_actions = self.subToolBar.actions()
        # create subtools
        for group_type, group_name, templates in template:
            if group_type=="ButtonGroup":
                toolGroup = QActionGroup(self.subToolBar)
                selected_value = toolsettings[group_name]
                for (action_name, title, icon_name) in templates:
                    action = self.subToolBar.addAction(get_icon(f":/icons/{icon_name}"), title)
                    action.key = group_name
                    action.value = action_name
                    action.setCheckable(True)
                    toolGroup.addAction(action)
                    if action_name == selected_value:
                        action.setChecked(True)

                toolGroup.triggered.connect(self.onSubToolClick)
                self.subToolBar.addSeparator()

            elif group_type=="Button":
                title, icon_name = templates
                icon = icon_name and get_icon(f":/icons/{icon_name}") or QIcon()
                action = self.subToolBar.addAction(icon, title)
                action.key = group_name
                action.value = title

                btn = self.subToolBar.widgetForAction(action)
                btn.triggered.connect(self.onButtonClick)

            elif group_type=="SpinBox":
                spinbox = QSpinBox() # ToolBar takes ownership of the widget
                spinbox.setRange(templates[0], templates[1])
                spinbox.setSingleStep(templates[2])
                spinbox.setValue(toolsettings[group_name])
                action = self.subToolBar.addWidget(spinbox)
                action.key = group_name
                spinbox.key = group_name
                spinbox.valueChanged.connect(self.onSpinValueChange)

            elif group_type=="DoubleSpinBox":
                spinbox = QDoubleSpinBox() # ToolBar takes ownership of the widget
                spinbox.setRange(templates[0], templates[1])
                spinbox.setSingleStep(templates[2])
                spinbox.setDecimals(1)
                spinbox.setValue(toolsettings[group_name])
                action = self.subToolBar.addWidget(spinbox)
                action.key = group_name
                spinbox.key = group_name
                spinbox.valueChanged.connect(self.onSpinValueChange)

            elif group_type=="FontComboBox":
                widget = QFontComboBox()
                index = widget.findText(toolsettings[group_name])# -1 if not found
                if index >=0:
                    widget.setCurrentIndex(index)
                action = self.subToolBar.addWidget(widget)
                action.key = group_name
                widget.key = group_name
                widget.currentIndexChanged.connect(self.onFontChange)

            elif group_type=="PaletteWidget":
                widget = PaletteWidget(self.subToolBar,
                                        basic_colors, len(basic_colors))
                widget.setColor(toolsettings[group_name])
                action = self.subToolBar.addWidget(widget)
                action.key = group_name
                widget.key = group_name
                widget.colorSelected.connect(self.onColorSelect)

            elif group_type=="ColorButton":
                widget = ColorButton(self.subToolBar)
                widget.popup().hideNoneButton()
                widget.setColor(toolsettings[group_name])
                action = self.subToolBar.addWidget(widget)
                action.key = group_name
                widget.popup().key = group_name
                widget.popup().colorSelected.connect(self.onColorSelect)

            elif group_type=="FillColorButton":
                widget = ColorButton(self.subToolBar, colors=fill_colors)
                widget.setColor(toolsettings[group_name])
                action = self.subToolBar.addWidget(widget)
                action.key = group_name
                widget.popup().key = group_name
                widget.popup().colorSelected.connect(self.onColorSelect)

            elif group_type=="Label":
                title = group_name
                widget = QLabel(title, self.subToolBar)
                action = self.subToolBar.addWidget(widget)
        # return newly added actions
        return [action for action in self.subToolBar.actions() if action not in prev_actions]


    def onButtonClick(self, action):
        App.tool.on_property_change(action.key, action.value)

    def onSubToolClick(self, action):
        """ On click on a grouped button on subtoolbar """
        App.tool.on_property_change(action.key, action.value)
        toolsettings[action.key] = action.value

    def onSpinValueChange(self, val):
        spinbox = self.sender()# get sender of this signal
        App.tool.on_property_change(spinbox.key, val)
        toolsettings[spinbox.key] = val

    def onFontChange(self, index):
        combo = self.sender()
        App.tool.on_property_change(combo.key, combo.currentText())
        toolsettings[combo.key] = combo.itemText(index)

    def onColorSelect(self, color):
        """ This is a slot which receives colorSelected() signal from PaletteWidget """
        widget = self.sender()
        App.tool.on_property_change(widget.key, color)
        toolsettings[widget.key] = color


    def selectStructure(self, title):
        for action in self.structureGroup.actions():
            if action.value == title:
                action.trigger()

    def onVertexTypeChange(self, action):
        """ called when one of the item in structureGroup is clicked """
        self.selectToolByName("StructureTool")
        toolsettings['structure'] = action.value
        App.tool.on_property_change('mode', action.key)
        
    def onOpenPeriodicTable(self):
        symbol = open_periodic_table_dialog(self)
        if not symbol:
            return
        # Check if element already has a button in the Elements grid
        for action in self.structureGroup.actions():
            if getattr(action, 'key', None) == 'atom' and getattr(action, 'value', None) == symbol:
                action.trigger()
                return
        # Otherwise switch StructureTool directly to the picked element
        self.selectToolByName("StructureTool")
        toolsettings['structure'] = symbol
        App.tool.on_property_change('mode', 'atom')
        if checked := self.structureGroup.checkedAction():
            checked.setChecked(False)
        self.showStatus(f"Active element: {symbol}")

    def change_StructureTool_mode(self, mode):
        """ called by StructureTool.on_property_change(),
        handles selecting and deselecting buttons """
        if mode == toolsettings.getValue("StructureTool", 'mode'):
            return
        # deselect ring or chain tool if not atom mode
        self.set_tool_property('mode', mode)
        # settings for selected mode
        if mode =='atom':
            # select single bond if no bond is selected
            if toolsettings['bond_type']==None:
                self.set_tool_property('bond_type', 'single')
        else:
            # bond should be deselected in all other modes
            self.set_tool_property('bond_type', None)
            # structure should be deselected in ring and chain tool
            if mode in ('chain', 'ring'):
                if action := self.structureGroup.checkedAction():
                    action.setChecked(False)


    def set_tool_property(self, key, val):
        """ change toolsettings value and update settingsbar"""
        toolsettings[key] = val
        # show updated value
        for action in self.subToolBar.actions():
            if not hasattr(action, "key") or action.key != key:
                continue
            widget = self.subToolBar.widgetForAction(action)

            if isinstance(widget, QToolButton):
                action.setChecked(action.value==val)

            elif isinstance(widget, QSpinBox):
                widget.setValue(int(val))

            elif isinstance(widget, QFontComboBox):
                index = widget.findText(val)# -1 if not found
                if index >=0:
                    widget.setCurrentIndex(index)

            elif isinstance(widget, PaletteWidget):
                widget.setCurrentIndex(val)




    # ------------------------ FILE -------------------------

    def setDocumentSaved(self, saved):
        self.actionSave.setEnabled(not saved)
        # update window title
        if filename := self.curr_tab.filename:
            filename = os.path.basename(filename)
            if not saved:
                filename = "*" + filename
            self.setWindowTitle(filename)
        else:
            self.setWindowTitle(self.default_title)


    def openFile(self, filename=None, is_backup=False):
        """ if filename not passed, filename is obtained via FileDialog.
        When @is_backup is true, file is treated as backup file, and filename is ignored """
        if filename:
            if not os.path.exists(filename):
                return False
        # get filename to open
        else:
            filtr = get_read_filters()
            filename, filtr = QFileDialog.getOpenFileName(self, "Open File", self.curr_tab.filename,
                            "%s;;All Files (*)" % filtr)
            if not filename:
                return False
        # read file
        try:
            reader = create_file_reader(filename)
            if not reader:
                self.showStatus("Failed to read file : fileformat not supported !")
                return False
            doc = reader.read(filename)
            if reader.status=="failed":
                self.showError("Failed to read file !", reader.message)
                return False
            elif reader.status=="warning":
                self.showStatus(reader.message)
            if not doc or not doc.pages[0].objects:
                return False
        except Exception as e:
            self.showException(e)
            return False
        # On Success
        is_new = App.canvas.setDocument(doc)
        App.canvas.save_state_to_undo_stack("Open File")
        if is_new:
            self.curr_tab.selected_filter = ""# reset
            # if backup file is read, ignore the filename. and mark as unsaved
            if not is_backup:
                self.curr_tab.setFilename(filename)
                App.canvas.undo_manager.mark_saved_to_disk()
                self.setDocumentSaved(True) # also updates window title
            self.updatePageIndicator() # page count may be changed
        if not is_backup:
            self.addToRecentFiles(filename)
        return True

    def openFileInNewTab(self):
        filtr = get_read_filters()
        filename, filtr = QFileDialog.getOpenFileName(self, "Open File", self.curr_tab.filename,
                        "%s;;All Files (*)" % filtr)
        if not filename:
            return False
        self.newTab()
        self.openFile(filename)

    def saveFile(self, filename):
        App.tool.clear()
        # create format class
        writer = create_file_writer(filename)
        if not writer:
            return False
        # write document
        try:
            doc = App.canvas.getDocument()
            writer.write(doc, filename)
            if writer.status=="failed":
                self.showError("Failed to save !", writer.message)
                return
            elif writer.status=="warning":
                self.showStatus(writer.message)
        except Exception as e:
            self.showException(e)
            return
        self.curr_tab.setFilename(filename)
        App.canvas.undo_manager.mark_saved_to_disk()
        self.setDocumentSaved(True) # also updates window title

    def overwrite(self):
        if not self.curr_tab.filename:
            return self.saveFileAs()
        # partially supported file formats should not be overwritten without confirmation
        if not self.curr_tab.filename.endswith("ccdx"):
            if QMessageBox.question(self, "Overwrite ?", "Overwrite current file ?",
                QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No, QMessageBox.StandardButton.Yes) != QMessageBox.StandardButton.Yes:
                return
        self.saveFile(self.curr_tab.filename)


    def saveFileAs(self):
        path = self.curr_tab.filename or self.getSaveFileName("ccdx")
        filters = get_write_filters()
        sel_filter = self.curr_tab.selected_filter or choose_filter(filters, path)
        # sel_filter is None if the file format is readable but not writable
        if not sel_filter:
            path = os.path.splitext(path)[0] + ".ccdx"

        filename, sel_filter = QFileDialog.getSaveFileName(self, "Save File",
                        path, filters, sel_filter)
        if not filename:
            return False
        self.curr_tab.selected_filter = sel_filter
        return self.saveFile(filename)


    def getSaveFileName(self, extension):
        if self.curr_tab.filename:
            name, ext = os.path.splitext(self.curr_tab.filename)
        else:
            name = "mol"
        return get_new_filename(name + "." + extension)


    def exportAsPNG(self):
        App.tool.clear()
        image = App.canvas.getImage(dpi=Settings.image_export_dpi, margin=Settings.image_export_margin)
        if image.isNull():
            return
        path = self.getSaveFileName("png")
        filename, filtr = QFileDialog.getSaveFileName(self, "Save File",
                        path, "PNG Image (*.png)")
        if not filename:
            return
        image.save(filename)


    def exportAsSVG(self):
        App.tool.clear()
        path = self.getSaveFileName("svg")
        filename, filtr = QFileDialog.getSaveFileName(self, "Save File",
                        path, "SVG Image (*.svg)")
        if not filename:
            return
        try:
            svg = App.canvas.getSvg()
            # save file
            with io.open(filename, 'w', encoding='utf-8') as svg_file:
                svg_file.write(svg)
        except Exception as e:
            self.showException(e)

    def exportAsSvgEditable(self):
        App.tool.clear()
        path = self.getSaveFileName("svg")
        filename, filtr = QFileDialog.getSaveFileName(self, "Save File",
                        path, "SVG Image (*.svg)")
        if not filename:
            return
        self.saveFile(filename)


    def exportAsPDF(self):
        App.tool.clear()
        path = self.getSaveFileName("pdf")
        filename, filtr = QFileDialog.getSaveFileName(self, "Save File",
                        path, "Portable Document Format (*.pdf)")
        if not filename:
            return
        writer = QPdfWriter(filename)
        writer.setCreator("ChemCanvas")
        writer.setTitle("ChemCanvas Drawing")
        page_w, page_h = App.canvas.page_size_pt
        page_size = QPageSize(QSize(int(round(page_w)), int(round(page_h))))
        writer.setPageSize(page_size)
        layout = writer.pageLayout()
        layout.setMargins(QMarginsF(0, 0, 0, 0))
        writer.setPageLayout(layout)
        # prevent painting unwanted items
        App.canvas.set_nonprinting_items_visible(False)
        # paint on pages
        painter = QPainter(writer)
        for page_no in range(App.canvas.pages_count):
            if page_no!=0:
                writer.newPage()
            x1,y1,x2,y2 = App.canvas.get_page_rect(page_no)
            App.canvas.render(painter, QRectF(), QRectF(x1,y1,x2-x1,y2-y1))
        painter.end()
        App.canvas.set_nonprinting_items_visible(True)

    def imageExportSettings(self):
        dlg = ImageExportSettingsDialog(self)
        if dlg.exec()==QDialog.DialogCode.Accepted:
            Settings.image_export_dpi = dlg.getDpi()
            Settings.image_export_margin = dlg.getMargin()
            Settings.image_export_background = dlg.getBackground()
            Settings.svg_atom_text_as_path = dlg.getSvgAtomTextAsPath()
            self.settings.setValue("ImageExportDpi", Settings.image_export_dpi)
            self.settings.setValue("ImageExportMargin", Settings.image_export_margin)
            self.settings.setValue("ImageExportBackground", Settings.image_export_background)
            self.settings.setValue("SvgAtomTextAsPath", Settings.svg_atom_text_as_path)

    def updateOpenRecentMenu(self):
        """ clear and regenerate open recent menu """
        self.openRecentMenu.clear()
        self.recent_files = self.recent_files[-10:]
        for filename in reversed(self.recent_files):
            if os.path.exists(filename):
                name = elideMiddle(os.path.basename(filename), 60)
                action = self.openRecentMenu.addAction(name, self.openRecentFile)
                action.filename = filename
        self.openRecentMenu.addSeparator()
        self.openRecentMenu.addAction(QIcon(':/icons/edit-clear.png'), 'Clear Recents', self.clearRecents)

    def openRecentFile(self):
        action = self.sender()
        self.openFile(action.filename)

    def addToRecentFiles(self, filename):
        if filename in self.recent_files:
            self.recent_files.remove(filename)
        self.recent_files.append(filename)

    def clearRecents(self):
        self.recent_files.clear()
        self.settings.remove("RecentFiles")

    # ------------------------ EDIT -------------------------

    def undo(self):
        App.canvas.undo()

    def redo(self):
        App.canvas.redo()


    # ------------------------ VIEW -------------------------

    def showPageGrid(self, checked):
        Settings.show_page_grid = self.actionShowGrid.isChecked()
        self.settings.setValue("ShowPageGrid", checked)
        for tab in self.tabs:
            tab.canvas.update_page_grid_settings()
            tab.canvas.update_page_grid()

    def setupPageGrid(self):
        dlg = PageGridDialog(self,
                             spacing=App.canvas.page_grid_spacing,
                             major_every=App.canvas.page_grid_major_every)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        Settings.page_grid_spacing = dlg.getSpacing()
        Settings.page_grid_major_every = dlg.getMajorEvery()
        self.settings.setValue("PageGridSpacing", Settings.page_grid_spacing)
        self.settings.setValue("PageGridMajorEvery", Settings.page_grid_major_every)
        for tab in self.tabs:
            tab.canvas.update_page_grid_settings()
            tab.canvas.update_page_grid()

    def showPageRulers(self, checked):
        Settings.show_rulers = self.actionShowRulers.isChecked()
        self.settings.setValue("ShowRulers", Settings.show_rulers)
        for tab in self.tabs:
            tab.updateRulers()

    def onRulerUnitChange(self, action):
        Settings.ruler_unit = "in" if action == self.actionRulerInch else "mm"
        self.settings.setValue("RulerUnit", Settings.ruler_unit)
        for tab in self.tabs:
            tab.updateRulers()

    def toggleRulerUnit(self):
        if Settings.ruler_unit == "mm":
            self.actionRulerInch.trigger()
        else:
            self.actionRulerMM.trigger()

    # ---------------------  Chemistry ----------------------------

    def generateSmiles(self):
        mols = [obj for obj in App.canvas.objects if obj.class_name=="Molecule"]
        if not mols:
            self.showStatus("No molecule is drawn ! Please draw a molecule first.")
            return
        try:
            smiles_gen = Smiles()
            smiles = smiles_gen.generate(mols[-1])
            dlg = TextBoxDialog("Generated SMILES :", smiles, self)
            dlg.setWindowTitle("SMILES")
            dlg.exec()
        except Exception as e:
            self.showException(e)

    def readSmiles(self):
        dlg = TextBoxDialog("Enter SMILES :", "", self, mode="input")
        if dlg.exec()!=QDialog.DialogCode.Accepted:
            return
        text = dlg.text()
        try:
            reader = Smiles()
            doc = reader.read_string(text)
            if reader.status=="failed":
                self.showError("Failed to read SMILES !", reader.message)
                return
            elif reader.status=="warning":
                self.showStatus(reader.message)
            if not doc or not doc.pages[0].objects:
                return
            mol = doc.pages[0].objects[0]
            App.canvas.addObject(mol)
            draw_recursively(mol)
            App.canvas.save_state_to_undo_stack("Read SMILES")
        except Exception as e:
            self.showException(e)


    def printLabel(self):
        dlg = LabelPrintDialog()
        dlg.exec()


    # ------------------------- Others -------------------------------

    def pageSetup(self):
        dlg = PageSetupDialog(self,
                              count=App.canvas.pages_count,
                              page_size=App.canvas.page_size,
                              margins=App.canvas.page_margins)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        count = dlg.getPageCount()
        App.canvas.page_margins = dlg.getMargins()
        page_size = dlg.getPageSize()
        App.canvas.setupPages(*page_size, count)
        self.updatePageIndicator()


    def drawingSettings(self):
        dlg = SettingsDialog(self)
        if dlg.exec()==QDialog.DialogCode.Accepted:
            objects = get_objs_with_all_children(App.canvas.objects)
            atoms = set(o for o in objects if isinstance(o,Atom))
            for atom in atoms:
                atom.font_size = Settings.atom_font_size
                atom.radical_size = Settings.electron_dot_size
            bonds = set(o for o in objects if isinstance(o,Bond))
            for bond in bonds:
                bond.line_width = Settings.bond_width
                bond.line_spacing = Settings.bond_spacing
            arrows = set(o for o in objects if isinstance(o,Arrow))
            for arrow in arrows:
                arrow.line_width = Settings.arrow_line_width
                arrow.update_head_dimensions()
            pluses = set(o for o in objects if isinstance(o,Plus))
            for plus in pluses:
                plus.font_size = Settings.plus_size
            objs = sorted(objects, key=lambda x : x.redraw_priority)
            [o.draw() for o in objs]


    def onShowCarbonModeChange(self, action):
        # Update active default for future molecules and apply to selected molecules only
        mode = action.text()
        Settings.show_carbon = mode
        App.canvas.show_carbon = mode
        self.settings.setValue("ShowCarbon", mode)
        selected_mols = get_selected_molecules(App.canvas)
        if selected_mols:
            for mol in selected_mols:
                mol.show_carbon = mode
                for atom in mol.atoms:
                    atom.update_visibility()
            objects = get_objs_with_all_children(selected_mols)
            objs = sorted(objects, key=lambda x: x.redraw_priority)
            [o.draw() for o in objs]
            App.canvas.save_state_to_undo_stack(f"Show Carbon: {mode}")

    def onShowHydrogenModeChange(self, action):
        # Update active default for future molecules and apply to selected molecules only
        mode = action.text()
        Settings.show_hydrogen = mode
        App.canvas.show_hydrogen = mode
        self.settings.setValue("ShowHydrogen", mode)
        apply_hydrogen_display_mode(App.canvas, mode, selected_only=True)

    def onShowAromaticityToggle(self, checked):
        # Update active default for future molecules and toggle aromaticity on selected molecules
        Settings.show_aromaticity = bool(checked)
        App.canvas.show_aromaticity = bool(checked)
        self.settings.setValue("ShowAromaticity", "true" if checked else "false")
        apply_aromaticity_display_mode(App.canvas, checked, selected_only=True)

    def showStatus(self, msg):
        self.statusbar.showMessage(msg)

    def clearStatus(self):
        self.statusbar.clearMessage()

    def showError(self, title, text):
        QMessageBox.critical(self, title, text)

    def showException(self, error):
        dlg = ErrorDialog(self, str(error), traceback.format_exc())
        dlg.exec()

    def getTextEditor(self):
        return TextEdit(self)

    def checkForUpdate(self):
        """ manual update check """
        dlg = UpdateDialog(self)
        dlg.exec()

    def onUpdateCheckFinish(self, latest_version, changelog):
        """ callback for auto update check """
        self.thread.quit()
        self.updater.deleteLater()
        if latest_version:# check success but may not have new version
            self.settings.setValue("UpdateCheckDate", datetime.now().strftime("%Y%m%d"))
            last_checked_version = self.settings.value("LastCheckedVersion", __version__)
            if latest_version==last_checked_version or latest_version==__version__:
                return
            self.settings.setValue("LastCheckedVersion", latest_version)
            # new version available
            dlg = UpdateDialog(self)
            dlg.latest_version = latest_version
            dlg.changelog = changelog
            dlg.enlarge()
            dlg.onNewVersionAvailable()
            dlg.exec()



    def showAbout(self):
        lines = ("<h1>ChemCanvas</h1>",
            "A Chemical Drawing Tool<br><br>",
            "ChemCanvas : %s<br>" % __version__,
            "Qt : %s<br>" % qVersion(),
            "Python : %s<br>" % platform.python_version(),
            "Copyright &copy; %s %s &lt;%s&gt;" % (COPYRIGHT_YEAR, AUTHOR_NAME, AUTHOR_EMAIL))
        QMessageBox.about(self, "About ChemCanvas", "".join(lines))

    def resizeEvent(self, ev):
        QMainWindow.resizeEvent(self, ev)
        if self.templateSearchWidget:
            self.templateSearchWidget.reposition()

    def closeEvent(self, ev):
        """ Confirm exit and prompt to save unsaved documents before closing """
        unsaved_tabs = [
            (i, tab) for i, tab in enumerate(self.tabs)
            if not tab.canvas.is_saved and tab.canvas.objects
        ]
        if unsaved_tabs:
            for i, tab in unsaved_tabs:
                self.tabWidget.setCurrentIndex(i)
                doc_name = os.path.basename(tab.filename) if tab.filename else "Untitled"
                reply = QMessageBox.question(
                    self,
                    "Save Changes?",
                    f"Document '{doc_name}' has unsaved changes.\nDo you want to save before exiting?",
                    QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel,
                    QMessageBox.StandardButton.Save,
                )
                if reply == QMessageBox.StandardButton.Save:
                    self.overwrite()
                    if not tab.canvas.is_saved:
                        ev.ignore()
                        return
                elif reply == QMessageBox.StandardButton.Cancel:
                    ev.ignore()
                    return
        else:
            reply = QMessageBox.question(
                self,
                "Exit ChemCanvas?",
                "Are you sure you want to exit ChemCanvas?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.Yes,
            )
            if reply != QMessageBox.StandardButton.Yes:
                ev.ignore()
                return

        # Save all settings on window close
        self.autosave_manager.remove_all_backups()
        self.settings.setValue("WindowMaximized", self.isMaximized())
        if not self.isMaximized():
            self.settings.setValue("WindowWidth", self.width())
            self.settings.setValue("WindowHeight", self.height())
        if self.curr_tab.filename:
            self.settings.setValue("WorkingDir", os.path.dirname(self.curr_tab.filename))
        self.settings.setValue("RecentFiles", self.recent_files)
        QMainWindow.closeEvent(self, ev)




def get_new_filename(filename):
    # get a new filename with number suffix if filename already exists
    dirpath, filename = os.path.split(filename)
    if dirpath:
        dirpath += "/"
    basename, ext = os.path.splitext(filename)
    match = re.match(r"(.*\D)(\d*)", basename)
    if not match:
        return get_new_filename(dirpath + "mol.ccdx")

    num = match.group(2) and int(match.group(2)) or 1

    path = dirpath + basename + ext
    while os.path.exists(path):
        path = dirpath + match.group(1) + str(num) + ext
        num += 1

    return path


def is_dark_mode():
    """ detects if dark theme is in use """
    defaultPalette = QPalette()
    text = defaultPalette.color(QPalette.ColorRole.WindowText)
    window = defaultPalette.color(QPalette.ColorRole.Window)
    return text.lightness() > window.lightness()

def elideMiddle(text, length):
    if len(text) <= length: return text
    return text[:length//2] + '...' + text[len(text)-length+length//2:]


def droppable_filepaths(mime_data):
    """ get list of supported filepaths while drag-and-drop """
    if not mime_data or not mime_data.hasUrls():
        return []
    paths = []
    for url in mime_data.urls():
        if not url.isLocalFile():
            continue
        path = url.toLocalFile()
        if path and os.path.isfile(path) and create_file_reader(path):
            paths.append(path)
    return paths


class CanvasTab(QGraphicsView):
    """Represents a single tab containing a canvas"""

    def __init__(self, tabWidget, tab_id):
        super().__init__(tabWidget)
        self.tabWidget = tabWidget
        self.id = tab_id
        # setup graphics view
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setMouseTracking(True)
        self.setBackgroundBrush(Qt.GlobalColor.gray)
        # this improves drawing speed
        self.setViewportUpdateMode(QGraphicsView.ViewportUpdateMode.BoundingRectViewportUpdate)
        # makes small circles and objects smoother
        self.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        self.setAcceptDrops(True)

        self.scale(Settings.basic_scale, Settings.basic_scale)

        self.canvas = Canvas(self)
        self.canvas.page_margins = Settings.new_page_margins
        self.canvas.update_page_grid_settings()
        self.canvas.setupPages(*Settings.new_page_size, 1)
        self.canvas.show_carbon = Settings.show_carbon
        self.canvas.show_hydrogen = Settings.show_hydrogen
        self.canvas.show_aromaticity = Settings.show_aromaticity
        self.canvas.currentPageChanged.connect(App.window.updatePageIndicator)
        # without accepting dragMoveEvent dropEvent does not occur
        self.dragMoveEvent = self.dragEnterEvent # use same function for both event

        self.filename = ''
        self.selected_filter = ''

        # Page Rulers (Top horizontal + Left vertical + Corner unit badge)
        self.ruler_top_h = 22
        self.ruler_left_w = 28
        self.hRuler = PageRuler(Qt.Orientation.Horizontal, self)
        self.vRuler = PageRuler(Qt.Orientation.Vertical, self)
        self.rulerCorner = RulerCornerWidget(self)
        self.rulerCorner.unitToggled.connect(App.window.toggleRulerUnit)
        self.setAcceptDrops(True)
        self.setMouseTracking(True)
        self._zoom_factor = 1.0
        self._sc_reset_zoom = QShortcut(QKeySequence("Ctrl+0"), self)
        self._sc_reset_zoom.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self._sc_reset_zoom.activated.connect(self.resetZoom)
        self.horizontalScrollBar().valueChanged.connect(self.updateRulers)
        self.verticalScrollBar().valueChanged.connect(self.updateRulers)
        self.updateRulers()

    def updateRulers(self, *args):
        show = Settings.show_rulers
        self.hRuler.setVisible(show)
        self.vRuler.setVisible(show)
        self.rulerCorner.setVisible(show)
        if show:
            self.setViewportMargins(self.ruler_left_w, self.ruler_top_h, 0, 0)
            self.rulerCorner.setGeometry(0, 0, self.ruler_left_w, self.ruler_top_h)
            self.hRuler.setGeometry(self.ruler_left_w, 0, max(0, self.width() - self.ruler_left_w), self.ruler_top_h)
            self.vRuler.setGeometry(0, self.ruler_top_h, self.ruler_left_w, max(0, self.height() - self.ruler_top_h))
            self.rulerCorner.update()
            self.hRuler.update()
            self.vRuler.update()
        else:
            self.setViewportMargins(0, 0, 0, 0)

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self.updateRulers()

    def resetZoom(self):
        self.resetTransform()
        self._zoom_factor = 1.0
        if Settings.show_rulers:
            self.updateRulers()
        if App.window:
            App.window.showStatus("Zoom: 100%")

    def wheelEvent(self, ev):
        if ev.modifiers() & Qt.KeyboardModifier.ControlModifier:
            delta = ev.angleDelta().y()
            if delta == 0:
                return
            factor = 1.15 if delta > 0 else (1.0 / 1.15)
            new_zoom = self._zoom_factor * factor
            if 0.15 <= new_zoom <= 8.0:
                old_anchor = self.transformationAnchor()
                self.setTransformationAnchor(self.ViewportAnchor.AnchorUnderMouse)
                self.scale(factor, factor)
                self._zoom_factor = new_zoom
                self.setTransformationAnchor(old_anchor)
                if Settings.show_rulers:
                    self.updateRulers()
                if App.window:
                    App.window.showStatus(f"Zoom: {int(round(self._zoom_factor * 100))}%")
            ev.accept()
            return
        super().wheelEvent(ev)

    def dragEnterEvent(self, ev):
        if ev.mimeData().hasFormat(MIME_TYPE):
            ev.acceptProposedAction()
        else:
            super().dragEnterEvent(ev)

    def dragMoveEvent(self, ev):
        if ev.mimeData().hasFormat(MIME_TYPE):
            ev.acceptProposedAction()
            scene_pt = self.mapToScene(ev.position().toPoint())
            floater = get_active_floater()
            if floater:
                floater.update_preview(scene_pt.x(), scene_pt.y())
        else:
            super().dragMoveEvent(ev)

    def dragLeaveEvent(self, ev):
        floater = get_active_floater()
        if floater:
            floater.clear()
        super().dragLeaveEvent(ev)

    def dropEvent(self, ev):
        if ev.mimeData().hasFormat(MIME_TYPE):
            ev.acceptProposedAction()
            scene_pt = self.mapToScene(ev.position().toPoint())
            floater = get_active_floater()
            if floater:
                floater.commit_at(scene_pt.x(), scene_pt.y())
        else:
            super().dropEvent(ev)

    def mouseMoveEvent(self, ev):
        if Settings.show_rulers:
            pt = ev.position()
            self.hRuler.setCursorPos(pt.x() - self.ruler_left_w)
            self.vRuler.setCursorPos(pt.y() - self.ruler_top_h)
        super().mouseMoveEvent(ev)

    def setFilename(self, filename):
        self.filename = filename
        if filename=="":# filename may be empty in case of restoring backup file
            self.tabWidget.setTabText(self.tabWidget.currentIndex(), "Untitled")
            return
        name,ext = os.path.splitext(os.path.basename(filename))
        self.tabWidget.setTabText(self.tabWidget.currentIndex(), name)

    def dragEnterEvent(self, ev):
        """ this function overrides dragEnterEvent and dragMoveEvent of graphicsView """
        if droppable_filepaths(ev.mimeData()):
            ev.acceptProposedAction()
        else:
            ev.ignore()

    def dropEvent(self, ev):
        """ this function overrides dropEvent of graphicsView """
        filenames = droppable_filepaths(ev.mimeData())
        if filenames:
            for filename in filenames:
                App.window.openFile(filename)
            return ev.acceptProposedAction()
        ev.ignore()

    def dropEvent(self, ev):
        """ this function overrides dropEvent of graphicsView """
        filenames = droppable_filepaths(ev.mimeData())
        if filenames:
            scene_pos = self.mapToScene(ev.pos())
            # Set the current page before loading files
            page_no = self.canvas.get_page_no_at(scene_pos.x(), scene_pos.y())
            self.canvas.set_curr_page_no(page_no)

            for filename in filenames:
                App.window.openFile(filename)
            return ev.acceptProposedAction()
        ev.ignore()




def main():
    app = QApplication(sys.argv)
    App.dark_mode = is_dark_mode()
    # use fusion style on Windows platform
    if platform.system()=="Windows" and "Fusion" in QStyleFactory.keys():
        app.setStyle(QStyleFactory.create("Fusion"))
    # get absolute filename
    if len(sys.argv)>1 and os.path.exists(os.path.abspath(sys.argv[-1])):
        filename = os.path.abspath(sys.argv[-1])
    else:
        filename = ""
    # load window
    win = Window(filename)
    sys.exit(app.exec())

if __name__ == "__main__":
    main()
