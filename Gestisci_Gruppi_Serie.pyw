# Gruppi_serie.py
import os, sys, json, re, subprocess, tkinter as tk
from tkinter import ttk, messagebox
import shutil




def _load_franchise_keys(json_path: str) -> list[str]:
    """Ritorna la lista ordinata delle chiavi (contenitori) da franchise_series.json."""
    with open(json_path, "r", encoding="utf-8") as f:
        data = json.load(f) or {}
    # Le chiavi sono i nomi delle cartelle contenitore, es. "Star Trek", "Stargate"
    # Esempio struttura: {"Star Trek": "Star Trek", "Stargate": "Stargate"} 
    # (vedi tuo file franchise_series.json) 
    keys = list(data.keys())
    # Ordine alfabetico case-insensitive, ma tieni l’ordine “umano”: prima Star Trek, Stargate se presenti
    preferred = ["Star Trek", "Stargate"]
    keys = sorted(keys, key=lambda k: (k.lower() not in {p.lower() for p in preferred}, k.lower()))
    return keys

def _sync_containers_into_cataloga(containers: list[str], cataloga_path: str) -> bool:
    """
    Aggiorna il blocco CONTAINER_FOLDERS in cataloga_Serie.py.
    Ritorna True se il file è stato modificato, False se era già allineato.
    """
    if not os.path.isfile(cataloga_path):
        raise FileNotFoundError(f"cataloga_Serie.py non trovato: {cataloga_path}")

    with open(cataloga_path, "r", encoding="utf-8") as f:
        src = f.read()

    start_marker = "# >>> CONTENITORI"
    end_marker   = "# <<<"
    start_idx = src.find(start_marker)
    end_idx   = src.find(end_marker, start_idx + 1)
    if start_idx == -1 or end_idx == -1:
        raise RuntimeError("Blocchi marcatori CONTENITORI non trovati in cataloga_Serie.py")

    # normalizza/unique case-insensitive
    unique, seen = [], set()
    for c in containers:
        if c:
            key = c.strip()
            lk = key.lower()
            if lk and lk not in seen:
                seen.add(lk)
                unique.append(key)

    list_literal = ", ".join([f"\"{c}\"" for c in unique])
    new_block = (
        f"{start_marker}: cartelle da appiattire (es. Star Trek, Stargate)\n"
        f"CONTAINER_FOLDERS = [{list_literal}]\n"
        f"_CONTAINERS_LC = {{c.lower() for c in CONTAINER_FOLDERS}}\n"
        f"{end_marker}"
    )

    new_src = src[:start_idx] + new_block + src[end_idx + len(end_marker):]

    if new_src == src:
        return False  # niente da scrivere

    with open(cataloga_path, "w", encoding="utf-8") as f:
        f.write(new_src)
    return True



# --- utilità percorso/icone/centratura ---
def risorsa_locale(percorso_relativo):
    # Se è un EXE (PyInstaller), usa la cartella dell'eseguibile
    if getattr(sys, "frozen", False):
        base_path = os.path.dirname(sys.executable)
    else:
        # In esecuzione da .py/.pyw: usa la cartella del file
        base_path = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base_path, percorso_relativo)

JSON_PATH = risorsa_locale("franchise_series.json")  # ← file usato da MasFlix per le SERIE
ICO_PATH  = risorsa_locale("MasFlix.ico")

def center_on_screen(win, w=420, h=340):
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

def _site_packages_dir() -> str:
    """
    Prova a dedurre la cartella site-packages della Python usata per lanciare l'app.
    Esempio: C:\\Users\\MaSsI\\AppData\\Local\\Programs\\Python\\Python313\\Lib\\site-packages
    """
    py_dir = os.path.dirname(sys.executable)  # ...\Python313
    sp = os.path.join(py_dir, "Lib", "site-packages")
    return sp

def _build_pyinstaller_cmd(base_dir: str) -> list[str]:
    """
    Costruisce il comando PyInstaller con gli stessi parametri che hai indicato,
    ma in modo robusto (path dinamici). Ritorna la lista di argomenti per subprocess.
    """
    # Individua pyinstaller: prima "pyinstaller" nel PATH, altrimenti usa "python -m PyInstaller"
    pyinstaller_exe = shutil.which("pyinstaller")
    if pyinstaller_exe:
        cmd = [pyinstaller_exe]
    else:
        cmd = [sys.executable, "-m", "PyInstaller"]

    # site-packages dinamico (fallback al percorso che mi hai dato)
    sp = _site_packages_dir()
    bf_data = os.path.join(sp, "babelfish", "data")
    guessit_cfg = os.path.join(sp, "guessit", "config")
    guessit_data = os.path.join(sp, "guessit", "data")

    # Se non esistono (ambiente diverso), prova il percorso fisso fornito
    if not os.path.isdir(bf_data):
        bf_data = r"Python313\Lib\site-packages\babelfish\data"
    if not os.path.isdir(guessit_cfg):
        guessit_cfg = r"Python313\Lib\site-packages\guessit\config"
    if not os.path.isdir(guessit_data):
        guessit_data = r"Python313\Lib\site-packages\guessit\data"

    # File da compilare e risorse
    ico = ICO_PATH  # già risolto localmente
    target_py = os.path.join(base_dir, "cataloga_Serie.py")

    # Lavoriamo in cartelle locali per non sporcare altrove
    workpath = os.path.join(base_dir, "_build_tmp")
    specpath = base_dir
    distpath = base_dir

    # Comando (equivalente al tuo, con qualche opz. in più per pulizia e non chiedere conferme)
    cmd += [
        "--onefile",
        "--distpath", distpath,
        "--console",
        "--noconfirm",
        "--clean",
        "--workpath", workpath,
        "--specpath", specpath,
        "--add-data", f"{bf_data};babelfish\\data",
        "--add-data", f"{guessit_cfg};guessit\\config",
        "--add-data", f"{guessit_data};guessit\\data",
        "--hidden-import=babelfish.converters.alpha2",
        "--hidden-import=babelfish.converters.alpha3b",
        "--hidden-import=babelfish.converters.alpha3t",
        "--hidden-import=babelfish.converters.countryname",
        "--hidden-import=babelfish.converters.name",
        "--hidden-import=babelfish.converters.opensubtitles",
        "--hidden-import=babelfish.converters.scope",
        "--hidden-import=babelfish.converters.type",
        "--icon", ico,
        target_py,
    ]
    return cmd
    

def _run_pyinstaller_in_powershell(base_dir: str):
    """
    Apri UNA finestra di PowerShell con output live di PyInstaller.
    Usa il call operator & per evitare che --onefile & co. vengano interpretati da PS.
    """
    sp = _site_packages_dir()
    bf_data      = os.path.join(sp, "babelfish", "data")
    guessit_cfg  = os.path.join(sp, "guessit", "config")
    guessit_data = os.path.join(sp, "guessit", "data")
    if not os.path.isdir(bf_data):
        bf_data = r"Python313\Lib\site-packages\babelfish\data"
    if not os.path.isdir(guessit_cfg):
        guessit_cfg = r"Python313\Lib\site-packages\guessit\config"
    if not os.path.isdir(guessit_data):
        guessit_data = r"Python313\Lib\site-packages\guessit\data"

    ico = ICO_PATH
    ico_arg = f"--icon '{ico}'" if os.path.isfile(ico) else ""
    target_py = os.path.join(base_dir, "cataloga_Serie.py")

    # Argomenti PyInstaller (come stringa). NOTA: uso apici singoli per i path.
    args = " ".join([
        "--onefile",
        "--distpath '.'",
        "--console",
        "--noconfirm",
        "--clean",
        "--workpath '_build_tmp'",
        "--specpath '.'",
        f"--add-data '{bf_data};babelfish\\data'",
        f"--add-data '{guessit_cfg};guessit\\config'",
        f"--add-data '{guessit_data};guessit\\data'",
        "--hidden-import=babelfish.converters.alpha2",
        "--hidden-import=babelfish.converters.alpha3b",
        "--hidden-import=babelfish.converters.alpha3t",
        "--hidden-import=babelfish.converters.countryname",
        "--hidden-import=babelfish.converters.name",
        "--hidden-import=babelfish.converters.opensubtitles",
        "--hidden-import=babelfish.converters.scope",
        "--hidden-import=babelfish.converters.type",
        ico_arg,
        "--name 'Cataloga_Serie'",
        f"'{target_py}'",
    ])

    # Se esiste pyinstaller nel PATH, usa quello; altrimenti python -m PyInstaller
    pyinstaller_exe = shutil.which("pyinstaller")
    if pyinstaller_exe:
        # & 'C:\...\pyinstaller.exe' --onefile ...
        run_line = f"& '{pyinstaller_exe}' {args}"
    else:
        # & 'C:\...\python.exe' -m PyInstaller --onefile ...
        run_line = f"& '{sys.executable}' -m PyInstaller {args}"

    # Script PowerShell: imposta titolo, esegui comando con call operator &
    ps_script = (
        "$Host.UI.RawUI.WindowTitle = 'Compilazione Cataloga_Serie'; "
        + run_line
    )

    # Apri UNA nuova console PowerShell con output live (-NoExit = resta aperta)
    creationflags = getattr(subprocess, "CREATE_NEW_CONSOLE", 0) if os.name == "nt" else 0
    subprocess.Popen(
        ["powershell.exe", "-NoProfile", "-Command", ps_script],
        cwd=base_dir,
        creationflags=creationflags
    )



def _compile_cataloga(py_dirty: bool, parent_win=None) -> None:
    """
    Se py_dirty è True:
      - elimina l'EXE precedente (se presente),
      - avvia PyInstaller in THREAD con stdout/stderr in streaming,
      - mostra una finestrella con il log live,
      - chiude la finestrella alla fine (o lascia un bottone 'Apri cartella').
    Non blocca la GUI principale.
    """
    if not py_dirty:
        return

    base_dir = os.path.dirname(JSON_PATH)
    exe_path = os.path.join(base_dir, "Cataloga_Serie.exe")
    log_path = os.path.join(base_dir, "compile_series.log")
    tmp_build = os.path.join(base_dir, "_build_tmp")

    # 1) Rimuovi EXE precedente se possibile (senza bloccare)
    try:
        if os.path.isfile(exe_path):
            os.remove(exe_path)
    except Exception as e:
        print(f"[COMPILA] Non riesco a cancellare l'EXE precedente: {e}")

    # 2) Prepara comando
    cmd = _build_pyinstaller_cmd(base_dir)

    # 3) UI: finestra log live
    win = tk.Toplevel(parent_win) if parent_win else tk.Tk()
    win.title("Compilazione Cataloga_Serie — PyInstaller (live)")
    win.geometry("760x420")
    try:
        win.iconbitmap(ICO_PATH)
    except Exception:
        pass

    frm = ttk.Frame(win); frm.pack(fill="both", expand=True, padx=8, pady=8)
    txt = tk.Text(frm, wrap="none", height=20)
    txt.pack(side="left", fill="both", expand=True)
    sb = ttk.Scrollbar(frm, orient="vertical", command=txt.yview)
    sb.pack(side="right", fill="y")
    txt.configure(yscrollcommand=sb.set)
    txt.insert("end", "[COMPILA] Avvio PyInstaller...\n")
    txt.see("end")

    btns = ttk.Frame(win); btns.pack(fill="x", padx=8, pady=(6, 0))
    btn_open = ttk.Button(btns, text="Apri cartella", state="disabled",
                          command=lambda: os.startfile(base_dir))
    btn_open.pack(side="left")
    btn_close = ttk.Button(btns, text="Chiudi", state="disabled",
                           command=win.destroy)
    btn_close.pack(side="right")

    # 4) Coda per righe di output dal thread
    q = queue.Queue()

    def reader_thread():
        # Redirigo anche su file per storicizzare
        with open(log_path, "w", encoding="utf-8", errors="ignore") as lf:
            try:
                proc = subprocess.Popen(
                    cmd,
                    cwd=base_dir,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    shell=False
                )
            except Exception as e:
                q.put(f"[ERRORE] Lancio PyInstaller fallito: {e}\n")
                q.put("__DONE__")
                return

            for raw in proc.stdout:
                try:
                    line = raw.decode("utf-8", errors="replace")
                except Exception:
                    line = str(raw)
                lf.write(line)
                lf.flush()
                q.put(line)

            rc = proc.wait()
            if rc == 0 and os.path.isfile(exe_path):
                q.put("\n[COMPILA] OK — Cataloga_Serie.exe generato.\n")
            else:
                q.put(f"\n[COMPILA] Fallita (codice {rc}). Vedi log: {log_path}\n")
            # Pulizia build tmp (facoltativa)
            try:
                if os.path.isdir(tmp_build):
                    shutil.rmtree(tmp_build, ignore_errors=True)
            except Exception:
                pass
            q.put("__DONE__")

    def pump_queue():
        try:
            while True:
                msg = q.get_nowait()
                if msg == "__DONE__":
                    btn_open.config(state="normal")
                    btn_close.config(state="normal")
                    txt.insert("end", "\n[COMPILA] Fine.\n")
                    txt.see("end")
                    return  # smetti di ripianificare
                else:
                    txt.insert("end", msg)
                    txt.see("end")
        except queue.Empty:
            pass
        # continua a controllare
        win.after(60, pump_queue)

    threading.Thread(target=reader_thread, daemon=True).start()
    pump_queue()




# --- app ---
class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self._py_dirty = False
        self.protocol("WM_DELETE_WINDOW", self.on_close)


        self.title("Gruppi Serie (franchise)")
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
        ttk.Button(btns, text="Chiudi", command=self.on_close).pack(side="right")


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
        # Dopo aver scritto franchise_series.json
        try:
            json_path = JSON_PATH
            cataloga_path = os.path.join(os.path.dirname(JSON_PATH), "cataloga_Serie.py")

            containers = _load_franchise_keys(json_path)
            changed = _sync_containers_into_cataloga(containers, cataloga_path)
            if changed:
                self._py_dirty = True
                print(f"[SYNC] Aggiornato {cataloga_path} con {len(containers)} contenitori.")
            else:
                print("[SYNC] Nessuna modifica al file cataloga_Serie.py")

            # opzionale: feedback
            # print(f"Sincronizzati CONTAINER_FOLDERS: {containers}")
        except Exception as e:
            # non bloccare la UI se fallisce la sync
            print(f"[WARN] Sync CONTAINER_FOLDERS fallita: {e}")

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
            # Dopo aver scritto franchise_series.json
            try:
                #base_dir = os.path.dirname(os.path.abspath(__file__))
                #json_path = os.path.join(base_dir, "franchise_series.json")
                #cataloga_path = os.path.join(base_dir, "cataloga_Serie.py")  # se sta altrove, metti il percorso giusto
                # Usa il JSON reale che hai appena scritto (gestisce anche il caso EXE)
                json_path = JSON_PATH
                cataloga_path = os.path.join(os.path.dirname(JSON_PATH), "cataloga_Serie.py")

                containers = _load_franchise_keys(json_path)
                changed = _sync_containers_into_cataloga(containers, cataloga_path)
                if changed:
                    self._py_dirty = True
                    print(f"[SYNC] Aggiornato {cataloga_path} con {len(containers)} contenitori.")
                else:
                    print("[SYNC] Nessuna modifica al file cataloga_Serie.py")

            except Exception as e:
                print(f"[WARN] Sync CONTAINER_FOLDERS fallita: {e}")

            self.refresh_tree()
            
    def on_close(self):
        try:
            if getattr(self, "_py_dirty", False):
                base_dir = os.path.dirname(JSON_PATH)
                exe_path = os.path.join(base_dir, "Cataloga_Serie.exe")
                try:
                    if os.path.isfile(exe_path):
                        os.remove(exe_path)
                except Exception as e:
                    print(f"[COMPILA] Non riesco a cancellare l'EXE precedente: {e}")

                _run_pyinstaller_in_powershell(base_dir)
        except Exception as e:
            print(f"[WARN] Compilazione automatica: {e}")
        finally:
            # chiudi SUBITO l’app (lo stream lo vedi in PowerShell)
            try:
                self.destroy()
            except Exception:
                pass







if __name__ == "__main__":
    App().mainloop()
