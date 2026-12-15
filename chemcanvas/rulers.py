# -*- coding: utf-8 -*-
# Page Rulers (mm / inch) for ChemCanvas
from PyQt6.QtCore import Qt, QRectF, pyqtSignal
from PyQt6.QtGui import QPainter, QColor, QPen, QFont
from PyQt6.QtWidgets import QWidget

from app_data import App, Settings


class RulerCornerWidget(QWidget):
    # Top-left corner square between horizontal and vertical rulers; click to toggle mm/in
    unitToggled = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("Click to switch ruler units (mm / in)")

    def mousePressEvent(self, ev):
        if ev.button() == Qt.MouseButton.LeftButton:
            self.unitToggled.emit()
        super().mousePressEvent(ev)

    def paintEvent(self, ev):
        painter = QPainter(self)
        bg = QColor(45, 45, 48) if App.dark_mode else QColor(240, 240, 240)
        fg = QColor(220, 220, 220) if App.dark_mode else QColor(50, 50, 50)
        border = QColor(85, 85, 90) if App.dark_mode else QColor(180, 180, 180)

        painter.fillRect(self.rect(), bg)
        painter.setPen(QPen(border, 1))
        painter.drawLine(self.width() - 1, 0, self.width() - 1, self.height())
        painter.drawLine(0, self.height() - 1, self.width(), self.height() - 1)

        painter.setPen(fg)
        font = QFont("Sans Serif", 7)
        font.setBold(True)
        painter.setFont(font)
        painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, Settings.ruler_unit)


class PageRuler(QWidget):
    # Horizontal or Vertical ruler synchronized with CanvasTab page coordinates & zoom
    def __init__(self, orientation, view):
        super().__init__(view)
        self.orientation = orientation
        self.view = view
        self.cursor_pos = None

    def setCursorPos(self, pos):
        self.cursor_pos = pos
        self.update()

    def paintEvent(self, ev):
        painter = QPainter(self)
        bg = QColor(45, 45, 48) if App.dark_mode else QColor(245, 245, 245)
        page_band = QColor(58, 58, 62) if App.dark_mode else QColor(255, 255, 255)
        fg = QColor(215, 215, 215) if App.dark_mode else QColor(45, 45, 45)
        border = QColor(85, 85, 90) if App.dark_mode else QColor(180, 180, 180)

        w, h = self.width(), self.height()
        painter.fillRect(self.rect(), bg)

        canvas = self.view.canvas
        scale = self.view.transform().m11()
        if scale <= 0:
            return

        px_per_unit = (Settings.render_dpi / 25.4) if Settings.ruler_unit == "mm" else float(Settings.render_dpi)
        px_per_unit_scaled = px_per_unit * scale

        if Settings.ruler_unit == "mm":
            if px_per_unit_scaled >= 12:
                major_u, sub_div = 5, 5
            elif px_per_unit_scaled >= 5:
                major_u, sub_div = 10, 5
            elif px_per_unit_scaled >= 2.5:
                major_u, sub_div = 20, 4
            else:
                major_u, sub_div = 50, 5
        else:
            if px_per_unit_scaled >= 140:
                major_u, sub_div = 1, 16
            elif px_per_unit_scaled >= 70:
                major_u, sub_div = 1, 8
            elif px_per_unit_scaled >= 35:
                major_u, sub_div = 1, 4
            else:
                major_u, sub_div = 2, 4

        step_u = major_u / sub_div
        step_scene = step_u * px_per_unit

        font = QFont("Sans Serif", 7)
        painter.setFont(font)

        if self.orientation == Qt.Orientation.Horizontal:
            page_w = canvas.page_size[0]
            x_left = self.view.mapFromScene(0, 0).x()
            x_right = self.view.mapFromScene(page_w, 0).x()
            painter.fillRect(QRectF(max(0, x_left), 0, min(w, x_right) - max(0, x_left), h - 1), page_band)

            painter.setPen(QPen(fg, 1))
            vis_start = max(0.0, self.view.mapToScene(0, 0).x())
            vis_end = min(float(page_w), self.view.mapToScene(w, 0).x())

            k_start = int(vis_start // step_scene)
            k_end = int(vis_end // step_scene) + 1
            for k in range(k_start, k_end + 1):
                sx = k * step_scene
                if sx > page_w + 0.5:
                    break
                vx = self.view.mapFromScene(sx, 0).x()
                if vx < 0 or vx > w:
                    continue
                is_major = (k % sub_div == 0)
                is_mid = (sub_div % 2 == 0) and (k % (sub_div // 2) == 0)
                tick_len = h - 3 if is_major else (h * 0.5 if is_mid else h * 0.3)
                painter.drawLine(int(round(vx)), int(round(h - tick_len)), int(round(vx)), h - 1)
                if is_major:
                    val = int(round((k // sub_div) * major_u))
                    painter.drawText(int(round(vx)) + 3, 10, str(val))

            painter.setPen(QPen(border, 1))
            painter.drawLine(0, h - 1, w, h - 1)

            if self.cursor_pos is not None and 0 <= self.cursor_pos <= w:
                painter.setPen(QPen(QColor(220, 50, 50), 1))
                painter.drawLine(int(self.cursor_pos), 0, int(self.cursor_pos), h - 1)

        else:
            page_h = canvas.page_size[1]
            ext_h = page_h + canvas.page_spacing

            for page_no in range(canvas.pages_count):
                py_top_scene = page_no * ext_h
                py_bot_scene = py_top_scene + page_h
                vy_top = self.view.mapFromScene(0, py_top_scene).y()
                vy_bot = self.view.mapFromScene(0, py_bot_scene).y()
                if vy_bot < 0 or vy_top > h:
                    continue

                painter.fillRect(QRectF(0, max(0, vy_top), w - 1, min(h, vy_bot) - max(0, vy_top)), page_band)
                painter.setPen(QPen(fg, 1))

                vis_start = max(0.0, self.view.mapToScene(0, 0).y() - py_top_scene)
                vis_end = min(float(page_h), self.view.mapToScene(0, h).y() - py_top_scene)
                k_start = int(vis_start // step_scene)
                k_end = int(vis_end // step_scene) + 1

                for k in range(k_start, k_end + 1):
                    rel_sy = k * step_scene
                    if rel_sy > page_h + 0.5:
                        break
                    vy = self.view.mapFromScene(0, py_top_scene + rel_sy).y()
                    if vy < 0 or vy > h:
                        continue
                    is_major = (k % sub_div == 0)
                    is_mid = (sub_div % 2 == 0) and (k % (sub_div // 2) == 0)
                    tick_len = w - 3 if is_major else (w * 0.45 if is_mid else w * 0.28)
                    painter.drawLine(int(round(w - tick_len)), int(round(vy)), w - 1, int(round(vy)))
                    if is_major:
                        val = int(round((k // sub_div) * major_u))
                        painter.save()
                        painter.translate(10, int(round(vy)) + 2)
                        painter.rotate(-90)
                        painter.drawText(-24, 0, 24, 10, Qt.AlignmentFlag.AlignRight, str(val))
                        painter.restore()

            painter.setPen(QPen(border, 1))
            painter.drawLine(w - 1, 0, w - 1, h)

            if self.cursor_pos is not None and 0 <= self.cursor_pos <= h:
                painter.setPen(QPen(QColor(220, 50, 50), 1))
                painter.drawLine(0, int(self.cursor_pos), w - 1, int(self.cursor_pos))
