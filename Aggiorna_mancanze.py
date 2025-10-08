import os
import re
import sys
import shutil
import subprocess
import argparse


def base_dir() -> str:
    # Se congelato (PyInstaller), usa la cartella dell'eseguibile
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    # Altrimenti usa la cartella del file sorgente
    return os.path.dirname(os.path.abspath(__file__))


ROOT = base_dir()


def find_cataloga_serie(root: str) -> str:
    # Tenta nomi comuni; se non trovati, prova a cercare per pattern
    candidates = [
        "Cataloga_Serie.py",
        "Cataloga_Serie.pyw",
        "Cataloga_Serie_.py",
        "Cataloga_Serie_prima di Firefly.py",
    ]
    for name in candidates:
        p = os.path.join(root, name)
        if os.path.exists(p):
            return p
    # Fallback: cerca qualsiasi file che inizi per "Cataloga_Serie" e termini per .py/.pyw
    for fn in os.listdir(root):
        low = fn.lower()
        if low.startswith("cataloga_serie") and (low.endswith(".py") or low.endswith(".pyw")):
            return os.path.join(root, fn)
    # Default
    return os.path.join(root, "Cataloga_Serie.py")


SRC_FILE = find_cataloga_serie(ROOT)
DST_FILE = os.path.join(ROOT, "Verifica_mancanze.py")


SECTION_PATTERNS = {
    # Usa DOTALL per includere qualsiasi contenuto multilinea fino alla chiusura
    "CONTAINER_FOLDERS": r"(?ms)^\s*CONTAINER_FOLDERS\s*=\s*\[.*?\]",
    "override_series_ids": r"(?ms)^\s*override_series_ids\s*=\s*\{.*?\}",
    "override_season_ids": r"(?ms)^\s*override_season_ids\s*=\s*\{.*?\}",
    "override_episode_ids": r"(?ms)^\s*override_episode_ids\s*=\s*\{.*?\}",
}


def _escape_single_backslashes(block: str) -> str:
    """Raddoppia i backslash singoli per evitare invalid escape sequence.
    Non modifica quelli già doppi."""
    # Raddoppia SEMPRE i backslash singoli, ovunque siano nel blocco
    return re.sub(r"(?<!\\)\\(?!\\)", r"\\\\", block)

def _normalize_block_for_compare(block: str | None) -> str:
    if not block:
        return ""
    # Applica escaping e trim per confronti idempotenti
    return _escape_single_backslashes(block).strip()


def read_text(path: str) -> str:
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


def write_text(path: str, text: str) -> None:
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def extract_sections(text: str) -> dict:
    res = {}
    for key, pat in SECTION_PATTERNS.items():
        m = re.search(pat, text)
        res[key] = m.group(0) if m else None
    return res


def replace_section(text: str, key: str, new_block: str) -> str:
    pat = SECTION_PATTERNS[key]
    if re.search(pat, text):
        return re.sub(pat, new_block, text)
    else:
        # Se non esiste, inseriscilo in testa al file con una riga vuota
        return new_block + "\n\n" + text


def ensure_backup(path: str) -> str:
    base, ext = os.path.splitext(path)
    bak = f"{base}.bak{ext}"
    shutil.copy2(path, bak)
    return bak


def _python_cmd_for_build() -> str:
    # Se siamo in eseguibile PyInstaller, sys.executable punta a Aggiorna_mancanze.exe.
    # In tal caso usiamo il launcher 'py' su Windows (se disponibile) oppure 'python'.
    if getattr(sys, "frozen", False):
        return "py" if shutil.which("py") else (shutil.which("python") or "python")
    return sys.executable


def compile_verifica(dst_file: str) -> int:
    # Compila sempre onefile nello stesso percorso della cartella corrente ROOT
    cmd = [
        _python_cmd_for_build(),
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--onefile",
        "--clean",
        "--name","Verifica_mancanze",
        # Colleziona i dati per librerie usate da guessit
        "--collect-all","babelfish",
        "--collect-all","guessit",
        "--collect-all","rebulk",
        "--distpath",
        ".",
        "--workpath",
        os.path.join("build", "_agg_mancanze"),
        "--specpath",
        os.path.join("build", "_agg_mancanze"),
        dst_file,
    ]
    # Icona se presente
    ico_path = os.path.join(ROOT, "MasFlix.ico")
    if os.path.exists(ico_path):
        # Usa la forma --icon=... per evitare che PyInstaller lo tratti come script
        icon_opt = f"--icon={ico_path}"
        # Inserisci prima dello script
        cmd.insert(-1, icon_opt)
    try:
        proc = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
        # stampa sempre lo stdout per diagnosi
        print(proc.stdout)
        if proc.returncode != 0:
            print(proc.stderr)
        return proc.returncode
    except Exception as e:
        print(f"[ERRORE] Compilazione fallita: {e}")
        return 1


def _parse_args():
    p = argparse.ArgumentParser(description="Sincronizza blocchi da Cataloga_Serie a Verifica_mancanze e compila l'exe")
    p.add_argument("--build-when-unchanged", action="store_true",
                   help="Compila anche se non vengono rilevate differenze")
    p.add_argument("--verbose", action="store_true", help="Stampa dettagli su sezioni trovate e confronto")
    return p.parse_args()


def main() -> int:
    args = _parse_args()
    if not os.path.exists(SRC_FILE):
        print(f"[ERRORE] Sorgente non trovato: {SRC_FILE}")
        return 2
    if not os.path.exists(DST_FILE):
        print(f"[ERRORE] Destinazione non trovata: {DST_FILE}")
        return 3

    src_text = read_text(SRC_FILE)
    dst_text = read_text(DST_FILE)

    src_sec = extract_sections(src_text)
    dst_sec = extract_sections(dst_text)

    if args.verbose:
        for key in SECTION_PATTERNS.keys():
            s_present = src_sec.get(key) is not None
            d_present = dst_sec.get(key) is not None
            print(f"[DBG] {key}: src={'OK' if s_present else 'MANCANTE'} dst={'OK' if d_present else 'MANCANTE'}")

    to_update = {}
    for key in SECTION_PATTERNS.keys():
        s_block_raw = src_sec.get(key)
        d_block_raw = dst_sec.get(key)
        s_norm = _normalize_block_for_compare(s_block_raw)
        d_norm = _normalize_block_for_compare(d_block_raw)
        if s_norm and s_norm != d_norm:
            to_update[key] = s_norm
        elif args.verbose:
            print(f"[DBG] {key}: nessuna differenza")

    if not to_update:
        print("[INFO] Nessuna differenza trovata. Nessun aggiornamento necessario.")
        if args.build_when_unchanged:
            rc = compile_verifica(os.path.basename(DST_FILE))
            if rc == 0:
                print("[OK] Compilazione completata.")
            else:
                print("[WARN] Compilazione terminata con errori.")
            return rc
        # Salta la compilazione se non richiesto
        return 0

    # Backup e sostituzione sezioni
    ensure_backup(DST_FILE)
    new_text = dst_text
    for key, block in to_update.items():
        block = _escape_single_backslashes(block) # sistemo i backslash
        new_text = replace_section(new_text, key, block)

    write_text(DST_FILE, new_text)
    print(f"[OK] Aggiornato: {os.path.basename(DST_FILE)}")

    # Compila nello stesso percorso (ROOT)
    rc = compile_verifica(os.path.basename(DST_FILE))
    if rc == 0:
        print("[OK] Compilazione completata.")
    else:
        print("[WARN] Compilazione terminata con errori.")
    return rc


if __name__ == "__main__":
    sys.exit(main())
