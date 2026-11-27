import sqlite3
from contextlib import closing, contextmanager


SCHEMA = """
BEGIN;

CREATE TABLE IF NOT EXISTS shelves (
    number TEXT PRIMARY KEY NOT NULL,
    length REAL NOT NULL,
    width REAL NOT NULL,
    center_x REAL NOT NULL,
    center_y REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS cells (
    id TEXT PRIMARY KEY NOT NULL,
    name TEXT NOT NULL,
    shelf_number TEXT,
    floor TEXT
);

CREATE TABLE IF NOT EXISTS products (
    cell_id TEXT NOT NULL REFERENCES cells(id) ON DELETE CASCADE,
    id TEXT NOT NULL,
    name TEXT NOT NULL,
    PRIMARY KEY (cell_id, id)
);

CREATE TABLE IF NOT EXISTS warehouse (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    length REAL NOT NULL,
    width REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS entrances (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    x REAL NOT NULL,
    y REAL NOT NULL,
    width REAL NOT NULL,
    height REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS settings (
    name TEXT PRIMARY KEY NOT NULL,
    value INTEGER NOT NULL
);

COMMIT;
"""


class Database:
    def __init__(self, path):
        self.path = path
        with self._connection() as connection:
            connection.executescript(SCHEMA)

    @contextmanager
    def _connection(self, write=False):
        with closing(sqlite3.connect(self.path)) as connection, connection:
            connection.execute("PRAGMA foreign_keys = ON")
            if write:
                connection.execute("BEGIN IMMEDIATE")
            yield connection

    def cells(self):
        with self._connection() as connection:
            rows = connection.execute("""
                SELECT cells.id, cells.name, cells.shelf_number, cells.floor,
                       products.id, products.name
                FROM cells
                LEFT JOIN products ON products.cell_id = cells.id
                ORDER BY cells.rowid, products.rowid
            """)
            cells = {}
            for cell_id, name, shelf_number, floor, product_id, product_name in rows:
                cell = cells.setdefault(cell_id, {"имя": name, "товары": {}})
                if shelf_number is not None:
                    cell["полка"] = shelf_number
                if floor is not None:
                    cell["ярус"] = floor
                if product_id is not None:
                    cell["товары"][product_id] = product_name
        return cells

    def create_cell(self, cell_id, name, product_names):
        with self._connection(write=True) as connection:
            connection.execute("INSERT INTO cells (id, name) VALUES (?, ?)", (cell_id, name))
            self._insert_products(connection, cell_id, product_names)

    def add_products(self, cell_id, product_names):
        with self._connection(write=True) as connection:
            if connection.execute("SELECT 1 FROM cells WHERE id = ?", (cell_id,)).fetchone() is None:
                raise ValueError(f"Ячейка {cell_id} не найдена.")
            self._insert_products(connection, cell_id, product_names)

    @staticmethod
    def _insert_products(connection, cell_id, product_names):
        used_ids = {row[0] for row in connection.execute("SELECT DISTINCT id FROM products")}
        next_id = 100001
        for name in product_names:
            while str(next_id) in used_ids:
                next_id += 1
            connection.execute(
                "INSERT INTO products (cell_id, id, name) VALUES (?, ?, ?)",
                (cell_id, str(next_id), name),
            )
            next_id += 1

    def delete_cell(self, cell_id):
        with self._connection(write=True) as connection:
            return connection.execute("DELETE FROM cells WHERE id = ?", (cell_id,)).rowcount

    def delete_product(self, cell_id, item_id):
        with self._connection(write=True) as connection:
            return connection.execute(
                "DELETE FROM products WHERE cell_id = ? AND id = ?", (cell_id, item_id)
            ).rowcount

    def clear_cells(self):
        with self._connection(write=True) as connection:
            connection.execute("DELETE FROM cells")

    def bind_cells(self, shelf_number, assignments):
        with self._connection(write=True) as connection:
            if connection.execute("SELECT 1 FROM shelves WHERE number = ?", (shelf_number,)).fetchone() is None:
                raise ValueError(f"Полка {shelf_number} не найдена.")
            for cell_id, floor in assignments:
                updated = connection.execute(
                    "UPDATE cells SET shelf_number = ?, floor = ? WHERE id = ? AND shelf_number IS NULL",
                    (shelf_number, floor, cell_id),
                ).rowcount
                if not updated:
                    raise ValueError(f"Ячейка {cell_id} уже привязана или не существует.")

    def unbind_cell(self, shelf_number, cell_id):
        with self._connection(write=True) as connection:
            return connection.execute(
                "UPDATE cells SET shelf_number = NULL, floor = NULL WHERE shelf_number = ? AND id = ?",
                (shelf_number, cell_id),
            ).rowcount

    def unbind_shelf(self, shelf_number):
        with self._connection(write=True) as connection:
            return self._unbind_shelf(connection, shelf_number)

    @staticmethod
    def _unbind_shelf(connection, shelf_number):
        return connection.execute(
            "UPDATE cells SET shelf_number = NULL, floor = NULL WHERE shelf_number = ?", (shelf_number,)
        ).rowcount

    def dimensions(self):
        with self._connection() as connection:
            return connection.execute("SELECT length, width FROM warehouse WHERE id = 1").fetchone() or (0, 0)

    def set_dimensions(self, length, width):
        with self._connection(write=True) as connection:
            self._write_dimensions(connection, length, width)

    @staticmethod
    def _write_dimensions(connection, length, width):
        connection.execute("""
            INSERT INTO warehouse (id, length, width) VALUES (1, ?, ?)
            ON CONFLICT(id) DO UPDATE SET length = excluded.length, width = excluded.width
        """, (length, width))

    def shelves(self):
        with self._connection() as connection:
            return {
                number: [[length, width], [center_x, center_y]]
                for number, length, width, center_x, center_y in connection.execute(
                    "SELECT number, length, width, center_x, center_y FROM shelves ORDER BY rowid"
                )
            }

    def save_shelves(self, shelves):
        with self._connection(write=True) as connection:
            self._write_shelves(connection, shelves)

    @staticmethod
    def _write_shelves(connection, shelves):
        connection.executemany("""
            INSERT INTO shelves (number, length, width, center_x, center_y) VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(number) DO UPDATE SET length = excluded.length, width = excluded.width,
                center_x = excluded.center_x, center_y = excluded.center_y
        """, (
            (number, length, width, center_x, center_y)
            for number, ((length, width), (center_x, center_y)) in shelves.items()
        ))

    def delete_shelf(self, number):
        with self._connection(write=True) as connection:
            self._unbind_shelf(connection, number)
            return connection.execute("DELETE FROM shelves WHERE number = ?", (number,)).rowcount

    def entries(self):
        with self._connection() as connection:
            connection.row_factory = sqlite3.Row
            return [dict(row) for row in connection.execute(
                "SELECT id, x, y, width, height FROM entrances ORDER BY id"
            )]

    def save_entry(self, entry, entry_id=None):
        with self._connection(write=True) as connection:
            return self._write_entry(connection, entry, entry_id)

    @staticmethod
    def _write_entry(connection, entry, entry_id):
        coordinates = (entry["x"], entry["y"], entry["width"], entry["height"])
        if entry_id is None:
            return connection.execute(
                "INSERT INTO entrances (x, y, width, height) VALUES (?, ?, ?, ?)", coordinates
            ).lastrowid
        updated = connection.execute(
            "UPDATE entrances SET x = ?, y = ?, width = ?, height = ? WHERE id = ?",
            (*coordinates, entry_id),
        ).rowcount
        if not updated:
            raise ValueError("Вход уже удалён.")
        return entry_id

    def save_entries(self, entries):
        with self._connection(write=True) as connection:
            return self._write_entries(connection, entries)

    def _write_entries(self, connection, entries):
        existing_ids = {row[0] for row in connection.execute("SELECT id FROM entrances")}
        entry_ids = [self._write_entry(connection, entry, entry.get("id")) for entry in entries]
        connection.executemany(
            "DELETE FROM entrances WHERE id = ?", ((entry_id,) for entry_id in existing_ids.difference(entry_ids))
        )
        return entry_ids

    def save_map(self, shelves, entries):
        with self._connection(write=True) as connection:
            self._write_shelves(connection, shelves)
            return self._write_entries(connection, entries)

    def clear_map(self):
        with self._connection(write=True) as connection:
            connection.execute("UPDATE cells SET shelf_number = NULL, floor = NULL")
            connection.execute("DELETE FROM shelves")
            connection.execute("DELETE FROM warehouse")
            connection.execute("DELETE FROM entrances")
