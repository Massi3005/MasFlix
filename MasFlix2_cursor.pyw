# MasFlix2.py
# Requisiti: pip install PySide6
# Novità:
# - Titoli (locandine/stagioni/episodi) in grassetto
# - Clic su locandina STAGIONE -> apre subito episodi
# - Clic su card EPISODIO -> apre direttamente dettagli episodio
# - Dettagli episodio: Play + Precedente/Successivo con passaggio tra stagioni
# - Fix pulizia pannello destro (rimozione layout e widget ricorsiva)

import os, sys, json, webbrowser
import subprocess
from PySide6.QtCore import Qt, QSize, QUrl, QRegularExpression
from PySide6.QtGui import QIcon, QPixmap, QFont, QPainter, QColor, QPainterPath, QPen, QTextOption, QPalette, QRegularExpressionValidator

import re
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QSplitter,
    QListWidget, QListWidgetItem, QLabel, QPushButton, QComboBox, QLineEdit,
    QMessageBox, QToolBar, QStatusBar, QScrollArea, QFrame, QGridLayout, 
    QSizePolicy, QStatusBar, QScrollArea, QFrame, QGridLayout, QSizePolicy, 
    QAbstractItemView, QTextEdit, QDialog, QDialogButtonBox, QDialog, 
    QDialogButtonBox, QRadioButton, QCheckBox, QInputDialog
)
from PySide6.QtWidgets import QToolButton, QStyle
from PySide6.QtGui import QKeySequence, QShortcut


import unicodedata
from PySide6.QtCore import Qt, QTimer, QPropertyAnimation, QEasingCurve
from PySide6.QtGui import QPixmap, QGuiApplication
from PySide6.QtWidgets import QWidget, QLabel, QVBoxLayout, QApplication
from PySide6.QtWidgets import QGraphicsDropShadowEffect

CMD_BTN_H = 25  # cambia qui l’altezza dei tre bottoni

def _style_back_button(btn: QPushButton):
    btn.setCursor(Qt.PointingHandCursor)
    btn.setFlat(False)
    btn.setFixedHeight(25)
    btn.setStyleSheet("""
        QPushButton {
            padding: 3px 9px;
            border-radius: 8px;
            background-color: rgba(0,0,0,0.04);
            border: 1px solid rgba(0,0,0,0.18);
            color: #222;
            font-weight: 600;
        }
        QPushButton:hover  { background-color: rgba(0,0,0,0.08); }
        QPushButton:pressed{ background-color: rgba(0,0,0,0.16); }
    """)



def _style_command_button(btn: QPushButton):
    btn.setCursor(Qt.PointingHandCursor)
    btn.setAutoDefault(False)
    btn.setDefault(False)
    btn.setFlat(False)
    btn.setFixedHeight(CMD_BTN_H)  # << forza l’altezza

    btn.setStyleSheet("""
        QPushButton {
            padding: 4px 10px;
            border-radius: 8px;
            background-color: rgba(0,0,0,0.06);
            border: 1px solid rgba(0,0,0,0.22);
            color: #222;
            font-weight: 600;
        }
        QPushButton:hover  { background-color: rgba(0,0,0,0.10); }
        QPushButton:pressed{ background-color: rgba(0,0,0,0.16); }
        QPushButton:disabled{
            color: rgba(0,0,0,0.45);
            border-color: rgba(0,0,0,0.14);
            background-color: rgba(0,0,0,0.02);
        }
    """)




def resource_path(*parts):
    """
    Restituisce un path valido sia in sviluppo che da EXE (PyInstaller).
    Esempio: resource_path("Images", "splash.png")
    """
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        base = sys._MEIPASS  # cartella temporanea estratta da PyInstaller
    else:
        base = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base, *parts)

class Splash(QWidget):
    def __init__(self, pixmap_path: str,
                 fade_in_ms: int = 350,
                 stay_ms: int = 800,
                 fade_out_ms: int = 300,
                 click_to_skip: bool = True):
        super().__init__(None, Qt.FramelessWindowHint | Qt.SplashScreen)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setWindowFlag(Qt.WindowStaysOnTopHint, True)

        # Immagine splash (usa un PNG con alpha!)
        pm = QPixmap(pixmap_path)
        self.img = QLabel()
        self.img.setPixmap(pm)
        self.img.setAlignment(Qt.AlignCenter)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.img)

        # Dimensioni = immagine
        self.resize(pm.size())

        # Centro sullo schermo principale
        rect = QGuiApplication.primaryScreen().availableGeometry()
        self.move(rect.center() - self.rect().center())

        # Animazioni di opacità
        self.setWindowOpacity(0.0)
        self._fade_in = QPropertyAnimation(self, b"windowOpacity", self)
        self._fade_in.setDuration(fade_in_ms)
        self._fade_in.setEasingCurve(QEasingCurve.InOutQuad)
        self._fade_in.setStartValue(0.0)
        self._fade_in.setEndValue(1.0)

        self._fade_out = QPropertyAnimation(self, b"windowOpacity", self)
        self._fade_out.setDuration(fade_out_ms)
        self._fade_out.setEasingCurve(QEasingCurve.InOutQuad)
        self._fade_out.setStartValue(1.0)
        self._fade_out.setEndValue(0.0)

        self._stay_ms = stay_ms
        self._on_finish = None
        self._click_to_skip = click_to_skip

    def show_and_then(self, on_finish):
        """Mostra lo splash (fade-in → pausa → fade-out), poi chiama on_finish()."""
        self._on_finish = on_finish
        self.show()
        self._fade_in.finished.connect(lambda: QTimer.singleShot(self._stay_ms, self._fade_out.start))
        self._fade_out.finished.connect(self._close_and_continue)
        self._fade_in.start()

    def _close_and_continue(self):
        self.close()
        if callable(self._on_finish):
            self._on_finish()

    # opzionale: click per saltare
    def mousePressEvent(self, e):
        if self._click_to_skip:
            # interrompi eventuale fade-in e vai subito al fade-out
            if self._fade_in.state() == QPropertyAnimation.Running:
                self._fade_in.stop()
            if self.windowOpacity() < 1.0:
                self.setWindowOpacity(1.0)
            if self._fade_out.state() != QPropertyAnimation.Running:
                self._fade_out.start()


# --- FRANCHISE: lettura file ---
def load_franchise_folders(path):
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
            if isinstance(data, dict):
                return {str(k): ("" if v is None else str(v)) for k, v in data.items()}
    except FileNotFoundError:
        print(f"[INFO] {os.path.basename(path)} non trovato (nessun raggruppamento).")
    except Exception as e:
        print(f"[WARN] Errore lettura {os.path.basename(path)}: {e}")
    return {}

# normalizza stringa per le chiavi di sort (come nel vecchio)
def _norm(s: str) -> str:
    s = str(s or "")
    s = unicodedata.normalize("NFKD", s)
    s = s.encode("ascii", "ignore").decode("ascii")
    s = s.lower()
    s = re.sub(r"[_\W]+", " ", s)
    return " ".join(s.split())

# anno film
def film_year(item) -> int:
    for k in ("anno", "year"):
        v = item.get(k)
        if v is None:
            continue
        try:
            y = int(str(v)[:4])
            if 1800 <= y <= 2100:
                return y
        except Exception:
            pass
    return 9999

# primo file episodio per una serie (serve per risalire al gruppo/anno)
def _series_first_episode_path(item: dict) -> str:
    for st in item.get("stagioni", []):
        for ep in st.get("episodi", []):
            p = ep.get("file")
            if p:
                return p
    return ""

# anno serie (come nel vecchio: prova vari campi, poi nome file)
def series_year(item) -> int:
    for k in ("anno", "year", "first_air_date", "release_date", "data", "data_inizio"):
        v = item.get(k)
        if not v:
            continue
        s = str(v)
        try:
            y = int(s[:4])
            if 1800 <= y <= 2100:
                return y
        except Exception:
            pass
        m = re.search(r"(?<!\d)(19|20)\d{2}(?!\d)", s)
        if m:
            try:
                y = int(m.group(0))
                if 1800 <= y <= 2100:
                    return y
            except Exception:
                pass
    base = os.path.basename(_series_first_episode_path(item) or "")
    m = re.search(r"(?<!\d)(19|20)\d{2}(?!\d)", base)
    if m:
        try:
            y = int(m.group(0))
            if 1800 <= y <= 2100:
                return y
        except Exception:
            pass
    return 9999

# --- mappa cartelle -> nome gruppo (come nel vecchio) ---
def film_group_for_item(item, groups: dict) -> str | None:
    path_raw = item.get("file") or ""
    try:
        parent_parts = [_norm(p) for p in os.path.normpath(os.path.dirname(path_raw)).split(os.sep) if p]
    except Exception:
        parent_parts = []
    for folder_name, display in (groups or {}).items():
        if _norm(folder_name) in parent_parts:
            return display or folder_name
    return None

def series_group_for_item(item, groups: dict) -> str | None:
    path_raw = item.get("file") or ""
    if not path_raw:
        path_raw = _series_first_episode_path(item)
    try:
        parent_parts = [_norm(p) for p in os.path.normpath(os.path.dirname(path_raw)).split(os.sep) if p]
    except Exception:
        parent_parts = []
    for folder_name, display in (groups or {}).items():
        if _norm(folder_name) in parent_parts:
            return display or folder_name
    return None

# --- chiavi di ordinamento come nel vecchio MasFlix ---
def film_sort_key(item, film_groups: dict):
    titolo_key = _norm(item.get("titolo", ""))
    grp = film_group_for_item(item, film_groups)
    if grp:
        return (_norm(grp), 0, film_year(item), titolo_key)
    else:
        return (titolo_key, 1, titolo_key)

def series_sort_key(item, series_groups: dict):
    titolo_key = _norm(item.get("titolo", ""))
    grp = series_group_for_item(item, series_groups)
    if grp:
        y = series_year(item)
        return (_norm(grp), 0, (1 if y == 9999 else 0), y, titolo_key)
    else:
        return (titolo_key, 1, titolo_key)
        
        
def is_anime_item(item: dict) -> bool:
    """True se l'item è Anime (per campi, generi, TMDb o percorso cartelle)."""
    needles = ("anime", "animazione", "animation", "cartoon", "cartoni")

    # 1) campi testuali tipici
    for k in ("tipo", "categoria", "formato"):
        v = str(item.get(k, "")).lower()
        if any(n in v for n in needles):
            return True

    # 2) generi (lista di stringhe)
    for g in item.get("generi", []):
        if any(n in str(g).lower() for n in needles):
            return True

    # 3) TMDb genres (lista di dict)
    for g in item.get("tmdb_genres", []):
        if isinstance(g, dict):
            if g.get("id") == 16:  # Animation
                return True
            name = str(g.get("name", "")).lower()
            if any(n in name for n in needles):
                return True

    # 4) PERCORSO CARTELLE (nuovo): es. ...\Serie\Anime\Titolo\...
    path = item.get("file") or _series_first_episode_path(item) or ""
    if path:
        try:
            parts = [ _norm(p) for p in os.path.normpath(os.path.dirname(path)).split(os.sep) if p ]
            if any(any(n in part for n in ("anime", "animazione", "animation", "cartoni", "cartoon"))
                   for part in parts):
                return True
        except Exception:
            pass

    return False

def normalize_text(s: str) -> str:
    if not s:
        return ""
    s = s.strip()
    # comprime righe vuote multiple in una sola
    s = re.sub(r'\n\s*\n+', '\n', s)
    return s

def make_nonexpanding(lbl: QLabel):
    # evita che il QLabel “si allunghi” verticalmente
    lbl.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)
    lbl.setMargin(0)
    lbl.setStyleSheet("margin:0; padding:0;")
    lbl.setWordWrap(True)

def normalize_text(s: str) -> str:
    """Rimuove spazi ai bordi e comprime i blocchi vuoti in una sola riga vuota."""
    if not s:
        return ""
    s = s.strip()
    # sostituisci sequenze di righe vuote con una sola riga vuota
    s = re.sub(r'\n\s*\n+', '\n', s)
    return s

def compact_label(text: str, bold: bool = False, align: Qt.AlignmentFlag | None = None) -> QLabel:
    """QLabel senza margini/padding, wordwrap attivo, font bold opzionale."""
    lbl = QLabel(normalize_text(text))
    if bold:
        f = lbl.font(); f.setBold(True); lbl.setFont(f)
        lbl.setTextFormat(Qt.PlainText)   # niente HTML => niente margini paragrafo
    lbl.setWordWrap(True)
    lbl.setMargin(0)
    if align is not None:
        lbl.setAlignment(align)
    # azzera anche via stylesheet (per skin "capoccione")
    lbl.setStyleSheet("margin:0; padding:0;")
    return lbl

APP_DIR = os.path.dirname(os.path.abspath(__file__))
def risorsa_locale(p): return os.path.join(APP_DIR, p)

POSTER_FILMS_FOLDER  = risorsa_locale("poster_films")
POSTER_SERIES_FOLDER = risorsa_locale("poster_series")
CATALOGO_FILM  = risorsa_locale("catalogo_film.json")
CATALOGO_SERIE = risorsa_locale("catalogo_serie.json")

FAVORITES_FILE = risorsa_locale("favoriti.json")

def _load_favorites() -> set[str]:
    try:
        with open(FAVORITES_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            if isinstance(data, list):
                return set(str(x) for x in data)
    except FileNotFoundError:
        pass
    except Exception as e:
        print(f"[WARN] Lettura favoriti.json: {e}")
    return set()

def _save_favorites(favs: set[str]) -> None:
    try:
        with open(FAVORITES_FILE, "w", encoding="utf-8") as f:
            json.dump(sorted(favs), f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"[WARN] Scrittura favoriti.json: {e}")


ICON_SIZE = QSize(120, 180)   # poster
GRID_SIZE = QSize(140, 240)   # card (larghezza fissa => testo va a capo entro 140px)

DETAILS_WIDTH = 350  # larghezza fissa colonna destra (scroll+contenuti)
POSTER_W = 80
POSTER_H = 120
CARD_W   = POSTER_W 

BG_COLOR = "#f5f5f5"   # colore di sfondo comune SX/DX

FRANCHISE_FILM_FILE   = risorsa_locale("franchise_film.json")
FRANCHISE_SERIES_FILE = risorsa_locale("franchise_series.json")


PLACEHOLDER_IMG = risorsa_locale("Images/placeholder_mini.png")

# --- Utils ---
def load_json(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f) or []
    except FileNotFoundError:
        return []
    except Exception as e:
        print(f"[WARN] Errore lettura {path}: {e}")
        return []

def apri_file(path):
    if not path:
        return
    if os.path.exists(path):
        try:
            os.startfile(path)  # Windows
        except Exception:
            webbrowser.open(path)
    else:
        QMessageBox.warning(None, "MasFlix", f"File non trovato:\n{path}")
        
def esegui_exe(nome_exe: str) -> bool:
    """Esegue un .exe nella stessa cartella dell'app; mostra errori con QMessageBox."""
    path = risorsa_locale(nome_exe)
    if not os.path.exists(path):
        QMessageBox.critical(None, "Errore",
                             f"Impossibile trovare:\n{nome_exe}\n\nPercorso cercato:\n{path}")
        return False
    try:
        creationflags = 0
        if os.name == "nt":
            CREATE_NO_WINDOW = 0x08000000
            DETACHED_PROCESS = 0x00000008
            creationflags = CREATE_NO_WINDOW | DETACHED_PROCESS
        subprocess.Popen([path], cwd=os.path.dirname(path), shell=False, creationflags=creationflags)
        return True
    except Exception as e:
        QMessageBox.critical(None, "Errore", f"Non riesco ad avviare {nome_exe}.\n\nDettagli: {e}")
        return False
        
def _run_masflix_player(*, file=None, catalog=None, series=None, season=None, episode=None, by_file=None, vlc_dir=None) -> bool:
    """
    Lancia ESCLUSIVAMENTE 'MF_Player.exe' nella stessa cartella dell'app.
    Ritorna True/False sull'avvio del processo.
    """
    player_path = risorsa_locale("MF_Player.exe")  # <<— unico nome consentito
    if not os.path.exists(player_path):
        QMessageBox.critical(
            None, "MasFlix",
            "Non trovo 'MF_Player.exe' nella cartella dell'app.\n"
            "Copia qui MF_Player.exe (stesso livello di MasFlix)."
        )
        return False

    # Argomenti passati al player (immutati)
    args = []
    if catalog: args += ["--catalog", catalog]
    if by_file: args += ["--by-file", by_file]
    if file:    args += ["--file", file]
    if series:  args += ["--series", series]
    if season is not None:  args += ["--season", str(season)]
    if episode is not None: args += ["--episode", str(episode)]
    if vlc_dir: args += ["--vlc-dir", vlc_dir]

    try:
        creationflags = 0
        if os.name == "nt":
            CREATE_NO_WINDOW = 0x08000000
            DETACHED_PROCESS = 0x00000008
            creationflags = CREATE_NO_WINDOW | DETACHED_PROCESS

        # Solo .exe: niente fallback a .pyw
        cmd = [player_path, *args]
        subprocess.Popen(cmd, cwd=os.path.dirname(player_path), shell=False, creationflags=creationflags)
        return True
    except Exception as e:
        QMessageBox.critical(None, "MasFlix", f"Non riesco ad avviare MF_Player.exe.\n\nDettagli: {e}")
        return False



def esegui_exe_con_argomenti(nome_exe: str, args_list=None) -> bool:
    """Esegue un .exe passando argomenti; ritorna True/False come esito."""
    path = risorsa_locale(nome_exe)
    if not os.path.exists(path):
        QMessageBox.critical(None, "Errore",
                             f"Impossibile trovare:\n{nome_exe}\n\nPercorso cercato:\n{path}")
        return False
    try:
        creationflags = 0
        if os.name == "nt":
            CREATE_NO_WINDOW = 0x08000000
            DETACHED_PROCESS = 0x00000008
            creationflags = CREATE_NO_WINDOW | DETACHED_PROCESS
        subprocess.Popen([path, *(args_list or [])],
                         cwd=os.path.dirname(path), shell=False, creationflags=creationflags)
        return True
    except Exception as e:
        QMessageBox.critical(None, "Errore", f"Non riesco ad avviare {nome_exe}.\n\nDettagli: {e}")
        return False

def qp_from_poster(folder, poster_name, size: QSize):
    # percorso poster richiesto
    p = os.path.join(folder, os.path.basename(poster_name or ""))

    # se non esiste o è nullo, fallback al placeholder
    if not os.path.exists(p) or not poster_name:
        p = risorsa_locale("Images/placeholder_mini.png")

    pm = QPixmap(p)
    if pm.isNull():
        # fallback estremo: placeholder
        p = risorsa_locale("Images/placeholder_mini.png")
        pm = QPixmap(p)

    return pm.scaled(size, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)

# --- Widget cliccabile per card (per episodi/stagioni) ---
class ClickableFrame(QFrame):
    def __init__(self, on_click, select_callback=None):
        super().__init__()
        self._on_click = on_click
        self._select_callback = select_callback
        self.setCursor(Qt.PointingHandCursor)

        # Stati interni
        self._hover = False
        self._selected = False
        
        self._title_lbl = None  # QLabel del titolo (per evidenziazione mirata)
        self._img_lbl = None    # QLabel dell'immagine (per piccolo zoom on-hover)
        self._img_base_pm = None
        self._img_base_size = None

        # Fondamentale: background disegnato da noi
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setMouseTracking(True)          # per ricevere enter/leave in modo affidabile

        # Nome per eventuali stili futuri (non necessari ora)
        self.setObjectName("seriesCard")
   
        # Riferimento opzionale alla QLabel del titolo (per highlight mirato)
        self._title_lbl = None
# API per la selezione
    def setSelected(self, val: bool):
        self._selected = bool(val)
        # Se usi anche la property per gli style esterni, lasciala pure:
        # self.setProperty("sel", self._selected)
        # self.style().unpolish(self); self.style().polish(self)

        self._apply_title_style()
        self.update()
        
    def bind_title_label(self, lbl):
        """Collega la QLabel del titolo e stabilizza la sua altezza per evitare micro-spostamenti."""
        self._title_lbl = lbl
        # Stato base: stesso padding che useremo anche in hover/selected
        self._title_lbl.setStyleSheet("padding:2px 4px; border-radius:4px; color:#222; background:transparent;")
        # Blocca l'altezza calcolata con quel padding (così non cambia quando evidenzi)
        self._title_lbl.setMinimumHeight(self._title_lbl.sizeHint().height())
        # Applica il primo stato coerente con hover/selected attuali
        self._apply_title_style()

    def bind_image_label(self, lbl: QLabel, base_size: QSize):
        """Collega la QLabel dell'immagine per applicare un lieve zoom in hover/selected."""
        self._img_lbl = lbl
        self._img_base_size = QSize(base_size)
        pm = lbl.pixmap()
        if pm is not None and not pm.isNull():
            # conserva una copia dell'immagine alla dimensione base
            self._img_base_pm = pm.copy()
        self._apply_image_scale()

    def _apply_title_style(self):
        if self._title_lbl is None:
            return
        if getattr(self, "_selected", False) or getattr(self, "_hover", False):
            # niente background: la card sotto fa già l'highlight (come in Film)
            self._title_lbl.setStyleSheet("padding:2px 4px; border-radius:4px; color:#000; background:transparent;")
        else:
            self._title_lbl.setStyleSheet("padding:2px 4px; border-radius:4px; color:#222; background:transparent;")

    def _apply_image_scale(self):
        # Effetto disabilitato per evitare spostamenti del layout
        return

    def enterEvent(self, e):
        self._hover = True
        self._apply_title_style()
        super().enterEvent(e)

    def leaveEvent(self, e):
        self._hover = False
        self._apply_title_style()
        super().leaveEvent(e)


    def mousePressEvent(self, ev):
        if callable(self._select_callback):
            self._select_callback(self)   # deseleziona le altre
        self.setSelected(True)
        if callable(self._on_click):
            self._on_click()
        super().mousePressEvent(ev)

    def paintEvent(self, e):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)

        # Colori riempimento
        if self._selected:
            fill = QColor("#d7ecff")   # selezione
            stroke = QColor("#b9defe") # bordo selezione
        elif self._hover:
            fill = QColor("#eaf6ff")   # hover
            stroke = QColor("#cfeeff") # bordo hover
        else:
            fill = QColor(0, 0, 0, 0)
            stroke = None

        r = self.rect().adjusted(1, 1, -1, -1)  # un filo dentro per l’anti-alias
        path = QPainterPath()
        path.addRoundedRect(r, 8, 8)

        if fill.alpha() > 0:
            painter.fillPath(path, fill)

        # Disegna SEMPRE il bordo se hover/selected (così si vede anche senza padding)
        if stroke is not None:
            pen = QPen(stroke, 2)
            painter.setPen(pen)
            painter.drawPath(path)

        super().paintEvent(e)

class ScrollDetails(QWidget):
    def __init__(self):
        super().__init__()
        self._root = QVBoxLayout(self)
        self._root.setContentsMargins(0,0,0,0)

        self._area = QScrollArea()
        self._area.setWidgetResizable(True)
        self._root.addWidget(self._area)

        self._wrap = QWidget()
        self._area.setWidget(self._wrap)
        self._wrap.setStyleSheet(f"background:{BG_COLOR}; QLabel {{ margin:0; padding:0; }}")
        self._area.viewport().setStyleSheet(f"background:{BG_COLOR};")  # assicura lo stesso colore anche nel viewport
        self._area.setFrameShape(QFrame.NoFrame)  # estetica: niente bordino
        
        self._area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)

        self.v = QVBoxLayout(self._wrap)
        self.v.setContentsMargins(12,12,12,12)
        self.v.setSpacing(6)

    def _clear_layout(self, layout):
        while layout.count():
            item = layout.takeAt(0)
            w = item.widget()
            lay = item.layout()
            if w is not None:
                w.setParent(None)
                w.deleteLater()
            elif lay is not None:
                self._clear_layout(lay)
                lay.setParent(None)

    def clear(self):
        self._clear_layout(self.v)

# --- Dettagli Film ---
class DettagliFilm(ScrollDetails):
    def __init__(self):
        super().__init__()
        self._file = None
        self._is_fav_fn = lambda _p: False
        self._toggle_fav_fn = lambda _p: None
        
    def bind_favorites(self, is_fav_fn, toggle_fn):
        """Collega funzioni esterne per sapere/segnare il preferito dato un file path."""
        self._is_fav_fn = is_fav_fn or (lambda _p: False)
        self._toggle_fav_fn = toggle_fn or (lambda _p: None)

    def mostra(self, it: dict):
        self.clear()
        self._file = it.get("file")
        titolo = it.get("titolo","Sconosciuto")
        anno   = it.get("anno")
        durata = it.get("durata") or it.get("runtime")
        generi = ", ".join(it.get("generi",[])) if it.get("generi") else ""
        descr  = it.get("descrizione","")
        url    = it.get("url")

        lblTit = QLabel(f"<b>{titolo}</b>")
        lblTit.setAlignment(Qt.AlignHCenter)
        lblTit.setWordWrap(True)
        lblTit.setStyleSheet("font-size: 20pt;")  # imposta esplicitamente la dimensione
        self.v.addWidget(lblTit)

        meta = []
        if anno:   meta.append(f"Anno: {anno}")
        if generi: meta.append(f"Genere: {generi}")
        if durata and str(durata).strip():
            try:
                dmins = int(str(durata).strip())
                meta.append(f"Durata: {dmins} min")
            except Exception:
                meta.append(f"Durata: {durata}")
        if meta:
            m = QLabel("  •  ".join(meta)); m.setWordWrap(True)
            self.v.addWidget(m)

        if descr:
            d = QLabel(descr); d.setWordWrap(True)
            self.v.addWidget(d)

        hb = QHBoxLayout()
        # --- Stellina Preferiti (sempre visibile, anche se manca TMDb) ---
        from PySide6.QtWidgets import QToolButton
        starBtn = QToolButton()
        starBtn.setCheckable(True)
        starBtn.setAutoRaise(False)               # aspetto "pulsante"
        starBtn.setFixedSize(25, 25)
        starBtn.setIconSize(QSize(18, 18))
        # Usiamo Unicode: ★/☆ + colore giallo
        def _paint_star(checked: bool):
            starBtn.setText("★" if checked else "☆")
            starBtn.setStyleSheet("""
                QToolButton {
                    font-size: 18px; font-weight: bold;
                    color: #f4c20d;              /* giallo */
                    background-color: rgba(0,0,0,0.06);
                    border: 1px solid rgba(0,0,0,0.22);
                    border-radius: 8px;
                }
                QToolButton:hover  { background-color: rgba(0,0,0,0.10); }
                QToolButton:pressed{ background-color: rgba(0,0,0,0.16); }
            """)
            starBtn.setToolTip("Rimuovi dai preferiti" if checked else "Aggiungi ai preferiti")

        # Stato iniziale in base al file associato al film
        is_checked = False
        if self._file and callable(self._is_fav_fn):
            try:
                is_checked = bool(self._is_fav_fn(self._file))
            except Exception:
                is_checked = False
        starBtn.setChecked(is_checked)
        _paint_star(is_checked)

        def _on_toggle_star():
            try:
                if self._file:
                    self._toggle_fav_fn(self._file)          # aggiorna persistenza e UI esterna
                    starBtn.setChecked(self._is_fav_fn(self._file))
                    _paint_star(starBtn.isChecked())
            except Exception as e:
                QMessageBox.warning(None, "MasFlix", f"Errore preferiti:\n{e}")

        starBtn.clicked.connect(_on_toggle_star)

        hb.addWidget(starBtn)   # << a destra di TMDb

        hb.addStretch(1)  # << centra tutto il gruppo
        if self._file:
            btnPlay = QPushButton("▶️ Play")
            btnPlay.clicked.connect(lambda: apri_file(self._file))
            _style_command_button(btnPlay)
            hb.addWidget(btnPlay)
            btnPlayMF = QPushButton("▶ MasFliX Player")
            btnPlayMF.setToolTip("Apri il film nel MasFlix Player (VLC)")
            btnPlayMF.clicked.connect(lambda checked=False, f=self._file: _run_masflix_player(file=f))
            _style_command_button(btnPlayMF)
            hb.addWidget(btnPlayMF)    
        
        if url:
            btnTMDb = QPushButton("🌐 TMDb")
            btnTMDb.clicked.connect(lambda: webbrowser.open(url))
            _style_command_button(btnTMDb)
            hb.addWidget(btnTMDb)
        hb.addStretch(1)  # <<
        self.v.addLayout(hb)
       


        poster = it.get("poster") or it.get("poster_path")
        pm = qp_from_poster(POSTER_FILMS_FOLDER, poster, QSize(320, 480))
        if not pm.isNull():
            img = QLabel(alignment=Qt.AlignHCenter)
            img.setPixmap(pm)
            self.v.addWidget(img)

# --- Dettagli Serie (Serie → Stagioni → Episodi → Dettaglio episodio) ---
class DettagliSerie(ScrollDetails):
    def __init__(self):
        super().__init__()
        self.serie = None
        self.stagione = None

    def mostra_serie(self, serie: dict):
        self.clear()
        self.serie = serie
        self.stagione = None

        titolo = serie.get("titolo","Sconosciuto")
        descr  = serie.get("descrizione","")
        anno   = serie.get("anno")
        generi = ", ".join(serie.get("generi",[])) if serie.get("generi") else ""
        url    = serie.get("url")

        # --- Titolo serie: grande, in grassetto, centrato ---
        t = QLabel(titolo)
        f = t.font()
        f.setBold(True)
        f.setPointSize(int(f.pointSize() * 2))   # ~doppio della dimensione corrente
        t.setFont(f)
        t.setWordWrap(True)
        t.setAlignment(Qt.AlignHCenter)
        self.v.addWidget(t)

        meta = []
        if anno:   meta.append(f"Anno: {anno}")
        if generi: meta.append(f"Genere: {generi}")
        # durata serie: opzionale, non sempre disponibile a livello serie
        durata = serie.get("durata") or serie.get("runtime")
        if durata and str(durata).strip():
            try:
                meta.append(f"Durata: {int(str(durata).strip())} min")
            except Exception:
                meta.append(f"Durata: {durata}")
        if meta:
            m = QLabel("  •  ".join(meta)); m.setWordWrap(True)
            self.v.addWidget(m)

        if descr:
            d = QLabel(descr); d.setWordWrap(True)
            self.v.addWidget(d)

        hb = QHBoxLayout()
        # TMDb a sinistra
        if url:
            btnTMDb = QPushButton("🌐 TMDb")
            btnTMDb.setToolTip("Apri la pagina TMDb della serie")
            btnTMDb.clicked.connect(lambda: webbrowser.open(url))
            _style_command_button(btnTMDb)
            hb.addWidget(btnTMDb)

        # pulsante centrale "Guarda"
        hb.addStretch(1)
        btnWatch = QPushButton("▶️ Guarda")
        btnWatch.setToolTip("Vai alla lista delle stagioni")
        btnWatch.clicked.connect(lambda: self.mostra_serie_compatta())
        _style_command_button(btnWatch)
        hb.addWidget(btnWatch)
        hb.addStretch(1)

        # "Cerca episodio" a destra
        btnFind = QPushButton("🔎 Cerca episodio")
        btnFind.setToolTip("Cerca negli episodi della serie per nome file (parole chiave)")
        btnFind.clicked.connect(self._dlg_cerca_episodi)
        _style_command_button(btnFind)
        hb.addWidget(btnFind)

        self.v.addLayout(hb)

        # Poster grande sotto i pulsanti (entro la larghezza della colonna)
        poster_nome = serie.get("poster") or serie.get("poster_path")
        if poster_nome:
            max_w = DETAILS_WIDTH - 24
            max_h = int(max_w * 1.5)
            pm_big = qp_from_poster(POSTER_SERIES_FOLDER, poster_nome, QSize(max_w, max_h))
            if not pm_big.isNull():
                img_big = QLabel(alignment=Qt.AlignHCenter)
                img_big.setPixmap(pm_big)
                self.v.addWidget(img_big)

            
     
        # Spazio extra in fondo (non in mezzo)
        self.v.addStretch(1)

    def _card_stagione(self, st: dict) -> QWidget:
        wrap = ClickableFrame(on_click=lambda: self.mostra_episodi(st))
        wrap.setFixedWidth(CARD_W)  # <<< card larga come il poster
        wrap.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Maximum)

        lay = QVBoxLayout(wrap)
        lay.setContentsMargins(0, 0, 0, 0)  # padding: fa “emergere” il background dipinto
        lay.setSpacing(6)

        poster_nome = st.get("poster_url") or (self.serie.get("poster_path") if self.serie else "")
        pm = qp_from_poster(POSTER_SERIES_FOLDER, poster_nome, QSize(POSTER_W, POSTER_H))
        img = QLabel(alignment=Qt.AlignHCenter)
        img = QLabel(alignment=Qt.AlignHCenter)
        img.setFixedSize(POSTER_W, POSTER_H)     # << aggiungi
        img.setAlignment(Qt.AlignHCenter | Qt.AlignBottom)
        # img.setScaledContents(False)           # opzionale; di default è False
        if not pm.isNull():
            img.setPixmap(pm)

        if not pm.isNull():
            img.setPixmap(pm)
        lay.addWidget(img)

        lbl = QLabel(f"<b>Stagione {st.get('numero')}</b>")
        lbl.setAlignment(Qt.AlignHCenter)
        lbl.setWordWrap(True)
        lbl.setFixedWidth(CARD_W)  # <<< forza il wrapping al width poster
        lay.addWidget(lbl)
        wrap.bind_title_label(lbl)
        # abilita zoom hover sull'immagine
        try:
            wrap.bind_image_label(img, QSize(POSTER_W, POSTER_H))
        except Exception:
            pass
        return wrap

    def mostra_serie_compatta(self):
        """Vista senza descrizione: solo titolo, pulsante back sopra e sotto, e griglia stagioni."""
        if not self.serie:
            return
        self.clear()
        self.stagione = None

        # Back in alto
        btnBackTop = QPushButton("← Torna indietro")
        btnBackTop.clicked.connect(lambda: self.mostra_serie(self.serie))
        _style_back_button(btnBackTop)
        self.v.addWidget(btnBackTop, 0, Qt.AlignLeft)

        # Titolo
        titolo = self.serie.get("titolo","Sconosciuto")
        t = QLabel(titolo)
        f = t.font(); f.setBold(True); f.setPointSize(int(f.pointSize() * 2))
        t.setFont(f); t.setWordWrap(True); t.setAlignment(Qt.AlignHCenter)
        self.v.addWidget(t)

        # Etichetta "Stagioni"
        lbl_stag = QLabel("<b>Stagioni</b>")
        lbl_stag.setAlignment(Qt.AlignHCenter)
        self.v.addWidget(lbl_stag)

        # Griglia stagioni
        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(3)
        grid.setVerticalSpacing(6)
        stagioni = self.serie.get("stagioni", [])
        col = row = 0
        for st in stagioni:
            card = self._card_stagione(st)
            grid.addWidget(card, row, col, alignment=Qt.AlignTop)
            col += 1
            if col >= 2:
                col = 0
                row += 1
        w = QWidget(); w.setLayout(grid)
        w.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)
        self.v.addWidget(w)

        # Back in fondo
        btnBackBottom = QPushButton("← Torna indietro")
        btnBackBottom.clicked.connect(lambda: self.mostra_serie(self.serie))
        _style_back_button(btnBackBottom)
        self.v.addWidget(btnBackBottom, 0, Qt.AlignLeft)

        self.v.addStretch(1)

    def mostra_episodi(self, stagione: dict):
        self.clear()
        self.stagione = stagione

        btnBack = QPushButton("← Torna alle stagioni")
        btnBack.clicked.connect(lambda: self.mostra_serie_compatta())
        _style_back_button(btnBack)  
        self.v.addWidget(btnBack, 0, Qt.AlignLeft)

        titolo = self.serie.get("titolo","Sconosciuto") if self.serie else "Serie"
        hdr = QLabel(f"<b>{titolo} — Stagione {stagione.get('numero')}</b>")
        hdr.setAlignment(Qt.AlignHCenter)  # centrato
        hdr.setStyleSheet("margin-bottom: 12px;")  # spazio sotto la scritta
        self.v.addWidget(hdr)


        # ----- GRIGLIA EPISODI (non espandente) -----
        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)       # << niente margini attorno alla griglia
        grid.setHorizontalSpacing(3)
        grid.setVerticalSpacing(6)

        col = row = 0
        poster_nome = stagione.get("poster_url") or (self.serie.get("poster_path") if self.serie else "")

        episodi = stagione.get("episodi", [])
        col = row = 0
        for idx, ep in enumerate(episodi):
            card = self._card_episodio(ep, poster_nome, idx)
            grid.addWidget(card, row, col, alignment=Qt.AlignTop)
            col += 1
            if col >= 2:   # << 2 per riga
                col = 0
                row += 1

        w = QWidget()
        w.setLayout(grid)
        w.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)  # << NON espandere in verticale
        self.v.addWidget(w)

        # Back anche in fondo
        btnBackBottom = QPushButton("← Torna alle stagioni")
        btnBackBottom.clicked.connect(lambda: self.mostra_serie_compatta())
        _style_back_button(btnBackBottom) 
        self.v.addWidget(btnBackBottom, 0, Qt.AlignLeft)

        # Parcheggia lo spazio extra IN FONDO
        self.v.addStretch(1)

    def _card_episodio(self, ep: dict, poster_nome: str, idx: int) -> QWidget:
        # Card cliccabile -> apre direttamente dettagli episodio
        wrap = ClickableFrame(on_click=lambda: self.mostra_dettagli_episodio(ep))
        wrap.setFixedWidth(CARD_W)                  # card larga come il poster
        wrap.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Maximum)

        lay = QVBoxLayout(wrap)
        # padding come le stagioni -> lascia spazio perché hover/selected si veda
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)

        # 1) NUMERO EPISODIO (in alto)
        n = ep.get("numero")
        lblNum = QLabel(f"Episodio {n}")
        lblNum.setAlignment(Qt.AlignHCenter)
        lblNum.setWordWrap(True)
        lblNum.setFixedWidth(CARD_W)
        lay.addWidget(lblNum)

        # 2) LOCANDINA (in mezzo)
        # Preferisci poster episodio (se presente), altrimenti poster di stagione/serie
        epi_poster = ep.get("poster") or ep.get("poster_path")
        chosen_poster = epi_poster if epi_poster else poster_nome
        pm = qp_from_poster(POSTER_SERIES_FOLDER, chosen_poster, QSize(POSTER_W, POSTER_H))
        img = QLabel(alignment=Qt.AlignHCenter)
        img.setFixedSize(POSTER_W, POSTER_H) 
        img.setAlignment(Qt.AlignHCenter | Qt.AlignBottom)
        if not pm.isNull():
            img.setPixmap(pm)
        lay.addWidget(img)

        # 3) TITOLO (in basso)
        titolo_ep = ep.get("titolo", "Episodio")
        lblTit = QLabel(f"<b>{titolo_ep}</b>")
        lblTit.setAlignment(Qt.AlignHCenter)
        lblTit.setWordWrap(True)
        lblTit.setFixedWidth(CARD_W)
        lay.addWidget(lblTit)

        # IMPORTANTE: rendi trasparenti ai mouse events i figli,
        # così il ClickableFrame riceve enter/leave e dipinge hover/selected.
        lblNum.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        img.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        lblTit.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        wrap.bind_title_label(lblTit)
        # abilita zoom hover sull'immagine
        try:
            wrap.bind_image_label(img, QSize(POSTER_W, POSTER_H))
        except Exception:
            pass

        return wrap

    def _find_episode_position(self):
        """Ritorna (idx_stagione, idx_ep) dell'episodio corrente dentro self.serie."""
        if not self.serie or not self.stagione or not self._current_ep:
            return (-1, -1)
        stagioni = self.serie.get("stagioni", [])
        try:
            s_idx = stagioni.index(self.stagione)
        except ValueError:
            return (-1, -1)
        eps = self.stagione.get("episodi", [])
        try:
            e_idx = eps.index(self._current_ep)
        except ValueError:
            return (s_idx, -1)
        return (s_idx, e_idx)

    def _go_prev_episode(self):
        s_idx, e_idx = self._find_episode_position()
        if s_idx < 0:
            return
        stagioni = self.serie.get("stagioni", [])
        eps = self.stagione.get("episodi", [])
        # Prec in stessa stagione
        if e_idx > 0:
            self.mostra_dettagli_episodio(eps[e_idx - 1])
            return
        # Vai alla stagione precedente, ultimo episodio
        if s_idx > 0:
            prev_st = stagioni[s_idx - 1]
            prev_eps = prev_st.get("episodi", [])
            if prev_eps:
                self.stagione = prev_st
                self.mostra_dettagli_episodio(prev_eps[-1])

    def _go_next_episode(self):
        s_idx, e_idx = self._find_episode_position()
        if s_idx < 0:
            return
        stagioni = self.serie.get("stagioni", [])
        eps = self.stagione.get("episodi", [])
        # Succ nella stessa stagione
        if 0 <= e_idx < len(eps) - 1:
            self.mostra_dettagli_episodio(eps[e_idx + 1])
            return
        # Vai alla stagione successiva, primo episodio
        if s_idx < len(stagioni) - 1:
            next_st = stagioni[s_idx + 1]
            next_eps = next_st.get("episodi", [])
            if next_eps:
                self.stagione = next_st
                self.mostra_dettagli_episodio(next_eps[0])

    def mostra_dettagli_episodio(self, ep: dict):
        self.clear()
        self._current_ep = ep  # per prev/next
        # compattiamo un po’ tutto questo pannello
        self.v.setSpacing(4)

        # back (in alto)
        btnBackTop = QPushButton("← Torna agli episodi")
        btnBackTop.clicked.connect(lambda: self.mostra_episodi(self.stagione))
        _style_back_button(btnBackTop)
        self.v.addWidget(btnBackTop, 0, Qt.AlignLeft)

        # Titolo SERIE subito sotto il pulsante back
        if self.serie:
            serie_title = str(self.serie.get("titolo", "Serie")).strip() or "Serie"
            serieLbl = QLabel(serie_title)
            f = serieLbl.font()
            base_pt = f.pointSize() if f.pointSize() > 0 else 10
            # leggermente più piccolo rispetto a prima
            f.setPointSize(max(16, int(base_pt * 1.6)))
            f.setBold(True)
            serieLbl.setFont(f)
            serieLbl.setAlignment(Qt.AlignHCenter)
            serieLbl.setWordWrap(True)
            serieLbl.setStyleSheet("margin:0; padding:0;")
            make_nonexpanding(serieLbl)
            self.v.addWidget(serieLbl)

        s_num = self.stagione.get("numero") if self.stagione else "?"
        e_num = ep.get("numero")

        # Header centrato + titolo molto più grande
        headerWrap = QWidget()
        headerLay = QVBoxLayout(headerWrap)
        headerLay.setContentsMargins(0, 0, 0, 0)
        headerLay.setSpacing(2)

        header = QLabel(f"Stagione {s_num} • Episodio {e_num}")
        hf = header.font(); hf.setBold(True)
        header.setFont(hf)
        header.setAlignment(Qt.AlignHCenter)
        header.setWordWrap(True)
        header.setStyleSheet("margin:0; padding:0;")
        make_nonexpanding(header)

        titolo = QLabel(ep.get('titolo','Episodio'))
        tf = titolo.font()
        base_pt = tf.pointSize() if tf.pointSize() > 0 else 10
        tf.setPointSize(max(18, base_pt * 2))
        tf.setBold(True)
        titolo.setFont(tf)
        titolo.setAlignment(Qt.AlignHCenter)
        titolo.setWordWrap(True)
        titolo.setStyleSheet("margin:0; padding:0;")
        make_nonexpanding(titolo)

        # eventuale durata episodio se presente (in minuti o stringa)
        durata = ep.get("durata") or ep.get("runtime")
        durata_lbl = None
        if durata and str(durata).strip() and str(durata).strip() != "N/D":
            try:
                dmins = int(str(durata).strip())
                durata_txt = f"Durata: {dmins} min"
            except Exception:
                durata_txt = f"Durata: {durata}"
            durata_lbl = QLabel(durata_txt)
            durata_lbl.setAlignment(Qt.AlignHCenter)
            durata_lbl.setWordWrap(True)
            make_nonexpanding(durata_lbl)

        headerLay.addWidget(header)
        headerLay.addWidget(titolo)
        if durata_lbl:
            headerLay.addWidget(durata_lbl)
        self.v.addWidget(headerWrap)
        
        # ---------- Inizio patch: mostra poster episodio se presente ----------
 
        # Priorità:
        # 1) poster episodio personalizzato (ep['poster'] o ep['poster_path'])
        # 2) poster stagione (stagione.get('poster_url'))
        # 3) poster serie (self.serie.get('poster_path') o self.serie.get('poster'))
        poster_nome = ep.get("poster") or ep.get("poster_path") or \
                     (self.stagione.get("poster_url") if self.stagione else "") or \
                     (self.serie.get("poster_path") if self.serie else "") or \
                     (self.serie.get("poster") if self.serie else "")

        if poster_nome:
            # Calcolo dimensioni target (rapporto più compatto)
            poster_candidate = os.path.basename(str(poster_nome))
            max_w = DETAILS_WIDTH - 24
            max_h = int(max_w * 0.6)

            # Carica pixmap originale senza crop, con fallback placeholder
            path_try = os.path.join(POSTER_SERIES_FOLDER, poster_candidate)
            if not os.path.exists(path_try) or not poster_candidate:
                path_try = PLACEHOLDER_IMG
            pm_src = QPixmap(path_try)
            if pm_src.isNull():
                pm_src = QPixmap(PLACEHOLDER_IMG)

            # Scala mantenendo le proporzioni, SENZA tagli (niente ByExpanding)
            pm_scaled = pm_src.scaled(QSize(max_w, max_h), Qt.KeepAspectRatio, Qt.SmoothTransformation)

            if not pm_scaled.isNull():
                img_big = QLabel(alignment=Qt.AlignHCenter)
                img_big.setAlignment(Qt.AlignHCenter | Qt.AlignVCenter)
                img_big.setPixmap(pm_scaled)
                # Dimensiona la QLabel alla dimensione effettiva dell'immagine per evitare "finestra"
                img_big.setFixedSize(pm_scaled.size())
                self.v.addWidget(img_big, 0, Qt.AlignHCenter)
        # ---------- Fine patch ----------


        
        # Descrizione (facoltativa)
        desc_text = normalize_text(ep.get("descrizione",""))
        if desc_text:
            desc = QTextEdit()
            desc.setReadOnly(True)
            desc.setAcceptRichText(False)
            desc.setFrameShape(QFrame.NoFrame)
            desc.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            desc.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            desc.setWordWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)
            desc.setStyleSheet("margin-top:2px; padding:0;")
            desc.setFocusPolicy(Qt.NoFocus)
            desc.setText(desc_text)

            avail_w = self._area.viewport().width() - 24
            if avail_w < 50:
                avail_w = DETAILS_WIDTH - 24
            desc.document().setDocumentMargin(2)
            desc.document().setTextWidth(avail_w)
            needed_h = int(desc.document().size().height()) + 2
            desc.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
            desc.setFixedHeight(needed_h)

            self.v.addWidget(desc)

        # --- Riga comandi: Prev | Play | Next  (Play al centro) ---
        hb = QHBoxLayout()
        hb.setContentsMargins(0, 2 if desc_text else 0, 0, 0)
        hb.setSpacing(6)

        btnPrev = QPushButton("⏮️ Precedente")
        btnPrev.setToolTip("Episodio precedente")
        btnPrev.clicked.connect(self._go_prev_episode)
        _style_command_button(btnPrev)

        btnNext = QPushButton("Successivo ⏭️")
        btnNext.setToolTip("Episodio successivo")
        btnNext.clicked.connect(self._go_next_episode)

        # visibilità dinamica Prev/Next
        s_idx, e_idx = self._find_episode_position()
        stagioni = self.serie.get("stagioni", [])
        eps = self.stagione.get("episodi", [])
        has_prev = False
        if s_idx >= 0:
            if e_idx > 0:
                has_prev = True
            elif s_idx > 0:
                prev_st = stagioni[s_idx - 1]
                has_prev = len(prev_st.get("episodi", [])) > 0

        has_next = False
        if s_idx >= 0:
            if 0 <= e_idx < len(eps) - 1:
                has_next = True
            elif s_idx < len(stagioni) - 1:
                next_st = stagioni[s_idx + 1]
                has_next = len(next_st.get("episodi", [])) > 0

        _style_command_button(btnNext)

        hb.addStretch(1)
        if has_prev:
            hb.addWidget(btnPrev)

        if ep.get("file"):
            btnPlay = QPushButton("▶️ Play")
            btnPlay.clicked.connect(lambda: apri_file(ep["file"]))
            _style_command_button(btnPlay)
            hb.addWidget(btnPlay)

        if has_next:
            hb.addWidget(btnNext)
        hb.addStretch(1)

        self.v.addLayout(hb)

        # === Riga sotto: "Play con MasFLix Player" (centrata) ===
        if ep.get("file"):
            hb2 = QHBoxLayout()
            hb2.setContentsMargins(0, 4, 0, 0)  # un filo di spazio sotto la riga principale
            hb2.addStretch(1)

            btnPlayMF = QPushButton("▶ Play con MasFLix Player")
            btnPlayMF.setToolTip("Apri l'episodio nel MasFlix Player (VLC)")
            # IMPORTANTISSIMO: 'checked' cattura il bool del segnale clicked(bool),
            # così 'ep_' resta il dict episodio e non viene sovrascritto
            btnPlayMF.clicked.connect(lambda checked=False, ep_=ep: _run_masflix_player(
                catalog=CATALOGO_SERIE,
                by_file=ep_.get("file")
            ))
            _style_command_button(btnPlayMF)
            hb2.addWidget(btnPlayMF)

            hb2.addStretch(1)
            self.v.addLayout(hb2)
        # =======================================================

        # spazio extra in fondo
        self.v.addStretch(1)
        
    def _dlg_cerca_episodi(self):
        """Chiede parole chiave e mostra tutti gli episodi la cui basename del file le contiene."""
        if not self.serie:
            return

        # Chiedi parole chiave
        text, ok = QInputDialog.getText(None, "Cerca episodi",
                                        "Parole chiave (match su NOME FILE):")
        if not ok or not str(text).strip():
            return
        q = str(text).strip().lower()

        # Trova match su basename del file
        hits = []  # lista di tuple (stagione_dict, episodio_dict, display_text)
        for st in self.serie.get("stagioni", []):
            s_num = st.get("numero")
            for ep in st.get("episodi", []):
                fpath = ep.get("file") or ""
                if not fpath:
                    continue
                base = os.path.basename(fpath).lower()
                if q in base:
                    e_num = ep.get("numero")
                    display = f"S{s_num:02d}E{(e_num or 0):02d} — {os.path.basename(fpath)}"
                    hits.append((st, ep, display))

        if not hits:
            QMessageBox.information(None, "Cerca episodi",
                                    "Nessun episodio trovato con quelle parole chiave.")
            return

        # Dialog con lista risultati e doppio click per aprire il dettaglio episodio
        dlg = QDialog(self._area)  # parent = area di scroll (così resta sopra il pannello)
        dlg.setWindowTitle(f"Risultati ricerca ({len(hits)})")
        dlg.setModal(True)
        v = QVBoxLayout(dlg)
        v.setContentsMargins(10, 10, 10, 10)
        v.setSpacing(8)

        lw = QListWidget()
        for _, _, display in hits:
            QListWidgetItem(display, lw)
        lw.setSelectionMode(QAbstractItemView.SingleSelection)
        v.addWidget(lw)

        row = QHBoxLayout()
        btnApri = QPushButton("Apri")
        btnChiudi = QPushButton("Chiudi")
        row.addStretch(1); row.addWidget(btnApri); row.addWidget(btnChiudi)
        v.addLayout(row)

        def _open_selected():
            idx = lw.currentRow()
            if idx < 0:
                return
            st, ep, _ = hits[idx]
            # imposta il contesto stagione e apri il dettaglio episodio
            self.stagione = st
            self.mostra_dettagli_episodio(ep)
            dlg.accept()

        btnApri.clicked.connect(_open_selected)
        btnChiudi.clicked.connect(dlg.reject)
        lw.itemDoubleClicked.connect(lambda _=None: _open_selected())

        # centra sopra il pannello destro
        dlg.adjustSize()
        dlg.exec()

    def _search_in_series_by_filename(self, query: str):
        """Ritorna lista di tuple (stagione_dict, episodio_dict) che matchano query su basename."""
        q = (query or "").strip().lower()
        res = []
        if not q or not self.serie:
            return res
        for st in self.serie.get("stagioni", []):
            for ep in st.get("episodi", []):
                fpath = ep.get("file") or ""
                if fpath and q in os.path.basename(fpath).lower():
                    res.append((st, ep))
        return res



    # --- Main Window ---
class MasFlixQt(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("MasFlix v4.0")
        ico = risorsa_locale("MasFlix.ico")
        if os.path.exists(ico):
            self.setWindowIcon(QIcon(ico))
        # Evidenza hover/selected SOLO per le card Serie (colonna sinistra)
        self.setStyleSheet("""
        QFrame#seriesCard {
            border-radius: 8px;
        }
        QFrame#seriesCard[hover="true"] {
            background: #eaf6ff;     /* hover: azzurrino */
        }
        QFrame#seriesCard[selected="true"] {
            background: #d7ecff;     /* selezione: azzurrino più marcato */
        }
        """)

        # Toolbar filtri
        tb = QToolBar("Filtri"); self.addToolBar(tb)

        # immagine mini logo
        img_path = risorsa_locale("Images/logo_mini.png")
        if os.path.exists(img_path):
            lblLogo = QLabel()
            # Cambia qui l’altezza (es. 24 invece di 20)
            lblLogo.setPixmap(QPixmap(img_path).scaledToHeight(34, Qt.SmoothTransformation))
            tb.addWidget(lblLogo)

            # Aggiungi un piccolo spazio dopo l’immagine (es. 8px)
            spacer = QWidget()
            spacer.setFixedWidth(8)
            tb.addWidget(spacer)

        tb.addWidget(QLabel("Catalogo: "))
        self.cmbCat = QComboBox(); self.cmbCat.addItems(["Film", "Serie"])

        tb.addWidget(self.cmbCat)
        

        # --- Pulsante Aggiorna (accanto a "Catalogo") ---
        sp = QWidget(); sp.setFixedWidth(6)         # piccolo distanziatore
        tb.addWidget(sp)

        btnRefresh = QToolButton()
        btnRefresh.setToolTip("Ricarica cataloghi (Film/Serie) senza riavviare")
        btnRefresh.setAutoRaise(True)               # look da toolbar
        btnRefresh.setFixedSize(28, 28)             # quadratino
        btnRefresh.setIconSize(QSize(18, 18))

        ico = self.style().standardIcon(QStyle.SP_BrowserReload)
        if not ico.isNull():
            btnRefresh.setIcon(ico)
        else:
            btnRefresh.setText("⟳")                 # fallback se manca l'icona

        btnRefresh.clicked.connect(self._reload_data)
        tb.addWidget(btnRefresh)


        tb.addSeparator()
        tb.addWidget(QLabel("Cerca: "))

        self.txtSearch = QLineEdit()
        self.txtSearch.setPlaceholderText("titolo, attori, generi...")
        self.txtSearch.setClearButtonEnabled(True)

        # Limita la larghezza
        self.txtSearch.setFixedWidth(150)  # << cambia 300 con la misura che preferisci

        tb.addWidget(self.txtSearch)

        tb.addSeparator()
        tb.addWidget(QLabel("Anno: "))

        self.txtAnno = QLineEdit()
        self.txtAnno.setPlaceholderText("es. 1999")
        self.txtAnno.setMaxLength(4)
        self.txtAnno.setFixedWidth(70)
        self.txtAnno.setClearButtonEnabled(True)
        # Consenti solo 0–4 cifre (vuoto = “Tutti”)
        self.txtAnno.setValidator(QRegularExpressionValidator(QRegularExpression(r"^\d{0,4}$")))
        tb.addWidget(self.txtAnno)


        tb.addSeparator()
        tb.addWidget(QLabel("Genere: "))
        self.cmbGenere = QComboBox()
        self.cmbGenere.addItem("Tutti")
        tb.addSeparator()
       
        tb.addWidget(self.cmbGenere)
              
        # Spacer elastico a destra
        rightStretch = QWidget()
        rightStretch.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        tb.addWidget(rightStretch)

        # Pulsante Strumenti -> apre finestrella
        btnStrumenti = QPushButton("⚙️ Strumenti")
        # Stellina filtro "Solo preferiti" (Film)
        favOnly = QToolButton()
        favOnly.setCheckable(True)
        favOnly.setAutoRaise(True)
        favOnly.setFixedSize(35, 28)
        favOnly.setIconSize(QSize(18, 18))
        favOnly.setText("★")
        favOnly.setToolTip("Mostra solo i Film preferiti")
        favOnly.setAutoRaise(True)  # aspetto piatto nativo su toolbar
        favOnly.setStyleSheet("""
            QToolButton {
                background: transparent;         /* nessun riempimento */
                border: none;                    /* nessun bordo */
                padding: 2px 6px;                /* tocco di spazio attorno alla stella */
                font-size: 18px;
                font-weight: bold;
                color: #f4c20d;                  /* giallo stella */
                margin-left: 6px;                /* distanzia dal combo Genere */
            }
            QToolButton:hover {
                background-color: rgba(0,0,0,0.08);
                border-radius: 8px;
            }
            QToolButton:checked {
                background-color: rgba(244,194,13,0.22);  /* giallo molto tenue da attivo */
                border-radius: 8px;
            }
            QToolButton:checked:hover {
                background-color: rgba(244,194,13,0.28);
            }
            QToolButton:pressed {
                background-color: rgba(0,0,0,0.14);
                border-radius: 8px;
            }
            QToolButton:focus { outline: none; }
        """)
        favOnly.setChecked(getattr(self, "_filter_favorites", False))


        favOnly.toggled.connect(self._set_fav_filter)
        tb.addWidget(favOnly)

        btnStrumenti.clicked.connect(self._open_tools_dialog)
        tb.addWidget(btnStrumenti)

        # segnali filtri
        self.txtAnno.textChanged.connect(lambda _=None: self._search_timer.start())  # debounce come la ricerca
        self.txtAnno.returnPressed.connect(self._refilter)
        self.cmbGenere.activated.connect(lambda _=None: self._refilter())


        # Splitter: sinistra (lista), destra (dettagli)
        splitter = QSplitter()
        self.setCentralWidget(splitter)
        
        # --- colonna sinistra ---
        leftWrap = QWidget()
        leftLay = QVBoxLayout(leftWrap)
        leftLay.setContentsMargins(0, 0, 0, 0)
        leftLay.setSpacing(0)

        # spazio extra sotto la toolbar
        leftLay.addSpacing(10)   # margine visivo tra toolbar e locandine
        # Colore di sfondo identico alla colonna destra
        leftWrap.setStyleSheet(f"background:{BG_COLOR};")

        self.list = QListWidget()
        self._config_list_widget(self.list)
          
        self.list.setTextElideMode(Qt.ElideNone)   # <<< evita i "..."
        self.list.setWrapping(True)
        self.list.setWordWrap(True)
        self.list.setTextElideMode(Qt.ElideNone)
      
        # Sfondo e scrollbar coerenti con la colonna destra
        self.list.setFrameShape(QFrame.NoFrame)
        self.list.setStyleSheet(f"""
        /* Sfondo lista */
        QListWidget {{
            background: {BG_COLOR};
            border: 0;
        }}

        /* Celle: trasparenti di base */
        QListWidget::item {{
            background: transparent;
            border-radius: 6px;    /* leggero smusso per hover/selected più gradevole */
            padding: 1px;          /* un filo di respiro */
        }}

        /* Hover (passaggio mouse): azzurrino molto chiaro */
        QListWidget::item:hover {{
            background: #eaf6ff;   /* azzurrino chiarissimo */
        }}

        /* Selezione attiva (finestra attiva) */
        QListWidget::item:selected:active {{
            background: #d7ecff;   /* azzurrino chiaro per la selezione */
            color: black;           /* testo leggibile */
        }}

        /* Selezione quando la finestra non è attiva */
        QListWidget::item:selected:!active {{
            background: #e2f1ff;
            color: black;
        }}

        /* Scrollbar coerente */
        QScrollBar:vertical {{
            background: {BG_COLOR};
            width: 10px;
            margin: 0;
        }}
        QScrollBar::handle:vertical {{
            background: #bcbcbc;
            min-height: 24px;
            border-radius: 4px;
        }}
        QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
            height: 0;
        }}
        QScrollBar::sub-page:vertical, QScrollBar::add-page:vertical {{
            background: transparent;
        }}
        """)
       
        leftLay.addWidget(self.list)   # << AGGIUNGI la lista nel layout sinistro
        
        # --- Vista alternativa per le SERIE: header "Serie TV/Anime" + griglie ---
        self.seriesArea = QScrollArea()
        self.seriesArea.setWidgetResizable(True)

        self.seriesRoot = QWidget()
        self.seriesArea.setWidget(self.seriesRoot)
        
        # Stile identico alla QListWidget (coerenza hover/scrollbar)
        self.seriesArea.setStyleSheet(f"""
         QScrollArea {{ background:{BG_COLOR}; border:0; }}
         QScrollBar:vertical {{
           background: {BG_COLOR};
           width: 10px; margin: 0;
         }}
         QScrollBar::handle:vertical {{
           background: #bcbcbc;
           min-height: 24px; border-radius: 4px;
         }}
         QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
         QScrollBar::sub-page:vertical, QScrollBar::add-page:vertical {{ background: transparent; }}
        """)

        self.seriesV = QVBoxLayout(self.seriesRoot)
        self.seriesV.setContentsMargins(8, 6, 8, 6)
        self.seriesV.setSpacing(10)

        self.seriesRoot.setStyleSheet(f"""
          QWidget {{ background:{BG_COLOR}; }}
          QLabel#title {{ color:#222; }}
        """)

        self.seriesArea.setFrameShape(QFrame.NoFrame)

        leftLay.addWidget(self.seriesArea)
        self.seriesArea.hide()  # di default mostriamo la QListWidget (Film)

        # scroll “morbido” anche per la vista Serie
        self.seriesArea.verticalScrollBar().setSingleStep(25)

        splitter.addWidget(leftWrap)   # << AGGIUNGI il contenitore sinistro allo splitter

        self.detailsFilm = DettagliFilm()
        self.detailsSerie = DettagliSerie()
        # Preferiti: set in memoria + filtro attivo
        self._favorites: set[str] = _load_favorites()
        self._filter_favorites: bool = False

        # Passa le callback alla scheda Film
        self.detailsFilm.bind_favorites(self._is_favorite, self._toggle_favorite)

        self.detailsWrap = QWidget(); self.detailsLayout = QVBoxLayout(self.detailsWrap)
        self.detailsWrap.setMinimumWidth(DETAILS_WIDTH)
        self.detailsWrap.setMaximumWidth(DETAILS_WIDTH)
        self.detailsWrap.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Expanding)

        self.detailsWrap.setFixedWidth(DETAILS_WIDTH)
        # opzionale: fa crescere solo la colonna sinistra quando ridimensioni
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 0)

        self.detailsLayout.setContentsMargins(0,0,0,0)
        self.detailsLayout.addWidget(self.detailsFilm)   # mostrare/occultare a seconda del tipo
        self.detailsLayout.addWidget(self.detailsSerie)
        splitter.addWidget(self.detailsWrap)
        from PySide6.QtCore import QTimer
        QTimer.singleShot(0, lambda: splitter.setSizes([self.width()-DETAILS_WIDTH, DETAILS_WIDTH]))
        
        splitter.setCollapsible(1, False)
        splitter.setStretchFactor(0, 1)  # sinistra cresce
        splitter.setStretchFactor(1, 0)  # destra non cresce


        splitter.setSizes([1000, 500])

        self.setStatusBar(QStatusBar())
        # cache icone per velocizzare la lista
        self._icon_cache = {}
        self._placeholder_icon = QIcon(PLACEHOLDER_IMG)
        
        self._series_cards = []  # tiene le card attive per poterle deselezionare

        # dati
        self.data_film  = load_json(CATALOGO_FILM)
        self.data_serie = load_json(CATALOGO_SERIE)
        self.filtered   = []
        
        # franchise (per ordinamento come nel vecchio)
        self.franchise_film   = load_franchise_folders(FRANCHISE_FILM_FILE)
        self.franchise_series = load_franchise_folders(FRANCHISE_SERIES_FILE)

        # signals
        self.cmbCat.activated.connect(lambda _=None: self._refresh_all())
        # Ricerca con ritardo (debounce) 1500 ms – come in MasFlix
        self._search_timer = QTimer(self)
        self._search_timer.setSingleShot(True)
        self._search_timer.setInterval(1500)
        self._search_timer.timeout.connect(self._refilter)

        # Quando digiti, riparte il timer; Invio = cerca subito
        self.txtSearch.textChanged.connect(lambda _=None: self._search_timer.start())
        self.txtSearch.returnPressed.connect(self._refilter)

        self.list.itemClicked.connect(self._on_click_item)
        
        QShortcut(QKeySequence.Refresh, self, self._reload_data)  # F5


        self._refresh_all()
        
    def _open_tools_dialog(self):
        # crea una sola istanza e riusala
        if not hasattr(self, "_tools_dlg") or self._tools_dlg is None:
            self._tools_dlg = ToolsDialog(self)
        self._tools_dlg.show()
        self._tools_dlg.raise_()
        self._tools_dlg.activateWindow()

    def _reload_data(self):
        self.data_film  = load_json(CATALOGO_FILM)
        self.data_serie = load_json(CATALOGO_SERIE)
        self.franchise_film   = load_franchise_folders(FRANCHISE_FILM_FILE)
        self.franchise_series = load_franchise_folders(FRANCHISE_SERIES_FILE)
        self._populate_filters()
        self._refilter()

        if self.statusBar():
            categoria = self.cmbCat.currentText()
            if categoria == "Film":
                msg = f"Cataloghi ricaricati, {len(self.filtered)} elementi trovati"
            else:
                # stessa logica della vista Serie: separa Serie TV e Anime
                tv = [it for it in self.filtered if not is_anime_item(it)]
                an = [it for it in self.filtered if is_anime_item(it)]
                msg = f"Cataloghi ricaricati — Serie TV: {len(tv)} · Anime: {len(an)} (Totale: {len(self.filtered)})"
            self.statusBar().showMessage(msg, 3000)

    def _is_favorite(self, file_path: str) -> bool:
        return bool(file_path) and (file_path in self._favorites)

    def _toggle_favorite(self, file_path: str) -> None:
        if not file_path:
            return
        if file_path in self._favorites:
            self._favorites.remove(file_path)
            msg = "Rimosso dai preferiti"
        else:
            self._favorites.add(file_path)
            msg = "Aggiunto ai preferiti"
        _save_favorites(self._favorites)
        # Se stai guardando solo i preferiti, aggiorna la lista al volo
        if getattr(self, "_filter_favorites", False):
            self._refilter()
        if self.statusBar():
            self.statusBar().showMessage(msg, 1500)

    def _set_fav_filter(self, checked: bool) -> None:
        self._filter_favorites = bool(checked)
        # I preferiti hanno senso solo sui Film
        try:
            self.cmbCat.setCurrentText("Film")
        except Exception:
            pass
        self._refilter()
        if self.statusBar():
            self.statusBar().showMessage("Filtro: solo preferiti" if checked else "Filtro preferiti disattivato", 1500)


    def _reset_filters(self):
        # azzera ricerca e combo; poi rifiltra
        if hasattr(self, "txtSearch"):
            self.txtSearch.clear()
        if hasattr(self, "txtAnno"):
            self.txtAnno.clear()              # vuoto = "Tutti"

        if hasattr(self, "cmbGenere"):
            self.cmbGenere.setCurrentIndex(0) # "Tutti"
       
        self._refilter()
        if self.statusBar():
            self.statusBar().showMessage("Filtri reimpostati", 2000)

    def _open_folder(self, path):
        try:
            if os.path.exists(path):
                try:
                    os.startfile(path)  # Windows
                except Exception:
                    webbrowser.open(f"file:///{path.replace(os.sep,'/')}")
            else:
                QMessageBox.warning(self, "MasFlix", f"Cartella non trovata:\n{path}")
        except Exception as e:
            QMessageBox.warning(self, "MasFlix", f"Errore apertura cartella:\n{e}")
  
          
    def _series_select_only(self, who: QFrame):
        for c in self._series_cards:
            c.setSelected(c is who)

        
    def _populate_filters(self):
        """Riempe SOLO il combo Genere in base al catalogo corrente.
           L'Anno ora è un QLineEdit e NON viene popolato."""
        categoria = self.cmbCat.currentText()
        base = self.data_film if categoria == "Film" else self.data_serie

        generi = sorted({g for it in base for g in it.get("generi", [])})
        prev_gen = self.cmbGenere.currentText() if hasattr(self, "cmbGenere") else "Tutti"

        self.cmbGenere.blockSignals(True)
        self.cmbGenere.clear()
        self.cmbGenere.addItem("Tutti")
        self.cmbGenere.addItems(generi)
        if prev_gen in (["Tutti"] + generi):
            self.cmbGenere.setCurrentText(prev_gen)
        self.cmbGenere.blockSignals(False)

       
    def _icon_for(self, folder: str, poster_name: str | None) -> QIcon:
        key = (folder, os.path.basename(poster_name or ""))
        if key in self._icon_cache:
            return self._icon_cache[key]

        path = os.path.join(folder, key[1]) if key[1] else ""
        if not path or not os.path.exists(path):
            icon = self._placeholder_icon
        else:
            # QIcon da file: lo scalerà la QListWidget in base a setIconSize(ICON_SIZE)
            icon = QIcon(path)

        self._icon_cache[key] = icon
        return icon

    def _config_list_widget(self, lw: QListWidget):
        lw.setViewMode(QListWidget.IconMode)
        lw.setResizeMode(QListWidget.Adjust)
        lw.setMovement(QListWidget.Static)
        lw.setIconSize(ICON_SIZE)          # 120x180
        lw.setWordWrap(True)
        lw.setUniformItemSizes(True)

        # === I DUE NUMERI CHE TI INTERESSANO ===
        GUTTER = 30        # spazio tra le locandine (px). Prova 6–10.
        SIDE_MARGIN = 15   # margine orizzontale totale della cella oltre la locandina. Prova 6–12.
        # =======================================

        lw.setSpacing(GUTTER)

        # Altezza cella (non tocca lo spazio orizzontale)
        fm = lw.fontMetrics()
        line_h = fm.lineSpacing()
        max_lines = 3
        text_h = line_h * max_lines
        padding_v = 8
        total_h = ICON_SIZE.height() + text_h + padding_v

        # Larghezza cella: locandina + margine laterale
        cell_w = ICON_SIZE.width() + SIDE_MARGIN
        lw.setGridSize(QSize(cell_w, total_h))

        # Scroll fluido (come prima)
        lw.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        lw.verticalScrollBar().setSingleStep(25)


    # --- Caricamento & filtro (no pagine) ---
    def _refresh_all(self):
        categoria = self.cmbCat.currentText()

        if categoria == "Film":
            # Film: resta la QListWidget classica
            self.list.show()
            self.seriesArea.hide()
            self.detailsFilm.setVisible(True)
            self.detailsSerie.setVisible(False)
        else:
            # Serie: usa la ScrollArea con due griglie + separatore "Anime"
            self.list.hide()
            self.seriesArea.show()
            self.detailsFilm.setVisible(False)
            self.detailsSerie.setVisible(True)

        self._populate_filters()
        self._refilter()


    def _refilter(self):
        txt = self.txtSearch.text().strip().lower()
        categoria = self.cmbCat.currentText()
        base = self.data_film if categoria == "Film" else self.data_serie

        anno_sel = self.txtAnno.text().strip() if hasattr(self, "txtAnno") else ""
        genere_sel = self.cmbGenere.currentText() if hasattr(self, "cmbGenere") else "Tutti"


        def hit(it):
            if txt:
                fields = ["titolo", "anno", "descrizione", "attori", "generi"]
                for k in fields:
                    v = it.get(k)
                    if isinstance(v, list):
                        v = " ".join(str(x) for x in v)
                    if v and txt in str(v).lower():
                        break
                else:
                    return False
            if anno_sel:
                # Confronta sulle prime 4 cifre dell’anno dell’item (se stringa)
                if str(it.get("anno") or "").strip()[:4] != anno_sel:
                    return False

            if genere_sel != "Tutti" and genere_sel not in it.get("generi", []):
                return False
            return True

        filtered_all = [it for it in base if hit(it)]
        
        # Se è attivo il filtro "solo preferiti" (vale solo per Film)
        if categoria == "Film" and getattr(self, "_filter_favorites", False):
            filtered_all = [
                it for it in filtered_all
                if self._is_favorite(it.get("file") or "")
            ]


        if categoria == "Film":
            self.filtered = sorted(filtered_all, key=lambda it: film_sort_key(it, self.franchise_film))
        else:  # "Serie" -> Serie TV prima (False), Anime dopo (True)
            self.filtered = sorted(
                filtered_all,
                key=lambda it: (
                    is_anime_item(it),  # False per Serie TV, True per Anime => mette le Serie TV prima
                    series_sort_key(it, self.franchise_series)
                )
            )

        if categoria == "Film":
            self._render_list()
        else:
            self._render_series_with_separator()


    def _render_list(self):
        # Pulisci la QListWidget (usata per Film e Serie)
        self.list.clear()

        categoria = self.cmbCat.currentText()
        folder = POSTER_FILMS_FOLDER if categoria == "Film" else POSTER_SERIES_FOLDER

        bold_font = QFont(); bold_font.setBold(True)

        # Per coerenza con la config fatta in _config_list_widget
        self.list.setUpdatesEnabled(False)

        for it in self.filtered:
            poster = it.get("poster") or it.get("poster_path")
            icon = self._icon_for(folder, poster)

            title = it.get("titolo", "Sconosciuto")
            item = QListWidgetItem(icon, title)
            item.setData(Qt.UserRole, it)
            #item.setToolTip(title)
            item.setTextAlignment(Qt.AlignHCenter | Qt.AlignTop)
            item.setFont(bold_font)

            # Altezza cella coerente con _config_list_widget
            item.setSizeHint(self.list.gridSize())

            self.list.addItem(item)

        self.list.setUpdatesEnabled(True)
        self.statusBar().showMessage(f"{len(self.filtered)} elementi")

        # Placeholder pannello destro
        if categoria == "Film":
            self.detailsFilm.clear()
            lbl = QLabel("Seleziona un film"); lbl.setAlignment(Qt.AlignHCenter)
            self.detailsFilm.v.addWidget(lbl)
        elif categoria == "Anime":
            self.detailsSerie.clear()
            lbl = QLabel("Seleziona un anime"); lbl.setAlignment(Qt.AlignHCenter)
            self.detailsSerie.v.addWidget(lbl)
        else:  # Serie
            self.detailsSerie.clear()
            lbl = QLabel("Seleziona una serie"); lbl.setAlignment(Qt.AlignHCenter)
            self.detailsSerie.v.addWidget(lbl)


    def _series_card(self, it):
        """Card cliccabile per Serie/Anime: poster + titolo bold (colonna sinistra)."""
        wrap = ClickableFrame(
            on_click=lambda it_=it: self.detailsSerie.mostra_serie(it_),
            select_callback=self._series_select_only  # selezione esclusiva
        )
        self._series_cards.append(wrap)

        wrap.setFixedWidth(GRID_SIZE.width())           # es. 140
        wrap.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Maximum)

        lay = QVBoxLayout(wrap)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)

        # Poster
        poster = it.get("poster") or it.get("poster_path")
        pm = qp_from_poster(POSTER_SERIES_FOLDER, poster, ICON_SIZE)  # es. 120x180
        img = QLabel(alignment=Qt.AlignHCenter)
        img = QLabel(alignment=Qt.AlignHCenter)
        img.setFixedSize(ICON_SIZE.width(), ICON_SIZE.height())  # 120x180
        img.setAlignment(Qt.AlignHCenter | Qt.AlignBottom)

        if not pm.isNull():
            img.setPixmap(pm)

        if not pm.isNull():
            img.setPixmap(pm)
        lay.addWidget(img, 0, Qt.AlignHCenter)

        # Titolo (ELIMINATO 'testo_titolo' che non esiste)
        title_text = it.get("titolo") or it.get("title") or it.get("name") or "Sconosciuto"
        title = QLabel(title_text)
        title.setObjectName("title")
        f = title.font()
        f.setBold(True)
        title.setFont(f)
        title.setAlignment(Qt.AlignHCenter)
        title.setWordWrap(True)
        title.setFixedWidth(GRID_SIZE.width())
        lay.addWidget(title)

        # Lasciare gli eventi alla card per hover/selected
        img.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        title.setAttribute(Qt.WA_TransparentForMouseEvents, True)

        # Evidenziazione mirata del titolo (unica volta)
        wrap.bind_title_label(title)
        # forza almeno 2 righe di altezza per i titoli corti (spazio "fantasma")
        fm = title.fontMetrics()
        two_lines = fm.lineSpacing()*2 + 2
        title.setMinimumHeight(max(title.minimumHeight(), two_lines))

        # abilita zoom hover sull'immagine
        try:
            wrap.bind_image_label(img, ICON_SIZE)
        except Exception:
            pass

        return wrap


    def _on_click_item(self, item: QListWidgetItem):
        it = item.data(Qt.UserRole)
        if not it:          # 🔧 se è un header, non fare nulla
            return
        if self.cmbCat.currentText() == "Film":
            self.detailsFilm.mostra(it)
        else:
            self.detailsSerie.mostra_serie(it)
            
    def _clear_layout_widget(self, lay):
        while lay.count():
            it = lay.takeAt(0)
            w = it.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()
            elif it.layout() is not None:
                self._clear_layout_widget(it.layout())

    def _compute_columns(self) -> int:
        # calcola quante card per riga in base alla larghezza disponibile
        try:
            w = self.seriesArea.viewport().width()
        except Exception:
            w = self.width()
        cols = max(2, int((w - 16) / GRID_SIZE.width()))
        return cols

    def _make_separator(self, text="Anime"):
        wrap = QWidget()
        h = QHBoxLayout(wrap)
        h.setContentsMargins(10, 14, 10, 14)  # più spazio sopra/sotto
        h.setSpacing(8)

        lbl = QLabel(text)
        f = lbl.font()
        f.setBold(True)
        f.setPointSize(f.pointSize() + 3)   # un po' più grande
        lbl.setFont(f)
        lbl.setStyleSheet("color:#333;")

        line = QFrame()
        line.setFrameShape(QFrame.HLine)
        line.setFrameShadow(QFrame.Sunken)

        h.addWidget(lbl, 0, Qt.AlignVCenter | Qt.AlignLeft)  # etichetta a sinistra
        h.addWidget(line, 1)                                 # linea che riempie a destra
        return wrap


    def _make_grid_cards(self, items: list, cols: int) -> QWidget:
        wrap = QWidget()
        grid = QGridLayout(wrap)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(6)
        grid.setVerticalSpacing(8)

        r = c = 0
        for it in items:
            card = self._series_card(it)  # usa già hover/selected con ClickableFrame
            grid.addWidget(card, r, c, alignment=Qt.AlignTop)
            c += 1
            if c >= cols:
                c = 0
                r += 1
        return wrap

    def _render_series_with_separator(self):
        # Ricostruisce la colonna sinistra solo per la vista Serie
        self._series_cards.clear()
        self._clear_layout_widget(self.seriesV)

        tv = [it for it in self.filtered if not is_anime_item(it)]
        an = [it for it in self.filtered if is_anime_item(it)]
        cols = self._compute_columns()

        if tv:
            self.seriesV.addWidget(self._make_separator("Serie TV"))
            self.seriesV.addWidget(self._make_grid_cards(tv, cols))

        if an:
            self.seriesV.addWidget(self._make_separator("Anime"))
            self.seriesV.addWidget(self._make_grid_cards(an, cols))

        self.seriesV.addStretch(1)
        # Aggiorna status bar con i conteggi in modalità Serie
        if self.statusBar():
            msg = f"Serie TV: {len(tv)} · Anime: {len(an)} (Totale: {len(self.filtered)})"
            self.statusBar().showMessage(msg)

        
        
    def resizeEvent(self, e):
        super().resizeEvent(e)
        # Ridisegna le griglie solo quando sei nella vista Serie
        if self.cmbCat.currentText() == "Serie" and self.seriesArea.isVisible():
            self._render_series_with_separator()


            
class ToolsDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("Strumenti MasFlix")
        self.setWindowFlag(Qt.Tool)
        self.setModal(False)

        v = QVBoxLayout(self)
        v.setContentsMargins(14, 12, 14, 12)
        v.setSpacing(10)

        # Titolo
        title = QLabel("Strumenti MasFlix")
        f = title.font(); f.setBold(True); f.setPointSize(f.pointSize() + 2)
        title.setFont(f)
        title.setAlignment(Qt.AlignHCenter)
        v.addWidget(title)
        v.addSpacing(4)

        # --- Misure uniformi per i pulsanti ---
        labels = [
            "Aggiorna override TMDb",
            "Aggiorna catalogo",
            "Crea catalogo HTML/PDF",
            "Gestisci gruppi (Film/Serie)",
            "Chiudi",
        ]
        fm = self.fontMetrics()
        btn_w = max(fm.horizontalAdvance(t) for t in labels) + 32  # padding orizzontale
        btn_h = 38  # altezza più “corposa”
        
        # dentro class ToolsDialog:
       

        def add_btn(text, handler):
            btn = QPushButton(text)
            btn.setFixedSize(btn_w, btn_h)
            # non farlo allargare: resta centrato e della larghezza giusta
            row = QHBoxLayout()
            row.addStretch(1)
            row.addWidget(btn)
            row.addStretch(1)
            v.addLayout(row)
            if handler:
                btn.clicked.connect(handler)
            return btn

        # Pulsanti (tutti uguali per dimensione e allineamento)
        add_btn("Aggiorna override TMDb", self._dlg_selettore_override)
        add_btn("Aggiorna catalogo",      self._dlg_aggiorna_catalogo)
        add_btn("Crea catalogo HTML/PDF", self._run_html_pdf)
        add_btn("Gestisci gruppi (Film/Serie)", self._dlg_gestisci_gruppi)
        add_btn("Verifica Mancanze Serie TV", self._run_verifica_mancanze)
        add_btn("Estrai ID Locandina", self._run_estrai_id)
        add_btn("Cartella Locale MasFlix", self._open_local_masflix_folder)
        # -------------------------------------------


        v.addSpacing(2)
        add_btn("Chiudi", self.close)

        # opzionale: dimensione minima del dialog in base ai pulsanti
        self.setMinimumWidth(btn_w + 40)
        
        
    def _ask_yes_no(self, parent, titolo, testo):
        box = QMessageBox(parent)
        box.setIcon(QMessageBox.Warning)
        box.setWindowTitle(titolo)
        box.setText(testo)
        box.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
        box.setDefaultButton(QMessageBox.No)
        # Etichette in italiano
        box.button(QMessageBox.Yes).setText("Sì")
        box.button(QMessageBox.No).setText("No")
        return box.exec() == QMessageBox.Yes

    # ---------- utilità ----------
    def _center_over_parent(self, dlg: QDialog):
        parent = self.parentWidget()
        dlg.adjustSize()
        if parent:
            pg = parent.frameGeometry()
            dg = dlg.frameGeometry()
            dg.moveCenter(pg.center())
            dlg.move(dg.topLeft())

    def _exec_modal(self, dlg: QDialog):
        self._center_over_parent(dlg)
        dlg.exec()
        
    def _run_html_pdf(self):
        # Avvia l'app esterna HTML_PDF.exe (nella stessa cartella di MasFlix2.pyw/.exe)
        esegui_exe("HTML_PDF.exe")
        
    def _run_estrai_id(self):
        """
        Avvia Estrai_ID.exe presente nella cartella dell'app.
        Usa la funzione esegui_exe già presente nello script.
        """
        # esegui_exe mostra già QMessageBox in caso di errore
        esegui_exe("Estrai_ID.exe")

    def _open_local_masflix_folder(self):
        """
        Apre la cartella %LOCALAPPDATA%\\MasFlix in modo 'universale'.
        Se non esiste chiede all'utente se crearla, la crea e poi la apre.
        """
        # Ottieni il percorso LOCALAPPDATA in modo portabile
        localapp = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), "AppData", "Local")
        path = os.path.join(localapp, "MasFlix")

        if os.path.exists(path):
            try:
                os.startfile(path)
            except Exception as e:
                QMessageBox.critical(self, "Errore", f"Impossibile aprire la cartella:\n{path}\n\nDettagli: {e}")
            return

        # se non esiste, chiedi se creare (usa l'helper già definito nella classe)
        if self._ask_yes_no(self, "Cartella non trovata",
                            f"La cartella locale non esiste:\n{path}\n\nVuoi crearla adesso?"):
            try:
                os.makedirs(path, exist_ok=True)
                os.startfile(path)
            except Exception as e:
                QMessageBox.critical(self, "Errore", f"Non riesco a creare/aprire la cartella:\n{path}\n\nDettagli: {e}")


    def _run_verifica_mancanze(self):
        # Sottomenu con 3 pulsanti: Aggiorna script di verifica, Verifica, Esci
        dlg = QDialog(self)
        dlg.setWindowTitle("Verifica Mancanze Serie TV")
        dlg.setModal(True)
        lay = QVBoxLayout(dlg)
        lay.setContentsMargins(14, 12, 14, 12)
        lay.setSpacing(10)

        info = QLabel("Scegli un'operazione:")
        f = info.font(); f.setBold(True)
        info.setFont(f)
        lay.addWidget(info, 0, Qt.AlignHCenter)

        def _add_btn(text, exe_name, handler=None):
            row = QHBoxLayout(); row.addStretch(1)
            btn = QPushButton(text)
            _style_command_button(btn)
            btn.setFixedHeight(34)
            row.addWidget(btn)
            row.addStretch(1)
            lay.addLayout(row)
            if handler:
                btn.clicked.connect(handler)
            elif exe_name:
                btn.clicked.connect(lambda _=False, n=exe_name: esegui_exe(n))
            return btn

        _add_btn("Aggiorna script di verifica", "Aggiorna_mancanze.exe")
        _add_btn("Verifica Mancanze Serie TV", "Verifica_mancanze.exe")
        _add_btn("Esci", None, handler=dlg.accept)

        self._exec_modal(dlg)


    # ---------- finestrelle secondarie (identiche a prima) ----------
    def _dlg_selettore_override(self):
        dlg = QDialog(self)
        dlg.setWindowTitle("Aggiorna override")
        dlg.setModal(True)
        lay = QVBoxLayout(dlg)
        lay.addWidget(QLabel("Su quale catalogo vuoi aggiornare gli override?"))

        rbFilm = QRadioButton("Film"); rbFilm.setChecked(True)
        rbSerie = QRadioButton("Serie TV")
        lay.addWidget(rbFilm); lay.addWidget(rbSerie)

        row = QHBoxLayout()
        btnApri = QPushButton("Apri")
        btnAnnulla = QPushButton("Annulla")
        row.addStretch(1); row.addWidget(btnApri); row.addWidget(btnAnnulla)
        lay.addLayout(row)

        def apri():
            exe = "Aggiorna_override_film.exe" if rbFilm.isChecked() else "Aggiorna_override_serie.exe"
            if esegui_exe(exe):
                dlg.accept()

        btnApri.clicked.connect(apri)
        btnAnnulla.clicked.connect(dlg.reject)
        self._exec_modal(dlg)

    def _dlg_aggiorna_catalogo(self):
        dlg = QDialog(self)
        dlg.setWindowTitle("Aggiorna catalogo")
        dlg.setModal(True)
        lay = QVBoxLayout(dlg)
        lay.addWidget(QLabel("Quale catalogo vuoi aggiornare?"))

        rbFilm = QRadioButton("Film"); rbFilm.setChecked(True)
        rbSerie = QRadioButton("Serie TV")
        lay.addWidget(rbFilm); lay.addWidget(rbSerie)

        row = QHBoxLayout()
        btnProc = QPushButton("Procedi")
        btnAnn  = QPushButton("Annulla")
        row.addStretch(1); row.addWidget(btnProc); row.addWidget(btnAnn)
        lay.addLayout(row)

        def procedi():
            msg = ("Stai per aggiornare il catalogo; quello esistente verrà eliminato.\n\n"
                   "Vuoi continuare?")
            if self._ask_yes_no(dlg, "Attenzione!", msg):
                exe = "Cataloga_Film.exe" if rbFilm.isChecked() else "Cataloga_Serie.exe"
                if esegui_exe(exe):
                    dlg.accept()

        btnProc.clicked.connect(procedi)
        btnAnn.clicked.connect(dlg.reject)
        self._exec_modal(dlg)


    def _dlg_generatore_catalogo(self):
        dlg = QDialog(self)
        dlg.setWindowTitle("Crea catalogo HTML/PDF")
        dlg.setModal(True)
        lay = QVBoxLayout(dlg)
        lay.addWidget(QLabel("Seleziona cosa impaginare:"))

        rbAll   = QRadioButton("Tutto (Film + Serie/Anime)"); rbAll.setChecked(True)
        rbFilm  = QRadioButton("Solo Film")
        rbSerie = QRadioButton("Solo Serie/Anime")
        lay.addWidget(rbAll); lay.addWidget(rbFilm); lay.addWidget(rbSerie)

        cbSpecials = QCheckBox("Includi SPECIAL (stagione 0)")
        lay.addWidget(cbSpecials)

        row = QHBoxLayout()
        btnGen = QPushButton("Genera")
        btnAnn = QPushButton("Annulla")
        row.addStretch(1); row.addWidget(btnGen); row.addWidget(btnAnn)
        lay.addLayout(row)

        def genera():
            mode = "all" if rbAll.isChecked() else ("film" if rbFilm.isChecked() else "serie")
            args = ["--mode", mode]
            if cbSpecials.isChecked():
                args.append("--include-specials")
            if esegui_exe_con_argomenti("html_pdf.exe", args):
                dlg.accept()

        btnGen.clicked.connect(genera)
        btnAnn.clicked.connect(dlg.reject)
        self._exec_modal(dlg)

    def _dlg_gestisci_gruppi(self):
        dlg = QDialog(self)
        dlg.setWindowTitle("Gestisci gruppi (franchise)")
        dlg.setModal(True)
        lay = QVBoxLayout(dlg)
        lay.addWidget(QLabel("Quali gruppi vuoi modificare?"))

        rbFilm = QRadioButton("Film"); rbFilm.setChecked(True)
        rbSerie = QRadioButton("Serie")
        lay.addWidget(rbFilm); lay.addWidget(rbSerie)

        row = QHBoxLayout()
        btnApri = QPushButton("Apri")
        btnAnn  = QPushButton("Annulla")
        row.addStretch(1); row.addWidget(btnApri); row.addWidget(btnAnn)
        lay.addLayout(row)

        def apri():
            exe = "Gestisci_gruppi_film.exe" if rbFilm.isChecked() else "Gestisci_gruppi_serie.exe"
            if esegui_exe(exe):
                dlg.accept()

        btnApri.clicked.connect(apri)
        btnAnn.clicked.connect(dlg.reject)
        self._exec_modal(dlg)

# --- avvio ---
if __name__ == "__main__":
    
    # QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)

    app = QApplication(sys.argv)

    splash_path = resource_path("Images", "splash.png")
    splash = Splash(splash_path, fade_in_ms=350, stay_ms=900, fade_out_ms=300, click_to_skip=True)


    def start_app():
        win = MasFlixQt()             # classe finestra principale (esiste già)  ←
        win.resize(1280, 800)         # dimensione iniziale “umana”
        # in alternativa: win.showMaximized()
        win.show()

    splash.show_and_then(start_app)
    sys.exit(app.exec())
