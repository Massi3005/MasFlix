# -*- coding: utf-8 -*-
"""
Aggiorna_override_serie_GESTIONE_v5.pyw
---------------------------------------
Fix: Scrollbar verticale SEMPRE visibile su tutte le TAB (Serie/Stagioni/Episodi)
      usando layout a griglia per Treeview + Scrollbar con pesi corretti.
Resto invariato: pulsante Chiudi in finestra principale che compila se ci sono modifiche.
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
SERIE_PY           = os.path.join(BASE_DIR, "cataloga_Serie.py")
SERIE_EXE          = os.path.join(BASE_DIR, "Cataloga_Serie.exe")
ICON_FILE          = os.path.join(BASE_DIR, "MasFlix.ico")
ICON_PNG           = os.path.join(BASE_DIR, "MasFlix.png")
FORCED_PY313_SITE  = r"C:\Users\MaSsI\AppData\Local\Programs\Python\Python313\Lib\site-packages"

VAR_SERIES  = "override_series_ids"
VAR_SEASON  = "override_season_ids"
VAR_EPISODE = "override_episode_ids"

# ================== UTILS UI =====================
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

# ================== PARSING DIZIONARI =====================
def _find_dict_span(code: str, varname: str):
    anchor = code.find(f"{varname}")
    if anchor == -1:
        raise Exception(f"Dizionario {varname} non trovato!")
    eq = code.find("=", anchor)
    if eq == -1:
        raise Exception(f"Assegnazione per {varname} non riconosciuta.")
    i = code.find("{", eq)
    if i == -1:
        raise Exception(f"Inizio '{{' per {varname} non trovato!")
    depth = 0
    in_str = False
    quote  = ""
    j = i
    while j < len(code):
        ch = code[j]
        if in_str:
            if ch == "\\" and j + 1 < len(code):
                j += 2; continue
            if ch == quote:
                in_str = False
            j += 1; continue
        if ch in ("'", '"'):
            in_str = True; quote = ch; j += 1; continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return i, j + 1
        j += 1
    raise Exception(f"Chiusura '}}' per {varname} non trovata (graffe non bilanciate).")

def _load_dict_from_code(code: str, varname: str):
    start, end = _find_dict_span(code, varname)
    dict_str = code[start:end]
    try:
        obj = ast.literal_eval(dict_str)
    except Exception as e:
        raise Exception(f"Impossibile analizzare {varname}: {e}")
    return obj, start, end

def _python_literal(v):
    if isinstance(v, (int, float)):
        return str(v)
    if isinstance(v, str):
        return json.dumps(v, ensure_ascii=False)
    return repr(v)

def _dump_python_dict(d: dict) -> str:
    lines = []
    for k, v in d.items():
        # Se k contiene un backslash, lo scriviamo come stringa raw
        if "\\" in k:
            k_lit = f'r"{k}"'
        else:
            k_lit = json.dumps(k, ensure_ascii=False)
        v_lit = _python_literal(v)
        lines.append(f"    {k_lit}: {v_lit},")
    return "{\n" + "\n".join(lines) + "\n}"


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

def _update_var_in_file(path_py: str, varname: str, updater):
    with open(path_py, "r", encoding="utf-8") as f:
        code = f.read()
    d, start, end = _load_dict_from_code(code, varname)
    new_d = updater(d)
    new_body = _dump_python_dict(new_d)
    new_code = code[:start] + new_body + code[end:]
    _atomic_write(path_py, new_code, create_backup=True)

# ================== WRITE OPERATIONS ======================
def add_or_update_series(name: str, tmdb_id: int, status_label, changed_flag) -> bool:
    def updater(d):
        old = d.get(name); d[name] = tmdb_id
        msg = (f"⚙️ Aggiornato '{name}' {old}→{tmdb_id}" if old is not None else f"➕ Aggiunto '{name}' = {tmdb_id}")
        status_label.config(text=f"✅ {msg}", fg="green"); return d
    try:
        _update_var_in_file(SERIE_PY, VAR_SERIES, updater); changed_flag["yes"] = True; return True
    except PermissionError:
        status_label.config(text="❌ Permesso negato (esegui come amministratore?)", fg="red"); return False
    except Exception as e:
        status_label.config(text=f"❌ Errore: {e}", fg="red"); return False

def add_or_update_season(key_path: str, tmdb_id: int, api_season: int, virt_season: int | None, status_label, changed_flag) -> bool:
    def updater(d):
        val = (tmdb_id, api_season) if virt_season in (None, "") else (tmdb_id, api_season, int(virt_season))
        old = d.get(key_path); d[key_path] = val
        msg = (f"⚙️ Aggiornato '{key_path}' {old}→{val}" if old is not None else f"➕ Aggiunto '{key_path}' = {val}")
        status_label.config(text=f"✅ {msg}", fg="green"); return d
    try:
        _update_var_in_file(SERIE_PY, VAR_SEASON, updater); changed_flag["yes"] = True; return True
    except PermissionError:
        status_label.config(text="❌ Permesso negato (esegui come amministratore?)", fg="red"); return False
    except Exception as e:
        status_label.config(text=f"❌ Errore: {e}", fg="red"); return False

def add_or_update_episode(filename: str, tmdb_id: int, season: int, episode: int, status_label, changed_flag) -> bool:
    def updater(d):
        val = (tmdb_id, season, episode)
        old = d.get(filename); d[filename] = val
        msg = (f"⚙️ Aggiornato '{filename}' {old}→{val}" if old is not None else f"➕ Aggiunto '{filename}' = {val}")
        status_label.config(text=f"✅ {msg}", fg="green"); return d
    try:
        _update_var_in_file(SERIE_PY, VAR_EPISODE, updater); changed_flag["yes"] = True; return True
    except PermissionError:
        status_label.config(text="❌ Permesso negato (esegui come amministratore?)", fg="red"); return False
    except Exception as e:
        status_label.config(text=f"❌ Errore: {e}", fg="red"); return False

# ================== BUILD / RUN ======================
def _pkg_path_or_forced(top_pkg: str, subdir: str):
    try:
        m = importlib.import_module(top_pkg); base = os.path.dirname(m.__file__)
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
        "--name", "Cataloga_Serie",
        "--distpath", BASE_DIR,
        "--workpath", os.path.join(BASE_DIR, "__build_series__"),
        "--specpath", BASE_DIR,
        *add_data_args,
        *hidden_args,
        f"--icon={ICON_FILE}" if os.path.exists(ICON_FILE) else "",
        SERIE_PY,
    ]
    return [a for a in args if a]

def run_pyinstaller(args):
    try:
        res = subprocess.run(["pyinstaller", *args], cwd=BASE_DIR, check=True)
        return res.returncode == 0
    except Exception:
        try:
            res = subprocess.run([sys.executable, "-m", "PyInstaller", *args], cwd=BASE_DIR, check=True)
            return res.returncode == 0
        except Exception as e:
            messagebox.showerror("Errore PyInstaller", f"Compilazione fallita.\n\nDettagli: {e}")
            return False

def compila_e_avvia(status_label):
    if not os.path.exists(SERIE_PY):
        messagebox.showerror("Errore", f"File sorgente non trovato:\n{SERIE_PY}"); return
    if not os.path.exists(ICON_FILE):
        messagebox.showwarning("Attenzione", f"Icona non trovata:\n{ICON_FILE}\nProcedo senza icona.")
    status_label.config(text="🔧 Compilazione Serie in corso... attendi", fg="blue")
    status_label.update_idletasks()
    ok = run_pyinstaller(build_pyinstaller_args())
    if not ok:
        status_label.config(text="❌ Compilazione fallita", fg="red"); return
    if not os.path.exists(SERIE_EXE):
        status_label.config(text="❌ Compilazione OK ma EXE non trovato in BASE_DIR", fg="red"); return
    status_label.config(text="✅ Compilazione riuscita! Avvio aggiornamento catalogo serie...", fg="green")
    status_label.update_idletasks()
    try:
        subprocess.Popen([SERIE_EXE], cwd=BASE_DIR, shell=False)
    except Exception as e:
        messagebox.showerror("Errore", f"Impossibile avviare:\n{SERIE_EXE}\n\nDettagli: {e}")

# ================== GESTORE OVERRIDE (GUI) ======================
def _backup_file(path_py):
    try:
        base = os.path.basename(path_py)
        ts   = __import__("datetime").datetime.now().strftime("%Y%m%d_%H%M%S")
        bak  = os.path.join(os.path.dirname(path_py), f"{base}.bak_{ts}")
        shutil.copy2(path_py, bak); return bak
    except Exception:
        return None

def _filter_items(items, pattern):
    if not pattern: return items
    patt = pattern.lower().strip()
    return [row for row in items if any(patt in str(cell).lower() for cell in row)]

def _load_all_three():
    with open(SERIE_PY, "r", encoding="utf-8") as f:
        code = f.read()
    d_series, s1, e1 = _load_dict_from_code(code, VAR_SERIES)
    d_season, s2, e2 = _load_dict_from_code(code, VAR_SEASON)
    d_episode, s3, e3 = _load_dict_from_code(code, VAR_EPISODE)
    return code, (d_series, s1, e1), (d_season, s2, e2), (d_episode, s3, e3)

def _save_dict_by_span(code, start, end, new_dict):
    new_body = _dump_python_dict(new_dict)
    new_code = code[:start] + new_body + code[end:]
    _atomic_write(SERIE_PY, new_code, create_backup=True)

def _make_tree_with_vscroll(parent_frame, columns, headings, widths, anchors):
    """
    Crea un frame interno con griglia:
      [Treeview][Scrollbar verticale]
    Ritorna (frame, tree, vsb)
    """
    container = ttk.Frame(parent_frame)
    container.grid(row=0, column=0, sticky="nsew")
    parent_frame.grid_rowconfigure(0, weight=1)
    parent_frame.grid_columnconfigure(0, weight=1)

    tree = ttk.Treeview(container, columns=columns, show="headings", selectmode="extended")
    for cid, text in zip(columns, headings):
        tree.heading(cid, text=text)
    for cid, w, anc in zip(columns, widths, anchors):
        tree.column(cid, width=w, anchor=anc)

    vsb = ttk.Scrollbar(container, orient="vertical", command=tree.yview)
    tree.configure(yscrollcommand=vsb.set)

    tree.grid(row=0, column=0, sticky="nsew")
    vsb.grid(row=0, column=1, sticky="ns")
    container.grid_rowconfigure(0, weight=1)
    container.grid_columnconfigure(0, weight=1)

    # Reference to avoid GC
    container._vsb = vsb
    return container, tree, vsb

def open_gestisci_override(parent, changed_flag):
    top = tk.Toplevel(parent)
    top.title("Gestisci override inseriti (Serie/Stagioni/Episodi)")
    apply_window_icon(top)
    top.geometry("980x560")
    top.minsize(820, 420)
    top.transient(parent)

    try:
        code, (d_series, s1, e1), (d_season, s2, e2), (d_episode, s3, e3) = _load_all_three()
    except Exception as e:
        messagebox.showerror("Errore", f"Impossibile caricare i dizionari:\n{e}")
        top.destroy(); return

    nb = ttk.Notebook(top); nb.pack(fill="both", expand=True, padx=10, pady=(8,10))

    toolbar = tk.Frame(top); toolbar.pack(fill="x", padx=10, pady=(10,0))
    tk.Label(toolbar, text="Cerca:").pack(side="left")
    var_search = tk.StringVar()
    ent_search = tk.Entry(toolbar, textvariable=var_search); ent_search.pack(side="left", padx=8, fill="x", expand=True)
    btn_del = tk.Button(toolbar, text="Elimina selezionato/i")
    btn_refresh = tk.Button(toolbar, text="Aggiorna elenco")
    btn_close = tk.Button(toolbar, text="Chiudi", command=top.destroy)
    btn_del.pack(side="left", padx=4); btn_refresh.pack(side="left", padx=6); btn_close.pack(side="right")

    # --- TAB SERIE ---
    tab_series = ttk.Frame(nb); nb.add(tab_series, text="Serie")
    tab_series.grid_rowconfigure(0, weight=1); tab_series.grid_columnconfigure(0, weight=1)
    _, tree_series, vs1 = _make_tree_with_vscroll(
        tab_series,
        columns=("key","tmdb"),
        headings=("Nome serie/cartella","TMDb ID"),
        widths=(740,120),
        anchors=("w","center"),
    )

    # --- TAB STAGIONI ---
    tab_season = ttk.Frame(nb); nb.add(tab_season, text="Stagioni")
    tab_season.grid_rowconfigure(0, weight=1); tab_season.grid_columnconfigure(0, weight=1)
    _, tree_season, vs2 = _make_tree_with_vscroll(
        tab_season,
        columns=("key","sid","api","virt"),
        headings=("Chiave percorso (cartella)","Serie TMDb ID","Stagione API","Stagione Virtuale"),
        widths=(640,120,120,140),
        anchors=("w","center","center","center"),
    )

    # --- TAB EPISODI ---
    tab_episode = ttk.Frame(nb); nb.add(tab_episode, text="Episodi")
    tab_episode.grid_rowconfigure(0, weight=1); tab_episode.grid_columnconfigure(0, weight=1)
    _, tree_episode, vs3 = _make_tree_with_vscroll(
        tab_episode,
        columns=("file","sid","sea","epi"),
        headings=("Nome file episodio","Serie TMDb ID","Stagione","Episodio"),
        widths=(640,120,100,100),
        anchors=("w","center","center","center"),
    )

    # --- DATA FILLERS ---
    def _fill_series():
        rows = sorted([(k, d_series[k]) for k in d_series.keys()], key=lambda r: r[0].lower())
        rows = _filter_items(rows, var_search.get())
        tree_series.delete(*tree_series.get_children())
        for key, tm in rows:
            tree_series.insert("", "end", values=(key, tm))

    def _fill_season():
        rows = []
        for k, val in d_season.items():
            try:
                sid, api, *maybe = val
                virt = maybe[0] if maybe else ""
            except Exception:
                sid, api, virt = "", "", ""
            rows.append((k, sid, api, virt))
        rows = sorted(rows, key=lambda r: r[0].lower())
        rows = _filter_items(rows, var_search.get())
        tree_season.delete(*tree_season.get_children())
        for k, sid, api, virt in rows:
            tree_season.insert("", "end", values=(k, sid, api, virt))

    def _fill_episode():
        rows = []
        for k, val in d_episode.items():
            try:
                sid, sea, epi = val
            except Exception:
                sid, sea, epi = "", "", ""
            rows.append((k, sid, sea, epi))
        rows = sorted(rows, key=lambda r: r[0].lower())
        rows = _filter_items(rows, var_search.get())
        tree_episode.delete(*tree_episode.get_children())
        for k, sid, sea, epi in rows:
            tree_episode.insert("", "end", values=(k, sid, sea, epi))

    def reload_all():
        nonlocal code, d_series, s1, e1, d_season, s2, e2, d_episode, s3, e3
        try:
            code, (d_series, s1, e1), (d_season, s2, e2), (d_episode, s3, e3) = _load_all_three()
        except Exception as e:
            messagebox.showerror("Errore", f"Ricarica fallita:\n{e}"); return
        _fill_series(); _fill_season(); _fill_episode()

    def on_delete():
        tab = nb.select()
        if tab == nb.tabs()[0]:
            tree = tree_series; varname = VAR_SERIES
        elif tab == nb.tabs()[1]:
            tree = tree_season; varname = VAR_SEASON
        else:
            tree = tree_episode; varname = VAR_EPISODE

        sel = tree.selection()
        if not sel:
            messagebox.showinfo("Info", "Seleziona almeno una riga da eliminare."); return
        keys = [tree.set(iid, tree["columns"][0]) for iid in sel]

        if not messagebox.askyesno("Conferma", f"Eliminare {len(keys)} voce/i selezionate?"):
            return
        try:
            _backup_file(SERIE_PY)
            with open(SERIE_PY, "r", encoding="utf-8") as f:
                code_local = f.read()
            d, s_idx, e_idx = _load_dict_from_code(code_local, varname)

            mod = False
            for k in keys:
                if k in d:
                    del d[k]; mod = True

            if mod:
                _save_dict_by_span(code_local, s_idx, e_idx, d)
                changed_flag["yes"] = True  # segnala al main
                reload_all()
                messagebox.showinfo("Fatto", "Voci eliminate e file aggiornato.")
            else:
                messagebox.showinfo("Nessuna modifica", "Le chiavi selezionate non erano presenti nel dict.")
        except PermissionError:
            messagebox.showerror("Permessi", "Scrittura non autorizzata.\nAvvia come amministratore se il file è in Program Files.")
        except Exception as ex:
            messagebox.showerror("Errore", f"Eliminazione fallita:\n{ex}")

    def on_double_copy(event=None):
        tab = nb.select()
        tree = tree_series if tab == nb.tabs()[0] else tree_season if tab == nb.tabs()[1] else tree_episode
        iid = tree.focus()
        if not iid: return
        vals = tree.item(iid, "values")
        try:
            top.clipboard_clear()
            top.clipboard_append(" | ".join(str(x) for x in vals))
            top.update()
            messagebox.showinfo("Copiato", "Valore riga copiato negli appunti.")
        except Exception:
            pass

    var_search.trace_add("write", lambda *_: (_fill_series(), _fill_season(), _fill_episode()))
    btn_refresh.config(command=reload_all)
    btn_del.config(command=on_delete)
    tree_series.bind("<Double-1>", on_double_copy)
    tree_season.bind("<Double-1>", on_double_copy)
    tree_episode.bind("<Double-1>", on_double_copy)

    _fill_series(); _fill_season(); _fill_episode()
    ent_search.focus_set()
    center_on_parent(top, parent)

# ================== BUILD / GUI PRINCIPALE ======================
def _pkg_path_or_forced2(top_pkg: str, subdir: str):
    # (compat alias not used here, but left to avoid breaking imports if refactored)
    return _pkg_path_or_forced(top_pkg, subdir)

def main():
    root = tk.Tk()
    apply_window_icon(root)
    root.title("Aggiorna override Serie TV")
    root.geometry("720x440")
    root.resizable(False, False)

    # --- Serie ID ---
    f1 = tk.LabelFrame(root, text="override_series_ids", padx=8, pady=6, font=("Arial", 9, "bold"))
    f1.pack(fill="x", padx=10, pady=(10,6))
    tk.Label(f1, text="Nome serie/cartella:").grid(row=0, column=0, sticky="e", padx=4, pady=2)
    ent_series_name = tk.Entry(f1, width=44); ent_series_name.grid(row=0, column=1, sticky="w", padx=4)
    tk.Label(f1, text="ID TMDb:").grid(row=0, column=2, sticky="e", padx=4)
    ent_series_id = tk.Entry(f1, width=10); ent_series_id.grid(row=0, column=3, sticky="w", padx=4)

    # --- Season map ---
    f2 = tk.LabelFrame(root, text="override_season_ids", padx=8, pady=6, font=("Arial", 9, "bold")); f2.pack(fill="x", padx=10, pady=6)
    tk.Label(f2, text="Chiave percorso (es: Bleach\\12. Arrancar - ...):").grid(row=0, column=0, sticky="e", padx=4, pady=2)
    ent_season_key = tk.Entry(f2, width=44); ent_season_key.grid(row=0, column=1, columnspan=3, sticky="w", padx=4)
    tk.Label(f2, text="Serie TMDb ID:").grid(row=1, column=0, sticky="e", padx=4)
    ent_season_sid = tk.Entry(f2, width=10); ent_season_sid.grid(row=1, column=1, sticky="w", padx=4)
    tk.Label(f2, text="Stagione API:").grid(row=1, column=2, sticky="e", padx=4)
    ent_season_api = tk.Entry(f2, width=8); ent_season_api.grid(row=1, column=3, sticky="w", padx=4)
    tk.Label(f2, text="Stagione virtuale (opz.):").grid(row=2, column=0, sticky="e", padx=4)
    ent_season_virt = tk.Entry(f2, width=8); ent_season_virt.grid(row=2, column=1, sticky="w", padx=4)

    # --- Episode map ---
    f3 = tk.LabelFrame(root, text="override_episode_ids", padx=8, pady=6, font=("Arial", 9, "bold")); f3.pack(fill="x", padx=10, pady=6)
    tk.Label(f3, text="Nome file episodio:").grid(row=0, column=0, sticky="e", padx=4, pady=2)
    ent_ep_file = tk.Entry(f3, width=44); ent_ep_file.grid(row=0, column=1, columnspan=3, sticky="w", padx=4)
    tk.Label(f3, text="Serie TMDb ID:").grid(row=1, column=0, sticky="e", padx=4)
    ent_ep_sid = tk.Entry(f3, width=10); ent_ep_sid.grid(row=1, column=1, sticky="w", padx=4)
    tk.Label(f3, text="Stagione:").grid(row=1, column=2, sticky="e", padx=4)
    ent_ep_season = tk.Entry(f3, width=8); ent_ep_season.grid(row=1, column=3, sticky="w", padx=4)
    tk.Label(f3, text="Episodio:").grid(row=2, column=2, sticky="e", padx=4)
    ent_ep_num = tk.Entry(f3, width=8); ent_ep_num.grid(row=2, column=3, sticky="w", padx=4)

    status = tk.Label(root, text="", fg="blue"); status.pack(pady=(6, 2))
    changed = {"yes": False}
    
    # Funzioni per rendere dinamici i pulsanti
    def update_button_styles():
        """Aggiorna lo stile dei pulsanti basandosi sui campi compilati"""
        # Controlla se ci sono dati nei campi serie
        series_has_data = bool(ent_series_name.get().strip() and ent_series_id.get().strip())
        btn_series.config(font=("Arial", 9, "bold") if series_has_data else ("Arial", 9, "normal"))
        
        # Controlla se ci sono dati nei campi stagione
        season_has_data = bool(ent_season_key.get().strip() and ent_season_sid.get().strip() and ent_season_api.get().strip())
        btn_season.config(font=("Arial", 9, "bold") if season_has_data else ("Arial", 9, "normal"))
        
        # Controlla se ci sono dati nei campi episodio
        episode_has_data = bool(ent_ep_file.get().strip() and ent_ep_sid.get().strip() and ent_ep_season.get().strip() and ent_ep_num.get().strip())
        btn_episode.config(font=("Arial", 9, "bold") if episode_has_data else ("Arial", 9, "normal"))
    
    def on_field_change(*args):
        """Callback chiamato quando cambia qualsiasi campo"""
        root.after_idle(update_button_styles)

    def h_series():
        name = ent_series_name.get().strip()
        sid  = ent_series_id.get().strip()
        if not name or not sid:
            status.config(text="❌ Inserisci serie e ID TMDb", fg="red"); return
        try: sid_i = int(sid)
        except: status.config(text="❌ ID TMDb non valido", fg="red"); return
        if add_or_update_series(name, sid_i, status, changed):
            # Pulisci i campi dopo l'aggiunta riuscita
            ent_series_name.delete(0, tk.END)
            ent_series_id.delete(0, tk.END)
            update_button_styles()

    def h_season():
        key  = ent_season_key.get().strip()
        sid  = ent_season_sid.get().strip()
        api  = ent_season_api.get().strip()
        virt = ent_season_virt.get().strip()
        if not key or not sid or not api:
            status.config(text="❌ Compila chiave, ID serie TMDb e Stagione API", fg="red"); return
        try:
            sid_i = int(sid); api_i = int(api); virt_i = int(virt) if virt else None
        except:
            status.config(text="❌ Valori numerici non validi", fg="red"); return
        if add_or_update_season(key, sid_i, api_i, virt_i, status, changed):
            # Pulisci i campi dopo l'aggiunta riuscita
            ent_season_key.delete(0, tk.END)
            ent_season_sid.delete(0, tk.END)
            ent_season_api.delete(0, tk.END)
            ent_season_virt.delete(0, tk.END)
            update_button_styles()

    def h_episode():
        file = ent_ep_file.get().strip()
        sid  = ent_ep_sid.get().strip()
        sea  = ent_ep_season.get().strip()
        epi  = ent_ep_num.get().strip()
        if not file or not sid or not sea or not epi:
            status.config(text="❌ Compila file, ID serie TMDb, stagione ed episodio", fg="red"); return
        try:
            sid_i = int(sid); sea_i = int(sea); epi_i = int(epi)
        except:
            status.config(text="❌ Valori numerici non validi", fg="red"); return
        if add_or_update_episode(file, sid_i, sea_i, epi_i, status, changed):
            # Pulisci i campi dopo l'aggiunta riuscita
            ent_ep_file.delete(0, tk.END)
            ent_ep_sid.delete(0, tk.END)
            ent_ep_season.delete(0, tk.END)
            ent_ep_num.delete(0, tk.END)
            update_button_styles()

    def on_manual_edit():
        """Apre cataloga_Serie.py per modifica manuale"""
        py_path = os.path.join(BASE_DIR, "cataloga_Serie.py")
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

    a1 = tk.Frame(root); a1.pack(fill="x", padx=10, pady=(0, 6))
    tk.Button(a1, text="Modifica manuale", width=16, command=on_manual_edit).pack(side="left", padx=5)
    btn_series = tk.Button(a1, text="Aggiungi/Aggiorna SERIE",     width=22, command=h_series)
    btn_season = tk.Button(a1, text="Aggiungi/Aggiorna STAGIONE",  width=22, command=h_season)
    btn_episode = tk.Button(a1, text="Aggiungi/Aggiorna EPISODIO",  width=22, command=h_episode)
    btn_series.pack(side="left", padx=5)
    btn_season.pack(side="left", padx=5)
    btn_episode.pack(side="left", padx=5)

    bar = tk.Frame(root); bar.pack(pady=(4, 6))
    def on_build():
        root.withdraw(); compila_e_avvia(status)
        try: root.destroy()
        except: pass
    tk.Button(bar, text="Aggiorna catalogo", width=18, command=on_build).pack(side="left", padx=6)
    def on_modifica_avanzata():
        exe = os.path.join(BASE_DIR, "Aggiorna_override_serie_Plus.exe")
        if not os.path.exists(exe):
            messagebox.showerror("Errore", f"Non trovo:\n{exe}")
            return
        try:
            subprocess.Popen([exe], cwd=BASE_DIR, shell=False)
        except Exception as e:
            messagebox.showerror("Errore", f"Impossibile avviare Modifica Avanzata:\n{e}")
    tk.Button(bar, text="Modifica Avanzata", width=20, command=on_modifica_avanzata).pack(side="left", padx=6)
    tk.Button(bar, text="Gestisci override inseriti", width=26, command=lambda: open_gestisci_override(root, changed)).pack(side="left", padx=6)
    
    def on_compile():
        """Avvia Compila_Serie.exe con conferma"""
        if not messagebox.askyesno("Conferma", "Sicuro di voler continuare?"):
            return
        exe_path = os.path.join(BASE_DIR, "Compila_Serie.exe")
        if not os.path.exists(exe_path):
            messagebox.showerror("Errore", f"File non trovato:\n{exe_path}")
            return
        try:
            subprocess.Popen([exe_path], cwd=BASE_DIR, shell=False)
        except Exception as e:
            messagebox.showerror("Errore", f"Impossibile avviare Compila_Serie.exe:\n{e}")
    
    tk.Button(bar, text="Compila", width=12, command=on_compile).pack(side="left", padx=6)

    # Barra finale con CHIUDI
    bar2 = tk.Frame(root); bar2.pack(pady=(2, 10))
    def on_close_main():
        """Alla chiusura principale, compila se ci sono stati cambiamenti (anche dalla finestra di gestione)."""
        if changed.get("yes"):
            root.withdraw(); compila_e_avvia(status)
        try:
            root.destroy()
        except: pass
    tk.Button(bar2, text="Chiudi", width=12, command=on_close_main).pack()

    # Aggiungi listener per tutti i campi di input
    ent_series_name.bind('<KeyRelease>', on_field_change)
    ent_series_id.bind('<KeyRelease>', on_field_change)
    ent_season_key.bind('<KeyRelease>', on_field_change)
    ent_season_sid.bind('<KeyRelease>', on_field_change)
    ent_season_api.bind('<KeyRelease>', on_field_change)
    ent_ep_file.bind('<KeyRelease>', on_field_change)
    ent_ep_sid.bind('<KeyRelease>', on_field_change)
    ent_ep_season.bind('<KeyRelease>', on_field_change)
    ent_ep_num.bind('<KeyRelease>', on_field_change)
    
    # Inizializza lo stile dei pulsanti
    update_button_styles()

    root.update_idletasks()
    center_on_parent(root, None)
    root.mainloop()

if __name__ == "__main__":
    main()
