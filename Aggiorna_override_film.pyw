# -*- coding: utf-8 -*-
"""
Aggiorna_override_film_GESTIONE_v4.pyw
--------------------------------------
Novità rispetto alla v3:
  - Pulsante **Chiudi** nella finestra PRINCIPALE che, se ci sono state modifiche in questa sessione,
    COMPILE automaticamente Cataloga_Film.py (PyInstaller) e riavvia il catalogo.
  - La finestra "Gestisci override" NON compila più in chiusura: si limita a segnare che ci sono state modifiche.
  - Icone e centratura come prima.
"""
import os
import sys
import ast
import json
import shutil
import importlib
import subprocess
import tkinter as tk
from tkinter import messagebox, ttk

# ================== BASE PATH ==================
def get_base_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))

BASE_DIR = get_base_dir()

# ================== CONFIG =====================
CATALOGA_FILM_PY  = os.path.join(BASE_DIR, "Cataloga_Film.py")
CATALOGA_FILM_EXE = os.path.join(BASE_DIR, "Cataloga_Film.exe")
ICON_FILE         = os.path.join(BASE_DIR, "MasFlix.ico")
ICON_PNG          = os.path.join(BASE_DIR, "MasFlix.png")
FORCED_PY313_SITE = r"C:\Users\MaSsI\AppData\Local\Programs\Python\Python313\Lib\site-packages"

# ================== UI UTILS ===================
def apply_window_icon(win):
    try:
        if os.path.exists(ICON_FILE):
            win.iconbitmap(ICON_FILE)
    except Exception:
        pass
    try:
        if os.path.exists(ICON_PNG):
            _png = tk.PhotoImage(file=ICON_PNG)
            win.iconphoto(True, _png)
            if not hasattr(win, "_ico_png_refs"):
                win._ico_png_refs = []
            win._ico_png_refs.append(_png)
    except Exception:
        pass

def center_on_parent(win, parent=None):
    win.update_idletasks()
    if parent is not None and parent.winfo_exists():
        px, py = parent.winfo_rootx(), parent.winfo_rooty()
        pw, ph = parent.winfo_width(), parent.winfo_height()
        w, h   = win.winfo_width(), win.winfo_height()
        x = px + (pw - w)//2
        y = py + (ph - h)//2
    else:
        sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()
        w, h   = win.winfo_width(), win.winfo_height()
        x = (sw - w)//2
        y = (sh - h)//2
    win.geometry(f"+{max(0, x)}+{max(0, y)}")

# ====== PARSING / SALVATAGGIO override_ids ======
def _find_override_block(code: str):
    anchor = code.find("override_ids")
    if anchor == -1:
        raise Exception("Dizionario override_ids non trovato!")
    eq = code.find("=", anchor)
    if eq == -1:
        raise Exception("Assegnazione override_ids non riconosciuta.")
    i = code.find("{", eq)
    if i == -1:
        raise Exception("Non trovo '{' dopo override_ids =")
    depth = 0
    in_str = False
    str_ch = ""
    j = i
    while j < len(code):
        ch = code[j]
        if in_str:
            if ch == "\\" and j + 1 < len(code):
                j += 2; continue
            if ch == str_ch:
                in_str = False
            j += 1; continue
        if ch in ("'", '"'):
            in_str = True; str_ch = ch; j += 1; continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return i, j + 1
        j += 1
    raise Exception("Graffe non bilanciate in override_ids.")

def carica_override(path_py):
    with open(path_py, "r", encoding="utf-8") as f:
        code = f.read()
    start, end = _find_override_block(code)
    dict_str = code[start:end]
    override = ast.literal_eval(dict_str)
    return code, override, start, end

def _atomic_write(path, data, create_backup=True):
    folder = os.path.dirname(path)
    base   = os.path.basename(path)
    tmp    = os.path.join(folder, f".__tmp__{base}")
    if create_backup and os.path.exists(path):
        ts  = __import__("datetime").datetime.now().strftime("%Y%m%d_%H%M%S")
        bak = os.path.join(folder, f"{base}.bak_{ts}")
        try:
            shutil.copy2(path, bak)
        except Exception:
            pass
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(data)
    os.replace(tmp, path)

def salva_override(path_py, codice, override, start, end):
    items = []
    for k, v in override.items():
        k_str = json.dumps(k, ensure_ascii=False)
        if isinstance(v, (int, float)):
            v_str = str(v)
        else:
            v_str = json.dumps(v, ensure_ascii=False)
        items.append(f"    {k_str}: {v_str},")
    nuovo_dict = "{\n" + "\n".join(items) + "\n}"
    nuovo_codice = codice[:start] + nuovo_dict + codice[end:]
    _atomic_write(path_py, nuovo_codice, create_backup=True)

def aggiorna_override(nomefile, id_tmdb, status_label, modified_flag):
    raw = (id_tmdb or "").strip()
    if not raw:
        status_label.config(text="❌ ID TMDb non valido!", fg="red")
        return False
    if raw.lower().startswith("tv:") and raw[3:].isdigit():
        value = raw
    elif raw.isdigit():
        value = int(raw)
    else:
        status_label.config(text="❌ ID non valido (usa numero o 'tv:ID')", fg="red")
        return False
    try:
        codice, override, start, end = carica_override(CATALOGA_FILM_PY)
        if nomefile in override and override[nomefile] == value:
            status_label.config(text=f"ℹ️ Esiste già: '{nomefile}' = {value}", fg="blue")
            return False
        override[nomefile] = value
        salva_override(CATALOGA_FILM_PY, codice, override, start, end)
        status_label.config(text=f"✅ Salvato '{nomefile}' = {value}", fg="green")
        modified_flag["fatte"] = True
        return True
    except PermissionError:
        status_label.config(text="❌ Permesso negato (esegui come amministratore?)", fg="red")
        return False
    except Exception as e:
        status_label.config(text=f"❌ Errore: {e}", fg="red")
        return False

# ============ PYINSTALLER BUILD HELPERS ============
def _pkg_path_or_forced(top_pkg: str, subdir: str):
    try:
        m = importlib.import_module(top_pkg)
        base = os.path.dirname(m.__file__)
        return os.path.join(base, subdir)
    except Exception:
        if FORCED_PY313_SITE and os.path.isdir(FORCED_PY313_SITE):
            return os.path.join(FORCED_PY313_SITE, top_pkg, subdir)
        raise

def build_pyinstaller_args():
    try:
        babelfish_data = _pkg_path_or_forced("babelfish", "data")
        guessit_config = _pkg_path_or_forced("guessit", "config")
        guessit_data   = _pkg_path_or_forced("guessit", "data")
    except Exception:
        babelfish_data = os.path.join(FORCED_PY313_SITE, "babelfish", "data")
        guessit_config = os.path.join(FORCED_PY313_SITE, "guessit", "config")
        guessit_data   = os.path.join(FORCED_PY313_SITE, "guessit", "data")

    add_data_args = [
        "--add-data", f"{babelfish_data};babelfish\\data",
        "--add-data", f"{guessit_config};guessit\\config",
        "--add-data", f"{guessit_data};guessit\\data",
    ]

    hidden_imports = [
        "babelfish.converters.alpha2",
        "babelfish.converters.alpha3b",
        "babelfish.converters.alpha3t",
        "babelfish.converters.countryname",
        "babelfish.converters.name",
        "babelfish.converters.opensubtitles",
        "babelfish.converters.scope",
        "babelfish.converters.type",
    ]
    hidden_args = [f"--hidden-import={h}" for h in hidden_imports]

    args = [
        "--onefile",
        "--console",
        "--name", "Cataloga_Film",
        "--distpath", BASE_DIR,
        "--workpath", os.path.join(BASE_DIR, "__build__"),
        "--specpath", BASE_DIR,
        *add_data_args,
        *hidden_args,
        f"--icon={ICON_FILE}" if os.path.exists(ICON_FILE) else "",
        CATALOGA_FILM_PY,
    ]
    return [a for a in args if a]

def run_pyinstaller(cmd_args):
    try:
        res = subprocess.run(["pyinstaller", *cmd_args], cwd=BASE_DIR, check=True)
        return res.returncode == 0
    except Exception:
        try:
            res = subprocess.run([sys.executable, "-m", "PyInstaller", *cmd_args], cwd=BASE_DIR, check=True)
            return res.returncode == 0
        except Exception as e:
            messagebox.showerror("Errore PyInstaller", f"Compilazione fallita.\n\nDettagli: {e}")
            return False

def compila_e_avvia(status_label):
    if not os.path.exists(CATALOGA_FILM_PY):
        messagebox.showerror("Errore", f"File sorgente non trovato:\n{CATALOGA_FILM_PY}")
        return
    if not os.path.exists(ICON_FILE):
        messagebox.showwarning("Attenzione", f"Icona non trovata:\n{ICON_FILE}\nProcedo senza icona.")

    status_label.config(text="🔧 Compilazione in corso... attendi", fg="blue")
    status_label.update_idletasks()

    args = build_pyinstaller_args()
    ok = run_pyinstaller(args)

    if not ok:
        status_label.config(text="❌ Compilazione fallita", fg="red")
        return

    if not os.path.exists(CATALOGA_FILM_EXE):
        status_label.config(text="❌ Compilazione ok, ma EXE non trovato in BASE_DIR", fg="red")
        return

    status_label.config(text="✅ Compilazione riuscita! Avvio l'aggiornamento del catalogo...", fg="green")
    status_label.update_idletasks()

    try:
        subprocess.Popen([CATALOGA_FILM_EXE], cwd=BASE_DIR, shell=False)
    except Exception as e:
        messagebox.showerror("Errore", f"Impossibile avviare:\n{CATALOGA_FILM_EXE}\n\nDettagli: {e}")

# ============ GESTORE OVERRIDE (GUI) ============
def _backup_file(path_py):
    try:
        base = os.path.basename(path_py)
        ts   = __import__("datetime").datetime.now().strftime("%Y%m%d_%H%M%S")
        bak  = os.path.join(os.path.dirname(path_py), f"{base}.bak_{ts}")
        shutil.copy2(path_py, bak)
        return bak
    except Exception:
        return None

def _fill_tree(tree, data_items):
    tree.delete(*tree.get_children())
    for k, v in data_items:
        tree.insert("", "end", values=(k, v))

def _filter_items(override_dict, pattern):
    if not pattern:
        return sorted(override_dict.items(), key=lambda kv: kv[0].lower())
    patt = pattern.lower().strip()
    out = []
    for k, v in override_dict.items():
        vs = str(v)
        if patt in k.lower() or patt in vs.lower():
            out.append((k, v))
    return sorted(out, key=lambda kv: kv[0].lower())

def _sortable_heading(tree, col, reverse=False):
    data = [(tree.set(k, col), k) for k in tree.get_children('')]
    try:
        data.sort(key=lambda t: (t[0] is None, str(t[0]).lower()), reverse=reverse)
    except Exception:
        data.sort(key=lambda t: str(t[0]), reverse=reverse)
    for index, (val, k) in enumerate(data):
        tree.move(k, '', index)
    tree.heading(col, command=lambda: _sortable_heading(tree, col, not reverse))

def open_gestisci_override(parent, modified_flag):
    top = tk.Toplevel(parent)
    top.title("Gestisci override inseriti")
    apply_window_icon(top)
    top.geometry("880x520")
    top.minsize(700, 380)
    top.transient(parent)

    try:
        codice, override, s_idx, e_idx = carica_override(CATALOGA_FILM_PY)
    except Exception as e:
        messagebox.showerror("Errore", f"Impossibile caricare override_ids:\n{e}")
        top.destroy()
        return

    frm_search = tk.Frame(top); frm_search.pack(fill="x", padx=10, pady=(10,4))
    tk.Label(frm_search, text="Cerca:").pack(side="left")
    var_search = tk.StringVar()
    ent_search = tk.Entry(frm_search, textvariable=var_search)
    ent_search.pack(side="left", padx=8, fill="x", expand=True)

    frm_btns = tk.Frame(top); frm_btns.pack(fill="x", padx=10, pady=4)
    btn_delete = tk.Button(frm_btns, text="Elimina selezionato/i")
    btn_refresh= tk.Button(frm_btns, text="Aggiorna elenco")
    btn_close  = tk.Button(frm_btns, text="Chiudi", command=top.destroy)
    btn_delete.pack(side="left"); btn_refresh.pack(side="left", padx=8); btn_close.pack(side="right")

    columns = ("file", "id")
    tree = ttk.Treeview(top, columns=columns, show="headings", selectmode="extended")
    tree.heading("file", text="Nome file (chiave)", command=lambda: _sortable_heading(tree, "file", False))
    tree.heading("id",   text="ID TMDb (valore)",   command=lambda: _sortable_heading(tree, "id",   False))
    tree.column("file", width=620, anchor="w")
    tree.column("id",   width=180, anchor="center")

    vsb = ttk.Scrollbar(top, orient="vertical", command=tree.yview)
    tree.configure(yscrollcommand=vsb.set)
    tree.pack(side="left", fill="both", expand=True, padx=(10,0), pady=(0,10))
    vsb.pack(side="right", fill="y", padx=(0,10), pady=(0,10))

    def reload_data():
        nonlocal codice, override, s_idx, e_idx
        try:
            codice, override, s_idx, e_idx = carica_override(CATALOGA_FILM_PY)
        except Exception as e:
            messagebox.showerror("Errore", f"Ricarica fallita:\n{e}")
            return
        items = _filter_items(override, var_search.get())
        _fill_tree(tree, items)

    def on_search(_evt=None):
        items = _filter_items(override, var_search.get())
        _fill_tree(tree, items)

    def on_delete():
        sel = tree.selection()
        if not sel:
            messagebox.showinfo("Info", "Seleziona almeno una riga da eliminare.")
            return
        keys = [tree.set(iid, "file") for iid in sel]
        if not messagebox.askyesno("Conferma", f"Eliminare {len(keys)} voce/i selezionate?"):
            return
        try:
            _backup_file(CATALOGA_FILM_PY)
            mod = False
            for k in keys:
                if k in override:
                    del override[k]; mod = True
            if mod:
                salva_override(CATALOGA_FILM_PY, codice, override, s_idx, e_idx)
                modified_flag["fatte"] = True  # segnala al main che ci sono modifiche
                reload_data()
                messagebox.showinfo("Fatto", "Voci eliminate e file aggiornato.")
            else:
                messagebox.showinfo("Nessuna modifica", "Le chiavi selezionate non erano presenti nel dict.")
        except PermissionError:
            messagebox.showerror("Permessi", "Scrittura non autorizzata.\nAvvia come amministratore se il file è in Program Files.")
        except Exception as ex:
            messagebox.showerror("Errore", f"Eliminazione fallita:\n{ex}")

    def on_double_click(_evt):
        iid = tree.focus()
        if not iid:
            return
        id_val = tree.set(iid, "id")
        try:
            top.clipboard_clear()
            top.clipboard_append(id_val)
            top.update()
            messagebox.showinfo("Copiato", f"ID '{id_val}' copiato negli appunti.")
        except Exception:
            pass

    var_search.trace_add("write", lambda *_: on_search())
    btn_delete.config(command=on_delete)
    btn_refresh.config(command=reload_data)
    tree.bind("<Double-1>", on_double_click)

    _fill_tree(tree, _filter_items(override, ""))
    ent_search.focus_set()
    center_on_parent(top, parent)

# ================== GUI PRINCIPALE ==================
def main():
    root = tk.Tk()
    apply_window_icon(root)
    root.title("Aggiorna override TMDb (Film)")
    root.geometry("560x280")
    root.resizable(False, False)

    tk.Label(root, text="Nome file video (es: Matrix.avi):").pack(pady=(10, 2))
    nome_entry = tk.Entry(root, width=60); nome_entry.pack()

    tk.Label(root, text="ID TMDb associato (es: 603 oppure tv:30984):").pack(pady=(10, 2))
    id_entry = tk.Entry(root, width=24); id_entry.pack()

    status = tk.Label(root, text="", fg="blue"); status.pack(pady=(12, 2))

    modifiche_sessione = {"fatte": False}

    def on_submit():
        nome = nome_entry.get().strip()
        id_  = id_entry.get().strip()
        if not nome or not id_:
            status.config(text="❌ Inserisci entrambi i campi!", fg="red"); return
        aggiorna_override(nome, id_, status, modifiche_sessione)

    def on_build():
        root.withdraw(); compila_e_avvia(status)
        try: root.destroy()
        except Exception: pass

    def on_close():
        """Chiudi la PRINCIPALE: se ci sono state modifiche, compila prima."""
        if modifiche_sessione.get("fatte"):
            root.withdraw()
            compila_e_avvia(status)
        try:
            root.destroy()
        except Exception:
            pass

    btns = tk.Frame(root); btns.pack(pady=(4, 8))
    tk.Button(btns, text="Aggiungi / Aggiorna", width=18, command=on_submit).pack(side="left", padx=6)
    tk.Button(btns, text="Aggiorna catalogo",  width=18, command=on_build).pack(side="left", padx=6)
    tk.Button(btns, text="Gestisci override inseriti", width=24,
              command=lambda: open_gestisci_override(root, modifiche_sessione)).pack(side="left", padx=6)
    
    def on_compile():
        """Avvia Compila_Film.exe con conferma"""
        if not messagebox.askyesno("Conferma", "Sicuro di voler continuare?"):
            return
        exe_path = os.path.join(BASE_DIR, "Compila_Film.exe")
        if not os.path.exists(exe_path):
            messagebox.showerror("Errore", f"File non trovato:\n{exe_path}")
            return
        try:
            subprocess.Popen([exe_path], cwd=BASE_DIR, shell=False)
        except Exception as e:
            messagebox.showerror("Errore", f"Impossibile avviare Compila_Film.exe:\n{e}")
    
    def on_manual_edit():
        """Apre Cataloga_Film.py per modifica manuale"""
        py_path = os.path.join(BASE_DIR, "Cataloga_Film.py")
        if not os.path.exists(py_path):
            messagebox.showerror("Errore", f"File non trovato:\n{py_path}")
            return
        try:
            # Prova prima Notepad++
            notepad_plus = r"C:\Program Files\Notepad++\notepad++.exe"
            if os.path.exists(notepad_plus):
                subprocess.Popen([notepad_plus, py_path], shell=False)
                return
            
            # Fallback all'editor di sistema
            if sys.platform.startswith('win'):
                os.startfile(py_path)
            elif sys.platform.startswith('darwin'):
                subprocess.run(['open', py_path])
            else:
                subprocess.run(['xdg-open', py_path])
        except Exception as e:
            messagebox.showerror("Errore", f"Impossibile aprire il file:\n{e}")
    
    tk.Button(btns, text="Compila", width=12, command=on_compile).pack(side="left", padx=6)

    # Barra finale con CHIUDI
    bar = tk.Frame(root); bar.pack(pady=(2, 10))
    tk.Button(bar, text="Modifica manuale", width=16, command=on_manual_edit).pack(side="left", padx=6)
    tk.Button(bar, text="Chiudi", width=12, command=on_close).pack(side="right")

    root.update_idletasks()
    center_on_parent(root, None)
    root.mainloop()

if __name__ == "__main__":
    main()
