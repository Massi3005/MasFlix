# genera_catalogo_film.pyw
import os
import re
import json
import requests
from guessit import guessit
from difflib import SequenceMatcher
import time
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

# --- Sessione HTTP resiliente (retry + backoff) ---
def make_session():
    retry = Retry(
        total=3,              # 3 tentativi totali
        connect=3,            # retry su errori di connessione
        read=3,               # retry su read timeout
        backoff_factor=0.7,   # 0.7s, 1.4s, 2.1s...
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=frozenset(["GET"]),
        raise_on_status=False
    )
    adapter = HTTPAdapter(max_retries=retry)
    s = requests.Session()
    s.headers.update({"User-Agent": "MasFlix/1.0 (+local)"})
    s.mount("http://", adapter)
    s.mount("https://", adapter)
    return s


SESSION = make_session()
DEFAULT_TIMEOUT = 15   # per API TMDb
POSTER_TIMEOUT  = 25   # poster un filo più alto
THROTTLE        = 0.10 # attesa breve tra richieste

TMDB_API_KEY = '69ebc1982df917ee6acdb3ede8d56714'
ROOT_DIR = r"F:\DivX"
EXCLUDE_DIR = "Altro"
EXTENSIONS = {'.avi', '.mp4', '.mkv', '.mov', '.wmv', '.flv'}
POSTER_DIR = "poster_films"
OUTPUT_JSON = "catalogo_film.json"
NOT_FOUND_FILE = "film_non_trovati.txt"

LOG_HTML = "log_film.htm"
log_html_file = None



def start_html_log(tot_file):
    global log_html_file
    log_html_file = open(LOG_HTML, "w", encoding="utf-8")
    log_html_file.write(
        '<html>\n<head>\n<meta http-equiv="Content-Type" content="text/html; charset=utf-8">\n'
        f'<title>Trovati {tot_file} file video</title>\n</head>\n'
        '<body bgcolor="#000000" style="font-family:\'Segoe UI Emoji\',\'Segoe UI Symbol\',\'Arial\',sans-serif;">\n'
        f'<p><font color="#00FF00">Trovati {tot_file} file video.<br>\n'
    )

def log(msg):
    print(msg)
    if log_html_file:
        msg = str(msg).replace("\n", "<br>")
        log_html_file.write(f'<font color="#00FF00">{msg}</font><br>\n')

def trova_file_video(path_base):
    files = []
    for root, dirs, filenames in os.walk(path_base):
        dirs[:] = [d for d in dirs if d.lower() != EXCLUDE_DIR.lower()]
        for f in filenames:
            if os.path.splitext(f)[1].lower() in EXTENSIONS:
                files.append(os.path.join(root, f))
    return files

def estrai_titolo_anno(nomefile):
    info = guessit(nomefile)
    return info.get('title', ''), info.get('year', None)

def pulisci_titolo(titolo):
    titolo = titolo.replace('.', ' ')
    titolo = re.sub(r'\(.*?\)', '', titolo)
    titolo = re.sub(r'\s+\d+$', '', titolo)
    titolo = re.sub(r'\s+', ' ', titolo).strip()
    return titolo

def migliora_titolo(titolo):
    override = {
        "Iron Sky Saranno Nazi Vostri": "Iron Sky",
        "Iron Sky 2": "Iron Sky 2: The Coming Race",
        "L uomo d acciaio": "Man of Steel",
        "La Mummia": "The Mummy",
        "L Armata Delle Tenebre": "Army of Darkness"
    }
    return override.get(titolo, titolo)

def similarity(a, b):
    return SequenceMatcher(None, a.lower(), b.lower()).ratio()

def cerca_tmdb(titolo, lingua='it-IT'):
    url = "https://api.themoviedb.org/3/search/movie"
    params = {"api_key": TMDB_API_KEY, "query": titolo, "language": lingua}
    try:
        resp = SESSION.get(url, params=params, timeout=DEFAULT_TIMEOUT)
        resp.raise_for_status()
        dati = resp.json()
    except Exception as e:
        log(f"   ⚠️ Errore API search: {e}")
        return None, "Errore API"

    time.sleep(THROTTLE)

    if not dati.get("results"):
        return None, "Nessun risultato"

    risultati = []
    for film in dati["results"]:
        sim = max(similarity(titolo, film.get("title", "")),
                  similarity(titolo, film.get("original_title", "")))
        if sim > 0.6:
            risultati.append((sim, film))

    if risultati:
        film = sorted(risultati, key=lambda x: x[0], reverse=True)[0][1]
        return (film['id'], film['title'], film.get('release_date', '')), "Alta"
    else:
        film = dati["results"][0]
        return (film['id'], film['title'], film.get('release_date', '')), "Bassa"


def dettagli_tmdb(film_id):
    url = f"https://api.themoviedb.org/3/movie/{film_id}"
    params = {"api_key": TMDB_API_KEY, "language": "it-IT", "append_to_response": "credits"}
    try:
        resp = SESSION.get(url, params=params, timeout=DEFAULT_TIMEOUT)
        resp.raise_for_status()
        dati = resp.json()
    except Exception as e:
        log(f"   ⚠️ Errore dettagli TMDb per id {film_id}: {e}")
        return {
            "titolo": "N/D",
            "anno": "N/D",
            "generi": [],
            "attori": [],
            "poster_url": "",
            "voto": "N/D",
            "durata": "N/D",
            "descrizione": "N/D",
            "url": f"https://www.themoviedb.org/movie/{film_id}?language=it-IT"
        }

    time.sleep(THROTTLE)

    poster_path = dati.get('poster_path')
    poster_url = f"https://image.tmdb.org/t/p/w500{poster_path}" if poster_path else ''
    return {
        "titolo": dati.get('title', 'N/D'),
        "anno": dati.get('release_date', '')[:4] if dati.get('release_date') else 'N/D',
        "generi": [g['name'] for g in dati.get('genres', [])],
        "attori": [a['name'] for a in dati.get('credits', {}).get('cast', [])[:5]],
        "poster_url": poster_url,
        "voto": dati.get("vote_average", "N/D"),
        "durata": dati.get("runtime", "N/D"),
        "descrizione": dati.get("overview", "N/D"),
        "url": f"https://www.themoviedb.org/movie/{film_id}?language=it-IT"
    }


# --- NUOVO: mappa /tv/{id} -> schema film ---
def dettagli_tv_as_film(tv_id):
    """
    Recupera metadati TV e li mappa nei campi usati per i film.
    """
    url = f"https://api.themoviedb.org/3/tv/{tv_id}"
    params = {"api_key": TMDB_API_KEY, "language": "it-IT", "append_to_response": "aggregate_credits"}
    try:
        resp = SESSION.get(url, params=params, timeout=DEFAULT_TIMEOUT)
        resp.raise_for_status()
        time.sleep(THROTTLE)
        dati = resp.json()
    except Exception:
        return {
            "titolo": "N/D",
            "anno": "N/D",
            "generi": [],
            "attori": [],
            "poster_url": "",
            "voto": "N/D",
            "durata": "N/D",
            "descrizione": "N/D",
            "url": ""
        }

    poster_path = dati.get('poster_path')
    poster_url = f"https://image.tmdb.org/t/p/w500{poster_path}" if poster_path else ''
    generi = [g.get('name') for g in dati.get('genres', []) if g.get('name')]

    attori = []
    agg = dati.get('aggregate_credits', {}) or {}
    for c in (agg.get('cast') or [])[:5]:
        name = c.get('name')
        if name:
            attori.append(name)

    runtimes = dati.get('episode_run_time') or []
    durata = (runtimes[0] if isinstance(runtimes, list) and runtimes else "N/D")

    return {
        "titolo": dati.get('name', 'N/D'),
        "anno": dati.get('first_air_date', '')[:4] if dati.get('first_air_date') else 'N/D',
        "generi": generi,
        "attori": attori,
        "poster_url": poster_url,
        "voto": dati.get('vote_average', 'N/D'),
        "durata": durata,
        "descrizione": dati.get('overview', 'N/D'),
        "url": f"https://www.themoviedb.org/tv/{tv_id}?language=it-IT"
    }

# --- NUOVO: parser override (movie default; supporta 'tv:<id>' o dict {'type':..., 'id':...}) ---
def parse_override_value(val):
    """
    Ritorna (src_type, numeric_id) dove src_type in {'movie','tv'}.
    Accetta:
      - int -> ('movie', id)
      - 'tv:42955' -> ('tv', 42955)
      - '12345' (stringa numerica) -> ('movie', 12345)
      - {'type':'tv','id':42955} -> ('tv', 42955)
    """
    if isinstance(val, int):
        return 'movie', val
    if isinstance(val, str):
        s = val.strip().lower()
        if s.startswith('tv:'):
            try:
                return 'tv', int(val.split(':', 1)[1])
            except Exception:
                return 'tv', None
        if s.isdigit():
            return 'movie', int(s)
        return 'movie', None
    if isinstance(val, dict):
        t = str(val.get('type', 'movie')).lower()
        try:
            i = int(val.get('id'))
        except Exception:
            i = None
        if t not in ('movie', 'tv'):
            t = 'movie'
        return t, i
    return 'movie', None

def end_html_log():
    if log_html_file:
        log_html_file.write("</font></p>\n</body>\n</html>")
        log_html_file.close()

def main():
    print("------ Script avviato ------")

    os.makedirs(POSTER_DIR, exist_ok=True)
    override_ids = {
    "18.Years.Later.2010.iTALiAN.FESTiVAL.AC3.DVDRip.XviD-GBM.avi": 109979,
    "Anonymous - We Are Legion (documentario) - Doppiato in Italiano(360p_H.264-AAC).mp4": 97690,
    "A.Scanner.Darkley.Un.Oscuro.Scrutare.2006.iTALiAN.AC3.DVDRip.XviD.Fede-PapeeteGroup.avi": 3509,
    "Abcs.of.death2.2014.ITA.DVDRIP.AC3.XVID.avi": 193726,
    "Aftershock.2012.iTALiAN.BDRip.XviD-TRL.avi": 123103,
    "Assassinio sull'Orient Express (2017).avi": 392044,
    "Alien 2 - Aliens Scontro Finale - 1986.avi": 679,
    "American Beauty.mkv": 14,
    "Antisocial.2.2018.BDRip.AC3.ITA.CB01.avi": 350837,
    "Area.51.2015.WEBRip.AC3.ITA.CB01.avi": 378952,
    "Arsenio Lupin.mkv": 11540,
    "Avengers_.Endgame.2019.iTALiAN.MD.TC.R6.XviD-iSTANCE.avi": 299534,
    "Baby.Driver.Il.Genio.Della.Fuga.2017.iTALiAN.MD.WEBDL.XviD-iSTANCE.avi": 339403,
    "BarelyLethal16AnniESpiaBDRIP.avi": 248574,
    "Ben.Hur.2016.BD_.AC3.iTA-CB01.avi": 271969,
    "Blade.Runner.2049.2017.iTALiAN.MD.WEBDL.XviD-iSTANCE.avi": 335984,
    "Bleach.2018.WEBRip.AC3.ITA.CB01.avi": 420426,
    "Boruto.Naruto.The movie.w3b.dl.svb.1t4.mp4": 347201,
    "Cabal.avi": 20481,
    "Capitan.America - Il Primo Vendicatore (2011).mkv": 1771,
    "Cold.Skin.La.creatura.di.Atlandide.2017.BDRip.AC3.ITA.CB01.avi": 428399,
    "Cold.Zone.Minaccia.Glaciale.2017.WEBRip.AC3.ITA.REPACK.CB01.avi": 437463,
    "Conan The Barbarian (2011).mkv": 37430,
    "Contracted.Fase.II.2015.BDRip.AC3.ITA.CB01.avi": 345468,
    "Combustion.2013.iTALiAN.BDRip.XviD-TRL": 141015,
    "Deadpool.2.2018.iTALiAN.MD.TELESYNC.XViD-DDLV.avi": 383498,
    "Die.avi": 53861,
    "Doctor_Who_-_Il_giorno_del_Dottore_-_Speciale_50Â°_Anniversario_(2013).avi": 313106,
    "Dracula.2012.iTALiAN.BDRip.XviD-KZK.avi": 135812,
    "Dragon (2015) iTA.AC3 Bd_ XviD DDNCREW.avi": 1087192,
    "Dragonball.Evolution.720p.mp4": 14164,
    "Dragonheart.3.2015.iTALiAN.BDRip.XviD-TRL.avi": 300803,
    "ENCOUNTERAVI.avi": 129721,
    "Embrace.avi": 401441,
    "Fast and furious (2001).avi": 9799,
    "The fast and furius 2.avi": 584,
    "The fast and the Furius Tokyo drift.avi": 9615,
    "THE FAST AND THE FURIUS 4 solo parti originali [DiVX-ITA] Film.mkv": 13804,
    "The Fast And The Furius 5 (2011).avi": 51497,
    "Fast And Furious 6 (2013).mkv": 82992,
    "Fast.And.Furious.7.2015.iTALiAN.LD.HDTV.R6.XviD-CriMiNaL.avi": 168259,
    "Fast.And.Furious.8.2017.iTALiAN.LD.WEBRip.R3.XviD-CriMiNaL.avi": 337339,
    "Fast and furius 9.mkv": 385128,
    "Fast.X.1080p.mp4": 385687,
    "Fight Club.avi": 550,
    "Francesca.2015.ITALiAN.AC3._.XviD-TTN.avi": 960318,
    "Gangster.Guns.And.Zombies.2012.avi": 119255,
    "Gli_occhi_del_parco__J.Hough_-_Bette_Davis_-_1980__VHS-Rip_b.avi": 21970,
    "Guardiani Della Galassia (2014).avi": 118340,
    "Guardiani.Della.Galassia.Vol.2.2017.iTALiAN.BDRip.XviD-CYBER.avi": 283995,
    "Guardiani.Della.Galassia.Vol.3.2023.mp4": 447365,
    "Johnny 2.0 (1998) Dvdrip- ENG.avi": 76287,
    "Julia.2014.ITALiAN.AC3.BRRip.XviD-TTN.avi": 278632,
    "Jumanji - Benvenuti nella giungla (2017).avi": 353486,
    "Jumanji - The Next Level (2019).mkv": 512200,
    "Hidden.2011._.AC3.ITA-DDNCREW.avi": 64622,
    "Harry Potter e il principe mezzo sangue.avi": 767,
    "Harry Potter e i Doni della Morte - Parte 1.avi": 12444,
    "I.dodici.disastri.di.Natale.2012.BDRip.Xvid.AC3.ITA-CB01.avi": 149722,
    "Il_mondo_perduto__1998__ITA_DVDRip.avi": 2997,
    "(Divx - Ita) - Il Corvo (The Crow) (Brandon Lee) (By Tecnopower).avi": 9495,
    "Iron Man.2.mkv": 10138,
    "IT.Capitolo.Uno.2017.iTALiAN.Muschietti.Stephen.King.BDRip.XviD-CYBER.avi": 346364,
    "Iron Man 3 (2013).mkv": 68721,
    "Iron Sky 2 - La battaglia continua - The Coming Race (2019).mkv": 302349,
    "Kick Ass 2 (2013).mkv": 59859,
    "Kung.Fu.Panda.2.2011.iTALiAN.MD.DVDSCR.XviD-TNZ.avi": 49444,
    "Kung.Fu.Panda.3.2016.iTALiAN.MD.__.R6.XviD-RACE.avi": 140300,
    "Lamù - Only you - ITA.avi": 150023,
    "L'ombra Dello Scorpione (1994).avi": "tv:9045",
    "La città verrà distrutta all'alba - The Crazies (2010).avi": 29427,
    "La.Scoperta.2017.iTALiAN.AC3.WebRip.NF.XviD-FoRaCrEw.avi": 376134,
    "The Guardian - L' Albero Del Male  (William Friedkin - 1990).mkv": 32043,
    "Le origini del male.avi": 193612,
    "Le.Spie.Nati.Per.Spiare.avi": 8427,
    "L_angelo_del_male_1998RE_DVDRip.avi": 531309,
    "La Mummia 1.avi": 564,
    "La mummia 2 - Il ritorno.mkv": 1734,
    "La Mummia - La Tomba Dell Imperatore Dragone (2008).avi": 1735,
    "La.Mummia.2017.iTALiAN.BDRip.XviD-CYBER.avi": 282035,
    "Le Belve (2012).mkv": 82525,
    "Legendary.2010.iTALiAN.LiMiTED.DVDRip.XviD-SVD.avi": 43922,
    "legendary.2013.BDRip.AC3.DDN.avi": 226672,
    "Life.Non.Oltrep_are.Il.Limite.2017.iTALiAN.MD.TELESYNC.XviD-GENiSYS.avi": 395992,
    "Matrix.avi": 603,
    "Mel.Gibson.Payback-La.Rivincita.Di.Porter.1999.iTALiAN.DVDRip.XviD.avi": 2112,
    "Men In Black - 1997.avi": 607,
    "Men.in.Black.II.1080p.mp4": 608,
    "Men.In.Black.3.2012.avi": 41154,
    "Men.in.Black.International.1080p.mp4": 479455,
    "Monitor.2015.WEBRip.Xvid.AC3.ITA-CB01.avi": 365728,
    "Momentum.2015.1.BDRip.Xvid.AC3.ITA-CB01.avi": 346808,
    "Naruto Shippuden il film - La torre perduta(2010).avi": 50723,
    "Naruto Shippuuden Il Films - La prigione insanguinata (2010).avi": 75624,
    "Nove - 9 - Nine - (Shane Acker)- 2009 ITA Tim Burton [ITA].avi": 12244,
    "Nightmare.(A.Nightmare.On.Elm.Street).-.2010.DVDRip.iTALiAN.ENGLiSH.AAC.x264-DJK.mkv": 23437,
    "Necrepolis.2014.iTALIAN.BRRip.XviD-CB01.avi": 256274,
    "Obiettivo Terra! iTA CB01.TV 1998 TVRip MP3.avi": 30813,
    "Oltre il Gaudo - Across the River (2014) DVDRip AC3 ITA - CB...avi": 448722,
    "One Piece Movie 1 - Per Tutto L'Oro Del Mondo.mp4": 19576,
    "One Piece Movie 2 - Avventura all’Isola Spirale.mp4": 23446,
    "One Piece Movie 3 - Il tesoro del re.avi": 44725,
    "One Piece Movie 4 - Trappola mortale.mp4": 44727,
    "One Piece Movie 5 - La spada delle sette stelle.mkv": 44728,
    "One Piece Movie 6 - L’isola segreta del barone Omatsuri.mp4": 44729,
    "One Piece Movie 7 - I misteri dell’isola meccanica.mp4": 44730,
    "One Piece Movie 8 - Un'amicizia oltre i confini del mare.mp4": 25278,
    "One Piece Movie 9 - Il miracolo dei ciliegi in fiore.mp4": 44731,
    "One Piece Movie 10 - Avventura Sulle Isole Volanti.mkv": 41498,
    "One Piece Movie 11 - L'inseguimento di cappello di paglia.mp4": 79082,
    "One Piece Movie 12 - Film Z.mkv": 176983,
    "One Piece Movie 13 - Gold.mp4": 374205,
    "One Piece Movie 14 - Stampede.mp4": 568012,
    "One Piece Movie 15 - Red.mp4": 900667,
    "Outcast - L Ultimo Templare (2014).avi": 289720,
    "Passengers.2016.avi": 274870,
    "Paranormal.Activity.3.2011.iTALiAN.MD.TS.XviD-BmA.avi": 72571,
    "Pollicino.avi": 47437,
    "Your.Name.2016.BDRip.AC3.ITA.CB01.avi": 372058,
    "Ribelle-The.Brave.2012iTALIAN..AC3.BRRip.XviD-Twice.avi": 62177,
    "Ritorno Al Futuro 1.avi": 105,
    "Ritorno Al Futuro 2.avi": 165,
    "Ritorno al Futuro 3.avi": 196,
    "I.Cavalieri.Dello.Zodiaco.La.Leggenda.del.Grande.Tempio.mp4": 287590,
    "I Cavalieri dello Zodiaco - Knights of the Zodiac (2023).mkv": 455476,
    "La Leggenda Dei Guerrieri Scarlatti - I Cavalieri Dello Zodiaco - OAV 3.avi": 66105,
    "Resident evil - L'isola della morte (2023).iTA.BDRip.AC3.x264-WRM.mkv": 1083862,
    "Resident Evil 2 - Apocalypse [DIVX-ITA].avi": 1577,
    "[REC]¹ (2007).mp4": 8329,
    "[REC]² (2009).mp4": 10664,
    "Rec.3.La.Genesi.2012.iTALiAN.MD.BDRip.XviD-BmA.avi": 80280,
    "[REC].4.Apocalypse.2014.iTALiAN.BDRip.XviD-TRL.avi": 185341,
    "Robinson nell'isola dei corsari (Swiss Family Robinson) (Ken Annakin, USA, 1960).avi": 18444,
    "Robin Hood (2010).mkv": 20662,
    "Road.of.the.Dead .2014.BDRip.AC3.ITA-BFD.avi": 290999,
    "Slumber.Il.Demone.del.sonno.2017BDRip.AC3.ITA.SUB.DDV.avi": 463602,
    "7 Seconds.avi": 9721,
    "Sono.Cose.Che.Capitano.Ficarra.E.Picone.2007.iTALiAN.DvDRip.DivX-PdB.avi": 405718,
    "Spiral.Gioch.di.potere.2014.BD_.Xvid.AC3.ITA-CB01.avi": 267376,
    "Sei.Ancora.Qui.2018.iTALiAN.MD.WEBDL.XviD-iSTANCE.avi": 448095,
    "Seven Seconds.avi": 75540,
    "The.Hunters.Cacciatori.Di.Leggende.2013.avi": 231474,
    "The New Family Robinson [1998].avi": 9810,
    "[DivX ITA] Hackers 2 - Operation Takedown.avi": 10429,
    "Ted.2.2015.iTALiAN.LD.WEBRip.R6.XviD-CriMiNaL.avi": 214756,
    "The Awakening 1921 Il Mistero Di Rockford (2011).mkv": 77949,
    "The.Breach.L.Infiltrato.2007.italian.dvdrip.ac3.Thriller.SilverGroOve.avi": 4169,
    "The.Wiked.Gift.2017.DVDRip.Xvid.AC3.ITA.CB01.avi": 468904,
    "The broken Key.avi": 477278,
    "The.Signal.2014.BDRip.XviD.AC3.iTALIAN-RDF.avi": 242095,
    "The.Tomorrow.Series.Il.Domani.Che.Verra.2010.iTALiAN.MD.BDRip.XviD-BmA.avi": 43930,
    "Terminator 2 (1991) BDRip.720p.x264.Ita.mkv": 280,
    "Transformers 2 - La vendetta del caduto.mkv": 8373,
    "Transformers 3.mkv": 38356,
    "Transformers.4.L.Era.Dell.Estinzione.2014.iTALiAN.BDRip.XviD-TRL.avi": 91314,
    "Transporter.3.2008.iTALiAN.LD.DVDRip.XviD-BLUWORLD.avi": 13387,
    "Trash.2014.iTALiAN.BDRip.XviD-TRL.avi": 206563,
    "The.bride.nevesta.2017.BDRip.AC3.ITA.DDV": 422715,
    "The Twilight Breaking Dawn Prima Parte (2011).mp4": 50619,
    "The Twilight Breaking Dawn Seconda Parte (2012).mp4": 50620,
    "The Twilight Saga Eclipse (2010).mkv": 24021,
    "Unbreakable-CB01.avi": 9741,
    "Wake.2010.iTALiAN.DVDRip.XviD-TRL.avi": 466153,
    "Vampire.2011.BD_.Xvid.AC3.ITA.CB01.avi": 116248,
    "X-Men 2.avi": 36658,
    "Warlock.1993.iTALiAN._.x264-NLW.mkv": 24126,
    "Welcome.To.The.Jungle.2013.ITALiAN.AC3.BRRip.XviD-TTN.avi": 205724,
    "Wolf.Creek.2.2013.iTALiAN.MD.BDRip.XviD-iNCOMiNG.avi": 199534,
    "Kill.Em.All.Uccidili.tutti.2017.BDRip.AC3.ITA.CB01.avi": 150230,
    "Thor ragnarock - 2017.avi": 284053,
    "i Cacciatori di tesori cronache delle tribu fantasma 2015.avi": 364324,
    "Moonacre - I segreti dell ultima luna.avi": 18032,
    "Somnia.2015.iTALiAN.MD.WEBRip.XviD-FLASH.avi": 301804,
    "Atlantis.2011.iTALiAN.AC3.BRRip.XviD-GBM.avi": 83975,
    "Area.407.2012.BDRip.Xvid.AC3.ITA-CB01.avi": 92393,
    "the.mermaid.2016.(sub ita).mkv": 381890,
    "Ghost.In.The.Shell.2017.iTALiAN.MD.WEBRip.R3.XviD-GENiSYS.avi": 315837,
    "Halloween.2007.iTALiAN.PROPER.MD.DVDRip.XviD-iMC.avi": 2082,
    "La.Cosa.2011.iTALiAN.AC3.BRRip.XviD-TSR.avi": 60935,
    "Love.And.Monsters.2020.iTALiAN.BDRiP.XviD-PRiME.avi": 590223,
    "Nightmare.-.Dal.profondo.della.notte.1080p.mp4": 377,
    "A.Nightmare.on.Elm.Street.Part.2.Freddy's.Revenge.1080p.mp4": 10014,
    "Nightmare.3.-.I.guerrieri.del.sogno.1080p.mp4": 10072,
    "A.Nightmare.on.Elm.Street.4.The.Dream.Master.1080p.mp4": 10131,
    "Nightmare.5.-.Il.mito.1080p.mp4": 10160,
    "Nightmare 6 - La Fine (1991).avi": 11284,
    "Nightmare 7 Nuovo Incubo.avi": 11596,
    "Black.Panther.2018.iTALiAN.MD.BDRip.XViD-DDLV.avi": 284054,
    "Hansel E Gretel - Cacciatori Di Streghe (2013).mkv": 60304,
    "Fairytale.2012.iTALiAN.DVDRip.XviD-C0P.avi": 159211,
    "Lei io & lui _ Me and Him (1989)_VHSrip.avi": 252407,
    "Enola.Holmes.1080p.mp4": 497582,
    "Enola.Holmes.2.1080p.mp4": 829280,
    "Time.Trap.1080p.mp4": 455839,
    "Jurassic.Park.1080p.mp4": 329,
    "Il.mondo.perduto.-.Jurassic.Park.1080p.mp4": 330,
    "Jurassic.Park.III.1080p.mp4": 331,
    "Jurassic.World.1080p.mp4": 135397,
    "Jurassic.World.–.Il.regno.distrutto.1080p.mp4": 351286,
    "Jurassic.World.-.Il.dominio.1080p.mp4": 507086,
    "Jurassic.World.Rebirth.1080p.mp4": 1234821,
    "IP.Man.-.Le.origini.1080p.mp4": 1270629,
    "Ip.Man.2008.iTALiAN.PDTV.avi": 14756,
    "Ip.Man.2.2010.ita.pdtvrip_xvid.avi": 37472,
    "Ip.Man.3.1080p.mp4": 365222,
    "Ip.Man.4.1080p.mp4": 449924,
    "The Legend Is Born - Ip Man (2010).avi": 44249,
    "Ip.Man.The.Final.Fight.1080p.mp4": 182127,
    "Master.Z.-.Ip.Man.Legacy.1080p.mp4": 450001,
    "Ip.Man.Il.Risveglio.1080p.mp4": 875104,
    "IL FANTASTICO MONDO DI PAUL (1976) Film Completo.mp4": "tv:42955",
    "Generazioni.720p.mp4": 193,
    "Star Trek - Primo Contatto.mkv": 199,
    "Star.Trek.-.L insurrezione.1080p.mp4": 200,
    "Star.Trek.-.La.nemesi.1080p.mp4": 201,
    "Animali.fantastici.-.I.segreti.di.Silente.1080p.mp4": 338953,
    "Solo Leveling ReAwakening 2024 - (sub ita).mkv": 1357633,
    "Dual - Il clone - con Karen Gillan, Aaron Paul, Beulah Koale (2022).mkv": 698128,
    "Zombieland.-.Doppio.colpo.1080p.mp4": 338967,
    "Walt Disney - La Spada Nella Roccia.avi": 9078,
    "X-Men L Inizio (2011).avi": 49538,
    "Bobby - Il cucciolo di Edimburgo (Don Chaffey)1961.mkv": 64868,
    "Day Watch - I Guardiani del Giorno 2006 BDRip 1080p Ita Eng Rus x265-NAHOM.mkv": 2269,
    "headspace.avi": 9987,
    "Hook - Capitan Uncino.avi": 879,
    "Il.Canale.2014.BDRip.AC3.ITA.CB01.avi": 265010,
    "Il.Prescelto.(Nicolas.Cage).DvdRip.[By.Caly-AsTrA].160.KBPS.avi": 9708,
    "Wolverine - L'immortale.avi": 76170,
    "Logan.The.Wolverine.2017.avi": 263115,
    "Sherlock.Holmes.2009.iTALiAN.MD.REPACK.TS.XviD-THEMA.avi": 10528,
    "Stargate.Origins.Catherine.1080p.mp4": "tv:72925",
    "Biancaneve (2012).avi": 62764,
    "Stargate.-.Continuum.720p.mp4": 12914,
    "Spider-Man.-.Un.nuovo.universo.720p.mp4": 324857,
    "Spider-Man 2 .avi": 558,
    "Spider-Man.3.720p.mp4": 559,
    "Spider-Man.720p.mp4": 557,
    "L'incredibile.Hulk.1080p.mp4": 1724,
    "Ant-Man.720p.mp4": 102899,
    "Shazam!.720p.mp4": 287947,
    "The.Flash.720p.mp4": 298618,
    "I Fantastici Quattro - Gli inizi (2025).mp4": 617126,
    "Superman (2025).mp4": 1061474,
    "Hunger.Games.Il.canto.della.rivolta.-.Parte.1.720p.mp4": 131631,
    "Hunger.Games.Il.canto.della.rivolta.-.Parte.2.720p.mp4": 131634,
    "Hunger.Games.La.ragazza.di.fuoco.720p.mp4": 101299,
    "Hunger.Games.-.La.ballata.dell'usignolo.e.del.serpente.720p.mp4": 695721,
    "Maze.Runner.-.Il.labirinto.720p.mp4": 198663,
    "Maze.Runner.-.La.fuga.720p.mp4": 294254,
    "Maze.Runner.-.La.rivelazione.720p.mp4": 336843,
    "Venom.1080p.mp4": 335983,
    "Venom.-.La.furia.di.Carnage.1080p.mp4": 580489,
    "Venom.The.Last.Dance.1080p.mp4": 912649,
    "Alita.-.Angelo.della.battaglia.1080p.mp4": 399579,
    "The.bride.nevesta.2017.BDRip.AC3.ITA.DDV.avi": 422715,
    "Ghostbusters.-.Legacy.720p.mp4": 425909,
    "Ghostbusters.-.Minaccia.glaciale.720p.mp4": 967847,
    "Ghostbusters (2016).mp4": 43074,
    "I.mercenari.-.The.Expendables.720p.mp4": 27578,
    "I.mercenari.2.720p.mp4": 76163,
    "I.mercenari.3.720p.mp4": 138103,
    "I.mercenari.4.720p.mp4": 299054,
    "Criminal.2016.iTALiAN.MD.HDTC.XviD-iCODE.avi": 302156,
    "Beetlejuice.Beetlejuice.720p.mp4": 917496,
    "Beetlejuice.-.Spiritello.porcello.1080p.mp4": 4011,
    "City.Hunter.-.Il.film.720p.mp4": 11198,
    "City.Hunter.720p.mp4": 1061990,
    "Mary.Poppins.720p.mp4": 433,
    "Dune.720p.mp4": 438631,
    "Dune.-.Parte.due.720p.mp4": 693134,
    "Robin.Hood.-.Un.uomo.in.calzamaglia.720p.mp4": 8005,
    "Avatar.720p.mp4": 19995,
    "Avatar.-.La.via.dell'acqua.720p.mp4": 76600,
    "I visitatori (1993).mkv": 11687,
    "I visitatori 2 - Ritorno al passato (2000).avi": 10353,
    "I visitatori 3 - Alla conquista dell'America (2001).avi": 56715,
    "I Visitatori 4 -  Liberté, Egalité, Fraternité (2016).avi": 248705,
    "Il.Signore.degli.Anelli.-.Il.ritorno.del.re.720p.mp4": 122,
    "Il.Signore.degli.Anelli.-.La.compagnia.dell'anello.720p.mp4": 120,
    "Il.Signore.degli.Anelli.-.Le.due.torri.720p.mp4": 121,
    "The.Midnight.Man.2016.BDRip.AC3.ITA.DDV-Crew": 492621,
    "Lo.Hobbit.-.Un.viaggio.inaspettato.720p.mp4": 49051,
    "Percy.Jackson.e.gli.dei.dell'Olimpo.-.Il.ladro.di.fulmini.720p.mp4": 32657,
    "Sua Maestà (2011).mkv": 38319,
    "District 9 (2009).mp4": 17654,
    "Alien - La clonazione (1997).mp4": 8078,
    "Alien³ (1992).mp4": 8077,
    "Prometheus (2012).mp4": 70981,
    "Atto di forza (1990).mp4": 861,
    "Total Recall - Atto di forza (2012).mkv": 64635,
    "L.Ultimo.Dei.Templari.iTALiAN.LD.DVDRip.XviD-CriMiNaL.avi": 23047,
    "Transformers.-.Il.risveglio.720p.mp4": 667538,
    "The.Karate.Kid.-.La.leggenda.continua.720p.mp4": 38575,
    "Paradise - P.Cates,W.Aames (1982) [ITA+ENG] - Arky.avi": 23942,
    "Serenity - Fantascienza 2005 divx ita by Giampi.avi": 16320,
    "La casa dei fantasmi (2003).mp4": 10756,
    "La casa dei fantasmi (2023).mp4": 616747,
    "Harry Potter e i Doni della Morte - Parte 2.avi": 12445,
    "Pacific.Rim.-.La.rivolta.720p.mp4": 268896,
    "Underworld.720p.mp4": 277,
    "Underworld.-.Il.risveglio.720p.mp4": 52520,
    "Underworld.La.ribellione.dei.Lycans.720p.mp4": 12437,
    "Underworld.-.Evolution.720p.mp4": 834,
    "Underworld.-.Blood.Wars.1080p.mp4": 346672,
    "The.Conjuring.-.Il.rito.finale.720p.mp4": 1038392,
    "ENCOUNTER.avi": 529483,
    "Fuori.in.60.secondi.720p.mp4": 9679,
    "Furious.2017.avi": 415381,
    "Il messaggero.avi": 18781,
    "Insidious.-.La.porta.rossa.1080p.mp4": 614479,
    "La.fine.2018.WEBRip.AC3.ITA.CB01.avi": 475210,
    "Secret.Defense.2008.iTALiAN.PDTV.x264-AGRESTiC.avi": 18940,
    "Super 8 (2011).mkv": 37686,
    "Tempo.limite.2016.BD_.Xvid.AC3.ITA-CB01.avi": 257440,
    "The adventurer - Il mistero dello scrigno di Mida (2013) .avi": 227707,
    "The.First.2014.WEBRip.Xvid.AC3.ITA.CB01.avi": 413300,
    "The Island.mkv": 1635,
    "The Midnight Man (2016).avi": 492621,
    "The.Operator.2015.BDRip.AC3.ITA.CB01.avi": 329289,
    "Neverland (2011).mkv": "tv:43720",
    "[DivX - ITA] Walking Life - Richard Linklater.avi": 9081,
    "Dark.Memories.2006.iTALiAN.LiMiTED.DVDRip.XviD-C14K.avi": 10114,
    "Cub - Piccole prede 2014 AC3 DVDRip ITA.avi": 284270,
    "Plus One (2013).avi": 176068,
    "Unbreakable-Il.Predestinato.avi": 9741,
    "The Divide (2011).mkv": 38541,
    "Terminator.3.-.Le.macchine.ribelli.720p.mp4": 296,
    "La.Missione.Dei.Quattro.Cavalieri.2006.iTALiAN.TVRip.XviD-iLLEGALWEED.avi": "tv:31760",
    "The.Perfect.Weapon.2016.BDRip.AC3.ITA.CB01.avi": 416149,
    "X-Men.-.Dark.Phoenix.1080p.mp4": 320288,
    "Combustion.2013.iTALiAN.BDRip.XviD-TRL.avi": 141015,
    "[Anime ITA] Laputa - Il Castello Nel Cielo (Hayao Miyazaki).avi": 10515,
}

    override_ids = {k.lower(): v for k, v in override_ids.items()}

    files = trova_file_video(ROOT_DIR)
    start_html_log(len(files))
    risultati = []
    non_trovati = []

    log(f"Trovati {len(files)} file video.")
    for i, path in enumerate(files, 1):
        nomefile = os.path.basename(path)
        titolo, anno = estrai_titolo_anno(nomefile)
        titolo_pulito = pulisci_titolo(titolo)
        titolo_finale = migliora_titolo(titolo_pulito)
        note = "" if titolo_finale == titolo_pulito else f"Corretto da '{titolo_pulito}' a '{titolo_finale}'"
        key = nomefile.lower()
        log(f"   🔁 Confronto override con chiave: '{key}'")

        log(f"\n[{i}/{len(files)}] 🎬 {nomefile}")
        log(f"   ➤ Titolo (grezzo)     : {titolo}")
        log(f"   ➤ Titolo pulito       : {titolo_pulito}")
        log(f"   ➤ Titolo finale usato : {titolo_finale}")

        is_from_tv = False  # <<< NUOVO flag

        if key in override_ids:
            raw_val = override_ids[key]
            src_type, src_id = parse_override_value(raw_val)
            if src_type == 'tv':
                if src_id is None:
                    log("   ⚠️ Override TV non valido (id mancante). Registro come non trovato.")
                    affidabilita = "Override TV NON valido"
                    dettagli = {
                        "titolo": titolo_finale,
                        "anno": "N/D",
                        "generi": [],
                        "attori": [],
                        "poster_url": "",
                        "voto": "N/D",
                        "durata": 0,
                        "descrizione": "",
                        "url": ""
                    }
                    non_trovati.append(nomefile)
                else:
                    log(f"   ⚙️  Override forzato: tv:{src_id} (metadati da SERIE TV)")
                    affidabilita = "Override (TV)"
                    dettagli = dettagli_tv_as_film(src_id)
                    is_from_tv = True
            else:
                log(f"   ⚙️  Override forzato ID: {src_id}")
                affidabilita = "Alta"
                dettagli = dettagli_tmdb(src_id)
        else:
            ricerca, affidabilita = cerca_tmdb(titolo_finale)
            if not ricerca:
                ricerca, affidabilita = cerca_tmdb(titolo_finale, lingua="en-US")

            if not ricerca:
                log("   ❌ Nessun risultato trovato. Registrazione con dati vuoti.")
                dettagli = {
                    "titolo": titolo_finale,
                    "anno": "N/D",
                    "generi": [],
                    "attori": [],
                    "poster_url": "",
                    "voto": "N/D",
                    "durata": 0,
                    "descrizione": "",
                    "url": ""
                }
                non_trovati.append(nomefile)
            else:
                film_id, _, _ = ricerca
                dettagli = dettagli_tmdb(film_id)

        # --- Poster: salvo sempre in poster_films (anche se da TV) ---
        poster_path = ""
        if dettagli.get("poster_url"):
            img_name = os.path.splitext(nomefile)[0] + ".jpg"
            poster_path = os.path.join(POSTER_DIR, img_name)
            try:
                r = SESSION.get(dettagli["poster_url"], timeout=POSTER_TIMEOUT)
                r.raise_for_status()
                img_data = r.content
                with open(poster_path, "wb") as f:
                    f.write(img_data)
            except Exception as e:
                log(f"   ⚠️ Errore poster: {e}")
                poster_path = ""


        log("   📄 DETTAGLI:")
        log(f"      • File         : {path}")
        for k, v in dettagli.items():
            if isinstance(v, list):
                log(f"      • {k.capitalize():<12}: {', '.join(v) or 'N/D'}")
            else:
                log(f"      • {k.capitalize():<12}: {v}")
        log(f"      • Poster Path  : {poster_path or 'Nessun poster salvato'}")
        log(f"      • Affidabilità : {affidabilita}")
        log(f"      • is_from_tv   : {is_from_tv}")
        log(f"      • Note         : {note or '-'}")

        risultati.append({
            "file": path,
            **dettagli,
            "poster_path": poster_path.replace("/", "\\"),
            "affidabilita": affidabilita,
            "is_from_tv": is_from_tv,          # <<< NUOVO campo nel JSON
            "note": note
        })

    with open(OUTPUT_JSON, "w", encoding="utf-8") as f:
        json.dump(risultati, f, ensure_ascii=False, indent=4)

    if non_trovati:
        with open(NOT_FOUND_FILE, "w", encoding="utf-8") as f:
            f.writelines([n + "\n" for n in non_trovati])

    log(f"\n✅ Completato. Trovati: {len(risultati)} | Non trovati: {len(non_trovati)}")
    end_html_log()

if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        import traceback
        print("ERRORE GRAVE:", e)
        traceback.print_exc()
        input("Premi INVIO per uscire...")
