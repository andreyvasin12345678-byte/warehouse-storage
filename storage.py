import argparse
import sqlite3
import tkinter as tk
from pathlib import Path
from tkinter import messagebox

from database import Database
from inventory import InventoryWindow
from migration import import_legacy


def main():
    project_dir = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description="Учёт товаров и карта склада")
    parser.add_argument("--import-from", type=Path, default=project_dir,
                        help="папка со старыми файлами склада")
    args = parser.parse_args()
    if not args.import_from.is_dir():
        parser.error(f"папка не найдена: {args.import_from}")

    root = tk.Tk()
    root.withdraw()
    try:
        db = Database(project_dir / "storage.sqlite3")
        import_legacy(db, args.import_from)
    except (OSError, ValueError, sqlite3.Error) as error:
        messagebox.showerror("Ошибка базы данных", str(error), parent=root)
        root.destroy()
        return

    default_exception_handler = root.report_callback_exception

    def report_callback_exception(error_type, error, traceback):
        if isinstance(error, (ValueError, sqlite3.Error)):
            messagebox.showerror("Ошибка базы данных", str(error), parent=root)
        else:
            default_exception_handler(error_type, error, traceback)

    root.report_callback_exception = report_callback_exception
    InventoryWindow(root, db)
    root.deiconify()
    root.mainloop()


if __name__ == "__main__":
    main()
