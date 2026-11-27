import math
import tkinter as tk
from tkinter import messagebox, simpledialog

from shelf_dialog import open_data_menu


PIXELS_PER_METER = 33.831808000000024 * 1.5
UNSAVED_COLOR = "lightcoral"
SHELF_COLOR = "lightgreen"
ENTRY_COLOR = "orange"


def open_storage_map(root, db, refresh_inventory):
    window = getattr(root, "_warehouse_map", None)
    if window is None or not window.winfo_exists():
        window = WarehouseMap(root, db, refresh_inventory)
        root._warehouse_map = window
    else:
        window.deiconify()
        window.lift()
    return window


class WarehouseMap(tk.Toplevel):
    def __init__(self, parent, db, refresh_inventory):
        length, width = db.dimensions()
        saved_shelves = db.shelves()
        saved_entries = db.entries()

        super().__init__(parent)
        self.title("Карта склада")
        self.geometry("1000x650")
        try:
            self.state("zoomed")
        except tk.TclError:
            pass

        self.db = db
        self.refresh_inventory = refresh_inventory
        self.data_menu = None
        self.shelves = {}
        self.entry_ids = {}
        self.drag_start = None

        self.warehouse_length = tk.StringVar(self, value=str(length))
        self.warehouse_width = tk.StringVar(self, value=str(width))
        self.shelf_number = tk.StringVar(self)
        self.shelf_length = tk.StringVar(self)
        self.shelf_width = tk.StringVar(self)

        self.build_controls()
        self.build_canvas()
        if length > 0 and width > 0:
            self.draw_outline(length, width)
        for entry in saved_entries:
            x, y = entry["x"], entry["y"]
            self.draw_entry((x, y, x + entry["width"], y + entry["height"]), entry["id"])
        for number, ((length, width), (x, y)) in saved_shelves.items():
            self.draw_shelf(number, centered_rectangle(x, y, length, width), saved=True)

        self.protocol("WM_DELETE_WINDOW", self.on_close)

    def build_controls(self):
        footer = tk.Frame(self)
        footer.pack(side=tk.BOTTOM, fill=tk.X, padx=10, pady=8)

        forms = [
            (
                [("Длина склада (м):", self.warehouse_length), ("Ширина склада (м):", self.warehouse_width)],
                "Установить размеры склада",
                self.set_dimensions,
            ),
            (
                [
                    ("Номер полки:", self.shelf_number),
                    ("Длина полки (м):", self.shelf_length),
                    ("Ширина полки (м):", self.shelf_width),
                ],
                "Отобразить полку на складе",
                self.add_shelf,
            ),
        ]
        for label_fields, button_label, command in forms:
            frame = tk.Frame(footer)
            frame.pack(side=tk.LEFT, padx=8)
            for row, (label, variable) in enumerate(label_fields):
                tk.Label(frame, text=label).grid(row=row, column=0, sticky="e")
                tk.Entry(frame, textvariable=variable, width=13).grid(row=row, column=1, padx=5)
            tk.Button(frame, text=button_label, command=command).grid(
                row=len(label_fields), columnspan=2, pady=5
            )

        actions = tk.Frame(footer)
        actions.pack(side=tk.LEFT, padx=8)
        for index, (label, command) in enumerate([
            ("Меню данных", self.show_data_menu),
            ("Добавить вход на склад", self.add_entry),
            ("Сохранить входы", self.save_all_entries),
            ("Удалить входы", self.delete_entries),
            ("Сохранить карту", self.save_map),
            ("Очистить карту", self.clear_map),
            ("Удалить полку", self.delete_shelf),
            ("Помощь", self.show_help),
        ]):
            row, column = divmod(index, 3)
            tk.Button(actions, text=label, command=command).grid(
                row=row, column=column, padx=3, pady=3, sticky="ew"
            )

    def build_canvas(self):
        frame = tk.Frame(self)
        frame.pack(expand=True, fill=tk.BOTH)
        frame.rowconfigure(0, weight=1)
        frame.columnconfigure(0, weight=1)

        self.canvas = tk.Canvas(frame, bg="white", scrollregion=(0, 0, 2000, 2000))
        horizontal = tk.Scrollbar(frame, orient=tk.HORIZONTAL, command=self.canvas.xview)
        vertical = tk.Scrollbar(frame, orient=tk.VERTICAL, command=self.canvas.yview)
        self.canvas.configure(xscrollcommand=horizontal.set, yscrollcommand=vertical.set)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        horizontal.grid(row=1, column=0, sticky="ew")
        vertical.grid(row=0, column=1, sticky="ns")

    def draw_outline(self, length, width):
        right = 50 + length * PIXELS_PER_METER
        bottom = 50 + width * PIXELS_PER_METER
        self.canvas.delete("warehouse_bound")
        rectangle = self.canvas.create_rectangle(
            50, 50, right, bottom, outline="blue", fill="gray", width=2, tags="warehouse_bound"
        )
        self.canvas.tag_lower(rectangle)
        self.canvas.configure(scrollregion=(0, 0, max(2000, right + 50), max(2000, bottom + 50)))

    def read_size(self, length, width):
        try:
            result = (float(length.replace(",", ".")), float(width.replace(",", ".")))
        except ValueError:
            self.show_error("Введите размеры числами, например 2,5.")
            return None
        if not all(value > 0 and math.isfinite(value * PIXELS_PER_METER) for value in result):
            self.show_error("Размеры должны быть положительными числами.")
            return None
        return result

    def set_dimensions(self):
        if self.shelves:
            self.show_error("Нельзя изменить размеры склада, пока на карте есть полки.")
            return
        dimensions = self.read_size(self.warehouse_length.get(), self.warehouse_width.get())
        if dimensions is None:
            return
        self.db.set_dimensions(*dimensions)
        self.draw_outline(*dimensions)
        self.refresh_data_menu()

    def add_shelf(self):
        number = self.shelf_number.get().strip()
        if not number:
            self.show_error("Укажите номер полки.")
            return
        if number in self.shelves:
            self.show_error(f"Полка с номером {number} уже существует.")
            return
        bounds = self.canvas.coords("warehouse_bound")
        if not bounds:
            self.show_error("Сначала создайте контур склада.")
            return
        dimensions = self.read_size(self.shelf_length.get(), self.shelf_width.get())
        if dimensions is None:
            return

        length, width = (value * PIXELS_PER_METER for value in dimensions)
        left, top, right, bottom = bounds
        if length > right - left or width > bottom - top:
            self.show_error("Полка превышает размеры склада.")
            return

        coords = centered_rectangle((left + right) / 2, (top + bottom) / 2, length, width)
        if self.shelf_overlaps(coords):
            self.show_error("Полки пересекаются. Освободите центр склада, чтобы добавить новую полку.")
            return
        self.draw_shelf(number, coords)

    def draw_shelf(self, number, coords, saved=False):
        rectangle = self.canvas.create_rectangle(
            coords, outline="black", width=2, fill=SHELF_COLOR if saved else UNSAVED_COLOR, tags="shelf"
        )
        left, top, right, bottom = coords
        label = self.canvas.create_text(
            (left + right) / 2, (top + bottom) / 2, text=number, font=("Arial", 12, "bold"), state=tk.DISABLED
        )
        self.shelves[number] = (rectangle, label)
        self.bind_drag(rectangle, label)
        self.canvas.tag_bind(rectangle, "<Double-Button-1>", lambda event: self.save_shelf(number))

    def add_entry(self):
        bounds = self.canvas.coords("warehouse_bound")
        if not bounds:
            self.show_error("Сначала создайте контур склада.")
            return
        length = simpledialog.askstring("Размер входа", "Введите длину входа (м):", parent=self)
        if not length:
            return
        width = simpledialog.askstring("Размер входа", "Введите ширину входа (м):", parent=self)
        if not width:
            return
        dimensions = self.read_size(length, width)
        if dimensions is None:
            return
        left, top, right, bottom = bounds
        length, width = (value * PIXELS_PER_METER for value in dimensions)
        self.draw_entry(centered_rectangle((left + right) / 2, (top + bottom) / 2, length, width))

    def draw_entry(self, coords, entry_id=None):
        rectangle = self.canvas.create_rectangle(
            coords, fill=UNSAVED_COLOR if entry_id is None else ENTRY_COLOR, tags="entry"
        )
        self.entry_ids[rectangle] = entry_id
        self.bind_drag(rectangle)
        self.canvas.tag_bind(rectangle, "<Double-Button-1>", lambda event: self.save_entry(rectangle))

    def bind_drag(self, rectangle, label=None):
        self.canvas.tag_bind(rectangle, "<ButtonPress-1>", lambda event: self.start_drag(event, rectangle))
        self.canvas.tag_bind(rectangle, "<B1-Motion>", lambda event: self.move_item(event, rectangle, label))
        self.canvas.tag_bind(rectangle, "<ButtonRelease-1>", self.finish_drag)

    def start_drag(self, event, rectangle):
        left, top, _, _ = self.canvas.coords(rectangle)
        self.drag_start = (rectangle, self.canvas.canvasx(event.x) - left, self.canvas.canvasy(event.y) - top)

    def finish_drag(self, event):
        self.drag_start = None

    def move_item(self, event, rectangle, label):
        if self.drag_start is None or self.drag_start[0] != rectangle:
            return
        _, offset_x, offset_y = self.drag_start
        left, top, right, bottom = self.canvas.coords(rectangle)
        length = right - left
        width = bottom - top
        x = self.canvas.canvasx(event.x) - offset_x
        y = self.canvas.canvasy(event.y) - offset_y

        if label is not None:
            bounds = self.canvas.coords("warehouse_bound")
            if bounds:
                min_x, min_y, max_x, max_y = bounds
                x = max(min_x, min(x, max_x - length))
                y = max(min_y, min(y, max_y - width))
            if self.shelf_overlaps((x, y, x + length, y + width), exclude=rectangle):
                return

        dx, dy = x - left, y - top
        if dx or dy:
            self.canvas.move(rectangle, dx, dy)
            if label is not None:
                self.canvas.move(label, dx, dy)
            self.canvas.itemconfigure(rectangle, fill=UNSAVED_COLOR)

    def shelf_overlaps(self, coords, exclude=None):
        left, top, right, bottom = coords
        for rectangle, _ in self.shelves.values():
            if rectangle == exclude:
                continue
            other_left, other_top, other_right, other_bottom = self.canvas.coords(rectangle)
            if left < other_right and right > other_left and top < other_bottom and bottom > other_top:
                return True
        return False

    def shelf_geometry(self, rectangle):
        left, top, right, bottom = self.canvas.coords(rectangle)
        return [[right - left, bottom - top], [(left + right) / 2, (top + bottom) / 2]]

    def entry_geometry(self, rectangle):
        x, y, right, bottom = self.canvas.coords(rectangle)
        geometry = {"x": x, "y": y, "width": right - x, "height": bottom - y}
        if self.entry_ids[rectangle] is not None:
            geometry["id"] = self.entry_ids[rectangle]
        return geometry

    def save_shelf(self, number):
        rectangle, _ = self.shelves[number]
        self.db.save_shelves({number: self.shelf_geometry(rectangle)})
        self.canvas.itemconfigure(rectangle, fill=SHELF_COLOR)
        self.refresh_data_menu()

    def save_entry(self, rectangle):
        entry = self.entry_geometry(rectangle)
        try:
            entry_id = self.db.save_entry(entry, self.entry_ids[rectangle])
        except ValueError as error:
            self.show_error(str(error))
            return
        self.entry_ids[rectangle] = entry_id
        self.canvas.itemconfigure(rectangle, fill=ENTRY_COLOR)
        messagebox.showinfo("Сохранение", "Вход сохранён.", parent=self)

    def mark_entries_saved(self, ids):
        for rectangle, entry_id in zip(self.entry_ids, ids):
            self.entry_ids[rectangle] = entry_id
            self.canvas.itemconfigure(rectangle, fill=ENTRY_COLOR)

    def save_all_entries(self):
        entries = [self.entry_geometry(rectangle) for rectangle in self.entry_ids]
        try:
            ids = self.db.save_entries(entries)
        except ValueError as error:
            self.show_error(str(error))
            return
        self.mark_entries_saved(ids)

    def save_map(self, show_confirmation=True):
        shelves = {number: self.shelf_geometry(rectangle) for number, (rectangle, _) in self.shelves.items()}
        entries = [self.entry_geometry(rectangle) for rectangle in self.entry_ids]
        try:
            ids = self.db.save_map(shelves, entries)
        except ValueError as error:
            self.show_error(str(error))
            return False
        self.mark_entries_saved(ids)
        for rectangle, _ in self.shelves.values():
            self.canvas.itemconfigure(rectangle, fill=SHELF_COLOR)
        self.refresh_data_menu()
        if show_confirmation:
            messagebox.showinfo("Сохранение", "Карта сохранена.", parent=self)
        return True

    def delete_shelf(self):
        number = simpledialog.askstring("Удалить полку", "Введите номер полки:", parent=self)
        if number is None:
            return
        number = number.strip()
        if number not in self.shelves:
            self.show_error(f"Полка с номером {number} не найдена.")
            return
        self.db.delete_shelf(number)
        rectangle, label = self.shelves.pop(number)
        self.canvas.delete(rectangle, label)
        self.refresh_inventory()

    def delete_entries(self):
        self.db.save_entries([])
        self.canvas.delete("entry")
        self.entry_ids.clear()

    def clear_map(self):
        if not messagebox.askyesno("Подтверждение", "Очистить карту склада?", parent=self):
            return
        self.db.clear_map()
        self.shelves.clear()
        self.entry_ids.clear()
        self.drag_start = None
        self.canvas.delete("all")
        self.canvas.configure(scrollregion=(0, 0, 2000, 2000))
        self.warehouse_length.set("0")
        self.warehouse_width.set("0")
        self.shelf_number.set("")
        self.shelf_length.set("")
        self.shelf_width.set("")
        self.refresh_inventory()

    def show_data_menu(self):
        self.data_menu = open_data_menu(self, self.db, self.save_map, self.refresh_inventory)

    def refresh_data_menu(self):
        if self.data_menu is not None and self.data_menu.winfo_exists():
            self.data_menu.refresh()

    def on_close(self):
        rectangles = [rectangle for rectangle, _ in self.shelves.values()] + list(self.entry_ids)
        if any(self.canvas.itemcget(rectangle, "fill") == UNSAVED_COLOR for rectangle in rectangles):
            save = messagebox.askyesnocancel(
                "Карта склада", "Сохранить изменения на карте перед закрытием?", parent=self
            )
            if save is None:
                return
            if save and not self.save_map(show_confirmation=False):
                return
        self.destroy()

    def show_error(self, text):
        messagebox.showerror("Ошибка", text, parent=self)

    def show_help(self):
        messagebox.showinfo(
            "Карта склада",
            "Укажите длину и ширину склада, чтобы построить контур.\n\n"
            "Новые полки и входы появляются в центре склада. Перетащите их мышью. "
            "Несохранённые объекты выделены красным. Двойной щелчок сохраняет один объект, "
            "а кнопка «Сохранить карту» сохраняет все полки и входы.\n\n"
            "В меню данных можно посмотреть содержимое полок и привязать к ним ячейки.",
            parent=self,
        )


def centered_rectangle(x, y, length, width):
    return x - length / 2, y - width / 2, x + length / 2, y + width / 2
