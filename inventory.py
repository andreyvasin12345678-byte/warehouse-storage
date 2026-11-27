import sqlite3
import tkinter as tk
from tkinter import messagebox, simpledialog

from warehouse_map import open_storage_map


class InventoryWindow:
    def __init__(self, root, db):
        self.root = root
        self.db = db
        self.map_window = None

        root.title("Склад")
        root.geometry("1000x650")
        try:
            root.state("zoomed")
        except tk.TclError:
            pass
        buttons = tk.Frame(root)
        buttons.pack(pady=10)
        columns = (
            (
                ("Очистить данные", self.clear),
                ("Удалить ячейку", self.delete_cell),
                ("Удалить товар", self.delete_product),
            ),
            (
                ("Информация", self.search),
                ("Добавить новую ячейку и товары", self.create_cell),
                ("Добавить товар в существующую ячейку", self.add_products),
            ),
        )
        for column, actions in enumerate(columns):
            for row, (label, command) in enumerate(actions):
                tk.Button(buttons, text=label, command=command, width=40).grid(
                    row=row, column=column, padx=5, pady=5
                )
        tk.Button(root, text="Карта склада", command=self.open_map, width=40).pack(pady=(0, 10))

        self.output = tk.Text(root, wrap="none", state=tk.DISABLED)
        self.output.pack(expand=True, fill=tk.BOTH)
        self.refresh()

    def open_map(self):
        self.map_window = open_storage_map(self.root, self.db, self.refresh)

    def refresh(self):
        lines = ["Данные склада:\n"]
        for cell_id, cell in self.db.cells().items():
            lines.append(f"\n📦 Ячейка {cell_id}: {cell['имя']}")
            if cell.get("полка"):
                lines.append(f"   🔹 Привязана к полке: {cell['полка']}")
            lines.append("   🛒 Товары:")
            for item_id, name in cell["товары"].items():
                lines.append(f"      🆔 {item_id}: {name}")

        self.output.config(state=tk.NORMAL)
        self.output.delete("1.0", tk.END)
        self.output.insert(tk.END, "\n".join(lines))
        self.output.config(state=tk.DISABLED)
        if self.map_window is not None and self.map_window.winfo_exists():
            self.map_window.refresh_data_menu()

    def apply_change(self, operation, *args):
        try:
            result = operation(*args)
        except (ValueError, sqlite3.Error) as error:
            messagebox.showerror("Ошибка", str(error), parent=self.root)
            return False
        self.refresh()
        return result is None or bool(result)

    def clear(self):
        if messagebox.askyesno("Подтверждение", "Очистить все ячейки и товары?", parent=self.root):
            if self.apply_change(self.db.clear_cells):
                messagebox.showinfo("Успех", "Все ячейки и товары удалены.", parent=self.root)

    def delete_cell(self):
        cell_id = simpledialog.askstring("Удаление ячейки", "Введите номер ячейки:", parent=self.root)
        if not cell_id:
            return
        if cell_id not in self.db.cells():
            messagebox.showerror("Ошибка", f"Ячейка {cell_id} не найдена.", parent=self.root)
            return
        if messagebox.askyesno("Подтверждение", f"Удалить ячейку {cell_id} с товарами?", parent=self.root):
            if self.apply_change(self.db.delete_cell, cell_id):
                messagebox.showinfo("Успех", f"Ячейка {cell_id} удалена.", parent=self.root)

    def delete_product(self):
        item_id = simpledialog.askstring("Удаление товара", "Введите ID товара:", parent=self.root)
        if not item_id:
            return
        cells = self.db.cells()
        matches = {cell_id: cell["товары"][item_id] for cell_id, cell in cells.items()
                   if item_id in cell["товары"]}
        if not matches:
            messagebox.showerror("Ошибка", f"Товар с ID {item_id} не найден.", parent=self.root)
            return
        cell_id = self.choose_cell(matches, cells)
        if cell_id and messagebox.askyesno(
            "Подтверждение", f"Удалить товар {item_id} из ячейки {cell_id}?", parent=self.root
        ):
            if self.apply_change(self.db.delete_product, cell_id, item_id):
                messagebox.showinfo("Успех", f"Товар {item_id} удалён.", parent=self.root)

    def ask_product_names(self):
        count = simpledialog.askinteger("Количество товаров", "Введите количество товаров:",
                                        minvalue=1, parent=self.root)
        if count is None:
            return None
        names = []
        for index in range(1, count + 1):
            name = simpledialog.askstring("Ввод товара", f"Введите название товара {index}:", parent=self.root)
            if name is None:
                return None
            if not name.strip():
                messagebox.showerror("Ошибка", "Введите название товара.", parent=self.root)
                return None
            names.append(name)
        return names

    def create_cell(self):
        number = simpledialog.askinteger("Добавление ячейки", "Введите номер ячейки:", parent=self.root)
        if number is None:
            return
        cell_id = str(number)
        if cell_id in self.db.cells():
            messagebox.showerror("Ошибка", f"Ячейка {cell_id} уже существует.", parent=self.root)
            return
        name = simpledialog.askstring("Имя ячейки", "Введите имя для ячейки:", parent=self.root)
        if name is None:
            return
        products = self.ask_product_names()
        if products and self.apply_change(self.db.create_cell, cell_id, name, products):
            messagebox.showinfo("Успех", f"Ячейка {cell_id} добавлена. Товаров: {len(products)}.", parent=self.root)

    def add_products(self):
        cell_id = simpledialog.askstring("Добавление товара", "Введите номер ячейки:", parent=self.root)
        if not cell_id:
            return
        if cell_id not in self.db.cells():
            messagebox.showerror("Ошибка", f"Ячейка {cell_id} не найдена.", parent=self.root)
            return
        products = self.ask_product_names()
        if products and self.apply_change(self.db.add_products, cell_id, products):
            messagebox.showinfo("Успех", f"Товары добавлены в ячейку {cell_id}.", parent=self.root)

    def choose_cell(self, matches, cells):
        if len(matches) == 1:
            return next(iter(matches))
        options = "\n".join(f"{cell_id} ({cells[cell_id]['имя']})" for cell_id in matches)
        selected = simpledialog.askstring("Несколько совпадений", f"Введите номер ячейки:\n{options}",
                                          parent=self.root)
        if selected in matches:
            return selected
        return None

    def show_cell(self, cell_id, cell):
        products = cell["товары"]
        lines = [f"Ячейка {cell_id}: {cell['имя']}", f"Количество товаров: {len(products)}"]
        lines.extend(f"ID товара: {item_id}, название: {name}" for item_id, name in products.items())
        if cell.get("полка"):
            lines.append(f"Полка: {cell['полка']}")
        if cell.get("ярус"):
            lines.append(f"Ярус: {cell['ярус']}")
        messagebox.showinfo("Информация о ячейке", "\n".join(lines), parent=self.root)

    def search(self):
        query = simpledialog.askstring("Информация", "Введите номер или имя ячейки, ID или название товара:",
                                       parent=self.root)
        if not query:
            return
        cells = self.db.cells()
        if query in cells:
            self.show_cell(query, cells[query])
            return

        query_name = query.casefold()
        matching_cells = [cell_id for cell_id, cell in cells.items() if cell["имя"].casefold() == query_name]
        if matching_cells:
            cell_id = self.choose_cell(matching_cells, cells)
            if cell_id:
                self.show_cell(cell_id, cells[cell_id])
            return

        by_name = {}
        by_id = {}
        for cell_id, cell in cells.items():
            for item_id, name in cell["товары"].items():
                if name.casefold() == query_name:
                    by_name.setdefault(cell_id, []).append((item_id, name))
                if item_id == query:
                    by_id[cell_id] = [(item_id, name)]
        matches = by_name or by_id
        if matches:
            cell_id = self.choose_cell(matches, cells)
            if cell_id:
                lines = [f"Ячейка: {cell_id}"]
                lines.extend(f"ID товара: {item_id}, название: {name}" for item_id, name in matches[cell_id])
                messagebox.showinfo("Информация о товаре", "\n".join(lines), parent=self.root)
            return

        messagebox.showerror("Ошибка", f"Ячейка или товар «{query}» не найдены.", parent=self.root)
