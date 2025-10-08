# tmdb_poster_fetcher.py - versione aggiornata con fallback e icona
import requests
import io
import os
import sys
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from PIL import Image, ImageTk

# ---------- CONFIG -------------------------------------------------
API_KEY = "69ebc1982df917ee6acdb3ede8d56714"
TMDB_BASE = "https://api.themoviedb.org/3"
IMAGE_BASE = "https://image.tmdb.org/t/p/original"
LANG = "it-IT"
# ------------------------------------------------------------------

class TMDbPosterGUI(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("TMDb Poster Fetcher")
        self.geometry("760x520")
        self.resizable(False, False)
        self.center_window()
        self.load_icon()
        self.create_widgets()
        self.current_image = None

    def load_icon(self):
        """Carica MasFlix.ico se presente nella stessa cartella dello script."""
        try:
            base = os.path.dirname(os.path.abspath(__file__))
        except NameError:
            base = os.getcwd()
        icon_path = os.path.join(base, "MasFlix.ico")
        if os.path.exists(icon_path):
            try:
                # Windows-friendly
                self.iconbitmap(icon_path)
            except Exception:
                # fallback cross-platform using PhotoImage (richiede .png). Se hai .ico e non funziona, ignoriamo.
                try:
                    img = tk.PhotoImage(file=icon_path)
                    self.wm_iconphoto(True, img)
                except Exception:
                    pass
        # se non esiste l'icona non succede nulla (nessun crash)

    def center_window(self):
        """Centra la finestra al centro dello schermo"""
        self.update_idletasks()
        width = self.winfo_width()
        height = self.winfo_height()
        screen_width = self.winfo_screenwidth()
        screen_height = self.winfo_screenheight()
        x = (screen_width - width) // 2
        y = (screen_height - height) // 2
        self.geometry(f"+{max(0, x)}+{max(0, y)}")

    def create_widgets(self):
        frm = ttk.Frame(self, padding=10)
        frm.pack(fill=tk.BOTH, expand=True)

        top = ttk.Frame(frm)
        top.pack(fill=tk.X)

        ttk.Label(top, text="ID TMDb:").grid(row=0, column=0, sticky=tk.W, padx=(0,6))
        self.id_entry = ttk.Entry(top, width=20)
        self.id_entry.grid(row=0, column=1, sticky=tk.W)

        self.type_var = tk.StringVar(value="movie")
        ttk.Radiobutton(top, text="Movie", variable=self.type_var, value="movie").grid(row=0, column=2, padx=8)
        ttk.Radiobutton(top, text="TV", variable=self.type_var, value="tv").grid(row=0, column=3, padx=8)

        ttk.Label(top, text="Stagione (solo TV, opz.):").grid(row=0, column=4, sticky=tk.W, padx=(12,6))
        self.season_entry = ttk.Entry(top, width=6)
        self.season_entry.grid(row=0, column=5, sticky=tk.W)

        fetch_btn = ttk.Button(top, text="Fetch Poster", command=self.on_fetch)
        fetch_btn.grid(row=0, column=6, padx=(12,0))

        # Results area
        res_frame = ttk.LabelFrame(frm, text="Risultato", padding=8)
        res_frame.pack(fill=tk.BOTH, expand=True, pady=(10,0))

        lbl_path = ttk.Label(res_frame, text="poster_path:")
        lbl_path.grid(row=0, column=0, sticky=tk.W)
        self.path_var = tk.StringVar()
        self.path_entry = ttk.Entry(res_frame, textvariable=self.path_var, state='readonly', width=60)
        self.path_entry.grid(row=0, column=1, sticky=tk.W, padx=(6,6), pady=2)
        copy_path_btn = ttk.Button(res_frame, text="Copia", command=self.copy_poster_path)
        copy_path_btn.grid(row=0, column=2, sticky=tk.W)

        lbl_url = ttk.Label(res_frame, text="URL completo:")
        lbl_url.grid(row=1, column=0, sticky=tk.W)
        self.url_var = tk.StringVar()
        self.url_entry = ttk.Entry(res_frame, textvariable=self.url_var, state='readonly', width=60)
        self.url_entry.grid(row=1, column=1, sticky=tk.W, padx=(6,6), pady=2)
        copy_url_btn = ttk.Button(res_frame, text="Copia", command=self.copy_full_url)
        copy_url_btn.grid(row=1, column=2, sticky=tk.W)

        # Image preview + save
        preview_frame = ttk.Frame(res_frame)
        preview_frame.grid(row=2, column=0, columnspan=2, pady=(8,0))

        self.canvas = tk.Canvas(preview_frame, width=300, height=420, bg="#222")
        self.canvas.pack(side=tk.LEFT, padx=(0,8))

        right_controls = ttk.Frame(preview_frame)
        right_controls.pack(side=tk.LEFT, fill=tk.Y)

        self.save_btn = ttk.Button(right_controls, text="Salva immagine...", command=self.save_image, state=tk.DISABLED)
        self.save_btn.pack(anchor=tk.NW, pady=(6,0))

        self.open_btn = ttk.Button(right_controls, text="Apri immagine in browser", command=self.open_in_browser, state=tk.DISABLED)
        self.open_btn.pack(anchor=tk.NW, pady=(6,0))

        help_text = ("Note:\n- Se poster_path è None, non è disponibile alcuna locandina.\n"
                     "- Season poster è separato dal poster della serie.\n"
                     "- L'endpoint usa la lingua it-IT se disponibile.")
        help_lbl = ttk.Label(right_controls, text=help_text)
        help_lbl.pack(anchor=tk.NW, pady=(12,0))
    def copy_poster_path(self):
        try:
            val = self.path_var.get()
            if not val:
                val = ''
            self.clipboard_clear()
            self.clipboard_append(val)
            self.update()  # richiede Tk per mantenere il contenuto negli appunti
        except Exception:
            pass

    def copy_full_url(self):
        try:
            val = self.url_var.get()
            if not val:
                val = ''
            self.clipboard_clear()
            self.clipboard_append(val)
            self.update()
        except Exception:
            pass

    def on_fetch(self):
        tmdb_id = self.id_entry.get().strip()
        if not tmdb_id.isdigit():
            messagebox.showerror("Errore", "Inserisci un ID numerico valido.")
            return

        typ = self.type_var.get()
        season = self.season_entry.get().strip()

        try:
            # Prima prova l'endpoint scelto dall'utente
            if typ == 'movie':
                poster_path, code = self.fetch_movie_poster(tmdb_id)
                if code == 404:
                    # fallback: prova come TV
                    poster_path, code = self.fetch_tv_fallback(tmdb_id, season)
                    source = 'tv (fallback)'
                else:
                    source = 'movie'
            else:  # typ == 'tv'
                if season:
                    poster_path, code = self.fetch_tv_season_poster(tmdb_id, season)
                    source = f'tv season {season}'
                else:
                    poster_path, code = self.fetch_tv_poster(tmdb_id)
                    if code == 404:
                        # fallback: prova come movie
                        poster_path, mcode = self.fetch_movie_poster(tmdb_id)
                        if mcode == 200:
                            code = mcode
                            source = 'movie (fallback)'
                        else:
                            source = 'tv'
                    else:
                        source = 'tv'

            if poster_path:
                full_url = IMAGE_BASE + poster_path
                self.path_var.set(poster_path)
                self.url_var.set(full_url)
                self.display_image_from_url(full_url)
                self.save_btn.config(state=tk.NORMAL)
                self.open_btn.config(state=tk.NORMAL)
                messagebox.showinfo("OK", f"Poster ottenuto da: {source}")
            else:
                if code == 404:
                    # ID non trovato su entrambi gli endpoint
                    self.path_var.set('None')
                    self.url_var.set('N/D')
                    self.clear_preview()
                    self.save_btn.config(state=tk.DISABLED)
                    self.open_btn.config(state=tk.DISABLED)
                    messagebox.showinfo("Non trovato", f"L'ID {tmdb_id} non esiste come {typ} né come fallback.")
                else:
                    # risposta valida ma poster_path mancante
                    self.path_var.set('None')
                    self.url_var.set('N/D')
                    self.clear_preview()
                    self.save_btn.config(state=tk.DISABLED)
                    self.open_btn.config(state=tk.DISABLED)
                    messagebox.showinfo("Nessuna locandina", "Per questo ID non è disponibile alcuna locandina (poster_path = None).")

        except requests.RequestException as e:
            messagebox.showerror("Errore rete", f"Errore nella richiesta: {e}")

    # ---------------- TMDb API calls (ritornano poster_path, status_code) ----------------
    def fetch_movie_poster(self, movie_id: str):
        url = f"{TMDB_BASE}/movie/{movie_id}"
        params = {"api_key": API_KEY, "language": LANG}
        r = requests.get(url, params=params, timeout=10)
        if r.status_code == 200:
            data = r.json()
            return data.get('poster_path'), 200
        else:
            return None, r.status_code

    def fetch_tv_poster(self, tv_id: str):
        url = f"{TMDB_BASE}/tv/{tv_id}"
        params = {"api_key": API_KEY, "language": LANG}
        r = requests.get(url, params=params, timeout=10)
        if r.status_code == 200:
            data = r.json()
            return data.get('poster_path'), 200
        else:
            return None, r.status_code

    def fetch_tv_season_poster(self, tv_id: str, season_number: str):
        url = f"{TMDB_BASE}/tv/{tv_id}/season/{season_number}"
        params = {"api_key": API_KEY, "language": LANG}
        r = requests.get(url, params=params, timeout=10)
        if r.status_code == 200:
            data = r.json()
            return data.get('poster_path'), 200
        else:
            return None, r.status_code

    def fetch_tv_fallback(self, tv_id: str, season: str):
        # chiamata intelligente: se c'è una season richiesta, proviamo quella prima
        if season:
            poster, code = self.fetch_tv_season_poster(tv_id, season)
            if code == 200:
                return poster, code
        return self.fetch_tv_poster(tv_id)

    # ---------------- Image handling --------------------------------
    def display_image_from_url(self, url: str):
        try:
            r = requests.get(url, timeout=15)
            r.raise_for_status()
            img_data = r.content
            pil = Image.open(io.BytesIO(img_data))
            pil.thumbnail((300, 420), Image.Resampling.LANCZOS)
            self.current_image = ImageTk.PhotoImage(pil)
            self.canvas.delete("all")
            self.canvas.create_image(150, 210, image=self.current_image)
        except Exception as e:
            self.clear_preview()
            messagebox.showwarning("Immagine", f"Impossibile caricare l'immagine: {e}")

    def clear_preview(self):
        self.canvas.delete("all")
        self.current_image = None

    def save_image(self):
        url = self.url_var.get()
        if not url or url == 'N/D':
            return
        f = filedialog.asksaveasfilename(defaultextension='.jpg', filetypes=[('JPEG','*.jpg'),('PNG','*.png')])
        if not f:
            return
        try:
            r = requests.get(url, timeout=15)
            r.raise_for_status()
            with open(f, 'wb') as fh:
                fh.write(r.content)
            messagebox.showinfo('Salvato', f'Immagine salvata in: {f}')
        except Exception as e:
            messagebox.showerror('Errore', f'Impossibile salvare l\'immagine: {e}')

    def open_in_browser(self):
        url = self.url_var.get()
        if not url or url == 'N/D':
            return
        import webbrowser
        webbrowser.open(url)

if __name__ == '__main__':
    app = TMDbPosterGUI()
    app.mainloop()
