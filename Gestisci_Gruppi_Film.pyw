# Crea_Gruppi.py
import os, sys, json, tkinter as tk
from tkinter import ttk, messagebox

# --- utilità percorso/icone/centratura ---
def risorsa_locale(percorso_relativo):
    # Se è un EXE (PyInstaller), usa la cartella dell'eseguibile
    if getattr(sys, "frozen", False):
        base_path = os.path.dirname(sys.executable)
    else:
        # In esecuzione da .pyw: usa la cartella del file
        base_path = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base_path, percorso_relativo)

    


JSON_PATH = risorsa_locale("franchise_film.json")
ICO_PATH  = risorsa_locale("MasFlix.ico")

def center_on_screen(win, w=420, h=320):
    win.update_idletasks()
    sw = win.winfo_screenwidth()
    sh = win.winfo_screenheight()
    x = (sw - w) // 2
    y = (sh - h) // 2
    win.geometry(f"{w}x{h}+{x}+{y}")

# --- IO JSON ---
def load_map():
    try:
        with open(JSON_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, dict) else {}
    except FileNotFoundError:
        return {}
    except Exception as e:
        messagebox.showwarning("Attenzione", f"Errore lettura JSON:\n{e}")
        return {}

def save_map(d):
    try:
        with open(JSON_PATH, "w", encoding="utf-8") as f:
            json.dump(d, f, indent=2, ensure_ascii=False)
    except Exception as e:
        messagebox.showerror("Errore", f"Impossibile salvare il JSON:\n{e}")

# --- app ---
class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Crea Gruppi / Franchise")
        try:
            self.iconbitmap(ICO_PATH)
        except Exception:
            pass
        self.resizable(False, False)

        # stato
        self.data = load_map()

        # UI
        frm_top = ttk.Frame(self); frm_top.pack(fill="x", padx=12, pady=(10, 6))
        ttk.Label(frm_top, text="Cartella contenitore (segmento del path):").pack(anchor="w")
        self.var_folder = tk.StringVar()
        ent_folder = ttk.Entry(frm_top, textvariable=self.var_folder)
        ent_folder.pack(fill="x", pady=(2, 8))

        ttk.Label(frm_top, text="Nome gruppo da mostrare (default = uguale alla cartella):").pack(anchor="w")
        self.var_group = tk.StringVar()
        ent_group = ttk.Entry(frm_top, textvariable=self.var_group)
        ent_group.pack(fill="x", pady=(2, 6))

        # auto-precompila gruppo = cartella quando scrivi
        def sync_group(*_):
            if not self.var_group.get():
                self.var_group.set(self.var_folder.get())
        self.var_folder.trace_add("write", lambda *_: sync_group())

        btns = ttk.Frame(self); btns.pack(fill="x", padx=12, pady=(0, 6))
        ttk.Button(btns, text="Aggiungi / Aggiorna", command=self.add_or_update).pack(side="left")
        ttk.Button(btns, text="Rimuovi selezionato", command=self.remove_selected).pack(side="left", padx=6)
        ttk.Button(btns, text="Chiudi", command=self.destroy).pack(side="right")

        # lista esistente
        box = ttk.Frame(self); box.pack(fill="both", expand=True, padx=12, pady=(6, 12))
        cols = ("cartella", "gruppo")
        self.tree = ttk.Treeview(box, columns=cols, show="headings", height=7)
        self.tree.heading("cartella", text="Cartella")
        self.tree.heading("gruppo",  text="Gruppo")
        self.tree.column("cartella", width=170)
        self.tree.column("gruppo",  width=170)
        self.tree.pack(side="left", fill="both", expand=True)
        sb = ttk.Scrollbar(box, orient="vertical", command=self.tree.yview)
        sb.pack(side="right", fill="y")
        self.tree.configure(yscrollcommand=sb.set)

        self.tree.bind("<<TreeviewSelect>>", self.on_select)
        self.refresh_tree()

        center_on_screen(self, w=420, h=340)

    def refresh_tree(self):
        for i in self.tree.get_children():
            self.tree.delete(i)
        for folder, group in sorted(self.data.items(), key=lambda kv: kv[0].lower()):
            self.tree.insert("", "end", values=(folder, group))

    def on_select(self, _evt=None):
        item = self.tree.selection()
        if not item:
            return
        folder, group = self.tree.item(item[0], "values")
        self.var_folder.set(folder)
        self.var_group.set(group)

    def add_or_update(self):
        folder = self.var_folder.get().strip()
        group  = self.var_group.get().strip() or folder
        if not folder:
            messagebox.showinfo("Info", "Inserisci il nome della cartella contenitore.")
            return
        self.data[folder] = group
        save_map(self.data)
        self.refresh_tree()
        messagebox.showinfo("Salvato", f'Mappa aggiornata:\n"{folder}" → "{group}"')

    def remove_selected(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showinfo("Info", "Seleziona una riga da rimuovere.")
            return
        folder, group = self.tree.item(sel[0], "values")
        if messagebox.askyesno("Conferma", f'Rimuovere il mapping:\n"{folder}" → "{group}"?'):
            self.data.pop(folder, None)
            save_map(self.data)
            self.refresh_tree()

if __name__ == "__main__":
    App().mainloop()
