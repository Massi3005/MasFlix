# -*- coding: utf-8 -*-
"""
Verifica_manzanze.pyw
Controlla se nelle tue Serie/Anime mancano stagioni/episodi confrontando i file locali con TMDb.

Cosa fa:
- Scansiona BASE_FOLDER / SERIE_FOLDERS
- Supporta "cartelle contenitore" (es. Star Trek, Stargate) come in Cataloga_Serie.py
- Mappa ogni file in (tmdb_id, stagione_api, episodio) usando, in ordine:
    1) override_episode_ids   (match esatto sul nome file – DA COMPILARE TU)
    2) override_season_ids    (match su "Serie\\SottoCartella" o "Contenitore\\Serie\\SottoCartella" – DA COMPILARE TU)
    3) estrazione SxxExx / 1xNN / prefisso numerico dal filename + override_series_ids (DA COMPILARE TU)
       altrimenti, ricerca TMDb del titolo cartella come fallback.

- Interroga TMDb per ogni (tmdb_id, stagione_api) per la lista episodi
- Genera "report_mancanze.htm" (stile dark/verde) + "report_mancanze.txt"
- Apre automaticamente l'HTML alla fine (Windows: os.startfile, altrimenti webbrowser.open)

Requisiti:
    pip install requests guessit

Nota sui dizionari di override:
    Come richiesto, i tre dizionari override_* qui sotto sono VUOTI.
    Compilali tu in questo file quando ti è comodo.
"""

import os
import re
import html
import json
import unicodedata
import webbrowser
import requests
from guessit import guessit

# ========== CONFIGURAZIONE BASE (allineata a Cataloga_Serie.py) ==========
TMDB_API_KEY = "69ebc1982df917ee6acdb3ede8d56714"
TIMEOUT = 10

# Radice e sottocartelle dove cercare
BASE_FOLDER = r"F:\\DivX\\Altro"
SERIE_FOLDERS = ["SerieTV", "Anime"]

# Cartelle "contenitore" da appiattire (es. ogni sottocartella è una serie distinta)
CONTAINER_FOLDERS = ["Star Trek", "Stargate"]
_CONTAINERS_LC = {c.lower() for c in CONTAINER_FOLDERS}

# Includere la stagione 0 (Specials) nel confronto?
INCLUDE_SEASON_0 = False

# Estensioni considerate "video"
EXT_VIDEO = {".avi", ".mp4", ".mkv", ".mov", ".wmv", ".flv", ".mpeg", ".mpg"}

# Output
HTML_REPORT = "report_mancanze.htm"
TXT_REPORT  = "report_mancanze.txt"

# ========== OVERRIDES (VUOTI: li riempirai tu) ==========
# Serie -> tmdb_id
override_series_ids = {
    # "Doctor Who": 57243,
    # "Bleach": 30984,
    # "0. Star Trek - Serie Classica": 253,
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
}

# (serie\\sottocartella) -> (tmdb_id, stagione_tmdb [, stagione_virtuale opzionale - ignorata qui])
override_season_ids = {
    # "Doctor Who\\14°stagione": (239770, 0, 14),  # ESEMPIO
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
    "Doctor Who\\1° stagione": (57243, 1, 1),
    "Doctor Who\\14°stagione": (239770, 0, 14),
    "Doctor Who\\15°stagione": (239770, 1, 15),
    "Doctor Who\\16°stagione": (239770, 2, 16),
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
}

# File -> (tmdb_id, stagione_api, episodio_api[, stagione_virtuale opzionale - ignorata qui])
# Per il controllo mancanze ci bastano id, stagione_api, episodio
override_episode_ids = {
    # "Esempio Episodio.mkv": (282802, 1, 1),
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
    # --- Doctor Who Special 60° Anniversario
    "14x01 - 'The Star Beast' - Doctor Who.mp4": (239770, 0, 1),
    "14x02 - 'Wild Blue Yonder' - Doctor Who.mp4": (239770, 0, 2),
    "14x03 - 'The Giggle' - Doctor Who.mp4": (239770, 0, 3),
    "14x04 - 'The Church on Ruby Road' - Doctor Who.mp4": (239770, 0, 4),
    "14x05 - 'Gioia ai Mondi' - Doctor Who.mp4": (239770, 0, 5),
    # --- Doctor Who 14 convertita in 15
    "15x01 - 'La stazione spaziale dei bambini' - 15°stagione.mp4": (239770, 1, 1),
    "15x02 - 'Maestro' - 15°stagione.mp4": (239770, 1, 2),
    "15x03 - 'L'Algoritmo della morte' - 15°stagione.mp4": (239770, 1, 3),
    "15x04 - 'Il cerchio delle fate' - 15°stagione.mp4": (239770, 1, 4),
    "15x05 - 'Il pianeta dei mostri' - 15°stagione.mp4": (239770, 1, 5),
    "15x06 - 'Nessuno è quel che sembra' - 15°stagione.mp4": (239770, 1, 6),
    "15x07 - 'Il dio della morte' - 15°stagione.mp4": (239770, 1, 7),
    "15x08 - 'Morte e Rinascita' - 15°stagione.mp4": (239770, 1, 8),
    # --- Doctor Who 15 convertita in 16
    "16x01 - 'La Rivoluzione dei Robot' - Doctor Who.mp4": (239770, 2, 1),
    "16x02 - 'LUX' - Doctor Who.mp4": (239770, 2, 2),
    "16x03 - 'Profondità otto chilometri' - Doctor Who.mp4": (239770, 2, 3),
    "16x04 - 'Il cerchio delle fate' - Doctor Who.mp4": (239770, 2, 4),
    "16x05 - 'La storia e il motore' - Doctor Who.mp4": (239770, 2, 5),
    "16x06 - 'IL FESTIVAL DELLA CANZONE INTERSTELLARE' - Doctor Who.mp4": (239770, 2, 6),
    "16x07 - 'IL MONDO DEI DESIDERI' - Doctor Who.mp4": (239770, 2, 7),
    "16x08 - 'Morte e Rinascita' - Doctor Who.mp4": (239770, 2, 8),
    # --- Lamù Urusei (2022)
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
    # --- The Seven Deadly Sins: Four Knights of the Apocalypse --> mappa file per stagione 2 virtuale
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
    # --- Bem il mostro umano (Bem II) - seconda stagione con ID diverso dalla prima 
    "2x01 - 'L olmo che chiama il sangue' - Bem il mostro umano.mkv": (282802, 1, 1),
    "2x02 - 'Il mostro della città innevata' - Bem il mostro umano.mkv": (282802, 1, 2),
}

# Flag informativo per il report
OVERRIDE_ESTERNI_CARICATI = False  # teniamolo fisso a NO per questa versione

# ========== NORMALIZZAZIONE CHIAVI PER OVERRIDES ==========
def _normalize_key(s: str) -> str:
    # minuscole, spazi multipli compressi, strip, rimuovi combinazioni unicode, usa backslash
    s = unicodedata.normalize("NFKC", s or "")
    s = s.replace("/", "\\")
    s = re.sub(r"\s+", " ", s).strip().lower()
    return s

# Versioni normalizzate (per match comodo)
_OVR_SERIES_NORM = { _normalize_key(k): v for k, v in override_series_ids.items() }
_OVR_SEASON_NORM = { _normalize_key(k): v for k, v in override_season_ids.items() }

# ========== UTILS ==========
def log_print(s, fh_txt):
    print(s)
    fh_txt.write(str(s) + "\n")

def estrai_info_episodio(nomefile):
    """
    Ritorna (season, episode) da nome file.
    - prima prova 'guessit'
    - poi pattern 1xNN oppure SxxExx
    - poi prefisso numerico a 2-3 cifre => season=1
    """
    info = guessit(nomefile)
    season = info.get('season')
    episode = info.get('episode')
    if isinstance(season, list): season = season[0]
    if isinstance(episode, list): episode = episode[0]

    if season is None or episode is None:
        m = re.search(r"(?:\b|_)(\d{1,2})x(\d{2})(?:\b|_)", nomefile, re.IGNORECASE)
        if m:
            season, episode = int(m.group(1)), int(m.group(2))

    if season is None or episode is None:
        m = re.search(r"(?:\b|_)s0*(\d{1,2})e0*(\d{2})(?:\b|_)", nomefile, re.IGNORECASE)
        if m:
            season, episode = int(m.group(1)), int(m.group(2))

    if season is None or episode is None:
        m = re.match(r"^0*(\d{1,3})", nomefile)  # es: "012 Titolo" => S1E12
        if m:
            season, episode = 1, int(m.group(1))

    return season, episode

# ========== TMDb HELPERS ==========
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

def tmdb_series_details(serie_id: int):
    d = http_get(f"https://api.themoviedb.org/3/tv/{serie_id}",
                 {"api_key": TMDB_API_KEY, "language": "it-IT"}) or {}
    if not d.get("name") or not d.get("seasons"):
        d_en = http_get(f"https://api.themoviedb.org/3/tv/{serie_id}",
                        {"api_key": TMDB_API_KEY, "language": "en-US"}) or {}
        for k in ("name", "seasons", "number_of_seasons"):
            if not d.get(k) and d_en.get(k) is not None:
                d[k] = d_en.get(k)
    return d

_tmdb_season_cache = {}  # (serie_id, season_num) -> dict with: "episodes": set(nums), "titles": {num: title}
def tmdb_season(serie_id: int, season_num: int):
    key = (serie_id, season_num)
    if key in _tmdb_season_cache:
        return _tmdb_season_cache[key]

    data_it = http_get(f"https://api.themoviedb.org/3/tv/{serie_id}/season/{season_num}",
                       {"api_key": TMDB_API_KEY, "language": "it-IT"}) or {}
    data_en = None
    if not data_it.get("episodes"):
        data_en = http_get(f"https://api.themoviedb.org/3/tv/{serie_id}/season/{season_num}",
                           {"api_key": TMDB_API_KEY, "language": "en-US"}) or {}
    eps = data_it.get("episodes") or (data_en.get("episodes") if data_en else []) or []
    ep_nums = set()
    titles = {}
    for e in eps:
        try:
            n = int(e.get("episode_number"))
        except Exception:
            continue
        ep_nums.add(n)
        title = e.get("name") or ""
        if not title and not data_en:
            # tenta EN se non già fatto
            data_en = http_get(f"https://api.themoviedb.org/3/tv/{serie_id}/season/{season_num}",
                               {"api_key": TMDB_API_KEY, "language": "en-US"}) or {}
            e_en = None
            for enep in (data_en.get("episodes") or []):
                if enep.get("episode_number") == n:
                    e_en = enep
                    break
            title = (e_en or {}).get("name") or ""
        titles[n] = title or f"Episodio {n}"
    out = {"episodes": ep_nums, "titles": titles}
    _tmdb_season_cache[key] = out
    return out

def tmdb_season_episode_numbers(serie_id: int, season_num: int):
    return tmdb_season(serie_id, season_num)["episodes"]

def tmdb_episode_title(serie_id: int, season_num: int, episode_num: int):
    return tmdb_season(serie_id, season_num)["titles"].get(episode_num, f"Episodio {episode_num}")

# ========== ANALISI SERIE ==========
def analizza_serie(serie_nome: str, serie_path: str, container_name: str | None, fh_txt):
    """
    Ritorna:
        - local_map: dict {(tmdb_id, stagione_api) -> set(episodi)}
        - sids_usati: set(tmdb_id)
    """
    # 1) Determina ID base della serie (override o ricerca)
    serie_id_base = None
    nk_serie = _normalize_key(serie_nome)
    if nk_serie in _OVR_SERIES_NORM:
        serie_id_base = _OVR_SERIES_NORM[nk_serie]
    else:
        # pulizia tipica dei prefissi "1. Serie", "2. Serie"
        clean = re.sub(r"^\d+\\.\s*", "", serie_nome).strip()
        found = tmdb_search_series(clean)
        if found:
            serie_id_base = found["id"]

    local_map: dict[tuple[int, int], set[int]] = {}
    sids_usati = set()
    non_riconosciuti = []

    # 2) Walk dei file
    for root, _, files in os.walk(serie_path):
        sf = os.path.basename(root)  # sottocartella di stagione/arc/etc
        rel_key = f"{serie_nome}\\{sf}"
        nk = _normalize_key(rel_key)

        # se siamo in un contenitore, prova anche "Contenitore\\Serie\\SottoCartella"
        nk_cont = None
        if container_name:
            nk_cont = _normalize_key(f"{container_name}\\{serie_nome}\\{sf}")

        ovr_stagione = _OVR_SEASON_NORM.get(nk) or (_OVR_SEASON_NORM.get(nk_cont) if nk_cont else None)

        for fname in files:
            ext = os.path.splitext(fname)[1].lower()
            if ext not in EXT_VIDEO:
                continue

            sid = None
            sn_api = None
            ep = None

            # 2.a Override file puntuale
            if fname in override_episode_ids:
                tpl = override_episode_ids[fname]
                if isinstance(tpl, (list, tuple)) and len(tpl) >= 3:
                    sid, sn_api, ep = int(tpl[0]), int(tpl[1]), int(tpl[2])

            # 2.b Override per cartella (stagione)
            if sid is None and ovr_stagione:
                if len(ovr_stagione) >= 2:
                    sid = int(ovr_stagione[0])
                    sn_api = int(ovr_stagione[1])
                # l'episodio lo ricaviamo dal nome file
                _, ep = estrai_info_episodio(fname)

            # 2.c Fallback: ID base + parsing S/E
            if sid is None:
                sid = serie_id_base
                sn_api, ep = estrai_info_episodio(fname)

            # Se ancora incompleto, scarta
            if not sid or not isinstance(sn_api, int) or not isinstance(ep, int):
                non_riconosciuti.append(os.path.join(root, fname))
                continue

            sids_usati.add(sid)
            local_map.setdefault((sid, sn_api), set()).add(ep)

    # Log non riconosciuti
    if non_riconosciuti:
        log_print(f"  ⚠️ File non mappati (S/E non riconosciuti o ID assente): {len(non_riconosciuti)}", fh_txt)
        for p in non_riconosciuti[:10]:
            log_print(f"     - {p}", fh_txt)
        if len(non_riconosciuti) > 10:
            log_print(f"     . (+{len(non_riconosciuti)-10} altri)", fh_txt)

    return local_map, sids_usati

# ========== REPORT ==========
def _fmt_intervalli_eps(lst):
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

def _html_missing_titles_row(serie_id, season_num, missing_eps):
    if not missing_eps:
        return ""
    # Costruisci lista titoli (IT/EN fallback)
    lis = []
    for e in sorted(missing_eps):
        titolo = tmdb_episode_title(serie_id, season_num, e)
        lis.append(f"<li><b>E{e:02d}</b> — {html.escape(titolo)}</li>")
    return (
        f"<tr><td colspan='5' style='background:#111;'>"
        f"<details open><summary style='cursor:pointer;color:#f66'>Titoli mancanti (S{season_num:02d})</summary>"
        f"<ul>{''.join(lis)}</ul></details></td></tr>"
    )

def genera_report():
    tot_missing = 0
    tot_extra = 0
    serie_contate = 0

    html_lines = []
    html_lines.append('<html><head><meta charset="utf-8"><title>Report Mancanze Serie/Anime</title></head>')
    html_lines.append('<body style="background:#000;color:#0f0;font-family:Segoe UI,Arial,sans-serif">')
    html_lines.append('<h2>Report Mancanze Serie/Anime</h2>')
    html_lines.append(f"<p>Override esterni caricati: <b>{'SI' if OVERRIDE_ESTERNI_CARICATI else 'NO'}</b></p>")

    with open(TXT_REPORT, "w", encoding="utf-8") as fh_txt:
        # Raccogli cartelle base realmente esistenti
        base_paths = []
        for tipo in SERIE_FOLDERS:
            p = os.path.join(BASE_FOLDER, tipo)
            if os.path.isdir(p):
                base_paths.append((tipo, p))

        # 1) Colleziona serie (flatten contenitori)
        all_series = []  # tuple: (tipo, serie_nome, serie_path, container_name | None)
        for _tipo, path_tipo in base_paths:
            for voce in sorted(os.listdir(path_tipo)):
                p = os.path.join(path_tipo, voce)
                if not os.path.isdir(p):
                    continue
                if voce.lower() in _CONTAINERS_LC:
                    # ogni sottocartella è una serie
                    for child in sorted(os.listdir(p)):
                        cp = os.path.join(p, child)
                        if os.path.isdir(cp):
                            all_series.append((_tipo, child, cp, voce))
                else:
                    all_series.append((_tipo, voce, p, None))

        html_lines.append(f"<p>Trovate <b>{len(all_series)}</b> serie/anime nelle cartelle configurate.</p>")

        # 2) Analizza ogni serie
        for _tipo, serie_nome, serie_path, container_name in all_series:
            serie_contate += 1
            fh_txt.write("\n" + "="*80 + "\n")
            log_print(f"Analizzo serie: {serie_nome}", fh_txt)

            local_map, sids_usati = analizza_serie(serie_nome, serie_path, container_name, fh_txt)
            if not local_map:
                log_print("  ⚠️ Nessun episodio rilevato (o nessun mapping valido).", fh_txt)
                html_lines.append(f"<h3>{html.escape(serie_nome)}</h3><p style='color:#f66'>Nessun episodio rilevato.</p>")
                continue

            # 3) Per ogni TMDb ID trovato nella serie: confronta stagioni/episodi
            html_lines.append(f"<h3>{html.escape(serie_nome)}</h3>")
            for sid in sorted(sids_usati):
                det = tmdb_series_details(sid) or {}
                tmdb_name = det.get("name") or f"TMDb #{sid}"
                seasons = det.get("seasons") or []
                # stagioni valide TMDb
                tmdb_season_nums = sorted({s.get("season_number") for s in seasons if isinstance(s, dict) and s.get("season_number") is not None})
                if not INCLUDE_SEASON_0:
                    tmdb_season_nums = [n for n in tmdb_season_nums if n != 0]

                # stagioni locali viste per questo sid
                local_seasons_for_sid = {sn for (sid_k, sn) in local_map.keys() if sid_k == sid}

                html_lines.append(f"<p><b>TMDb:</b> {html.escape(tmdb_name)} (ID {sid})</p>")
                html_lines.append('<table border="1" cellspacing="0" cellpadding="6" style="border-color:#0f0;color:#0f0; width:100%; max-width:1200px;">')
                html_lines.append("<tr><th>Stagione</th><th>Locali</th><th>TMDb</th><th>Mancanti</th><th>Extra</th></tr>")

                # Unione stagioni da controllare = TMDb ufficiali ∪ locali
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

                    html_lines.append(
                        f"<tr><td>S{sn:02d}</td>"
                        f"<td>{len(local_eps)}</td>"
                        f"<td>{len(tmdb_eps) if tmdb_eps else '-'}</td>"
                        f"<td style='color:#f66'>{html.escape(_fmt_intervalli_eps(missing))}</td>"
                        f"<td style='color:#ff0'>{html.escape(_fmt_intervalli_eps(extra))}</td></tr>"
                    )

                    # Riga dettagli titoli mancanti
                    if missing:
                        html_lines.append(_html_missing_titles_row(sid, sn, missing))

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

def apri_report():
    try:
        # Windows
        os.startfile(HTML_REPORT)  # type: ignore[attr-defined]
        return
    except Exception:
        pass
    try:
        webbrowser.open('file://' + os.path.abspath(HTML_REPORT), new=2)
    except Exception:
        pass

# ========== MAIN ==========
if __name__ == "__main__":
    serie, miss, extra = genera_report()
    print("\n" + "="*60)
    print(f"Finito. Serie/Anime: {serie} | Mancanti: {miss} | Extra: {extra}")
    print(f"Report: {HTML_REPORT} + {TXT_REPORT}")
    apri_report()
