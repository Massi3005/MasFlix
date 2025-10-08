import os
import json
import requests
from guessit import guessit
import re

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
TMDB_API_KEY = '69ebc1982df917ee6acdb3ede8d56714'
TIMEOUT = 10  # Timeout in secondi per le chiamate HTTP
BASE_FOLDER = r"F:\DivX\Altro"
SERIE_FOLDERS = ["SerieTV", "Anime"]

EXT_VIDEO = {'.avi', '.mp4', '.mkv', '.mov', '.wmv', '.flv', '.mpeg'}
POSTER_FOLDER = "poster_series"
OUTPUT_JSON = "catalogo_serie.json"
NOT_FOUND_FILE = "episodi_non_trovati.txt"
LOG_HTML = "log_serie.htm"
LOG_FILE = "log_serie.txt"
log_html_file = None

# >>> CONTENITORI: cartelle da appiattire (es. Star Trek, Stargate)
CONTAINER_FOLDERS = ["Star Trek", "Stargate"]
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
}

# Mappatura manuale delle stagioni
# 2 valori = (serie_id, stagione_tmdb) -> virtual = tmdb
# 3 valori = (serie_id, stagione_tmdb, stagione_virtuale)
override_season_ids = {
    "Bleach\\1. SAGA INTRODUTTIVA - 1-20": (30984, 1, 1),
    "Bleach\\2. SAGA DELLA SOUL SOCIETY - INFILTRAZIONE - 21-41": (30984, 1, 2),
    "Bleach\\3. SAGA DELLA SOUL SOCIETY - IL SALVATAGGIO DI RUKIA - 42-63": (30984, 1, 3),
    "Bleach\\4. FILLER - BOUNTOU - 64-91": (30984, 1, 4),
    "Bleach\\5. SAGA BOUNT ASSAULT ON SOUL SOCIETY (filler) - 92-109": (30984, 1, 5),
    "Bleach\\6. SAGA DEGLI ARRANCAR - ARRIVO - 110-131": (30984, 1, 6),
    "Bleach\\7. FILLER E INIZIO HUECO MUNDO - 132-151": (30984, 1, 7),
    "Bleach\\8. ARRANCAR - BATTAGLIA A KARAKURA - 152-167": (30984, 1, 8),
    "Bleach\\9. FILLER - NEW CAPTAIN SHUSUKE AMAGAI - 168-189": (30984, 1, 9),
    "Bleach\\10. ARRANCAR - DECISIVE BATTLE OF KARAKURA - 190-205": (30984, 1, 10),
    "Bleach\\11. PAST ARC - 206-212": (30984, 1, 11),
    "Bleach\\12. ARRANCAR - DOWNFALL - 213-229": (30984, 1, 12),
    "Bleach\\13. FILLER - ZANPAKUTO REBELLION - 230-265": (30984, 1, 13),
    "Bleach\\14. ARRANCAR - CONCLUSIONE - 266-316": (30984, 1, 14),
    "Bleach\\15. FULLBRING ARC + FILLER - 317-366": (30984, 1, 15),
    "Bleach - Thousand Year Blood War\\Serie 1": (30984, 2, 1),
    "Bleach - Thousand Year Blood War\\Serie 2": (30984, 2, 2),
    "Bleach - Thousand Year Blood War\\Serie 3": (30984, 2, 3),
    "Le terrificanti avventure di Sabrina\\Stagione 1": (79242, 1, 1),
    "Le terrificanti avventure di Sabrina\\Stagione 2": (79242, 1, 2),
    "Le terrificanti avventure di Sabrina\\Stagione 3": (79242, 2, 3),
    "Le terrificanti avventure di Sabrina\\Stagione 4": (79242, 2, 4),
    "Star Trek\\6. Star Trek - Picard\\Stagione 1": (85949, 1),
    "Star Trek\\6. Star Trek - Picard\\Stagione 2": (85949, 2),
    "Star Trek\\6. Star Trek - Picard\\Stagione 3": (85949, 3),
    "L'attacco dei giganti\\Stagione 1": (1429, 1),
    "L'attacco dei giganti\\Stagione 2": (1429, 2),
    "L'attacco dei giganti\\Stagione 3": (1429, 3),
    "L'attacco dei giganti\\Stagione 4": (1429, 4),
    "L'attacco dei giganti\\Stagione 5": (1429, 5),
    "Solo Leveling\\Stagione 1": (127532, 1, 1),
    "Solo Leveling\\Stagione 2": (127532, 1, 2),
    "12 Monkeys\\1° Stagione": (60948, 1),
    "12 Monkeys\\2° Stagione": (60948, 2),
    "Naruto Shippuden\\Stagione 12 - Saga del controllo dell’Enneacoda e dell'incontro del destino - Ep. 243-275": (31910, 12),
    "One Piece ITA\\Stagione 8 - Water Seven - Ep. 229-263": (37854, 8),
    "One Piece ITA\\Stagione 9 - Enies Lobby - Ep. 264-336": (37854, 9),
    "Doctor Who\\14ª stagione": (239770, 0, 14),
    "Doctor Who\\15ª stagione": (239770, 1, 15),
    "Doctor Who\\16ª stagione": (239770, 2, 16),
    "Lamù Urusei\\Stagione 1": (154524, 1, 1),
    "Lamù Urusei\\Stagione 2": (154524, 1, 2),
    "The Seven Deadly Sins\\Stagione 1": (62104, 1, 1),
    "The Seven Deadly Sins\\Stagione 2": (62104, 2, 2),
    "The Seven Deadly Sins\\Stagione 3": (62104, 3, 3),
    "The Seven Deadly Sins\\Stagione 4": (62104, 4, 4),
    "The Seven Deadly Sins - Four Knights of the Apocalypse\\Stagione 1": (218843, 1, 1),
    "The Seven Deadly Sins - Four Knights of the Apocalypse\\Stagione 2": (218843, 1, 2),
    "Bem il mostro umano\\Stagione 1": (35410, 1, 1),
    "Bem il mostro umano\\Stagione 2": (282802, 1, 2),
    "V - The Series\\Stagione 1": (14141, 1, 1),
    "V - The Series\\Stagione 2": (75896, 1, 2),
    "V - The Series\\Stagione 3": (75893, 1, 3),
    "Farscape\\\\Stagione 5": (224784, 1, 2),
}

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
    "15x01 - 'La stazione spaziale dei bambini' - 15°stagione.mp4": (239770, 1, 1),
    "15x02 - 'Maestro' - 15°stagione.mp4": (239770, 1, 2),
    "15x03 - 'L'Algoritmo della morte' - 15°stagione.mp4": (239770, 1, 3),
    "15x04 - 'Il cerchio delle fate' - 15°stagione.mp4": (239770, 1, 4),
    "15x05 - 'Il pianeta dei mostri' - 15°stagione.mp4": (239770, 1, 5),
    "15x06 - 'Nessuno è quel che sembra' - 15°stagione.mp4": (239770, 1, 6),
    "15x07 - 'Il dio della morte' - 15°stagione.mp4": (239770, 1, 7),
    "15x08 - 'Morte e Rinascita' - 15°stagione.mp4": (239770, 1, 8),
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
    "3x03 - 'Fuga per la vita' - V The Series.avi": (75893, 1, 19),
    "3x04 - 'Il messaggio' - V The Series.avi": (75893, 1, 3),
    "3x05 - 'Padri e figli' - V The Series.avi": (75893, 1, 4),
    "3x06 - 'La fabbrica' - V The Series.avi": (75893, 1, 5),
    "3x07 - 'Pericolose alleanze' - V The Series.avi": (75893, 1, 6),
    "3x08 - 'Il dissidente - V The Series.avi'": (75893, 1, 7),
    "3x09 - 'Sorelle' - V The Series.avi": (75893, 1, 8),
    "3x10 - 'Il signore della guerra' - V The Series.avi": (75893, 1, 9),
    "3x11 - 'Infiltrazione' - V The Series.avi": (75893, 1, 10),
    "3x12 - 'Tradimento' - V The Series.avi": (75893, 1, 11),
    "3x13 - 'Matrimonio fatale' - V The Series.avi": (75893, 1, 12),
    "3x14 - 'Il campione' - V The Series.avi": (75893, 1, 13),
    "3x15 - 'Giustizia è fatta' - V The Series.avi": (75893, 1, 14),
    "3x16 - 'Eroi a confronto' - V The Series.avi": (75893, 1, 15),
    "3x17 - 'Guerra totale' - V The Series.avi": (75893, 1, 16),
    "3x18 - 'Nel cuore del vulcano' - V The Series.avi": (75893, 1, 17),
    "3x19 - 'Pace in terra' - V The Series.avi": (75893, 1, 18),
    "5x01 - 'La guerra dei pacificatori (1ª Parte)' - Farscape.avi": (224784, 1, 1),
    "5x02 - 'La guerra dei pacificatori' (2ª Parte) - Farscape.avi": (224784, 1, 2),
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

            info = dettagli_serie_tmdb(serie_id)
            info['poster_path'] = scarica_poster(info.get('poster_url',''), f"{serie_nome}.jpg")
            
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
                        sid, sn_api, en = override_episode_ids[file]
                        if sov and len(sov) == 3:
                            _, _, sn_virtual = sov
                        else:
                            sn_virtual = sn_api
                        log(f"   ⚙️ Override episodio: {file} -> API S{sn_api:02}E{en:02} (virtual S{sn_virtual:02})")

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
                            epd = dettagli_episodio_tmdb(sid, 1, src_ep, file)
                            if not epd:
                                title = f"S{sn_api:02}E{en_virtual:02}"
                                desc_e = "N/D"
                                dur = "N/D"
                                log(f"  ⚠️ Episodio non trovato su TMDb: {title}")
                            else:
                                title, desc_e, dur = epd
                            # Titolo definitivo: forzato dalla mappa "Wikipedia 15"
                            title = titolo_map or title
                        else:
                            # TUTTE LE ALTRE SERIE: comportamento IDENTICO al vecchio script
                            epd = dettagli_episodio_tmdb(sid, sn_api, en_virtual, file)
                            if not epd:
                                title = f"S{sn_api:02}E{en_virtual:02}"
                                desc_e = "N/D"
                                dur = "N/D"
                                log(f"  ⚠️ Episodio non trovato su TMDb: {title}")
                            else:
                                title, desc_e, dur = epd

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
                            "file": os.path.join(root, file)  # stesso file se il pilot è sdoppiato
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
                pst_s  = poster_stagione_tmdb(src_id, api_s_for_meta)

                nome_file_poster_stagione = f"{serie_nome} - Stagione {sn_virtual}.jpg"
                poster_stagione_path = scarica_poster(pst_s, nome_file_poster_stagione)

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