# -*- coding: utf-8 -*-
"""
verifica_mancanze_serie.pyw
Controlla se nelle tue Serie/Anime mancano stagioni/episodi confrontando i file locali con TMDb.

- Scansiona BASE_FOLDER / SERIE_FOLDERS
- Mappa ogni file in (tmdb_id, stagione_api, episodio) usando:
    1) override_episode_ids   (match esatto sul nome file)
    2) override_season_ids    (match su "Serie\\SottoCartella" con normalizzazione spazi/case)
    3) estrazione SxxExx / 1xNN dal filename + override_series_ids o ricerca TMDb
- Interroga TMDb per ogni (tmdb_id, stagione_api) per la lista episodi
- Genera report_mancanze.htm + report_mancanze.txt

Requisiti:
    pip install requests guessit

Nota: prova ad auto-caricare gli override dal tuo script di catalogazione se presente nella stessa cartella.
"""

import os
import re
import json
import html
import unicodedata
import requests
from guessit import guessit

# ========== CONFIGURAZIONE ==========
TMDB_API_KEY = "69ebc1982df917ee6acdb3ede8d56714"
TIMEOUT = 10
BASE_FOLDER = r"F:\DivX\Altro"
SERIE_FOLDERS = ["SerieTV", "Anime"]
STAR_TREK_CONTAINER = "Star Trek"   # appiattisci le sottoserie (come nel tuo catalogo)

# Includere la stagione 0 (Specials) nel confronto? Di default no.
INCLUDE_SEASON_0 = False

# Estensioni considerate "video"
EXT_VIDEO = {'.avi', '.mp4', '.mkv', '.mov', '.wmv', '.flv', '.mpeg'}

# Output
HTML_REPORT = "report_mancanze.htm"
TXT_REPORT  = "report_mancanze.txt"

# ========== OVERRIDE (fallback interni; prova auto-import più sotto) ==========
override_series_ids = {
    "Doctor Who": 57243,
    "1. Star Trek The Next Generation": 655,
    "2. Star Trek Deep Space Nine": 580,
    "3. Star Trek Voyager": 1855,
    "4. Star Trek Enterprise": 314,
    "5. Star Trek Discovery": 67198,
    "6. Star Trek Picard": 85949,
    "7. Star Trek Strange New Worlds": 103516,
    "8. Star Trek - Lower Decks": 85948,
    "One Piece Live Action": 111110,
    "Le terrificanti avventure di Sabrina": 79242,
    "Candy Candy": 9160,
    "Bleach": 30984,
    "L'ombra dello Scorpione": 9045,
    "Solo Leveling": 127532,
    "L'attacco dei giganti": 1429,
    "12 Monkeys": 60948,
    "One Piece ITA": 37854,
    "Full Metal Alchemist - Brotherhood": 31911,
    "THE WALKING DEAD": 1402,
    "Naruto": 46260,
    "Naruto Shippuden": 31910,
    "Utopia - subita": 46511,
    "Robottino": 45072,
    "Lamù Urusei": 154524,
    "The Seven Deadly Sins": 62104,
    "The Seven Deadly Sins - Four Knights of the Apocalypse": 218843,
    "Fallout": 106379,
    "Bem il mostro umano": 35410,   # 1a serie
    "Stargate SG-1": 4629,
    "Stargate Atlantis": 2290,
    "Stargate SG-U": 5148,
    "Firefly": 1437,
    "Universi Paralleli": 118906,
    "0. Star Trek - Serie Classica": 253,
    "Loop": 93784,
}

# (serie\\sottocartella) -> (tmdb_id, stagione_tmdb [, stagione_virtuale])
override_season_ids = {
    # Doctor Who (stagioni "virtuali" 14/15/16 mappate su 0/1/2)
    "Doctor Who\\14°stagione": (239770, 0, 14),
    "Doctor Who\\15°stagione": (239770, 1, 15),
    "Doctor Who\\16°stagione": (239770, 2, 16),

    # Lamù Urusei 2022 (tutto in S1 reale, virtual 1/2)
    "Lamù Urusei\\Stagione 1": (154524, 1, 1),
    "Lamù Urusei\\Stagione 2": (154524, 1, 2),

    # Star Trek Picard come esempio star-trek-container
    "Star Trek\\6. Star Trek Picard\\Serie 1": (85949, 1),
    "Star Trek\\6. Star Trek Picard\\Serie 2": (85949, 2),

    # Bem: due serie con ID diversi
    "Bem il mostro umano\\Stagione 1": (35410, 1, 1),
    "Bem il mostro umano\\Stagione 2": (282802, 1, 2),
}

# File -> (tmdb_id, stagione_api, episodio_api[, stagione_virtuale opzionale - ignorata qui])
# Per il controllo mancanze ci bastano id, stagione_api, episodio
override_episode_ids = {
    # Esempi (lasciare vuoto se non servono nella tua libreria)
    # "2x01 - 'L olmo che chiama il sangue' - Bem il mostro umano.mkv": (282802, 1, 1),
    # "2x02 - 'Il mostro della città innevata' - Bem il mostro umano.mkv": (282802, 1, 2),
}

# ========== AUTO-CARICAMENTO OVERRIDES DA UN TUO FILE (se presente) ==========
def try_load_overrides_from_neighbor():
    """
    Se nella stessa cartella c'è un tuo script (es. cataloga_Serie.py/.pyw o genera_catalogo_serie.pyw)
    prova a fare exec() e recuperare i tre dizionari override_* per riusarli pari-pari.
    """
    global override_series_ids, override_season_ids, override_episode_ids
    candidates = [
        "cataloga_Serie.py", "cataloga_Serie.pyw",
        "Cataloga_Serie.py", "Cataloga_Serie.pyw",
        "genera_catalogo_serie.py", "genera_catalogo_serie.pyw",
        "Cataloga_Serie.pyw", "Cataloga_Serie.py",
    ]
    here = os.path.dirname(os.path.abspath(__file__))
    for name in candidates:
        path = os.path.join(here, name)
        if os.path.isfile(path):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    code = f.read()
                env = {}
                exec(compile(code, path, "exec"), env, env)
                if "override_series_ids" in env:
                    override_series_ids = env["override_series_ids"]
                if "override_season_ids" in env:
                    override_season_ids = env["override_season_ids"]
                if "override_episode_ids" in env:
                    override_episode_ids = env["override_episode_ids"]
                return True
            except Exception:
                pass
    return False

try_load_overrides_from_neighbor()

# ========== UTILS ==========
def log_print(s, fh_txt):
    print(s)
    fh_txt.write(s + "\n")

def normalize_key(s: str) -> str:
    # minuscole, spazi multipli compressi, strip, rimuovi combinazioni unicode
    s = unicodedata.normalize("NFKC", s or "")
    s = s.replace("/", "\\")
    s = re.sub(r"\s+", " ", s).strip().lower()
    return s

def estrai_info_episodio(nomefile):
    """
    Ritorna (season, episode) da nomefile.
    - prima prova guessit
    - poi pattern 1xNN
    - poi prefisso numerico a 2-3 cifre => season=1
    """
    info = guessit(nomefile)
    season = info.get('season')
    episode = info.get('episode')
    if isinstance(season, list): season = season[0]
    if isinstance(episode, list): episode = episode[0]

    if season is None or episode is None:
        m = re.search(r"(\d{1,2})x(\d{2})", nomefile)
        if m:
            season, episode = int(m.group(1)), int(m.group(2))

    if season is None or episode is None:
        m = re.match(r"^0*(\d{1,3})", nomefile)
        if m:
            season, episode = 1, int(m.group(1))

    return season, episode

# ========== TMDb ==========
def http_get(url, params):
    try:
        r = requests.get(url, params=params, timeout=TIMEOUT)
        r.raise_for_status()
        return r.json()
    except requests.exceptions.RequestException:
        return None

def tmdb_search_series(title):
    d = http_get("https://api.themoviedb.org/3/search/tv",
                 {"api_key": TMDB_API_KEY, "query": title, "language": "it-IT"})
    if d and d.get("results"):
        return d["results"][0]
    return None

def tmdb_series_details(serie_id):
    d = http_get(f"https://api.themoviedb.org/3/tv/{serie_id}",
                 {"api_key": TMDB_API_KEY, "language": "it-IT"}) or {}
    if not d.get("name"):
        d_en = http_get(f"https://api.themoviedb.org/3/tv/{serie_id}",
                        {"api_key": TMDB_API_KEY, "language": "en-US"}) or {}
        for k in ("name", "seasons", "number_of_seasons"):
            if not d.get(k) and d_en.get(k) is not None:
                d[k] = d_en.get(k)
    return d

_tmdb_season_cache = {}  # (serie_id, season_num) -> set(episode_numbers)
def tmdb_season_episode_numbers(serie_id, season_num):
    key = (serie_id, season_num)
    if key in _tmdb_season_cache:
        return _tmdb_season_cache[key]

    data = http_get(f"https://api.themoviedb.org/3/tv/{serie_id}/season/{season_num}",
                    {"api_key": TMDB_API_KEY, "language": "it-IT"}) or {}
    eps = data.get("episodes") or []
    if not eps:
        data_en = http_get(f"https://api.themoviedb.org/3/tv/{serie_id}/season/{season_num}",
                           {"api_key": TMDB_API_KEY, "language": "en-US"}) or {}
        eps = data_en.get("episodes") or []

    nums = {e.get("episode_number") for e in eps if isinstance(e, dict) and e.get("episode_number")}
    _tmdb_season_cache[key] = nums
    return nums

# ========== MATCHING OVERRIDE NORMALIZZATO ==========
def build_norm_override_seasons():
    """
    Crea una mappa normalizzata (serie\\sotto -> tuple override)
    e una mappa alternativa per il contenitore STAR_TREK.
    """
    norm = {}
    for k, v in override_season_ids.items():
        nk = normalize_key(k)
        norm[nk] = v
    return norm

OVR_S_NORM = build_norm_override_seasons()

# ========== SCAN & CONFRONTO ==========
def analizza_serie(serie_nome, serie_path, from_star_trek, fh_txt):
    """
    Scansiona la serie in percorso 'serie_path' e produce:
      - local_map: {(tmdb_id, stagione_api) -> set(episode_numbers)}
      - sids_usati: set(tmdb_id)
    """
    # 1) Determina TMDb ID "base" per la serie (override_series_ids o ricerca)
    serie_id_base = None
    if serie_nome in override_series_ids:
        serie_id_base = override_series_ids[serie_nome]
    else:
        # rimuovi eventuale prefisso numerico "X. "
        clean = re.sub(r"^\d+\.\s*", "", serie_nome).strip()
        found = tmdb_search_series(clean)
        if found:
            serie_id_base = found["id"]

    local_map = {}   # (sid, season_api) -> set episodi
    sids_usati = set()
    non_riconosciuti = []

    # 2) Walk
    for root, _, files in os.walk(serie_path):
        sf = os.path.basename(root)
        rel_key = f"{serie_nome}\\{sf}"

        # chiave normalizzata
        nk = normalize_key(rel_key)

        # se Star Trek container, prova anche chiave "Star Trek\\serie_nome\\sf"
        nk_st = None
        if from_star_trek:
            nk_st = normalize_key(f"{STAR_TREK_CONTAINER}\\{serie_nome}\\{sf}")

        ovr_stagione = OVR_S_NORM.get(nk) or (OVR_S_NORM.get(nk_st) if nk_st else None)

        for file in files:
            ext = os.path.splitext(file)[1].lower()
            if ext not in EXT_VIDEO:
                continue

            sid = None
            sn_api = None
            ep = None

            # 2.a Override per file
            if file in override_episode_ids:
                tuple_ep = override_episode_ids[file]
                # formati: (sid, sn_api, ep) oppure (sid, sn_api, ep, sn_virtual)
                if len(tuple_ep) >= 3:
                    sid, sn_api, ep = tuple_ep[:3]
                # niente sn_virtual qui: per controllo mancanze lavoriamo su (sid, sn_api, ep)

            # 2.b Override per cartella (stagione)
            if sid is None and ovr_stagione:
                if len(ovr_stagione) >= 2:
                    sid = ovr_stagione[0]
                    sn_api = ovr_stagione[1]
                # l'episodio lo ricaviamo dal nome file
                _, ep = estrai_info_episodio(file)

            # 2.c Fallback: ID base + parsing S/E
            if sid is None:
                sid = serie_id_base
                sn_api, ep = estrai_info_episodio(file)

            # Se ancora non ho dati completi, segna non riconosciuto
            if not sid or not isinstance(sn_api, int) or not isinstance(ep, int):
                non_riconosciuti.append(os.path.join(root, file))
                continue

            sids_usati.add(sid)
            local_map.setdefault((sid, sn_api), set()).add(ep)

    # Log non riconosciuti
    if non_riconosciuti:
        log_print(f"  ⚠️ File non mappati (S/E non riconosciuti o ID assente): {len(non_riconosciuti)}", fh_txt)
        for p in non_riconosciuti[:10]:
            log_print(f"     - {p}", fh_txt)
        if len(non_riconosciuti) > 10:
            log_print(f"     ... (+{len(non_riconosciuti)-10} altri)", fh_txt)

    return local_map, sids_usati

def genera_report():
    tot_missing = 0
    tot_extra = 0
    serie_contate = 0

    html_lines = []
    html_lines.append('<html><head><meta charset="utf-8"><title>Report Mancanze Serie/Anime</title></head>')
    html_lines.append('<body style="background:#000;color:#0f0;font-family:Segoe UI,Arial,sans-serif">')
    html_lines.append('<h2>Report Mancanze Serie/Anime</h2>')

    with open(TXT_REPORT, "w", encoding="utf-8") as fh_txt:
        base_paths = []
        for tipo in SERIE_FOLDERS:
            p = os.path.join(BASE_FOLDER, tipo)
            if os.path.isdir(p):
                base_paths.append((tipo, p))

        # 1) Conta serie (flatten Star Trek)
        all_series = []
        for tipo, path_tipo in base_paths:
            for voce in sorted(os.listdir(path_tipo)):
                p = os.path.join(path_tipo, voce)
                if not os.path.isdir(p):
                    continue
                if voce.lower() == STAR_TREK_CONTAINER.lower():
                    for child in sorted(os.listdir(p)):
                        cp = os.path.join(p, child)
                        if os.path.isdir(cp):
                            all_series.append((tipo, child, cp, True))
                else:
                    all_series.append((tipo, voce, p, False))

        html_lines.append(f"<p>Trovate <b>{len(all_series)}</b> serie/anime nelle cartelle configurate.</p>")

        # 2) Analizza serie
        for tipo, serie_nome, serie_path, from_star in all_series:
            serie_contate += 1
            fh_txt.write("\n" + "="*80 + "\n")
            log_print(f"Analizzo serie: {serie_nome}", fh_txt)

            local_map, sids_usati = analizza_serie(serie_nome, serie_path, from_star, fh_txt)
            if not local_map:
                log_print("  ⚠️ Nessun episodio rilevato (o nessun mapping valido).", fh_txt)
                html_lines.append(f"<h3>{html.escape(serie_nome)}</h3><p style='color:#f66'>Nessun episodio rilevato.</p>")
                continue

            # 3) Per ogni tmdb_id usato: confronta stagioni/episodi
            html_lines.append(f"<h3>{html.escape(serie_nome)}</h3>")
            for sid in sorted(sids_usati):
                det = tmdb_series_details(sid) or {}
                tmdb_name = det.get("name") or f"TMDb #{sid}"
                seasons = det.get("seasons") or []
                # stagioni valide TMDb
                tmdb_season_nums = sorted({s.get("season_number") for s in seasons if isinstance(s, dict) and s.get("season_number") is not None})
                if not INCLUDE_SEASON_0:
                    tmdb_season_nums = [n for n in tmdb_season_nums if n != 0]

                # per comodità, tutte le stagioni locali viste per questo sid
                local_seasons_for_sid = {sn for (sid_k, sn) in local_map.keys() if sid_k == sid}

                html_lines.append(f"<p><b>TMDb:</b> {html.escape(tmdb_name)} (ID {sid})</p>")
                html_lines.append('<table border="1" cellspacing="0" cellpadding="6" style="border-color:#0f0;color:#0f0;">')
                html_lines.append("<tr><th>Stagione</th><th>Locali</th><th>TMDb</th><th>Mancanti</th><th>Extra</th></tr>")

                # Unione: tutte le stagioni da controllare = (TMDb ufficiali ∪ locali)
                season_set = sorted(set(tmdb_season_nums) | set(local_seasons_for_sid))

                for sn in season_set:
                    local_eps = local_map.get((sid, sn), set())
                    tmdb_eps  = set(tmdb_season_episode_numbers(sid, sn)) if (sn in tmdb_season_nums) else set()

                    missing = sorted(e for e in (tmdb_eps - local_eps))
                    extra   = sorted(e for e in (local_eps - tmdb_eps))

                    if missing:
                        tot_missing += len(missing)
                    if extra:
                        tot_extra += len(extra)

                    def fmt_eps(lst):
                        if not lst:
                            return "-"
                        # compatto a intervalli (E01–E05, E07, E09–E10)
                        lst = sorted(lst)
                        rng = []
                        start = prev = None
                        for n in lst:
                            if start is None:
                                start = prev = n
                            elif n == prev + 1:
                                prev = n
                            else:
                                rng.append((start, prev))
                                start = prev = n
                        if start is not None:
                            rng.append((start, prev))
                        parts = []
                        for a, b in rng:
                            if a == b:
                                parts.append(f"E{a:02d}")
                            else:
                                parts.append(f"E{a:02d}–E{b:02d}")
                        return ", ".join(parts)

                    html_lines.append(
                        f"<tr><td>S{sn:02d}</td>"
                        f"<td>{len(local_eps)}</td>"
                        f"<td>{len(tmdb_eps) if tmdb_eps else '-'}</td>"
                        f"<td style='color:#f66'>{html.escape(fmt_eps(missing))}</td>"
                        f"<td style='color:#ff0'>{html.escape(fmt_eps(extra))}</td></tr>"
                    )

                    log_print(f"  S{sn:02d}: locali={len(local_eps)} tmdb={len(tmdb_eps) if tmdb_eps else 0} "
                              f"mancanti={missing} extra={extra}", fh_txt)

                html_lines.append("</table>")

        # 4) Riepilogo
        html_lines.append("<hr>")
        html_lines.append(f"<p>Serie/Anime analizzate: <b>{serie_contate}</b></p>")
        html_lines.append(f"<p>Episodi mancanti totali: <b style='color:#f66'>{tot_missing}</b></p>")
        html_lines.append(f"<p>Episodi extra locali: <b style='color:#ff0'>{tot_extra}</b></p>")
        html_lines.append("</body></html>")

    with open(HTML_REPORT, "w", encoding="utf-8") as fh_html:
        fh_html.write("\n".join(html_lines))

    return serie_contate, tot_missing, tot_extra

# ========== MAIN ==========
if __name__ == "__main__":
    serie, miss, extra = genera_report()
    print("\n" + "="*60)
    print(f"Finito. Serie/Anime: {serie} | Mancanti: {miss} | Extra: {extra}")
    print(f"Report: {HTML_REPORT} + {TXT_REPORT}")
