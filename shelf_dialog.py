import re
import sqlite3
import tkinter as tk
from collections import Counter
from tkinter import messagebox, simpledialog


def shelf_sort_key(number):
    match = re.fullmatch(r"(\d+)([A-Za-z]*)", number)
    if not match:
        return (3, number)

    digits, suffix = match.groups()
    if not suffix:
        return (0, int(digits))
    if len(suffix) == 1:
        return (1, suffix.upper(), int(digits))
    return (2, number)


def open_data_menu(parent, db, save_map, refresh_inventory):
    for window in parent.winfo_children():
        if isinstance(window, DataMenu):
            window.deiconify()
            window.lift()
            window.focus_set()
            return window
    return DataMenu(parent, db, save_map, refresh_inventory)


class DataMenu(tk.Toplevel):
    def __init__(self, parent, db, save_map, refresh_inventory):
        super().__init__(parent)
        self.db = db
        self.refresh_inventory = refresh_inventory
        self.title("Меню данных")
        self.geometry("600x400")

        buttons = tk.Frame(self)
        buttons.pack(fill=tk.X, padx=5, pady=5)
        tk.Button(buttons, text="Сохранить карту", command=save_map).pack(side=tk.LEFT, padx=5)
        tk.Button(buttons, text="Управление полкой", command=self.manage_shelf).pack(side=tk.LEFT, padx=5)
        self.summary = tk.Text(self, wrap="none")
        self.summary.pack(expand=True, fill=tk.BOTH, padx=5, pady=5)
        self.refresh()

    def refresh(self):
        length, width = self.db.dimensions()
        shelves = self.db.shelves()
        cells = self.db.cells()
        occupied = Counter(cell["полка"] for cell in cells.values() if cell.get("полка"))
        empty = sorted(shelves.keys() - occupied.keys(), key=shelf_sort_key)
        unbound = [cell_id for cell_id, cell in cells.items() if not cell.get("полка")]

        lines = [
            f"📦 Размеры склада: {length:.2f} x {width:.2f} м",
            f"📚 Количество сохранённых полок: {len(shelves)}",
            "📂 Пустые полки:",
        ]
        if empty:
            for index in range(0, len(empty), 3):
                lines.append("  " + ", ".join(empty[index:index + 3]))
        else:
            lines.append("  Отсутствуют.")

        lines.append("📂 Занятые полки:")
        if occupied:
            for shelf in sorted(occupied, key=shelf_sort_key):
                lines.append(f"  Полка {shelf}. Количество ячеек: {occupied[shelf]}")
        else:
            lines.append("  Отсутствуют.")

        if not cells:
            lines.append("На складе нет ячеек.")
        elif unbound:
            lines.append(f"Непривязанные ячейки: {', '.join(unbound)}")
        else:
            lines.append("Все ячейки привязаны.")
        set_text(self.summary, lines)

        for window in self.winfo_children():
            if isinstance(window, ShelfDialog):
                window.refresh(cells, window.shelf_number in shelves)

    def manage_shelf(self):
        number = simpledialog.askstring("Управление полкой", "Введите номер полки:", parent=self)
        if not number or not number.strip():
            return
        number = number.strip()
        if number not in self.db.shelves():
            messagebox.showerror("Ошибка", f"Полка {number} не найдена.", parent=self)
            return

        for window in self.winfo_children():
            if isinstance(window, ShelfDialog) and window.shelf_number == number:
                window.deiconify()
                window.lift()
                window.focus_set()
                return
        ShelfDialog(self, self.db, number, self.refresh_inventory)


class ShelfDialog(tk.Toplevel):
    def __init__(self, parent, db, shelf_number, refresh_inventory):
        super().__init__(parent)
        self.db = db
        self.shelf_number = shelf_number
        self.refresh_inventory = refresh_inventory
        self.title(f"Управление полкой {shelf_number}")
        self.geometry("500x500")
        self.details = tk.Text(self, wrap="word")
        self.details.pack(expand=True, fill=tk.BOTH, padx=10, pady=10)

        buttons = tk.Frame(self)
        buttons.pack(pady=10)
        tk.Button(buttons, text="Добавить ячейки на полку", command=self.add_cells).pack(side=tk.LEFT, padx=5)
        tk.Button(buttons, text="Отвязать ячейку", command=self.unbind_one).pack(side=tk.LEFT, padx=5)
        tk.Button(buttons, text="Отвязать все ячейки", command=self.unbind_all).pack(side=tk.LEFT, padx=5)
        self.buttons = buttons
        self.refresh(self.db.cells())

    def refresh(self, cells, shelf_exists=True):
        state = tk.NORMAL if shelf_exists else tk.DISABLED
        for button in self.buttons.winfo_children():
            button.config(state=state)

        if not shelf_exists:
            set_text(self.details, [f"Полка {self.shelf_number} удалена."])
            return

        floors = {}
        for cell_id, cell in cells.items():
            if cell.get("полка") == self.shelf_number:
                floor = cell.get("ярус") or "не указан"
                floors.setdefault(floor, []).append((cell_id, cell))

        lines = [f"📦 Информация о полке {self.shelf_number}:"]
        if not floors:
            lines.append("Нет ячеек, привязанных к этой полке.")
        for floor, floor_cells in sorted(floors.items()):
            lines.append(f"Ярус {floor}:")
            for cell_id, cell in floor_cells:
                lines.append(f"   Ячейка {cell_id}: {cell['имя']}")
                lines.append("      Товары:")
                for item_id, item_name in cell["товары"].items():
                    lines.append(f"         {item_id}: {item_name}")
                lines.append("")
        set_text(self.details, lines)

    def add_cells(self):
        available = [cell_id for cell_id, cell in self.db.cells().items() if not cell.get("полка")]
        picker = CellPicker(self, f"Добавить ячейки на полку {self.shelf_number}", available)
        tk.Label(picker, text="Введите номер яруса:").pack(before=picker.prompt, pady=(8, 0))
        floor_entry = tk.Entry(picker)
        floor_entry.pack(before=picker.prompt, pady=(0, 5))
        selected = {}
        status = tk.StringVar(master=picker, value="Добавлено в список: 0")
        tk.Label(picker, textvariable=status).pack()

        def add(event=None):
            cell_id = picker.entry.get().strip()
            floor = floor_entry.get().strip()
            if not floor:
                messagebox.showwarning("Ошибка", "Не указан ярус.", parent=picker)
                return
            if cell_id not in available or cell_id in selected:
                messagebox.showwarning("Ошибка", f"Ячейка {cell_id} недоступна для привязки.", parent=picker)
                return

            selected[cell_id] = floor
            index = picker.cells.get(0, tk.END).index(cell_id)
            picker.cells.delete(index)
            picker.entry.delete(0, tk.END)
            status.set(f"Добавлено в список: {len(selected)}")

        def finish():
            if not selected:
                return
            try:
                self.db.bind_cells(self.shelf_number, selected.items())
            except ValueError as error:
                messagebox.showwarning("Ошибка", str(error), parent=picker)
                picker.destroy()
                self.refresh_inventory()
                return
            except sqlite3.Error as error:
                messagebox.showerror("Ошибка базы данных", str(error), parent=picker)
                return
            picker.destroy()
            self.refresh_inventory()

        picker.entry.bind("<Return>", add)
        tk.Button(picker, text="Добавить", command=add).pack(pady=4)
        tk.Button(picker, text="Завершить", command=finish).pack(pady=(0, 6))

    def unbind_one(self):
        attached = [
            cell_id for cell_id, cell in self.db.cells().items() if cell.get("полка") == self.shelf_number
        ]
        picker = CellPicker(self, f"Отвязать ячейку от полки {self.shelf_number}", attached)

        def unbind(event=None):
            cell_id = picker.entry.get().strip()
            try:
                removed = self.db.unbind_cell(self.shelf_number, cell_id)
            except sqlite3.Error as error:
                messagebox.showerror("Ошибка базы данных", str(error), parent=picker)
                return
            if not removed:
                messagebox.showwarning("Ошибка", f"Ячейка {cell_id} не привязана к полке.", parent=picker)
                return
            picker.destroy()
            self.refresh_inventory()

        picker.entry.bind("<Return>", unbind)
        tk.Button(picker, text="Отвязать", command=unbind).pack(pady=6)

    def unbind_all(self):
        if not messagebox.askyesno("Подтверждение", f"Отвязать все ячейки от полки {self.shelf_number}?", parent=self):
            return
        try:
            self.db.unbind_shelf(self.shelf_number)
        except sqlite3.Error as error:
            messagebox.showerror("Ошибка базы данных", str(error), parent=self)
            return
        self.refresh_inventory()
        messagebox.showinfo("Успех", f"Все ячейки отвязаны от полки {self.shelf_number}.", parent=self)


class CellPicker(tk.Toplevel):
    def __init__(self, parent, title, cell_ids):
        super().__init__(parent)
        self.title(title)
        self.geometry("400x400")
        self.prompt = tk.Label(self, text="Выберите ячейку или введите её номер:")
        self.prompt.pack(padx=10, pady=5)
        self.entry = tk.Entry(self)
        self.entry.pack(padx=10, pady=5)
        self.cells = tk.Listbox(self, height=10)
        self.cells.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)
        for cell_id in cell_ids:
            self.cells.insert(tk.END, cell_id)
        self.cells.bind("<<ListboxSelect>>", self.select_cell)
        self.entry.focus_set()

    def select_cell(self, event):
        selection = self.cells.curselection()
        if selection:
            self.entry.delete(0, tk.END)
            self.entry.insert(0, self.cells.get(selection[0]))


def set_text(widget, lines):
    widget.config(state=tk.NORMAL)
    widget.delete("1.0", tk.END)
    widget.insert(tk.END, "\n".join(lines))
    widget.config(state=tk.DISABLED)
