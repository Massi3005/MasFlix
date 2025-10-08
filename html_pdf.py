# html_pdf.py
import os, sys, json, argparse, webbrowser, subprocess
import tkinter as tk
from tkinter import ttk, messagebox
from pathlib import Path

def cartella_output() -> str:
    # Se l’installer ti passa una cartella via env, usala
    env = os.getenv("MASFLIX_OUTPUT_DIR")
    if env:
        try:
            Path(env).mkdir(parents=True, exist_ok=True)
            return env
        except Exception:
            pass

    # Se l'app è "frozen" (exe installato), salva in Documenti\MasFlix\Output
    if getattr(sys, "frozen", False):
        base = Path(os.path.expanduser("~")) / "Documenti" / "MasFlix" / "Catalogo"
        base.mkdir(parents=True, exist_ok=True)
        return str(base)

    # In sviluppo (script .py), salva accanto allo script
    return os.path.dirname(os.path.abspath(__file__))

# Fissa la CWD alla cartella dello script/exe (utile quando lanci da altri processi)
try:
    os.chdir(os.path.dirname(sys.executable) if getattr(sys, "frozen", False)
             else os.path.dirname(os.path.abspath(__file__)))
except Exception:
    pass


def apri_output(html_path=None, pdf_path=None, apri_cartella=True):
    # Apri i file se esistono
    for p in (html_path, pdf_path):
        if p and os.path.exists(p):
            try:
                os.startfile(p)  # Windows: usa l'associazione predefinita
            except Exception:
                try:
                    webbrowser.open(Path(p).resolve().as_uri())  # fallback robusto
                except Exception:
                    pass

    # Apri la cartella (sempre, o solo se richiesto)
    if apri_cartella:
        base = None
        if html_path:
            base = os.path.dirname(html_path)
        elif pdf_path:
            base = os.path.dirname(pdf_path)

        if base and os.path.isdir(base):
            try:
                os.startfile(base)  # Apre Esplora File sulla cartella
            except Exception:
                try:
                    subprocess.Popen(["explorer", base])
                except Exception:
                    pass

# --- try: ReportLab per PDF (opzionale) ---
_HAS_RL = True
try:
    from reportlab.lib.pagesizes import A4
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import mm
except Exception:
    _HAS_RL = False

# ---------- Utility path ----------
def risorsa_locale(percorso_relativo: str) -> str:
    # Quando è "frozen" (onefile/onedir), prendo la cartella dell'eseguibile.
    # Quando è sorgente, prendo la cartella del .pyw.
    base = os.path.dirname(sys.executable) if getattr(sys, "frozen", False) \
           else os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base, percorso_relativo)


# ---------- Lettura cataloghi ----------
def load_json(path):
    if not os.path.exists(path):
        return []
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)

def carica_catalogo(tipo: str):
    if tipo == "Film":
        return load_json(risorsa_locale("catalogo_film.json"))
    if tipo == "Serie":
        return load_json(risorsa_locale("catalogo_serie.json"))
    return []

# ---------- Classificazione (stessa logica di MasFlix) ----------
def extract_genres(it):
    out = []
    for key in ("generi", "genere", "genres"):
        if key in it:
            v = it.get(key)
            if isinstance(v, str):
                out += [s.strip() for s in v.split(",") if s.strip()]
            elif isinstance(v, list):
                out += [str(x) for x in v if x]
    v = it.get("tmdb_genres") or it.get("tmdb_genre_names")
    if isinstance(v, list):
        for g in v:
            if isinstance(g, dict) and "name" in g:
                out.append(str(g["name"]))
            elif isinstance(g, str):
                out.append(g)
    ids = it.get("genre_ids") or it.get("tmdb_genre_ids")
    if isinstance(ids, list):
        for gid in ids:
            try:
                gid = int(gid)
            except Exception:
                continue
            if gid == 16:
                out.append("Animazione")
    return list(dict.fromkeys(out))

def is_anime_item(item):
    needles = ("anime", "animazione", "animation", "cartoon")
    for K in ("tipo", "category", "categoria", "formato"):
        v = str(item.get(K, "")).lower()
        if any(n in v for n in needles):
            return True
    for g in extract_genres(item):
        gl = g.lower()
        if any(n in gl for n in needles):
            return True
    ids = item.get("genre_ids") or item.get("tmdb_genre_ids")
    if isinstance(ids, list):
        try:
            if 16 in [int(x) for x in ids]:
                return True
        except Exception:
            pass
    for g in item.get("tmdb_genres", []):
        if isinstance(g, dict) and (g.get("id") == 16 or str(g.get("name", "")).lower() in ("animation","animazione","anime")):
            return True
    return False

def stagione_e_special(st):
    """Ritorna (numero_stagione:int|None, è_special:bool)"""
    num = st.get("numero")
    try:
        num = int(num)
    except Exception:
        num = None
    return num, (num == 0)

def conta_stagioni(item, include_specials=False):
    # priorità: lista 'stagioni'
    stagioni = item.get("stagioni", [])
    if isinstance(stagioni, list) and stagioni:
        count = 0
        for st in stagioni:
            num, is_special = stagione_e_special(st)
            if num is None:
                continue
            if is_special and not include_specials:
                continue
            count += 1
        return count
    # fallback: eventuale campo 'numero_stagioni'
    for key in ("numero_stagioni", "seasons_count", "n_stagioni"):
        if key in item:
            try:
                n = int(item.get(key))
                if not include_specials and n > 0:
                    return n  # impossibile separare special qui
                return n
            except Exception:
                pass
    return 0

# ---------- Raccolta dati ----------
def carica_dati(mode: str, include_specials: bool):
    """
    mode: 'all' | 'film' | 'serie'
    Ritorna dict con chiavi per sezioni:
      'film': [items...]
      'serie': [items...]
      'anime': [items...]
    """
    out = {"film": [], "serie": [], "anime": []}

    if mode in ("all", "film"):
        films = carica_catalogo("Film")
        out["film"] = sorted(films, key=lambda x: str(x.get("titolo","")).lower())

    if mode in ("all", "serie"):
        serie = carica_catalogo("Serie")
        norm = [s for s in serie if not is_anime_item(s)]
        anime = [s for s in serie if is_anime_item(s)]
        out["serie"] = sorted(norm, key=lambda x: str(x.get("titolo","")).lower())
        out["anime"] = sorted(anime, key=lambda x: str(x.get("titolo","")).lower())

    # Precalcola info utili (n_stagioni ecc.)
    for group in ("serie", "anime"):
        for it in out[group]:
            it["_n_stagioni"] = conta_stagioni(it, include_specials=include_specials)

    return out

# ---------- Generazione PDF ----------
def make_pdf(output_path: str, dati: dict):
    if not _HAS_RL:
        return False, "ReportLab non disponibile: salto il PDF."

    styles = getSampleStyleSheet()
    title = ParagraphStyle("SectionHeader",
                           parent=styles["Heading1"],
                           spaceAfter=6,
                           spaceBefore=12)
    normal = ParagraphStyle("NormalItem",
                            parent=styles["Normal"],
                            fontSize=10,
                            leading=14,
                            spaceAfter=2)

    story = []

    def add_sezione(nome, items, is_series=False):
        if not items:
            return
        story.append(Paragraph(nome, title))
        story.append(Spacer(1, 2*mm))
        for it in items:
            titolo = it.get("titolo", "Senza titolo")
            if is_series:
                n = it.get("_n_stagioni", 0)
                suffix = f" — {n} stagione" + ("" if n == 1 else "i")
                txt = f"{titolo}{suffix}"
            else:
                txt = titolo
            story.append(Paragraph(txt, normal))
        story.append(Spacer(1, 4*mm))

    doc = SimpleDocTemplate(
        output_path,
        pagesize=A4,
        leftMargin=18*mm, rightMargin=18*mm,
        topMargin=15*mm, bottomMargin=15*mm,
        title="Catalogo MasFlix"
    )

    # Ordine sezioni: Film / Serie TV / Anime (solo se presenti)
    add_sezione("Film",  dati.get("film", []), is_series=False)
    add_sezione("Serie TV", dati.get("serie", []), is_series=True)
    add_sezione("Anime", dati.get("anime", []), is_series=True)

    try:
        doc.build(story)
        return True, "PDF creato."
    except Exception as e:
        return False, f"Errore PDF: {e}"

# ---------- Generazione HTML ----------
def escape_html(s):
    if s is None:
        return ""
    return (str(s)
            .replace("&","&amp;")
            .replace("<","&lt;")
            .replace(">","&gt;")
            .replace('"',"&quot;")
            .replace("'","&#39;"))

def item_details_html(it, is_series=False):
    # Campi extra (tutti opzionali)
    titolo = escape_html(it.get("titolo","Senza titolo"))
    anno = escape_html(it.get("anno",""))
    generi = it.get("generi") or []
    if isinstance(generi, list):
        generi_str = ", ".join([escape_html(g) for g in generi])
    else:
        generi_str = escape_html(generi)
    attori = it.get("attori") or []
    if isinstance(attori, list):
        attori_str = ", ".join([escape_html(a) for a in attori[:10]])
    else:
        attori_str = escape_html(attori)
    durata = escape_html(it.get("durata",""))
    voto = escape_html(it.get("voto",""))
    descr = escape_html(it.get("descrizione",""))
    url = it.get("url") or ""
    nstag = it.get("_n_stagioni", 0) if is_series else None

    parts = []
    if anno: parts.append(f"<div><b>Anno:</b> {anno}</div>")
    if generi_str: parts.append(f"<div><b>Genere:</b> {generi_str}</div>")
    if attori_str: parts.append(f"<div><b>Cast:</b> {attori_str}</div>")
    if durata and not is_series: parts.append(f"<div><b>Durata:</b> {durata} min</div>")
    if nstag is not None: parts.append(f"<div><b>Stagioni:</b> {nstag}</div>")
    if voto: parts.append(f"<div><b>Voto:</b> {voto}/10</div>")
    if url: parts.append(f'<div><b>Link:</b> <a href="{escape_html(url)}" target="_blank" rel="noopener">TMDb</a></div>')
    if descr: parts.append(f"<div class='descr'>{descr}</div>")
    if not parts:
        parts.append("<div><i>Nessun dettaglio disponibile.</i></div>")
    return "\n".join(parts)

def split_columns(items):
    left, right = [], []
    for i, it in enumerate(items):
        (left if i % 2 == 0 else right).append(it)
    return left, right

def make_html(output_path: str, dati: dict):
    # CSS + JS minimal, layout 2 colonne, toggle al click
    css = """
    body { font-family: system-ui, -apple-system, Segoe UI, Roboto, Arial, sans-serif; margin: 20px; }
    h1 { font-size: 22px; margin: 0 0 12px; }
    h2 { margin: 26px 0 8px; font-size: 18px; border-bottom: 1px solid #ddd; padding-bottom: 6px; }
    .grid { display: grid; grid-template-columns: 1fr 1fr; gap: 12px 20px; align-items: start; }
    .col { display: flex; flex-direction: column; gap: 8px; }
    .item { padding: 8px 10px; border: 1px solid #e3e3e3; border-radius: 8px; background:#fff; cursor: pointer; }
    .item:hover { box-shadow: 0 1px 6px rgba(0,0,0,0.08); }
    .title { font-weight: 600; }
    .subtitle { color:#666; font-size: 12px; margin-top: 2px; }
    .details { display: none; margin-top: 6px; font-size: 13px; color:#222; }
    .descr { margin-top: 6px; white-space: pre-wrap; }
    @media (max-width: 900px){ .grid { grid-template-columns: 1fr; } }
    """
    js = """
    function toggleDetails(id){
        const el = document.getElementById(id);
        if(!el) return;
        el.style.display = (el.style.display === 'block') ? 'none' : 'block';
    }
    """

    def render_section(title, items, is_series=False, start_index=0):
        if not items:
            return "", start_index
        left, right = split_columns(items)
        html = [f"<h2>{title}</h2>", "<div class='grid'>"]
        # sinistra
        html.append("<div class='col'>")
        for it in left:
            idx = start_index; start_index += 1
            tid = f"det-{idx}"
            titolo = escape_html(it.get("titolo","Senza titolo"))
            if is_series:
                n = it.get("_n_stagioni", 0)
                subtitle = f"{n} stagione" + ("" if n == 1 else "i")
            else:
                subtitle = ""
            html.append(f"<div class='item' onclick=\"toggleDetails('{tid}')\">"
                        f"<div class='title'>{titolo}</div>"
                        f"{('<div class=\"subtitle\">'+subtitle+'</div>') if subtitle else ''}"
                        f"<div class='details' id='{tid}'>"
                        f"{item_details_html(it, is_series=is_series)}"
                        f"</div></div>")
        html.append("</div>")
        # destra
        html.append("<div class='col'>")
        for it in right:
            idx = start_index; start_index += 1
            tid = f"det-{idx}"
            titolo = escape_html(it.get("titolo","Senza titolo"))
            if is_series:
                n = it.get("_n_stagioni", 0)
                subtitle = f"{n} stagione" + ("" if n == 1 else "i")
            else:
                subtitle = ""
            html.append(f"<div class='item' onclick=\"toggleDetails('{tid}')\">"
                        f"<div class='title'>{titolo}</div>"
                        f"{('<div class=\"subtitle\">'+subtitle+'</div>') if subtitle else ''}"
                        f"<div class='details' id='{tid}'>"
                        f"{item_details_html(it, is_series=is_series)}"
                        f"</div></div>")
        html.append("</div></div>")
        return "\n".join(html), start_index

    # Costruzione
    head = f"""<!DOCTYPE html>
<html lang="it"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Catalogo MasFlix</title>
<style>{css}</style>
<script>{js}</script>
</head><body>
<h1>Catalogo MasFlix</h1>
"""

    idx = 0
    body = []

    html_sec, idx = render_section("Film",  dati.get("film", []), is_series=False, start_index=idx)
    body.append(html_sec)
    html_sec, idx = render_section("Serie TV",  dati.get("serie", []), is_series=True, start_index=idx)
    body.append(html_sec)
    html_sec, idx = render_section("Anime",  dati.get("anime", []), is_series=True, start_index=idx)
    body.append(html_sec)

    foot = "</body></html>"

    try:
        with open(output_path, "w", encoding="utf-8") as f:
            f.write(head + "\n".join(body) + foot)
        return True, "HTML creato."
    except Exception as e:
        return False, f"Errore HTML: {e}"

# ---------- Orchestratore ----------
def generate(mode: str, include_specials: bool, headless: bool):
    # Carica dati
    dati = carica_dati(mode, include_specials)

    # Nomi output nella cartella dell'exe/script
    base = {"all":"All", "film":"Film", "serie":"Serie"}[mode]
    out_dir  = cartella_output()
    out_html = os.path.join(out_dir,  f"Catalogo_{base}.html")
    out_pdf  = os.path.join(out_dir,  f"Catalogo_{base}.pdf")


    ok_h, msg_h = make_html(out_html, dati)
    ok_p, msg_p = (False, "PDF saltato") if not _HAS_RL else make_pdf(out_pdf, dati)

    if headless:
        # Lanciato da MasFlix: niente popup, ma apri risultati e cartella
        print(f"[html_pdf] {msg_h} -> {out_html}")
        if _HAS_RL:
            print(f"[html_pdf] {msg_p} -> {out_pdf}")
        else:
            print("[html_pdf] ReportLab assente: generato solo HTML.")

        if ok_h:  # apri solo se almeno l'HTML è ok
            apri_output(
                html_path=out_html,
                pdf_path=(out_pdf if (_HAS_RL and ok_p) else None),
                apri_cartella=True
            )
        return 0 if ok_h else 1

    # GUI: mostra esito e apri risultati + cartella
    if ok_h and (not _HAS_RL or ok_p):
        msg = f"Creati i file:\n- {out_html}\n"
        if _HAS_RL:
            msg += f"- {out_pdf}\n"
        messagebox.showinfo("Fatto!", msg)

        apri_output(
            html_path=out_html,
            pdf_path=(out_pdf if _HAS_RL else None),
            apri_cartella=True
        )
        return 0

    # Errori
    errs = []
    if not ok_h: errs.append(msg_h)
    if _HAS_RL and not ok_p: errs.append(msg_p)
    messagebox.showerror("Errore", "\n".join(errs) or "Errore sconosciuto.")
    return 1


# ---------- GUI piccola quando non ci sono argomenti ----------
def run_gui():
    root = tk.Tk()
    root.title("Crea catalogo HTML/PDF")
    try:
        root.iconbitmap(risorsa_locale("MasFlix.ico"))
    except Exception:
        pass
    root.resizable(False, False)

    # centro
    def center(win):
        win.update_idletasks()
        w, h = 360, 210
        sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()
        x = (sw - w) // 2
        y = (sh - h) // 2
        win.geometry(f"{w}x{h}+{x}+{y}")
    center(root)

    frm = ttk.Frame(root, padding=10)
    frm.pack(fill="both", expand=True)

    ttk.Label(frm, text="Seleziona cosa impaginare:", font=("Arial", 11, "bold")).pack(anchor="w", pady=(2, 8))

    scelta = tk.StringVar(value="all")
    rb = ttk.Frame(frm); rb.pack(anchor="w", pady=(0, 6))
    ttk.Radiobutton(rb, text="Tutto (Film + Serie/Anime)", variable=scelta, value="all").pack(anchor="w")
    ttk.Radiobutton(rb, text="Solo Film",                  variable=scelta, value="film").pack(anchor="w")
    ttk.Radiobutton(rb, text="Solo Serie/Anime",           variable=scelta, value="serie").pack(anchor="w")

    include_specials = tk.BooleanVar(value=False)
    ttk.Checkbutton(frm, text="Includi SPECIAL (stagione 0)", variable=include_specials).pack(anchor="w", pady=(2, 10))

    btns = ttk.Frame(frm); btns.pack(fill="x")
    def _go():
        mode = scelta.get()
        ret = generate(mode, include_specials.get(), headless=False)
        if ret == 0:
            root.destroy()
    ttk.Button(btns, text="Genera", width=16, command=_go).pack(side="left")
    ttk.Button(btns, text="Annulla", width=12, command=root.destroy).pack(side="right")

    root.bind("<Return>", lambda e: _go())
    root.bind("<Escape>", lambda e: root.destroy())
    root.mainloop()

# ---------- Main ----------
def main():
    parser = argparse.ArgumentParser(description="Genera Catalogo HTML/PDF da cataloghi MasFlix")
    parser.add_argument("--mode", choices=["all","film","serie"], help="Cosa impaginare")
    parser.add_argument("--include-specials", action="store_true", help="Conta la stagione 0 come speciale")
    args = parser.parse_args()

    if not args.mode:
        # Nessun argomento -> GUI
        run_gui()
    else:
        # CLI/headless (per MasFlix)
        code = generate(args.mode, args.include_specials, headless=True)
        sys.exit(code)

if __name__ == "__main__":
    main()
