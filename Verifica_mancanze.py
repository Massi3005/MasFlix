import os
import re
import json
import html
import unicodedata
import requests
from guessit import guessit
import sys  
import webbrowser

class TeeFile:
    """Replica su file e su console (stdout)."""
    def __init__(self, file_obj, also=sys.stdout):
        self._f = file_obj
        self._also = also
    def write(self, data):
        self._f.write(data)
        self._f.flush()
        try:
            self._also.write(data)
            self._also.flush()
        except Exception:
            pass
    def flush(self):
        try:
            self._f.flush()
        except Exception:
            pass
    def close(self):
        try:
            self._f.close()
        except Exception:
            pass


# ========== CONFIGURAZIONE ==========
TMDB_API_KEY = "69ebc1982df917ee6acdb3ede8d56714"
TIMEOUT = 10
BASE_FOLDER = r"F:\DivX\Altro"
SERIE_FOLDERS = ["SerieTV", "Anime"]
STAR_TREK_CONTAINER = "Star Trek"   # appiattisci le sottoserie (come nel tuo catalogo)

# CONTENITORI: cartelle da appiattire (es. Star Trek, Stargate)
CONTAINER_FOLDERS = ["Star Trek", "Stargate", "Dragon Ball", "The Walking Dead - Series"]
_CONTAINERS_LC = {c.lower() for c in CONTAINER_FOLDERS}
# se preferisci puoi aggiungere qui altri nomi di cartelle contenitore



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
    
}

# (serie\\sottocartella) -> (tmdb_id, stagione_tmdb [, stagione_virtuale])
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
    r"Sandokan\Stagione 2 - Sandokan alla riscossa (1977)": (43966, 2, 1), 
    r"Sandokan\Stagione 3 - Il Ritorno di Sandokan (1996)": (40808, 1, 3),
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

# File -> (tmdb_id, stagione_api, episodio_api[, stagione_virtuale opzionale])
# Per il controllo mancanze bastano id, stagione_api, episodio.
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
    "3x01 - 'Il Ritorno Di Sandokan - 1ª Parte' - Sandokan.avi": (40808, 1, 1),
    "3x02 - 'Il Ritorno Di Sandokan - 2ª Parte' - Sandokan.avi": (40808, 1, 2),
    "3x03 - 'Il Ritorno Di Sandokan - 3ª Parte' - Sandokan.avi": (40808, 1, 3),
    "3x04 - 'Il Ritorno Di Sandokan - 4ª Parte' - Sandokan.avi": (40808, 1, 4),
    # Dragon Ball Z - OAV
    "Dragonball Z - OAV - 01 - La Vendetta Divina.mp4": 28609,
    "DragonBall Z - OAV - 02 - Il Più Forte Del Mondo.mp4": 39100,
    "Dragonball Z - OAV - 03 - La Grande Battaglia Per Il Destino Del Mondo.mp4": 39101,
    "Dragonball Z - OAV - 04 - La Sfida Dei Guerrieri Invincibili.avi": 39102,
    "Dragonball Z - OAV - 05 - Il Destino Dei Saiyan.mp4": 24752,
    "Dragonball Z - OAV - 06 - L'invasione Di Neo Namek.avi": 39103,
    "Dragonball Z - OAV - 07 - I Tre Super Saiyan.avi": 39104,
    "Dragonball Z - OAV - 08 - Il Super Saiyan Della Leggenda.avi": 34433,
    "Dragonball Z - OAV - 09 - La Minaccia Del Demone Malvagio.avi": 39105,
    "Dragonball Z - OAV - 10 - Sfida Alla Leggenda.mp4": 44251,
    "Dragonball Z - OAV - 11 - I'irriducibile Bio-Combattente.avi": 39106,
    "Dragonball Z - OAV - 12 - Il Diabolico Guerriero Degli Inferi.avi": 39107,
    "Dragonball Z - OAV - 13 - L'eroe Del Pianeta Conuts,mp4": 39108,
    "Dragonball Z - OAV - 14 - Special 01 - Le Origini Del Mito.avi": (12971, 0, 1),
    "Dragonball Z - OAV - 15 - Special 02 - La storia di Trunks.mp4": (12971, 0, 4),
    
}

# ========== AUTO-CARICAMENTO OVERRIDES DA UN TUO FILE (se presente) ==========
OVERRIDES_LOADED = False
def try_load_overrides_from_neighbor():
    """
    Se nella stessa cartella c'è un tuo script (es. cataloga_Serie.py/.pyw o genera_catalogo_serie.pyw)
    prova a fare exec() e recuperare i tre dizionari override_* per riusarli pari-pari.
    """
    global override_series_ids, override_season_ids, override_episode_ids, OVERRIDES_LOADED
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
                OVERRIDES_LOADED = True
                return True
            except Exception:
                pass
    return False

#try_load_overrides_from_neighbor()

# ========== UTILS ==========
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

# Cache stagioni -> episodi (numeri e titoli)
_tmdb_season_map_cache = {}  # (serie_id, season_num) -> {ep_num: {"name": str, "overview": str}}

def tmdb_season_map(serie_id, season_num):
    """
    Restituisce una mappa: episode_number -> {"name": titolo, "overview": descrizione}
    con fallback EN per i campi mancanti. Cache in RAM.
    """
    key = (serie_id, season_num)
    if key in _tmdb_season_map_cache:
        return _tmdb_season_map_cache[key]

    data_it = http_get(f"https://api.themoviedb.org/3/tv/{serie_id}/season/{season_num}",
                       {"api_key": TMDB_API_KEY, "language": "it-IT"}) or {}
    eps_it = data_it.get("episodes") or []

    # costruisci mappa base IT
    mp = {}
    for e in eps_it:
        if not isinstance(e, dict): 
            continue
        n = e.get("episode_number")
        if n is None:
            continue
        mp[n] = {"name": e.get("name") or "", "overview": e.get("overview") or ""}

    # fallback EN per riempire buchi
    need_fb = any((not v["name"] or not v["overview"]) for v in mp.values())
    if need_fb or not mp:
        data_en = http_get(f"https://api.themoviedb.org/3/tv/{serie_id}/season/{season_num}",
                           {"api_key": TMDB_API_KEY, "language": "en-US"}) or {}
        eps_en = data_en.get("episodes") or []
        # se mp vuota, popolala con EN
        if not mp and eps_en:
            for e in eps_en:
                if not isinstance(e, dict):
                    continue
                n = e.get("episode_number")
                if n is None:
                    continue
                mp[n] = {"name": e.get("name") or "", "overview": e.get("overview") or ""}

        else:
            # integra EN dove IT è vuoto
            en_idx = {e.get("episode_number"): e for e in eps_en if isinstance(e, dict)}
            for n, v in mp.items():
                if (not v["name"] or not v["overview"]) and n in en_idx:
                    v["name"] = v["name"] or (en_idx[n].get("name") or "")
                    v["overview"] = v["overview"] or (en_idx[n].get("overview") or "")

    _tmdb_season_map_cache[key] = mp
    return mp

def tmdb_season_episode_numbers(serie_id, season_num):
    """Ritorna il set dei numeri episodio per (serie_id, season)."""
    mp = tmdb_season_map(serie_id, season_num)
    return set(mp.keys())

# ========== MATCHING OVERRIDE NORMALIZZATO ==========
def build_norm_override_seasons():
    r"""
    Crea una mappa normalizzata (serie\\sotto -> tuple override)
    (case-insensitive, spazi multipli compressi, / -> \).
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

    local_map = {}   # (sid, sn_api) -> set episodi
    sids_usati = set()
    non_riconosciuti = []

    # 2) Walk
    for root, _, files in os.walk(serie_path):
        sf = os.path.basename(root)
        rel_key = f"{serie_nome}\\{sf}"
        nk = normalize_key(rel_key)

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

            # a) Override per file
            if file in override_episode_ids:
                raw = override_episode_ids[file]
                # caso classico: (tmdb_id, stagione_api, episodio)
                if isinstance(raw, (list, tuple)) and len(raw) >= 3:
                    sid, sn_api, ep = raw[:3]
                # caso int (episode TMDb id) -> Cataloga lo usa solo per metadata;
                # per il rilevamento (mapping) usiamo comunque il parsing dal filename / serie_id_base
                elif isinstance(raw, int):
                    # log informativo (non blocca)
                    print(f"   ℹ️ Override episodio (EPISODE_ID) per file '{file}' -> episode_tmdb_id={raw} (usato per metadata).", file=fh_txt)
                else:
                    # altri formati (str/dict) li ignoro qui: lascia il parsing standard (guessit / fallback)
                    pass


            # b) Override per cartella (stagione)
            if sid is None and ovr_stagione:
                if len(ovr_stagione) >= 2:
                    sid = ovr_stagione[0]
                    sn_api = ovr_stagione[1]
                _, ep = estrai_info_episodio(file)

            # c) Fallback: ID base + parsing S/E
            if sid is None:
                sid = serie_id_base
                sn_api, ep = estrai_info_episodio(file)

            if not sid or not isinstance(sn_api, int) or not isinstance(ep, int):
                non_riconosciuti.append(os.path.join(root, file))
                continue

            sids_usati.add(sid)
            local_map.setdefault((sid, sn_api), set()).add(ep)

    # Log non riconosciuti
    if non_riconosciuti:
        print(f"  ⚠️ File non mappati: {len(non_riconosciuti)}", file=fh_txt)
        for p in non_riconosciuti[:10]:
            print(f"     - {p}", file=fh_txt)
        if len(non_riconosciuti) > 10:
            print(f"     ... (+{len(non_riconosciuti)-10} altri)", file=fh_txt)

    return local_map, sids_usati

def fmt_ranges(lst):
    """Compatta una lista di interi in intervalli tipo E01–E05, E07."""
    if not lst:
        return "-"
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

def genera_report():
    tot_missing = 0
    tot_extra = 0
    serie_contate = 0

    html_lines = []
    html_lines.append('<html><head><meta charset="utf-8"><title>Report Mancanze Serie/Anime</title></head>')
    html_lines.append('<body style="background:#000;color:#0f0;font-family:Segoe UI,Arial,sans-serif">')
    html_lines.append('<h2>Report Mancanze Serie/Anime</h2>')
    html_lines.append(f"<p>Override esterni caricati: <b>{'SÌ' if OVERRIDES_LOADED else 'NO'}</b></p>")

    with open(TXT_REPORT, "w", encoding="utf-8") as _fh_txt:
        fh_txt = TeeFile(_fh_txt)  

        base_paths = []
        for tipo in SERIE_FOLDERS:
            p = os.path.join(BASE_FOLDER, tipo)
            if os.path.isdir(p):
                base_paths.append((tipo, p))

        # Conta serie (flatten Star Trek)
        all_series = []
        for tipo, path_tipo in base_paths:
            for voce in sorted(os.listdir(path_tipo)):
                p = os.path.join(path_tipo, voce)
                if not os.path.isdir(p):
                    continue

                # se è una cartella contenitore (es. "Star Trek", "Stargate" ecc.),
                # aggiungi ogni sottocartella come singola "serie"
                if voce.lower() in _CONTAINERS_LC:
                    for child in sorted(os.listdir(p)):
                        cp = os.path.join(p, child)
                        if os.path.isdir(cp):
                            # (tipo, nome_serie, path, is_container_child)
                            all_series.append((tipo, child, cp, True))
                else:
                    all_series.append((tipo, voce, p, False))


        html_lines.append(f"<p>Trovate <b>{len(all_series)}</b> serie/anime nelle cartelle configurate.</p>")

        for idx, (tipo, serie_nome, serie_path, from_star) in enumerate(all_series, 1):
            serie_contate += 1
            fh_txt.write("\n" + "="*80 + "\n")
            print(f"Analizzo serie: {serie_nome}", file=fh_txt)

            local_map, sids_usati = analizza_serie(serie_nome, serie_path, from_star, fh_txt)
            if not local_map:
                print("  ⚠️ Nessun episodio rilevato (o nessun mapping valido).", file=fh_txt)
                html_lines.append(f"<h3>{html.escape(serie_nome)}</h3><p style='color:#f66'>Nessun episodio rilevato.</p>")
                continue

            html_lines.append(f"<h3>{html.escape(serie_nome)}</h3>")
            for sid in sorted(sids_usati):
                det = tmdb_series_details(sid) or {}
                tmdb_name = det.get("name") or f"TMDb #{sid}"
                seasons = det.get("seasons") or []
                tmdb_season_nums = sorted({s.get("season_number") for s in seasons if isinstance(s, dict) and s.get("season_number") is not None})
                if not INCLUDE_SEASON_0:
                    tmdb_season_nums = [n for n in tmdb_season_nums if n != 0]

                local_seasons_for_sid = {sn for (sid_k, sn) in local_map.keys() if sid_k == sid}

                html_lines.append(f"<p><b>TMDb:</b> {html.escape(tmdb_name)} (ID {sid})</p>")
                html_lines.append('<table border="1" cellspacing="0" cellpadding="6" style="border-color:#0f0;color:#0f0; width:100%; max-width:1200px;">')
                html_lines.append("<tr><th>Stagione</th><th>Locali</th><th>TMDb</th><th>Mancanti</th><th>Extra</th></tr>")

                season_set = sorted(set(tmdb_season_nums) | set(local_seasons_for_sid))

                for sn in season_set:
                    local_eps = local_map.get((sid, sn), set())
                    tmdb_eps  = set()
                    if sn in tmdb_season_nums:
                        tmdb_eps = tmdb_season_episode_numbers(sid, sn)

                    missing = sorted(e for e in (tmdb_eps - local_eps))
                    extra   = sorted(e for e in (local_eps - tmdb_eps))

                    if missing:
                        tot_missing += len(missing)
                    if extra:
                        tot_extra += len(extra)

                    html_lines.append(
                        f"<tr><td>S{sn:02d}</td>"
                        f"<td>{len(local_eps)}</td>"
                        f"<td>{len(tmdb_eps) if tmdb_eps else '-'}</td>"
                        f"<td style='color:#f66'>{html.escape(fmt_ranges(missing))}</td>"
                        f"<td style='color:#ff0'>{html.escape(fmt_ranges(extra))}</td></tr>"
                    )

                    print(f"  S{sn:02d}: locali={len(local_eps)} tmdb={len(tmdb_eps) if tmdb_eps else 0} "
                          f"mancanti={missing} extra={extra}", file=fh_txt)

                    # SEZIONE AGGIUNTA: elenco titoli mancanti
                    if missing:
                        # mappa ep_num -> {name, overview}
                        mp = tmdb_season_map(sid, sn)
                        # HTML collapsible
                        html_lines.append(
                            "<tr><td colspan='5' style='background:#111;'>"
                            "<details open>"
                            f"<summary style='cursor:pointer;color:#f66'>Titoli mancanti (S{sn:02d})</summary>"
                            "<ul>"
                        )
                        for e in missing:
                            tit = (mp.get(e) or {}).get("name") or "N/D"
                            html_lines.append(f"<li><b>E{e:02d}</b> — {html.escape(tit)}</li>")
                            print(f"     - E{e:02d} — {tit}", file=fh_txt)
                        html_lines.append("</ul></details></td></tr>")

                html_lines.append("</table>")

        # Riepilogo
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
    try:
        webbrowser.open(HTML_REPORT)
    except Exception as e:
        print(f"Non riesco ad aprire il report HTML automaticamente: {e}")
