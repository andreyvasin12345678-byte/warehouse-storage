import json
from pathlib import Path


LEGACY_FILES = (
    "storage_data.json",
    "warehouse_data.json",
    "shelf_numbers.json",
    "entry.json",
    "max_cells.json",
)


def _read_json(path):
    if not path.is_file():
        return {}
    contents = path.read_bytes()
    try:
        try:
            contents = contents.decode("utf-8-sig")
        except UnicodeDecodeError:
            contents = contents.decode("cp1251")
        return json.loads(contents)
    except ValueError as error:
        raise ValueError(f"Не удалось прочитать файл {path.name}: {error}") from error


def import_legacy(database, directory):
    directory = Path(directory)
    paths = [directory / name for name in LEGACY_FILES]
    if not any(path.is_file() for path in paths):
        return False

    with database._connection(write=True) as connection:
        already_has_data = connection.execute("""
            SELECT EXISTS (SELECT 1 FROM settings WHERE name = 'legacy_imported')
                OR EXISTS (SELECT 1 FROM cells)
                OR EXISTS (SELECT 1 FROM warehouse)
                OR EXISTS (SELECT 1 FROM shelves)
                OR EXISTS (SELECT 1 FROM entrances)
        """).fetchone()[0]
        if already_has_data:
            return False

        try:
            _import_records(database, connection, *(_read_json(path) for path in paths))
        except (AttributeError, KeyError, TypeError) as error:
            raise ValueError("Структура старых файлов склада повреждена.") from error
        connection.execute("INSERT INTO settings (name, value) VALUES ('legacy_imported', 1)")
    return True


def _import_records(database, connection, cells, dimensions, shelves, entries, settings):
    for cell_id, cell in cells.items():
        # В старых файлах могла остаться ссылка на уже удалённую полку.
        connection.execute(
            "INSERT INTO cells (id, name, shelf_number, floor) VALUES (?, ?, ?, ?)",
            (cell_id, cell["имя"], cell.get("полка"), cell.get("ярус")),
        )
        connection.executemany(
            "INSERT INTO products (cell_id, id, name) VALUES (?, ?, ?)",
            ((cell_id, item_id, name) for item_id, name in cell["товары"].items()),
        )

    if dimensions:
        database._write_dimensions(
            connection, float(dimensions.get("length", 0)), float(dimensions.get("width", 0))
        )
    database._write_shelves(connection, shelves)
    if isinstance(entries, dict):
        entries = [entries] if entries else []
    database._write_entries(connection, entries)

    if "max_cells" in settings:
        connection.execute(
            "INSERT INTO settings (name, value) VALUES ('max_cells', ?)", (settings["max_cells"],)
        )
