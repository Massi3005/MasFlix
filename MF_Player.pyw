# mf_player.pyw — MasFlix Player (PySide6 + VLC) — versione robusta
# - Menù pulito (File / Riproduzione / Tracce / Visualizza)
# - Pulsanti rotondi centrati (PrevEP, -10s, Play/Pause, Stop, +10s, NextEP) + Volume a destra
# - Autoplay episodio successivo, caricamento SUB esterni automatico o manuale
# - Anti-crash silenzioso: set path VLC, MessageBox nativo, debug log
# - Parametro opzionale: --vlc-dir "C:\Program Files\VideoLAN\VLC"
# Per chatGPT: 1. dammi sempre spiegazioni con precisione chirurgica
#              2. quando effettuiamo modifiche, prestare attenzione a non perdere la funzione per leggere tracce audio e sottotoli

import sys, os, json, argparse, platform, traceback
from pathlib import Path
from datetime import datetime


from PySide6.QtCore import Qt, QTimer, QSize, QEvent, QByteArray, QPointF, QPoint, QRect, QUrl, Signal

from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QFileDialog, QMessageBox,
    QVBoxLayout, QHBoxLayout, QLabel, QSlider, QMenu, QToolButton, QStyle, QSizePolicy,
    QStyleOptionSlider, QListWidget, QListWidgetItem, QPushButton, QAbstractItemView,
    QDialog, QFormLayout, QCheckBox, QDialogButtonBox
)

# Base directory for resources/config (works in script and PyInstaller)
try:
    APP_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
  
except Exception:
    APP_DIR = Path(__file__).resolve().parent
    
LOG_PATH = APP_DIR / "MF_Player.log"
WATCH_PATH = APP_DIR / "watch_history.json"   # segnalibri “ultimo visto”
RESUME_PATH = APP_DIR / "resume_history.json"  # ripresa puntuale
OPEN_HISTORY_PATH = APP_DIR / "open_history.json"  # cronologia ultimi file aperti (max 50)


from PySide6.QtGui import (
    QIcon, QPainter, QPixmap, QFont, QAction, QActionGroup,
    QPen, QColor, QPolygonF, QShortcut, QKeySequence, QCursor,
    QLinearGradient, QPainterPath
)



import math

class _TopOverlay(QWidget):
    def __init__(self, target, on_dbl, on_ctx, on_move, on_wheel, on_click=None):
        # top-level trasparente, sempre sopra
        super().__init__(None, Qt.FramelessWindowHint | Qt.Tool | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.NoFocus)
        self.setAcceptDrops(True)

        self._target = target
        self._on_dbl = on_dbl
        self._on_ctx = on_ctx
        self._on_move = on_move
        self._on_wheel = on_wheel
        self._on_click = on_click

        # Timer per distinguere singolo click vs doppio click
        self._click_timer = QTimer(self)
        self._click_timer.setSingleShot(True)
        self._click_timer.setInterval(200)  # finestra anti-doppio-click
        self._click_timer.timeout.connect(lambda: self._on_click() if self._on_click else None)

    def paintEvent(self, e):
        # Velo quasi invisibile, solo per far “prendere” i click all’overlay
        p = QPainter(self)
        p.setCompositionMode(QPainter.CompositionMode_Source)
        p.fillRect(self.rect(), QColor(0, 0, 0, 1))
        p.end()



    def mousePressEvent(self, e):
        if e.button() == Qt.RightButton:
            # Apri il menu nel punto giusto: mappa dall’overlay al video_frame
            local_in_target = self._target.mapFromGlobal(self.mapToGlobal(e.pos()))
            self._on_ctx(local_in_target)
            e.accept()
            return

        if e.button() == Qt.LeftButton and self._on_click:
            # Avvia un singolo-click “ritardato”.
            # Se entro 200 ms arriva un doppio click, lo annulleremo.
            self._click_timer.start()
            e.accept()
            return

        super().mousePressEvent(e)

    def mouseDoubleClickEvent(self, e):
        if e.button() == Qt.LeftButton:
            # Se stava per scattare il singolo click, annullalo.
            if self._click_timer.isActive():
                self._click_timer.stop()
            self._on_dbl()
            e.accept()
            return
        super().mouseDoubleClickEvent(e)


    def mouseMoveEvent(self, e):
        self._on_move(); e.accept()

    def wheelEvent(self, e):
        try:
            dy = e.angleDelta().y()
            self._on_wheel(+2 if dy > 0 else -2)
        except Exception:
            pass
        e.accept()

    def contextMenuEvent(self, e):
        # traduci la posizione dall’overlay (globale) alle coord del video_frame
        local_in_target = self._target.mapFromGlobal(self.mapToGlobal(e.pos()))
        self._on_ctx(local_in_target)
        e.accept()



    def dragEnterEvent(self, e):
        try:
            md = e.mimeData()
            if md and md.hasUrls():
                for u in md.urls():
                    if u.isLocalFile():
                        e.acceptProposedAction()
                        return
        except Exception:
            pass
        e.ignore()

    def dropEvent(self, e):
        try:
            md = e.mimeData()
            paths = []
            if md and md.hasUrls():
                for u in md.urls():
                    if u.isLocalFile():
                        paths.append(u.toLocalFile())
            if paths:
                # inoltra alla finestra principale
                try:
                    win = self._target.window()
                    handler = getattr(win, "_handle_dropped_files", None)
                    if callable(handler):
                        handler(paths)
                except Exception:
                    pass
                e.acceptProposedAction()
                return
        except Exception:
            pass
        e.ignore()
        
class _VolHud(QWidget):
    """HUD volume stile VLC (percentuale + barra triangolare a gradiente)."""
    def __init__(self, parent=None, maxval=125):
        #super().__init__(parent, Qt.FramelessWindowHint | Qt.Tool)
        super().__init__(parent)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self._value = 0
        self._max = maxval
        self._w, self._h = 150, 44
        self.resize(self._w, self._h)

    def setRangeMax(self, m: int):
        self._max = max(1, int(m)); self.update()

    def setValue(self, v: int):
        self._value = max(0, min(int(v), self._max)); self.update()

    def sizeHint(self):  # opzionale
        return QSize(self._w, self._h)

    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing, True)

        # Fondo arrotondato
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 170))
        p.drawRoundedRect(self.rect(), 8, 8)

        # === Geometria e testo come _VolInline (rampa centrata, testo sopra) ===
        w, h = self.width(), self.height()

        # Altezza rampa identica all'inline: ~44% dell'altezza widget, clamp 12..18
        tri_h = min(18, max(12, int(h * 0.44)))
        tri_center = h // 2
        tri_top = tri_center - tri_h // 2
        tri_btm = tri_top + tri_h

        # Testo percentuale SOPRA la rampa (non riduce la rampa)
        p.setPen(QColor(235, 235, 235))
        f = QFont(self.font()); f.setBold(True)
        p.setFont(f)
        fm = p.fontMetrics()
        text_h = fm.height()
        text_rect = QRect(0, max(2, tri_top - text_h - 2), w, text_h)
        p.drawText(text_rect, Qt.AlignHCenter | Qt.AlignVCenter, f"{self._value}%")

        # Icona volume allineata verticalmente alla rampa (opzionale)
        spix = self.style().standardIcon(QStyle.SP_MediaVolume).pixmap(18, 18)
        p.drawPixmap(8, tri_top + (tri_h - 18) // 2, spix)

        # Larghezza rampa (come prima: lascia spazio all'icona)
        bar_x = 32
        right_margin = 2
        bw = max(1, w - bar_x - right_margin)


        # Triangolo
        tri = [QPointF(bar_x, tri_btm), QPointF(bar_x + bw, tri_top), QPointF(bar_x + bw, tri_btm)]
        path = QPainterPath(tri[0]); path.lineTo(tri[1]); path.lineTo(tri[2]); path.closeSubpath()

        # Riempimento proporzionale
        ratio = 0 if self._max <= 0 else float(self._value) / float(self._max)
        fill_w = int(bw * max(0.0, min(1.0, ratio)))

        grad = QLinearGradient(bar_x, 0, bar_x + bw, 0)
        grad.setColorAt(0.00, QColor(30, 200, 30))
        grad.setColorAt(0.80, QColor(235, 200, 40))
        grad.setColorAt(1.00, QColor(235, 80, 30))

        p.save()
        p.setClipPath(path)
        p.fillRect(bar_x, tri_top, fill_w, tri_h, grad)
        p.restore()

        # Contorno
        p.setPen(QPen(QColor(255, 255, 255, 90), 1))
        p.setBrush(Qt.NoBrush)
        p.drawLine(QPointF(bar_x, tri_btm), QPointF(bar_x + bw, tri_btm))  # base
        p.drawLine(QPointF(bar_x, tri_btm), QPointF(bar_x + bw, tri_top))  # diagonale





def log(msg: str):
    try:
        LOG_PATH.write_text(LOG_PATH.read_text(encoding="utf-8") + msg + "\n", encoding="utf-8")
    except FileNotFoundError:
        LOG_PATH.write_text(msg + "\n", encoding="utf-8")
    except Exception:
        pass

def fatal(msg: str):
    # MessageBox nativo anche senza QApplication
    try:
        import ctypes
        ctypes.windll.user32.MessageBoxW(0, msg, "MasFlix Player - Errore", 0x10)
    except Exception:
        pass
    log("[FATAL] " + msg)
    sys.exit(1)

log("=== Avvio MasFlix Player ===")
log(f"Python: {platform.python_version()} arch={platform.architecture()[0]} exe={sys.executable}")
log(f"argv: {sys.argv}")

# ---------------- VLC path prepare ----------------
def prepare_vlc_path(vlc_dir: str | None = None) -> bool:
    if platform.system() != "Windows":
        return True
    candidates = []
    if vlc_dir:
        candidates.append(vlc_dir)
    candidates += [
        r"C:\Program Files\VideoLAN\VLC",
        r"C:\Program Files (x86)\VideoLAN\VLC",
    ]
    for base in candidates:
        base_p = Path(base)
        if (base_p / "libvlc.dll").exists():
            try:
                os.add_dll_directory(str(base_p))
                os.environ.setdefault("VLC_PLUGIN_PATH", str(base_p / "plugins"))
                log(f"VLC dir set: {base_p}")
                return True
            except Exception as e:
                log(f"[WARN] os.add_dll_directory failed: {e}")
    log("[WARN] libvlc.dll non trovato nelle posizioni note.")
    return False

# ---------------- Utils JSON / Playlist ----------------
def _get_episode_file_path(ep: dict) -> str:
    for key in ("file", "percorso", "percorso_file", "percorso file", "path"):
        if key in ep and ep[key]:
            return ep[key]
    return ""

def _normalize_title(s: str) -> str:
    return (s or "").strip().casefold()

# --- Folder helpers (per tie-break cartella) ---
def _dominant_parent_dirname_of_series(series_obj: dict) -> str:
    """
    Calcola il basename di cartella più frequente tra i file episodio
    della serie (es. 'One Piece', 'Bleach', 'Serie TV', 'Anime', ecc.).
    Ritorna stringa normalizzata (casefold) o '' se non determinabile.
    """
    from collections import Counter
    dirs = []
    for st in (series_obj.get("stagioni") or series_obj.get("seasons") or []):
        for ep in (st.get("episodi") or st.get("episodes") or []):
            fpath = _get_episode_file_path(ep)
            if not fpath:
                continue
            try:
                parent = Path(fpath).resolve().parent.name
                if parent:
                    dirs.append(parent.strip().casefold())
            except Exception:
                pass
    if not dirs:
        return ""
    # Più frequente
    return Counter(dirs).most_common(1)[0][0]

    
def _merge_catalog_lists(data):
    """
    Accetta:
      - lista di serie (già OK)
      - oppure dict con chiavi 'serie' e/o 'anime'
    Ritorna SEMPRE una lista unificata di serie.
    """
    if isinstance(data, (list, tuple)):
        return list(data)
    out = []
    if isinstance(data, dict):
        for key in ("serie", "series", "anime"):
            val = data.get(key)
            if isinstance(val, list):
                out.extend(val)
    return out

def _build_playlist_from_series_obj(series_obj: dict):
    """Costruisce una playlist completa a partire dall'oggetto 'serie' già selezionato."""
    plist = []
    stagioni = series_obj.get("stagioni") or series_obj.get("seasons") or []
    try:
        stagioni = sorted(stagioni, key=lambda x: int(x.get("numero") or x.get("number") or 0))
    except Exception:
        pass

    for st in stagioni:
        snum = st.get("numero") or st.get("number") or None
        episodi = st.get("episodi") or st.get("episodes") or []
        try:
            episodi = sorted(episodi, key=lambda e: int(e.get("numero") or e.get("number") or 0))
        except Exception:
            pass
        for ep in episodi:
            enum = ep.get("numero") or ep.get("number") or None
            etit = ep.get("titolo") or ep.get("title") or (f"Episodio {enum}" if enum else "Episodio")
            fpath = _get_episode_file_path(ep)
            if not fpath:
                continue
            plist.append({
                "series": series_obj.get("titolo") or series_obj.get("title") or series_obj.get("name") or "",
                "season": int(snum) if snum else None,
                "episode": int(enum) if enum else None,
                "title": etit,
                "path": fpath
            })

    return plist


def load_series_playlist(catalog_path: str, series_name: str,
                         start_season: int | None = None,
                         start_episode: int | None = None,
                         prefer_dirname: str | None = None,
                         series_id: str | None = None):

    p = Path(catalog_path)
    if not p.exists():
        raise FileNotFoundError(f"Catalogo non trovato: {catalog_path}")

    data = json.loads(p.read_text(encoding="utf-8", errors="ignore"))
    data = _merge_catalog_lists(data)
    if not data:
        raise ValueError("Catalogo vuoto o struttura JSON inattesa.")

    goal = _normalize_title(series_name)

    # --- helper: titolo normalizzato serie ---
    def _norm_title(sobj: dict) -> str:
        return _normalize_title(sobj.get("titolo") or sobj.get("title") or sobj.get("name") or "")

    # --- helper: raccogli ID serie dalle varie chiavi possibili ---
    def _series_ids(sobj: dict):
        for k in ("id", "tmdb_id", "tmdbId", "tmdb", "series_id"):
            v = sobj.get(k)
            if v is not None:
                yield str(v).strip()

    # --- filtro ID se passato ---
    if series_id:
        sid = str(series_id).strip()
        filtered = [s for s in data if sid in set(_series_ids(s))]
        if filtered:
            data = filtered  # restringi il campo ai match per ID

    # --- helper: contiene davvero S/E? ---
    def _has_se(seasons: list, s: int, e: int) -> bool:
        try:
            for st in (seasons or []):
                snum = int(st.get("numero") or st.get("number") or -1)
                if snum != int(s):
                    continue
                for ep in (st.get("episodi") or st.get("episodes") or []):
                    if int(ep.get("numero") or ep.get("number") or -1) == int(e):
                        fpath = _get_episode_file_path(ep)
                        if fpath:
                            return True
            return False
        except Exception:
            return False

    def _episode_count(seasons: list) -> int:
        c = 0
        for st in (seasons or []):
            c += len(st.get("episodi") or st.get("episodes") or [])
        return c

    # quanto i path “odorano” del nome richiesto
    def _folder_score(series_obj: dict, goal_norm: str) -> int:
        def norm_name(s: str) -> str:
            import re
            s = (s or "").casefold().strip()
            s = re.sub(r"[\s._-]+", " ", s)
            return s
        goal_n = norm_name(goal_norm)
        best = 0
        seasons = series_obj.get("stagioni") or series_obj.get("seasons") or []
        for st in seasons:
            for ep in (st.get("episodi") or st.get("episodes") or []):
                fpath = _get_episode_file_path(ep)
                if not fpath:
                    continue
                try:
                    pth = Path(fpath).resolve()
                    for cand in (pth.parent.name, pth.parent.parent.name if pth.parent and pth.parent.parent else ""):
                        cn = norm_name(cand)
                        if not cn:
                            continue
                        if cn == goal_n:
                            best = max(best, 3)
                        elif cn.startswith(goal_n) or cn.endswith(goal_n) or (goal_n in cn):
                            best = max(best, 2)
                        else:
                            import re
                            soft_cn   = re.sub(r"[\W_]+", "", cn)
                            soft_goal = re.sub(r"[\W_]+", "", goal_n)
                            if soft_cn == soft_goal:
                                best = max(best, 1)
                except Exception:
                    pass
                if best == 3:
                    return best
        return best

    # preferisci serie con la stessa “cartella dominante”
    def _prefer_dir_score(sobj: dict) -> int:
        if not prefer_dirname:
            return 0
        try:
            dom = _dominant_parent_dirname_of_series(sobj)
            pref = prefer_dirname.strip().casefold()
            if dom and dom == pref:
                return 2
            return 1 if (dom and (pref in dom)) else 0
        except Exception:
            return 0

    # --- candidati: exact poi fuzzy (bugfix: evita l'nt == goal duplicato) ---
    exact, fuzzy = [], []
    for s in data:
        nt = _norm_title(s)
        if nt == goal:
            exact.append(s)
        elif nt and goal and (nt.startswith(goal) or nt.replace(" ita", "") == goal):
            fuzzy.append(s)

    candidates = exact or fuzzy or []
    if candidates:
        candidates.sort(
            key=lambda s: (
                _prefer_dir_score(s),
                _folder_score(s, goal),
                _episode_count(s.get("stagioni") or s.get("seasons") or [])
            ),
            reverse=True
        )

    # se ho S/E puntuale, tra i candidati preferisci chi lo contiene davvero
    target = None
    if candidates and (start_season is not None and start_episode is not None):
        with_se = [s for s in candidates if _has_se(s.get("stagioni") or s.get("seasons") or [], start_season, start_episode)]
        if with_se:
            with_se.sort(
                key=lambda s: (
                    _prefer_dir_score(s),
                    _folder_score(s, goal),
                    _episode_count(s.get("stagioni") or s.get("seasons") or [])
                ),
                reverse=True
            )
            target = with_se[0]

    if target is None and candidates:
        target = candidates[0]

    if not target:
        # piano B: scansiona tutto il catalogo per S/E
        if start_season is not None and start_episode is not None:
            with_se = [s for s in data if _has_se(s.get("stagioni") or s.get("seasons") or [], start_season, start_episode)]
            if with_se:
                with_se.sort(
                    key=lambda s: (
                        _prefer_dir_score(s),
                        _folder_score(s, goal),
                        _episode_count(s.get("stagioni") or s.get("seasons") or [])
                    ),
                    reverse=True
                )
                target = with_se[0]

    if not target:
        raise ValueError(f"Serie '{series_name}' non trovata.")

    # --- costruisci playlist (invariato) ---
    plist = []
    stagioni = target.get("stagioni") or target.get("seasons") or []
    try:
        stagioni = sorted(stagioni, key=lambda x: int(x.get("numero") or x.get("number") or 0))
    except Exception:
        pass

    for st in stagioni:
        snum = st.get("numero") or st.get("number") or None
        episodi = st.get("episodi") or st.get("episodes") or []
        try:
            episodi = sorted(episodi, key=lambda e: int(e.get("numero") or e.get("number") or 0))
        except Exception:
            pass
        for ep in episodi:
            enum = ep.get("numero") or ep.get("number") or None
            etit = ep.get("titolo") or ep.get("title") or f"Episodio {enum if enum else ''}".strip()
            fpath = _get_episode_file_path(ep)
            if not fpath:
                continue
            plist.append({
                "series": target.get("titolo") or target.get("title") or "",
                "season": int(snum) if snum else None,
                "episode": int(enum) if enum else None,
                "title": etit,
                "path": fpath
            })

    if not plist:
        raise ValueError(f"Nessun episodio valido per '{series_name}'.")

    # start index se S/E puntuale
    start_index = 0
    if start_season is not None and start_episode is not None:
        for i, it in enumerate(plist):
            if it["season"] == int(start_season) and it["episode"] == int(start_episode):
                start_index = i
                break

    try:
        log(f"[chooser] richiesta='{series_name}' S{start_season}E{start_episode} id={series_id or '-'} → "
            f"scelto: {plist[0]['series']} (episodi={len(plist)})")
    except Exception:
        pass
    return plist, start_index

       
def build_playlist_from_file_in_catalog(catalog_path: str, by_file: str):
    norm_by_file = Path(by_file).resolve().as_posix()
    p = Path(catalog_path)
    if not p.exists():
        raise FileNotFoundError(f"Catalogo non trovato: {catalog_path}")

    data = json.loads(p.read_text(encoding="utf-8", errors="ignore"))
    data = _merge_catalog_lists(data)
    if not data:
        return ([{"title": Path(by_file).name, "series": "", "season": None, "episode": None, "path": by_file}], 0)

    found = False
    series_name = None
    series_obj = None

    for s in data:
        titolo = s.get("titolo") or s.get("title") or s.get("name") or ""
        for st in (s.get("stagioni") or s.get("seasons") or []):
            for ep in (st.get("episodi") or st.get("episodes") or []):
                fpath = _get_episode_file_path(ep)
                if not fpath:
                    continue
                if Path(fpath).resolve().as_posix().casefold() == norm_by_file.casefold():
                    found = True
                    series_name = titolo
                    series_obj = s
                    break
            if found:
                break
        if found:
            break

    if not found or not series_name:
        # Piano B: prova a trovare la serie per basename del file nel catalogo
        try:
            base_cf = Path(by_file).name.strip().casefold()
            best = None
            best_score = -1
            for s in data:
                score = 0
                # preferenza per cartella dominante che contiene il nome della serie
                try:
                    dom = _dominant_parent_dirname_of_series(s)
                    pref = Path(by_file).resolve().parent.name.strip().casefold()
                    if dom and pref and (pref in dom or dom in pref):
                        score += 2
                except Exception:
                    pass
                hit = False
                for st in (s.get("stagioni") or s.get("seasons") or []):
                    for ep in (st.get("episodi") or st.get("episodes") or []):
                        fpath = _get_episode_file_path(ep)
                        if not fpath:
                            continue
                        try:
                            if Path(fpath).name.strip().casefold() == base_cf:
                                hit = True
                                break
                        except Exception:
                            pass
                    if hit:
                        break
                if hit and score >= best_score:
                    best = s; best_score = score
            if best:
                # Seleziona SOLO la stagione del file aperto
                try:
                    target_season = None
                    for st in (best.get("stagioni") or best.get("seasons") or []):
                        for ep in (st.get("episodi") or st.get("episodes") or []):
                            fpath = _get_episode_file_path(ep)
                            if fpath and Path(fpath).name.strip().casefold() == base_cf:
                                target_season = int(st.get("numero") or st.get("number") or 0)
                                break
                        if target_season is not None:
                            break
                except Exception:
                    target_season = None

                if target_season is not None:
                    # Costruisci playlist filtrando gli episodi per quella stagione
                    episodi = []
                    for st in (best.get("stagioni") or best.get("seasons") or []):
                        try:
                            snum = int(st.get("numero") or st.get("number") or -1)
                        except Exception:
                            snum = -1
                        if snum != target_season:
                            continue
                        for ep in (st.get("episodi") or st.get("episodes") or []):
                            enum = ep.get("numero") or ep.get("number") or None
                            title = ep.get("titolo") or ep.get("title") or (f"Episodio {enum}" if enum else "Episodio")
                            fpath = _get_episode_file_path(ep)
                            if not fpath:
                                continue
                            episodi.append({
                                "series": best.get("titolo") or best.get("title") or "",
                                "season": target_season,
                                "episode": int(enum) if enum else None,
                                "title": title,
                                "path": fpath,
                            })
                    # Ordina per numero episodio
                    try:
                        episodi = sorted(episodi, key=lambda x: int(x.get("episode") or 0))
                    except Exception:
                        pass
                    plist = episodi
                else:
                    # fallback: tutta la serie
                    plist = _build_playlist_from_series_obj(best)
                # Individua start index cercando esatto path o basename
                start_index = 0
                norm_by_file_cf = Path(by_file).resolve().as_posix().casefold()
                base_cf = Path(by_file).name.strip().casefold()
                for i, it in enumerate(plist):
                    try:
                        p = Path(it.get("path",""))
                        if p.resolve().as_posix().casefold() == norm_by_file_cf or p.name.strip().casefold() == base_cf:
                            start_index = i
                            break
                    except Exception:
                        pass
                return plist, start_index
        except Exception:
            pass
        return ([{"title": Path(by_file).name, "series": "", "season": None, "episode": None, "path": by_file}], 0)

    # Cartella "preferita" per tie-break residuale
        # Usa la cartella della serie (due livelli sopra il file) solo per logging/tie-break residuale
    try:
        prefer_dirname = Path(by_file).resolve().parent.parent.name.strip().casefold()
    except Exception:
        prefer_dirname = None

    # ✅ NUOVO: costruisci la playlist direttamente dall'oggetto serie trovato
    plist = _build_playlist_from_series_obj(series_obj)

    if not plist:
        # Fallback estremo: se per qualche motivo la serie non ha episodi validi,
        # torna al vecchio comportamento e prova per nome (con tie-break).
        # Nota: qui puoi anche passare un eventuale series_id se vuoi.
        plist, _ = load_series_playlist(
            catalog_path,
            series_name,
            prefer_dirname=prefer_dirname
        )

    # Punta all'episodio esatto di ingresso
    norm_by_file_cf = Path(by_file).resolve().as_posix().casefold()
    start_index = 0
    for i, it in enumerate(plist):
        try:
            if Path(it["path"]).resolve().as_posix().casefold() == norm_by_file_cf:
                start_index = i
                break
        except Exception:
            pass

    return plist, start_index



# ---------------- VLC import (dopo prepare) ----------------
def import_vlc_or_die():
    global vlc
    try:
        import vlc  # noqa: F401
    except Exception as e:
        fatal("python-vlc non importabile.\nEsegui: pip install python-vlc\n\nDettagli:\n" + str(e))
    # rileggi il modulo
    import importlib
    vlc = importlib.import_module("vlc")
    try:
        ver = vlc.libvlc_get_version()
        log(f"libVLC version: {ver}")
    except Exception as e:
        log(f"[WARN] libvlc_get_version fallita: {e}")
    return vlc

# ---------------- UI helpers ----------------
from PySide6.QtGui import QPalette  # per coerenza, import qui

def style_round_button(btn: QToolButton, size=40):
    btn.setFixedSize(size, size)
    btn.setIconSize(QSize(size-16, size-16))
    btn.setToolButtonStyle(Qt.ToolButtonIconOnly)
    btn.setFocusPolicy(Qt.NoFocus)
    btn.setStyleSheet(f"""
        QToolButton {{
            border: 1px solid rgba(255,255,255,110);
            border-radius: {size//2}px;
            background: rgba(255,255,255,25);
        }}
        QToolButton:hover  {{ background: rgba(255,255,255,45); }}
        QToolButton:pressed{{ background: rgba(255,255,255,70); }}
    """)
    

def circular_seek_icon(direction: str = "fwd", size: int = 64, number_text: str = "10", color: QColor | None = None) -> QIcon:
    """Freccia circolare con numero al centro. direction: 'fwd' | 'back'."""
    if color is None:
        color = QColor(0, 0, 0)

    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    cx, cy = size / 2.0, size / 2.0
    margin = max(3, size * 0.12)
    r = (size / 2.0) - margin

    painter = QPainter(pm)
    painter.setRenderHint(QPainter.Antialiasing, True)

    pen = QPen(color); pen.setWidth(max(2, int(size * 0.06)))
    painter.setPen(pen); painter.setBrush(Qt.NoBrush)

    if direction == "fwd":
        start_deg, span_deg, tangent_sign = 45, -270, -1  # clockwise
    else:
        start_deg, span_deg, tangent_sign = 315, 270, +1  # counterclockwise

    rect = pm.rect().adjusted(int(cx - r), int(cy - r), -int(cx - r), -int(cy - r))
    painter.drawArc(rect, int(start_deg * 16), int(span_deg * 16))

    end_deg = start_deg + span_deg
    theta = math.radians(end_deg)
    ex = cx + r * math.cos(theta)
    ey = cy - r * math.sin(theta)

    tx = tangent_sign * (-math.sin(theta))
    ty = tangent_sign * ( math.cos(theta))
    tlen = max(1e-6, math.hypot(tx, ty)); tx /= tlen; ty /= tlen

    head_len = r * 0.35
    angle = math.radians(25)
    def rot(vx, vy, ang): return vx*math.cos(ang) - vy*math.sin(ang), vx*math.sin(ang) + vy*math.cos(ang)
    rx1, ry1 = rot(tx, ty, +angle)
    rx2, ry2 = rot(tx, ty, -angle)

    p0 = (ex, ey)
    p1 = (ex - rx1 * head_len, ey - ry1 * head_len)
    p2 = (ex - rx2 * head_len, ey - ry2 * head_len)

    painter.setBrush(color)
    poly = QPolygonF([QPointF(p0[0], p0[1]), QPointF(p1[0], p1[1]), QPointF(p2[0], p2[1])])
    painter.drawPolygon(poly)

    font = QFont(); font.setBold(True); font.setPointSize(max(8, int(size * 0.34)))
    painter.setFont(font); painter.setPen(color)
    painter.drawText(pm.rect(), Qt.AlignCenter, number_text)

    painter.end()
    return QIcon(pm)
    
class _VolInline(QWidget):
    """Indicatore volume triangolare stile VLC (inline).
       - Percentuale sopra la rampa
       - Rampa “wedge” con solo base + diagonale (niente bordo destro)
       - Click/drag/wheel per cambiare volume
    """
    valueChanged = Signal(int)

    def __init__(self, maxval=125, parent=None):
        super().__init__(parent)
        self._max = max(1, int(maxval))
        self._val = 0
        self._dragging = False
        # Colori tema (testo e linea contorno). Default: tema chiaro su sfondo chiaro
        self._text_color = QColor(34, 34, 34)
        self._line_color = QColor(110, 110, 110)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.setFixedHeight(40)          # spazio sufficiente per % sopra + rampa sotto
        self.setMouseTracking(True)

    # --- API ---
    def set_max(self, m: int):
        self._max = max(1, int(m))
        if self._val > self._max:
            self._val = self._max
        self.update()

    def set_value(self, v: int):
        v = max(0, min(int(v), self._max))
        if v != self._val:
            self._val = v
            self.update()

    def sizeHint(self):
        return QSize(80, 40)

    # --- input ---
    def _pos_to_value(self, x: float) -> int:
        x0 = 1
        bw = max(1, self.width() - 2)
        ratio = (float(x) - x0) / bw
        ratio = 0.0 if ratio < 0 else (1.0 if ratio > 1 else ratio)
        return int(round(ratio * self._max))

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._dragging = True
            val = self._pos_to_value(e.position().x())
            self.set_value(val); self.valueChanged.emit(self._val)
            e.accept(); return
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if self._dragging:
            val = self._pos_to_value(e.position().x())
            self.set_value(val); self.valueChanged.emit(self._val)
            e.accept(); return
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self._dragging:
            self._dragging = False
            e.accept(); return
        super().mouseReleaseEvent(e)

    def wheelEvent(self, e):
        dy = e.angleDelta().y()
        step = +2 if dy > 0 else -2
        self.set_value(self._val + step); self.valueChanged.emit(self._val)
        e.accept()

    # --- rendering ---
    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing, True)

        w, h = self.width(), self.height()
        x0 = 1
        bw = max(1, w - 2)

        # Misure testo
        fm = p.fontMetrics()
        text_h = fm.height()

        # --- Rampa centrata otticamente nel widget ---
        # Triangolo alto ~40-45% del widget (40px -> ~17px), con limiti min/max
        tri_h = min(18, max(12, int(h * 0.44)))
        tri_center = h // 2                  # centro del widget = centro dell'icona
        tri_top = tri_center - tri_h // 2    # posiziona la rampa intorno al centro
        tri_btm = tri_top + tri_h

        # Margine di sicurezza in basso
        if tri_btm > h - 2:
            diff = tri_btm - (h - 2)
            tri_btm -= diff; tri_top -= diff

        # Testo subito sopra la rampa (senza spostare la rampa)
        text_y = max(0, tri_top - text_h - 1)
        text_rect = QRect(x0, text_y, bw, text_h)
        p.setPen(self._text_color)
        p.drawText(text_rect, Qt.AlignLeft | Qt.AlignVCenter, f"{self._val}%")

        # Geometria rampa “wedge”
        tri = [QPointF(x0, tri_btm), QPointF(x0 + bw, tri_top), QPointF(x0 + bw, tri_btm)]
        path = QPainterPath(tri[0]); path.lineTo(tri[1]); path.lineTo(tri[2]); path.closeSubpath()

        ratio = 0.0 if self._max <= 0 else float(self._val) / float(self._max)
        fill_w = int(bw * max(0.0, min(1.0, ratio)))

        # Gradiente sx→dx
        grad = QLinearGradient(x0, 0, x0 + bw, 0)
        grad.setColorAt(0.00, QColor(30, 200, 30))
        grad.setColorAt(0.80, QColor(235, 200, 40))
        grad.setColorAt(1.00, QColor(235, 80, 30))

        p.save()
        p.setClipPath(path)
        p.fillRect(x0, tri_top, fill_w, tri_h, grad)
        p.restore()

        # Contorno “alla VLC”: base + diagonale
        p.setPen(QPen(self._line_color, 1))
        p.setBrush(Qt.NoBrush)
        p.drawLine(QPointF(x0, tri_btm), QPointF(x0 + bw, tri_btm))   # base
        p.drawLine(QPointF(x0, tri_btm), QPointF(x0 + bw, tri_top))   # diagonale
        p.end()

    # Tema: se "light_on_dark" è True, usa testo chiaro per fullscreen
    def set_theme(self, light_on_dark: bool):
        if light_on_dark:
            self._text_color = QColor(235, 235, 235)
            self._line_color = QColor(210, 210, 210)
        else:
            self._text_color = QColor(34, 34, 34)
            self._line_color = QColor(110, 110, 110)
        self.update()




def numbered_icon(base_icon: QIcon, number_text="10", app: QApplication | None = None) -> QIcon:
    if app is None: app = QApplication.instance()
    pm = base_icon.pixmap(64, 64)
    painter = QPainter(pm)
    font = QFont(app.font()); font.setPointSize(10); font.setBold(True)
    painter.setFont(font); painter.setPen(Qt.white)
    painter.drawText(pm.rect().adjusted(20, 28, -2, -2), Qt.AlignRight | Qt.AlignBottom, number_text)
    painter.end()
    return QIcon(pm)

def _tinted_icon(base_icon: QIcon, color: QColor, size: int = 44) -> QIcon:
    """Ritorna una versione tinta (monocromatica) dell'icona base con il colore dato.
    Utile per avere icone chiare su sfondo scuro in fullscreen.
    """
    try:
        pm = base_icon.pixmap(size, size)
        if pm.isNull():
            return base_icon
        tinted = QPixmap(pm.size())
        tinted.fill(Qt.transparent)
        p = QPainter(tinted)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.drawPixmap(0, 0, pm)
        p.setCompositionMode(QPainter.CompositionMode_SourceIn)
        p.fillRect(tinted.rect(), color)
        p.end()
        return QIcon(tinted)
    except Exception:
        return base_icon

# ---------------- Main Window ----------------
class MasFlixPlayer(QMainWindow):
    
    def __init__(self, playlist=None, start_index=0, title="MasFlix Player"):
        super().__init__()
        self._ov = None
        self._vol_hud = None
        self._vol_timer = None

        self.setWindowTitle(title)
        self.setMinimumSize(640, 360)
        self.playlist = playlist or []
        self.index = max(0, min(start_index, len(self.playlist)-1))
        self._is_dragging_slider = False
        self._drag_preview_ms = None  # tempo “in anteprima” mentre trascino
        self._autonext = True
        self._auto_extsubs = True
        self._cfg = self._load_cfg()
        # --- Regolazioni video: default + merge da config ---
        self._adj_enabled = bool(self._cfg.get("adj_enabled", True))
        # default neutri (100% = nessuna variazione; hue 0°)
        self._adj_vals = {
            "brightness": 100,
            "contrast":   100,
            "saturation": 100,
            "gamma":      100,
            "hue":          0,
        }
        self._adj_vals.update(self._cfg.get("adj_vals", {}))

        # --- Mixer/Equalizzatore audio (stile VLC) ---
        self._eq_enabled = bool(self._cfg.get("eq_enabled", False))
        # preamp e 10 bande in dB (-20 .. +20)
        
        # --- Volume amplification (stile VLC) ---
        self._volume_amplification = float(self._cfg.get("volume_amplification", 1.0))  # 1.0 = normale, 2.0 = 200%
        self._eq_preamp = float(self._cfg.get("eq_preamp", 0.0))
        self._eq_bands = list(self._cfg.get("eq_bands", [0.0]*10))
        if len(self._eq_bands) != 10:
            self._eq_bands = [0.0]*10
        self._eq_preset = self._cfg.get("eq_preset", "Personalizzato")

        self._watch_history = self._load_watch_history()
        self._ensure_watch_file_exists()
        self._resume_db = self._load_resume_db()
        self._open_history = self._load_open_history()  # lista di dict più recenti→più vecchi
        self._last_resume_save_ms = -1     # ultima posizione salvata
        self._resume_offer_ms = None       # ms proposti dal banner "Continua"
        self._cur_path = None              # path assoluto del file in riproduzione

        self._ending = False  # guard contro doppi eventi/rientri a fine episodio
        self._ended_fired = False  # evita doppi trigger a fine episodio
        self._manual_stop = False

        self._awake = False  # true quando stiamo inibendo lo spegnimento schermo

        # --- Riproduzione: velocità (+/-) ---
        self._rates = [0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 1.75, 2.0, 2.5, 3.0]
        self._rate_idx = self._rates.index(1.0)
        self._pending_rate = 1.0
                # --- Aspect Ratio ---
        self._aspect = "auto"  # 'auto' = rapporto della sorgente
        self._aspect_labels = {
            "auto": "Automatico (sorgente)",
            "16:9": "16:9",
            "4:3": "4:3",
            "21:9": "21:9",
            "16:10": "16:10",
            "1:1": "1:1",
        }


        # Estensioni video per drag&drop
        self._ext_video = {'.mp4', '.mkv', '.avi', '.mov', '.wmv', '.flv', '.m4v'}

        # Scorciatoie tastiera per velocità
        self._shortcut_minus = QShortcut(QKeySequence(Qt.Key_Minus), self)
        self._shortcut_minus.setContext(Qt.ApplicationShortcut)
        self._shortcut_minus.activated.connect(self.rate_down)

        self._shortcut_plus = QShortcut(QKeySequence(Qt.Key_Plus), self)
        self._shortcut_plus.setContext(Qt.ApplicationShortcut)
        self._shortcut_plus.activated.connect(self.rate_up)
       
                # --- Scrubbing live stile VLC ---
        self._scrub_live = True                 # Abilita lo scrubbing live
        self._pending_seek_ms = None            # Ultimo tempo richiesto durante il drag
        self._scrub_timer = QTimer(self)        # Throttling delle set_time()
        self._scrub_timer.setSingleShot(True)
        self._scrub_timer.setInterval(60)       # 60 ms = ~16 fps di aggiornamento; prova 40–80 se vuoi
        self._scrub_timer.timeout.connect(self._do_live_seek)

        # Nudge per aggiornare il frame quando il video è in pausa
        self._pause_nudge_timer = QTimer(self)
        self._pause_nudge_timer.setSingleShot(True)
        self._pause_nudge_timer.setInterval(40)  # micro-play 40 ms per forzare repaint da pausa

        # VLC init (con messaggi chiari)
        from PySide6.QtWidgets import QApplication as _QApp  # evita shadowing
        try:
            self._ensure_vlc_instance()
            # UI
            self._build_menu()
            self._build_ui()
            self._restore_cfg()

            # Nascondi cursore in finestra (idle su area video)
            self._idle_hide_timer = QTimer(self)
            self._idle_hide_timer.setSingleShot(True)
            self._idle_hide_timer.setInterval(1800)
            self._idle_hide_timer.timeout.connect(self._wnd_hide_cursor_if_idle)

            # Timer UI
            self.timer = QTimer(self)
            self.timer.setInterval(500)
            self.timer.timeout.connect(self.update_ui)

            # Drag/vol + dblclick
            self.setAcceptDrops(True)
            self.video_frame.installEventFilter(self)
            self.installEventFilter(self)
            if self.centralWidget():
                self.centralWidget().installEventFilter(self)

            # Spazio = Play/Pausa ovunque
            self._shortcut_space = QShortcut(QKeySequence(Qt.Key_Space), self)
            self._shortcut_space.setContext(Qt.ApplicationShortcut)
            self._shortcut_space.activated.connect(self.toggle_play)
            
            # Paracadute: Ctrl+Shift+M → esci da FS e ricrea overlay mouse
            self._shortcut_panic = QShortcut(QKeySequence("Ctrl+Shift+M"), self)
            self._shortcut_panic.setContext(Qt.ApplicationShortcut)
            def _panic():
                try:
                    if getattr(self, "_fs", False):
                        self._exit_fullscreen()
                except Exception:
                    pass
                self._revive_mouse_layer()
                self.statusBar().showMessage("Paracadute attivato: overlay ricreato", 2000)
            self._shortcut_panic.activated.connect(_panic)


            if self.playlist:
                self.play_current()
            else:
                self.statusBar().showMessage("Nessun file/playlist. Apri un file o usa i parametri.")

        except Exception as e:
            fatal("Impossibile inizializzare libVLC:\n\n" + ''.join(traceback.format_exception_only(type(e), e)))

    def _load_cfg(self):
        cfg_path = APP_DIR / "MF_Player.cfg.json"
        if cfg_path.exists():
            try: return json.loads(cfg_path.read_text(encoding="utf-8"))
            except Exception: return {}
        return {}

    def _save_cfg_now(self):
        cfg_path = APP_DIR / "MF_Player.cfg.json"
        cfg = {
            "volume": int(self.volume.value()),
            "autonext": bool(self._autonext),
            "autosubs": bool(self._auto_extsubs),
            "aspect": getattr(self, "_aspect", "auto"),
            "adj_enabled": bool(getattr(self, "_adj_enabled", True)),
            "adj_vals": dict(getattr(self, "_adj_vals", {})),
            # equalizer
            "eq_enabled": bool(getattr(self, "_eq_enabled", False)),
            "eq_preamp": float(getattr(self, "_eq_preamp", 0.0)),
            "eq_bands": list(getattr(self, "_eq_bands", [0.0]*10)),
            "eq_preset": getattr(self, "_eq_preset", "Personalizzato"),
            # volume amplification
            "volume_amplification": float(getattr(self, "_volume_amplification", 1.0)),

        }
        try:
            ba = self.saveGeometry()
            cfg["geometry"] = bytes(ba.toHex()).decode("ascii")
        except Exception:
            pass
        try:
            cfg_path.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
        except Exception:
            pass

    def _restore_cfg(self):
        if "volume" in self._cfg:
            v = max(0, min(self.volume.maximum(), int(self._cfg.get("volume", 90))))
            self.volume.setValue(v)
            if hasattr(self, "vol_bar"): 
                self.vol_bar.set_value(v)
            if hasattr(self, "lbl_vol"):
                self.lbl_vol.setText(f"{v}%")
                
        # --- Regolazioni immagine da cfg ---
        if "adj_enabled" in self._cfg or "adj_vals" in self._cfg:
            try:
                self._adj_enabled = bool(self._cfg.get("adj_enabled", True))
                self._adj_vals.update(self._cfg.get("adj_vals", {}))
            except Exception:
                pass
            # se il player esiste già, applica subito
            try:
                if getattr(self, "mediaplayer", None):
                    self._apply_video_adjustments()
            except Exception:
                pass

        # --- Equalizzatore da cfg ---
        try:
            self._eq_enabled = bool(self._cfg.get("eq_enabled", self._eq_enabled))
            self._eq_preamp = float(self._cfg.get("eq_preamp", self._eq_preamp))
            b = self._cfg.get("eq_bands")
            if isinstance(b, list) and len(b) == 10:
                self._eq_bands = [float(x) for x in b]
            self._eq_preset = self._cfg.get("eq_preset", self._eq_preset)
            if getattr(self, "mediaplayer", None):
                self._apply_equalizer()
        except Exception:
            pass


        if "autonext" in self._cfg:
            self._autonext = bool(self._cfg.get("autonext", True))
        if "autosubs" in self._cfg:
            self._auto_extsubs = bool(self._cfg.get("autosubs", True))
        geom_hex = self._cfg.get("geometry")
        if "aspect" in self._cfg:
            self._aspect = self._cfg.get("aspect", "auto")
            # allinea le spunte del menu se già costruito
            try:
                for act in self.m_aspect.actions():
                    act.setChecked(act.data() == self._aspect)
            except Exception:
                pass

        if geom_hex:
            try:
                ba = QByteArray.fromHex(geom_hex.encode("ascii"))
                self.restoreGeometry(ba)
            except Exception:
                pass
                
    def _load_watch_history(self) -> dict:
        try:
            if WATCH_PATH.exists():
                return json.loads(WATCH_PATH.read_text(encoding="utf-8"))
        except Exception:
            pass
        return {}

    def _save_watch_history(self):
        try:
            tmp = WATCH_PATH.with_suffix(".json.tmp")
            tmp.write_text(
                json.dumps(self._watch_history, indent=2, ensure_ascii=False),
                encoding="utf-8"
            )
            tmp.replace(WATCH_PATH)  # atomic on same FS
        except Exception as e:
            try: log(f"[WARN] _save_watch_history: {e}")
            except Exception: pass

            
    def _ensure_watch_file_exists(self):
        try:
            if not WATCH_PATH.exists():
                WATCH_PATH.write_text("{}", encoding="utf-8")
        except Exception as e:
            try: log(f"[WARN] _ensure_watch_file_exists: {e}")
            except Exception: pass


    def _norm_key(self, s: str) -> str:
        import re
        s = (s or "").strip().casefold()
        s = re.sub(r"[\s._-]+", " ", s)          # spazi/punti/underscore/meno → spazio singolo
        s = re.sub(r"\s+", " ", s)
        return s

    def _series_keys_for_item(self, it: dict) -> list[str]:
        # 1) Titolo serie (se presente)
        keys = []
        series = (it.get("series") or "").strip()
        if series:
            keys.append(self._norm_key(series))
        # 2) Nome cartella superiore del file
        try:
            folder = Path(it["path"]).resolve().parent.name
            if folder:
                keys.append(self._norm_key(folder))
        except Exception:
            pass
        # fallback
        if not keys:
            keys = ["(senza serie)"]
        # dedup
        out = []
        for k in keys:
            if k not in out:
                out.append(k)
        return out


    def _record_last_watched(self, it: dict):
        rec = {
            "series": it.get("series") or "",
            "season": it.get("season"),
            "episode": it.get("episode"),
            "title": it.get("title") or Path(it.get("path","")).name,
            "path": str(Path(it.get("path","")).resolve()),
            "saved_at": datetime.now().isoformat(timespec="seconds")
        }
        # salva sotto tutte le chiavi normalizzate (titolo e cartella)
        try:
            for k in self._series_keys_for_item(it):
                self._watch_history[k] = rec
            self._save_watch_history()
            try:
                key_for_msg = rec.get('series') or Path(rec['path']).resolve().parent.name
                self.statusBar().showMessage(f"Segnato ultimo visto: {key_for_msg} — {rec.get('title')}", 2500)
            except Exception:
                pass
        except Exception:
            pass


    def _goto_last_watched_series(self):
        from pathlib import Path
        from PySide6.QtWidgets import QMessageBox

        # 1) Controlli base
        if not getattr(self, "playlist", None):
            QMessageBox.information(self, "Nessuna playlist", "Apri una serie o una scaletta prima.")
            return
        if not isinstance(self.index, int) or not (0 <= self.index < len(self.playlist)):
            QMessageBox.information(self, "Nessuna selezione", "Seleziona un elemento della playlist prima.")
            return
        if not getattr(self, "_watch_history", None):
            QMessageBox.information(self, "Nessun segnalibro", "Non risultano episodi segnati come 'ultimo visto'.")
            return

        # 2) Chiavi candidate per identificare la serie corrente (titolo e/o cartella)
        cur = self.playlist[self.index]
        try:
            keys = self._series_keys_for_item(cur)  # richiede _norm_key / _series_keys_for_item
        except Exception:
            keys = []

        # 3) Recupera il record dallo storico usando tutte le chiavi candidate
        rec = None
        for k in keys:
            rec = self._watch_history.get(k)
            if rec:
                break

        # 4) Fallback: prova a confrontare normalizzando "series" e parent-folder presenti nello storico
        if not rec:
            try:
                want = set(keys)
                for _k, _rec in self._watch_history.items():
                    if not _rec:
                        continue
                    # match su titolo serie normalizzato
                    try:
                        nk = self._norm_key(_rec.get("series") or "")
                        if nk and nk in want:
                            rec = _rec
                            break
                    except Exception:
                        pass
                    # match su nome cartella del path normalizzato
                    try:
                        pf = Path((_rec or {}).get("path", "")).resolve().parent.name
                        if pf and self._norm_key(pf) in want:
                            rec = _rec
                            break
                    except Exception:
                        pass
            except Exception:
                pass

        if not rec:
            QMessageBox.information(self, "Nessun segnalibro", "Nessun episodio segnato per questa serie.")
            return

        # 5) Prova a trovare nella playlist corrente lo stesso file (percorso esatto)
        try:
            rec_path = Path(rec.get("path", "")).resolve()
        except Exception:
            rec_path = None

        target_index = -1
        if rec_path:
            try:
                for i, it in enumerate(self.playlist):
                    try:
                        if Path(it.get("path", "")).resolve() == rec_path:
                            target_index = i
                            break
                    except Exception:
                        continue
            except Exception:
                pass

        # 6) Se il path identico non è in scaletta, prova per Stagione/Episodio
        if target_index < 0:
            r_s = rec.get("season")
            r_e = rec.get("episode")
            if r_s is not None and r_e is not None:
                try:
                    for i, it in enumerate(self.playlist):
                        if it.get("season") == r_s and it.get("episode") == r_e:
                            target_index = i
                            break
                except Exception:
                    pass

        # 7) Se ancora niente, avvisa che l’episodio non è nella scaletta attuale
        if target_index < 0:
            QMessageBox.information(
                self,
                "Episodio non in scaletta",
                "L'ultimo episodio visto di questa serie non è presente nella playlist corrente.\n"
                "Apri la playlist completa della serie e riprova."
            )
            return

        # 8) Salta all’elemento trovato e riproduci
        try:
            self.index = target_index
            # usa la funzione reale del player
            self.play_current()           # <— questa è l’unica chiamata corretta
        except Exception:
            QMessageBox.information(self, "Errore", "Impossibile aprire l'ultimo episodio visto in questa playlist.")

    # ====== Supporto CRONOLOGIA ======
    def _load_open_history(self) -> list[dict]:
        try:
            if OPEN_HISTORY_PATH.exists():
                data = json.loads(OPEN_HISTORY_PATH.read_text(encoding="utf-8"))
                if isinstance(data, list):
                    return data[:50]
        except Exception:
            pass
        return []

    def _save_open_history(self):
        try:
            tmp = OPEN_HISTORY_PATH.with_suffix(".json.tmp")
            tmp.write_text(json.dumps(self._open_history[:50], indent=2, ensure_ascii=False), encoding="utf-8")
            tmp.replace(OPEN_HISTORY_PATH)
        except Exception:
            pass

    def _push_open_history(self, item: dict):
        """
        Inserisce l'elemento corrente in testa alla cronologia:
        - deduplica per path assoluto
        - conserva al massimo 50 voci
        """
        try:
            path = str(Path(item.get("path","")).resolve())
            rec = {
                "path": path,
                "title": item.get("title") or Path(path).name,
                "series": item.get("series") or "",
                "season": item.get("season"),
                "episode": item.get("episode"),
                "opened_at": datetime.now().isoformat(timespec="seconds")
            }
            # rimuovi eventuali voci con lo stesso path
            self._open_history = [r for r in (self._open_history or []) if str(Path(r.get("path","")).resolve()) != path]
            # inserisci in testa e tronca
            self._open_history.insert(0, rec)
            if len(self._open_history) > 50:
                self._open_history = self._open_history[:50]
            self._save_open_history()
        except Exception:
            pass

    def _clear_history(self):
        try:
            self._open_history = []
            self._save_open_history()
            try:
                self.statusBar().showMessage("Cronologia svuotata", 1500)
            except Exception:
                pass
        except Exception:
            pass

    def _open_history_by_index(self, idx: int):
        try:
            if not (self._open_history and 0 <= idx < len(self._open_history)):
                return
            rec = self._open_history[idx]
            path = rec.get("path") or ""
            p = Path(path)
            if not p.exists():
                QMessageBox.information(self, "File mancante", f"Il file non esiste più:\n{path}")
                return
            # Ricostruisci la playlist completa della stagione partendo dal file, usando il catalogo
            series = rec.get("series") or ""
            season = rec.get("season")
            episode = rec.get("episode")
            catalog = None
            # Cerca il catalogo in più posizioni: cartella app (PyInstaller), cwd (MasFlix), parent
            try:
                candidates = []
                try:
                    candidates.append(APP_DIR / "catalogo_serie.json")
                except Exception:
                    pass
                try:
                    from pathlib import Path as _P
                    candidates.append(_P.cwd() / "catalogo_serie.json")
                except Exception:
                    pass
                try:
                    candidates.append((APP_DIR.parent if hasattr(APP_DIR, 'parent') else None) / "catalogo_serie.json")
                except Exception:
                    pass
                for c in candidates:
                    try:
                        if c and c.exists():
                            catalog = str(c)
                            break
                    except Exception:
                        continue
            except Exception:
                pass
            if catalog:
                try:
                    # Metodo più robusto: costruisci la playlist IDENTICA a quella serie individuando dal file
                    plist, start_idx = build_playlist_from_file_in_catalog(catalog, path)
                    if plist:
                        self.playlist = plist; self.index = start_idx
                        self.play_current()
                        return
                except Exception:
                    pass
            # Piano B: carica per nome serie (se presente) e posizionati su S/E
            if catalog and series:
                try:
                    plist, start_idx = load_series_playlist(
                        catalog, series,
                        start_season=season, start_episode=episode,
                        prefer_dirname=Path(path).resolve().parent.name.casefold()
                    )
                    if plist:
                        self.playlist = plist; self.index = start_idx
                        self.play_current()
                        return
                except Exception:
                    pass
            # Fallback: solo file corrente
            self.playlist = [{"title": rec.get("title") or p.name, "series": series, "season": season, "episode": episode, "path": str(p)}]
            self.index = 0; self.play_current()
        except Exception:
            pass

    def _show_history_dialog(self):
        dlg = QDialog(self)
        dlg.setWindowTitle("Cronologia")
        dlg.setModal(True)
        v = QVBoxLayout(dlg)
        lst = QListWidget(dlg)
        lst.setSelectionMode(QAbstractItemView.SingleSelection)
        v.addWidget(lst)

        # Popola lista (max 50)
        items = self._open_history or []
        for rec in items[:50]:
            title = rec.get("title") or Path(rec.get("path","")).name
            series = rec.get("series") or ""
            se = []
            if rec.get("season") is not None:  se.append(f"S{int(rec['season'])}")
            if rec.get("episode") is not None: se.append(f"E{int(rec['episode'])}")
            se_txt = " ".join(se)
            label = " — ".join([p for p in [title, series, se_txt] if p])
            it = QListWidgetItem(label)
            it.setData(Qt.UserRole, rec)
            lst.addItem(it)

        # Bottoni
        hb = QHBoxLayout()
        btn_open = QPushButton("Apri")
        btn_del  = QPushButton("Rimuovi")
        btn_clr  = QPushButton("Svuota tutto")
        btn_close= QPushButton("Chiudi")
        hb.addWidget(btn_open); hb.addWidget(btn_del); hb.addWidget(btn_clr); hb.addStretch(1); hb.addWidget(btn_close)
        v.addLayout(hb)

        def do_open():
            it = lst.currentItem()
            if not it: return
            rec = it.data(Qt.UserRole)
            if not rec: return
            path = rec.get("path") or ""
            p = Path(path)
            if not p.exists():
                QMessageBox.information(self, "File mancante", f"Il file non esiste più:\n{path}")
                return
            self.playlist = [{
                "title": rec.get("title") or p.name,
                "series": rec.get("series") or "",
                "season": rec.get("season"),
                "episode": rec.get("episode"),
                "path": str(p)
            }]
            self.index = 0
            self.play_current()
            dlg.accept()

        def do_remove():
            it = lst.currentItem()
            if not it: return
            rec = it.data(Qt.UserRole) or {}
            path = str(Path(rec.get("path","")).resolve())
            # filtra dall’elenco interno
            self._open_history = [r for r in (self._open_history or []) if str(Path(r.get("path","")).resolve()) != path]
            self._save_open_history()
            lst.takeItem(lst.currentRow())

        def do_clear():
            self._open_history = []
            self._save_open_history()
            lst.clear()

        btn_open.clicked.connect(do_open)
        btn_del.clicked.connect(do_remove)
        btn_clr.clicked.connect(do_clear)
        btn_close.clicked.connect(dlg.reject)

        def dbl(_):
            do_open()
        lst.itemDoubleClicked.connect(dbl)

        dlg.resize(720, 420)
        dlg.exec()
    # ====== /Supporto CRONOLOGIA ======


    def _inhibit_sleep(self, enable: bool):
        """
        Previene lo spegnimento del monitor e lo sleep di sistema su Windows
        mentre il video è in riproduzione. NOP su altri OS.
        """
        try:
            if os.name != "nt":
                return
            import ctypes
            ES_CONTINUOUS       = 0x80000000
            ES_SYSTEM_REQUIRED  = 0x00000001
            ES_DISPLAY_REQUIRED = 0x00000002
            if enable:
                if not getattr(self, "_awake", False):
                    ctypes.windll.kernel32.SetThreadExecutionState(
                        ES_CONTINUOUS | ES_SYSTEM_REQUIRED | ES_DISPLAY_REQUIRED
                    )
                    self._awake = True
            else:
                if getattr(self, "_awake", False):
                    ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS)
                    self._awake = False
        except Exception as e:
            try:
                log(f"[WARN] _inhibit_sleep: {e}")
            except Exception:
                pass
    
    # -------- Velocità di riproduzione --------
    def _apply_rate(self, rate: float):
        self._pending_rate = float(rate)
        try:
            if getattr(self, "mediaplayer", None):
                self.mediaplayer.set_rate(self._pending_rate)
                self.statusBar().showMessage(f"Velocità {self._pending_rate:.2f}x", 1500)
                # OSD velocità a video
                try:
                    self._show_rate_hint(f"{self._pending_rate:.2f}×")
                except Exception:
                    pass
        except Exception:
            pass


    def rate_up(self):
        try:
            self._rate_idx = min(len(self._rates) - 1, self._rate_idx + 1)
            self._apply_rate(self._rates[self._rate_idx])
        except Exception:
            pass

    def rate_down(self):
        try:
            self._rate_idx = max(0, self._rate_idx - 1)
            self._apply_rate(self._rates[self._rate_idx])
        except Exception:
            pass
            
    def _apply_video_adjustments(self):
        """Applica le regolazioni immagine al mediaplayer corrente."""
        try:
            if not getattr(self, "mediaplayer", None):
                return
            import vlc as _vlc
            # Abilita/Disabilita blocco regolazioni
            self.mediaplayer.video_set_adjust_int(_vlc.VideoAdjustOption.Enable, 1 if self._adj_enabled else 0)
            if not self._adj_enabled:
                return
            # mapping % → float
            b = float(self._adj_vals.get("brightness", 100)) / 100.0
            c = float(self._adj_vals.get("contrast",   100)) / 100.0
            s = float(self._adj_vals.get("saturation", 100)) / 100.0
            g = float(self._adj_vals.get("gamma",      100)) / 100.0
            h = int(self._adj_vals.get("hue", 0))  # 0..360

            # Limiti sensati per libVLC
            self.mediaplayer.video_set_adjust_float(_vlc.VideoAdjustOption.Brightness, max(0.0,  min(2.0,  b)))
            self.mediaplayer.video_set_adjust_float(_vlc.VideoAdjustOption.Contrast,   max(0.0,  min(2.0,  c)))
            self.mediaplayer.video_set_adjust_float(_vlc.VideoAdjustOption.Saturation, max(0.0,  min(3.0,  s)))
            self.mediaplayer.video_set_adjust_float(_vlc.VideoAdjustOption.Gamma,      max(0.01, min(10.0, g)))
            self.mediaplayer.video_set_adjust_int  (_vlc.VideoAdjustOption.Hue,        max(0,    min(360,  h)))
        except Exception:
            pass



    def _apply_equalizer(self):
        """Applica l'equalizzatore audio (libVLC AudioEqualizer)."""
        try:
            if not getattr(self, "mediaplayer", None):
                return
            import vlc as _vlc
            if not self._eq_enabled:
                # Disattiva equalizzatore
                try:
                    self.mediaplayer.set_equalizer(None)
                except Exception:
                    pass
                return

            # Crea e configura un equalizzatore con preamp e 10 bande
            try:
                eq = _vlc.AudioEqualizer()
            except Exception:
                eq = None
            if not eq:
                return
            try:
                eq.set_preamp(float(self._eq_preamp))
            except Exception:
                pass
            try:
                for i, val in enumerate(self._eq_bands[:10]):
                    eq.set_amp_at_index(float(val), i)
            except Exception:
                pass
            try:
                self.mediaplayer.set_equalizer(eq)
            except Exception:
                pass
        except Exception:
            pass

    def _apply_aspect_current(self):
        """Applica il rapporto d'aspetto scelto al player corrente."""
        try:
            # 0 = auto-fit della finestra; lo lasciamo sempre
            self.mediaplayer.video_set_scale(0.0)
        except Exception:
            pass
        try:
            ar = None if getattr(self, "_aspect", "auto") == "auto" else str(self._aspect)
            # None = reset automatico per libVLC
            self.mediaplayer.video_set_aspect_ratio(ar)
            from PySide6.QtCore import QTimer
            QTimer.singleShot(50, self._place_overlay)
            QTimer.singleShot(100, self._raise_overlay)

        except Exception:
            pass

    # ==== Funzioni in stile VLC =====
    def _cycle_audio_track(self, direction: int):
        try:
            desc = self.mediaplayer.audio_get_track_description() or []
            items = []
            for d in desc:
                try: items.append(int(d[0]))
                except Exception: items.append(int(getattr(d, "id", -1)))
            if not items:
                return
            cur = int(self.mediaplayer.audio_get_track())
            if cur not in items:
                cur = items[0]
            idx = items.index(cur)
            idx = (idx + (1 if direction > 0 else -1)) % len(items)
            self.mediaplayer.audio_set_track(int(items[idx]))
        except Exception:
            pass

    def _cycle_sub_track(self, direction: int):
        try:
            desc = self.mediaplayer.video_get_spu_description() or []
            items = []
            for s in desc:
                try: items.append(int(s[0]))
                except Exception: items.append(int(getattr(s, "id", -1)))
            if not items:
                return
            cur = int(self.mediaplayer.video_get_spu())
            if cur not in items:
                cur = items[0]
            idx = items.index(cur)
            idx = (idx + (1 if direction > 0 else -1)) % len(items)
            self.mediaplayer.video_set_spu(int(items[idx]))
        except Exception:
            pass

    def _adjust_audio_delay(self, delta_ms: int | None):
        try:
            if delta_ms is None:
                self.mediaplayer.audio_set_delay(0)
            else:
                cur = int(self.mediaplayer.audio_get_delay() or 0)
                self.mediaplayer.audio_set_delay(int(cur + delta_ms))
        except Exception:
            pass

    def _adjust_sub_delay(self, delta_ms: int | None):
        try:
            if delta_ms is None:
                self.mediaplayer.video_set_spu_delay(0)
            else:
                cur = int(self.mediaplayer.video_get_spu_delay() or 0)
                self.mediaplayer.video_set_spu_delay(int(cur + delta_ms))
        except Exception:
            pass

    def _take_snapshot(self):
        try:
            from pathlib import Path
            try:
                # Usa la cartella Immagini di sistema e sottocartella "MasFlix Screenshot"
                from PySide6.QtCore import QStandardPaths
                pics = QStandardPaths.writableLocation(QStandardPaths.PicturesLocation)
                base_dir = Path(pics) if pics else (Path.home() / "Pictures")
            except Exception:
                base_dir = Path.home() / "Pictures"
            out_dir = base_dir / "MasFlix Screenshot"
            out_dir.mkdir(parents=True, exist_ok=True)
            fn = out_dir / ("snapshot_" + datetime.now().strftime("%Y%m%d_%H%M%S") + ".png")
            self.mediaplayer.video_take_snapshot(0, str(fn), 0, 0)
            try: self.statusBar().showMessage(f"Cattura salvata in {fn}", 2500)
            except Exception: pass
        except Exception:
            pass

    def _choose_aspect(self, key: str):
        """Handler dal menù: salva, applica e sincronizza le spunte."""
        self._aspect = key
        self._apply_aspect_current()
        # Spunte del menu in alto
        try:
            for act in self.m_aspect.actions():
                act.setChecked(act.data() == key)
        except Exception:
            pass
        # Messaggio di servizio
        try:
            lab = self._aspect_labels.get(key, key)
            self.statusBar().showMessage(f"Rapporto d'aspetto: {lab}", 1500)
        except Exception:
            pass


    def toggle_fullscreen(self):
            """Alterna tra finestra e vero fullscreen con controlli auto-hide."""
            if getattr(self, "_fs", False):
                self._exit_fullscreen()
            else:
                self._enter_fullscreen()


    def _ensure_vlc_instance(self):
        log("Creazione istanza libVLC…")
        self.instance = vlc.Instance("--no-video-title-show", "--sub-autodetect-file", "--quiet")
        self.mediaplayer = self.instance.media_player_new()
        em = self.mediaplayer.event_manager()
        em.event_attach(vlc.EventType.MediaPlayerEndReached, self._on_end_reached)
        em.event_attach(vlc.EventType.MediaPlayerPlaying, self._on_playing)
        log("Istanza libVLC OK.")
        
    def _recreate_player(self):
        """Chiude e ricrea il media player, riagganciando eventi e re-embeddando l'hwnd."""
        try:
            if getattr(self, "mediaplayer", None):
                try: 
                    self.mediaplayer.stop()
                except Exception: 
                    pass
                try:
                    self.mediaplayer.release()
                except Exception:
                    pass
        except Exception:
            pass

        self.mediaplayer = self.instance.media_player_new()
        em = self.mediaplayer.event_manager()
        em.event_attach(vlc.EventType.MediaPlayerEndReached, self._on_end_reached)
        em.event_attach(vlc.EventType.MediaPlayerPlaying, self._on_playing)
        self._embed_video()
        # ripristina il volume corrente
        try:
            self.mediaplayer.audio_set_volume(int(self.volume.value()))
            # Riporta anche le regolazioni immagine sul nuovo mediaplayer
        except Exception:
            pass
            
        try:
            self._apply_video_adjustments()
        except Exception:
            pass
        try:
            self._apply_equalizer()
        except Exception:
            pass

     

        
    def _raise_overlay(self):
        try:
            if hasattr(self, "_ov") and self._ov and self.video_frame.isVisible():
                tl = self.video_frame.mapToGlobal(self.video_frame.rect().topLeft())
                self._ov.setGeometry(tl.x(), tl.y(), self.video_frame.width(), self.video_frame.height())
                # assicura topmost e visibile
                self._ov.setWindowFlag(Qt.WindowStaysOnTopHint, True)
                self._ov.show()
                self._ov.raise_()
        except Exception as e:
            log(f"[WARN] raise overlay: {e}")

            
    def _place_overlay(self):
        try:
            if hasattr(self, "_ov") and self._ov and self.video_frame.isVisible():
                tl = self.video_frame.mapToGlobal(self.video_frame.rect().topLeft())
                self._ov.setGeometry(tl.x(), tl.y(), self.video_frame.width(), self.video_frame.height())
                self._ov.raise_()
                self._ov.show()
        except Exception as e:
            log(f"[WARN] place overlay: {e}")
            
    def _revive_mouse_layer(self):
        """Ricrea l'overlay dei click/drag se dovesse perdere eventi (paracadute)."""
        try:
            if hasattr(self, "_ov") and self._ov:
                self._ov.hide()
                self._ov.deleteLater()
        except Exception:
            pass
        # ricrea l'overlay con gli stessi callback
        try:
            self._ov = _TopOverlay(
                self.video_frame,
                on_dbl=self.toggle_fullscreen,
                on_ctx=self._show_context_menu,
                on_move=self._on_overlay_mouse_move,
                on_wheel=self.change_volume,
                on_click=self.toggle_play
            )
            self._ov.setAttribute(Qt.WA_TransparentForMouseEvents, False)
            self._place_overlay()
            self._raise_overlay()
        except Exception:
            pass

            
            
    def _overlay_should_be_visible(self) -> bool:
        try:
            # Visibile solo se: finestra visibile, non minimizzata, ATTIVA, e frame video visibile
            return (
                self.isVisible()
                and not (self.windowState() & Qt.WindowMinimized)
                and self.isActiveWindow()
                and self.video_frame.isVisible()
            )
        except Exception:
            return False
            
    def _set_overlay_passthrough(self, enabled: bool):
        try:
            if hasattr(self, "_ov") and self._ov:
                self._ov.setAttribute(Qt.WA_TransparentForMouseEvents, enabled)
        except Exception:
            pass




    def _sync_overlay_visibility(self):
        """Mostra/nasconde/posiziona l'overlay solo quando serve,
        così non 'blocca' click sotto l'area del player se il player non è attivo/minimizzato."""
        try:
            if not hasattr(self, "_ov") or not self._ov:
                return
            if self._overlay_should_be_visible():
                tl = self.video_frame.mapToGlobal(self.video_frame.rect().topLeft())
                self._ov.setGeometry(tl.x(), tl.y(), self.video_frame.width(), self.video_frame.height())
                self._ov.show()
                self._ov.raise_()
            else:
                self._ov.hide()
        except Exception as e:
            log(f"[WARN] _sync_overlay_visibility: {e}")

    def _overlay_keepalive_tick(self):
        try:
            if not hasattr(self, "_ov") or not self._ov:
                return
            if self._overlay_should_be_visible():
                # Siamo attivi → l’overlay può ricevere click
                self._set_overlay_passthrough(False)
                self._place_overlay()
                self._raise_overlay()
            else:
                # Non attivi → nessuna interferenza
                self._set_overlay_passthrough(True)
                self._ov.hide()
        except Exception:
            pass


    def closeEvent(self, e):
        try:
            self._inhibit_sleep(False)
        except Exception:
            pass
        try:
            if hasattr(self, "_ov") and self._ov:
                self._ov.hide()
                self._ov.deleteLater()
        except Exception:
            pass
        super().closeEvent(e)
        
    def _open_adjust_dialog(self):
        dlg = QDialog(self)
        dlg.setWindowTitle("Regolazioni immagine")
        lay = QVBoxLayout(dlg)

        form = QFormLayout()
        lay.addLayout(form)

        def make_slider(cur, minimum, maximum, step=1):
            sl = QSlider(Qt.Horizontal, dlg)
            sl.setMinimum(minimum); sl.setMaximum(maximum)
            sl.setSingleStep(step); sl.setPageStep(step*5)
            sl.setValue(cur)
            return sl

        chk = QCheckBox("Abilita regolazioni")
        chk.setChecked(self._adj_enabled)
        lay.addWidget(chk)

        s_bri = make_slider(self._adj_vals.get("brightness", 100), 0, 200)
        s_con = make_slider(self._adj_vals.get("contrast",   100), 0, 200)
        s_sat = make_slider(self._adj_vals.get("saturation", 100), 0, 300)
        s_gam = make_slider(self._adj_vals.get("gamma",      100), 0, 200)
        s_hue = make_slider(self._adj_vals.get("hue",          0), 0, 360)

        form.addRow("Luminosità (0–200%)", s_bri)
        form.addRow("Contrasto (0–200%)",   s_con)
        form.addRow("Saturazione (0–300%)", s_sat)
        form.addRow("Gamma (0–200%)",       s_gam)
        form.addRow("Tinta/Hue (0–360°)",   s_hue)

        btns = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        btn_reset = btns.addButton("Reset", QDialogButtonBox.ResetRole)
        lay.addWidget(btns)

        def apply_live():
            self._adj_enabled = chk.isChecked()
            self._adj_vals["brightness"] = s_bri.value()
            self._adj_vals["contrast"]   = s_con.value()
            self._adj_vals["saturation"] = s_sat.value()
            self._adj_vals["gamma"]      = s_gam.value()
            self._adj_vals["hue"]        = s_hue.value()
            self._apply_video_adjustments()

        for sl in (s_bri, s_con, s_sat, s_gam, s_hue):
            sl.valueChanged.connect(apply_live)
        chk.toggled.connect(apply_live)

        def reset_vals():
            chk.setChecked(True)
            s_bri.setValue(100); s_con.setValue(100); s_sat.setValue(100); s_gam.setValue(100); s_hue.setValue(0)
            apply_live()

        btn_reset.clicked.connect(reset_vals)
        btns.accepted.connect(lambda: (apply_live(), dlg.accept()))
        btns.rejected.connect(dlg.reject)

        dlg.exec()
        try:
            self._save_cfg_now()
        except Exception:
            pass



    def _open_audio_mixer_dialog(self):
        """Dialogo Mixer/Equalizzatore stile VLC (preamp + 10 bande)."""
        dlg = QDialog(self)
        dlg.setWindowTitle("Mixer audio")
        v = QVBoxLayout(dlg)

        # Stato attivo
        chk_enable = QCheckBox("Abilita equalizzatore")
        chk_enable.setChecked(bool(getattr(self, "_eq_enabled", False)))
        v.addWidget(chk_enable)

        # Preset
        top = QHBoxLayout()
        lblp = QLabel("Preimpostazione")
        from PySide6.QtWidgets import QComboBox
        cmb = QComboBox(dlg)
        presets : dict[str, list[float]] = {
            "Flat":             [0,0,0,0,0,0,0,0,0,0],
            "Bass":             [6,5,4,2,0,-1,-2,-2,-2,-2],
            "Pop":              [-1,2,4,5,3,0,-1,-1,0,0],
            "Rock":             [5,3,1,0,1,3,4,4,3,2],
            "Classical":        [4,3,2,0,0,1,2,2,3,4],
            "Dance":            [5,4,2,0,1,3,4,3,2,1],
            "Personalizzato":   list(getattr(self, "_eq_bands", [0]*10)),
        }
        for name in presets.keys():
            cmb.addItem(name)
        # selezione iniziale
        try:
            idx = max(0, list(presets.keys()).index(getattr(self, "_eq_preset", "Personalizzato")))
        except Exception:
            idx = 0
        cmb.setCurrentIndex(idx)
        top.addWidget(lblp); top.addWidget(cmb, 1)
        v.addLayout(top)

        # Preamp
        pre_row = QHBoxLayout()
        pre_row.addWidget(QLabel("Preamplificazione"))
        s_pre = QSlider(Qt.Horizontal, dlg)
        s_pre.setMinimum(-20); s_pre.setMaximum(20); s_pre.setSingleStep(1); s_pre.setPageStep(2)
        s_pre.setValue(int(round(float(getattr(self, "_eq_preamp", 0.0)))))
        lbl_pre = QLabel(f"{s_pre.value()} dB")
        pre_row.addWidget(s_pre, 1); pre_row.addWidget(lbl_pre)
        v.addLayout(pre_row)

        # 10 bande verticali
        freq_labels = ["60 Hz","170 Hz","310 Hz","600 Hz","1 kHz","3 kHz","6 kHz","12 kHz","14 kHz","16 kHz"]
        cur_vals = list(getattr(self, "_eq_bands", [0.0]*10))
        band_sliders : list[QSlider] = []
        grid = QHBoxLayout()
        for i in range(10):
            col = QVBoxLayout()
            sl = QSlider(Qt.Vertical, dlg)
            sl.setMinimum(-20); sl.setMaximum(20); sl.setSingleStep(1); sl.setPageStep(2)
            try:
                sl.setValue(int(round(float(cur_vals[i]))))
            except Exception:
                sl.setValue(0)
            lab = QLabel(freq_labels[i])
            lab.setAlignment(Qt.AlignHCenter)
            col.addWidget(sl, 1); col.addWidget(lab)
            grid.addLayout(col)
            band_sliders.append(sl)
        v.addLayout(grid)

        # Bottoni
        btns = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        btn_reset = btns.addButton("Reset", QDialogButtonBox.ResetRole)
        v.addWidget(btns)

        # Handlers live
        def apply_live():
            self._eq_enabled = chk_enable.isChecked()
            self._eq_preamp = float(s_pre.value())
            self._eq_bands = [float(s.value()) for s in band_sliders]
            self._eq_preset = cmb.currentText()
            self._apply_equalizer()
        def sync_labels():
            lbl_pre.setText(f"{s_pre.value()} dB")
        s_pre.valueChanged.connect(lambda _: (sync_labels(), apply_live()))
        chk_enable.toggled.connect(lambda _: apply_live())
        for s in band_sliders:
            s.valueChanged.connect(lambda _=None: apply_live())

        def on_preset_changed():
            name = cmb.currentText()
            vals = presets.get(name)
            if vals is None:
                return
            for i, s in enumerate(band_sliders):
                try:
                    s.blockSignals(True)
                    s.setValue(int(round(float(vals[i]))))
                finally:
                    s.blockSignals(False)
            apply_live()
        cmb.currentTextChanged.connect(lambda _=None: on_preset_changed())

        def do_reset():
            chk_enable.setChecked(False)
            s_pre.setValue(0)
            for s in band_sliders:
                s.setValue(0)
            cmb.setCurrentText("Flat")
            apply_live()

        btn_reset.clicked.connect(do_reset)
        btns.accepted.connect(lambda: (apply_live(), dlg.accept(), self._save_cfg_now()))
        btns.rejected.connect(dlg.reject)

        dlg.resize(520, 360)
        dlg.exec()

    # -------- Menù --------
    def _build_menu(self):
        mb = self.menuBar()

        m_file = mb.addMenu("File")
        self.act_open = QAction("Apri file…", self);         self.act_open.triggered.connect(self.open_file_dialog)
        self.act_sub  = QAction("Carica sottotitoli…", self); self.act_sub.triggered.connect(self.load_external_subs)
        self.act_exit = QAction("Esci", self);               self.act_exit.triggered.connect(self.close)
        m_file.addActions([self.act_open, self.act_sub]); m_file.addSeparator(); m_file.addAction(self.act_exit)

        self.m_play = mb.addMenu("Riproduzione")
        self.act_prev_ep = QAction("Episodio precedente", self); self.act_prev_ep.triggered.connect(self.prev_track)
        self.act_back10  = QAction("Indietro 10s", self);        self.act_back10.triggered.connect(lambda: self.jump_ms(-10000))
        self.act_play    = QAction("Play/Pausa", self);          self.act_play.triggered.connect(self.toggle_play)
        self.act_stop    = QAction("Stop", self);                self.act_stop.triggered.connect(self.stop)
        self.act_fwd10   = QAction("Avanti 10s", self);          self.act_fwd10.triggered.connect(lambda: self.jump_ms(10000))
        self.act_next_ep = QAction("Episodio successivo", self); self.act_next_ep.triggered.connect(self.next_track)
        self.act_autonext = QAction("Autoplay episodio successivo", self, checkable=True); self.act_autonext.setChecked(True)
        self.act_autonext.toggled.connect(lambda v: setattr(self, "_autonext", bool(v)))
        self.m_play.addActions([self.act_prev_ep, self.act_back10, self.act_play, self.act_stop, self.act_fwd10, self.act_next_ep])
        self.m_play.addSeparator(); self.m_play.addAction(self.act_autonext)
        # — Ultimo visto (serie) —
        self.act_goto_last = QAction("Vai all'ultimo visto (serie)", self)
        self.act_goto_last.setShortcut(QKeySequence("Ctrl+R"))
        self.act_goto_last.setShortcutContext(Qt.ApplicationShortcut)
        self.act_goto_last.triggered.connect(self._goto_last_watched_series)
        self.m_play.addSeparator()
        self.m_play.addAction(self.act_goto_last)


        self.m_tracks = mb.addMenu("Tracce")
        self.act_auto_extsubs = QAction("Carica automaticamente SUB esterni", self, checkable=True)
        self.act_auto_extsubs.setChecked(True)
        self.act_auto_extsubs.toggled.connect(lambda v: setattr(self, "_auto_extsubs", bool(v)))
        self.menu_audio = QMenu("Audio", self.m_tracks)
        self.menu_subs  = QMenu("Sottotitoli", self.m_tracks)
        self.m_tracks.addMenu(self.menu_audio); self.m_tracks.addMenu(self.menu_subs)
        self.m_tracks.addSeparator(); self.m_tracks.addAction(self.act_auto_extsubs)

        self.m_tracks.aboutToShow.connect(self._refresh_tracks_menu)
        self.menu_audio.aboutToShow.connect(self._refresh_tracks_menu)
        self.menu_subs.aboutToShow.connect(self._refresh_tracks_menu)
        # Azioni globali per cicli e ritardi sottotitoli nel menu Tracce
        self.act_sub_prev = QAction("Sottotitolo precedente", self)
        self.act_sub_prev.triggered.connect(lambda: self._cycle_sub_track(-1))
        self.act_sub_next = QAction("Sottotitolo successivo", self)
        self.act_sub_next.triggered.connect(lambda: self._cycle_sub_track(+1))
        self.m_tracks.addSeparator()
        self.m_tracks.addAction(self.act_sub_prev)
        self.m_tracks.addAction(self.act_sub_next)
        self.m_tracks.addSeparator()
        self.act_sub_delay_m50 = QAction("Ritardo sottotitoli -50 ms", self)
        self.act_sub_delay_m50.triggered.connect(lambda: self._adjust_sub_delay(-50))
        self.act_sub_delay_p50 = QAction("Ritardo sottotitoli +50 ms", self)
        self.act_sub_delay_p50.triggered.connect(lambda: self._adjust_sub_delay(+50))
        self.act_sub_delay_reset = QAction("Reset ritardo sottotitoli", self)
        self.act_sub_delay_reset.triggered.connect(lambda: self._adjust_sub_delay(None))
        self.m_tracks.addActions([self.act_sub_delay_m50, self.act_sub_delay_p50, self.act_sub_delay_reset])
        
                # --- Menù Audio (impostazioni mixer) ---
        self.m_audio_settings = mb.addMenu("Audio")
        self.act_mixer = QAction("Mixer audio…", self)
        self.act_mixer.triggered.connect(self._open_audio_mixer_dialog)
        self.m_audio_settings.addAction(self.act_mixer)
        # Tracce e ritardi (scorciatoie in stile VLC)
        self.act_audio_prev = QAction("Traccia audio precedente", self)
        self.act_audio_prev.triggered.connect(lambda: self._cycle_audio_track(-1))
        self.act_audio_next = QAction("Traccia audio successiva", self)
        self.act_audio_next.triggered.connect(lambda: self._cycle_audio_track(+1))
        self.m_audio_settings.addSeparator()
        self.m_audio_settings.addAction(self.act_audio_prev)
        self.m_audio_settings.addAction(self.act_audio_next)
        self.m_audio_settings.addSeparator()
        self.act_aud_delay_m50 = QAction("Ritardo audio -50 ms", self)
        self.act_aud_delay_m50.triggered.connect(lambda: self._adjust_audio_delay(-50))
        self.act_aud_delay_p50 = QAction("Ritardo audio +50 ms", self)
        self.act_aud_delay_p50.triggered.connect(lambda: self._adjust_audio_delay(+50))
        self.act_aud_delay_reset = QAction("Reset ritardo audio", self)
        self.act_aud_delay_reset.triggered.connect(lambda: self._adjust_audio_delay(None))
        self.m_audio_settings.addActions([self.act_aud_delay_m50, self.act_aud_delay_p50, self.act_aud_delay_reset])

                # --- Menù Video (tra Tracce e Visualizza) ---
        self.m_video = mb.addMenu("Video")
        self.act_adjust = QAction("Regolazioni immagine…", self)
        self.act_adjust.triggered.connect(self._open_adjust_dialog)
        self.act_reset_adjust = QAction("Reset regolazioni", self)
        def _reset_adjust():
            self._adj_enabled = True
            self._adj_vals.update({"brightness":100, "contrast":100, "saturation":100, "gamma":100, "hue":0})
            self._apply_video_adjustments()
            try: self.statusBar().showMessage("Regolazioni immagine ripristinate", 1500)
            except Exception: pass
            try: self._save_cfg_now()
            except Exception: pass
            
        self.act_reset_adjust.triggered.connect(_reset_adjust)

        self.m_video.addAction(self.act_adjust)
        self.m_video.addAction(self.act_reset_adjust)
        self.m_video.addSeparator()
        
        # --- Rapporto d'aspetto ---
        self.m_aspect = QMenu("Rapporto d'aspetto", self)
        self.grp_aspect = QActionGroup(self); self.grp_aspect.setExclusive(True)

        def _add_aspect_action(key, label):
            act = QAction(label, self, checkable=True)
            act.setData(key)
            act.setChecked(key == getattr(self, "_aspect", "auto"))
            act.triggered.connect(lambda _=False, k=key: self._choose_aspect(k))
            self.m_aspect.addAction(act)
            self.grp_aspect.addAction(act)

        for k, lab in self._aspect_labels.items():
            _add_aspect_action(k, lab)

        self.m_video.addMenu(self.m_aspect)
        
        # Snapshot (stile VLC)
        self.act_snapshot = QAction("Cattura schermata", self)
        self.act_snapshot.triggered.connect(self._take_snapshot)
        self.act_snapshot.setShortcut(QKeySequence("Ctrl+S"))
        self.act_snapshot.setShortcutContext(Qt.ApplicationShortcut)
        self.m_video.addSeparator(); self.m_video.addAction(self.act_snapshot)

    
        m_view = mb.addMenu("Visualizza")
        self.act_full = QAction("Schermo intero (F)", self)
        self.act_full.triggered.connect(self.toggle_fullscreen)
        self.act_full.setShortcuts([QKeySequence("F"), QKeySequence("F11"), QKeySequence("Esc")])
        self.act_full.setShortcutContext(Qt.ApplicationShortcut)
        self.act_queue = QAction("Scaletta", self, checkable=True)
        self.act_queue.setChecked(False)
        self.act_queue.toggled.connect(self._toggle_queue)
        self.act_queue.setShortcut(QKeySequence("Ctrl+L"))
        self.act_queue.setShortcutContext(Qt.ApplicationShortcut)
          
        m_view.addAction(self.act_full)
        m_view.addAction(self.act_queue)
        
        # ====== CRONOLOGIA (nuovo menù) ======
        self.m_history = mb.addMenu("Cronologia")

        # Azioni fisse in cima
        self.act_hist_open_dialog = QAction("Apri finestra cronologia…", self)
        self.act_hist_open_dialog.triggered.connect(self._show_history_dialog)
        self.act_hist_clear = QAction("Svuota cronologia", self)
        self.act_hist_clear.triggered.connect(self._clear_history)

        # Ricostruisce le voci ad ogni apertura del menù
        def _rebuild_hist():
            self.m_history.clear()
            self.m_history.addAction(self.act_hist_open_dialog)
            self.m_history.addAction(self.act_hist_clear)
            self.m_history.addSeparator()
            if not getattr(self, "_open_history", None):
                a = QAction("(Nessun elemento)", self); a.setEnabled(False)
                self.m_history.addAction(a); return
            # Elenco dinamico (max 50)
            for idx, rec in enumerate(self._open_history[:50]):
                title = rec.get("title") or Path(rec.get("path","")).name
                series = rec.get("series") or ""
                se = []
                if rec.get("season") is not None:  se.append(f"S{int(rec['season'])}")
                if rec.get("episode") is not None: se.append(f"E{int(rec['episode'])}")
                se_txt = " ".join(se)
                label = " — ".join([p for p in [title, series, se_txt] if p])
                act = QAction(label, self)
                act.triggered.connect(lambda _=False, i=idx: self._open_history_by_index(i))
                self.m_history.addAction(act)

        self.m_history.aboutToShow.connect(_rebuild_hist)
        # ====== /CRONOLOGIA ======


        # ⬇️ NUOVO: Informazioni file…
        self.act_info = QAction("Informazioni file…", self)
        self.act_info.triggered.connect(self._show_media_info_dialog)
        self.act_info.setShortcut(QKeySequence("Ctrl+I"))
        self.act_info.setShortcutContext(Qt.ApplicationShortcut)
        m_view.addAction(self.act_info)


        #m_view.addAction(self.act_full)
        #m_view.addAction(self.act_queue)



    def _show_context_menu(self, pos):
        # Mostra il menù tasto destro sopra l'area video
        global_pos = self.video_frame.mapToGlobal(pos)
        menu = QMenu(self)

        # Riproduzione
        menu.addAction(self.act_play)
        menu.addAction(self.act_stop)
        menu.addSeparator()
        menu.addAction(self.act_back10)
        menu.addAction(self.act_fwd10)
        menu.addSeparator()
        menu.addAction(self.act_prev_ep)
        menu.addAction(self.act_next_ep)

        # Tracce (clono le azioni per non “strappare” i menu originali)
        menu.addSeparator()
        audio_tmp = QMenu("Audio", menu)
        audio_tmp.addActions(self.menu_audio.actions())
        menu.addMenu(audio_tmp)

        subs_tmp = QMenu("Sottotitoli", menu)
        subs_tmp.addActions(self.menu_subs.actions())
        menu.addMenu(subs_tmp)
                # Rapporto d'aspetto (clonato dal menù in alto)
        aspect_tmp = QMenu("Rapporto d'aspetto", menu)
        aspect_tmp.addActions(self.m_aspect.actions())
        menu.addMenu(aspect_tmp)

        # Controlli rapidi stile VLC
        menu.addSeparator()
        try:
            menu.addAction(self.act_audio_prev)
            menu.addAction(self.act_audio_next)
            menu.addSeparator()
            menu.addAction(self.act_sub_prev)
            menu.addAction(self.act_sub_next)
            menu.addSeparator()
            menu.addAction(self.act_aud_delay_m50)
            menu.addAction(self.act_aud_delay_p50)
            menu.addAction(self.act_aud_delay_reset)
            menu.addSeparator()
            menu.addAction(self.act_sub_delay_m50)
            menu.addAction(self.act_sub_delay_p50)
            menu.addAction(self.act_sub_delay_reset)
        except Exception:
            pass



        # Fullscreen + file/sottotitoli esterni
        menu.addSeparator()
        menu.addAction(self.act_full)    # vedi punto 3 qui sotto
        menu.addSeparator()
        menu.addAction(self.act_open)
        menu.addAction(self.act_sub)
        # Mixer audio anche nel menu contestuale
        menu.addSeparator()
        menu.addAction(self.act_mixer)
        # Snapshot
        menu.addAction(self.act_snapshot)
        
                # Fullscreen + file/sottotitoli esterni
        #menu.addSeparator()
        #menu.addAction(self.act_full)
        #menu.addSeparator()
        #menu.addAction(self.act_open)
        #menu.addAction(self.act_sub)

        # ⬇️ NUOVO: Informazioni file…
        menu.addSeparator()
        menu.addAction(self.act_info)

        menu.exec(global_pos)


    # -------- UI --------
    def _build_ui(self):
        # --- Area video ---
        self.video_frame = QWidget(self)
        self.video_frame.setAttribute(Qt.WA_OpaquePaintEvent, True)
        self.video_frame.setAcceptDrops(True)
        # (opzionale) fondo nero per evitare “flash” grigi in FS
        self.video_frame.setStyleSheet("background: black;")

        # (Manteniamo il label titolo ma NON lo aggiungiamo al layout per non occupare spazio)
        self.lbl_title = QLabel("")
        self.lbl_title.setStyleSheet("font-weight:600;")
        self.lbl_title.setWordWrap(True)
        self.lbl_title.hide()

        # --- Pulsanti rotondi (ordine richiesto) ---
        style = self.style()
        text_color = self.palette().color(QPalette.WindowText)

        self.btn_prev_ep = QToolButton();      style_round_button(self.btn_prev_ep, size=44)
        self._ic_prev = style.standardIcon(QStyle.SP_MediaSkipBackward)
        self.btn_prev_ep.setIcon(self._ic_prev)
        self.btn_prev_ep.setToolTip("Episodio precedente"); self.btn_prev_ep.clicked.connect(self.prev_track)

        self.btn_back10 = QToolButton();       style_round_button(self.btn_back10, size=44)
        self.btn_back10.setIcon(circular_seek_icon("back", 44, "10", text_color))
        self.btn_back10.setToolTip("Indietro 10s"); self.btn_back10.clicked.connect(lambda: self.jump_ms(-10000))

        self.btn_play = QToolButton();         style_round_button(self.btn_play, size=50)
        self.icon_play  = style.standardIcon(QStyle.SP_MediaPlay)
        self.icon_pause = style.standardIcon(QStyle.SP_MediaPause)
        self.btn_play.setIcon(self.icon_play)
        self.btn_play.setToolTip("Play/Pausa"); self.btn_play.clicked.connect(self.toggle_play)

        self.btn_stop = QToolButton();         style_round_button(self.btn_stop, size=44)
        self._ic_stop = style.standardIcon(QStyle.SP_MediaStop)
        self.btn_stop.setIcon(self._ic_stop)
        self.btn_stop.setToolTip("Stop"); self.btn_stop.clicked.connect(self.stop)

        self.btn_fwd10 = QToolButton();        style_round_button(self.btn_fwd10, size=44)
        self.btn_fwd10.setIcon(circular_seek_icon("fwd", 44, "10", text_color))
        self.btn_fwd10.setToolTip("Avanti 10s"); self.btn_fwd10.clicked.connect(lambda: self.jump_ms(10000))

        self.btn_next_ep = QToolButton();      style_round_button(self.btn_next_ep, size=44)
        self._ic_next = style.standardIcon(QStyle.SP_MediaSkipForward)
        self.btn_next_ep.setIcon(self._ic_next)
        self.btn_next_ep.setToolTip("Episodio successivo"); self.btn_next_ep.clicked.connect(self.next_track)

         
        # Manteniamo l'attributo per compatibilità, ma non lo usiamo (lo nascondiamo)
        self.lbl_vol = QLabel("90%")
        self.lbl_vol.hide()

        # --- Barra tempo e seek ---
        self.lbl_time = QLabel("00:00 / 00:00")
        self.slider   = QSlider(Qt.Horizontal); self.slider.setRange(0, 1000)
        self.slider.setTracking(True)  # emette sliderMoved durante il drag (di solito è già True)

        # Etichetta flottante per mostrare il tempo mentre trascini
        self._seek_hint = QLabel(self)
        self._seek_hint.setObjectName("seekHint")
        self._seek_hint.setVisible(False)
        self._seek_hint.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self._seek_hint.setStyleSheet("""
            QLabel#seekHint {
                background: rgba(0,0,0,200);
                color: white;
                border: 1px solid rgba(255,255,255,90);
                border-radius: 6px;
                padding: 2px 6px;
                font-weight: 600;
            }
        """)

        # --- Layout radice ---
        root = QWidget(); self.setCentralWidget(root)
        # Niente status bar = zero spazio sotto
        try:
            self.statusBar().setVisible(False)
            self.statusBar().setSizeGripEnabled(False)  # evita riserva spazio del grip
        except Exception:
            pass

        v = QVBoxLayout(root)
        v.setContentsMargins(0, 0, 0, 0)   # top=0 → niente “spazio fantasma”
        v.setSpacing(0)
        self._root_layout = v  # <— serve al fullscreen per azzerare/ripristinare i margini
        # --- Banner ripresa (nascosto) ---
        self._resume_bar = QWidget()
        self._resume_bar.setVisible(False)
        rb = QHBoxLayout(self._resume_bar)
        rb.setContentsMargins(8, 6, 8, 6); rb.setSpacing(8)
        self._resume_bar.setStyleSheet(
            "background: #FFF4C2; border-bottom: 1px solid #E6D48A; font-weight: 600;"
        )
        self._resume_lbl = QLabel("Riprendere da 00:00?")
        self._btn_resume_yes = QPushButton("Continua")
        self._btn_resume_no  = QPushButton("Dall'inizio")
        self._btn_resume_close = QToolButton(); self._btn_resume_close.setText("×")
        self._btn_resume_close.setToolTip("Chiudi")
        rb.addWidget(self._resume_lbl, 1)
        rb.addWidget(self._btn_resume_yes); rb.addWidget(self._btn_resume_no); rb.addWidget(self._btn_resume_close)

        # posiziona il banner in cima alla finestra
        v.addWidget(self._resume_bar, 0)

        # SOLO area video (niente lbl_title in alto)
        # Contenitore centrale orizzontale: video + (opzionale) scaletta
        central = QWidget()
        ch = QHBoxLayout(central)
        ch.setContentsMargins(0, 0, 0, 0)
        ch.setSpacing(0)
        ch.addWidget(self.video_frame, 1)
        self.queue_panel = self._build_queue_ui()
        self.queue_panel.hide()
        ch.addWidget(self.queue_panel, 0)
        v.addWidget(central, 1)

        # -- Contenitore unico dei controlli (facile da nascondere in FS) --
        self.ctrl_wrap = QWidget()
        cw = QVBoxLayout(self.ctrl_wrap)
        cw.setContentsMargins(0, 0, 0, 0)
        cw.setSpacing(0)
        
        self._btn_resume_yes.clicked.connect(self._resume_continue)
        self._btn_resume_no.clicked.connect(self._resume_from_start)
        self._btn_resume_close.clicked.connect(self._hide_resume_banner)


        # Riga pulsanti centrati + volume a destra
        # --- ORDINE NUOVO: prima la barra di avanzamento, poi i pulsanti ---

        # Riga seekbar (SOPRA)
        bar = QHBoxLayout()
        bar.setContentsMargins(6, 0, 6, 0)  # margini piccoli
        bar.setSpacing(2)                    # pochissima aria tra elementi

        # Tempo trascorso (sinistra) — niente minWidth
        self.lbl_elapsed = QLabel("00:00")
        self.lbl_elapsed.setStyleSheet("color:#222;")  # scuro come volevi
        self.lbl_elapsed.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.lbl_elapsed.setSizePolicy(QSizePolicy.Minimum, QSizePolicy.Fixed)
        bar.addWidget(self.lbl_elapsed)

        # Slider (al centro, espande)
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(0, 1000)
        self.slider.setTracking(True)
        # Stile visibile anche su sfondo scuro: groove chiaro, pagina riempita blu, handle bianco
        try:
            self.slider.setStyleSheet(
                """
                QSlider::groove:horizontal {
                    background: rgba(255,255,255,90);
                    height: 6px;
                    border-radius: 3px;
                }
                QSlider::sub-page:horizontal {   /* parte riempita */
                    background: #3da5ff;
                    height: 6px;
                    border-radius: 3px;
                }
                QSlider::add-page:horizontal {   /* parte rimanente */
                    background: rgba(255,255,255,40);
                    height: 6px;
                    border-radius: 3px;
                }
                QSlider::handle:horizontal {
                    background: #ffffff;
                    border: 1px solid rgba(0,0,0,120);
                    width: 12px; height: 12px;
                    margin: -4px 0;              /* centra il knob sulla barra */
                    border-radius: 6px;
                }
                """
            )
        except Exception:
            pass
        bar.addWidget(self.slider, 1)  # stretch 1 = si prende tutto lo spazio

        # Tempo totale (destra) — niente minWidth
        self.lbl_total = QLabel("00:00")
        self.lbl_total.setStyleSheet("color:#222;")
        self.lbl_total.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.lbl_total.setSizePolicy(QSizePolicy.Minimum, QSizePolicy.Fixed)
        bar.addWidget(self.lbl_total)

        cw.addLayout(bar)

        # Riga pulsanti (SOTTO)
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 8, 0)
        row.setSpacing(6)
        # Pulsante Schermo intero a sinistra
        self.btn_full = QToolButton();        style_round_button(self.btn_full, size=40)
        try:
            self.btn_full.setIcon(self.style().standardIcon(QStyle.SP_TitleBarMaxButton))
        except Exception:
            self.btn_full.setText("⛶")
        self.btn_full.setToolTip("Schermo intero (F)")
        self.btn_full.clicked.connect(self.toggle_fullscreen)
        row.addWidget(self.btn_full)
        row.addStretch(1)
        for b in (self.btn_prev_ep, self.btn_back10, self.btn_play, self.btn_stop, self.btn_fwd10, self.btn_next_ep):
            row.addWidget(b)
        row.addStretch(1)
        # Pulsante Mute (stile rotondo come gli altri)
        self.btn_mute = QToolButton()
        self.btn_mute.setCheckable(True)
        self._ic_vol = self.style().standardIcon(QStyle.SP_MediaVolume)
        self._ic_vol_muted = self.style().standardIcon(QStyle.SP_MediaVolumeMuted)
        self.btn_mute.setIcon(self._ic_vol)
        self.btn_mute.toggled.connect(self._toggle_mute)

        # niente rettangolo di hover: stesso stile rotondo degli altri
        style_round_button(self.btn_mute, size=40)
        self.btn_mute.setAutoRaise(False)          # disattiva l'hover “a pannello” rettangolare
        self.btn_mute.setFocusPolicy(Qt.NoFocus)   # niente rettangolo di focus

        #row.addWidget(self.btn_mute)
        #row.setAlignment(self.btn_mute, Qt.AlignVCenter)


        # Backend volume nascosto (manteniamo scorciatoie/salvataggio)
        self.volume = QSlider(Qt.Horizontal)
        self.volume.setRange(0, 120)
        self.volume.setValue(90)
        self.volume.hide()  # ← elimina la barra blu

        # Indicatore triangolare tipo VLC (occupa lo spazio dello slider)
        self.vol_bar = _VolInline(maxval=self.volume.maximum())
        self.vol_bar.set_value(self.volume.value())
        self.vol_bar.setFixedWidth(70)     # lunghezza barra volume 
        self.vol_bar.setFixedHeight(40)    # altezza barra volume 
        # Assicura all’HUD la stessa taglia della barra inline
        #self._vol_hud.setFixedSize(70, 40)

        #row.setAlignment(self.vol_bar, Qt.AlignVCenter)

        #row.addWidget(self.vol_bar, 0)     # non farla espandere

        # Drag/click sul triangolo → aggiorna il backend, che a sua volta chiama _set_volume
        self.vol_bar.valueChanged.connect(self.volume.setValue)
        # --- Cluster compatto Mute + Rampa ---
        vol_cluster = QWidget()
        volh = QHBoxLayout(vol_cluster)
        volh.setContentsMargins(0, 0, 0, 0)
        volh.setSpacing(2)                    # metti 0 se li vuoi “attaccati”
        volh.addWidget(self.btn_mute)
        volh.addWidget(self.vol_bar)
        volh.setAlignment(Qt.AlignVCenter)

        row.addWidget(vol_cluster)
        row.setAlignment(vol_cluster, Qt.AlignVCenter)


        cw.addLayout(row)

        v.addWidget(self.ctrl_wrap)

        # Signals locali
        self.slider.sliderPressed.connect(self._slider_pressed)
        self.slider.sliderReleased.connect(self._slider_released)
        self.slider.sliderMoved.connect(self._slider_moved)
        self.volume.valueChanged.connect(self._set_volume)

        # Icona finestra (MF_Player.ico se presente)
        ico = APP_DIR / "MF_Player.ico"
        if ico.exists():
            self.setWindowIcon(QIcon(str(ico)))

        # --- Auto-hide controlli per fullscreen ---
        self._fs = False
        self._fs_hide_timer = QTimer(self)
        self._fs_hide_timer.setSingleShot(True)
        self._fs_hide_timer.timeout.connect(self._fs_hide_controls)

        # Mouse move per far riapparire i controlli quando serve
        self.video_frame.setMouseTracking(True)
        # (utile se vuoi che anche le zone non video riattivino i controlli)
        if self.centralWidget():
            # Mouse move per far riapparire i controlli quando serve
            self.video_frame.setMouseTracking(True)
            if self.centralWidget():
                self.centralWidget().setMouseTracking(True)
            self.setMouseTracking(True)  # mouse move anche sulla finestra
            self.video_frame.setContextMenuPolicy(Qt.CustomContextMenu)
            self.video_frame.customContextMenuRequested.connect(self._show_context_menu)
            # Overlay top-level trasparente che copre l'area video
               
            self._ov = _TopOverlay(
                self.video_frame,
                on_dbl=self.toggle_fullscreen,
                on_ctx=self._show_context_menu,
                on_move=self._on_overlay_mouse_move,
                on_wheel=self.change_volume,
                on_click=self.toggle_play          # singolo click = Play/Pausa
            )
            self._ov.setAttribute(Qt.WA_TransparentForMouseEvents, False)

            # === OSD velocità (sovraimpressione centrale) ===
            self._rate_hint_parent = self._ov
            self._rate_hint = QLabel(self._rate_hint_parent)
            self._rate_hint.hide()
            self._rate_hint.setStyleSheet(
                "background:rgba(0,0,0,140); color:white; border-radius:8px; "
                "padding:8px 12px; font: bold 22px 'Segoe UI';"
            )
            
                    # === HUD Volume stile VLC ===
            self._vol_hud = _VolHud(self._ov, maxval=self.volume.maximum())
            self._vol_hud.hide()
            self._vol_hud.setFixedSize(self.vol_bar.width() + 32, self.vol_bar.height())

            self._vol_hud.hide()
            self._vol_timer = QTimer(self)
            self._vol_timer.setSingleShot(True)
            self._vol_timer.setInterval(900)        # visibile ~0.9s
            self._vol_timer.timeout.connect(lambda: self._vol_hud.hide() if self._vol_hud else None)
            
            # --- Keep-alive overlay: riallinea/riporta in top periodicamente ---
            self._ov_keepalive = QTimer(self)
            self._ov_keepalive.setInterval(750)  # ogni ~0.75s, leggero
            self._ov_keepalive.timeout.connect(lambda: (
                self._sync_overlay_visibility(),
                self._overlay_keepalive_tick()
            ))

            self._ov_keepalive.start()


            
            self._rate_hint_timer = QTimer(self)
            self._rate_hint_timer.setSingleShot(True)
            self._rate_hint_timer.setInterval(1200)  # 1.2s visibile
            self._rate_hint_timer.timeout.connect(self._hide_rate_hint)

            self._place_overlay()
           
    def _set_fs_colors(self, fullscreen: bool):
        """Imposta colori ad alto contrasto per testi della barra in fullscreen.
        - lbl_elapsed / lbl_total: chiaro in FS, scuro in finestra
        - vol_bar (_VolInline): tema chiaro in FS
        """
        try:
            if fullscreen:
                if hasattr(self, "lbl_elapsed"): self.lbl_elapsed.setStyleSheet("color:#EEE;")
                if hasattr(self, "lbl_total"):   self.lbl_total.setStyleSheet("color:#EEE;")
                # sostituisci icone con versione chiara (numeri chiari già gestiti)
                try:
                    white = QColor(245,245,245)
                    self.btn_back10.setIcon(circular_seek_icon("back", 44, "10", white))
                    self.btn_fwd10.setIcon(circular_seek_icon("fwd", 44, "10", white))
                    # altri pulsanti
                    self.btn_prev_ep.setIcon(_tinted_icon(self._ic_prev, white, 44))
                    self.btn_stop.setIcon(_tinted_icon(self._ic_stop, white, 44))
                    self.btn_next_ep.setIcon(_tinted_icon(self._ic_next, white, 44))
                    self.btn_play.setIcon(_tinted_icon(self.icon_pause if self.mediaplayer.is_playing() else self.icon_play, white, 50))
                    self.btn_full.setIcon(_tinted_icon(self.style().standardIcon(QStyle.SP_TitleBarMaxButton), white, 40))
                    self.btn_mute.setIcon(_tinted_icon(self._ic_vol_muted if self.btn_mute.isChecked() else self._ic_vol, white, 40))
                except Exception:
                    pass
            else:
                if hasattr(self, "lbl_elapsed"): self.lbl_elapsed.setStyleSheet("color:#222;")
                if hasattr(self, "lbl_total"):   self.lbl_total.setStyleSheet("color:#222;")
                try:
                    dark = self.palette().color(QPalette.WindowText)
                    self.btn_back10.setIcon(circular_seek_icon("back", 44, "10", dark))
                    self.btn_fwd10.setIcon(circular_seek_icon("fwd", 44, "10", dark))
                    self.btn_prev_ep.setIcon(self._ic_prev)
                    self.btn_stop.setIcon(self._ic_stop)
                    self.btn_next_ep.setIcon(self._ic_next)
                    self.btn_play.setIcon(self.icon_pause if self.mediaplayer.is_playing() else self.icon_play)
                    self.btn_full.setIcon(self.style().standardIcon(QStyle.SP_TitleBarMaxButton))
                    self.btn_mute.setIcon(self._ic_vol_muted if self.btn_mute.isChecked() else self._ic_vol)
                except Exception:
                    pass
        except Exception:
            pass
        try:
            if hasattr(self, "vol_bar") and self.vol_bar:
                # _VolInline.set_theme(True/False)
                self.vol_bar.set_theme(bool(fullscreen))
        except Exception:
            pass

    def _position_ctrl_overlay(self):
        """Posiziona il contenitore dei controlli come barra sovrapposta in basso (solo in fullscreen)."""
        try:
            if not getattr(self, "_fs", False):
                return
            if not (hasattr(self, "_ov") and self._ov and hasattr(self, "ctrl_wrap") and self.ctrl_wrap):
                return
            pr = self._ov.rect()
            h = self.ctrl_wrap.sizeHint().height()
            # larghezza pari all'overlay, ancorata in basso
            self.ctrl_wrap.setGeometry(0, max(0, pr.height() - h), pr.width(), h)
            self.ctrl_wrap.raise_()
        except Exception:
            pass

    # -------- Fullscreen helpers (controlli a scomparsa) --------
    def _enter_fullscreen(self):
        self._fs = True
        # zero margini per riempire tutto
        try:
            self._saved_margins = self._root_layout.contentsMargins()
            self._root_layout.setContentsMargins(0, 0, 0, 0)
        except Exception:
            pass
        # nascondi menù + status + controlli
        try: self.menuBar().setVisible(False)
        except Exception: pass
        try: self.statusBar().setVisible(False)
        except Exception: pass
        # In fullscreen metti i controlli come OVERLAY sopra il video, senza alterare il layout
        try:
            if hasattr(self, "_ov") and self._ov and hasattr(self, "ctrl_wrap") and self.ctrl_wrap:
                self.ctrl_wrap.setParent(self._ov)
                # styling semitrasparente per overlay
                self.ctrl_wrap.setStyleSheet("background: rgba(0,0,0,120);")
                self.ctrl_wrap.show()
        except Exception:
            pass
        # Tema chiaro su sfondo scuro per testi tempo e volume in FS
        try:
            self._set_fs_colors(True)
        except Exception:
            pass
        self.video_frame.setFocusPolicy(Qt.StrongFocus)
        self.video_frame.setFocus()

        self.showFullScreen()
        QTimer.singleShot(100, self._place_overlay)
        QTimer.singleShot(200, self._raise_overlay)
        QTimer.singleShot(220, self._position_ctrl_overlay)


        self._fs_show_controls_temp()  # mostrali un attimo, poi spariscono
        self.statusBar().showMessage("Fullscreen: muovi il mouse per i controlli", 2000)
        
        
    def _on_overlay_mouse_move(self):
        """Chiamato quando il mouse si muove sopra il video (overlay)."""
        if self._fs:
            self._fs_show_controls_temp(2500)   # FS: già gestisce hide cursore
        else:
            self._wnd_show_cursor_temp(1800)    # finestra: mostra ora, nascondi dopo

    def _wnd_show_cursor_temp(self, ms: int = 1800):
        """Mostra il cursore e programma l'hide dopo 'ms' se resti sull'area video."""
        if self._fs:
            return
        try:
            self.video_frame.unsetCursor()
            self.unsetCursor()
            if hasattr(self, "_ov") and self._ov:     
                self._ov.unsetCursor()     
        except Exception:
            pass
        try:
            self._idle_hide_timer.start(ms)
        except Exception:
            pass

    def _wnd_hide_cursor_if_idle(self):
        """Nasconde il cursore solo se siamo in finestra e il mouse è sul video."""
        try:
            if self._fs:
                return
            # se finestra non attiva/minimizzata/overlay non visibile, non nascondere
            if not self._overlay_should_be_visible():
                return
            gp = QCursor.pos()  # posizione globale
            vr = self.video_frame.rect()
            grect = QRect(self.video_frame.mapToGlobal(vr.topLeft()),
                          self.video_frame.mapToGlobal(vr.bottomRight()))
            if grect.contains(gp):
                self.video_frame.setCursor(Qt.BlankCursor)  # nascondi sopra il video
                if hasattr(self, "_ov") and self._ov:      
                    self._ov.setCursor(Qt.BlankCursor)
            else:
                self.video_frame.unsetCursor()
                if hasattr(self, "_ov") and self._ov:       
                    self._ov.unsetCursor()                   
        except Exception:
            pass

    def _exit_fullscreen(self):
        self._fs = False
        # ripristina margini
        try:
            m = getattr(self, "_saved_margins", None)
            self._root_layout.setContentsMargins(m or self._root_layout.contentsMargins())
        except Exception:
            self._root_layout.setContentsMargins(0, 0, 0, 0)  # fallback senza spazi

        # ripristina UI
        try: self.menuBar().setVisible(True)
        except Exception: pass
        # NON riaprire la status bar
        try:
            sb = self.statusBar()
            sb.clearMessage()
            sb.setVisible(False)
            sb.setSizeGripEnabled(False)  # niente “triangolino” e niente riserva di spazio
        except Exception:
            pass
        # Riporta i controlli nel layout principale e rimuovi lo sfondo overlay
        try:
            if hasattr(self, "ctrl_wrap") and self.ctrl_wrap and self.centralWidget():
                self.ctrl_wrap.setParent(self.centralWidget())
                self.ctrl_wrap.setStyleSheet("")
                # Assicurati che sia nel layout principale
                try:
                    if hasattr(self, "_root_layout") and self._root_layout:
                        self._root_layout.addWidget(self.ctrl_wrap)
                except Exception:
                    pass
                try:
                    self.ctrl_wrap.show()
                except Exception:
                    pass
        except Exception:
            pass
        self._fs_hide_timer.stop()
        self.unsetCursor(); self.video_frame.unsetCursor()
        try:
            if hasattr(self, "_ov") and self._ov:
                self._ov.unsetCursor()
        except Exception:
            pass

        self.showNormal()
        #self.statusBar().showMessage("Uscito dal fullscreen", 1500)
        # Ripristina colori tema standard per testi tempo/volume
        try:
            self._set_fs_colors(False)
        except Exception:
            pass

    def _fs_hide_controls(self):
        if not self._fs:
            return
        self._fs_hide_timer.stop()
        try:
            if hasattr(self, "ctrl_wrap") and self.ctrl_wrap:
                self.ctrl_wrap.hide()
        except Exception:
            pass
        self.setCursor(Qt.BlankCursor)
        self.video_frame.setCursor(Qt.BlankCursor)
        if hasattr(self, "_ov") and self._ov:           
            self._ov.setCursor(Qt.BlankCursor)

    def _fs_show_controls_temp(self, ms: int = 3500):

        if not self._fs:
            return
        # mostra e riavvia il conto alla rovescia
        self._fs_hide_timer.stop()
        try:
            if hasattr(self, "ctrl_wrap") and self.ctrl_wrap:
                self.ctrl_wrap.show()
                self._position_ctrl_overlay()
        except Exception:
            pass
        self.unsetCursor()
        self.video_frame.unsetCursor()
        if hasattr(self, "_ov") and self._ov:           
            self._ov.unsetCursor() 
            self._fs_hide_timer.start(ms)

    # ======= RIPRESA =======
    def _load_resume_db(self) -> dict:
        try:
            if RESUME_PATH.exists():
                return json.loads(RESUME_PATH.read_text(encoding="utf-8"))
        except Exception:
            pass
        return {}

    def _save_resume_db(self):
        try:
            RESUME_PATH.write_text(json.dumps(self._resume_db, indent=2, ensure_ascii=False), encoding="utf-8")
        except Exception:
            pass

    def _set_resume_for(self, abs_path: str, pos_ms: int, length_ms: int | None):
        try:
            self._resume_db[abs_path] = {
                "pos": int(max(0, pos_ms)),
                "len": int(length_ms) if (length_ms and length_ms > 0) else None,
                "saved_at": datetime.now().isoformat(timespec="seconds")
            }
            self._save_resume_db()
        except Exception:
            pass

    def _clear_resume_for(self, abs_path: str):
        try:
            if abs_path in self._resume_db:
                del self._resume_db[abs_path]
                self._save_resume_db()
        except Exception:
            pass

    def _maybe_offer_resume(self, abs_path: str):
        """Mostra il banner se abbiamo una posizione valida per questo file."""
        try:
            rec = self._resume_db.get(abs_path)
            if not rec: 
                return
            pos = int(rec.get("pos", 0))
            if pos < 5000:  # meno di 5s = non ha senso proporre
                return

            # serve la durata per evitare di riprendere a fine file
            length = self.mediaplayer.get_length() or int(rec.get("len") or 0)
            if length <= 0:
                # riprova tra poco finché VLC ha la durata
                QTimer.singleShot(250, lambda: self._maybe_offer_resume(abs_path))
                return

            if pos >= max(0, length - 5000):  # se era praticamente finito, non proporre
                return

            self._resume_offer_ms = pos
            self._resume_lbl.setText(f"Riprendere da {self._fmt_ms(pos)}?")
            self._resume_bar.setVisible(True)
        except Exception:
            pass

    def _hide_resume_banner(self):
        self._resume_bar.setVisible(False)
        self._resume_offer_ms = None

    def _resume_continue(self):
        try:
            if self._resume_offer_ms is not None:
                self.mediaplayer.set_time(int(self._resume_offer_ms))
                # se era in pausa, metti play e rimetti l'aspect ratio/velocità
                self.mediaplayer.play()
                try: self.mediaplayer.set_rate(float(getattr(self, '_pending_rate', 1.0)))
                except Exception: pass
                QTimer.singleShot(60, self._apply_aspect_current)
        except Exception:
            pass
        self._hide_resume_banner()

    def _resume_from_start(self):
        # opzionale: azzera la posizione salvata per questo file
        try:
            if self._cur_path:
                self._clear_resume_for(self._cur_path)
        except Exception:
            pass
        self._hide_resume_banner()


    # -------- Playback --------
    def _embed_video(self):
        if not self.mediaplayer: return
        wid = int(self.video_frame.winId())
        sysname = platform.system()
        if sysname == "Windows": self.mediaplayer.set_hwnd(wid)
        elif sysname == "Linux": self.mediaplayer.set_xwindow(wid)
        elif sysname == "Darwin": self.mediaplayer.set_nsobject(wid)

    def play_current(self):
        if not self.playlist: return
        self.index = max(0, min(self.index, len(self.playlist)-1))
        item = self.playlist[self.index]; fpath = item["path"]
        self._cur_path = str(Path(fpath).resolve())


        if not Path(fpath).exists():
            QMessageBox.warning(self, "File mancante", f"Il file non esiste:\n{fpath}")
            return
        self._ending = False
        self._ended_fired = False

        self._embed_video()
        media = self.instance.media_new(fpath)
        self.mediaplayer.set_media(media)
        self.mediaplayer.play()
        QTimer.singleShot(80, self._apply_aspect_current)

        self._inhibit_sleep(True)
        QTimer.singleShot(200, self._place_overlay)
        QTimer.singleShot(300, self._raise_overlay)


        self._kick_tracks_refresh()  # <— NUOVO: parsing + polling finché le tracce sono pronte
        
        # Proponi "Continua" se esiste una posizione salvata
        QTimer.singleShot(350, lambda: self._maybe_offer_resume(self._cur_path))

        # Aggiorna scaletta (se visibile)
        try:
            if getattr(self, 'queue_panel', None):
                self._refresh_queue_list()
        except Exception:
            pass
        # Applica velocità corrente
        try:
            self.mediaplayer.set_rate(float(getattr(self, '_pending_rate', 1.0)))
        except Exception:
            pass
        self._set_volume(self.volume.value())
        self._update_title_label()
        self.timer.start()
        # Registra nella cronologia (dedup + trim a 50)
        try:
            self._push_open_history(item)
        except Exception:
            pass

        if self._auto_extsubs:
            QTimer.singleShot(300, lambda: self._auto_attach_external_subs(fpath))

    def _gather_current_media_info(self) -> str:
        """Raccoglie le info disponibili sul file/episodio corrente e restituisce HTML pronto per QMessageBox."""
        try:
            item = self.playlist[self.index] if (self.playlist and 0 <= self.index < len(self.playlist)) else {}
        except Exception:
            item = {}
        fpath = self._cur_path or item.get("path") or ""
        from pathlib import Path
        p = Path(fpath) if fpath else None

        # --- Metadati base da playlist/catalogo ---
        series   = item.get("series") or ""
        season   = item.get("season")
        episode  = item.get("episode")
        pl_title = item.get("title") or ""

        # --- File-system ---
        size_str = "?"
        mtime_str = "?"
        if p and p.exists():
            try:
                st = p.stat()
                size_mb = st.st_size / (1024*1024.0)
                size_str = f"{size_mb:.2f} MB"
                from datetime import datetime
                mtime_str = datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M:%S")
            except Exception:
                pass

        # --- Durata in ms da VLC (se disponibile) ---
        def fmt_ms(ms: int) -> str:
            if not ms or ms <= 0: return "?"
            s = int(round(ms/1000))
            hh = s // 3600; mm = (s % 3600) // 60; ss = s % 60
            return f"{hh:02d}:{mm:02d}:{ss:02d}" if hh > 0 else f"{mm:02d}:{ss:02d}"

        length_ms = None
        cur_ms    = None
        try:
            length_ms = int(self.mediaplayer.get_length() or 0)
        except Exception:
            pass
        try:
            cur_ms = int(self.mediaplayer.get_time() or 0)
        except Exception:
            pass

        # --- Risoluzione video (prima traccia) ---
        wh = None
        try:
            w, h = self.mediaplayer.video_get_size(0)
            if w and h: wh = f"{w}×{h}"
        except Exception:
            pass

        # --- Tracce correnti (ID → nome) ---
        cur_a = None; cur_s = None
        try:
            a_id = self.mediaplayer.audio_get_track()
            desc = self.mediaplayer.audio_get_track_description()
            if desc:
                for (tid, name) in desc:
                    if tid == a_id:
                        cur_a = name
                        break
        except Exception:
            pass
        try:
            s_id = self.mediaplayer.video_get_spu()
            desc = self.mediaplayer.video_get_spu_description()
            if desc:
                for (tid, name) in desc:
                    if tid == s_id:
                        cur_s = name
                        break
        except Exception:
            pass

        # --- Costruisci HTML semplice (QMessageBox supporta rich text) ---
        lines = []
        # Titolo principale
        title_line = pl_title or (p.name if p else "(nessun file)")
        lines.append(f"<b style='font-size:12pt'>{title_line}</b>")
        # Serie/S-E
        if series or (season is not None) or (episode is not None):
            se = []
            if season is not None: se.append(f"Stagione {season}")
            if episode is not None: se.append(f"Episodio {episode}")
            sub = " — ".join(filter(None, [series, " • ".join(se) if se else ""]))
            if sub: lines.append(sub)

        # Percorso e nome file originale
        if p:
            lines.append(f"<b>Percorso</b>: {p.as_posix()}")
            lines.append(f"<b>Nome file</b>: {p.name}")

        # Durata/posizione/risoluzione
        lines.append(f"<b>Durata</b>: {fmt_ms(length_ms) if length_ms else '?'}"
                     + (f"   <b>Posizione</b>: {fmt_ms(cur_ms)}" if cur_ms and cur_ms > 0 else ""))
        if wh:
            lines.append(f"<b>Risoluzione</b>: {wh}")

        # Dimensione file e modifica
        if size_str != "?":  lines.append(f"<b>Dimensione</b>: {size_str}")
        if mtime_str != "?": lines.append(f"<b>Ultima modifica</b>: {mtime_str}")

        # Tracce attive
        if cur_a: lines.append(f"<b>Audio</b>: {cur_a}")
        if cur_s: lines.append(f"<b>Sottotitoli</b>: {cur_s}")

        # Metadati libVLC (es. TITLE) — opzionali
        try:
            media = self.mediaplayer.get_media()
            if media:
                import vlc as _vlc
                meta_title = media.get_meta(_vlc.Meta.Title)
                if meta_title and meta_title.strip():
                    lines.append(f"<b>Meta titolo</b>: {meta_title.strip()}")
        except Exception:
            pass

        html = "<br>".join(lines) if lines else "Nessuna informazione disponibile."
        return html

    def _show_media_info_dialog(self):
        """Mostra la finestra 'Informazioni file…'."""
        try:
            html = self._gather_current_media_info()
            if not html:
                html = "Nessuna informazione disponibile."
            # Usiamo QMessageBox rich text (semplice e sufficiente)
            box = QMessageBox(self)
            box.setWindowTitle("Informazioni file")
            box.setTextFormat(Qt.RichText)
            box.setText(html)
            box.setStandardButtons(QMessageBox.Ok)
            box.exec()
        except Exception:
            # fallback ultra-semplice
            QMessageBox.information(self, "Informazioni file", "Nessuna informazione disponibile.")
 

 
    def _auto_attach_external_subs(self, video_path: str):
        stem = Path(video_path)
        try:
            for ext in (".srt", ".ass", ".ssa", ".vtt", ".sub", ".txt"):
                cand = stem.with_suffix(ext)
                if cand.exists():
                    try:
                        ok = self.mediaplayer.video_set_subtitle_file(str(cand)) == 0
                    except Exception:
                        ok = False
                    if ok:
                        try:
                            self.statusBar().showMessage(f"Sottotitoli caricati: {cand.name}", 3000)
                        except Exception:
                            pass
                        QTimer.singleShot(400, self._refresh_tracks_menu)
                        try:
                            # Reimposta la velocità scelta
                            self.mediaplayer.set_rate(float(getattr(self, '_pending_rate', 1.0)))
                        except Exception:
                            pass
                        return
        except Exception:
            pass
    def _update_title_label(self):
        if not self.playlist:
            self.setWindowTitle("MasFlix Player")
            self.statusBar().clearMessage()
            return
        it = self.playlist[self.index]
        s = ""
        if it.get("series"):
            s += it["series"]
            if it.get("season") is not None and it.get("episode") is not None:
                s += f" — S{it['season']}E{it['episode']}"
            s += " — "
        s += it.get("title") or Path(it["path"]).name
        self.setWindowTitle(f"MasFlix Player — {s}")
        self.statusBar().showMessage(s, 5000)

    def toggle_play(self):
        if self.mediaplayer.is_playing():
            self.mediaplayer.pause()
            self.btn_play.setIcon(self.icon_play)
            self._inhibit_sleep(False)  # in pausa => lascia che Windows gestisca lo schermo
        else:
            self.mediaplayer.play()
            self.btn_play.setIcon(self.icon_pause)
            self._inhibit_sleep(True)   # in riproduzione => tieni sveglio monitor e sistema

    def stop(self):
        # Segnala che è uno stop manuale (non fine naturale)
        self._manual_stop = True
        try:
            # Se sei oltre l’85% della durata, considera “vista” la puntata: pulisci la ripresa
            try:
                length = self.mediaplayer.get_length() or 0
                cur = self.mediaplayer.get_time() or 0
                if length > 0 and cur >= int(length * 0.85) and self.playlist:
                    try:
                        self._clear_resume_for(self._cur_path or str(Path(self.playlist[self.index]["path"]).resolve()))
                    except Exception:
                        pass
                    
                    try:
                        if self.playlist and 0 <= self.index < len(self.playlist):
                            self._record_last_watched(self.playlist[self.index])
                    except Exception:
                        pass

                else:
                    # Stop prima dell'85% → salva posizione esplicita (se il timer non ha fatto in tempo)
                    try:
                        self._set_resume_for(
                            self._cur_path or str(Path(self.playlist[self.index]["path"]).resolve()),
                            cur,
                            length if length > 0 else None
                        )
                    except Exception:
                        pass
            except Exception:
                pass

            # Ferma la riproduzione
            try:
                self.mediaplayer.stop()
            except Exception:
                pass

        finally:
            # Rilascia l'inibizione dello sleep di sistema
            try:
                self._inhibit_sleep(False)
            except Exception:
                pass

        # Reset UI
        try:
            self.btn_play.setIcon(self.icon_play)
            self.slider.setValue(0)
            self.lbl_elapsed.setText("00:00")
            self.lbl_total.setText("00:00")
        except Exception:
            pass


    def jump_ms(self, delta_ms: int):
        cur = self.mediaplayer.get_time()
        if cur < 0: return
        self.mediaplayer.set_time(max(0, cur + delta_ms))
        
    def _maybe_mark_last_if_near_end(self):
        """Se siamo oltre l'85% dell'episodio corrente, segna 'ultimo visto'
           e pulisci l'eventuale ripresa."""
        try:
            length = self.mediaplayer.get_length() or 0
            cur = self.mediaplayer.get_time() or 0
            if length > 0 and cur >= int(length * 0.85) and self.playlist and 0 <= self.index < len(self.playlist):
                # pulisci resume del file corrente
                try:
                    self._clear_resume_for(self._cur_path or str(Path(self.playlist[self.index]["path"]).resolve()))
                except Exception:
                    pass
                # segna come ultimo visto
                try:
                    self._record_last_watched(self.playlist[self.index])
                except Exception:
                    pass
        except Exception:
            pass


    def next_track(self):
        if not self.playlist:
            return
        # NUOVO: se siamo verso la fine, segna l'episodio come visto
        self._maybe_mark_last_if_near_end()

        if self.index < len(self.playlist) - 1:
            self.index += 1
            self.play_current()
        try:
            self._refresh_queue_list()
        except Exception:
            pass


    def prev_track(self):
        if not self.playlist:
            return
        # NUOVO: se siamo verso la fine, segna l'episodio come visto
        self._maybe_mark_last_if_near_end()

        if self.index > 0:
            self.index -= 1
            self.play_current()
        try:
            self._refresh_queue_list()
        except Exception:
            pass


    def _on_end_reached(self, event):
        # Evento da thread libVLC: rimbalza sul main-thread Qt
        QTimer.singleShot(0, self._handle_end_on_main)

    def _on_playing(self, event):
        self._inhibit_sleep(True)
        self._ending = False
        self._ended_fired = False
        QTimer.singleShot(100, self._place_overlay)
        QTimer.singleShot(200, self._raise_overlay)
        QTimer.singleShot(400, self._refresh_tracks_menu)
        # Reimposta la velocità scelta
        try:
            self.mediaplayer.set_rate(float(getattr(self, '_pending_rate', 1.0)))
            QTimer.singleShot(60, self._apply_aspect_current)
            QTimer.singleShot(80, self._apply_video_adjustments)

        except Exception:
            pass
        
    def _handle_end_on_main(self):
        # STOP manuale? Non trattarlo come "fine episodio"
        if getattr(self, "_manual_stop", False):
            self._manual_stop = False
            try:
                self.timer.stop()
            except Exception:
                pass
            self._inhibit_sleep(False)
            # niente record/next: lo ha già gestito stop()
            return

        if self._ending:
            return  # già in corso
        self._ending = True
        
        try:
            try: self.timer.stop()
            except Exception: pass

            # prudenziale: stacca listener sul media corrente
            try:
                media = self.mediaplayer.get_media()
                if media is not None:
                    em = media.event_manager()
                    try:
                        em.event_detach(vlc.EventType.MediaParsedChanged, self._on_media_parsed)
                    except Exception:
                        pass
            except Exception:
                pass
            # Segna l’episodio appena terminato come “ultimo visto”
            try:
                if self.playlist and 0 <= self.index < len(self.playlist):
                    self._record_last_watched(self.playlist[self.index])
            except Exception:
                pass
                
            # Fine naturale: elimina la posizione salvata per questo file
            try:
                if self.playlist and 0 <= self.index < len(self.playlist):
                    cur_path = str(Path(self.playlist[self.index]["path"]).resolve())
                    self._clear_resume_for(cur_path)
            except Exception:
                pass


            if self.playlist and self._autonext and (self.index < len(self.playlist) - 1):
                self.index += 1
                # Ricrea completamente il player PRIMA di caricare il prossimo
                self._recreate_player()
                # piccolo delay per lasciare “stabilizzare” libVLC
                QTimer.singleShot(60, self.play_current)
            else:
                self.statusBar().showMessage("Fine playlist", 3000)
                self._inhibit_sleep(False)
        except Exception as e:
            log(f"[WARN] _handle_end_on_main: {e}")
       
    def _autonext_next(self):
        try:
            if not self.playlist:
                return
            if self._autonext and (self.index < len(self.playlist) - 1):
                self.index += 1
                # piccola pausa/stop per evitare stati "stuck" di libVLC su alcuni file
                try:
                    self.mediaplayer.stop()
                except Exception:
                    pass
                QTimer.singleShot(50, self.play_current)
            else:
                self.statusBar().showMessage("Fine playlist", 3000)
        except Exception as e:
            log(f"[WARN] autonext_next: {e}")
            
            
    def changeEvent(self, e):
        # Quando la finestra guadagna/perde attivazione, riallinea l’overlay
        if e.type() == QEvent.ActivationChange:
            self._sync_overlay_visibility()
            if not self.isActiveWindow():
                try: self._idle_hide_timer.stop()
                except Exception: pass
                try:
                    self.video_frame.unsetCursor()
                    self.unsetCursor()
                except Exception:
                    pass
        super().changeEvent(e)

    def hideEvent(self, e):
        try:
            if hasattr(self, "_ov_keepalive"): self._ov_keepalive.stop()
            if hasattr(self, "_ov") and self._ov: self._ov.hide()
        except Exception:
            pass
        super().hideEvent(e)

    def showEvent(self, e):
        super().showEvent(e)
        self._sync_overlay_visibility()
        try:
            if hasattr(self, "_ov_keepalive"): self._ov_keepalive.start()
            QTimer.singleShot(50, self._raise_overlay)
        except Exception:
            pass




    # -------- Tracce in menu --------
    
        # -------- Tracce: aggancio eventi/parsing + fallback polling --------
    def _on_media_parsed(self, ev):
        # Chiamato quando libVLC ha finito di parsare il media
        QTimer.singleShot(0, self._refresh_tracks_menu)

    def _have_any_tracks(self) -> bool:
        """True se libVLC riporta almeno 1 traccia audio o sottotitolo."""
        try:
            has_audio = False
            desc = self.mediaplayer.audio_get_track_description()
            if desc:
                for _ in desc:
                    has_audio = True
                    break
            has_subs = False
            subs = self.mediaplayer.video_get_spu_description()
            if subs:
                for _ in subs:
                    has_subs = True
                    break
            return has_audio or has_subs
        except Exception:
            return False

    def _probe_tracks_once(self):
        # Polling di backup: aggiorna menu e smette appena trova qualcosa
        self._refresh_tracks_menu()
        self._tracks_probe_tries += 1
        if self._have_any_tracks() or self._tracks_probe_tries >= 25:  # ~25 * 300ms ≈ 7.5s
            self._tracks_probe.stop()

    def _kick_tracks_refresh(self):
        """Aggancia MediaParsedChanged e avvia un polling di backup."""
        try:
            media = self.mediaplayer.get_media()
            if media is not None:
                em = media.event_manager()
                em.event_attach(vlc.EventType.MediaParsedChanged, self._on_media_parsed)
                # parsing asincrono (non blocca la UI). Se non disponibile, ignora.
                try:
                    media.parse_async()
                except Exception:
                    pass
        except Exception:
            pass

        # fallback polling: ogni 300ms prova a popolare il menu finché compaiono le tracce
        if not hasattr(self, "_tracks_probe"):
            self._tracks_probe = QTimer(self)
            self._tracks_probe.setInterval(300)
            self._tracks_probe.timeout.connect(self._probe_tracks_once)
        self._tracks_probe_tries = 0
        self._tracks_probe.start()


    # -------- Scaletta (queue) --------
    def _build_queue_ui(self) -> QWidget:
        panel = QWidget(self)
        lay = QVBoxLayout(panel)
        lay.setContentsMargins(8, 8, 8, 8)
        lay.setSpacing(6)

        # Bottoni
        row = QHBoxLayout()
        btn_open = QPushButton("Apri…")
        btn_add  = QPushButton("Aggiungi…")
        btn_rem  = QPushButton("Rimuovi")
        btn_clr  = QPushButton("Svuota")
        row.addWidget(btn_open); row.addWidget(btn_add); row.addWidget(btn_rem); row.addWidget(btn_clr)
        lay.addLayout(row)

        # Lista
        self.queue_list = QListWidget()
        self.queue_list.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.queue_list.itemDoubleClicked.connect(self._queue_double_clicked)
        lay.addWidget(self.queue_list, 1)

        btn_open.clicked.connect(self._queue_open_files)
        btn_add.clicked.connect(self._queue_add_files)
        btn_rem.clicked.connect(self._queue_remove_selected)
        btn_clr.clicked.connect(self._queue_clear)

        panel.setFixedWidth(320)
        return panel

    def _toggle_queue(self, show: bool):
        try:
            if hasattr(self, "queue_panel") and self.queue_panel:
                self.queue_panel.setVisible(bool(show))
        except Exception:
            pass

    def _refresh_queue_list(self):
        try:
            self.queue_list.clear()
            for i, it in enumerate(self.playlist or []):
                series = it.get("series") or ""
                title = it.get("title") or Path(it.get("path","")).name
                label = f"{series + ' — ' if series else ''}{title}"
                self.queue_list.addItem(label)
            # evidenzia l'attuale
            if self.playlist and 0 <= self.index < len(self.playlist):
                try:
                    self.queue_list.setCurrentRow(self.index)
                except Exception:
                    pass
        except Exception:
            pass

    def _queue_open_files(self):
        fns, _ = QFileDialog.getOpenFileNames(self, "Apri video (sostituisci scaletta)",
                                              filter="Video (*.mp4 *.mkv *.avi *.mov *.wmv *.flv *.m4v);;Tutti (*.*)")
        if not fns: return
        self.playlist = [{"series":"", "season":None, "episode":None, "title":Path(fn).name, "path":fn} for fn in fns]
        self.index = 0
        self._refresh_queue_list()
        self.act_queue.setChecked(True)
        self.play_current()

    def _queue_add_files(self):
        fns, _ = QFileDialog.getOpenFileNames(self, "Aggiungi alla scaletta",
                                              filter="Video (*.mp4 *.mkv *.avi *.mov *.wmv *.flv *.m4v);;Tutti (*.*)")
        if not fns: return
        if not self.playlist:
            self.playlist = []
        for fn in fns:
            self.playlist.append({"series":"", "season":None, "episode":None, "title":Path(fn).name, "path":fn})
        if len(self.playlist) == len(fns):
            self.index = 0  # prima volta
            self.play_current()
        self._refresh_queue_list()
        self.act_queue.setChecked(True)

    def _queue_remove_selected(self):
        if not getattr(self, "queue_list", None): return
        rows = sorted({i.row() for i in self.queue_list.selectedIndexes()}, reverse=True)
        if not rows: return
        for r in rows:
            if 0 <= r < len(self.playlist):
                del self.playlist[r]
                if r < self.index:
                    self.index -= 1
                elif r == self.index:
                    # se rimuovo l'attuale, prova a riprodurre quello in nuova posizione
                    self.index = max(0, min(self.index, len(self.playlist)-1))
        self._refresh_queue_list()

    def _queue_clear(self):
        self.playlist = []
        self.index = 0
        try:
            self.stop()
        except Exception:
            pass
        self._refresh_queue_list()

    def _queue_double_clicked(self, item):
        row = self.queue_list.row(item)
        if 0 <= row < len(self.playlist):
            self.index = row
            self.play_current()


    def _refresh_tracks_menu(self):
        self.menu_audio.clear()
        grp_aud = QActionGroup(self.menu_audio); grp_aud.setExclusive(True)
        try:
            desc = self.mediaplayer.audio_get_track_description()
            items = []
            if desc:
                for d in desc:
                    try: tid = int(d[0]); tname = str(d[1].decode() if hasattr(d[1], "decode") else d[1])
                    except Exception:
                        tid = int(getattr(d, "id", -1)); tname = str(getattr(d, "name", ""))
                    items.append((tid, tname))
            cur = self.mediaplayer.audio_get_track()
            if not items: self.menu_audio.addAction("(Nessuna traccia)").setEnabled(False)
            for tid, name in items:
                act = QAction(f"{name} [{tid}]", self, checkable=True)
                act.setChecked(tid == cur)
                act.triggered.connect(lambda _=False, x=tid: self.mediaplayer.audio_set_track(int(x)))
                grp_aud.addAction(act); self.menu_audio.addAction(act)
        except Exception:
            self.menu_audio.addAction("(Errore tracce audio)").setEnabled(False)

        self.menu_subs.clear()
        grp_sub = QActionGroup(self.menu_subs); grp_sub.setExclusive(True)
        try:
            subs = self.mediaplayer.video_get_spu_description()
            items = []
            if subs:
                for s in subs:
                    try: sid = int(s[0]); sname = str(s[1].decode() if hasattr(s[1], "decode") else s[1])
                    except Exception:
                        sid = int(getattr(s, "id", -1)); sname = str(getattr(s, "name", ""))
                    items.append((sid, sname))
            if not any(sid == -1 for sid,_ in items): items.insert(0, (-1, "Off"))
            if not any(sid == 0 for sid,_ in items):  items.insert(1, (0, "Auto"))
            cur = self.mediaplayer.video_get_spu()
            if not items: self.menu_subs.addAction("(Nessuna traccia)").setEnabled(False)
            for sid, name in items:
                act = QAction(f"{name} [{sid}]", self, checkable=True)
                act.setChecked(sid == cur)
                act.triggered.connect(lambda _=False, x=sid: self.mediaplayer.video_set_spu(int(x)))
                grp_sub.addAction(act); self.menu_subs.addAction(act)
        except Exception:
            self.menu_subs.addAction("(Errore sottotitoli)").setEnabled(False)

    # -------- Time/volume UI --------
    def update_ui(self):
        if not self.mediaplayer:
            return

        try:
            length = self.mediaplayer.get_length()
            cur = self.mediaplayer.get_time()
        except Exception:
            return
        # --- Salva posizione ogni ~2s mentre riproduce ---
        try:
            # Salva anche se la durata non è ancora nota: metti len=None in quel caso
            if self.mediaplayer.is_playing() and cur is not None and cur >= 0 and self._cur_path:
                if (self._last_resume_save_ms < 0) or (abs(cur - self._last_resume_save_ms) >= 2000):
                    self._set_resume_for(self._cur_path, cur, length if (length and length > 0) else None)
                    self._last_resume_save_ms = cur
        except Exception:
            pass



        # Aggiorna la posizione della slider solo se NON sto trascinando
        if length > 0 and not getattr(self, "_is_dragging_slider", False):
            pos = int((cur / max(1, length)) * 1000)
            pos = max(0, min(1000, pos))
            bs = self.slider.blockSignals(True)   # evita loop di segnali
            self.slider.setValue(pos)
            self.slider.blockSignals(bs)

        # Se sto trascinando, mostra l’anteprima; altrimenti il tempo reale
        if getattr(self, "_is_dragging_slider", False):
            cur_preview = getattr(self, "_drag_preview_ms", None)
        else:
            cur_preview = None
        cur_display = cur_preview if (cur_preview is not None) else cur

        # Label tempo (usa l’anteprima durante il drag)
        self.lbl_elapsed.setText(self._fmt_ms(cur_display))
        self.lbl_total.setText(self._fmt_ms(length))


        # Icona Play/Pausa coerente con lo stato del player
        self.btn_play.setIcon(self.icon_pause if self.mediaplayer.is_playing() else self.icon_play)

        # --- Rilevazione fine episodio via polling (fallback robusto) ---
        try:
            state = self.mediaplayer.get_state()
        except Exception:
            state = None

        if (not getattr(self, "_ending", False)
            and not getattr(self, "_ended_fired", False)
            and not getattr(self, "_is_dragging_slider", False)):

            ended = False
            # Fine “ufficiale” di libVLC, se disponibile
            if state in (vlc.State.Ended, vlc.State.Stopped):
                ended = True
            # Oppure siamo praticamente al termine (tolleranza 800 ms)
            elif (length > 0) and (cur >= max(0, length - 800)):
                ended = True

            if ended:
                self._ended_fired = True
                QTimer.singleShot(0, self._handle_end_on_main)


    def _fmt_ms(self, ms):
        if ms is None or ms < 0: return "00:00"
        s = ms // 1000; h = s // 3600; m = (s % 3600) // 60; s = s % 60
        return f"{h:02d}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"

    def _slider_pressed(self):
        self._is_dragging_slider = True
        # Calcola e mostra subito l’anteprima al valore attuale del cursore
        self._slider_seek_to(self.slider.value(), live=False)
        # Avvia subito un primo seek live coerente con la posizione attuale
        if self._scrub_live:
            length = self.mediaplayer.get_length()
            if length and length > 0:
                t = int((self.slider.value() / 1000.0) * length)
                self._schedule_live_seek(t)


    def _slider_released(self):
        self._is_dragging_slider = False
        self._hide_seek_hint()
        # Seek finale preciso (copre l’ultimo step se il timer non è ancora scattato)
        self._slider_seek_to(self.slider.value(), live=True)
        # Pulisci coda scrubbing
        try:
            self._scrub_timer.stop()
        except Exception:
            pass
        self._pending_seek_ms = None
        self._drag_preview_ms = None


    def _slider_moved(self, value):
        if self._is_dragging_slider:
            # Aggiorna anteprima + tooltip
            self._slider_seek_to(value, live=False)
            # Scrubbing live: programma un seek in tempo reale (throttled)
            if self._scrub_live:
                length = self.mediaplayer.get_length()
                if length and length > 0:
                    t = int((value / 1000.0) * length)
                    self._schedule_live_seek(t)


    def _slider_seek_to(self, value, live=True):
        length = self.mediaplayer.get_length()
        if length and length > 0:
            t = int((value / 1000.0) * length)
            # durante il drag aggiorno l’anteprima e il tooltip
            if not live:
                self._drag_preview_ms = t
                self._show_seek_hint(t)
                # aggiorna subito la label centrale
                self.lbl_elapsed.setText(self._fmt_ms(t))
                self.lbl_total.setText(self._fmt_ms(length))

            else:
                self.mediaplayer.set_time(t)
                
    def _schedule_live_seek(self, ms: int):
        """Accoda un seek live durante il drag (con throttling)."""
        if not self._scrub_live or not getattr(self, "mediaplayer", None):
            return
        self._pending_seek_ms = max(0, int(ms))
        # mentre trascini, riavvio il timer: le richieste si coalescono
        self._scrub_timer.start()

    def _do_live_seek(self):
        """Esegue il seek al tempo accodato, aggiornando il frame anche da pausa."""
        if self._pending_seek_ms is None or not getattr(self, "mediaplayer", None):
            return
        try:
            self.mediaplayer.set_time(self._pending_seek_ms)

            # Se siamo in pausa, libVLC a volte non ridisegna il frame.
            # Nudge: micro-play mutato e ritorno in pausa.
            if not self.mediaplayer.is_playing():
                try:
                    muted_was = bool(self.mediaplayer.audio_get_mute())
                except Exception:
                    muted_was = True
                try:
                    self.mediaplayer.audio_set_mute(True)
                except Exception:
                    pass

                # evita connessioni multiple al timeout
                try:
                    self._pause_nudge_timer.timeout.disconnect()
                except Exception:
                    pass

                try:
                    self.mediaplayer.set_pause(0)  # play brevissimo
                except Exception:
                    pass

                def _back_to_pause():
                    try:
                        self.mediaplayer.set_pause(1)  # pausa
                    except Exception:
                        pass
                    try:
                        self.mediaplayer.audio_set_mute(muted_was)
                    except Exception:
                        pass

                self._pause_nudge_timer.timeout.connect(_back_to_pause)
                self._pause_nudge_timer.start()
        except Exception:
            pass
           
    def _show_seek_hint(self, ms: int):
        """Mostra/aggiorna la bolla tempo sopra al pallino della slider."""
        if not hasattr(self, "_seek_hint") or self._seek_hint is None:
            return
        try:
            txt = self._fmt_ms(ms)
            self._seek_hint.setText(txt)
            self._seek_hint.adjustSize()

            # Posizione del pallino (handle) tramite QStyleOptionSlider
            opt = QStyleOptionSlider()
            self.slider.initStyleOption(opt)
            handle_rect = self.slider.style().subControlRect(
                QStyle.CC_Slider, opt, QStyle.SC_SliderHandle, self.slider
            )
            handle_center = self.slider.mapTo(self, handle_rect.center())

            # Posizioniamo la bolla centrata sopra al pallino
            x = handle_center.x() - self._seek_hint.width() // 2
            y = self.slider.mapTo(self, QPoint(0, 0)).y() - self._seek_hint.height() - 6

            # Clamp ai bordi della finestra
            x = max(4, min(self.width() - self._seek_hint.width() - 4, x))
            y = max(2, y)

            self._seek_hint.move(x, y)
            self._seek_hint.show()
        except Exception:
            pass

    def _hide_seek_hint(self):
        if hasattr(self, "_seek_hint") and self._seek_hint is not None:
            self._seek_hint.hide()
    def _show_rate_hint(self, txt: str):
        try:
            if not hasattr(self, "_rate_hint") or self._rate_hint is None:
                return
            self._rate_hint.setText(txt)
            self._rate_hint.adjustSize()
            parent = self._rate_hint_parent if hasattr(self, "_rate_hint_parent") else self
            # centra nel parent (overlay se presente)
            pr = parent.rect()
            margin_right = 16
            margin_top = 24
            x = pr.width() - self._rate_hint.width() - margin_right
            y = margin_top
            self._rate_hint.move(max(4, x), max(4, y))

            self._rate_hint.show()
            self._rate_hint.raise_()
            self._rate_hint_timer.start()
        except Exception:
            pass
            
    def _show_volume_hud(self, vol: int):
        try:
            if not hasattr(self, "_vol_hud") or self._vol_hud is None:
                return
            # allinea in alto-destra, poco sotto l'OSD velocità
            parent = self._ov if hasattr(self, "_ov") and self._ov else self
            pr = parent.rect()
            margin_right = 16
            margin_top = 24 + 36   # 24px dal bordo + ~spazio per l'OSD velocità
            x = pr.width() - self._vol_hud.width() - margin_right
            y = margin_top
            self._vol_hud.setRangeMax(self.volume.maximum())
            self._vol_hud.setValue(int(vol))
            self._vol_hud.move(max(4, x), max(4, y))
            self._vol_hud.show()
            self._vol_hud.raise_()
            self._vol_timer.start()
            
            # Mostra percentuale amplificata se > 120%
            if vol >= 120 and self._volume_amplification > 1.0:
                amplified_percent = int(120 * self._volume_amplification)
                try:
                    self.statusBar().showMessage(f"Volume: {vol}% (Amplificato: {amplified_percent}%)", 2000)
                except Exception:
                    pass
        except Exception:
            pass

    def _hide_rate_hint(self):
        try:
            if hasattr(self, "_rate_hint") and self._rate_hint:
                self._rate_hint.hide()
        except Exception:
            pass

    def _set_volume(self, v):
        v = int(v)
        # Applica amplificazione volume (stile VLC)
        # Se il volume è al 120% e c'è amplificazione, applica l'amplificazione
        if v == 120 and self._volume_amplification > 1.0:
            # Calcola il volume amplificato: 120% base × amplificazione
            amplified_volume = int(120 * self._volume_amplification)
        else:
            # Volume normale (0-120%)
            amplified_volume = v
            
        # Limita a 200% (200) per evitare distorsioni eccessive
        amplified_volume = min(amplified_volume, 200)
        
        try:
            self.mediaplayer.audio_set_volume(amplified_volume)
        except Exception:
            pass

        # Aggiorna l’indicatore inline (e, se in giro c'è ancora lbl_vol, non esplodere)
        try:
            if hasattr(self, "vol_bar"): 
                self.vol_bar.set_value(v)
            if hasattr(self, "lbl_vol"):
                self.lbl_vol.setText(f"{v}%")
        except Exception:
            pass

        # Se muovi il volume, togli il mute
        try:
            if hasattr(self, "btn_mute") and self.btn_mute.isChecked():
                self.btn_mute.blockSignals(True)
                self.btn_mute.setChecked(False)
                self.btn_mute.blockSignals(False)
                try: self.mediaplayer.audio_set_mute(False)
                except Exception: pass
            if hasattr(self, "btn_mute"):
                self.btn_mute.setIcon(self.style().standardIcon(QStyle.SP_MediaVolume))
        except Exception:
            pass

        # NIENTE HUD overlay qui (era quello "fuori campo"): rimuovi eventuali self._show_volume_hud(...)

    def _toggle_mute(self, on: bool):
        try:
            self.mediaplayer.audio_set_mute(bool(on))
        except Exception:
            pass
        # Icona
        try:
            ic = self.style().standardIcon(QStyle.SP_MediaVolumeMuted if on else QStyle.SP_MediaVolume)
            self.btn_mute.setIcon(ic)
        except Exception:
            pass
        # Indicatore inline: 0% se muto, altrimenti il valore corrente
        try:
            if hasattr(self, "vol_bar"):
                self.vol_bar.set_value(0 if on else int(self.volume.value()))
        except Exception:
            pass
        # ➜ HUD: 0% se muto, altrimenti valore corrente       
        try: self._show_volume_hud(0 if on else int(self.volume.value()))
        except Exception: 
            pass


    def change_volume(self, delta):
        current_vol = int(self.volume.value())
        new_vol = current_vol + int(delta)
        
        # Se siamo già al 120% e continuiamo a salire, aumenta l'amplificazione
        if current_vol >= 120 and delta > 0:
            # Incrementa amplificazione di 0.1 per ogni step oltre il 120%
            self._volume_amplification = min(2.0, self._volume_amplification + 0.1)
            # Mantieni il volume a 120% ma applica amplificazione
            v = 120
            # Forza l'aggiornamento del volume audio con la nuova amplificazione
            self._set_volume(v)
        # Se siamo al 120% e scendiamo, diminuisce l'amplificazione
        elif current_vol >= 120 and delta < 0:
            # Decrementa amplificazione di 0.1 per ogni step sotto il 120%
            self._volume_amplification = max(1.0, self._volume_amplification - 0.1)
            # Se l'amplificazione torna a 1.0, inizia a scendere dal 120%
            if self._volume_amplification <= 1.0:
                v = max(0, min(120, new_vol))
            else:
                v = 120
            # Forza l'aggiornamento del volume audio con la nuova amplificazione
            self._set_volume(v)
        else:
            # Volume normale (0-120%)
            v = max(0, min(120, new_vol))
            # Se scendiamo sotto il 120%, ripristina amplificazione normale
            if v < 120:
                self._volume_amplification = 1.0

        self.volume.setValue(v)
        # Salva configurazione quando cambia amplificazione
        try: self._save_cfg_now()
        except Exception: pass
        # ➜ mostra HUD (wheel, tasti ↑/↓ passano da qui)
        try: self._show_volume_hud(v)
        except Exception: pass
        
        # Aggiorna il volume audio solo se non è già stato aggiornato sopra
        if not (current_vol >= 120 and (delta > 0 or (delta < 0 and self._volume_amplification > 1.0))):
            self._set_volume(v)

    # -------- File/Sub loader --------
    def load_external_subs(self):
        fn, _ = QFileDialog.getOpenFileName(self, "Scegli sottotitoli",
                                            filter="Sottotitoli (*.srt *.ass *.ssa *.vtt *.sub *.txt);;Tutti (*.*)")
        if not fn: return
        ok = False
        try: ok = self.mediaplayer.video_set_subtitle_file(fn) == 0
        except Exception: ok = False
        if not ok and self.playlist:
            item = self.playlist[self.index]
            media = self.instance.media_new(item["path"])
            try: media.add_option(f":sub-file={fn}")
            except Exception: pass
            self.mediaplayer.set_media(media); self.mediaplayer.play()
        QTimer.singleShot(500, self._refresh_tracks_menu)

    def open_file_dialog(self):
        fn, _ = QFileDialog.getOpenFileName(self, "Apri video",
                                            filter="Video (*.mp4 *.mkv *.avi *.mov *.wmv *.flv *.m4v);;Tutti (*.*)")
        if not fn: return
        self.playlist = [{"series":"", "season":None, "episode":None, "title":Path(fn).name, "path":fn}]
        self.index = 0; self.play_current()   

    def keyPressEvent(self, e):
        self._fs_show_controls_temp()
        key = e.key()
        if   key == Qt.Key_Space: self.toggle_play()
        elif key == Qt.Key_F:     self.toggle_fullscreen()
        elif key == Qt.Key_F11:   self.toggle_fullscreen()
        elif key == Qt.Key_Escape:
            if getattr(self, "_fs", False):
                self._exit_fullscreen()
            else:
                super().keyPressEvent(e)
                return
        elif (key == Qt.Key_Return or key == Qt.Key_Enter) and (e.modifiers() & Qt.AltModifier):
            self.toggle_fullscreen()  
        elif key == Qt.Key_Right: self.jump_ms(10000)
        elif key == Qt.Key_Left:  self.jump_ms(-10000)
        elif key == Qt.Key_N:     self.next_track()
        elif key == Qt.Key_P:     self.prev_track()
        elif key == Qt.Key_M:
            try: self.mediaplayer.audio_toggle_mute()
            except Exception: pass
        elif key == Qt.Key_Up:    self.change_volume(+5)
        elif key == Qt.Key_Down:  self.change_volume(-5)
        else:
            super().keyPressEvent(e)


    def eventFilter(self, obj, event):
        # Mostra temporaneamente i controlli quando si muove/clicka sopra l'area video
        from PySide6.QtCore import QEvent
        try:
            if obj in (self, self.centralWidget(), self.video_frame) and event.type() in (QEvent.MouseMove, QEvent.HoverMove, QEvent.MouseButtonPress):
                if self._fs:
                    self._fs_show_controls_temp()
                else:
                    self._wnd_show_cursor_temp(1800)
        except Exception:
            pass

        # Rotellina volume sull'area video
        try:
            if obj is self.video_frame and event.type() == QEvent.Wheel:
                dy = event.angleDelta().y()
                self.change_volume(+2 if dy > 0 else -2)
                return True
        except Exception:
            pass

        # Drag & Drop sul video_frame
        try:
            if obj is self.video_frame and event.type() == QEvent.DragEnter:
                md = event.mimeData()
                if md and md.hasUrls():
                    for u in md.urls():
                        if u.isLocalFile() and Path(u.toLocalFile()).suffix.lower() in self._ext_video:
                            event.acceptProposedAction()
                            return True
                return False
            if obj is self.video_frame and event.type() == QEvent.Drop:
                md = event.mimeData()
                paths = []
                if md and md.hasUrls():
                    for u in md.urls():
                        if u.isLocalFile():
                            paths.append(u.toLocalFile())
                if paths:
                    self._handle_dropped_files(paths)
                    event.acceptProposedAction()
                    return True
                return False
        except Exception:
            pass

        return super().eventFilter(obj, event)
        
# ---------------- Argparse & bootstrap ----------------
def parse_args():
    ap = argparse.ArgumentParser(description="MasFlix Player (VLC)")
    ap.add_argument("--file", help="Riproduci un singolo file video")
    ap.add_argument("--catalog", help="Percorso catalogo_serie.json/anime")
    ap.add_argument("--series", help="Nome serie (match esatto, case-insensitive)")
    ap.add_argument("--series-id", help="ID univoco serie (es. TMDb)")
    ap.add_argument("--season", type=int, help="Numero stagione iniziale")
    ap.add_argument("--episode", type=int, help="Numero episodio iniziale")
    ap.add_argument("--by-file", help="Cerca questo file nel catalogo e costruisci la playlist della serie")
    ap.add_argument("--vlc-dir", help="Cartella VLC (es. C:\\Program Files\\VideoLAN\\VLC)")
    return ap.parse_args()


def build_initial_playlist_from_args(args):
    if args.file:
        f = Path(args.file)
        if not f.exists():
            raise FileNotFoundError(f"File non trovato: {args.file}")
        return ([{"series":"", "season":None, "episode":None, "title":f.name, "path":str(f)}], 0)
    if args.catalog:
        if args.by_file:
            return build_playlist_from_file_in_catalog(args.catalog, args.by_file)
        if args.series:
            return load_series_playlist(args.catalog, args.series, args.season, args.episode, series_id=args.series_id)
    return ([], 0)


if __name__ == "__main__":
    try:
        args = parse_args()
        log(f"args: {args}")
        prepare_vlc_path(args.vlc_dir)
        vlc = import_vlc_or_die()
        plist, start_idx = build_initial_playlist_from_args(args)
    except Exception as e:
        fatal("Errore in fase di avvio:\n\n" + ''.join(traceback.format_exception_only(type(e), e)))

    try:
        app = QApplication(sys.argv)
        ico = APP_DIR / "MF_Player.ico"
        if ico.exists():
            app.setWindowIcon(QIcon(str(ico)))

        w = MasFlixPlayer(playlist=plist, start_index=start_idx)
        w.show()
        QTimer.singleShot(0, lambda: (w.raise_(), w.activateWindow()))
        rc = app.exec()

        log(f"Chiusura app rc={rc}")
        sys.exit(rc)
    except Exception as e:
        fatal("Eccezione non gestita:\n\n" + traceback.format_exc())