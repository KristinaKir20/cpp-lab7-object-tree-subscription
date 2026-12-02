import sys
import uuid
import math

from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QAction, QToolBar,
    QColorDialog, QMessageBox, QFileDialog, QTreeWidget, QTreeWidgetItem,
    QSplitter
)
from PyQt5.QtGui import (
    QPainter, QPen, QBrush, QColor, QPolygonF, QKeySequence
)
from PyQt5.QtCore import Qt, QPointF, QRectF, pyqtSignal


# ======================================================================
# 1. ФАБРИКА (Factory Method)
# ======================================================================
class ShapeFactory:
    @staticmethod
    def create(type_name):
        if type_name == "Rectangle": return Rectangle(0, 0, 1, 1, Qt.gray)
        if type_name == "Square": return Square(0, 0, 1, 1, Qt.gray)
        if type_name == "Ellipse": return Ellipse(0, 0, 1, 1, Qt.gray)
        if type_name == "Circle": return Circle(0, 0, 1, 1, Qt.gray)
        if type_name == "Triangle": return Triangle(0, 0, 1, 1, Qt.gray)
        if type_name == "Line": return Line(0, 0, 1, 1, Qt.gray)
        if type_name == "Group": return Group()
        if type_name == "Arrow": return Arrow()
        raise ValueError(f"Неизвестный тип объекта: {type_name}")


# ======================================================================
# 2. СВОЙ КОНТЕЙНЕР + Сохранение/Загрузка (Observer)
# ======================================================================
class ShapeContainer:
    def __init__(self):
        self._capacity = 4
        self._buffer = [None] * self._capacity
        self._size = 0
        self.observers = []

    def add_observer(self, obs):
        self.observers.append(obs)

    def notify(self):
        for obs in self.observers:
            obs.update_tree()

    def _grow(self):
        new_cap = self._capacity * 2
        new_buf = [None] * new_cap
        for i in range(self._size):
            new_buf[i] = self._buffer[i]
        self._buffer = new_buf
        self._capacity = new_cap

    def append(self, item):
        if self._size >= self._capacity:
            self._grow()
        self._buffer[self._size] = item
        self._size += 1
        self.notify()

    def remove(self, item):
        for i in range(self._size):
            if self._buffer[i] is item:
                self.remove_at(i)
                return
        raise ValueError("Объект не найден")

    def remove_at(self, index):
        if index < 0 or index >= self._size:
            raise IndexError
        for i in range(index, self._size - 1):
            self._buffer[i] = self._buffer[i + 1]
        self._buffer[self._size - 1] = None
        self._size -= 1
        self.notify()

    def __getitem__(self, index):
        if index < 0: index += self._size
        if index < 0 or index >= self._size: raise IndexError
        return self._buffer[index]

    def __len__(self): return self._size

    def __iter__(self):
        for i in range(self._size): yield self._buffer[i]

    def save(self, filename):
        with open(filename, 'w', encoding='utf-8') as f:
            f.write(f"{len(self)}\n")
            for item in self:
                item.save(f)

    def load(self, filename):
        self._size = 0
        all_objects = {}
        with open(filename, 'r', encoding='utf-8') as f:
            count = int(f.readline().strip())
            for _ in range(count):
                type_name = f.readline().strip()
                obj = ShapeFactory.create(type_name)
                obj.load(f)
                self.append(obj)
                all_objects[obj.uid] = obj
                if isinstance(obj, Group):
                    self._collect_all(obj, all_objects)

            # Восстановление связей для стрелок (второй проход)
            for obj in all_objects.values():
                if isinstance(obj, Arrow):
                    start_id = getattr(obj, '_start_id', None)
                    end_id = getattr(obj, '_end_id', None)
                    if start_id in all_objects and end_id in all_objects:
                        obj.start = all_objects[start_id]
                        obj.end = all_objects[end_id]
                        obj.start.dependents.append(obj.end)
        self.notify()

    def _collect_all(self, group, d):
        for c in group.children:
            d[c.uid] = c
            if isinstance(c, Group): self._collect_all(c, d)


# ======================================================================
# 3. ИЕРАРХИЯ ФИГУР
# ======================================================================
class Shape:
    def __init__(self, x, y, w, h, color):
        self.uid = str(uuid.uuid4())
        self._x = float(x)
        self._y = float(y)
        self._w = max(1.0, float(w))
        self._h = max(1.0, float(h))
        self._color = QColor(color)
        self.selected = False
        self.dependents = [] # Список объектов, которые тянутся за текущим

    @property
    def x(self): return self._x
    @x.setter
    def x(self, v): 
        dx = v - self._x
        self.move_by(dx, 0)

    @property
    def y(self): return self._y
    @y.setter
    def y(self, v): 
        dy = v - self._y
        self.move_by(0, dy)

    @property
    def w(self): return self._w
    @w.setter
    def w(self, v): self._w = max(1.0, float(v))

    @property
    def h(self): return self._h
    @h.setter
    def h(self, v): self._h = max(1.0, float(v))

    @property
    def color(self): return self._color
    @color.setter
    def color(self, c): self._color = QColor(c)

    def bounding_rect(self): return QRectF(self._x, self._y, self._w, self._h)
    def contains(self, point): return self.bounding_rect().contains(point)

    def move_by(self, dx, dy, visited=None):
        if visited is None: visited = set()
        if self.uid in visited: return
        visited.add(self.uid)

        self._x += dx
        self._y += dy
        for dep in self.dependents:
            dep.move_by(dx, dy, visited)

    def resize_by(self, dw, dh):
        self._w = max(1.0, self._w + dw)
        self._h = max(1.0, self._h + dh)

    def is_within(self, bounds):
        r = self.bounding_rect()
        return (r.left() >= bounds.left() and r.top() >= bounds.top() and
                r.right() <= bounds.right() and r.bottom() <= bounds.bottom())

    def try_move(self, dx, dy, bounds):
        visited = set()
        snapshot = []
        def collect(obj):
            if obj.uid in visited: return
            visited.add(obj.uid)
            snapshot.append((obj, obj._x, obj._y))
            if isinstance(obj, Group):
                for c in obj.children: collect(c)
            for d in obj.dependents: collect(d)
        
        collect(self)
        visited.clear()
        self.move_by(dx, dy, visited)

        valid = True
        for obj, _, _ in snapshot:
            if not obj.is_within(bounds):
                valid = False
                break

        if not valid:
            for obj, ox, oy in snapshot:
                obj._x, obj._y = ox, oy
            return False
        return True

    def try_resize(self, dw, dh, bounds):
        ow, oh = self._w, self._h
        self.resize_by(dw, dh)
        if not self.is_within(bounds):
            self._w, self._h = ow, oh
            return False
        return True

    def draw(self, painter):
        painter.setBrush(QBrush(self._color))
        painter.setPen(QPen(Qt.black, 1))
        self._draw_shape(painter)

    def _draw_shape(self, painter): raise NotImplementedError

    def save(self, file):
        file.write(f"{self.__class__.__name__}\n")
        file.write(f"{self.uid}\n")
        file.write(f"{self.x} {self.y} {self.w} {self.h} {self.color.name()}\n")

    def load(self, file):
        self.uid = file.readline().strip()
        data = file.readline().split()
        self._x = float(data[0])
        self._y = float(data[1])
        self._w = float(data[2])
        self._h = float(data[3])
        self._color = QColor(data[4])

    @classmethod
    def display_name(cls): return "Фигура"


class Rectangle(Shape):
    def _draw_shape(self, painter): painter.drawRect(self.bounding_rect())
    @classmethod
    def display_name(cls): return "Прямоугольник"


class Square(Rectangle):
    def __init__(self, x, y, w, h, color): super().__init__(x, y, max(w, h), max(w, h), color)
    def resize_by(self, dw, dh): super().resize_by(max(dw, dh, key=abs), max(dw, dh, key=abs))
    @classmethod
    def display_name(cls): return "Квадрат"


class Ellipse(Shape):
    def _draw_shape(self, painter): painter.drawEllipse(self.bounding_rect())
    @classmethod
    def display_name(cls): return "Эллипс"


class Circle(Ellipse):
    def __init__(self, x, y, w, h, color): super().__init__(x, y, max(w, h), max(w, h), color)
    def resize_by(self, dw, dh): super().resize_by(max(dw, dh, key=abs), max(dw, dh, key=abs))
    @classmethod
    def display_name(cls): return "Круг"


class Triangle(Shape):
    def _draw_shape(self, painter):
        r = self.bounding_rect()
        pts = QPolygonF([QPointF(r.left(), r.bottom()), QPointF(r.right(), r.bottom()), QPointF(r.center().x(), r.top())])
        painter.drawPolygon(pts)
    @classmethod
    def display_name(cls): return "Треугольник"


class Line(Shape):
    def _draw_shape(self, painter):
        r = self.bounding_rect()
        painter.drawLine(r.topLeft(), r.bottomRight())
    @classmethod
    def display_name(cls): return "Отрезок"


# ======================================================================
# 4. КОМПОЗИТ (Группа) и СТРЕЛКА
# ======================================================================
class Group(Shape):
    def __init__(self):
        super().__init__(0, 0, 1, 1, Qt.transparent)
        self.children = ShapeContainer()

    @property
    def color(self): return self._color
    @color.setter
    def color(self, c):
        self._color = QColor(c)
        for child in self.children: child.color = c

    def recalc_bounds(self):
        if len(self.children) == 0:
            self._x, self._y, self._w, self._h = 0, 0, 1, 1
            return
        min_x = min(c.x for c in self.children)
        min_y = min(c.y for c in self.children)
        max_x = max(c.x + c.w for c in self.children)
        max_y = max(c.y + c.h for c in self.children)
        self._x, self._y = min_x, min_y
        self._w, self._h = max_x - min_x, max_y - min_y

    def move_by(self, dx, dy, visited=None):
        if visited is None: visited = set()
        if self.uid in visited: return
        visited.add(self.uid)

        for c in self.children:
            c.move_by(dx, dy, visited)
        self.recalc_bounds()
        for dep in self.dependents:
            dep.move_by(dx, dy, visited)

    def resize_by(self, dw, dh):
        if self.w == 0 or self.h == 0: return
        new_w, new_h = max(1, self.w + dw), max(1, self.h + dh)
        sx, sy = new_w / self.w, new_h / self.h
        for c in self.children:
            c.x = self.x + (c.x - self.x) * sx
            c.y = self.y + (c.y - self.y) * sy
            c.resize_by(c.w * sx - c.w, c.h * sy - c.h)
        self.recalc_bounds()

    def is_within(self, bounds):
        return all(c.is_within(bounds) for c in self.children)

    def draw(self, painter):
        for c in self.children: c.draw(painter)
        painter.setPen(QPen(Qt.gray, 1, Qt.DashLine))
        painter.setBrush(Qt.NoBrush)
        painter.drawRect(self.bounding_rect())

    def save(self, file):
        file.write("Group\n")
        file.write(f"{self.uid}\n")
        file.write(f"{len(self.children)}\n")
        for c in self.children: c.save(file)

    def load(self, file):
        self.uid = file.readline().strip()
        count = int(file.readline().strip())
        for _ in range(count):
            obj = ShapeFactory.create(file.readline().strip())
            obj.load(file)
            self.children.append(obj)
        self.recalc_bounds()

    @classmethod
    def display_name(cls): return "Группа"


class Arrow(Shape):
    def __init__(self, start=None, end=None):
        super().__init__(0, 0, 1, 1, Qt.red)
        self.start = start
        self.end = end
        if self.start and self.end:
            if self.end not in self.start.dependents:
                self.start.dependents.append(self.end)

    def draw(self, painter):
        if not self.start or not self.end: return
        p1 = self.start.bounding_rect().center()
        p2 = self.end.bounding_rect().center()
        
        # Подсветка выделенной стрелки
        color = Qt.blue if self.selected else Qt.red
        painter.setPen(QPen(color, 2 if self.selected else 1))
        painter.drawLine(p1, p2)
        
        ang = math.atan2(p2.y() - p1.y(), p2.x() - p1.x())
        a_size = 10
        p3 = QPointF(p2.x() - a_size * math.cos(ang - math.pi / 6), p2.y() - a_size * math.sin(ang - math.pi / 6))
        p4 = QPointF(p2.x() - a_size * math.cos(ang + math.pi / 6), p2.y() - a_size * math.sin(ang + math.pi / 6))
        
        painter.setBrush(QBrush(color))
        painter.drawPolygon(QPolygonF([p2, p3, p4]))

    def contains(self, point):
        """Математическая проверка: кликнули ли мы на линию стрелки?"""
        if not self.start or not self.end: return False
        p1 = self.start.bounding_rect().center()
        p2 = self.end.bounding_rect().center()
        
        rect = QRectF(p1, p2).normalized().adjusted(-5, -5, 5, 5)
        if not rect.contains(point): return False
        
        x1, y1 = p1.x(), p1.y()
        x2, y2 = p2.x(), p2.y()
        x0, y0 = point.x(), point.y()
        
        numerator = abs((y2 - y1) * x0 - (x2 - x1) * y0 + x2 * y1 - y2 * x1)
        denominator = math.hypot(y2 - y1, x2 - x1)
        
        if denominator == 0: return False
        return (numerator / denominator) <= 5

    def save(self, file):
        file.write("Arrow\n")
        file.write(f"{self.uid}\n")
        file.write(f"{self.start.uid}\n{self.end.uid}\n")

    def load(self, file):
        self.uid = file.readline().strip()
        self._start_id = file.readline().strip()
        self._end_id = file.readline().strip()

    @classmethod
    def display_name(cls): return "Стрелка"


# ======================================================================
# 5. РАБОЧАЯ ОБЛАСТЬ
# ======================================================================
class EditorWidget(QWidget):
    selectionChanged = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.shapes = ShapeContainer()
        self.setFocusPolicy(Qt.StrongFocus)
        self.setMouseTracking(True)
        self.setMinimumSize(400, 300)
        self._drag_start = None
        self._drag_snapshot = []
        self.selection_order = [] # <--- Храним порядок кликов для стрелок
        self.MOVE_STEP = 1
        self.FAST_STEP = 10
        self.MARGIN = 10

    def bounds(self):
        return QRectF(self.MARGIN, self.MARGIN, self.width() - 2 * self.MARGIN, self.height() - 2 * self.MARGIN)

    def _is_overlapping(self, shape):
        for other in self.shapes:
            if other.bounding_rect().intersects(shape.bounding_rect()): return True
        return False

    def add_shape(self, shape_class):
        b = self.bounds()
        s = shape_class(0, 0, 80.0, 60.0, Qt.gray)
        w, h = s.w, s.h
        gap = 20
        cols = max(1, int((b.width() - gap) // (w + gap)))
        
        placed = False
        for idx in range(len(self.shapes) + 50):
            col = idx % cols
            row = idx // cols
            s.x = b.left() + gap + col * (w + gap)
            s.y = b.top() + gap + row * (h + gap)
            if s.is_within(b) and not self._is_overlapping(s):
                placed = True
                break
        if not placed:
            s.x = b.center().x() - w / 2
            s.y = b.center().y() - h / 2
        if not s.is_within(b):
            s.x, s.y = b.left() + gap, b.top() + gap
            
        self.shapes.append(s)
        self.update()

    def create_arrow(self):
        # Берем объекты из истории выделения, чтобы сохранить порядок кликов
        selected = [s for s in self.selection_order if s.selected and not isinstance(s, Arrow)]
        
        if len(selected) != 2:
            selected = [s for s in self.shapes if s.selected and not isinstance(s, Arrow)]

        if len(selected) != 2:
            QMessageBox.information(self, "Стрелка", "Выделите ровно 2 объекта (или группы).")
            return
            
        self.shapes.append(Arrow(selected[0], selected[1]))
        self.update()
        self.selectionChanged.emit()

    def group_selected(self):
        selected = [s for s in self.shapes if s.selected and not isinstance(s, Arrow)]
        if len(selected) < 2:
            QMessageBox.information(self, "Группировка", "Выделите минимум 2 объекта.")
            return
        g = Group()
        for s in selected:
            g.children.append(s)
            self.shapes.remove(s)
        g.recalc_bounds()
        self.shapes.append(g)
        
        # Перепривязка стрелок, если они шли от/к выделенным объектам
        for obj in self.shapes:
            if isinstance(obj, Arrow):
                if obj.start in selected:
                    obj.start.dependents.remove(obj.end)
                    obj.start = g
                    obj.start.dependents.append(obj.end)
                if obj.end in selected:
                    obj.end = g
        self.update()

    def ungroup_selected(self):
        new_shapes = []
        removed_groups = []
        for s in list(self.shapes):
            if s.selected and isinstance(s, Group):
                for child in s.children: 
                    new_shapes.append(child)
                self.shapes.remove(s)
                removed_groups.append(s)
                
        if not new_shapes:
            QMessageBox.information(self, "Разгруппировка", "Выделите хотя бы одну группу.")
            return
            
        for s in new_shapes:
            s.selected = True
            self.shapes.append(s)
            
        # Удаляем стрелки, которые были привязаны к уничтоженным группам
        for obj in list(self.shapes):
            if isinstance(obj, Arrow):
                if obj.start in removed_groups or obj.end in removed_groups:
                    self.shapes.remove(obj)
                    
        self.update()

    def delete_selected(self):
        to_del = [s for s in self.shapes if s.selected]
        for s in to_del:
            if isinstance(s, Arrow):
                if s.start and s.end and s.end in s.start.dependents:
                    s.start.dependents.remove(s.end)
            self.shapes.remove(s)
            
        for s in list(self.shapes):
            if isinstance(s, Arrow):
                if s.start not in self.shapes or s.end not in self.shapes:
                    if s.start and s.end and s.end in s.start.dependents:
                        s.start.dependents.remove(s.end)
                    self.shapes.remove(s)
        self.update()

    def select_all(self):
        for s in self.shapes: s.selected = True
        self.selection_order = list(self.shapes)
        self.update()
        self.selectionChanged.emit()

    def deselect_all(self):
        for s in self.shapes: s.selected = False
        self.selection_order.clear()
        self.update()
        self.selectionChanged.emit()

    def set_selected_color(self, color):
        for s in self.shapes:
            if s.selected and not isinstance(s, Arrow): 
                s.color = color
        self.update()

    def _move_selected(self, dx, dy):
        b = self.bounds()
        for s in self.shapes:
            if s.selected: s.try_move(dx, dy, b)
        self.update()

    def _resize_selected(self, dw, dh):
        b = self.bounds()
        for s in self.shapes:
            if s.selected and not isinstance(s, Arrow): 
                s.try_resize(dw, dh, b)
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), Qt.white)

        p.setPen(QPen(QColor(210, 210, 210), 1, Qt.DashLine))
        p.setBrush(Qt.NoBrush)
        p.drawRect(self.bounds())

        for s in self.shapes:
            s.draw(p)
            if s.selected and not isinstance(s, Arrow):
                p.setPen(QPen(Qt.blue, 1, Qt.DashLine))
                p.setBrush(Qt.NoBrush) # Обязательный сброс кисти, иначе фигуры закрасятся!
                p.drawRect(s.bounding_rect().adjusted(-3, -3, 3, 3))

    def mousePressEvent(self, event):
        if event.button() != Qt.LeftButton: return
        pos = QPointF(event.pos())
        
        hit = None
        # Ищем сверху вниз (стрелки и фигуры)
        for i in range(len(self.shapes) - 1, -1, -1):
            if self.shapes[i].contains(pos):
                hit = self.shapes[i]
                break

        additive = bool(event.modifiers() & (Qt.ControlModifier | Qt.ShiftModifier))
        if hit is None:
            if not additive: self.deselect_all()
        else:
            if not additive: self.deselect_all()
            
            hit.selected = not hit.selected
            
            if hit.selected:
                if hit not in self.selection_order:
                    self.selection_order.append(hit)
            else:
                if hit in self.selection_order:
                    self.selection_order.remove(hit)

        self.update()
        self.selectionChanged.emit()

        if hit is not None and hit.selected:
            self._drag_start = pos
            self._drag_snapshot = []
            visited = set()
            def collect(obj):
                if obj.uid in visited: return
                visited.add(obj.uid)
                self._drag_snapshot.append((obj, obj._x, obj._y))
                if isinstance(obj, Group):
                    for c in obj.children: collect(c)
                for d in obj.dependents: collect(d)
            
            for s in self.shapes:
                if s.selected: collect(s)

    def mouseMoveEvent(self, event):
        if self._drag_start is None: return
        delta = QPointF(event.pos()) - self._drag_start
        dx, dy = self._clamp_drag(delta.x(), delta.y())
        
        for obj, ox, oy in self._drag_snapshot:
            obj._x = ox
            obj._y = oy
            
        visited = set()
        for obj, ox, oy in self._drag_snapshot:
            obj.move_by(dx, dy, visited)
            
        self.update()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._drag_start = None
            self._drag_snapshot = []

    def _clamp_drag(self, dx, dy):
        b = self.bounds()
        for obj, ox, oy in self._drag_snapshot:
            if ox + dx < b.left(): dx = b.left() - ox
            if ox + dx + obj.w > b.right(): dx = b.right() - ox - obj.w
            if oy + dy < b.top(): dy = b.top() - oy
            if oy + dy + obj.h > b.bottom(): dy = b.bottom() - oy - obj.h
        return dx, dy

    def keyPressEvent(self, event):
        key = event.key()
        mods = event.modifiers()

        if key in (Qt.Key_Delete, Qt.Key_Backspace): self.delete_selected()
        elif key == Qt.Key_A and (mods & Qt.ControlModifier): self.select_all()
        elif key == Qt.Key_Escape: self.deselect_all()
        elif key == Qt.Key_G and (mods & Qt.ControlModifier):
            if mods & Qt.ShiftModifier: self.ungroup_selected()
            else: self.group_selected()
        else:
            step = self.FAST_STEP if (mods & Qt.ShiftModifier) else self.MOVE_STEP
            dx = -step if key == Qt.Key_Left else step if key == Qt.Key_Right else 0
            dy = -step if key == Qt.Key_Up else step if key == Qt.Key_Down else 0
            if dx or dy:
                if mods & Qt.ControlModifier: self._resize_selected(dx, dy)
                else: self._move_selected(dx, dy)


# ======================================================================
# 6. ДЕРЕВО ОБЪЕКТОВ (Observer)
# ======================================================================
class ObjectTree(QTreeWidget):
    def __init__(self, editor):
        super().__init__()
        self.editor = editor
        self.setHeaderLabel("Объекты")
        self.itemSelectionChanged.connect(self.on_tree_select)

    def update_tree(self):
        self.blockSignals(True)
        self.clear()
        self.processNode(self.invisibleRootItem(), self.editor.shapes)
        self.blockSignals(False)
        self.expandAll()

    def processNode(self, parent_item, container):
        for obj in container:
            # Красивое отображение стрелок
            if isinstance(obj, Arrow):
                start_name = obj.start.display_name() if obj.start else "?"
                end_name = obj.end.display_name() if obj.end else "?"
                name = f"▶ Стрелка: {start_name} → {end_name}"
            else:
                name = obj.display_name()

            item = QTreeWidgetItem([name])
            item.setData(0, Qt.UserRole, obj)
            if obj.selected: 
                item.setSelected(True)
            parent_item.addChild(item)
            
            if isinstance(obj, Group):
                self.processNode(item, obj.children)

    def on_tree_select(self):
        self.blockSignals(True)
        selected_items = self.selectedItems()
        for s in self.editor.shapes: 
            s.selected = False
        self.editor.selection_order.clear()
        
        for item in selected_items:
            obj = item.data(0, Qt.UserRole)
            if obj: 
                obj.selected = True
                self.editor.selection_order.append(obj)
                
        self.editor.update()
        self.blockSignals(False)


# ======================================================================
# 7. ГЛАВНОЕ ОКНО
# ======================================================================
class MainWindow(QMainWindow):
    SHAPE_CLASSES = [Rectangle, Square, Ellipse, Circle, Triangle, Line]

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Визуальный редактор — ЛР7")
        self.resize(1200, 700)

        self.editor = EditorWidget(self)
        self.tree = ObjectTree(self.editor)
        
        self.editor.shapes.add_observer(self.tree)
        self.editor.selectionChanged.connect(self.tree.update_tree)

        splitter = QSplitter(Qt.Horizontal)
        splitter.addWidget(self.editor)
        splitter.addWidget(self.tree)
        splitter.setSizes([800, 400])
        self.setCentralWidget(splitter)

        self.editor.setFocus()
        self._actions = {}
        self._build_actions()
        self._build_menu()
        self._build_toolbar()
        self._build_statusbar()
        self.tree.update_tree()

    def _build_actions(self):
        for cls in self.SHAPE_CLASSES:
            a = QAction(f"Добавить {cls.display_name().lower()}", self)
            a.triggered.connect(lambda checked=False, c=cls: self.editor.add_shape(c))
            self._actions[f"add_{cls.__name__}"] = a

        a = QAction("Добавить стрелку", self)
        a.triggered.connect(self.editor.create_arrow)
        self._actions["add_arrow"] = a

        a = QAction("Цвет выделенных…", self)
        a.triggered.connect(self._on_change_color)
        self._actions["color"] = a

        a = QAction("Удалить выделенные", self)
        a.setShortcut(QKeySequence(Qt.Key_Delete))
        a.triggered.connect(self.editor.delete_selected)
        self._actions["delete"] = a

        a = QAction("Выделить всё", self)
        a.setShortcut(QKeySequence.SelectAll)
        a.triggered.connect(self.editor.select_all)
        self._actions["select_all"] = a

        a = QAction("Снять выделение", self)
        a.triggered.connect(self.editor.deselect_all)
        self._actions["deselect"] = a

        a = QAction("Группировать", self)
        a.setShortcut(QKeySequence("Ctrl+G"))
        a.triggered.connect(self.editor.group_selected)
        self._actions["group"] = a

        a = QAction("Разгруппировать", self)
        a.setShortcut(QKeySequence("Ctrl+Shift+G"))
        a.triggered.connect(self.editor.ungroup_selected)
        self._actions["ungroup"] = a

        a = QAction("Сохранить в файл…", self)
        a.setShortcut(QKeySequence.Save)
        a.triggered.connect(self._on_save)
        self._actions["save"] = a

        a = QAction("Загрузить из файла…", self)
        a.setShortcut(QKeySequence.Open)
        a.triggered.connect(self._on_load)
        self._actions["load"] = a

        a = QAction("Выход", self)
        a.setShortcut(QKeySequence.Quit)
        a.triggered.connect(self.close)
        self._actions["quit"] = a

    def _build_menu(self):
        mb = self.menuBar()
        
        file_menu = mb.addMenu("Файл")
        file_menu.addAction(self._actions["save"])
        file_menu.addAction(self._actions["load"])
        file_menu.addSeparator()
        file_menu.addAction(self._actions["quit"])

        create_menu = mb.addMenu("Создать")
        for cls in self.SHAPE_CLASSES:
            create_menu.addAction(self._actions[f"add_{cls.__name__}"])
        create_menu.addSeparator()
        create_menu.addAction(self._actions["add_arrow"])

        edit_menu = mb.addMenu("Правка")
        edit_menu.addAction(self._actions["select_all"])
        edit_menu.addAction(self._actions["deselect"])
        edit_menu.addSeparator()
        edit_menu.addAction(self._actions["group"])
        edit_menu.addAction(self._actions["ungroup"])
        edit_menu.addSeparator()
        edit_menu.addAction(self._actions["color"])
        edit_menu.addSeparator()
        edit_menu.addAction(self._actions["delete"])

    def _build_toolbar(self):
        tb = QToolBar("Инструменты", self)
        tb.setMovable(False)
        self.addToolBar(tb)
        for cls in self.SHAPE_CLASSES:
            tb.addAction(self._actions[f"add_{cls.__name__}"])
        tb.addSeparator()
        tb.addAction(self._actions["add_arrow"])
        tb.addSeparator()
        tb.addAction(self._actions["color"])
        tb.addAction(self._actions["group"])
        tb.addAction(self._actions["ungroup"])
        tb.addSeparator()
        tb.addAction(self._actions["delete"])

    def _build_statusbar(self):
        self.statusBar().showMessage(
            "Стрелки — перемещение | Ctrl+стрелки — размер | "
            "Shift — ускоренно | Ctrl+G — группа | Delete — удалить"
        )

    def _on_change_color(self):
        selected = [s for s in self.editor.shapes if s.selected and not isinstance(s, Arrow)]
        if not selected:
            QMessageBox.information(self, "Цвет", "Сначала выделите объекты.")
            return
        c = QColorDialog.getColor(selected[0].color, self, "Выбор цвета")
        if c.isValid():
            self.editor.set_selected_color(c)

    def _on_save(self):
        filename, _ = QFileDialog.getSaveFileName(self, "Сохранить проект", "", "Текстовые файлы (*.txt)")
        if filename:
            self.editor.shapes.save(filename)
            self.statusBar().showMessage(f"Сохранено в {filename}", 3000)

    def _on_load(self):
        filename, _ = QFileDialog.getOpenFileName(self, "Загрузить проект", "", "Текстовые файлы (*.txt)")
        if filename:
            self.editor.deselect_all()
            self.editor.shapes = ShapeContainer()
            self.editor.shapes.add_observer(self.tree)
            self.editor.shapes.load(filename)
            self.editor.update()
            self.statusBar().showMessage(f"Загружено из {filename}", 3000)


def main():
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    w = MainWindow()
    w.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
