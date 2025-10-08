"""
TMDb Poster Fetcher - GUI

Funzionalità:
1) Inserisci un ID (movie o tv) e ottieni poster_path esattamente come
   facevi con Invoke-RestMethod in PowerShell.
2) Se scegli "TV" puoi opzionalmente ottenere il poster della stagione
   specificando il numero di stagione.
3) Puoi scegliere se l'ID è "movie" o "tv".
4) Viene mostrato il poster_path (es. /kAbc12345.jpg) e l'URL completo
   (https://image.tmdb.org/t/p/original<poster_path>).
5) Preview dell'immagine (richiede Pillow) e possibilità di salvarla.

Istruzioni rapide:
- Metti la tua API KEY TMDb nella variabile API_KEY qui sotto.
- Install: pip install requests pillow
- Esegui: python tmdb_poster_fetcher.py

"""

import requests
import io
import os
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from PIL import Image, ImageTk

# ---------- CONFIG -------------------------------------------------
# Incolla qui la tua API KEY TMDb (sostituisci la stringa se necessario)
API_KEY = "69ebc1982df917ee6acdb3ede8d56714"  # <- Metti qui la tua chiave se diversa
# ------------------------------------------------------------------

TMDB_BASE = "https://api.themoviedb.org/3"
IMAGE_BASE = "https://image.tmdb.org/t/p/original"  # puoi cambiare a /w500 etc.
LANG = "it-IT"


class TMDbPosterGUI(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("TMDb Poster Fetcher")
        self.geometry("760x520")
        self.resizable(False, False)

        self.create_widgets()
        self.current_image = None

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
        self.path_entry.grid(row=0, column=1, sticky=tk.W, padx=(6,0), pady=2)

        lbl_url = ttk.Label(res_frame, text="URL completo:")
        lbl_url.grid(row=1, column=0, sticky=tk.W)
        self.url_var = tk.StringVar()
        self.url_entry = ttk.Entry(res_frame, textvariable=self.url_var, state='readonly', width=60)
        self.url_entry.grid(row=1, column=1, sticky=tk.W, padx=(6,0), pady=2)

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

    def on_fetch(self):
        tmdb_id = self.id_entry.get().strip()
        if not tmdb_id.isdigit():
            messagebox.showerror("Errore", "Inserisci un ID numerico valido.")
            return

        typ = self.type_var.get()
        season = self.season_entry.get().strip()

        try:
            if typ == 'movie':
                poster_path = self.fetch_movie_poster(tmdb_id)
            else:
                if season:
                    if not season.isdigit():
                        messagebox.showerror("Errore", "Il numero di stagione deve essere numerico.")
                        return
                    poster_path = self.fetch_tv_season_poster(tmdb_id, season)
                else:
                    poster_path = self.fetch_tv_poster(tmdb_id)

            if poster_path:
                full_url = IMAGE_BASE + poster_path
                self.path_var.set(poster_path)
                self.url_var.set(full_url)
                self.display_image_from_url(full_url)
                self.save_btn.config(state=tk.NORMAL)
                self.open_btn.config(state=tk.NORMAL)
            else:
                self.path_var.set('None')
                self.url_var.set('N/D')
                self.clear_preview()
                self.save_btn.config(state=tk.DISABLED)
                self.open_btn.config(state=tk.DISABLED)
                messagebox.showinfo("Nessuna locandina", "Per questo ID non è disponibile alcuna locandina (poster_path = None).")

        except requests.RequestException as e:
            messagebox.showerror("Errore rete", f"Errore nella richiesta: {e}")

    # ---------------- TMDb API calls --------------------------------
    def fetch_movie_poster(self, movie_id: str):
        url = f"{TMDB_BASE}/movie/{movie_id}"
        params = {"api_key": API_KEY, "language": LANG}
        r = requests.get(url, params=params, timeout=10)
        r.raise_for_status()
        data = r.json()
        return data.get('poster_path')

    def fetch_tv_poster(self, tv_id: str):
        url = f"{TMDB_BASE}/tv/{tv_id}"
        params = {"api_key": API_KEY, "language": LANG}
        r = requests.get(url, params=params, timeout=10)
        r.raise_for_status()
        data = r.json()
        return data.get('poster_path')

    def fetch_tv_season_poster(self, tv_id: str, season_number: str):
        url = f"{TMDB_BASE}/tv/{tv_id}/season/{season_number}"
        params = {"api_key": API_KEY, "language": LANG}
        r = requests.get(url, params=params, timeout=10)
        # TMDb restituisce 404 se la stagione non esiste
        if r.status_code == 404:
            raise requests.RequestException(f"Stagione non trovata: {tv_id} stagione {season_number}")
        r.raise_for_status()
        data = r.json()
        return data.get('poster_path')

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
            messagebox.showerror('Errore', f'Impossibile salvare l immagine: {e}')

    def open_in_browser(self):
        url = self.url_var.get()
        if not url or url == 'N/D':
            return
        import webbrowser
        webbrowser.open(url)


if __name__ == '__main__':
    app = TMDbPosterGUI()
    app.mainloop()
