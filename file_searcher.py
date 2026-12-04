"""Desktopové vyhledávání souborů pro Windows a Linux."""

import fnmatch
import os
from pathlib import Path
from queue import Empty, Full, Queue
import stat
import subprocess
from threading import Event, Thread
from time import perf_counter
import tkinter as tk
from tkinter import filedialog, messagebox, ttk


def scan_files(folder, query, extension, stop, messages):
    """Projde složky a posílá výsledky do fronty pro grafické rozhraní."""
    started = perf_counter()
    query = query.casefold()
    extension = extension.casefold().removeprefix("*").removeprefix(".")
    use_pattern = any(char in query for char in "*?[")
    pending = [folder]
    skipped = 0
    root_error = ""

    try:
        # Zásobník složek umožňuje kontrolovat zastavení i uvnitř velké složky.
        while pending and not stop.is_set():
            current = pending.pop()
            try:
                with os.scandir(current) as entries:
                    for entry in entries:
                        if stop.is_set():
                            break
                        try:
                            if entry.is_dir(follow_symlinks=False):
                                # Windows junction může odkazovat zpět do rodiče.
                                if os.name == "nt":
                                    flags = entry.stat(follow_symlinks=False).st_file_attributes
                                    if flags & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                                        continue
                                pending.append(entry.path)
                                continue

                            name = entry.name.casefold()
                            suffix = Path(entry.name).suffix
                            if extension and suffix.casefold() != "." + extension:
                                continue
                            if use_pattern:
                                if not fnmatch.fnmatchcase(name, query):
                                    continue
                            elif query not in name:
                                continue
                            if not entry.is_file(follow_symlinks=False):
                                continue

                            size = entry.stat(follow_symlinks=False).st_size
                            result = ("file", (entry.name, size, suffix, entry.path))
                            # Plná fronta zpomalí čtení disku, ale dovolí zastavení.
                            while not stop.is_set():
                                try:
                                    messages.put(result, timeout=0.05)
                                    break
                                except Full:
                                    continue
                        except OSError:
                            # Soubor může zmizet nebo být nepřístupný během hledání.
                            skipped += 1
            except OSError as error:
                if current != folder:
                    skipped += 1
                elif isinstance(error, PermissionError):
                    root_error = "K vybrané složce nemáte přístup."
                elif isinstance(error, (FileNotFoundError, NotADirectoryError)):
                    root_error = "Vybraná složka neexistuje."
                else:
                    root_error = f"Při čtení složky nastala chyba. {error.strerror or error}"
    finally:
        messages.put(("done", (stop.is_set(), skipped, perf_counter() - started, root_error)))


def format_size(size):
    for unit in ("B", "KiB", "MiB", "GiB", "TiB", "PiB"):
        if size < 1024 or unit == "PiB":
            if unit == "B":
                return f"{size} B"
            return f"{size:.1f}".replace(".", ",") + f" {unit}"
        size /= 1024


def display_text(text):
    # Linux může vrátit názvy s bajty mimo UTF-8. Původní cestu si uchováme.
    return text.encode("utf-8", errors="replace").decode("utf-8")


class FileSearcher:
    def __init__(self, root):
        self.root = root
        self.folder = tk.StringVar()
        self.query = tk.StringVar()
        self.extension = tk.StringVar()
        self.status = tk.StringVar(value="Vyberte složku a spusťte hledání.")
        self.stop_event = Event()
        self.messages = Queue(maxsize=1000)
        self.paths = {}
        self.searching = False

        root.title("File Searcher")
        root.geometry("1000x600")
        root.minsize(560, 370)
        self.configure_style()
        self.build_interface()

    def configure_style(self):
        style = ttk.Style(self.root)
        style.theme_use("clam")
        style.configure(".", background="#171c26", foreground="#edf1f7")
        style.configure("Title.TLabel", font=("TkDefaultFont", 20, "bold"))
        style.configure("Status.TLabel", foreground="#b7c3d6")
        style.configure("TEntry", fieldbackground="#222a38", insertcolor="#edf1f7",
                        bordercolor="#394659", padding=6)
        style.map("TEntry", fieldbackground=[("readonly", "#222a38")])
        style.configure("TButton", background="#293548", padding=(12, 7))
        style.configure("Accent.TButton", background="#a2c6ff", foreground="#12213a")
        style.map("TButton", background=[("active", "#394a62")],
                  foreground=[("disabled", "#8390a3")])
        style.map("Accent.TButton", background=[
            ("disabled", "#293548"), ("active", "#bed7ff")
        ])
        style.configure("Treeview", background="#1c2330", fieldbackground="#1c2330",
                        bordercolor="#394659", rowheight=27)
        style.configure("Treeview.Heading", background="#293548",
                        font=("TkDefaultFont", 10, "bold"), padding=6)
        style.map("Treeview", background=[("selected", "#385784")],
                  foreground=[("selected", "#ffffff")])
        style.map("Treeview.Heading", background=[("active", "#394a62")])
        style.configure("TScrollbar", background="#394659", troughcolor="#1c2330")

    def build_interface(self):
        frame = ttk.Frame(self.root, padding=18)
        frame.pack(fill="both", expand=True)
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(4, weight=1)

        ttk.Label(frame, text="File Searcher", style="Title.TLabel").grid(row=0, sticky="w")
        folder_row = ttk.Frame(frame)
        folder_row.grid(row=1, sticky="ew", pady=(16, 10))
        folder_row.columnconfigure(1, weight=1)
        ttk.Label(folder_row, text="Složka").grid(row=0, column=0, padx=(0, 10))
        ttk.Entry(folder_row, textvariable=self.folder, state="readonly").grid(
            row=0, column=1, sticky="ew", padx=(0, 8)
        )
        self.folder_button = ttk.Button(folder_row, text="Vybrat složku", command=self.choose_folder)
        self.folder_button.grid(row=0, column=2)

        filters = ttk.Frame(frame)
        filters.grid(row=2, sticky="ew", pady=(0, 8))
        filters.columnconfigure(1, weight=1)
        ttk.Label(filters, text="Název / vzor").grid(row=0, column=0, sticky="w", padx=(0, 8))
        query_entry = ttk.Entry(filters, textvariable=self.query, width=12)
        query_entry.grid(row=0, column=1, sticky="ew", padx=(0, 12))
        ttk.Label(filters, text="Přípona").grid(row=0, column=2, padx=(0, 8))
        extension_entry = ttk.Entry(filters, textvariable=self.extension, width=8)
        extension_entry.grid(row=0, column=3, padx=(0, 12))
        self.search_button = ttk.Button(filters, text="Hledat", style="Accent.TButton",
                                        command=self.start_search)
        self.search_button.grid(row=0, column=4, padx=(0, 6))
        self.stop_button = ttk.Button(filters, text="Zastavit", command=self.stop_search,
                                      state="disabled")
        self.stop_button.grid(row=0, column=5)
        for entry in (query_entry, extension_entry):
            entry.bind("<Return>", lambda event: self.start_search())

        ttk.Label(frame, text="Např. faktura, *.pdf nebo přípona png",
                  style="Status.TLabel").grid(row=3, sticky="w", pady=(0, 10))

        table = ttk.Frame(frame)
        table.grid(row=4, sticky="nsew")
        table.rowconfigure(0, weight=1)
        table.columnconfigure(0, weight=1)
        columns = ("name", "size", "extension", "path")
        self.tree = ttk.Treeview(table, columns=columns, show="headings", selectmode="browse")
        for column, title, width, minimum, stretch, anchor in (
            ("name", "Název", 240, 110, True, "w"),
            ("size", "Velikost", 100, 80, False, "e"),
            ("extension", "Přípona", 86, 70, False, "w"),
            ("path", "Úplná cesta", 520, 200, True, "w"),
        ):
            self.tree.heading(column, text=title, anchor=anchor)
            self.tree.column(column, width=width, minwidth=minimum, stretch=stretch, anchor=anchor)
        vertical = ttk.Scrollbar(table, orient="vertical", command=self.tree.yview)
        horizontal = ttk.Scrollbar(table, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        vertical.grid(row=0, column=1, sticky="ns")
        horizontal.grid(row=1, column=0, sticky="ew")
        self.tree.bind("<Double-1>", self.open_clicked_file)
        ttk.Label(frame, textvariable=self.status, style="Status.TLabel").grid(
            row=5, sticky="w", pady=(10, 0)
        )
        self.root.protocol("WM_DELETE_WINDOW", self.close)

    def choose_folder(self):
        folder = filedialog.askdirectory(parent=self.root, title="Vyberte složku k prohledání")
        if folder:
            self.folder.set(os.path.abspath(folder))

    def start_search(self):
        if self.searching:
            return
        if not self.folder.get():
            messagebox.showwarning("Chybí složka", "Nejprve vyberte složku.", parent=self.root)
            return

        self.tree.delete(*self.tree.get_children())
        self.paths.clear()
        self.stop_event.clear()
        self.started = perf_counter()
        self.searching = True
        self.search_button.state(["disabled"])
        self.folder_button.state(["disabled"])
        self.stop_button.state(["!disabled"])
        self.status.set("Hledám…  |  Nalezeno 0  |  0,00 s")

        # Pracovní vlákno prochází disk. Tkinter smí měnit jen hlavní vlákno.
        Thread(target=scan_files, args=(
            self.folder.get(), self.query.get().strip(), self.extension.get().strip(),
            self.stop_event, self.messages,
        ), daemon=True).start()
        self.root.after(25, self.read_results)

    def read_results(self):
        # Omezená dávka nechává oknu čas na kliknutí, posun i změnu velikosti.
        for _ in range(250):
            try:
                kind, data = self.messages.get_nowait()
            except Empty:
                break
            if kind == "done":
                self.finish_search(*data)
                return
            name, size, suffix, path = data
            row = self.tree.insert("", "end", values=(
                display_text(name), format_size(size), display_text(suffix) or "—", display_text(path)
            ))
            self.paths[row] = path

        label = "Zastavuji…" if self.stop_event.is_set() else "Hledám…"
        self.show_status(label, perf_counter() - self.started)
        self.root.after(25, self.read_results)

    def show_status(self, label, elapsed, skipped=0):
        seconds = f"{elapsed:.2f}".replace(".", ",")
        text = f"{label}  |  Nalezeno {len(self.paths)}  |  {seconds} s"
        if skipped:
            text += f"  |  Přeskočeno {skipped}"
        self.status.set(text)

    def stop_search(self):
        self.stop_event.set()
        self.stop_button.state(["disabled"])

    def finish_search(self, stopped, skipped, elapsed, root_error):
        self.searching = False
        self.search_button.state(["!disabled"])
        self.folder_button.state(["!disabled"])
        self.stop_button.state(["disabled"])
        if root_error:
            self.show_status("Chyba při hledání", elapsed)
            messagebox.showerror("Složku nelze prohledat", root_error, parent=self.root)
        else:
            label = "Zastaveno" if stopped else "Hotovo"
            self.show_status(label, elapsed, skipped)

    def open_clicked_file(self, event):
        row = self.tree.identify_row(event.y)
        if self.tree.identify_region(event.x, event.y) not in ("cell", "tree") or not row:
            return

        path = self.paths[row]
        if not os.path.isfile(path):
            messagebox.showerror(
                "Soubor nelze otevřít",
                "Soubor byl přesunut, odstraněn nebo je nepřístupný.",
                parent=self.root,
            )
            return

        try:
            if os.name == "nt":
                os.startfile(path)
            else:
                opener = subprocess.Popen(
                    ["xdg-open", path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
                )
                self.root.after(100, self.check_opener, opener)
        except FileNotFoundError:
            message = "Soubor se nepodařilo otevřít."
            if os.name != "nt":
                message = "Chybí program xdg-open (balíček xdg-utils)."
            messagebox.showerror("Soubor nelze otevřít", message, parent=self.root)
        except OSError as error:
            messagebox.showerror("Soubor nelze otevřít", str(error), parent=self.root)

    def check_opener(self, opener):
        # Kontrola návratového kódu probíhá bez čekání v hlavním vlákně.
        exit_code = opener.poll()
        if exit_code is None:
            self.root.after(200, self.check_opener, opener)
        elif exit_code != 0:
            messagebox.showerror(
                "Soubor nelze otevřít",
                "Výchozí aplikaci se nepodařilo spustit.",
                parent=self.root,
            )

    def close(self):
        self.stop_event.set()
        self.root.destroy()


if __name__ == "__main__":
    root = tk.Tk()
    FileSearcher(root)
    root.mainloop()
