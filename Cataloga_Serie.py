import os
import json
import requests
from guessit import guessit
import re
import time
import sys

# --- LINGUE ---
LANG_PRIMARY  = "it-IT"
LANG_FALLBACK = "en-US"

def is_placeholder(title: str, ep_num: int) -> bool:
    """Riconosce titoli segnaposto tipo 'Episodio 5', 'Episode 5', 'Ep. 5', 'E5'."""
    if not title:
        return True
    t = str(title).strip().lower()
    pats = [
        rf"episodio\s*0?{ep_num}$",   # it
        rf"episode\s*0?{ep_num}$",    # en
        rf"ep\.?\s*0?{ep_num}$",      # ep 7 / ep. 7
        rf"e\s*0?{ep_num}$",          # e7
    ]
    import re as _re
    for p in pats:
        if _re.fullmatch(p, t):
            return True
    return False


# --- CONFIGURAZIONI ---
# Base directory: se congelato (.exe) usa la cartella dell'eseguibile, altrimenti quella dello script
def APP_DIR():
    try:
        if getattr(sys, "frozen", False):
            return os.path.dirname(os.path.abspath(sys.executable))
    except Exception:
        pass
    return os.path.dirname(os.path.abspath(__file__))
TMDB_API_KEY = '69ebc1982df917ee6acdb3ede8d56714'
TIMEOUT = 10  # Timeout in secondi per le chiamate HTTP
BASE_FOLDER = r"F:\DivX\Altro"
SERIE_FOLDERS = ["SerieTV", "Anime"]

EXT_VIDEO = {'.avi', '.mp4', '.mkv', '.mov', '.wmv', '.flv', '.mpeg'}
# Percorsi di output accanto all'eseguibile/script
POSTER_FOLDER  = os.path.join(APP_DIR(), "poster_series")
OUTPUT_JSON    = os.path.join(APP_DIR(), "catalogo_serie.json")
NOT_FOUND_FILE = os.path.join(APP_DIR(), "episodi_non_trovati.txt")
LOG_HTML       = os.path.join(APP_DIR(), "log_serie.htm")
LOG_FILE       = os.path.join(APP_DIR(), "log_serie.txt")
log_html_file = None

# >>> CONTENITORI: cartelle da appiattire (es. Star Trek, Stargate)
CONTAINER_FOLDERS = ["Star Trek", "Stargate", "Dragon Ball", "The Walking Dead - Series"]
_CONTAINERS_LC = {c.lower() for c in CONTAINER_FOLDERS}
# <<<

# Crea cartella poster se non esiste
os.makedirs(POSTER_FOLDER, exist_ok=True)

# --- OVERRIDE: modifica qui se necessario ---
override_series_ids = {
    "Doctor Who": 57243,
    "1. Star Trek - The Next Generation": 655,
    "2. Star Trek - Deep Space Nine": 580,
    "3. Star Trek - Voyager": 1855,
    "4. Star Trek - Enterprise": 314,
    "5. Star Trek - Discovery": 67198,
    "6. Star Trek - Picard": 85949,
    "7. Star Trek - Strange New Worlds": 103516,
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
    "The Walking Dead": 1402,
    "Naruto": 46260,
    "Naruto Shippuden": 31910,
    "Utopia - subita": 46511,
    "Robottino": 45072,
    "Lamù": 34163,
    "Lamù Urusei": 154524,
    "The Seven Deadly Sins": 62104,
    "The Seven Deadly Sins - Four Knights of the Apocalypse": 218843,
    "Fallout": 106379,
    "Bem il mostro umano": 35410,
    "Stargate SG-1": 4629,
    "Stargate Atlantis": 2290,
    "Stargate SG-U": 5148,
    "Firefly": 1437,
    "Universi Paralleli": 118906,
    "0. Star Trek - Serie Classica": 253,
    "Loop": 93784,
    "Iron Fist": 62127,
    "V - The Series": 75893,
    "V-Visitors": 21494,
    "Farscape": 4271,
    "Black Mirror": 42009,
    "Star Trek Prodigy": 106393,
    "Merlin": 7225,
    "Marvel Zombies": 138505,
    "Sandokan": 43966,
    "Dragon Ball": 12609,
    "Dragon Ball Z": 12971,    
    "Dragon Ball GT": 12697,
    "Dragon Ball Super": 62715,
    "Alice in borderland": 110316,
    
}

# Mappatura manuale delle stagioni
# 2 valori = r(serie_id, stagione_tmdb) -> virtual = tmdb
# 3 valori = r(serie_id, stagione_tmdb, stagione_virtuale)
override_season_ids = {
    r"Bleach\1. SAGA INTRODUTTIVA - 1-20": (30984, 1, 1),
    r"Bleach\2. SAGA DELLA SOUL SOCIETY - INFILTRAZIONE - 21-41": (30984, 1, 2),
    r"Bleach\3. SAGA DELLA SOUL SOCIETY - IL SALVATAGGIO DI RUKIA - 42-63": (30984, 1, 3),
    r"Bleach\4. FILLER - BOUNTOU - 64-91": (30984, 1, 4),
    r"Bleach\5. SAGA BOUNT ASSAULT ON SOUL SOCIETY (filler) - 92-109": (30984, 1, 5),
    r"Bleach\6. SAGA DEGLI ARRANCAR - ARRIVO - 110-131": (30984, 1, 6),
    r"Bleach\7. FILLER E INIZIO HUECO MUNDO - 132-151": (30984, 1, 7),
    r"Bleach\8. ARRANCAR - BATTAGLIA A KARAKURA - 152-167": (30984, 1, 8),
    r"Bleach\9. FILLER - NEW CAPTAIN SHUSUKE AMAGAI - 168-189": (30984, 1, 9),
    r"Bleach\10. ARRANCAR - DECISIVE BATTLE OF KARAKURA - 190-205": (30984, 1, 10),
    r"Bleach\11. PAST ARC - 206-212": (30984, 1, 11),
    r"Bleach\12. ARRANCAR - DOWNFALL - 213-229": (30984, 1, 12),
    r"Bleach\13. FILLER - ZANPAKUTO REBELLION - 230-265": (30984, 1, 13),
    r"Bleach\14. ARRANCAR - CONCLUSIONE - 266-316": (30984, 1, 14),
    r"Bleach\15. FULLBRING ARC + FILLER - 317-366": (30984, 1, 15),
    r"Bleach - Thousand Year Blood War\Serie 1": (30984, 2, 1),
    r"Bleach - Thousand Year Blood War\Serie 2": (30984, 2, 2),
    r"Bleach - Thousand Year Blood War\Serie 3": (30984, 2, 3),
    r"Le terrificanti avventure di Sabrina\Stagione 1": (79242, 1, 1),
    r"Le terrificanti avventure di Sabrina\Stagione 2": (79242, 1, 2),
    r"Le terrificanti avventure di Sabrina\Stagione 3": (79242, 2, 3),
    r"Le terrificanti avventure di Sabrina\Stagione 4": (79242, 2, 4),
    r"Star Trek\6. Star Trek - Picard\Stagione 1": (85949, 1),
    r"Star Trek\6. Star Trek - Picard\Stagione 2": (85949, 2),
    r"Star Trek\6. Star Trek - Picard\Stagione 3": (85949, 3),
    r"L'attacco dei giganti\Stagione 1": (1429, 1),
    r"L'attacco dei giganti\Stagione 2": (1429, 2),
    r"L'attacco dei giganti\Stagione 3": (1429, 3),
    r"L'attacco dei giganti\Stagione 4": (1429, 4),
    r"L'attacco dei giganti\Stagione 5": (1429, 5),
    r"Solo Leveling\Stagione 1": (127532, 1, 1),
    r"Solo Leveling\Stagione 2": (127532, 1, 2),
    r"12 Monkeys\1° Stagione": (60948, 1),
    r"12 Monkeys\2° Stagione": (60948, 2),
    r"Naruto Shippuden\Stagione 12 - Saga del controllo dell’Enneacoda e dell'incontro del destino - Ep. 243-275": (31910, 12),
    r"One Piece ITA\Stagione 8 - Water Seven - Ep. 229-263": (37854, 8),
    r"One Piece ITA\Stagione 9 - Enies Lobby - Ep. 264-336": (37854, 9),
    r"Doctor Who\14ª stagione": (239770, 0, 14),
    r"Doctor Who\15ª stagione": (239770, 1, 15),
    r"Doctor Who\16ª stagione": (239770, 2, 16),
    r"Lamù Urusei\Stagione 1": (154524, 1, 1),
    r"Lamù Urusei\Stagione 2": (154524, 1, 2),
    r"The Seven Deadly Sins\Stagione 1": (62104, 1, 1),
    r"The Seven Deadly Sins\Stagione 2": (62104, 2, 2),
    r"The Seven Deadly Sins\Stagione 3": (62104, 3, 3),
    r"The Seven Deadly Sins\Stagione 4": (62104, 4, 4),
    r"The Seven Deadly Sins - Four Knights of the Apocalypse\Stagione 1": (218843, 1, 1),
    r"The Seven Deadly Sins - Four Knights of the Apocalypse\Stagione 2": (218843, 1, 2),
    r"Bem il mostro umano\Stagione 1": (35410, 1, 1),
    r"Bem il mostro umano\Stagione 2": (282802, 1, 2),
    r"V - The Series\Stagione 1": (14141, 1, 1),
    r"V - The Series\Stagione 2": (75896, 1, 2),
    r"V - The Series\Stagione 3": (75893, 1, 3),
    r"Farscape\Stagione 5": (224784, 1, 5),
    r"5. Star Trek - Discovery\Stagione 0": (82491, 1, 0),
    r"Star Trek Prodigy\Stagione 1": (106393, 1, 1),
    r"Sandokan\Stagione 1 - Sandokan (1976)": (43966, 1, 1),
    r"Sandokan\Stagione 2 - Sandokan alla riscossa (1977)": (43966, 2, 2), 
    r"Sandokan\Stagione 3 - Il Ritorno di Sandokan (1996)": (43966, 3, 3),
    r"Dragon Ball\Stagione 1 - Saga dell’Empereatore Pilaf": (12609, 1, 1),
    r"Dragon Ball\Stagione 2 - 21° Torneo Tenkaichi": (12609, 1, 2),
    r"Dragon Ball\Stagione 3 - Saga dell’Esercito Red Ribbon": (12609, 1, 3),
    r"Dragon Ball\Stagione 4 - Saga di Uranai Baba": (12609, 1, 4),
    r"Dragon Ball\Stagione 5 - 22° Torneo Tenkaichi": (12609, 1, 5),
    r"Dragon Ball\Stagione 6 - Saga del Gran Demone Piccolo": (12609, 1, 6),
    r"Dragon Ball\Stagione 7 - 23° Torneo Tenkaichi (Piccolo Jr.)": (12609, 1, 7),
    r"Dragon Ball GT\Stagione 1 - Saga di Baby": (12697, 1, 1),
    r"Dragon Ball GT\Stagione 2 - Saga di Super Androide C-17": (12697, 1, 2),
    r"Dragon Ball GT\Stagione 3 - Saga dei Draghi Malvagi": (12697, 1, 3),
    r"Dragon Ball Z\Stagione 0 - OAV": (12971, 0, 0),
    r"Dragon Ball Super\Stagione 1 - Saga di Battaglia degli Dei": (62715, 1, 1),
    r"Dragon Ball Super\Stagione 2 - Saga di Golden Freezer": (62715, 1, 2),
    r"Dragon Ball Super\Stagione 3 - Saga del Torneo Universale 6": (62715, 1, 3),
    r"Dragon Ball Super\Stagione 4 - Saga di Black Goku e Trunks del Futuro": (62715, 1, 4),
    r"Dragon Ball Super\Stagione 5 - Saga del Torneo del Potere": (62715, 1, 5),
    
}

# --- OVERRIDE: poster forzati (serie / stagione) ---
# Valori consentiti:
#  - file_path TMDb, es "/abcXYZ.jpg"  -> verrà risolto in https://image.tmdb.org/t/p/w500{file_path}
#  - URL completo, es "https://mioserver/p.jpg"
# Chiavi:
#  - POSTER_FIX_SERIES: serie_tmdb_id -> valore
#  - POSTER_FIX_SEASON: (serie_tmdb_id, season_num) -> valore
POSTER_FIX_SERIES = {
    # Esempio: forza poster principale per la serie Sandokan (TMDb id 43966)
    # 43966: "/kAbc12345.jpg",
    # oppure URL esterno
    # 43966: "https://mioserver.local/poster_sandokan.jpg",
    
    35410: "/uNnWmkF57cGwHPiVBPr91iOdCXW.jpg", # Bem il mostro umano
    9160: "/6Bb1nLRghswX5VoDlIMBhvF8aEV.jpg", # Candy Candy
    

       
}

POSTER_FIX_SEASON = {
    # Esempio: forza poster per la stagione 2 di Sandokan
    # (43966, 2): "/season2_poster.jpg",
    # oppure URL esterno:
    # (43966, 2): "https://mioserver.local/poster_sandokan_s2.jpg",
    
    (43966, 2): "/pPgjuSJ4lV1hVmimv6Z69ySSTKv.jpg", # Sandokan alla riscossa 
    (43966, 3): "/7OjUJ83oSbMHREREfV0j7miruZi.jpg", # Il ritorno di Sandokan

}

POSTER_FIX_EPISODE = {
    # Esempio: forza poster per l'episodio 2 della stagione 3 di Sandokan
    # (tv_id, stagione, episodio): percorso o URL
    
    (12971, 0, 1): "https://image.tmdb.org/t/p/original/mj1leIktpoPaMdWwGaK7dLzVBJs.jpg",  # Dragon Ball Z - OAV
    (12971, 0, 2): "https://image.tmdb.org/t/p/original/aijrW34gVs9LCZMV1TlMwHv46pW.jpg",  # Dragon Ball Z - OAV
    (12971, 0, 3): "https://image.tmdb.org/t/p/original/ecQSPNlsrfxgp45BaHbvz2GrMhU.jpg",  # Dragon Ball Z - OAV
    (12971, 0, 4): "https://image.tmdb.org/t/p/original/khYquYD8IkafihHphD3tf04Y9gW.jpg",  # Dragon Ball Z - OAV
    (12971, 0, 5): "https://image.tmdb.org/t/p/original/ltOyy7cOBdLsDAoqMfrDSSkNvMA.jpg",  # Dragon Ball Z - OAV
    (12971, 0, 6): "https://image.tmdb.org/t/p/original/qJq7WSxSq39Ox5qbIVp8oAIfZzM.jpg",  # Dragon Ball Z - OAV
    (12971, 0, 7): "https://image.tmdb.org/t/p/original/4iNEe5pXSsrHGmzG2j8d9V7RiVf.jpg",  # Dragon Ball Z - OAV
    (12971, 0, 8): "https://image.tmdb.org/t/p/original/h4cDdIXy460PqmUXJW5hIpuzuNV.jpg",  # Dragon Ball Z - OAV
    (12971, 0, 9): "https://image.tmdb.org/t/p/original/9BzXDUh6ZwzhZPQAU3ZymQx7QwX.jpg",  # Dragon Ball Z - OAV
    (12971, 0, 10): "https://image.tmdb.org/t/p/original/ow1NYr51XtsR7eqgIkFaHhHuroj.jpg",  # Dragon Ball Z - OAV
    (12971, 0, 11): "https://image.tmdb.org/t/p/original/uUqfKIug2KQScGiDA7ffteu6VOz.jpg",  # Dragon Ball Z - OAV
    (12971, 0, 12): "https://image.tmdb.org/t/p/original/a9myjUd8WUOfyT05c4FCiB6B3B5.jpg",  # Dragon Ball Z - OAV
    (12971, 0, 13): "https://image.tmdb.org/t/p/original/qKRi3HsEx43tKrqwKROdlQy5q7p.jpg",  # Dragon Ball Z - OAV
    (12971, 0, 14): "https://image.tmdb.org/t/p/original/qPZkI3ZMpr0Zr4xXVhIFMPyyS2t.jpg",  # Dragon Ball Z - OAV
    (12971, 0, 15): "https://image.tmdb.org/t/p/original/yhnQGRKOcAehfLBDYWTDu14QGum.jpg",  # Dragon Ball Z - OAV
} 

#POSTER_FIX_EPISODE[(12971, 0, 1)] = "https://image.tmdb.org/t/p/original/mj1leIktpoPaMdWwGaK7dLzVBJs.jpg"
 

override_episode_ids = {
    "L'Ombra Dello Scorpione - 1 - La peste.avi": (9045, 1, 1),
    "L'ombra Dello Scorpione - 2a parte - I sogni.avi": (9045, 1, 2),
    "L'ombra Dello Scorpione - 3a parte - Il tradimento.avi": (9045, 1, 3),
    "[DIVX - ITA] Stephen King's - L'ombra dello scorpione 4 - Il fondamento.avi": (9045, 1, 4),
    "L'Ombra Dello Scorpione - 5°Tempo - La Verità.avi": (9045, 1, 5),
    "100 - Ritorno a casa.mp4": (9160, 1, 100),
    "101 - Una traccia di memoria.mp4": (9160, 1, 101),
    "102 - Una croce sulla collina di Pony.mp4": (9160, 1, 102),
    "103 - Un viaggio pericoloso.mp4": (9160, 1, 103),
    "104 - Grey Town.mp4": (9160, 1, 104),
    "105 - Arthur.mp4": (9160, 1, 105),
    "106 - Margot.mp4": (9160, 1, 106),
    "107 - Due bravi cuochi.mp4": (9160, 1, 107),
    "108 - Il telegramma.mp4": (9160, 1, 108),
    "109 - Lacrime di un piccolo cow-boy.mp4": (9160, 1, 109),
    "110 - Neal.mp4": (9160, 1, 110),
    "111 - Albert riacquista la memoria.mp4": (9160, 1, 111),
    "112 - Il tranello.mp4": (9160, 1, 112),
    "113 - Stear.mp4": (9160, 1, 113),
    "114 - Matrimonio a sorpresa.mp4": (9160, 1, 114),
    "115 - La verità.mp4": (9160, 1, 115),
    "2x01 - 'Non sei di grado E, vero' - Solo Leveling.mp4": (127532, 1, 13),
    "2x02 - 'Suppongo che tu non ne sia consapevole' - Solo Leveling.mp4": (127532, 1, 14),
    "2x03 - 'C'è ancora molta strada da fare' - Solo Leveling.mp4": (127532, 1, 15),
    "2x04 - 'Bisogna smetterla di fingere' - Solo Leveling.mp4": (127532, 1, 16),
    "2x05 - 'Ecco cosa siamo addestrati a fare' - Solo Leveling.mp4": (127532, 1, 17),
    "2x06 - 'Non guardare dall'alto in basso i miei ragazzi' - Solo Leveling.mp4": (127532, 1, 18),
    "2x07 - 'Il 10° cacciatore di rango S' - Solo Leveling.mp4": (127532, 1, 19),
    "2x08 - 'Guardare in alto mi stava stancando' - Solo Leveling.mp4": (127532, 1, 20),
    "2x09 - 'Ne è valsa la pena' - Solo Leveling.mp4": (127532, 1, 21),
    "2x10 - 'Abbiamo bisogno di un eroe' - Solo Leveling.mp4": (127532, 1, 22),
    "2x11 - 'Diventerà ancora più intenso' - Solo Leveling.mp4": (127532, 1, 23),
    "2x12 - 'Sei il re degli umani' - Solo Leveling.mp4": (127532, 1, 24),
    "2x13 - 'Verso il prossimo obiettivo' - Solo Leveling.mp4": (127532, 1, 25),
    "S02E01 - 'Gli ultimi 9 giorni' - Bleach - Thousand Year Blood War.mp4": (30984, 2, 14),
    "S02E02 - 'Pace dalle ombre' - Bleach - Thousand Year Blood War.mp4": (30984, 2, 15),
    "S02E03 - 'La violenza basilare' - Bleach - Thousand Year Blood War.mp4": (30984, 2, 16),
    "S02E04 - 'Cuore di lupo' - Bleach - Thousand Year Blood War.mp4": (30984, 2, 17),
    "S02E05 - 'Furore a bordo ring' - Bleach - Thousand Year Blood War.mp4": (30984, 2, 18),
    "S02E06 - 'La bianca foschia' - Bleach - Thousand Year Blood War.mp4": (30984, 2, 19),
    "S02E07 - 'Io sono il filo della lama' - Bleach - Thousand Year Blood War.mp4": (30984, 2, 20),
    "S02E08 - 'La stella senza testa' - Bleach - Thousand Year Blood War.mp4": (30984, 2, 21),
    "S02E09 - 'Zombie allo scoperto' - Bleach - Thousand Year Blood War.mp4": (30984, 2, 22),
    "S02E10 - 'Zombie allo scoperto 2' - Bleach - Thousand Year Blood War.mp4": (30984, 2, 23),
    "S02E11 - 'Troppo presto per vincere troppo tardi per sapere' - Bleach - Thousand Year Blood War.mp4": (30984, 2, 24),
    "S02E12 - 'Il padrone' - Bleach - Thousand Year Blood War.mp4": (30984, 2, 25),
    "S02E13 - 'Nero' - Bleach - Thousand Year Blood War.mp4": (30984, 2, 26),
    "S03E01 - 'A' - Bleach - Thousand Year Blood War.mp4": (30984, 2, 27),
    "S03E02 - 'UCCIDI IL RE' - Bleach - Thousand Year Blood War.mp4": (30984, 2, 28),
    "S03E03 - 'IL BRACCIO OSCURO' - Bleach - Thousand Year Blood War.mp4": (30984, 2, 29),
    "S03E04 - 'IL TRADITORE' - Bleach - Thousand Year Blood War.mp4": (30984, 2, 30),
    "S03E05 - 'CONTRO IL GIUDIZIO' - Bleach - Thousand Year Blood War.mp4": (30984, 2, 31),
    "S03E06 - 'IL NEONATO SACRO' - Bleach - Thousand Year Blood War.mp4": (30984, 2, 32),
    "S03E07 - 'IL PORTALE DEL SOLE' - Bleach - Thousand Year Blood War.mp4": (30984, 2, 33),
    "S03E08 - 'BABY, TI TENGO LA MANO' - Bleach - Thousand Year Blood War.mp4": (30984, 2, 34),
    "S03E09 - 'NON INSEGUIRE UN'OMBRA' - Bleach - Thousand Year Blood War.mp4": (30984, 2, 35),
    "S03E10 - 'BABY, TI TENGO LA MANO 2 [NON FINISCE MAI IL MIO SOGNO]' - Bleach - Thousand Year Blood War.mp4": (30984, 2, 36),
    "S03E11 - 'OMBRE DISSOLTE' - Bleach - Thousand Year Blood War.mp4": (30984, 2, 37),
    "S03E12 - 'AMICO' - Bleach - Thousand Year Blood War.mp4": (30984, 2, 38),
    "S03E13 - 'LA RISPOSTA EVIDENTE' - Bleach - Thousand Year Blood War.mp4": (30984, 2, 39),
    "S03E14 - 'LE MIE ULTIME PAROLE' - Bleach - Thousand Year Blood War.mp4": (30984, 2, 40),
    "5x01 - 'Il gigante bestia' - L'attacco dei giganti.mp4": (1429, 4, 17),
    "5x02 - 'Sono a casa' - L'attacco dei giganti.mp4": (1429, 4, 18),
    "5x03 - 'Verso sud-ovest' - L'attacco dei giganti.mp4": (1429, 4, 19),
    "5x04 - 'Soldato' - L'attacco dei giganti.mp4": (1429, 4, 20),
    "5x05 - 'Historia' - L'attacco dei giganti.mp4": (1429, 4, 21),
    "5x06 - 'Guerriero' - L'attacco dei giganti.mp4": (1429, 4, 22),
    "5x07 - 'Attacco, proiezione, sottomissione' - L'attacco dei giganti.mp4": (1429, 4, 23),
    "5x08 - 'Inseguitori' - L'attacco dei giganti.mp4": (1429, 4, 24),
    "5x09 - 'Apertura' - L'attacco dei giganti.mp4": (1429, 4, 25),
    "5x10 - 'Bambini' - L'attacco dei giganti.mp4": (1429, 4, 26),
    "5x11 - 'Carica' - L'attacco dei giganti.mp4": (1429, 4, 27),
    "5x12 - 'Urla' - L'attacco dei giganti.mp4": (1429, 4, 28),
    "2x12 - 'Capitolo dodici L'Epifania' - Le terrificanti avventure di Sabrina.mkv": (79242, 1, 12),
    "2x13 - 'Capitolo tredici La passione di Sabrina Spellman' - Le terrificanti avventure di Sabrina.mkv": (79242, 1, 13),
    "2x14 - 'Capitolo quattordici Lupercalia' - Le terrificanti avventure di Sabrina.mkv": (79242, 1, 14),
    "2x15 - 'Capitolo quindici Le cinque chiavi del terrore' - Le terrificanti avventure di Sabrina.mkv": (79242, 1, 15),
    "2x16 - 'Capitolo sedici Blackwood' - Le terrificanti avventure di Sabrina.mkv": (79242, 1, 16),
    "2x17 - 'Capitolo diciassette I missionari' - Le terrificanti avventure di Sabrina.mkv": (79242, 1, 17),
    "2x18 - 'Capitolo diciotto I miracoli di Sabrina Spellman' - Le terrificanti avventure di Sabrina.mkv": (79242, 1, 18),
    "2x19 - 'Capitolo diciannove La mandragola' - Le terrificanti avventure di Sabrina.mkv": (79242, 1, 19),
    "2x20 - 'Capitolo venti Il valzer di Mefisto' - Le terrificanti avventure di Sabrina.mkv": (79242, 1, 20),
    "3x21 - 'Capitolo ventuno Il cuore all'inferno' - Le terrificanti avventure di Sabrina.mkv": (79242, 2, 1),
    "3x22 - 'Capitolo ventidue Portami all'inferno' - Le terrificanti avventure di Sabrina.mkv": (79242, 2, 2),
    "3x23 - 'Capitolo ventitré Pesante è la corona' - Le terrificanti avventure di Sabrina.mkv": (79242, 2, 3),
    "3x24 - 'Capitolo ventiquattro La luna della lepre' - Le terrificanti avventure di Sabrina.mkv": (79242, 2, 4),
    "3x25 - 'Capitolo venticinque Il diavolo dentro' - Le terrificanti avventure di Sabrina.mkv": (79242, 2, 5),
    "3x26 - 'Capitolo ventisei Tutte quante streghe' - Le terrificanti avventure di Sabrina.mkv": (79242, 2, 6),
    "3x27 - 'Capitolo ventisette Il bacio di Giuda' - Le terrificanti avventure di Sabrina.mkv": (79242, 2, 7),
    "3x28 - 'Capitolo ventotto Sabrina è leggenda' - Le terrificanti avventure di Sabrina.mkv": (79242, 2, 8),
    "4x29 - 'Capitolo ventinove L'Oscurità sinistra' - Le terrificanti avventure di Sabrina.mkv": (79242, 2, 9),
    "4x30 - 'Capitolo trenta Un ospite indesiderato' - Le terrificanti avventure di Sabrina.mkv": (79242, 2, 10),
    "4x31 - 'Capitolo trentuno Lo Strano' - Le terrificanti avventure di Sabrina.mkv": (79242, 2, 11),
    "4x32 - 'Capitolo trentadue Il Genio della perversione' - Le terrificanti avventure di Sabrina.mkv": (79242, 2, 12),
    "4x33 - 'Capitolo trentatré Deus ex machina' - Le terrificanti avventure di Sabrina.mkv": (79242, 2, 13),
    "4x34 - 'Capitolo trentaquattro I ritornati' - Le terrificanti avventure di Sabrina.mkv": (79242, 2, 14),
    "4x35 - 'Capitolo trentacinque L'eterno' - Le terrificanti avventure di Sabrina.mkv": (79242, 2, 15),
    "4x36 - 'Capitolo trentasei Le montagne della follia' - Le terrificanti avventure di Sabrina.mkv": (79242, 2, 16),
    "3x01 - 'Nessuna Pietà Parte 1 e 2' - Z Nation.mp4": (61345, 3, 1),
    "3x02 - 'Gli sterminatori' - Z Nation.flv": (61345, 3, 2),
    "12x262 - 'È guerra!' - Naruto Shippuden.mp4": (31910, 12, 262),
    "12x263 - 'Sai e Shin' - Naruto Shippuden.mp4": (31910, 12, 263),
    "12x264 - 'I segreti della Resurrezione' - Naruto Shippuden.mp4": (31910, 12, 264),
    "12x265 - 'Il ritorno di un vecchio nemico' - Naruto Shippuden.mp4": (31910, 12, 265),
    "8x262 - 'Un semplice piano di fuga' - One Piece ITA.mp4": (37854, 8, 262),
    "8x263 - 'L'isola giudiziaria' - One Piece ITA.mp4": (37854, 8, 263),
    "9x264 - 'Preparativi per l'attacco' - One Piece ITA.mp4": (37854, 9, 264),
    "9x265 - 'Attacco a Enies Lobby' - One Piece ITA.mp4": (37854, 9, 265),
    "14x01 - 'The Star Beast' - Doctor Who.mp4": (239770, 0, 1),
    "14x02 - 'Wild Blue Yonder' - Doctor Who.mp4": (239770, 0, 2),
    "14x03 - 'The Giggle' - Doctor Who.mp4": (239770, 0, 3),
    "14x04 - 'The Church on Ruby Road' - Doctor Who.mp4": (239770, 0, 4),
    "14x05 - 'Gioia ai Mondi' - Doctor Who.mp4": (239770, 0, 5),
    "15x01 - 'La stazione spaziale dei bambini' - Doctor Who.mp4": (239770, 1, 1),
    "15x02 - 'Maestro' - Doctor Who.mp4": (239770, 1, 2),
    "15x03 - 'L'Algoritmo della morte' - Doctor Who.mp4": (239770, 1, 3),
    "15x04 - 'Il cerchio delle fate' - Doctor Who.mp4": (239770, 1, 4),
    "15x05 - 'Il pianeta dei mostri' - Doctor Who.mp4": (239770, 1, 5),
    "15x06 - 'Nessuno è quel che sembra' - Doctor Who.mp4": (239770, 1, 6),
    "15x07 - 'Il dio della morte' - Doctor Who.mp4": (239770, 1, 7),
    "15x08 - 'Morte e Rinascita' - Doctor Who.mp4": (239770, 1, 8),
    "16x01 - 'La Rivoluzione dei Robot' - Doctor Who.mp4": (239770, 2, 1),
    "16x02 - 'LUX' - Doctor Who.mp4": (239770, 2, 2),
    "16x03 - 'Profondità otto chilometri' - Doctor Who.mp4": (239770, 2, 3),
    "16x04 - 'Il cerchio delle fate' - Doctor Who.mp4": (239770, 2, 4),
    "16x05 - 'La storia e il motore' - Doctor Who.mp4": (239770, 2, 5),
    "16x06 - 'IL FESTIVAL DELLA CANZONE INTERSTELLARE' - Doctor Who.mp4": (239770, 2, 6),
    "16x07 - 'IL MONDO DEI DESIDERI' - Doctor Who.mp4": (239770, 2, 7),
    "16x08 - 'Morte e Rinascita' - Doctor Who.mp4": (239770, 2, 8),
    "2x01_'Bubblegum delle Fantasie  L'amore supera ogni confine'_Lamù Urusei.mp4": (154524, 1, 24),
    "2x02_'Diluvio di ricordi!  L'album dei ricordi  Visite a domicilio da lacrime ~L'irruente famiglia'_Lamù Urusei.mp4": (154524, 1, 25),
    "2x03_'La giungla addobbata di luci'_Lamù Urusei.mp4": (154524, 1, 26),
    "2x04_'La ladra di fidanzati  La figlia della casata Mizunokoji'_Lamù Urusei.mp4": (154524, 1, 27),
    "2x05_'La figlia della casata Mizunokoji 2'_Lamù Urusei.mp4": (154524, 1, 28),
    "2x06_'Un amore di kotatsu  Lamù si trasforma in mucca  Visite a domicilio da lacrime'.mp4": (154524, 1, 29),
    "2x07_'I paraorecchie paranormali Parentela''_Lamù Urusei.mp4": (154524, 1, 30),
    "2x08_'Apri la porta (1ª parte)'_Lamù Urusei.mp4": (154524, 1, 31),
    "2x09_'Apri la porta (2ª parte)'_Lamù Urusei.mp4": (154524, 1, 32),
    "2x10_'Il fantasma di Mendo  L'ultimo appuntamento'_Lamù Urusei.mp4": (154524, 1, 33),
    "2x11_'Il caso delle percosse sul preside Il giardino segreto'_Lamù Urusei.mp4": (154524, 1, 34),
    "2x12_'Amore ♡ Darling in pericolo!  Le volpi al chiaro di luna'_Lamù Urusei.mp4": (154524, 1, 35),
    "2x13_'Oh, povero Shutaro!'_Lamù Urusei.mp4": (154524, 1, 36),
    "2x14_'Il ritorno di Asuka  Un appuntamento burrascoso (1ª parte)'_Lamù Urusei.mp4": (154524, 1, 37),
    "2x15_'Un appuntamento burrascoso (1ª parte)'_Lamù Urusei.mp4": (154524, 1, 38),
    "2x16_'I promessi sposi sulla spiaggia  Il parasole del folletto'_Lamù Urusei.mp4": (154524, 1, 39),
    "2x17_'La battaglia di una notte  Rischiare la vita a lezione!'_Lamù Urusei.mp4": (154524, 1, 40),
    "2x18_'Il fiore dell'amore e del coraggio'_Lamù Urusei.mp4": (154524, 1, 41),
    "2x19_'Lamù su tutte le furie^ Col cuore in mano'_Lamù Urusei.mp4": (154524, 1, 42),
    "2x20_'Boy meets Girl La mattina dell'addio'_Lamù Urusei.mp4": (154524, 1, 43),
    "2x21_'Boy meets Girl È vero che ti sposi'_Lamù Urusei.mp4": (154524, 1, 44),
    "2x22_'Boy meets Girl Con un animo contorto'_Lamù Urusei.mp4": (154524, 1, 45),
    "2x23_'Boy metts Girl I want you anche se è impossibile'_Lamù Urusei.mp4": (154524, 1, 46),
    "2x01 - 'L'autorità del re' - The Seven Deadly - Sins Four Knights of the Apocalypse.mp4": (218843, 1, 25),
    "2x02 - 'La decisione di separarsi' - The Seven Deadly - Sins Four Knights of the Apocalypse.mp4": (218843, 1, 26),
    "2x03 - 'Guinevere' - The Seven Deadly - Sins Four Knights of the Apocalypse.mp4": (218843, 1, 27),
    "2x04 - 'Situazione di stallo' - The Seven Deadly - Sins Four Knights of the Apocalypse.mp4": (218843, 1, 28),
    "2x05 - 'Battaglia nella città-muraglia' - The Seven Deadly - Sins Four Knights of the Apocalypse.mp4": (218843, 1, 29),
    "2x06 - 'La fiamma del ricordo' - The Seven Deadly - Sins Four Knights of the Apocalypse.mp4": (218843, 1, 30),
    "2x07 - 'Il re folle' - The Seven Deadly - Sins Four Knights of the Apocalypse.mp4": (218843, 1, 31),
    "2x08 - 'Il salvatore' - The Seven Deadly - Sins Four Knights of the Apocalypse.mp4": (218843, 1, 32),
    "2x09 - 'La piaga di Behemoth' - The Seven Deadly - Sins Four Knights of the Apocalypse.mp4": (218843, 1, 33),
    "2x10 - 'Cuori in subbuglio' - The Seven Deadly - Sins Four Knights of the Apocalypse.mp4": (218843, 1, 34),
    "2x11 - 'Il ragazzo del destino' - The Seven Deadly - Sins Four Knights of the Apocalypse.mp4": (218843, 1, 35),
    "2x12 - 'Il banchetto dei guerrieri eccezionali' - The Seven Deadly - Sins Four Knights of the Apocalypse.mp4": (218843, 1, 36),
    "2x01 - 'L olmo che chiama il sangue' - Bem il mostro umano.mkv": (282802, 1, 1),
    "2x02 - 'Il mostro della città innevata' - Bem il mostro umano.mkv": (282802, 1, 2),
    "1x01 - 'Parte prima' - V The Series.mkv": (14141, 1, 1),
    "1x02 - 'Parte seconda' - V The Series.mkv": (14141, 1, 2),
    "2x01 - 'The Final Battle - Part I' - V The Series.avi": (75896, 1, 1),
    "2x02 - 'The Final Battle - Part II' - V The Series.avi": (75896, 1, 2),
    "2x03 - 'The Final Battle - Part III' - V The Series.avi": (75896, 1, 3),
    "3x01 - 'Il giorno della liberazione' - V The Series.avi": (75893, 1, 1),
    "3x02 - 'Gli impavidi' - V The Series.avi": (75893, 1, 2),   
    "3x03 - 'Il messaggio' - V The Series.avi": (75893, 1, 3),
    "3x04 - 'Padri e figli' - V The Series.avi": (75893, 1, 4),
    "3x05 - 'La fabbrica' - V The Series.avi": (75893, 1, 5),
    "3x06 - 'Pericolose alleanze' - V The Series.avi": (75893, 1, 6),
    "3x07 - 'Il dissidente' - V The Series.avi": (75893, 1, 7),
    "3x08 - 'Sorelle' - V The Series.avi": (75893, 1, 8),
    "3x09 - 'Il signore della guerra' - V The Series.avi": (75893, 1, 9),
    "3x10 - 'Infiltrazione' - V The Series.avi": (75893, 1, 10),
    "3x11 - 'Tradimento' - V The Series.avi": (75893, 1, 11),
    "3x12 - 'Matrimonio fatale' - V The Series.avi": (75893, 1, 12),
    "3x13 - 'Il campione' - V The Series.avi": (75893, 1, 13),
    "3x14 - 'Giustizia è fatta' - V The Series.avi": (75893, 1, 14),
    "3x15 - 'Eroi a confronto' - V The Series.avi": (75893, 1, 15),
    "3x16 - 'Guerra totale' - V The Series.avi": (75893, 1, 16),
    "3x17 - 'Nel cuore del vulcano' - V The Series.avi": (75893, 1, 17),
    "3x18 - 'Pace in terra' - V The Series.avi": (75893, 1, 18),
    "3x19 - 'Fuga per la vita' - V The Series.avi": (75893, 1, 19),
    "5x01 - 'La guerra dei pacificatori (1ª Parte)' - Farscape.avi": (224784, 1, 1),
    "5x02 - 'La guerra dei pacificatori (2ª Parte)' - Farscape.avi": (224784, 1, 2),
    "s00e01 - 'Fuggiasca' - Short Treks DIS.mp4": (82491, 1, 1),
    "s00e02 - 'Calypso' - Short Treks DIS.mp4": (82491, 1, 2),
    "s00e03 - 'La stella più brillante' - Short Treks DIS.mp4": (82491, 1, 3),
    "s00e04 - 'Il mago delle evasioni' - Short Treks DIS.mp4": (82491, 1, 4),
    "s00e05 - 'Domande e risposte' - Short Treks DIS.mp4": (82491, 2, 1),
    "s00e06 - 'Il problema con Edward' - Short Treks DIS.mp4": (82491, 2, 2),
    "s00e07 - 'Non chiederti' - Short Treks DIS.mp4": (82491, 2, 3),
    "s00e08 - 'Ephraim and Dot' - Short Treks DIS.mkv": (82491, 2, 4),
    "s00e09 - 'La bambina che creò le stelle' - Short Treks DIS.mp4": (82491, 2, 5),
    "s00e10 - 'Figli di Marte' - Short Treks DIS.mp4": (82491, 2, 6),
    #"Doctor.Who.2x00.L.invasione.Di.Natale.avi(i1ysnlh3uv4af).flv": (57243, 0, 2),
    "Doctor.Who.2x00.L.invasione.Di.Natale.avi(i1ysnlh3uv4af).flv": (239770, 2, 0),
    "Doctor Who 2005.6x00.Un Canto Di Natale.(2010 ITA Ep.Speciale).avi": 315620,
    "Doctor Who.9x13.Christmas Special The Husbands of River Song.mkv.mp4": 371759,
    "1x00 - 'Lo zoo umano' - Star Trek TOS.mp4": (253, 0, 1),
    # Sandokan
    "2x01 - 'Sandokan alla riscossa - Parte 1 (1977)' - Sandokan.mkv": 104246,
    "2x02 - 'Sandokan alla riscossa - Parte 2 (1977)' - Sandokan.mkv": 104246,
    "3x01 - 'Il Ritorno Di Sandokan - 1ª Parte' - Sandokan.avi": (43966, 3, 1),
    "3x02 - 'Il Ritorno Di Sandokan - 2ª Parte' - Sandokan.avi": (43966, 3, 2),
    "3x03 - 'Il Ritorno Di Sandokan - 3ª Parte' - Sandokan.avi": (43966, 3, 3),
    "3x04 - 'Il Ritorno Di Sandokan - 4ª Parte' - Sandokan.avi": (43966, 3, 4),
    # Dragon Ball Z - OAV
    "Dragonball Z - OAV - 01 - La Vendetta Divina.mp4": (12971, 0, 1),
    "DragonBall Z - OAV - 02 - Il Più Forte Del Mondo.mp4": (12971, 0, 2),
    "Dragonball Z - OAV - 03 - La Grande Battaglia Per Il Destino Del Mondo.mp4": (12971, 0, 3),
    "Dragonball Z - OAV - 04 - La Sfida Dei Guerrieri Invincibili.avi": (12971, 0, 4),
    "Dragonball Z - OAV - 05 - Il Destino Dei Saiyan.mp4": (12971, 0, 5),
    "Dragonball Z - OAV - 06 - L'invasione Di Neo Namek.avi": (12971, 0, 6),
    "Dragonball Z - OAV - 07 - I Tre Super Saiyan.avi": (12971, 0, 7),
    "Dragonball Z - OAV - 08 - Il Super Saiyan Della Leggenda.avi": (12971, 0, 8),
    "Dragonball Z - OAV - 09 - La Minaccia Del Demone Malvagio.avi": (12971, 0, 9),
    "Dragonball Z - OAV - 10 - Sfida Alla Leggenda.mp4": (12971, 0, 10),
    "Dragonball Z - OAV - 11 - I'irriducibile Bio-Combattente.avi": (12971, 0, 11),
    "Dragonball Z - OAV - 12 - Il Diabolico Guerriero Degli Inferi.avi": (12971, 0, 12),
    "Dragonball Z - OAV - 13 - L'eroe Del Pianeta Conuts,mp4": (12971, 0, 13),
    "Dragonball Z - OAV - 14 - Special 01 - Le Origini Del Mito.avi": (12971, 0, 14),
    "Dragonball Z - OAV - 15 - Special 02 - La storia di Trunks.mp4": (12971, 0, 15),
    
}

def fetch_movie_poster_and_assign(tv_id, season_num, episode_num, episodio, poster_folder=POSTER_FOLDER, tmdb_key=TMDB_API_KEY):
    """
    Se esiste un mapping che forza questo episodio a usare un movie_id,
    recupera la poster del movie e la assegna a episodio['poster_path'] (basename).
    Restituisce True se ha assegnato con successo, False altrimenti.
    """
    # esempio: mapping_episode_to_movie è il dict che usi per forzare (adatta il nome)
    # es: MAPPING_EPISODE_TO_MOVIE[(tv_id, season_num, episode_num)] = movie_id
    key = (tv_id, season_num, episode_num)
    movie_id = None
    if key in globals().get('MAPPING_EPISODE_TO_MOVIE', {}):
        movie_id = globals()['MAPPING_EPISODE_TO_MOVIE'][key]
    # oppure se nel tuo flusso hai un dict locale chiamato POSTER_FIX_EPISODE che contiene 'movie_id'
    # movie_id = POSTER_FIX_EPISODE.get(key, {}).get('movie_id')  # adatta se usi struttura diversa

    if not movie_id:
        return False

    # chiama TMDb movie endpoint per prendere poster_path
    try:
        url = f"https://api.themoviedb.org/3/movie/{int(movie_id)}"
        params = {"api_key": tmdb_key, "language": "en-US"}
        r = requests.get(url, params=params, timeout=10)
        r.raise_for_status()
        data = r.json()
        poster_path = data.get("poster_path")  # es. "/mj1leIktpoPaMdWwGaK7dLzVBJs.jpg"
        if not poster_path:
            return False

        # Risolvi in URL o percorso locale (riusa la tua funzione)
        resolved = resolve_poster_value(poster_path)  # -> probabilmente un URL TMDb
        if not resolved:
            return False

        # scarica e salva localmente, usa basename come nome file
        basename = os.path.basename(poster_path)
        local = scarica_poster(resolved, target_basename=basename)
        if not local:
            return False

        # assegna solo il basename nel JSON per compatibilità con MasFlix
        episodio['poster_path'] = os.path.basename(local)
        episodio['_poster_source'] = f"movie:{movie_id}"
        return True

    except Exception as e:
        # silenzia/ logga a piacere
        # print(f"[WARN] fetch_movie_poster_and_assign failed for movie {movie_id}: {e}")
        return False

# Esempio di uso (disabilitato): invoca dopo aver costruito 'episodio' e i valori tv_id/season/episode
# fetch_movie_poster_and_assign(tv_id, season_num, episode_num, episodio)
# --- Fine snippet ---

TITLE_FIX = {      # ---> Forza i titoli
    # Short Treks (sid=82491)
    (82491, 1, 1): "Fuggiasca",
    (82491, 1, 2): "Calypso",
    (82491, 1, 3): "La stella più brillante",
    (82491, 1, 4): "Il mago delle evasioni",
    (82491, 2, 1): "Domande e risposte",
    (82491, 2, 2): "Il problema con Edward",
    (82491, 2, 3): "Non chiedere",
    (82491, 2, 4): "Ephraim and Dot",
    (82491, 2, 5): "La ragazza che creò le stelle",
    (82491, 2, 6): "Figli di Marte",
    # Star Trek SNW - Terza stagione --> Forzo i titoli da inglese ad italiano
    (103516, 3, 6): "Il sehlat che si mangiò la coda",
    (103516, 3, 7): "Che cos'è una flotta stellare?",
    (103516, 3, 8): "Quattro Vulcaniani e mezzo",
    (103516, 3, 9): "Terrario",
    (103516, 3, 10): "Nuove forme di vita e nuove civiltà",
    # Torchwood Stagione 1 --> Forzo i titoli da inglese ad italiano
    (424, 1, 1): "Tutto cambia",
    (424, 1, 2): "Primo giorno",
    (424, 1, 3): "La macchina dei fantasmi",
    (424, 1, 4): "La donna cibernetica",
    (424, 1, 5): "Le fate cattive",
    (424, 1, 6): "Il villaggio degli orrori",
    (424, 1, 7): "Un amore venuto da lontano",
    (424, 1, 8): "Continuano a uccidere Suzie",
    (424, 1, 9): "L'occhio alieno",
    (424, 1, 10): "Fuori dal tempo",
    (424, 1, 11): "Combattimento",
    (424, 1, 12): "Il capitano Jack Harkness",
    (424, 1, 13): "La fine dei giorni",
    # Torchwood Stagione 2
    (424, 2, 1): "Il ritorno",
    (424, 2, 2): "L'agente dormiente",
    (424, 2, 3): "Fino all'ultimo uomo",
    (424, 2, 4): "Carne",
    (424, 2, 5): "Adam",
    (424, 2, 6): "Reset",
    (424, 2, 7): "La mietitrice di anime",
    (424, 2, 8): "Tra la vita e la morte",
    (424, 2, 9): "Un matrimonio memorabile",
    (424, 2, 10): "Intrappolati in un film",
    (424, 2, 11): "Alla deriva",
    (424, 2, 12): "Frammenti",
    (424, 2, 13): "La fine e il principio",
    # Torchwood Stagione 3
    (424, 3, 1): "I figli della Terra: primo giorno",
    (424, 3, 2): "I figli della Terra: secondo giorno",
    (424, 3, 3): "I figli della Terra: terzo giorno",
    (424, 3, 4): "I figli della Terra: quarto giorno",
    (424, 3, 5): "I figli della Terra: quinto giorno",
    # Torchwood Stagione 4
    (424, 4, 1): "Il nuovo mondo",
    (424, 4, 2): "Esecuzione",
    (424, 4, 3): "Nel cuore della notte",
    (424, 4, 4): "Fuga a Los Angeles",
    (424, 4, 5): "Infiltrata",
    (424, 4, 6): "Intermediari",
    (424, 4, 7): "Peccati immortali",
    (424, 4, 8): "Amore eterno",
    (424, 4, 9): "Il raduno",
    (424, 4, 10): "La fine del miracolo",
    # Utopia Stagione 1 --> Forzo i titoli da inglese ad italiano
    (46511, 1, 1): "Dov’è Jessica Hyde?",
    (46511, 1, 2): "Il manoscritto",
    (46511, 1, 3): "La morte fa parte del gioco",
    (46511, 1, 4): "Delitti e castighi",
    (46511, 1, 5): "Tradimenti",
    (46511, 1, 6): "Fine della missione",
    # Utopia Stagione 2
    (46511, 2, 1): "In principio",
    (46511, 2, 2): "Ricaduta",
    (46511, 2, 3): "Duo infernale",
    (46511, 2, 4): "Gli eletti",
    (46511, 2, 5): "Amnesia parziale",
    (46511, 2, 6): "Il fine giustifica i mezzi",
    # Doctor Who ---> Correzione titoli episodi speciali
    (239770, 2, 0): "L'invasione di Natale",              # <--- ID Tv
    # Special “pre-Moffat” / era RTD spesso appiattiti sulla S04
    (57243, 3, 0):  "La sposa perfetta",                  # Natale 2006
    (57243, 4, 0):  "Il viaggio dei dannati",             # Natale 2007
    (57243, 4, 14): "Un nuovo Dottore",                   # Natale 2008
    (57243, 4, 15): "Il pianeta dei morti",               # Pasqua 2009
    (57243, 4, 16): "L'acqua di Marte",                   # Nov 2009
    (57243, 4, 17): "La fine del tempo – Parte 1",        # Dic 2009
    (57243, 4, 18): "La fine del tempo – Parte 2",        # Gen 2010
    # Specials post-S07
    (57243, 7, 14): "Il giorno del Dottore",              # 2013 (50°)
    (57243, 8, 13): "L'ultimo Natale",                    # 2014
    # Specials era Capaldi (S10)
    (57243, 10, 0):  "Il ritorno del dottor Mysterio",    # Natale 2016
    (57243, 10, 13): "C'era due volte",                   # Natale 2017
    # Chibnall/Whittaker – bridge e post-Flux
    (57243, 12, 0): "Propositi",                          # Capodanno 2019
    (57243, 13, 0): "La rivoluzione dei Dalek",           # Capodanno 2021
    (57243, 13, 7): "La vigilia dei Dalek",               # Capodanno 2022
    (57243, 13, 8): "La leggenda dei Sea Devils",         # Pasqua 2022
    (57243, 13, 9): "Il potere del Dottore",              # Ott 2022
    (57243, 9, 13): "I mariti di River Song",
    (57243, 6, 0): "Un canto di Natale",
    # Farscape ---> Ottimizzazione titoli 5ª stagione
    (224784, 1, 1): "La guerra dei pacificatori (1ª Parte)", 
    (224784, 1, 2): "La guerra dei pacificatori (2ª Parte)",
    # L'ombra dello Scorpione (The Stand, 1994) — quinto capitolo locale
    (9045, 1, 5): "La verità",
    # Black Mirror ---> Forza il titolo dello "S02E04" locale
    (42009, 2, 4): "White Christmas (Speciale di Natale)",
    # Star Trek PRO ---> Forzo titoli dei primi due episodi della stagione 1
    (106393, 1, 1): "Oggetti smarriti e ritrovati - Parte 1",
    (106393, 1, 2): "Oggetti smarriti e ritrovati - Parte 2",
    # Star Trek Classic
    (253, 0, 1): "Lo zoo di Talos",
    # Supernatural
    (1622, 10, 0): "Uno speciale di Supernatural davvero speciale",
    # Robottino
    (45072, 1, 0): "Sigla iniziale",
    (45072, 1, 40): "Sigla finale",
    (138505, 1, 1): "Episodio 1",
    (138505, 1, 2): "Episodio 2",
    (138505, 1, 3): "Episodio 3",
    (138505, 1, 4): "Episodio 4",  
    # Sandokan
    (43966, 2, 1): "Sandokan alla riscossa - Parte 1 (1977)",
    (43966, 2, 2): "Sandokan alla riscossa - Parte 2 (1977)",
    (43966, 3, 1): "Il Ritorno Di Sandokan - 1ª Parte (1996)",
    (43966, 3, 2): "Il Ritorno Di Sandokan - 2ª Parte (1996)",
    (43966, 3, 3): "Il Ritorno Di Sandokan - 3ª Parte (1996)",
    (43966, 3, 4): "Il Ritorno Di Sandokan - 4ª Parte (1996)",
    # I mostri di Cracovia
    (158396, 1, 1): "Episodio 1",
    (158396, 1, 2): "Episodio 2",
    (158396, 1, 3): "Episodio 3",
    (158396, 1, 4): "Episodio 4",
    (158396, 1, 5): "Episodio 5",
    (158396, 1, 6): "Episodio 6",
    (158396, 1, 7): "Episodio 7",
    (158396, 1, 8): "Episodio 8",
    # Dragon Ball Z - OAV
    (12971, 0, 1): "La Vendetta Divina",
    (12971, 0, 2): "Il Più Forte Del Mondo",
    (12971, 0, 3): "La Grande Battaglia Per Il Destino Del Mondo",
    (12971, 0, 4): "La Sfida Dei Guerrieri Invincibili",
    (12971, 0, 5): "Il Destino Dei Saiyan",
    (12971, 0, 6): "L'invasione Di Neo Namek",
    (12971, 0, 7): "I Tre Super Saiyan",
    (12971, 0, 8): "Il Super Saiyan Della Leggenda",
    (12971, 0, 9): "La Minaccia Del Demone Malvagio",
    (12971, 0, 10): "Sfida Alla Leggenda",
    (12971, 0, 11): "I'irriducibile Bio-Combattente",
    (12971, 0, 12): "Il Diabolico Guerriero Degli Inferi",
    (12971, 0, 13): "L'eroe Del Pianeta Conuts",
    (12971, 0, 14): "Le Origini Del Mito",
    (12971, 0, 15): "La storia di Trunks",
    # Alice in borderland
    (110316, 1, 1): "Episodio 1",
    (110316, 1, 2): "Episodio 2",
    (110316, 1, 3): "Episodio 3",
    (110316, 1, 4): "Episodio 4",
    (110316, 1, 5): "Episodio 5",
    (110316, 1, 6): "Episodio 6",
    (110316, 1, 7): "Episodio 7",
    (110316, 1, 8): "Episodio 8",
    (110316, 2, 1): "Episodio 1",
    (110316, 2, 2): "Episodio 2",
    (110316, 2, 3): "Episodio 3",
    (110316, 2, 4): "Episodio 4",
    (110316, 2, 5): "Episodio 5",
    (110316, 2, 6): "Episodio 6",
    (110316, 2, 7): "Episodio 7",
    (110316, 2, 8): "Episodio 8",
    (110316, 3, 1): "Episodio 1",
    (110316, 3, 2): "Episodio 2",
    (110316, 3, 3): "Episodio 3",
    (110316, 3, 4): "Episodio 4",
    (110316, 3, 5): "Episodio 5",
    (110316, 3, 6): "Episodio 6",
    
   
  
    # Esempio SNW (sid=103516) – metti qui le 5 che vuoi forzare
    # (103516, 3, 06): "Titolo IT episodio 6",
    # ...
}

EP_META_FIX = {
    (1622, 10, 0): {
        "descrizione": "Speciale recap con sguardo alle prime 9 stagioni e anteprima della Stagione 10.",
        "durata": 32,
        "air_date": "2014-10-06",
    },

    # Forza descrizione per il "film" Sandokan trattato come episodio virtuale S02E01
    (43966, 2, 1): {
        "descrizione": "PRIMO TEMPO - La tigre è ancora viva: Sandokan alla riscossa! è un film del 1977 diretto da Sergio Sollima e tratto dai romanzi del ciclo indo-malese di Emilio Salgari. La sceneggiatura si ispira in buona parte al libro La riconquista di Mompracem. Seguito dello sceneggiato televisivo di successo Sandokan (1976), il film è ambientato dieci anni dopo le vicende narrate in precedenza. Dopo la caduta dell'isola Mompracem e la morte dell'amata Marianna, Sandokan vive ritirato in India ma, spinto dalla giovane malese Jamilah, decide di lasciare il suo volontario esilio per ricominciare la sua lotta contro l'Inghilterra. La fredda accoglienza della pellicola convinse la produzione a chiudere la saga dedicata alla Tigre della Malesia per i successivi diciannove anni; il ciclo salgariano verrà ripreso nel 1996 con 'Il ritorno di Sandokan'",
    #    "poster_path": "/pPgjuSJ4lV1hVmimv6Z69ySSTKv.jpg",
        "durata": 58,
        "air_date": "1977-12-22",
    },
    (43966, 2, 2): {
        "descrizione": "SECONDO TEMPO - La tigre è ancora viva: Sandokan alla riscossa! è un film del 1977 diretto da Sergio Sollima e tratto dai romanzi del ciclo indo-malese di Emilio Salgari. La sceneggiatura si ispira in buona parte al libro La riconquista di Mompracem. Seguito dello sceneggiato televisivo di successo Sandokan (1976), il film è ambientato dieci anni dopo le vicende narrate in precedenza. Dopo la caduta dell'isola Mompracem e la morte dell'amata Marianna, Sandokan vive ritirato in India ma, spinto dalla giovane malese Jamilah, decide di lasciare il suo volontario esilio per ricominciare la sua lotta contro l'Inghilterra. La fredda accoglienza della pellicola convinse la produzione a chiudere la saga dedicata alla Tigre della Malesia per i successivi diciannove anni; il ciclo salgariano verrà ripreso nel 1996 con 'Il ritorno di Sandokan'",
    #    "poster_path": "/pPgjuSJ4lV1hVmimv6Z69ySSTKv.jpg",
        "durata": 59,
        "air_date": "1977-12-22",
    },
    (43966, 3, 1): {
        "descrizione": "Primo Episodio - Lady Dora Parker arriva in India, nel territorio dell'Assam, insieme al suo fotografo Alfred Higgins per scrivere un articolo sul pirata Sandokan, soprannominato la 'Tigre della Malesia'. Il destino vuole proprio che Sandokan incontri la donna, salvandola da un gruppo di banditi.",
        "durata": 90,
        "air_date": "1996-27-10",
    },
    (43966, 3, 2): {
        "descrizione": "Secondo Episodio - Lady Dora Parker arriva in India, nel territorio dell'Assam, insieme al suo fotografo Alfred Higgins per scrivere un articolo sul pirata Sandokan, soprannominato la 'Tigre della Malesia'. Il destino vuole proprio che Sandokan incontri la donna, salvandola da un gruppo di banditi.",
        "durata": 90,
        "air_date": "1996-27-10",
    },
    (43966, 3, 3): {
        "descrizione": "Terzo Episodio - Lady Dora Parker arriva in India, nel territorio dell'Assam, insieme al suo fotografo Alfred Higgins per scrivere un articolo sul pirata Sandokan, soprannominato la 'Tigre della Malesia'. Il destino vuole proprio che Sandokan incontri la donna, salvandola da un gruppo di banditi.",
        "durata": 90,
        "air_date": "1996-27-10",
    },
    (43966, 3, 4): {
        "descrizione": "Quarto Episodio - Lady Dora Parker arriva in India, nel territorio dell'Assam, insieme al suo fotografo Alfred Higgins per scrivere un articolo sul pirata Sandokan, soprannominato la 'Tigre della Malesia'. Il destino vuole proprio che Sandokan incontri la donna, salvandola da un gruppo di banditi.",
        "durata": 90,
        "air_date": "1996-27-10",
    },
    (12971, 0, 1): {
        "descrizione": "Piccolo viene attaccato e ferito gravemente da un gruppo di misteriosi guerrieri. Nel frattempo anche Gohan, mentre è con la madre Chichi e il nonno, lo Stregone del Toro, è attaccato da uno sconosciuto gruppo di lottatori. Goku, che era a pesca, torna a casa dopo aver percepito una presenza malvagia e vicina, per poi scoprire che il figlio è stato rapito. I responsabili sono gli scagnozzi di Garlic Jr., e l'unica ragione perché hanno rapito Gohan è la sfera del Drago dalle quattro stelle attaccata al suo berretto. Goku si dirige subito verso il palazzo di Dio, dove si trova il demone, per salvare suo figlio.",        
        "poster_path": "https://image.tmdb.org/t/p/original/mj1leIktpoPaMdWwGaK7dLzVBJs.jpg",
    },
    (12971, 0, 2): {
        "descrizione": "Mentre Piccolo continua i suoi allenamenti su una montagna innevata, Gohan e Olong sono alla ricerca delle sette sfere del drago: il maialino vuole chiedere a Shenron un paio di mutandine femminili. Ma l'anziano Dottor Kochin, che ha raccolto le sfere prima di loro, evoca il drago e chiede di risvegliare dal ghiaccio il Dottor Willow, malvagio scienziato creduto morto cinquant'anni prima il cui cervello è stato custodito in una cupola di vetro.",        
        "poster_path": "https://image.tmdb.org/t/p/original/aijrW34gVs9LCZMV1TlMwHv46pW.jpg",
    },
    (12971, 0, 3): {
        "descrizione": "Turles, un guerriero Saiyan di infimo livello sopravvissuto alla distruzione del pianeta Vegeta, giunge sulla Terra intenzionato a piantare il Sacro Albero dello Spirito e a nutrirsi dei suoi frutti in grado di conferire un potere superiore a quello di Freezer. Avvisati da Re Kaioh, Goku e i suoi amici vengono a conoscenza della devastazione imminente del pianeta qualora l'albero non venisse distrutto. Dopo vari tentativi di distruzione non andati a buon fine, i guerrieri vengono improvvisamente attaccati dagli uomini di Turles, con quest'ultimo che si rivela non appena scopre che Gohan sia per metà Saiyan.",        
        "poster_path": "https://image.tmdb.org/t/p/original/ecQSPNlsrfxgp45BaHbvz2GrMhU.jpg",
    },
    (12971, 0, 4): {
        "descrizione": "Uno strano pianeta si sta avvicinando: questi non è nient'altro che un'astronave guidata dal namecciano Lord Slug e il suo esercito che vogliono conquistare la Terra e trasformarla in veicolo di trasporto. L'intervento di Goku e i suoi amici cerca di evitare il peggio, ma lo scontro con Slug si rivela essere molto duro spingendo il Saiyan a sfoderare un'arma speciale.",        
        "poster_path": "https://image.tmdb.org/t/p/original/khYquYD8IkafihHphD3tf04Y9gW.jpg",
    },
    (12971, 0, 5): {
        "descrizione": "Il film inizia con un flashback di quando Freezer distrusse il pianeta Vegeta. Il tiranno però non si accorse che in direzione del pianeta Terra si stava dirigendo in quel momento la navicella di Goku; quest'ultima venne però avvistata da Cooler, fratello maggiore di Freezer, e i suoi scagnozzi i quali decisero però di lasciarla andare non volendo intromettersi negli affari dell'imperatore. Più di 20 anni dopo, quando Goku sconfigge Freezer sul pianeta Namek, Cooler decide di andare sulla Terra per ottenere vendetta. Non appena giunti, Cooler e i suoi sottoposti attaccano Goku e i suoi amici, con l'alieno che dimostra essere una minaccia alla pari di quella del fratello.",        
        "poster_path": "https://image.tmdb.org/t/p/original/ltOyy7cOBdLsDAoqMfrDSSkNvMA.jpg",
    },
    (12971, 0, 6): {
        "descrizione": "Cooler è stato sconfitto da Goku dopo che quest'ultimo lo scagliò contro il Sole uccidendolo. Tuttavia, parte della sua materia cerebrale rimase a galla nello spazio e venne casualmente in contatto con Big Gete Star, un enorme pianeta meccanico generato da rifiuti spaziali e completamente autonomo. Big Gete Star ricostruisce così l'entità di Cooler che, una volta preso il totale controllo del computer principale, si dirige verso il pianeta di Neo Namecc attaccandolo e cominciando ad assorbirne l'energia vitale.",        
        "poster_path": "https://image.tmdb.org/t/p/original/qJq7WSxSq39Ox5qbIVp8oAIfZzM.jpg",
    },
    (12971, 0, 7): {
        "descrizione": "Goku, Gohan e Chichi sono in un moderno centro commerciale a fare compere. Quando decidono di fare uno spuntino per pranzo arrivano sul posto due strani e loschi individui che attaccano l'edificio: si tratta degli androidi 14 e 15, creati sempre dal Dr. Gelo, i quali sono stati programmati con un l'obiettivo di uccidere Goku e chiunque altro intralci questa finalità.",        
    "poster_path": "https://image.tmdb.org/t/p/original/4iNEe5pXSsrHGmzG2j8d9V7RiVf.jpg",
    },
    (12971, 0, 8): {
        "descrizione": "Un Super Saiyan leggendario è comparso nella galassia meridionale ed è necessario l'intervento di Goku, che arriva sul nuovo pianeta Vegeta. Anche Vegeta, Trunks e gli altri giungono sul pianeta, invitati da Paragas, un Saiyan superstite anch'egli alla ricerca del leggendario guerriero. Quando Broly, il figlio di Paragas, si imbatte con Goku, si risveglia il suo vero potere: è lui il Super Saiyan leggendario. Se lasciato senza controllo, Broly con la sua potenza distruggerebbe l'intero universo e questo Goku non può permetterlo, nonostante la sua inferiorità. Solo il potere unito di tutti i guerrieri Z può davvero sconfiggere un avversario così potente.",        
        "poster_path": "https://image.tmdb.org/t/p/original/h4cDdIXy460PqmUXJW5hIpuzuNV.jpg",
    },
    (12971, 0, 9): {
        "descrizione": "Una ricca famiglia ha organizzato un torneo di arti marziali con i guerrieri più forti dell'universo, il cui vincitore potrà misurarsi contro Mr. Satan; tra i partecipanti spunta, accompagnato dai suoi servitori Bujin, Bido e Zangya, un guerriero di nome Bojack che si è appena liberato del sigillo magico nel quale fu intrappolato dai quattro Re Kaioh in seguito alla morte di Re Kaioh del Nord per via dell'esplosione del suo pianeta a causa di Cell.",        
        "poster_path": "https://image.tmdb.org/t/p/original/9BzXDUh6ZwzhZPQAU3ZymQx7QwX.jpg",
    },
    (12971, 0, 10): {
        "descrizione": "Dopo sette anni dalla sua sconfitta, una navicella contenente un Broly in fin di vita si schianta sulla Terra. Videl, Goten e Trunks, alla ricerca delle sfere del drago, capitano in un villaggio povero, anche se ricco di cristalli. Lo sciamano del posto gli rivela che un terribile mostro minaccia il villaggio così i tre amici, in cambio della promessa di ricevere in cambio la sfera, sconfiggono il mostro che si rivela essere un dinosauro molto debole. Quando però Videl e Goten hanno un battibecco tra di loro, le urla di quest'ultimo risvegliano l'odio cieco del leggendario Super Saiyan. Una forte eruzione vulcanica porta Videl ad investigare finendo per imbattersi proprio con Broly.",        
        "poster_path": "https://image.tmdb.org/t/p/original/ow1NYr51XtsR7eqgIkFaHhHuroj.jpg",
    },
    (12971, 0, 11): {
        "descrizione": "Jaguar, un barone rivale di lunga data di Mr. Satan, decide di invitare il campione mondiale di arti marziali a casa sua per farlo combattere contro dei bio-guerrieri. Mr. Satan si rivolge così a Trunks, Goten ed Androide 18, convincendo quest'ultima a partecipare con la promessa di darle ulteriore denaro in aggiunta a quello che le era già dovuto. I ragazzi e l'androide accettano e si recano assieme al campione alla villa del barone. La battaglia contro i guerrieri bionici viene vinta in brevissimo tempo, con Mr. Satan che se ne dà le glorie senza neanche prenderne parte. Allora il barone concede una tregua ai quattro dicendo che avrebbe sfoderato il suo migliore guerriero bionico. Goten e Trunks allora, mentre curiosano per la villa e dopo aver incontrato vari scienziati, si imbattono nel guerriero che si rivela essere un personaggio piuttosto inaspettato.",        
        "poster_path": "https://image.tmdb.org/t/p/original/uUqfKIug2KQScGiDA7ffteu6VOz.jpg",
    },
    (12971, 0, 12): {
        "descrizione": "All'inferno è successa una catastrofe: a causa di Gaisu, un orco adolescente che ha il compito di sostituire i recipienti per la malvagità delle anime destinate agli inferi, tutto il male sprigionato dagli spiriti dei morti è fuoriuscito e i defunti sono tornati in vita; mentre Gohan, Goten e Trunks cercano di riportare l'ordine sulla Terra, Goku e Paikuhan interrompono il loro combattimento nel Torneo delle Quattro Galassie per intervenire al palazzo di Re Enma e finiscono per imbattersi con il demone Janenba.",        
        "poster_path": "https://image.tmdb.org/t/p/original/a9myjUd8WUOfyT05c4FCiB6B3B5.jpg",
    },
    (12971, 0, 13): {
        "descrizione": "Il mostro Hildegarn sta distruggendo il pianeta Conuts, ma l'eroe Tapion e suo fratello Minosia riescono a sconfiggerlo e a racchiudere ognuno dei due dentro di sé metà del corpo di Hildegarn, diventando così degli eroi. Successivamente i due fratelli decidono di essere intrappolati in due carillon differenti per evitare che le due parti di Hildegarn possano riunirsi, e vengono spediti in due galassie differenti. Un sacerdote malvagio però riesce ad uccidere il fratello di Tapion, e recatosi sulla Terra aggira Gohan convincendolo che il male sta per manifestarsi e, tramite un desiderio espresso al drago Shenron, ottiene l'apertura di uno strano carillon...",        
        "poster_path": "https://image.tmdb.org/t/p/original/qKRi3HsEx43tKrqwKROdlQy5q7p.jpg.jpg",
    },
    (12971, 0, 14): {
        "descrizione": "La storia si svolge sul pianeta Vegeta dove da una madre ignota e dal padre Bardack nasce Kakaroth (il futuro Goku). Bardack è un guerriero Saiyan che conquista pianeti per ordine di Freezer, così come tutti gli altri Saiyan. A causa di un colpo alla nuca ricevuto da un abitante del pianeta Kanassa, Bardack acquista la capacità di prevedere il futuro. All'inizio egli crede che le sue visioni, in cui vede un bambino simile a sé stesso, siano dei sogni. Dopo essersi risvegliato ed avere visto che i compagni sono già partiti per sottomettere un pianeta, li segue.",        
        "poster_path": "https://image.tmdb.org/t/p/original/qPZkI3ZMpr0Zr4xXVhIFMPyyS2t.jpg",
    },
    (12971, 0, 15): {
        "descrizione": "Goku è morto in seguito ad una malattia cardiaca incurabile. Il mondo è caduto in rovina a causa degli androidi numero 17 e 18, creati dal Dr. Gelo per vendicarsi della distruzione del Red Ribbon da parte di Goku. Stanco di assistere impotente al terrore ed alla distruzione seminata dai due androidi, Trunks chiede a Gohan, l'ultimo Saiyan rimasto in vita oltre a lui, di fargli da maestro e di insegnargli a combattere. Trunks si impegna con tutto sé stesso per riuscire a diventare un Super Saiyan, ma la rabbia che possiede non è sufficiente per scatenare il suo potere nascosto. I due Saiyan, a causa degli allenamenti, trascorrono molto tempo insieme. Questo fa sì che Trunks si affezioni molto al suo maestro, al punto da vederlo come un vero fratello. Di lì a breve, i due androidi attaccano duramente la loro cittadina.",        
        "poster_path": "https://image.tmdb.org/t/p/original/yhnQGRKOcAehfLBDYWTDu14QGum.jpg",
    },
}


META_ALIAS = { 
    (1622, 10, 0): (1622, 0, 2),
    (43966, 3, 1): (40808, 1, 1),
    (43966, 3, 2): (40808, 1, 2),
    (43966, 3, 3): (40808, 1, 3),
    (43966, 3, 4): (40808, 1, 4),
    (12971, 0, 1): ('movie', 28609),
    (12971, 0, 2): ('movie', 39100),
    (12971, 0, 3): ('movie', 39101),
    (12971, 0, 4): ('movie', 39102),
    (12971, 0, 5): ('movie', 24752),
    (12971, 0, 6): ('movie', 39103),
    (12971, 0, 7): ('movie', 39104),
    (12971, 0, 8): ('movie', 34433),
    (12971, 0, 9): ('movie', 39105),
    (12971, 0, 10): ('movie', 44251),
    (12971, 0, 11): ('movie', 39106),
    (12971, 0, 12): ('movie', 39107),
    (12971, 0, 13): ('movie', 39108),
    
}

# --- BLEACH_FIX: titoli manuali per alcuni episodi del Bleach classico ---
BLEACH_FIX = {
    130: "Nemico invisibile! La decisione spietata di Hitsugaya",
    227: "Wonderful Error",
    295: "Tutto era una trappola... legami manipolati!",
    297: "La lama che si allunga! Ichigo vs Gin!",
    308: "Addio, Rangiku",
    313: "L'uomo che ha dedicato la sua vita all'undicesima compagnia!",
    315: "L'amico di Yachiru! Entra in scena lo Shinigami giustiziere!"
}

# --- Firefly: 15 episodi virtuali (pilot sdoppiato) -> TMDb E reale + titolo IT
FIREFLY_SERIES_ID = 1437
FIREFLY_15_MAP = {
    1:  (1,  "Serenity (pt. 1)"),
    2:  (1,  "Nuovi compagni di viaggio"),
    3:  (2,  "L'affare del treno"),
    4:  (3,  "Il sopravvissuto"),
    5:  (4,  "Bon-ton pericoloso"),
    6:  (5,  "Frontiere selvagge"),
    7:  (6,  "La signora Reynolds"),
    8:  (7,  "La città di Jayne"),
    9:  (8,  "Senza ossigeno"),
    10: (9,  "Colpo in ospedale"),
    11: (10, "In azione"),
    12: (11, "Professione moglie"),
    13: (12, "Il messaggio"),
    14: (13, "Cuore d'oro"),
    15: (14, "Il cacciatore di taglie"),
}

# Riconosce il pilot unificato "1x01-02" o "S01E01-02" (spazi/underscore tollerati)
_RE_FIREFLY_DUAL = re.compile(r"(?i)\b(?:S0*1E0*1[-_]?0*2|1x0*1[-_]?0*2)\b")


# --- LOGGING ---
log_file = open(LOG_FILE, "w", encoding="utf-8")
def log(msg):
    print(msg)
    try:
        log_file.write(str(msg) + "\n")
    except Exception:
        pass
    if log_html_file:
        msg_html = str(msg).replace("\n", "<br>")
        log_html_file.write(f'<font color="#00FF00">{msg_html}</font><br>\n')

def start_html_log(tot_serie):
    global log_html_file
    log_html_file = open(LOG_HTML, "w", encoding="utf-8")
    log_html_file.write(
        '<html>\n<head>\n<meta http-equiv="Content-Type" content="text/html; charset=utf-8">\n'
        f'<title>Trovate {tot_serie} serie TV</title>\n</head>\n'
        '<body bgcolor="#000000" style="font-family:\'Segoe UI Emoji\',\'Segoe UI Symbol\',\'Arial\',sans-serif;">\n'
        f'<p><font color="#00FF00">Trovate {tot_serie} serie TV.<br>\n'
    )

def end_html_log():
    if log_html_file:
        log_html_file.write("</font></p>\n</body>\n</html>")
        log_html_file.close()

# --- HTTP HELPER ---
def http_get(url, params):
    try:
        resp = requests.get(url, params=params, timeout=TIMEOUT)
        resp.raise_for_status()
        return resp.json()
    except requests.exceptions.RequestException as e:
        log(f"Errore rete TMDb: {e}")
        return None

# --- PARSING UTILITY ---
def estrai_info_episodio(nomefile):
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

# --- TMDb API FUNCTIONS ---
def cerca_serie_tmdb(titolo):
    data = http_get("https://api.themoviedb.org/3/search/tv", {
        "api_key": TMDB_API_KEY, "query": titolo, "language": "it-IT"
    })
    return data['results'][0] if data and data.get('results') else None

def dettagli_serie_tmdb(serie_id):
    # Prova ITA
    d = http_get(f"https://api.themoviedb.org/3/tv/{serie_id}", {
        "api_key": TMDB_API_KEY, "language": "it-IT"
    }) or {}

    # Se nome/overview/poster/genres/first_air_date mancanti, prova EN e integra solo i campi mancanti
    if not d.get('name') or not d.get('overview') or not d.get('poster_path') or not d.get('genres') or not d.get('first_air_date'):  # NEW
        fb = http_get(f"https://api.themoviedb.org/3/tv/{serie_id}", {
            "api_key": TMDB_API_KEY, "language": "en-US"
        }) or {}
        for k in ("name", "overview", "poster_path", "number_of_seasons", "genres", "first_air_date"):  # NEW
            if not d.get(k) and fb.get(k) is not None:
                d[k] = fb.get(k)

    # Normalizza i generi
    genres = d.get('genres') or []
    genre_ids = [g.get("id") for g in genres if isinstance(g, dict)]
    genre_names = [g.get("name") for g in genres if isinstance(g, dict)]

    # NEW: estrai first_air_date e anno
    first_air = d.get('first_air_date') or ""
    anno = None
    if first_air:
        try:
            anno = int(first_air[:4])
        except Exception:
            anno = None

    return {
        "titolo": d.get('name', 'N/D'),
        "descrizione": d.get('overview', 'N/D'),
        "numero_stagioni": d.get('number_of_seasons', 0),
        "poster_url": f"https://image.tmdb.org/t/p/w500{d.get('poster_path')}" if d.get('poster_path') else "",
        "url": f"https://www.themoviedb.org/tv/{serie_id}?language=it-IT",
        # nuovi campi per il JSON
        "tmdb_genres": genres,
        "tmdb_genre_ids": genre_ids,
        "tmdb_genre_names": genre_names,
        # NEW: date/anno
        "first_air_date": first_air,
        "anno": anno,
    }



def dettagli_episodio_tmdb(serie_id, season_num, episode_num, nomefile=None):
    # Fix Bleach manuale (come prima)
    if serie_id == 30984 and episode_num in BLEACH_FIX:
        titolo = BLEACH_FIX[episode_num]
        log(f"  🔁 BLEACH_FIX: S{season_num:02}E{episode_num:02} -> '{titolo}'")
        return titolo, "N/D", "N/D"

    # --- helper locale per prendere un episodio in una lingua specifica
    def _get_ep(lang_tag):
        params = {"api_key": TMDB_API_KEY}
        if lang_tag:
            params["language"] = lang_tag
        return http_get(
            f"https://api.themoviedb.org/3/tv/{serie_id}/season/{season_num}/episode/{episode_num}",
            params
        ) or {}

    # 1) IT
    e_it = _get_ep(LANG_PRIMARY)
    name_it = (e_it.get("name") or "").strip()
    over_it = (e_it.get("overview") or "").strip()
    run_it  = e_it.get("runtime")

    # 2) EN (solo se necessario o placeholder)
    name, overview, runtime = name_it, over_it, run_it
    need_en_for_title = (not name_it) or is_placeholder(name_it, episode_num)
    need_en_for_over  = (not overview)
    need_en_for_run   = (runtime in (None, "", 0))
    e_en = {}
    if need_en_for_title or need_en_for_over or need_en_for_run:
        e_en = _get_ep(LANG_FALLBACK)
        # titolo: prendi EN solo se IT mancante/placeholder e EN NON placeholder
        cand_en = (e_en.get("name") or "").strip()
        if need_en_for_title and cand_en and not is_placeholder(cand_en, episode_num):
            name = cand_en
        # overview/runtime: integra solo se mancano
        if need_en_for_over:
            overview = (e_en.get("overview") or "").strip() or overview or "N/D"
        if need_en_for_run:
            runtime = e_en.get("runtime") or runtime or "N/D"

    # 3) Se ancora titolo nullo/placeholder, prova /translations e scegli il migliore (IT > EN > resto)
    if (not name) or is_placeholder(name, episode_num):
        tr = http_get(
            f"https://api.themoviedb.org/3/tv/{serie_id}/season/{season_num}/episode/{episode_num}/translations",
            {"api_key": TMDB_API_KEY}
        ) or {}
        translations = tr.get("translations", []) or []

        def _score(t):
            iso = (t.get("iso_639_1") or "").lower()
            iso3166 = (t.get("iso_3166_1") or "").upper()
            tag = f"{iso}-{iso3166}" if iso3166 else iso
            if tag in ("it-IT", "it"):     return 100
            if tag in ("en-US", "en-GB", "en"): return 90
            return 10

        best = None
        for t in sorted(translations, key=_score, reverse=True):
            nm = (t.get("data", {}).get("name") or "").strip()
            if nm and not is_placeholder(nm, episode_num):
                best = nm
                break
        if best:
            name = best

    # 4) Ultimo ripiego per il titolo
    if not name:
        name = f"S{season_num:02}E{episode_num:02}"
    if not overview:
        overview = "N/D"
    if runtime in (None, "", 0):
        runtime = "N/D"

    return name, overview, runtime
    
# === PATCH B: recupero episodio tramite /tv/episode/{episode_id} ===
def dettagli_episodio_by_id(episode_tmdb_id: int):
    """Recupera titolo/overview/runtime da /tv/episode/{episode_id} con IT→EN fallback."""
    def _get_ep_by_id(lang_tag):
        params = {"api_key": TMDB_API_KEY}
        if lang_tag:
            params["language"] = lang_tag
        return http_get(f"https://api.themoviedb.org/3/tv/episode/{episode_tmdb_id}", params) or {}

    e_it = _get_ep_by_id(LANG_PRIMARY)
    name  = (e_it.get("name") or "").strip()
    over  = (e_it.get("overview") or "").strip() or "N/D"
    run   = e_it.get("runtime") or "N/D"

    need_en_title = (not name) or is_placeholder(name, int(e_it.get("episode_number") or 0))
    if need_en_title or over == "N/D" or run == "N/D":
        e_en = _get_ep_by_id(LANG_FALLBACK)
        cand = (e_en.get("name") or "").strip()
        if need_en_title and cand and not is_placeholder(cand, int(e_en.get("episode_number") or 0)):
            name = cand
        if over == "N/D":
            over = (e_en.get("overview") or "").strip() or over
        if run == "N/D":
            run = e_en.get("runtime") or run

    return name or "N/D", over or "N/D", run or "N/D"

    

# Helper: scarica poster da un movie TMDb e ritorna il basename salvato in poster_series
def _download_movie_poster_basename(movie_id: int, serie_nome: str, sn_virtual: int, en_virtual: int) -> str:
    try:
        url = f"https://api.themoviedb.org/3/movie/{int(movie_id)}"
        params = {"api_key": TMDB_API_KEY, "language": "en-US"}
        r = requests.get(url, params=params, timeout=10)
        r.raise_for_status()
        data = r.json()
        poster_path = data.get("poster_path")
        if not poster_path:
            return ''
        resolved = _resolve_poster_value(poster_path)
        if not resolved:
            return ''
        nome_file = f"{serie_nome} - S{int(sn_virtual):02}E{int(en_virtual):02}.jpg"
        local = scarica_poster(resolved, nome_file)
        return os.path.basename(local) if local else ''
    except Exception:
        return ''

def dettagli_film_by_id(movie_id: int, nomefile: str = None):
    """Restituisce (title, overview, runtime) per un movie TMDb (IT -> EN fallback)."""
    def _get_movie(lang_tag):
        params = {"api_key": TMDB_API_KEY}
        if lang_tag:
            params["language"] = lang_tag
        return http_get(f"https://api.themoviedb.org/3/movie/{movie_id}", params) or {}

    m_it = _get_movie(LANG_PRIMARY)
    title = (m_it.get("title") or "").strip()
    overview = (m_it.get("overview") or "").strip() or "N/D"
    runtime = m_it.get("runtime") or "N/D"

    # Se manca qualcosa, prova EN come fallback
    need_en = (not title) or (overview == "N/D") or (runtime == "N/D")
    if need_en:
        m_en = _get_movie(LANG_FALLBACK)
        cand_title = (m_en.get("title") or "").strip()
        if not title and cand_title:
            title = cand_title
        if overview == "N/D":
            overview = (m_en.get("overview") or "").strip() or overview
        if runtime == "N/D":
            runtime = m_en.get("runtime") or runtime

    # Normalizza tipi e fallback coerenti
    title = title or "N/D"
    overview = overview or "N/D"
    runtime = runtime or "N/D"

    log(f"  🔁 dettagli_film_by_id: movie_id={movie_id} -> title='{title}'")
    return title, overview, runtime
    
    

# === PATCH A: parser override stile Cataloga_Film, esteso agli EPISODI ===
def parse_episode_override_value(val):
    """
    Ritorna una tupla (kind, data):
      - kind = 'triple'  → data = (tv_id, season, episode)
      - kind = 'episode' → data = episode_tmdb_id (int)  [endpoint: /tv/episode/{id}]
      - kind = 'tv'      → data = tv_id (int)            [non usato da solo qui, ma utile]
      - kind = 'invalid' → data = None

    Valori accettati:
      - (tv_id, season, episode)   -> 'triple'
      - int                        -> 'episode'   (es. 315620)
      - 'ep:315620'                -> 'episode'
      - {'type':'episode','id':...}-> 'episode'
      - 'tv:57243'                 -> 'tv'
      - {'type':'tv','id':57243}   -> 'tv'
    """
    # 1) Terna classica
    if isinstance(val, tuple) and len(val) == 3:
        try:
            tv_id, s, e = int(val[0]), int(val[1]), int(val[2])
            return 'triple', (tv_id, s, e)
        except Exception:
            return 'invalid', None

    # 2) Intero singolo → assumo EPISODE_ID (coerente con richiesta 315620)
    if isinstance(val, int):
        return 'episode', val

    # 3) Stringhe speciali
    if isinstance(val, str):
        s = val.strip().lower()
        if s.startswith('ep:'):
            try:
                return 'episode', int(val.split(':', 1)[1])
            except Exception:
                return 'invalid', None
        if s.startswith('tv:'):
            try:
                return 'tv', int(val.split(':', 1)[1])
            except Exception:
                return 'invalid', None
        if s.isdigit():
            # stringa numerica nuda → la tratto come EPISODE_ID (coerente col caso int)
            return 'episode', int(s)
        return 'invalid', None

    # 4) Dizionario {'type':..., 'id':...}
    if isinstance(val, dict):
        t = str(val.get('type', '')).lower()
        try:
            i = int(val.get('id'))
        except Exception:
            i = None
        if t == 'episode' and i:
            return 'episode', i
        if t == 'tv' and i:
            return 'tv', i
        return 'invalid', None

    return 'invalid', None


# =============== Fallback anti-404 / Specials / Migrazione DW ===============

def _get_season_list(serie_id: int, season_num: int):
    # IT prima, poi EN come fallback
    s = http_get(f"https://api.themoviedb.org/3/tv/{serie_id}/season/{season_num}", {
        "api_key": TMDB_API_KEY, "language": LANG_PRIMARY
    })
    if not s:
        s = http_get(f"https://api.themoviedb.org/3/tv/{serie_id}/season/{season_num}", {
            "api_key": TMDB_API_KEY, "language": LANG_FALLBACK
        })
    return s or {}

def _pick_episode_from_list(season_data: dict, episode_num: int):
    eps = (season_data.get("episodes") or [])
    for e in eps:
        if int(e.get("episode_number", -1)) == int(episode_num):
            name = (e.get("name") or "").strip()
            over = (e.get("overview") or "").strip() or "N/D"
            run  = e.get("runtime") or "N/D"
            return name, over, run
    return None

def safe_get_episode(serie_id: int, season_num: int, episode_num: int, filename: str = None):
    # === PATCH C (modificato): prima controllo META_ALIAS (fonte canonica),
    # poi controllo override filename solo se non esiste META_ALIAS ===

    # 0) META_ALIAS: riusa i metadati da un altro episodio (serie_id, stagione, episodio)
    alias = META_ALIAS.get((int(serie_id), int(season_num), int(episode_num)))
    if alias:
        # alias può essere: (sid2, s2, e2) oppure ('movie', movie_id)
        if isinstance(alias, tuple) and len(alias) == 2 and alias[0] == 'movie':
            movie_id = int(alias[1])
            log(f"  🔁 META_ALIAS -> usa metadati MOVIE id={movie_id} per {serie_id} S{season_num:02}E{episode_num:02}")
            # chiama la funzione che prende i dettagli del film per id
            title, overview, runtime = dettagli_film_by_id(movie_id, filename)
            # NORMALIZZA i ritorni per sicurezza
            title = (title or "N/D").strip()
            overview = (overview or "N/D").strip()
            runtime = runtime or "N/D"
            return title, overview, runtime
        else:
            # assume alias serie (sid2, s2, e2)
            try:
                sid2, s2, e2 = alias
                log(f"  🔁 META_ALIAS: {serie_id} S{season_num:02}E{episode_num:02} -> usa meta {sid2} S{s2:02}E{e2:02}")
                return dettagli_episodio_tmdb(sid2, s2, e2, filename)
            except Exception:
                log(f"  ⚠️ META_ALIAS malformato per {serie_id},{season_num},{episode_num}: {alias!r}")

    # === solo ora: controllo override basato sul nome file (se presente) ===
    if filename:
        base = os.path.basename(filename)
        if base in override_episode_ids:
            raw_val = override_episode_ids[base]
            kind, data = parse_episode_override_value(raw_val)
            if kind == 'episode':
                # episode_id TMDb (es. 315620): titoli presi da /tv/episode/{id}
                log(f"  🎯 override EPISODE_ID: '{base}' → episode_id={data}")
                return dettagli_episodio_by_id(int(data))
            elif kind == 'triple':
                tv_id, s, e = data
                log(f"  🎯 override TRIPLA: '{base}' → tv_id={tv_id} S{s:02}E{e:02}")
                # prova a recuperare dai metadati dell'episodio specificato
                title, overview, runtime = dettagli_episodio_tmdb(tv_id, s, e, filename)
                if title:
                    return title, overview, runtime
                # altrimenti continua col flusso standard (non return)
            elif kind == 'tv':
                log(f"  ℹ️ override TV id={data} ignorato: mancano season/episode. Uso flusso standard.")
            else:
                log(f"  ⚠️ override non valido per '{base}': {raw_val!r}")

    # ----- prosegui con il flusso normale -----
    # (segue la tua logica: tentativi in ordine, dettagli_episodio_tmdb, season list, specials, DW migration, ...)
    # 1) diretto
    title, overview, runtime = dettagli_episodio_tmdb(serie_id, season_num, episode_num, filename)
    if title and not is_placeholder(title, episode_num):
        return title, overview, runtime

    # 2) lista stagione corrente
    sdata = _get_season_list(serie_id, season_num)
    picked = _pick_episode_from_list(sdata, episode_num)
    if picked:
        t, o, r = picked
        if t and not is_placeholder(t, episode_num):
            return t, o, r

    # 3) Black Mirror special-case...
    if int(serie_id) == 42009 and int(season_num) == 2 and int(episode_num) == 4:
        s0 = _get_season_list(serie_id, 0)
        for e in (s0.get("episodes") or []):
            nm = (e.get("name") or "").strip().lower()
            if "white christmas" in nm or "bianco natale" in nm:
                return (e.get("name") or "White Christmas").strip(), \
                       (e.get("overview") or "N/D").strip() or "N/D", \
                       e.get("runtime") or "N/D"

    # 4) prova Specials (S00) con stesso numero
    s0 = _get_season_list(serie_id, 0)
    picked_s0 = _pick_episode_from_list(s0, episode_num)
    if picked_s0:
        t, o, r = picked_s0
        if t and not is_placeholder(t, episode_num):
            return t, o, r

    # 5) Doctor Who migration...
    if int(serie_id) == 57243 and int(season_num) >= 13:
        dw_map = {14: 0, 15: 1, 16: 2}
        target_s = dw_map.get(int(season_num))
        if target_s is not None:
            t2, o2, r2 = dettagli_episodio_tmdb(239770, target_s, episode_num, filename)
            if t2 and not is_placeholder(t2, episode_num):
                return t2, o2, r2

    # 6) ultimo fallback
    return title, overview, runtime




# helper per aggiungere alias movie
def add_meta_alias_movie(orig_serie_id, orig_s, orig_e, movie_id):
    key = (int(orig_serie_id), int(orig_s), int(orig_e))
    META_ALIAS[key] = ('movie', int(movie_id))
    log(f"✅ META_ALIAS aggiunto (movie): {key} -> movie {movie_id}")


# helper per alias "serie -> serie/stag/ep"
def add_meta_alias_episode(orig_serie_id, orig_s, orig_e, target_sid, target_s, target_e):
    key = (int(orig_serie_id), int(orig_s), int(orig_e))
    META_ALIAS[key] = (int(target_sid), int(target_s), int(target_e))
    log(f"✅ META_ALIAS aggiunto (episodio): {key} -> {(target_sid, target_s, target_e)}")




def dettagli_stagione_tmdb(serie_id, season_num):
    s = http_get(f"https://api.themoviedb.org/3/tv/{serie_id}/season/{season_num}", {
        "api_key": TMDB_API_KEY, "language": "it-IT"
    })
    if s and not s.get('overview'):
        fb = http_get(f"https://api.themoviedb.org/3/tv/{serie_id}/season/{season_num}", {
                "api_key": TMDB_API_KEY, "language": "en-US"
            })
        if fb: s = fb
    return s.get('overview', '') if s else ''

def poster_stagione_tmdb(serie_id, season_num):
    p = http_get(f"https://api.themoviedb.org/3/tv/{serie_id}/season/{season_num}/images", {
        "api_key": TMDB_API_KEY
    })
    if p and p.get('posters'):
        for itm in p['posters']:
            if itm.get('iso_639_1') == 'it':
                return f"https://image.tmdb.org/t/p/w500{itm['file_path']}"
        return f"https://image.tmdb.org/t/p/w500{p['posters'][0]['file_path']}"
    return ''
    
def _resolve_poster_value(val, tv_id=None, season_number=None, episode_number=None):
    """
    Risolve il poster corretto considerando:
      1️⃣ Override episodio specifico (POSTER_FIX_EPISODE)
      2️⃣ Override stagione (POSTER_FIX_SEASON)
      3️⃣ Override serie (POSTER_FIX_SERIES)
      4️⃣ Fallback: URL TMDb
       
    Accetta anche:
       - file_path TMDb (es '/xxx.jpg') -> ritorna URL TMDb w500
       - URL completo (http/https) -> ritorna così com'è
       - altra stringa -> la tratta come file_path TMDb
    """
    
    # 1️⃣ Controllo poster episodio specifico
    if tv_id is not None and season_number is not None and episode_number is not None:
        key = (tv_id, season_number, episode_number)
        if key in POSTER_FIX_EPISODE:
            val = POSTER_FIX_EPISODE[key]
    
    # 2️⃣ Controllo poster stagione
    elif tv_id is not None and season_number is not None:
        key = (tv_id, season_number)
        if key in POSTER_FIX_SEASON:
            val = POSTER_FIX_SEASON[key]
    
    # 3️⃣ Controllo poster serie
    elif tv_id is not None and tv_id in POSTER_FIX_SERIES:
        val = POSTER_FIX_SERIES[tv_id]
    
    # 4️⃣ fallback: usa il valore passato (o resto come fallback)
    if not val:
        return ''
    
    v = str(val).strip()
    if v.startswith('/'):
        return f"https://image.tmdb.org/t/p/w500{v}"
    if v.lower().startswith('http://') or v.lower().startswith('https://'):
        return v
    # fallback: considera stringa come file_path
    return f"https://image.tmdb.org/t/p/w500{v}"



def scarica_poster(url, nomefile):
    if not url: return ''
    path = os.path.join(POSTER_FOLDER, nomefile)
    try:
        r = requests.get(url, timeout=TIMEOUT)
        r.raise_for_status()
        with open(path, 'wb') as f:
            f.write(r.content)
        return path
    except requests.exceptions.RequestException as e:
        log(f"Errore scaricamento poster: {e}")
        return ''

# --- FUNZIONE PRINCIPALE ---
def main():
    catalogo = []
    non_trovati = []
    serie_trovate = []

    # --- Conteggio serie prima di iniziare (appiattisci cartelle contenitore) ---
    for tipo in SERIE_FOLDERS:
        path_tipo = os.path.join(BASE_FOLDER, tipo)
        if not os.path.isdir(path_tipo): continue
        for voce in os.listdir(path_tipo):
            p = os.path.join(path_tipo, voce)
            if not os.path.isdir(p): continue
            if voce.lower() in _CONTAINERS_LC:
                # conta i figli (sotto-serie)
                for child in os.listdir(p):
                    child_path = os.path.join(p, child)
                    if os.path.isdir(child_path):
                        serie_trovate.append(child)
            else:
                serie_trovate.append(voce)
    start_html_log(len(serie_trovate))

    # --- Analisi vera e propria (appiattisci cartelle contenitore) ---
    for tipo in SERIE_FOLDERS:
        path_tipo = os.path.join(BASE_FOLDER, tipo)
        if not os.path.isdir(path_tipo): continue

        # Costruisci lista serie da processare (flatten solo Star Trek)
        series_dirs = []
        for voce in os.listdir(path_tipo):
            p = os.path.join(path_tipo, voce)
            if not os.path.isdir(p):
                continue
            if voce.lower() in _CONTAINERS_LC:
                # aggiungi figli come "serie"
                for child in os.listdir(p):
                    child_path = os.path.join(p, child)
                    if os.path.isdir(child_path):
                        series_dirs.append((child, child_path, True))  # True = proviene da Star Trek
            else:
                series_dirs.append((voce, p, False))

        # Processa le serie (logica identica all'originale)
        for serie_nome, serie_path, from_star_trek in series_dirs:
            log(f"\nAnalizzo serie: {serie_nome}")

            # Determina serie_id
            if serie_nome in override_series_ids:
                serie_id = override_series_ids[serie_nome]
                log(f"   ⚙️ Override serie: ID={serie_id}")
            else:
                cn = re.sub(r"^\d+\.\s*", "", serie_nome).strip()
                d = cerca_serie_tmdb(cn)
                if not d:
                    log(f"Serie '{serie_nome}' non trovata su TMDb")
                    continue
                serie_id = d['id']
                log(f"   Ricerca serie: '{cn}' -> ID={serie_id}")

            #info = dettagli_serie_tmdb(serie_id)
            #info['poster_path'] = scarica_poster(info.get('poster_url',''), f"{serie_nome}.jpg")
            info = dettagli_serie_tmdb(serie_id)

            # --- applica override poster serie se presente ---
            poster_override = None
            try:
                sid_int = int(serie_id)
            except Exception:
                sid_int = None

            if sid_int and sid_int in POSTER_FIX_SERIES:
                poster_override = _resolve_poster_value(POSTER_FIX_SERIES[sid_int])

            poster_url_final = poster_override or info.get('poster_url', '')
            info['poster_path'] = scarica_poster(poster_url_final, f"{serie_nome}.jpg") if poster_url_final else ''

            
            # ---- NEW: determina se è ANIME ----
            # Anime se proviene dalla cartella "Anime" OPPURE TMDb contiene genere id=16 (Animation)
            is_anime_dir = (tipo.lower() == "anime")
            g_ids = info.get("tmdb_genre_ids", []) or []
            g_names = info.get("tmdb_genre_names", []) or []
            is_anime_tmdb = (16 in g_ids) or any((n or "").lower() in ("animazione", "animation", "anime") for n in g_names)
            tipo_entry = "Anime" if (is_anime_dir or is_anime_tmdb) else "Serie"

            # lista "generi" da salvare nel JSON (nomi localizzati se disponibili)
            generi_entry = g_names[:]
            # se per qualsiasi motivo è vuota ma abbiamo l'id 16, metti almeno "Animazione"
            if not generi_entry and 16 in g_ids:
                generi_entry = ["Animazione"]


            stagioni = {}
            season_meta_api = {}  # {stagione_virtuale: stagione_api_per_metadati}
            season_meta_sid = {}   # {stagione_virtuale: tmdb_id_sorgente_per_metadati}
            emessi_ep = set()


            for root, _, files in os.walk(serie_path):
                sf = os.path.basename(root)

                # Chiave standard (2 livelli) come nel tuo originale
                rel = f"{serie_nome}\\{sf}"

                # NUOVO: se questa serie è sotto "Star Trek", prova anche la chiave a 3 livelli
                # per compatibilità con override tipo "Star Trek\6. Star Trek Picard\Serie 1"
                sov = override_season_ids.get(rel)
                if from_star_trek and sov is None:
                    for _cont in CONTAINER_FOLDERS:
                        rel_alt = f"{_cont}\\{serie_nome}\\{sf}"
                        sov = override_season_ids.get(rel_alt)
                        if sov:
                            break

                for file in files:
                    ext = os.path.splitext(file)[1].lower()
                    if ext not in EXT_VIDEO:
                        continue

                    # Determina serie/season/episodio
                    if file in override_episode_ids:
                        raw_val = override_episode_ids[file]
                        kind, data = parse_episode_override_value(raw_val)

                        if kind == 'triple':
                            # comportamento identico a prima (forzo tv_id, season, episode)
                            sid, sn_api, en = data
                            if sov and len(sov) == 3:
                                _, _, sn_virtual = sov
                            else:
                                sn_virtual = sn_api
                            log(f"   ⚙️ Override episodio: {file} -> API S{sn_api:02}E{en:02} (virtual S{sn_virtual:02})")

                        elif kind == 'episode':
                            # episode_id TMDb (es. 315620): titoli presi da /tv/episode/{id} in safe_get_episode
                            sid = serie_id
                            sn_api, en = estrai_info_episodio(file)  # per posizionamento nel JSON
                            sn_virtual = sn_api
                            log(f"   🎯 Override episode_id: {file} -> episode_id={data} (metadati via /tv/episode/{{id}})")

                        elif kind == 'tv':
                            # solo tv_id (es. 'tv:57243'): servono comunque S/E → li estraggo dal nome file
                            sid = data
                            sn_api, en = estrai_info_episodio(file)
                            sn_virtual = sn_api
                            log(f"   ℹ️ Override TV id={sid} per '{file}', S/E da filename: S{sn_api:02}E{en:02}")

                        else:
                            # override non valido → fallback standard
                            sid = serie_id
                            sn_api, en = estrai_info_episodio(file)
                            sn_virtual = sn_api
                            log(f"   ⚠️ Override non valido per '{file}': {raw_val!r} -> uso parsing standard")

                    elif sov:
                        if len(sov) == 3:
                            sid, sn_api, sn_virtual = sov
                        else:
                            sid, sn_api = sov
                            sn_virtual = sn_api
                        _, en = estrai_info_episodio(file)
                        log(f"   ⚙️ Override stagione: {file} -> API S{sn_api:02} (virtual S{sn_virtual:02})")

                    else:
                        sid = serie_id
                        sn_api, en = estrai_info_episodio(file)
                        sn_virtual = sn_api  # default comportamento classico

                    if not isinstance(sn_api, int) or not isinstance(en, int):
                        log(f"⚠️ Non determino S/E da: {file}")
                        non_trovati.append(file)
                        continue

                    season_meta_api.setdefault(sn_virtual, sn_api)
                    season_meta_sid.setdefault(sn_virtual, sid)


                    # DEFAULT: come prima → un episodio per file
                    episodes_to_emit = [en]

                    # SOLO FIREFLY: se il pilot è un unico file (1x01-02 o S01E01-02), sdoppia in E01 ed E02
                    if sid == FIREFLY_SERIES_ID and sn_api in (0, 1):
                        if _RE_FIREFLY_DUAL.search(file.replace(" ", "")):
                            episodes_to_emit = [1, 2]

                    for en_virtual in episodes_to_emit:
                        if sid == FIREFLY_SERIES_ID and sn_api in (0, 1) and en_virtual in FIREFLY_15_MAP:
                            src_ep, titolo_map = FIREFLY_15_MAP[en_virtual]
                            log(f"  🔁 FIREFLY_MAP: virtuale S{sn_virtual:02}E{en_virtual:02} -> TMDb S01E{src_ep:02}")
                            # Metadati sempre dalla S01 reale di TMDb, episodio mappato
                            epd = safe_get_episode(sid, 1, src_ep, file)
                            if not epd:
                                title = f"S{sn_api:02}E{en_virtual:02}"
                                desc_e = "N/D"
                                dur = "N/D"
                                log(f"  ⚠️ Episodio non trovato su TMDb: {title}")
                            # ...come sopra...
                            else:
                                title, desc_e, dur = epd

                            # Applica TITLE_FIX su (sid, stagione TMDb reale=1, episodio reale=src_ep)
                            title = TITLE_FIX.get((sid, 1, src_ep), title)

                            # Se NON c’è fix, usa la mappa "Wikipedia 15"
                            title = titolo_map or title

                        else:
                            # TUTTE LE ALTRE SERIE: comportamento IDENTICO al vecchio script
                            epd = safe_get_episode(sid, sn_api, en_virtual, file)
                            
                            if not epd:
                                title = f"S{sn_api:02}E{en_virtual:02}"
                                desc_e = "N/D"
                                dur = "N/D"
                                log(f"  ⚠️ Episodio non trovato su TMDb: {title}")
                            else:
                                title, desc_e, dur = epd
                                
                             
                            # ⬇️ TITLE_FIX QUI    
                            title = TITLE_FIX.get((sid, sn_api, en_virtual), title)

                            fix = EP_META_FIX.get((sid, sn_virtual, en_virtual))
                            poster_ep_path = ''   # default, verrà salvato nell'entry episodio
                            if fix:
                                desc_e = fix.get("descrizione", desc_e)
                                dur    = fix.get("durata", dur)
                                air_date = fix.get("air_date", air_date if 'air_date' in locals() else None)
                                poster_ep = fix.get('poster_path') or fix.get('poster')  # compatibilità con nomi diversi
                                if poster_ep:
                                    poster_ep_url = _resolve_poster_value(poster_ep)
                                    nome_file_ep_poster = f"{serie_nome} - S{sn_virtual:02}E{en_virtual:02}.jpg"
                                    poster_ep_path = scarica_poster(poster_ep_url, nome_file_ep_poster) if poster_ep_url else ''
                                    if poster_ep_path:
                                        poster_ep_path = os.path.basename(poster_ep_path)

                            # Se c'è un alias movie per questo episodio, prova a scaricare la locandina del film
                            alias_key = (int(sid), int(sn_api), int(en_virtual))
                            movie_alias = META_ALIAS.get(alias_key)
                            if isinstance(movie_alias, tuple) and len(movie_alias) == 2 and movie_alias[0] == 'movie':
                                poster_from_movie = _download_movie_poster_basename(int(movie_alias[1]), serie_nome, sn_virtual, en_virtual)
                                if poster_from_movie:
                                    poster_ep_path = poster_from_movie




                        # DEDUP: evita doppioni (es. pilot unico + due file separati)
                        key = (sn_virtual, en_virtual)
                        # DEDUP DISABLED: non saltare più gli episodi con stessa coppia virtuale
                        # if key in emessi_ep:
                        #     log(f"  ⏭️ Duplicato: S{sn_api:02}E{en_virtual:02} già emesso, salto")
                        #     continue
                        # emessi_ep.add(key)  # opzionale: ora non usata per filtrare
                        log(f"  ↳ S{sn_api:02}E{en_virtual:02} - {title}")


                        # Raggruppo per STAGIONE VIRTUALE (invariato)
                        stagioni.setdefault(sn_virtual, []).append({
                        "numero": en_virtual,
                        "titolo": title,
                        "descrizione": desc_e,
                        "durata": dur,
                        "file": os.path.join(root, file),
                        "poster_path": poster_ep_path
                    })



            if not stagioni:
                log(f"⚠️ Nessun episodio per {serie_nome}, skip")
                continue

            # ⬇️ RIGA DI DEBUG (come l'avevi)
            log(f"   ➤ Stagioni virtuali rilevate: {sorted(stagioni.keys())}")

            entry = {
                "titolo": info.get('titolo', serie_nome),
                "descrizione": info.get('descrizione', 'N/D'),
                "poster_path": info.get('poster_path', ''),
                "numero_stagioni": info.get('numero_stagioni', 0),
                "url": info.get('url', ''),
                # >>> AGGIUNTE PER RAGGRUPPO/FILTRI
                "tipo": tipo_entry,                          # "Anime" | "Serie"
                "generi": generi_entry,                      # nomi generi (IT/EN)
                "tmdb_genre_ids": info.get("tmdb_genre_ids", []),
                "tmdb_genres": info.get("tmdb_genres", []),  # opzionale ma utile
                # <<<
                "first_air_date": info.get("first_air_date", ""),  # NEW
                "anno": info.get("anno"),                          # NEW

                "stagioni": []
            }


            for sn_virtual in sorted(stagioni):
                epis = sorted(stagioni[sn_virtual], key=lambda x: x['numero'])
                api_s_for_meta = season_meta_api.get(sn_virtual, sn_virtual)   # stagione REALE (es. 0/1/2)
                src_id         = season_meta_sid.get(sn_virtual, serie_id)     # ID TMDb SORGENTE (es. 239770)
                log(f"   [META] virt S{sn_virtual} -> src_id={src_id}, real S{api_s_for_meta}")
                # Metadati di stagione presi dalla sorgente giusta
                desc_s = dettagli_stagione_tmdb(src_id, api_s_for_meta) or f"Stagione {sn_virtual}"

                # --- applica override poster stagione (prima src_id,season poi serie_id,virtual_stagione) ---
                season_override = None
                if isinstance(src_id, int) and (src_id, api_s_for_meta) in POSTER_FIX_SEASON:
                    season_override = POSTER_FIX_SEASON[(src_id, api_s_for_meta)]
                elif isinstance(serie_id, int) and (serie_id, sn_virtual) in POSTER_FIX_SEASON:
                    season_override = POSTER_FIX_SEASON[(serie_id, sn_virtual)]

                if season_override:
                    season_poster_url = _resolve_poster_value(season_override)
                else:
                    season_poster_url = poster_stagione_tmdb(src_id, api_s_for_meta)

                nome_file_poster_stagione = f"{serie_nome} - Stagione {sn_virtual}.jpg"
                poster_stagione_path = scarica_poster(season_poster_url, nome_file_poster_stagione) if season_poster_url else ''
                if poster_stagione_path:
                    poster_stagione_path = os.path.basename(poster_stagione_path)


                entry['stagioni'].append({
                    "numero": sn_virtual,                   # 14/15/16 virtuale ecc.
                    "descrizione_stagione": desc_s,
                    "poster_url": poster_stagione_path,
                    # (facoltativi ma utili per debug/link)
                    "tmdb_source_id": src_id,               # 57243 o 239770
                    "tmdb_source_season": api_s_for_meta,   # 0/1/2... reale                   
                    "episodi": epis
                })


            catalogo.append(entry)

    with open(OUTPUT_JSON, 'w', encoding='utf-8') as f:
        json.dump(catalogo, f, ensure_ascii=False, indent=4)

    with open(NOT_FOUND_FILE, 'w', encoding='utf-8') as nf:
        for item in non_trovati:
            nf.write(item + "\n")

    log(f"\n✅ Completato: {len(catalogo)} serie, episodi non trovati: {len(non_trovati)}")
    log_file.close()
    end_html_log()

if __name__ == '__main__':
    main()