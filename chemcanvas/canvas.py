# -*- coding: utf-8 -*-
# This file is a part of ChemCanvas Program which is GNU GPLv3 licensed
# Copyright (C) 2022-2026 Arindam Chaudhuri <arindamsoft94@gmail.com>
from PyQt6.QtCore import QRectF, QPointF, Qt, pyqtSignal
from PyQt6.QtGui import (QColor, QPen, QBrush, QPolygonF, QPainterPath,
        QFontMetricsF, QFont, QImage, QPainter, QTransform, QTextCharFormat)
from PyQt6.QtWidgets import QGraphicsScene, QGraphicsItem, QGraphicsTextItem, QMenu

from app_data import App, Settings
from undo_manager import UndoManager
from drawing_parents import Color, Font, Align, PenStyle, LineCap, hex_color, Layer
import geometry as geo
from common import float_to_str, bbox_of_bboxes
from tool_helpers import get_objs_with_all_children, draw_objs_recursively, move_objs
from document import Document


# Note :


class Canvas(QGraphicsScene):
    """ The canvas on which all items are drawn """
    currentPageChanged = pyqtSignal(int)
    def __init__(self, view=None):
        QGraphicsScene.__init__(self, view)
        self.view = view
        if view:
            view.setScene(self)
            view.verticalScrollBar().valueChanged.connect(self.onPageScroll)
        # top level objects
        self.objects = []
        # pages
        self.pages_count = 1
        self.curr_page_no = 0 # page index (starts from 0)
        self.page_size = (826, 1169) # pixels @ render_dpi
        self.page_spacing = 20 # pixels @ render_dpi
        self.page_margins = (0,0,0,0) # pixels @ render_dpi
        self.page_backgrounds = []# white background rect items
        self.page_margins_items = [] # margin guides
        self.page_boundary_item = None
        # grid
        self.show_page_grid = False
        self.page_grid_spacing = 20
        self.page_grid_major_every = 5
        self.page_grid_items = []

        self.dirty_objects = set() # redraw_needed

        # event handling
        self.mouse_pressed = False
        self.dragging = False
        self.modifier_keys = set() # set of "Shift", "Ctrl" and "Alt"
        # these are items which are used to focus it's object.
        # each item contains a 'object' variable, which stores the object
        self.focusable_items = set()
        self.do_not_focus = set()
        self.focused_obj = None
        self.selected_objs = []

        # QGraphicsTextItem has a margin on each side, precalculate this
        item = self.addText("")
        self.textitem_margin = item.boundingRect().width()/2
        self.removeItem(item)

        self.undo_manager = UndoManager(self)
        self.show_carbon = Settings.show_carbon
        self.show_hydrogen = Settings.show_hydrogen
        self.show_aromaticity = Settings.show_aromaticity

    @property
    def page_size_pt(self):
        w = self.page_size[0] * 72/Settings.render_dpi
        h = self.page_size[1] * 72/Settings.render_dpi
        return (w, h)

    def get_page_no_at(self, x,y):
        """ get page no at given position. x value is ignored """
        page_no = int(y/(self.page_size[1] + self.page_spacing))
        return max(0, min(page_no, self.pages_count-1))

    def set_curr_page_no(self, page_no):
        """ set current page number """
        if page_no==self.curr_page_no:
            return
        self.curr_page_no = page_no
        self.update_page_boundary()
        self.currentPageChanged.emit(self.curr_page_no)

    def get_page_pos(self, page_no):
        return 0, page_no * (self.page_size[1] + self.page_spacing)

    def get_page_rect(self, page_no):
        y1 = page_no * (self.page_size[1] + self.page_spacing)
        return [0,y1,self.page_size[0], y1+self.page_size[1]]

    def setupPages(self, w, h, count=1):
        """ w and h are in pixels unit """
        # cleanup previous items
        for item in self.page_backgrounds:
            self.removeItem(item)
        self.page_backgrounds.clear()
        #   ---------
        # setup pages
        self.pages_count = count
        self.page_size = w, h
        total_h = self.pages_count * (h + self.page_spacing)
        self.setSceneRect(0, 0, w, total_h)
        # draw page backgrounds
        for i in range(self.pages_count):
            y = i*(h+self.page_spacing)
            bg_item = self.addRect([0,y, w,y+h], style=PenStyle.no_line, fill=(255,255,255))
            bg_item.setZValue(Layer.PAGE_BACKGROUND_LAYER)
            self.page_backgrounds.append(bg_item)
        # create guides
        self.update_page_boundary()
        self.update_margins_guide()
        self.update_page_grid()
        # if objects goes outside of page boundary, bring them inside
        if self.objects:
            self.reposition_out_of_bound_objects()

    def update_page_boundary(self):
        """ update active page guide """
        # clear previous boundary item
        if self.page_boundary_item:
            self.removeItem(self.page_boundary_item)
            self.page_boundary_item = None
        # create boundary item (only if document has multiple pages)
        if self.pages_count>1:
            x1,y1,x2,y2 = self.get_page_rect(self.curr_page_no)
            rect = [x1-3, y1-3, x2+3, y2+3]
            item = self.addRect(rect, 1, color=(40, 120, 240))
            item.setZValue(Layer.PAGE_BACKGROUND_LAYER)
            self.page_boundary_item = item


    def update_margins_guide(self):
        """ update margins rect """
        # clear_page_margins
        for item in self.page_margins_items:
            self.removeItem(item)
        self.page_margins_items.clear()
        # must have one non zero margin
        if not any(self.page_margins):
            return
        dx1,dy1,dx2,dy2 = self.page_margins
        for page_no in range(self.pages_count):
            page_w, page_h = self.page_size
            x1,y1,x2,y2 = self.get_page_rect(page_no)
            rect = [x1+dx1, y1+dy1, x2-dx2, y2-dy2]
            item = self.addRect(rect, 1, Color.gray)
            item.setZValue(Layer.PAGE_BACKGROUND_LAYER + 0.2)
            self.page_margins_items.append(item)


    def update_page_grid(self):
        # clear_page_grid
        for item in self.page_grid_items:
            self.removeItem(item)
        self.page_grid_items.clear()
        # create page grid
        if not self.show_page_grid:
            return
        spacing = self.page_grid_spacing
        major_every = self.page_grid_major_every
        minor_color = (225, 225, 225)
        major_color = (205, 205, 205)
        for page_no in range(self.pages_count):
            page_w, page_h = self.page_size
            x1,y1,x2,y2 = self.get_page_rect(page_no)
            for i in range(1,int(page_w//spacing+1)):
                x = x1 + i*spacing
                color = major_color if i % major_every == 0 else minor_color
                line = self.addLine((x,y1, x,y2), width=1, color=color)
                line.setZValue(Layer.PAGE_BACKGROUND_LAYER + 0.2)
                self.page_grid_items.append(line)
            for i in range(1,int(page_h//spacing+1)):
                y = y1 + i*spacing
                color = major_color if i % major_every == 0 else minor_color
                line = self.addLine((x1,y,x2,y), width=1, color=color)
                line.setZValue(Layer.PAGE_BACKGROUND_LAYER + 0.2)
                self.page_grid_items.append(line)

    def update_page_grid_settings(self):
        """ update values from global settings """
        self.show_page_grid = Settings.show_page_grid
        self.page_grid_spacing = Settings.page_grid_spacing
        self.page_grid_major_every = Settings.page_grid_major_every


    def getDocument(self):
        doc = Document()
        doc.set_pages_count(self.pages_count)
        for page_no, page in enumerate(doc.pages):
            page.pos = self.get_page_pos(page_no)
        doc.page_size = self.page_size
        ext_page_h = self.page_size[1] + self.page_spacing # extended height including spacing
        for o in self.objects:
            cx,cy = geo.rect_get_center( o.bounding_box())
            page_no = int(cy/ext_page_h)
            doc.pages[page_no].objects.append(o)
        return doc

    def setDocument(self, doc):
        """ returns True if new document, False if added to existing document """
        if self.objects:
            objs = [o for pg in doc.pages for o in pg.objects]
            self.add_and_place_objects(objs)
            return False
        # empty canvas, open as new document
        if not doc.has_page_size:
            objects = doc.pages[0].objects
            # calculate and set page size
            bboxes = [obj.bounding_box() for obj in objects]
            bbox = bbox_of_bboxes(bboxes)
            w, h = bbox[2]-bbox[0], bbox[3]-bbox[1]
            size = (595, 842) if w<=h else (842, 595) # A4
            doc.set_page_size_pt(*size)
            # expand width or height if it does not fit A4
            margin = 1/2.54*Settings.render_dpi # 1 cm
            page_w = w+2*margin if w > doc.page_size[0] else doc.page_size[0]
            page_h = h+2*margin if h > doc.page_size[1] else doc.page_size[1]
            doc.page_size = page_w, page_h
            # reposition objects
            x, y = self.find_place_for_obj_size(w, h)
            move_objs(objects, x-bbox[0], y-bbox[1])

        self.setupPages(doc.page_size[0], doc.page_size[1], doc.pages_count)

        for page_no, page in enumerate(doc.pages):
            if page_no != 0:
                page_pos = self.get_page_pos(page_no)
                move_objs(page.objects, *page_pos)
            for obj in page.objects:
                self.addObject(obj)
                draw_objs_recursively([obj])
        return True


    def add_and_place_objects(self, objs):
        """ add objects to already existing document """
        bboxes = [obj.bounding_box() for obj in objs]
        bbox = bbox_of_bboxes(bboxes)
        w, h = bbox[2]-bbox[0], bbox[3]-bbox[1]

        x, y = self.find_place_for_obj_size(w, h)
        move_objs(objs, x-bbox[0], y-bbox[1])

        for obj in objs:
            self.addObject(obj)
            draw_objs_recursively([obj])


    def find_place_for_obj_size(self, w, h):
        """ find place for new object. return new object position."""
        # It works by first placing rect beside the object in lowest position.
        # If does not fit there, then find the object just above rect
        # and place just beside it. Continue the loop until either
        # fit properly or reaches right edge of page.
        margin = 1/2.54*Settings.render_dpi # 1 cm
        spacing = 0.75/2.54*Settings.render_dpi # 0.75 cm
        page_w, page_h = self.page_size
        page_x, page_y = self.get_page_pos(self.curr_page_no)
        min_x, min_y = page_x + margin, page_y + margin
        max_x, max_y = page_x + page_w - margin, page_y + page_h - margin


        objects = self.objects_in_page(self.curr_page_no)
        if not objects:# page empty
            x = min(min_x, page_x+(page_w-w)/2)
            y = min(min_y, page_y+(page_h-h)/2)
            return (x,y)
        rects = [o.bounding_box() for o in objects]
        lowest_rect = max(rects, key=lambda r : r[3])
        baseline = (lowest_rect[3]+lowest_rect[1])/2
        prev_rect = lowest_rect
        while 1:
            # try to place beside previous rect
            x1, x2 = prev_rect[2]+spacing, prev_rect[2]+spacing+w
            rects_above = list(filter(lambda r : x1<r[2] and r[0]<x2, rects))
            if not rects_above:# found place or reached end
                break
            above_rect = max(rects_above, key=lambda r : r[3])
            # check if fits
            if baseline-above_rect[3] > h/2 :# found place
                break
            prev_rect = above_rect
        # try to place object next to previous rect.
        x = x1
        y = baseline - h/2
        # if can not, then place in next line
        if x+w > page_w:
            x = min(margin, page_x + (page_w-w)/2)
            y = lowest_rect[3] + spacing
        # adjust pos when object is outside of page
        x = max(x, 10)
        y = max(min(y, page_y+page_h-h), 10)
        return (x,y)

    def reposition_out_of_bound_objects(self):
        # get objects in each page
        page_w, page_h = self.page_size
        extended_page_h = page_h + self.page_spacing
        for o in self.objects:
            bbox = o.bounding_box()
            cx,cy = geo.rect_get_center(bbox)
            page_no = int(cy/extended_page_h)
            if page_no>self.pages_count-1:
                page_no = self.pages_count-1
            left, top = 0, page_no*extended_page_h
            right, bottom = page_w, top + page_h
            move_x, move_y = 0, 0
            if bbox[0]<left:
                move_x = left-bbox[0]
            if bbox[2]>right:
                move_x = right-bbox[2]
            if bbox[1]<top:
                move_y = top-bbox[1]
            if bbox[3]>bottom:
                move_y = bottom-bbox[3]
            if move_x or move_y:
                move_objs([o], move_x, move_y)
                draw_objs_recursively([o])


    # --------------------- OBJECT MANAGEMENT -----------------------

    def addObject(self, obj):
        self.objects.append(obj)
        obj.canvas = self

    def removeObject(self, obj):
        obj.canvas = None
        self.objects.remove(obj)

    def objects_in_page(self, page_no):
        objs = []
        for o in self.objects:
            cx,cy = geo.rect_get_center( o.bounding_box())
            if int(cy/self.page_size[1]) == page_no:
                objs.append(o)
        return objs

    def objectsInRect(self, rect):
        """ get objects intersected by region rectangle. """
        x1,y1,x2,y2 = rect
        gfx_items = set(self.items(QRectF(x1, y1, x2-x1, y2-y1)))
        return [itm.object for itm in gfx_items & self.focusable_items]

    def objectsInPolygon(self, polygon):
        """ get objects intersected by region rectangle. """
        gfx_items = set(self.items(QPolygonF([QPointF(*pt) for pt in polygon])))
        return [itm.object for itm in gfx_items & self.focusable_items]

    def redraw_dirty_objects(self):
        draw_objs_recursively(self.dirty_objects)
        self.dirty_objects.clear()

    # -------------------- DRAWING COMMANDS -------------------------

    def addLine(self, line, width=1, color=Color.black, style=PenStyle.solid, cap=LineCap.square):
        pen = QPen(QColor(*color), width, Qt.PenStyle(style), Qt.PenCapStyle(cap))
        return QGraphicsScene.addLine(self, *line, pen)

    # A stroked rectangle has a size of (rectangle size + pen width)
    def addRect(self, rect, width=1, color=Color.black, style=PenStyle.solid, fill=None):
        x1,y1, x2,y2 = rect
        pen = QPen(QColor(*color), width, Qt.PenStyle(style))
        if isinstance(fill, tuple):# a color
            fill = QColor(*fill)
        brush = QBrush(fill) if fill else QBrush()
        return QGraphicsScene.addRect(self, x1,y1, x2-x1, y2-y1, pen, brush)

    def addPolygon(self, points, width=1, color=Color.black, style=PenStyle.solid, fill=None):
        polygon = QPolygonF([QPointF(*p) for p in points])
        pen = QPen(QColor(*color), width, Qt.PenStyle(style))
        if isinstance(fill, tuple):# a color
            fill = QColor(*fill)
        brush = QBrush(fill) if fill else QBrush()
        return QGraphicsScene.addPolygon(self, polygon, pen, brush)

    def addPolyline(self, points, width=1, color=Color.black, style=PenStyle.solid):
        shape = QPainterPath(QPointF(*points[0]))
        [shape.lineTo(QPointF(*pt)) for pt in points[1:]]
        pen = QPen(QColor(*color), width, Qt.PenStyle(style))
        return QGraphicsScene.addPath(self, shape, pen)

    def addEllipse(self, rect, width=1, color=Color.black, fill=None):
        x1,y1, x2,y2 = rect
        pen = QPen(QColor(*color), width)
        if isinstance(fill, tuple):# a color
            fill = QColor(*fill)
        brush = QBrush(fill) if fill else QBrush()
        return QGraphicsScene.addEllipse(self, x1,y1, x2-x1, y2-y1, pen, brush)

    def addCubicBezier(self, points, width=1, color=Color.black, style=PenStyle.solid, fill=None):
        """ draw single bezier or multiple connected bezier curves.
        for n curves, it requires 1+3n points"""
        pts = [QPointF(*pt) for pt in points]
        shape = QPainterPath(pts[0])
        for i in range( (len(pts)-1)//3 ):
            shape.cubicTo(*pts[3*i+1:3*i+4])
        pen = QPen(QColor(*color), width, Qt.PenStyle(style))
        if isinstance(fill, tuple):# a color
            fill = QColor(*fill)
        brush = QBrush(fill) if fill else QBrush()
        return QGraphicsScene.addPath(self, shape, pen, brush)

    def addArc(self, rect, start_ang, span_ang, width=1, color=Color.black):
        """ draw arc """
        x1,y1,x2,y2 = rect
        path = QPainterPath()
        path.arcMoveTo(x1,y1,x2-x1,y2-y1, start_ang)
        path.arcTo(x1,y1,x2-x1,y2-y1, start_ang, span_ang)
        pen = QPen(QColor(*color), width)
        return QGraphicsScene.addPath(self, path, pen)

    def addPath(self, path, width=1, color=Color.black, style=PenStyle.solid, fill=None):
        """ draw path from QPainterPath """
        pen = QPen(QColor(*color), width, Qt.PenStyle(style))
        if isinstance(fill, tuple):# a color
            fill = QColor(*fill)
        brush = QBrush(fill) if fill else QBrush()
        return QGraphicsScene.addPath(self, path, pen, brush)


    def addHtmlText(self, text, pos, font=None, align=Align.Left|Align.Baseline, color=(0,0,0)):
        """ Draw Html Text """
        item = QGraphicsTextItem()
        item.setDefaultTextColor(QColor(*color))
        if font:
            _font = QFont(font.name)
            _font.setPixelSize(int(round(font.size)))
            _font.setBold(font.bold)
            _font.setItalic(font.italic)
            item.setFont(_font)
        item.setHtml(text)
        item.text = text # from this we can get the original text we have set
        self.addItem(item)

        font_metrics = QFontMetricsF(item.font())
        item_w = item.boundingRect().width()
        x, y = pos[0]-self.textitem_margin, pos[1]-self.textitem_margin
        w, h = item_w-2*self.textitem_margin, font_metrics.height()
        # horizontal alignment
        if align & Align.HCenter:
            x -= w/2
            # text width must be set to enable html text-align property
            item.document().setTextWidth(item_w)
        elif align & Align.Right:
            x -= w
            item.document().setTextWidth(item_w)
        # vertical alignment
        if align & Align.Baseline:
            y -= font_metrics.ascent()
        elif align & Align.Bottom:
            y -= h
        elif align & Align.VCenter:
            y -= h/2

        item.setPos(x,y)
        return item

    def addChemicalFormula(self, text, pos, align, offset, font, color=(0,0,0)):
        """ draw chemical formula """
        item = QGraphicsTextItem()
        item.IS_FORMULA = True # not a property of QGraphicsTextItem
        item.setDefaultTextColor(QColor(*color))
        if font:
            _font = QFont(font.name)
            _font.setPixelSize(int(round(font.size)))
            item.setFont(_font)
        item.setHtml(text)
        item.text = text # from this we can get the original text we have set
        self.addItem(item)
        w, h = item.boundingRect().getRect()[2:]
        x, y, w = pos[0]-self.textitem_margin, pos[1]-h/2, w-2*self.textitem_margin

        if align == Align.HCenter:
            x -= w/2
        elif align == Align.Left:
            x -= offset
        elif align == Align.Right:
            x -= w - offset
        item.setPos(x,y)
        return item

    # ----------------- GRAPHICS ITEMS MANAGEMENT --------------------

    def get_items_of_objects(self, objects):
        objs = get_objs_with_all_children(objects)
        objs = sorted(objs, key=lambda x : x.redraw_priority)
        items = []
        for obj in objs:
            items += obj.chemistry_items
        return items

    def setItemColor(self, item, color, fill=None):
        pen = item.pen()
        pen.setColor(QColor(*color))
        item.setPen(pen)
        if fill:
            item.setBrush(QBrush(QColor(*fill)))

    def setItemRotation(self, item, rotation):
        """ rotate item by degree """
        # this can be done also with QTransform by
        # first translate(w/2,h/2), then rotate then translate(-w/2,-h/2)
        item.original_pos = item.scenePos()
        item.setTransformOriginPoint(item.boundingRect().center())
        item.setRotation(rotation)

    def item_at(self, x,y):
        return self.itemAt(QPointF(x,y), QTransform())

    def itemBoundingRect(self, item):
        x, y, w, h = item.sceneBoundingRect().getRect()
        if isinstance(item, QGraphicsTextItem):
            return x+self.textitem_margin, y+self.textitem_margin, w-2*self.textitem_margin, h-2*self.textitem_margin
        return x,y,w,h

    def itemBoundingBox(self, item):
        """ return the bounding box of GraphicsItem item """
        x1, y1, x2, y2 = item.sceneBoundingRect().getCoords()
        if isinstance(item, QGraphicsTextItem):
            return [x1+self.textitem_margin, y1+self.textitem_margin,
                    x2-self.textitem_margin, y2-self.textitem_margin]
        return [x1, y1, x2, y2]

    def curr_page_objects_bbox(self):
        objs = self.objects_in_page(self.curr_page_no)
        items = self.get_items_of_objects(objs)
        bboxes = [self.itemBoundingBox(item) for item in items]
        return bbox_of_bboxes(bboxes)

    def set_nonprinting_items_visible(self, visible):
        """ use this to prevent printing unwanted items while generating image or pdf """
        all_items = set(self.items())
        objs = get_objs_with_all_children(self.objects)
        printables = [obj.chemistry_items for obj in objs]
        printables = set([x for items in printables for x in items])
        for item in all_items-printables:
            item.setVisible(visible)

    def toTopLayer(self, item):
        item.setZValue(4)

    def toBottomLayer(self, item):
        item.setZValue(-4)

    def toBondLayer(self, item):
        item.setZValue(-2)

    def toSelectionLayer(self, item):
        item.setZValue(-3)

    def moveItemsBy(self, items, dx, dy):
        """ move graphics item by dx, dy """
        [item.moveBy(dx, dy) for item in items]

    def getCharWidth(self, char, font):
        qfont = QFont(font.name)
        qfont.setPixelSize(int(round(font.size)))
        return QFontMetricsF(qfont).horizontalAdvance(char)

    def getTextWidth(self, text, font):
        qfont = QFont(font.name)
        qfont.setPixelSize(int(round(font.size)))
        return QFontMetricsF(qfont).width(text)

    # --------------------- INTERACTIVE-NESS -----------------------

    def addFocusable(self, graphics_item, obj):
        """ Add drawable objects, e.g bond, atom, arrow etc """
        graphics_item.object = obj
        self.focusable_items.add(graphics_item)

    def removeFocusable(self, graphics_item):
        """ Remove drawable objects, e.g bond, atom, arrow etc """
        if graphics_item in self.focusable_items:
            self.focusable_items.remove(graphics_item)
            graphics_item.object = None

    def changeFocusTo(self, focused_obj):
        """ to remove focus, None should be passed as argument """
        if self.focused_obj is focused_obj:
            return
        # focus is changed, remove focus from prev item and set focus to new item
        if self.focused_obj:
            self.focused_obj.set_focus(False)
        if focused_obj:
            focused_obj.set_focus(True)
        self.focused_obj = focused_obj

    def unfocusObject(self, obj):
        """ called by DrawableObject.delete_from_canvas() """
        if obj is self.focused_obj:
            obj.set_focus(False)
            self.focused_obj = None

    def selectObject(self, obj):
        if obj not in self.selected_objs:
            obj.set_selected(True)
            self.selected_objs.append(obj)

    def selectAll(self):
        self.deselectAll()
        gfx_items = set(self.items())
        selected = [itm.object for itm in gfx_items & self.focusable_items]
        [self.selectObject(o) for o in selected]

    def deselectObject(self, obj):
        if obj in self.selected_objs:
            obj.set_selected(False)
            self.selected_objs.remove(obj)

    def deselectAll(self):
        for obj in self.selected_objs:
            obj.set_selected(False)
        self.selected_objs = []


    #-------------------- EVENT HANDLING -----------------

    def onPageScroll(self, val):
        n = int((val+self.page_spacing)/(self.page_size[1]+self.page_spacing))
        self.set_curr_page_no(n)

    def mousePressEvent(self, ev):
        if ev.button() != Qt.MouseButton.LeftButton:
            return QGraphicsScene.mousePressEvent(self, ev)
        self.mouse_pressed = True
        self.dragging = False
        x, y = ev.scenePos().x(), ev.scenePos().y()
        self._mouse_press_pos = (x, y)
        App.tool.on_mouse_press(x, y)
        QGraphicsScene.mousePressEvent(self, ev)


    def mouseMoveEvent(self, ev):
        pos = ev.scenePos()
        x, y = pos.x(), pos.y()

        if self.mouse_pressed and not self.dragging:
            # to ignore slight movement while clicking mouse
            if not geo.points_within_range([x,y], self._mouse_press_pos, 2):
                self.dragging = True

        # on mouse hover or mouse dragging, find obj to get focus
        if not self.mouse_pressed or self.dragging:
            objs = self.objectsInRect([x-3,y-3,x+3,y+3])
            if objs:
                objs = sorted(objs, key=lambda obj : obj.focus_priority)
                focusables = set(self.items(QPointF(x,y))) & self.focusable_items
                under_cursor = [itm.object for itm in self.items(QPointF(x,y)) if itm in focusables]
                objs = under_cursor + objs
                objs = [o for o in objs if o not in self.do_not_focus]
            focused_obj = objs[0] if objs else None
            self.changeFocusTo(focused_obj)

        App.tool.on_mouse_move(x, y)
        QGraphicsScene.mouseMoveEvent(self, ev)


    def mouseReleaseEvent(self, ev):
        if self.mouse_pressed:
            self.mouse_pressed = False
            pos = ev.scenePos()
            App.tool.on_mouse_release(pos.x(), pos.y())
            self.dragging = False
        QGraphicsScene.mouseReleaseEvent(self, ev)


    def mouseDoubleClickEvent(self, ev):
        if ev.button() == Qt.MouseButton.LeftButton:
            pos = ev.scenePos()
            App.tool.on_mouse_double_click(pos.x(), pos.y())
        QGraphicsScene.mouseDoubleClickEvent(self, ev)


    def contextMenuEvent(self, ev):
        pos = ev.scenePos()
        App.tool.on_right_click(pos.x(), pos.y())


    def keyPressEvent(self, ev):
        if getattr(ev, 'key', lambda: None)() in (16777216, getattr(Qt, 'Key_Escape', 16777216), getattr(getattr(Qt, 'Key', None), 'Key_Escape', 16777216)):
            if _global_escape_to_select_move():
                ev.accept()
                return
        key = ev.key()
        if key in key_name_map:# non-printable keys
            key = key_name_map[key]
            text = ""
            if key in ("Shift", "Ctrl", "Alt"):
                self.modifier_keys.add(key)
                return
        elif ev.text():
            if 33<=key<=126:# printable ASCII characters
                key = chr(key)
            else:
                key = ev.text()
            text = ev.text()
        else:
            return

        App.tool.on_key_press(key, text)


    def keyReleaseEvent(self, ev):
        #print("key released", ev.key())
        try:
            key = key_name_map[ev.key()]
            if key in self.modifier_keys:
                self.modifier_keys.remove(key)
        except KeyError:
            return

    def touchedAtom(self, atom):
        # finds which atoms are touched by arg atom
        items = self.items(QRectF((atom.x-3), (atom.y-3), 7, 7))
        for item in items:
            obj = item.object if item in self.focusable_items else None
            if obj and obj.class_name=="Atom" and obj is not atom:
                return obj
        return None


    # ------------------ CANVAS STATE CACHE ---------------------

    @property
    def is_saved(self):
        return not self.undo_manager.has_unsaved_changes()

    def save_state_to_undo_stack(self, name=''):
        self.undo_manager.save_current_state(name)
        App.window.setDocumentSaved(False)

    def undo(self):
        App.tool.clear()
        self.undo_manager.undo()
        App.window.setDocumentSaved(self.is_saved)

    def redo(self):
        App.tool.clear()
        self.undo_manager.redo()
        App.window.setDocumentSaved(self.is_saved)


    # ------------------------ OTHERS --------------------------

    def getImage(self, dpi=-1, margin=0):
        # source area
        x1, y1, x2, y2 = map(int, self.curr_page_objects_bbox())
        src_rect = QRectF(x1,y1, x2-x1+1, y2-y1+1)
        # dest area
        scale = dpi/Settings.render_dpi if dpi>0 else 1.0
        w, h = int(round((x2-x1+1)*scale)), int(round((y2-y1+1)*scale))
        dst_rect = QRectF(margin, margin, w, h)
        # render
        self.set_nonprinting_items_visible(False)
        image = QImage(w+2*margin, h+2*margin, QImage.Format.Format_ARGB32)
        if Settings.image_export_background=="transparent":
            image.fill(Qt.GlobalColor.transparent)
        else:
            image.fill(QColor(Settings.image_export_background))
        painter = QPainter(image)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.render(painter, dst_rect, src_rect)
        painter.end()
        self.set_nonprinting_items_visible(True)
        return image


    def getSvg(self):
        objs = self.objects_in_page(self.curr_page_no)
        items = self.get_items_of_objects(objs)
        svg_canvas = SvgCanvas()
        for item in items:
            draw_graphicsitem(item, svg_canvas)
        x1,y1, x2,y2 = self.curr_page_objects_bbox()
        x1, y1, x2, y2 = x1-6, y1-6, x2+6, y2+6
        svg_canvas.setViewBox(x1,y1, x2-x1, y2-y1)
        return svg_canvas.getSvg()


    def createMenu(self, title=''):
        # title is only meaningful for submenu. for root menu it must be empty
        return QMenu(title, self.view)

    def showMenu(self, menu, pos):
        if not menu.isEmpty():
            screen_pos = self.view.mapToGlobal(self.view.mapFromScene(*pos))
            menu.exec(screen_pos)
        menu.deleteLater()

    def renderObjects(self, objects):
        """ this is for generating thumbnails """
        bboxes = [obj.bounding_box() for obj in objects]
        bbox = bbox_of_bboxes(bboxes)
        w, h = bbox[2]-bbox[0], bbox[3]-bbox[1]
        page_w, page_h = w+50, h+50

        self.setupPages(page_w, page_h)

        move_objs(objects, 25-bbox[0], 25-bbox[1])

        for obj in objects:
            self.addObject(obj)
            draw_objs_recursively([obj])

        image = self.getImage()
        objs = get_objs_with_all_children(objects)
        for obj in objs:
            obj.delete_from_canvas()
        return image


key_name_map = {
    Qt.Key.Key_Shift: "Shift",
    Qt.Key.Key_Control: "Ctrl",
    Qt.Key.Key_Alt: "Alt",
    Qt.Key.Key_Escape: "Esc",
    Qt.Key.Key_Tab: "Tab",
    Qt.Key.Key_Backspace: "Backspace",
    Qt.Key.Key_Insert: "Insert",
    Qt.Key.Key_Delete: "Delete",
    Qt.Key.Key_Home: "Home",
    Qt.Key.Key_End: "End",
    Qt.Key.Key_PageUp: "PageUp",
    Qt.Key.Key_PageDown: "PageDown",
    Qt.Key.Key_Left: "Left",
    Qt.Key.Key_Right: "Right",
    Qt.Key.Key_Up: "Up",
    Qt.Key.Key_Down: "Down",
    Qt.Key.Key_Return: "Return",
    Qt.Key.Key_Enter: "Enter",# on numpad
}




# ------------------ SVG Canvas ----------------------


def points_str(pts):
    return " ".join(",".join(tuple(map(float_to_str,pt))) for pt in pts)

# converts some basic html4 formattings to svg format
def html_to_svg(text):
    # < and > characters already replaced with &lt; and &gt; in Text obj.
    # replacing & character also replaces & character of &lt; and &gt;
    text = text.replace("&", "&amp;").replace("&amp;lt;", "&lt;").replace("&amp;gt;", "&gt;")
    text = text.replace('<b>', '<tspan font-weight="bold">')
    text = text.replace('<i>', '<tspan font-style="italic">')
    text = text.replace('<u>', '<tspan text-decoration="underline">')
    text = text.replace('<sub>', '<tspan baseline-shift="sub" font-size="75%">')
    text = text.replace('<sup>', '<tspan baseline-shift="super" font-size="75%">')
    for tag in ('</b>', '</i>', '</u>', '</sub>', '</sup>'):
        text = text.replace(tag, '</tspan>')
    return text


class SvgCanvas:
    def __init__(self):
        self.items = []
        self.radial_grads = {}
        self.x = 0
        self.y = 0
        self.w = 300
        self.h = 300

    def setViewBox(self, x, y, w, h):
        self.x, self.y, self.w, self.h = x,y, w,h

    def getSvg(self):
        svg = '<?xml version="1.0" encoding="UTF-8" ?>'
        # we can also include width and height (unit cm or in) to set actual size or to scale svg
        svg += '<svg viewBox="%i %i %i %i"\n' %(self.x, self.y, self.w, self.h)
        svg += '    version="1.1" xmlns="http://www.w3.org/2000/svg" >\n'
        if self.radial_grads:
            svg += "<defs>"
            for grad,grad_id in self.radial_grads.items():
                svg += '\n  <radialGradient id="%s" %s  </radialGradient>' % (grad_id,grad)
            svg += "\n</defs>\n"
        # for text, fill=none must be mentioned
        svg += '<g fill="none" stroke-linecap="square" font-style="normal" >\n'
        for item in self.items:
            svg += item + '\n'
        svg += '</g>\n</svg>'
        return svg

    def drawLine(self, line, pen):
        line = line.x1(), line.y1(), line.x2(), line.y2()
        attrs = ['x1="%s" y1="%s" x2="%s" y2="%s"' % tuple(map(float_to_str, line))]
        attrs += [self.stroke_attrs(pen)]
        cmd = '<line %s />' % " ".join(attrs)
        self.items.append(cmd)

    def drawRect(self, rect, pen, brush):
        x1, y1, x2, y2 =  rect
        attrs = ['x="%s" y="%s" width="%s" height="%s"' % tuple(map(float_to_str,(x1,y1,x2-x1,y2-y1)))]
        attrs += [self.stroke_attrs(pen)]
        attrs += [self.fill_attr(brush)]
        cmd = '<rect %s />' % " ".join(attrs)
        self.items.append(cmd)

    def drawPolygon(self, points, pen, brush):
        attrs = ['points="%s"' % points_str(points)]
        attrs += [self.stroke_attrs(pen)]
        attrs += [self.fill_attr(brush)]
        cmd = '<polygon %s />' % " ".join(attrs)
        self.items.append(cmd)

    def drawEllipse(self, rect, pen, brush):
        x1, y1, x2, y2 = rect
        rx, ry = (x2-x1)/2, (y2-y1)/2
        ellipse = (x1+rx, y1+ry, rx, ry)
        attrs = ['cx="%s" cy="%s" rx="%s" ry="%s"' % tuple(map(float_to_str, ellipse))]
        attrs += [self.stroke_attrs(pen)]
        attrs += [self.fill_attr(brush)]
        cmd = '<ellipse %s />' % " ".join(attrs)
        self.items.append(cmd)

    def drawPath(self, path, pen, brush):
        datas = []
        for i in range(path.elementCount()):
            elm = path.elementAt(i)
            elm_type, x, y = elm.type, elm.x, elm.y
            if elm_type == QPainterPath.ElementType.MoveToElement:
                datas.append("M %g,%g" % (x,y))
            if elm_type == QPainterPath.ElementType.LineToElement:
                datas.append("L %g,%g" % (x,y))
            elif elm_type == QPainterPath.ElementType.CurveToElement:
                datas.append("C %g,%g" % (x,y))
            elif elm_type == QPainterPath.ElementType.CurveToDataElement:
                datas.append("%g,%g" % (x,y))
        attrs = ['d="%s"' % " ".join(datas)]
        # pen to stroke
        attrs += [ self.stroke_attrs(pen)]
        # brush to fill
        attrs += [ self.fill_attr(brush)]
        cmd = "<path %s />" % " ".join(attrs)
        self.items.append(cmd)

    def drawHtmlText(self, text, pos, font, color, transform=None):
        """ Draw Html Text """
        x, y = float_to_str(pos[0]), float_to_str(pos[1])
        attrs = ['x="%s" y="%s"' % (x, y)]
        attrs += ['fill="%s"' % qcolor_to_hex(color)]
        if transform:
            attrs += ['transform="%s"' % transform]
        text = html_to_svg(text)
        cmd = '<text %s>%s</text>' % (" ".join(attrs),text)
        # set font
        font_name, font_size = font.family(), float_to_str(font.pixelSize())
        cmd = '<g font-family="%s" font-size="%spx">%s</g>'%(font_name, font_size, cmd)
        self.items.append(cmd)


    def stroke_attrs(self, pen):
        width = pen.widthF()
        line_style, cap_style = pen.style(), pen.capStyle()
        if line_style==Qt.PenStyle.NoPen:
            return 'stroke="none"'
        attrs = []
        # set stroke width
        attrs += ['stroke-width="%s"' % float_to_str(width)]
        # set stroke color
        attrs += ['stroke="%s"' % qcolor_to_hex(pen.color())]
        # set stroke line style
        if line_style == Qt.PenStyle.DotLine:
            attrs += ['stroke-dasharray="2"']
            cap_style = Qt.PenCapStyle.FlatCap
        elif line_style == Qt.PenStyle.DashLine:
            attrs += ['stroke-dasharray="4"']
            cap_style = Qt.PenCapStyle.FlatCap
        # set line capstyle (butt | square | round)
        # in svg butt is default and in SvgCanvas square is default capstyle
        if cap_style==Qt.PenCapStyle.FlatCap:
            attrs += ['stroke-linecap="butt"']
        elif cap_style==Qt.PenCapStyle.RoundCap:
            attrs += ['stroke-linecap="round"']
        return " ".join(attrs)

    def fill_attr(self, brush):
        if brush.style()==Qt.BrushStyle.SolidPattern:
            fill = qcolor_to_hex(brush.color())
        elif brush.style()==Qt.BrushStyle.RadialGradientPattern:
            fill = self.get_radial_gradient(brush.gradient())
        else:# Qt.BrushStyle.NoBrush
            fill = "none"
        return 'fill="%s"' % fill

    def get_radial_gradient(self, gradient):
        grad = 'cx="%g" cy="%g" ' % (gradient.center().x(), gradient.center().y())
        grad += 'r="%g" >\n' % gradient.radius()
        for offset,color in gradient.stops():
            grad += '    <stop offset="%g" stop-color="%s" />\n' % (offset, qcolor_to_hex(color))
        if gradient.coordinateMode()==gradient.LogicalMode:# use center and radius in pixel val
            grad = 'gradientUnits="userSpaceOnUse" ' + grad
        # if already added, use the previous gradient
        if grad in self.radial_grads:
            grad_id = self.radial_grads[grad]
        else:
            grad_id = "radGrad%i" % len(self.radial_grads)
            self.radial_grads[grad] = grad_id
        return "url(#%s)" % grad_id


def qcolor_to_hex(qcolor):
    # converts QColor to (r,g,b) or (r,g,b,a)
    color = qcolor.getRgb()
    color = color[:3] if color[3] == 255 else color
    # convert to hex format
    return hex_color(color)



# ----------------- GRAPHICS ITEM DRAWING INTERFACE --------------------


def draw_graphicsitem(item, canvas):
    # If a QGraphicsLineItem is moved by calling moveBy() method,
    # the item.line() does not change, instead item.pos() changes.
    # So we need to translate the line coordinates by item pos to get
    # actual coordinates. Thus all other graphics items' coordinates are translated.
    # draw line
    if item.type()==6:# QGraphicsLineItem
        line = item.line().translated(item.scenePos())
        canvas.drawLine(line, item.pen())
    # draw rectangle
    elif item.type()==3:# QGraphicsRectItem
        rect = item.rect().translated(item.scenePos()).getCoords()
        canvas.drawRect(rect, item.pen(), item.brush())
    # draw polygon
    elif item.type()==5:# QGraphicsPolygonItem
        polygon = item.polygon().translated(item.scenePos())
        points = [polygon.at(i) for i in range(polygon.count())]
        points = [(pt.x(), pt.y()) for pt in points]
        canvas.drawPolygon(points, item.pen(), item.brush())
    # draw ellipse
    elif item.type()==4:# QGraphicsEllipseItem
        rect = item.rect().translated(item.scenePos()).getCoords()
        canvas.drawEllipse(rect, item.pen(), item.brush())
    # draw path
    elif item.type()==2:# QGraphicsPathItem
        path = item.path()
        path.translate(item.scenePos())
        canvas.drawPath(path, item.pen(), item.brush())
    # draw text
    elif item.type()==8:# QGraphicsTextItem
        if hasattr(item, "IS_FORMULA") and Settings.svg_atom_text_as_path:
            path = text_item_to_path(item)
            path.translate(item.scenePos())
            canvas.drawPath(path, QPen(Qt.PenStyle.NoPen), QBrush(item.defaultTextColor()))
        else:
            text = item.text# not a property of QGraphicsTextItem, but we added it in our canvas
            margin = item.scene().textitem_margin
            font_metrics = QFontMetricsF(item.font())
            if item.rotation()==0:
                pos = item.scenePos()
            else:
                # rotation changes scenePos(). retrieve scenePos() before rotation
                tfm = item.transform()
                tfm.translate(item.transformOriginPoint().x(), item.transformOriginPoint().y())
                tfm.rotate(item.rotation())
                tfm.translate(-item.transformOriginPoint().x(), -item.transformOriginPoint().y())
                pos = item.scenePos() - tfm.map(QPointF(0,0))

            x = pos.x() + margin
            y = pos.y() + margin + font_metrics.ascent()# top alignment to baseline alignment
            for line in text.split("<br>"):
                if item.rotation()!=0:# this works for single line text only
                    c = pos + item.transformOriginPoint()# rotation center
                    transform = "rotate(%f,%f,%f)" % (item.rotation(), c.x(), c.y())
                else:
                    transform = None
                canvas.drawHtmlText(line, (x, y), item.font(), item.defaultTextColor(), transform)
                y += font_metrics.height()



def text_item_to_path(item):
    """ convert QGraphicsTextItem to QPainterPath required for SVG export.
    It only handles bold, italic and subscript text, but not superscript, underline """
    result = QPainterPath()
    document = item.document()

    block = document.begin()

    while block.isValid():

        block_position = block.layout().position()
        # iterate over all QTextFragments of the block
        it = block.begin()
        while not it.atEnd():
            fragment = it.fragment()

            if fragment.isValid():
                # we have to manually lower subscript text
                fmt = fragment.charFormat()
                offset_y = 0
                if fmt.verticalAlignment() == QTextCharFormat.VerticalAlignment.AlignSubScript:
                    #baseline_percent = fmt.subScriptBaseline() # requires PyQt6
                    # By default Qt lowers subscript text by 1/6 of font height
                    offset_y = fmt.font().pixelSize()/6

                for glyph_run in fragment.glyphRuns():
                    raw_font = glyph_run.rawFont()

                    for glyph_index, position in zip(
                        glyph_run.glyphIndexes(),
                        glyph_run.positions()
                    ):
                        glyph_path = raw_font.pathForGlyph(glyph_index)

                        transform = QTransform()
                        transform.translate(
                            block_position.x() + position.x(),
                            block_position.y() + position.y() + offset_y
                        )

                        result.addPath(transform.map(glyph_path))
            it += 1

        block = block.next()

    return result



# --- Global Esc Key Handler -> Cancel Drag/Floating & Return to Select/Move ---
def _global_escape_to_select_move():
    try:
        from app_data import App
        canvas = getattr(App, "canvas", None)
        win = getattr(App, "window", None)
        tool = getattr(App, "tool", None)
        for obj in (tool, getattr(tool, "subtool", None), canvas, win):
            if obj is None:
                continue
            floater = getattr(obj, "floater", None)
            if floater is not None:
                for mname in ("cancel", "clear", "clear_preview", "remove_preview", "hide"):
                    fn = getattr(floater, mname, None)
                    if callable(fn):
                        try:
                            fn()
                        except Exception:
                            pass
                for a in getattr(getattr(floater, "mol", None) or getattr(floater, "molecule", None) or floater, "atoms", []):
                    for attr in ("item", "items", "label_item"):
                        it = getattr(a, attr, None)
                        if it is not None and canvas is not None:
                            try:
                                if isinstance(it, (list, tuple)):
                                    [canvas.removeItem(x) for x in it]
                                else:
                                    canvas.removeItem(it)
                            except Exception:
                                pass
                for b in getattr(getattr(floater, "mol", None) or getattr(floater, "molecule", None) or floater, "bonds", []):
                    for attr in ("item", "items"):
                        it = getattr(b, attr, None)
                        if it is not None and canvas is not None:
                            try:
                                if isinstance(it, (list, tuple)):
                                    [canvas.removeItem(x) for x in it]
                                else:
                                    canvas.removeItem(it)
                            except Exception:
                                pass
                try:
                    obj.floater = None
                except Exception:
                    pass
            if getattr(obj, "dragging", False):
                obj.dragging = False
        if win is not None:
            for attr in ("actionSelect", "actionMove", "select_tool_btn", "move_tool_btn"):
                act = getattr(win, attr, None)
                if act is not None and hasattr(act, "trigger"):
                    act.trigger()
                    return True
            for mname in ("set_select_tool", "activate_select_tool", "on_select_tool"):
                fn = getattr(win, mname, None)
                if callable(fn):
                    fn()
                    return True
        if canvas is not None and hasattr(canvas, "set_tool"):
            from tools import MoveTool
            canvas.set_tool(MoveTool())
            return True
    except Exception:
        pass
    return False
# --- End Global Esc Helper ---

