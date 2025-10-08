import os
import sys
import ast
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import shutil


def app_dir():
    try:
        if getattr(sys, "frozen", False):
            return os.path.dirname(os.path.abspath(sys.executable))
    except Exception:
        pass
    return os.path.dirname(os.path.abspath(__file__))


TARGET_FILENAME = "Cataloga_Serie.py"
SECTIONS = [
    "POSTER_FIX_SERIES",
    "POSTER_FIX_SEASON",
    "POSTER_FIX_EPISODE",
    "TITLE_FIX",
    "EP_META_FIX",
    "META_ALIAS",
]


HELP_TEXT = {
    "POSTER_FIX_SERIES": (
        "Forza il poster della SERIE per id TMDb.\n"
        "Formato: { serie_tmdb_id: poster } dove poster può essere:\n"
        "  - '/abcXYZ.jpg' (file_path TMDb)\n  - 'https://...' (URL completo)\n"
        "Esempio:\n{\n  43966: '/kAbc123.jpg'\n}"
    ),
    "POSTER_FIX_SEASON": (
        "Forza il poster della STAGIONE.\n"
        "Chiave: (serie_tmdb_id, num_stagione) -> poster_value.\n"
        "Esempio:\n{\n  (43966, 2): '/pPgjuSJ4lV1hVmimv6Z69ySSTKv.jpg'\n}"
    ),
    "POSTER_FIX_EPISODE": (
        "Forza il poster dell'EPISODIO.\n"
        "Chiave: (serie_tmdb_id, stagione, episodio) -> poster/URL.\n"
        "Esempio:\n{\n  (12971, 0, 1): 'https://image.tmdb.org/t/p/original/mj1leI...jpg'\n}"
    ),
    "TITLE_FIX": (
        "Forza il TITOLO dell'episodio.\n"
        "Chiave: (serie_tmdb_id, stagione, episodio) -> 'Titolo'.\n"
        "Esempio:\n{\n  (106393, 1, 1): 'Oggetti smarriti e ritrovati - Parte 1'\n}"
    ),
    "EP_META_FIX": (
        "Forza metadati dell'episodio (descrizione/durata/poster).\n"
        "Chiave: (serie_tmdb_id, stagione, episodio) -> { 'descrizione': str, 'durata': int?, 'poster_path': str? }.\n"
        "Esempio:\n{\n  (43966, 2, 1): { 'descrizione': 'PRIMO TEMPO ...', 'durata': 58 }\n}"
    ),
    "META_ALIAS": (
        "Permette alias di metadati.\n"
        "Valori ammessi:\n  - (sid2, season2, ep2) per riusare metadati di un altro episodio\n  - ('movie', movie_id) per usare i metadati di un film TMDb\n"
        "Esempio:\n{\n  (12971, 0, 1): ('movie', 28609)\n}"
    ),
}


class SectionEditor(ttk.Frame):
    def __init__(self, master, section_name: str):
        super().__init__(master)
        self.section = section_name
        self._build()

    def _build(self):
        lbl = ttk.Label(self, text=self.section, font=(None, 11, "bold"))
        lbl.pack(anchor="w", pady=(0, 4))

        help_txt = tk.Text(self, height=7, wrap="word", bg="#f8f8f8")
        help_txt.insert("1.0", HELP_TEXT.get(self.section, ""))
        help_txt.configure(state="disabled")
        help_txt.pack(fill="x", padx=0, pady=(0, 6))

        self.text = tk.Text(self, height=14, wrap="none")
        self.text.pack(fill="both", expand=True)

    def set_value(self, py_value_src: str):
        self.text.delete("1.0", "end")
        self.text.insert("1.0", py_value_src)

    def get_value(self) -> str:
        return self.text.get("1.0", "end").strip()


def load_python_as_ast(src_path: str):
    with open(src_path, "r", encoding="utf-8") as f:
        code = f.read()
    return code, ast.parse(code)


def find_top_assign_module(ast_module: ast.Module, name: str):
    for node in ast_module.body:
        if isinstance(node, ast.Assign):
            for t in node.targets:
                if isinstance(t, ast.Name) and t.id == name:
                    return node
    return None


def extract_section_source(full_code: str, assign_node: ast.Assign) -> str:
    try:
        # Python 3.8+: ast nodes may have lineno/end_lineno
        start = assign_node.lineno - 1
        end = getattr(assign_node, "end_lineno", assign_node.lineno) - 1
        lines = full_code.splitlines()
        return "\n".join(lines[start:end + 1])
    except Exception:
        return ""


def replace_section_source(full_code: str, assign_node: ast.Assign, new_value_src: str) -> str:
    lines = full_code.splitlines()
    start = assign_node.lineno - 1
    end = getattr(assign_node, "end_lineno", assign_node.lineno) - 1

    # Ricostruisci l'assegnazione mantenendo il nome a sinistra
    left_name = None
    for t in assign_node.targets:
        if isinstance(t, ast.Name):
            left_name = t.id
            break
    if not left_name:
        raise ValueError("Assegnazione non supportata per la sostituzione")

    indent = ""
    try:
        first_line = lines[start]
        indent = first_line[:len(first_line) - len(first_line.lstrip())]
    except Exception:
        pass

    new_block = f"{indent}{left_name} = {new_value_src}"
    return "\n".join(lines[:start] + [new_block] + lines[end + 1:])


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Aggiorna override serie (Plus)")
        self.geometry("720x550")
        # Blocca il ridimensionamento: dimensioni fisse
        try:
            self.resizable(False, False)
        except Exception:
            pass
        # Icona MasFlix
        try:
            ico = os.path.join(app_dir(), "MasFlix.ico")
            if os.path.exists(ico):
                self.iconbitmap(ico)
        except Exception:
            pass
        # Evidenziazione tab selezionata (giallo tenue)
        try:
            sty = ttk.Style(self)
            sty.configure('TNotebook.Tab', padding=(10, 6))
            sty.map('TNotebook.Tab',
                    background=[('selected', '#fff7cc')],  # giallo tenue
                    foreground=[('selected', '#000')])
        except Exception:
            pass
        # Centra la finestra sullo schermo
        try:
            self.update_idletasks()
            w = self.winfo_width(); h = self.winfo_height()
            sw = self.winfo_screenwidth(); sh = self.winfo_screenheight()
            x = max(0, (sw - w) // 2)
            y = max(0, (sh - h) // 2)
            self.geometry(f"{w}x{h}+{x}+{y}")
        except Exception:
            pass

        # Il file di destinazione è sempre quello nello stesso percorso dell'app

        # Pannello inserimento rapido (stile simile ad Aggiorna_override_serie.pyw)
        quick = ttk.LabelFrame(self, text="Inserimento rapido (aggiungi/aggiorna voci)")
        quick.pack(fill="both", expand=True, padx=10, pady=(4,8))

        qnb = ttk.Notebook(quick); qnb.pack(fill="both", expand=True, padx=6, pady=6)

        # Helper: crea riga etichetta+entry
        def _row(frame, label, width=40):
            lbl = ttk.Label(frame, text=label); lbl.grid(row=_row.r, column=0, sticky="e", padx=4, pady=2)
            var = tk.StringVar()
            ent = ttk.Entry(frame, textvariable=var, width=width); ent.grid(row=_row.r, column=1, sticky="w", padx=4)
            _row.r += 1
            return var
        _row.r = 0

        # Tab: POSTER_FIX_SERIES
        t_series = ttk.Frame(qnb); qnb.add(t_series, text="POSTER_FIX_SERIES")
        _row.r = 0
        # Descrizione
        txt_help = tk.Text(t_series, height=6, wrap="word", bg="#f8f8f8")
        txt_help.insert("1.0", HELP_TEXT["POSTER_FIX_SERIES"])
        txt_help.configure(state="disabled")
        txt_help.grid(row=_row.r, column=0, columnspan=2, sticky="we", padx=4, pady=(4,6))
        _row.r += 1
        pfs_sid = _row(t_series, "Serie TMDb ID:", width=14)
        pfs_val = _row(t_series, "Poster (URL o '/path.jpg'):", width=52)
        btn_frame = ttk.Frame(t_series)
        btn_frame.grid(row=_row.r, column=1, sticky="w", padx=4, pady=4)
        ttk.Button(btn_frame, text="Aggiungi/Aggiorna", command=lambda: self._quick_add_series(pfs_sid, pfs_val)).pack(side="left", padx=(0,4))
        ttk.Button(btn_frame, text="Gestisci", command=lambda: self._manage_section("POSTER_FIX_SERIES")).pack(side="left")

        # Tab: POSTER_FIX_SEASON
        t_season = ttk.Frame(qnb); qnb.add(t_season, text="POSTER_FIX_SEASON")
        _row.r = 0
        txt_help = tk.Text(t_season, height=6, wrap="word", bg="#f8f8f8")
        txt_help.insert("1.0", HELP_TEXT["POSTER_FIX_SEASON"])
        txt_help.configure(state="disabled")
        txt_help.grid(row=_row.r, column=0, columnspan=2, sticky="we", padx=4, pady=(4,6))
        _row.r += 1
        pss_sid = _row(t_season, "Serie TMDb ID:", width=14)
        pss_sea = _row(t_season, "Stagione:", width=8)
        pss_val = _row(t_season, "Poster (URL o '/path.jpg'):", width=52)
        btn_frame = ttk.Frame(t_season)
        btn_frame.grid(row=_row.r, column=1, sticky="w", padx=4, pady=4)
        ttk.Button(btn_frame, text="Aggiungi/Aggiorna", command=lambda: self._quick_add_season(pss_sid, pss_sea, pss_val)).pack(side="left", padx=(0,4))
        ttk.Button(btn_frame, text="Gestisci", command=lambda: self._manage_section("POSTER_FIX_SEASON")).pack(side="left")

        # Tab: POSTER_FIX_EPISODE
        t_episode = ttk.Frame(qnb); qnb.add(t_episode, text="POSTER_FIX_EPISODE")
        _row.r = 0
        txt_help = tk.Text(t_episode, height=6, wrap="word", bg="#f8f8f8")
        txt_help.insert("1.0", HELP_TEXT["POSTER_FIX_EPISODE"])
        txt_help.configure(state="disabled")
        txt_help.grid(row=_row.r, column=0, columnspan=2, sticky="we", padx=4, pady=(4,6))
        _row.r += 1
        pfe_sid = _row(t_episode, "Serie TMDb ID:", width=14)
        pfe_sea = _row(t_episode, "Stagione:", width=8)
        pfe_epi = _row(t_episode, "Episodio:", width=8)
        pfe_val = _row(t_episode, "Poster/URL:", width=52)
        btn_frame = ttk.Frame(t_episode)
        btn_frame.grid(row=_row.r, column=1, sticky="w", padx=4, pady=4)
        ttk.Button(btn_frame, text="Aggiungi/Aggiorna", command=lambda: self._quick_add_episode_poster(pfe_sid, pfe_sea, pfe_epi, pfe_val)).pack(side="left", padx=(0,4))
        ttk.Button(btn_frame, text="Gestisci", command=lambda: self._manage_section("POSTER_FIX_EPISODE")).pack(side="left")

        # Tab: TITLE_FIX
        t_title = ttk.Frame(qnb); qnb.add(t_title, text="TITLE_FIX")
        _row.r = 0
        txt_help = tk.Text(t_title, height=6, wrap="word", bg="#f8f8f8")
        txt_help.insert("1.0", HELP_TEXT["TITLE_FIX"])
        txt_help.configure(state="disabled")
        txt_help.grid(row=_row.r, column=0, columnspan=2, sticky="we", padx=4, pady=(4,6))
        _row.r += 1
        tf_sid = _row(t_title, "Serie TMDb ID:", width=14)
        tf_sea = _row(t_title, "Stagione:", width=8)
        tf_epi = _row(t_title, "Episodio:", width=8)
        tf_val = _row(t_title, "Titolo:", width=52)
        btn_frame = ttk.Frame(t_title)
        btn_frame.grid(row=_row.r, column=1, sticky="w", padx=4, pady=4)
        ttk.Button(btn_frame, text="Aggiungi/Aggiorna", command=lambda: self._quick_add_title(tf_sid, tf_sea, tf_epi, tf_val)).pack(side="left", padx=(0,4))
        ttk.Button(btn_frame, text="Gestisci", command=lambda: self._manage_section("TITLE_FIX")).pack(side="left")

        # Tab: EP_META_FIX
        t_meta = ttk.Frame(qnb); qnb.add(t_meta, text="EP_META_FIX")
        _row.r = 0
        txt_help = tk.Text(t_meta, height=7, wrap="word", bg="#f8f8f8")
        txt_help.insert("1.0", HELP_TEXT["EP_META_FIX"])
        txt_help.configure(state="disabled")
        txt_help.grid(row=_row.r, column=0, columnspan=2, sticky="we", padx=4, pady=(4,6))
        _row.r += 1
        emf_sid = _row(t_meta, "Serie TMDb ID:", width=14)
        emf_sea = _row(t_meta, "Stagione:", width=8)
        emf_epi = _row(t_meta, "Episodio:", width=8)
        # Campo descrizione multi-line più grande
        lbl_d = ttk.Label(t_meta, text="Descrizione:")
        lbl_d.grid(row=_row.r, column=0, sticky="ne", padx=4, pady=2)
        emf_desc = tk.Text(t_meta, height=8, wrap="word")
        emf_desc.grid(row=_row.r, column=1, sticky="we", padx=4, pady=2)
        _row.r += 1
        emf_dur = _row(t_meta, "Durata (min, opz.):", width=10)
        emf_poster = _row(t_meta, "Poster (opz.):", width=52)
        btn_frame = ttk.Frame(t_meta)
        btn_frame.grid(row=_row.r, column=1, sticky="w", padx=4, pady=4)
        ttk.Button(btn_frame, text="Aggiungi/Aggiorna", command=lambda: self._quick_add_meta(emf_sid, emf_sea, emf_epi, emf_desc, emf_dur, emf_poster)).pack(side="left", padx=(0,4))
        ttk.Button(btn_frame, text="Gestisci", command=lambda: self._manage_section("EP_META_FIX")).pack(side="left")

        # Tab: META_ALIAS
        t_alias = ttk.Frame(qnb); qnb.add(t_alias, text="META_ALIAS")
        _row.r = 0
        txt_help = tk.Text(t_alias, height=7, wrap="word", bg="#f8f8f8")
        txt_help.insert("1.0", HELP_TEXT["META_ALIAS"])
        txt_help.configure(state="disabled")
        txt_help.grid(row=_row.r, column=0, columnspan=2, sticky="we", padx=4, pady=(4,6))
        _row.r += 1
        ma_sid = _row(t_alias, "Serie TMDb ID:", width=14)
        ma_sea = _row(t_alias, "Stagione:", width=8)
        ma_epi = _row(t_alias, "Episodio:", width=8)
        # Alias options
        frm = ttk.Frame(t_alias); frm.grid(row=_row.r, column=0, columnspan=2, sticky="w", padx=4, pady=(6,2)); _row.r += 1
        var_mode = tk.StringVar(value="episode")
        ttk.Radiobutton(frm, text="Alias episodio (sid2,s2,e2)", variable=var_mode, value="episode").pack(side="left")
        ttk.Radiobutton(frm, text="Alias film ('movie', movie_id)", variable=var_mode, value="movie").pack(side="left", padx=12)
        ma_sid2 = _row(t_alias, "Target sid2 / movie_id:", width=14)
        ma_sea2 = _row(t_alias, "Target stagione (se episodio):", width=8)
        ma_epi2 = _row(t_alias, "Target episodio (se episodio):", width=8)
        btn_frame = ttk.Frame(t_alias)
        btn_frame.grid(row=_row.r, column=1, sticky="w", padx=4, pady=4)
        ttk.Button(btn_frame, text="Aggiungi/Aggiorna", command=lambda: self._quick_add_alias(ma_sid, ma_sea, ma_epi, var_mode, ma_sid2, ma_sea2, ma_epi2)).pack(side="left", padx=(0,4))
        ttk.Button(btn_frame, text="Gestisci", command=lambda: self._manage_section("META_ALIAS")).pack(side="left")
        
        # Barra fissa in fondo con pulsante Chiudi in posizione stabile
        bottom = ttk.Frame(self); bottom.pack(fill="x", padx=10, pady=(0,10))
        ttk.Button(bottom, text="Chiudi", command=self.destroy).pack(side="right")

        self.code_cache = None
        self.ast_cache = None

    def _pick_target(self):
        pass

    def _load_ast(self):
        target = os.path.join(app_dir(), TARGET_FILENAME)
        try:
            code, tree = load_python_as_ast(target)
            self.code_cache = code
            self.ast_cache = tree
            return True
        except Exception as e:
            messagebox.showerror("Errore", f"Impossibile leggere/parsing:\n{target}\n\n{e}")
            return False

    def _ensure_section_dict(self, code: str, tree: ast.Module, name: str) -> tuple[str, ast.Module, ast.Assign]:
        node = find_top_assign_module(tree, name)
        if node is not None:
            return code, tree, node
        # crea sezione nuova in coda
        code = code.rstrip() + f"\n\n{name} = {{}}\n"
        tree = ast.parse(code)
        node = find_top_assign_module(tree, name)
        return code, tree, node

    def _write_file(self, content: str):
        target = os.path.join(app_dir(), TARGET_FILENAME)
        try:
            # backup semplice
            try:
                if os.path.exists(target):
                    bk = target + ".bak"
                    with open(bk, "w", encoding="utf-8") as f:
                        f.write(self.code_cache or "")
            except Exception:
                pass

            with open(target, "w", encoding="utf-8") as f:
                f.write(content)
            messagebox.showinfo("OK", "File aggiornato correttamente.")
        except Exception as e:
            messagebox.showerror("Errore", f"Scrittura fallita:\n{e}")

    # ============ INSERIMENTO RAPIDO: handler ============
    def _get_str_value(self, ref):
        try:
            # Text widget
            return ref.get("1.0", "end").strip()
        except Exception:
            pass
        try:
            # StringVar
            return str(ref.get()).strip()
        except Exception:
            return str(ref).strip()

    def _update_file_dict(self, section: str, updater):
        if not self._load_ast():
            return
        code, tree = self.code_cache, self.ast_cache
        code, tree, node = self._ensure_section_dict(code, tree, section)
        current_src = extract_section_source(code, node)
        rhs = current_src.split("=", 1)[1].strip() if "=" in current_src else current_src
        try:
            d = ast.literal_eval(rhs)
        except Exception:
            d = {}
        if not isinstance(d, dict):
            d = {}
        try:
            updater(d)
        except Exception as e:
            messagebox.showerror("Errore", str(e)); return
        new_code = replace_section_source(code, node, repr(d))
        self._write_file(new_code)

    def _quick_add_series(self, sid_var, val_var):
        sid = sid_var.get().strip(); val = val_var.get().strip()
        if not sid or not val:
            messagebox.showerror("Errore", "Compila ID serie e poster"); return
        try: sid_i = int(sid)
        except: messagebox.showerror("Errore", "ID serie TMDb non valido"); return
        def up(d): d[int(sid_i)] = val
        self._update_file_dict("POSTER_FIX_SERIES", up)

    def _quick_add_season(self, sid_var, sea_var, val_var):
        sid = sid_var.get().strip(); sea = sea_var.get().strip(); val = val_var.get().strip()
        if not sid or not sea or not val:
            messagebox.showerror("Errore", "Compila ID serie, stagione e poster"); return
        try: sid_i = int(sid); sea_i = int(sea)
        except: messagebox.showerror("Errore", "Valori numerici non validi"); return
        def up(d): d[(sid_i, sea_i)] = val
        self._update_file_dict("POSTER_FIX_SEASON", up)

    def _quick_add_episode_poster(self, sid_var, sea_var, epi_var, val_var):
        sid = sid_var.get().strip(); sea = sea_var.get().strip(); epi = epi_var.get().strip(); val = val_var.get().strip()
        if not sid or not sea or not epi or not val:
            messagebox.showerror("Errore", "Compila ID serie, stagione, episodio e poster"); return
        try: sid_i = int(sid); sea_i = int(sea); epi_i = int(epi)
        except: messagebox.showerror("Errore", "Valori numerici non validi"); return
        def up(d): d[(sid_i, sea_i, epi_i)] = val
        self._update_file_dict("POSTER_FIX_EPISODE", up)

    def _quick_add_title(self, sid_var, sea_var, epi_var, val_var):
        sid = sid_var.get().strip(); sea = sea_var.get().strip(); epi = epi_var.get().strip(); val = val_var.get().strip()
        if not sid or not sea or not epi or not val:
            messagebox.showerror("Errore", "Compila ID serie, stagione, episodio e titolo"); return
        try: sid_i = int(sid); sea_i = int(sea); epi_i = int(epi)
        except: messagebox.showerror("Errore", "Valori numerici non validi"); return
        def up(d): d[(sid_i, sea_i, epi_i)] = val
        self._update_file_dict("TITLE_FIX", up)

    def _quick_add_meta(self, sid_var, sea_var, epi_var, desc_ref, dur_var, poster_var):
        sid = sid_var.get().strip(); sea = sea_var.get().strip(); epi = epi_var.get().strip()
        desc = self._get_str_value(desc_ref); dur = self._get_str_value(dur_var); poster = self._get_str_value(poster_var)
        if not sid or not sea or not epi:
            messagebox.showerror("Errore", "Compila ID serie, stagione ed episodio"); return
        try: sid_i = int(sid); sea_i = int(sea); epi_i = int(epi)
        except: messagebox.showerror("Errore", "Valori numerici non validi"); return
        entry = {}
        if desc: entry["descrizione"] = desc
        if dur:
            try: entry["durata"] = int(dur)
            except: messagebox.showerror("Errore", "Durata non valida"); return
        if poster: entry["poster_path"] = poster
        if not entry:
            messagebox.showerror("Errore", "Inserisci almeno un metadato"); return
        def up(d): d[(sid_i, sea_i, epi_i)] = entry
        self._update_file_dict("EP_META_FIX", up)

    def _quick_add_alias(self, sid_var, sea_var, epi_var, mode_var, sid2_var, sea2_var, epi2_var):
        sid = sid_var.get().strip(); sea = sea_var.get().strip(); epi = epi_var.get().strip()
        if not sid or not sea or not epi:
            messagebox.showerror("Errore", "Compila ID serie, stagione ed episodio"); return
        try: sid_i = int(sid); sea_i = int(sea); epi_i = int(epi)
        except: messagebox.showerror("Errore", "Valori numerici non validi"); return
        mode = mode_var.get()
        if mode == "movie":
            mv = sid2_var.get().strip()
            try: mv_i = int(mv)
            except: messagebox.showerror("Errore", "movie_id non valido"); return
            alias_val = ("movie", mv_i)
        else:
            sid2 = sid2_var.get().strip(); sea2 = sea2_var.get().strip(); epi2 = epi2_var.get().strip()
            if not sid2 or not sea2 or not epi2:
                messagebox.showerror("Errore", "Compila sid2, stagione2, episodio2"); return
            try: alias_val = (int(sid2), int(sea2), int(epi2))
            except: messagebox.showerror("Errore", "Valori numerici non validi per alias episodio"); return
        def up(d): d[(sid_i, sea_i, epi_i)] = alias_val
        self._update_file_dict("META_ALIAS", up)

    def _manage_section(self, section_name: str):
        """Apre una finestra di gestione per la sezione specificata."""
        if not self._load_ast():
            return
        
        # Carica il dizionario corrente
        code, tree = self.code_cache, self.ast_cache
        code, tree, node = self._ensure_section_dict(code, tree, section_name)
        current_src = extract_section_source(code, node)
        rhs = current_src.split("=", 1)[1].strip() if "=" in current_src else current_src
        try:
            d = ast.literal_eval(rhs)
        except Exception:
            d = {}
        if not isinstance(d, dict):
            d = {}
        
        # Crea finestra di gestione
        self._open_management_window(section_name, d)

    def _open_management_window(self, section_name: str, data_dict: dict):
        """Apre la finestra di gestione per una sezione specifica."""
        top = tk.Toplevel(self)
        top.title(f"Gestisci {section_name}")
        top.geometry("800x500")
        top.transient(self)
        
        # Icona
        try:
            ico = os.path.join(app_dir(), "MasFlix.ico")
            if os.path.exists(ico):
                top.iconbitmap(ico)
        except Exception:
            pass
        
        # Centra la finestra
        try:
            top.update_idletasks()
            w = top.winfo_width(); h = top.winfo_height()
            sw = top.winfo_screenwidth(); sh = top.winfo_screenheight()
            x = max(0, (sw - w) // 2)
            y = max(0, (sh - h) // 2)
            top.geometry(f"{w}x{h}+{x}+{y}")
        except Exception:
            pass
        
        # Toolbar con ricerca
        toolbar = tk.Frame(top)
        toolbar.pack(fill="x", padx=10, pady=(10,0))
        tk.Label(toolbar, text="Cerca:").pack(side="left")
        var_search = tk.StringVar()
        ent_search = tk.Entry(toolbar, textvariable=var_search)
        ent_search.pack(side="left", padx=8, fill="x", expand=True)
        
        btn_del = tk.Button(toolbar, text="Elimina selezionato/i")
        btn_refresh = tk.Button(toolbar, text="Aggiorna elenco")
        btn_close = tk.Button(toolbar, text="Chiudi", command=top.destroy)
        btn_del.pack(side="left", padx=4)
        btn_refresh.pack(side="left", padx=6)
        btn_close.pack(side="right")
        
        # Treeview con scrollbar
        container = ttk.Frame(top)
        container.pack(fill="both", expand=True, padx=10, pady=10)
        container.grid_rowconfigure(0, weight=1)
        container.grid_columnconfigure(0, weight=1)
        
        # Colonne dinamiche basate sulla sezione
        columns, headings, widths, anchors = self._get_section_columns(section_name)
        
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
        
        def _fill_tree():
            rows = self._format_section_data(section_name, data_dict)
            rows = self._filter_items(rows, var_search.get())
            tree.delete(*tree.get_children())
            for row in rows:
                tree.insert("", "end", values=row)
        
        def reload_data():
            nonlocal data_dict
            if not self._load_ast():
                return
            code, tree = self.code_cache, self.ast_cache
            code, tree, node = self._ensure_section_dict(code, tree, section_name)
            current_src = extract_section_source(code, node)
            rhs = current_src.split("=", 1)[1].strip() if "=" in current_src else current_src
            try:
                data_dict = ast.literal_eval(rhs)
            except Exception:
                data_dict = {}
            if not isinstance(data_dict, dict):
                data_dict = {}
            _fill_tree()
        
        def on_delete():
            sel = tree.selection()
            if not sel:
                messagebox.showinfo("Info", "Seleziona almeno una riga da eliminare.")
                return
            
            keys = []
            for iid in sel:
                values = tree.item(iid, "values")
                if values:
                    # La chiave è sempre il primo valore
                    keys.append(values[0])
            
            if not messagebox.askyesno("Conferma", f"Eliminare {len(keys)} voce/i selezionate?"):
                return
            
            try:
                # Backup del file
                target = os.path.join(app_dir(), TARGET_FILENAME)
                if os.path.exists(target):
                    bk = target + ".bak"
                    shutil.copy2(target, bk)
                
                # Rimuovi le chiavi dal dizionario
                modified = False
                for key in keys:
                    if key in data_dict:
                        del data_dict[key]
                        modified = True
                
                if modified:
                    # Aggiorna il file
                    self._update_file_dict(section_name, lambda d: data_dict)
                    reload_data()
                    messagebox.showinfo("Fatto", "Voci eliminate e file aggiornato.")
                else:
                    messagebox.showinfo("Nessuna modifica", "Le chiavi selezionate non erano presenti.")
            except Exception as e:
                messagebox.showerror("Errore", f"Eliminazione fallita:\n{e}")
        
        def on_double_copy(event=None):
            iid = tree.focus()
            if not iid:
                return
            vals = tree.item(iid, "values")
            try:
                top.clipboard_clear()
                top.clipboard_append(" | ".join(str(x) for x in vals))
                top.update()
                messagebox.showinfo("Copiato", "Valore riga copiato negli appunti.")
            except Exception:
                pass
        
        # Bind events
        var_search.trace_add("write", lambda *_: _fill_tree())
        btn_refresh.config(command=reload_data)
        btn_del.config(command=on_delete)
        tree.bind("<Double-1>", on_double_copy)
        
        # Carica dati iniziali
        _fill_tree()
        ent_search.focus_set()

    def _get_section_columns(self, section_name: str):
        """Ritorna colonne, intestazioni, larghezze e allineamenti per la sezione."""
        if section_name == "POSTER_FIX_SERIES":
            return (("key", "value"), ("Serie TMDb ID", "Poster"), (120, 600), ("center", "w"))
        elif section_name == "POSTER_FIX_SEASON":
            return (("key", "sid", "season", "value"), ("Chiave", "Serie ID", "Stagione", "Poster"), (200, 80, 80, 400), ("w", "center", "center", "w"))
        elif section_name == "POSTER_FIX_EPISODE":
            return (("key", "sid", "season", "episode", "value"), ("Chiave", "Serie ID", "Stagione", "Episodio", "Poster"), (200, 80, 80, 80, 300), ("w", "center", "center", "center", "w"))
        elif section_name == "TITLE_FIX":
            return (("key", "sid", "season", "episode", "value"), ("Chiave", "Serie ID", "Stagione", "Episodio", "Titolo"), (200, 80, 80, 80, 300), ("w", "center", "center", "center", "w"))
        elif section_name == "EP_META_FIX":
            return (("key", "sid", "season", "episode", "desc", "durata", "poster"), ("Chiave", "Serie ID", "Stagione", "Episodio", "Descrizione", "Durata", "Poster"), (150, 60, 60, 60, 200, 60, 150), ("w", "center", "center", "center", "w", "center", "w"))
        elif section_name == "META_ALIAS":
            return (("key", "sid", "season", "episode", "alias_type", "alias_value"), ("Chiave", "Serie ID", "Stagione", "Episodio", "Tipo Alias", "Valore"), (150, 60, 60, 60, 100, 200), ("w", "center", "center", "center", "center", "w"))
        else:
            return (("key", "value"), ("Chiave", "Valore"), (400, 400), ("w", "w"))

    def _format_section_data(self, section_name: str, data_dict: dict):
        """Formatta i dati del dizionario per la visualizzazione nella treeview."""
        rows = []
        for key, value in data_dict.items():
            if section_name == "POSTER_FIX_SERIES":
                rows.append((str(key), str(value)))
            elif section_name == "POSTER_FIX_SEASON":
                if isinstance(key, tuple) and len(key) >= 2:
                    rows.append((str(key[0]), str(key[1]), "", str(value)))
                else:
                    rows.append((str(key), "", "", str(value)))
            elif section_name in ["POSTER_FIX_EPISODE", "TITLE_FIX"]:
                if isinstance(key, tuple) and len(key) >= 3:
                    rows.append((str(key[0]), str(key[1]), str(key[2]), "", str(value)))
                else:
                    rows.append((str(key), "", "", "", str(value)))
            elif section_name == "EP_META_FIX":
                if isinstance(key, tuple) and len(key) >= 3:
                    desc = value.get("descrizione", "") if isinstance(value, dict) else ""
                    durata = value.get("durata", "") if isinstance(value, dict) else ""
                    poster = value.get("poster_path", "") if isinstance(value, dict) else ""
                    rows.append((str(key[0]), str(key[1]), str(key[2]), "", desc[:50] + "..." if len(desc) > 50 else desc, durata, poster))
                else:
                    rows.append((str(key), "", "", "", "", "", ""))
            elif section_name == "META_ALIAS":
                if isinstance(key, tuple) and len(key) >= 3:
                    if isinstance(value, tuple) and len(value) >= 2:
                        if value[0] == "movie":
                            rows.append((str(key[0]), str(key[1]), str(key[2]), "", "Movie", str(value[1])))
                        else:
                            rows.append((str(key[0]), str(key[1]), str(key[2]), "", "Episode", str(value)))
                    else:
                        rows.append((str(key[0]), str(key[1]), str(key[2]), "", "Unknown", str(value)))
                else:
                    rows.append((str(key), "", "", "", "", str(value)))
            else:
                rows.append((str(key), str(value)))
        return sorted(rows, key=lambda r: r[0].lower())

    def _filter_items(self, items, pattern):
        """Filtra gli elementi in base al pattern di ricerca."""
        if not pattern:
            return items
        patt = pattern.lower().strip()
        return [row for row in items if any(patt in str(cell).lower() for cell in row)]


if __name__ == "__main__":
    App().mainloop()


