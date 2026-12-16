"""Create the same local Downloads archive as the portable workstation tool."""
import os
from pathlib import Path
import re
import subprocess
import threading


import json
import time
import uuid


PROFILE_ROOT = Path("C:/RADIOTERAPIA_AI")
START_ID = "RADAI_PERFIL_ABERTURA"
START_NS = "RADAI_PERFIL_ABERTURA_NS"
_USE_LOCK = threading.Lock()
_USE_EVENTS = ("clique", "janela_aberta", "painel_pronto", "selecao_aceita", "primeira_imagem", "motor_apto")


def _use_folder():
    value = os.environ.get("RADAI_DESEMPENHO_DIR")
    path = Path(value) if value else PROFILE_ROOT / "LOCAL_SUITE/calibracao/desempenho"
    path = path.resolve()
    if not path.is_relative_to(PROFILE_ROOT.resolve()) or path == PROFILE_ROOT.resolve():
        raise ValueError("Invalid local performance folder")
    import radai_archive
    if radai_archive.em_pasta_sincronizada(str(path))[0]:
        raise ValueError("Synchronized performance folder")
    return path


def start_profile(start_ns=None):
    return {START_ID: uuid.uuid4().hex, START_NS: str(start_ns or time.monotonic_ns())}


def use_event(event, environment=None, now_ns=None):
    """Record the first occurrence only. A missing event stays missing on failure."""
    environment = os.environ if environment is None else environment
    token = environment.get(START_ID, "")
    if event not in _USE_EVENTS or not re.fullmatch(r"[0-9a-f]{32}", token):
        return False
    try:
        elapsed = (time.monotonic_ns() if now_ns is None else now_ns) - int(environment[START_NS])
        if elapsed < 0:
            return False
        with _USE_LOCK:
            path = _use_folder() / ("abertura-" + token + ".json")
            path.parent.mkdir(parents=True, exist_ok=True)
            if path.is_file():
                old = json.loads(path.read_bytes())
                marks = {k: old["marcos_ms"][k] for k in _USE_EVENTS
                         if type(old.get("marcos_ms", {}).get(k)) is int}
            else:
                marks = {}
            if event in marks:
                return True
            marks[event] = 0 if event == "clique" else round(elapsed / 1_000_000)
            tmp = path.with_suffix(".json." + uuid.uuid4().hex + ".part")
            try:
                with tmp.open("x", encoding="ascii") as output:
                    json.dump({"schema": "local-suite.abertura/1", "marcos_ms": marks}, output)
                os.replace(tmp, path)
            finally:
                tmp.unlink(missing_ok=True)
        return True
    except (OSError, ValueError, TypeError, KeyError, ImportError, RuntimeError):
        return False


_BUSY = threading.Lock()
_NAME = re.compile(r"LocalSuite-Diagnostico-\d{8}T\d{6}Z-[a-f0-9]{8}\.zip", re.ASCII | re.IGNORECASE)


def installation_root():
    here = Path(__file__).resolve().parent
    if here.name == "app" and (here.parent / "entrega.txt").is_file():
        return here.parent
    return here


def _valid_click(sample):
    return (isinstance(sample, dict) and set(sample) == {"mode", "device", "ms", "requested", "edge_contacts"}
            and sample["mode"] in ("single", "queue") and sample["device"] in ("gpu", "cpu", "unknown")
            and all(type(sample[k]) is int for k in ("ms", "requested", "edge_contacts"))
            and 0 <= sample["ms"] <= 86400000 and 1 <= sample["requested"] <= 512
            and 0 <= sample["edge_contacts"] <= sample["requested"])


def note_click(mode, device, elapsed, structures, contacts):
    """Amostras técnicas locais e limitadas. Sem nomes, coordenadas ou referências ao caso."""
    try:
        if not os.environ.get("RADAI_DESEMPENHO_DIR") and not Path(__file__).resolve().is_relative_to(PROFILE_ROOT.resolve()):
            return
        device = str(device).lower().split(":", 1)[0]
        bucket = "gpu" if device in ("gpu", "cuda") else "cpu" if device == "cpu" else "unknown"
        ms = round(elapsed*1000)
        sample = {"mode": mode, "device": bucket, "ms": ms, "requested": int(structures), "edge_contacts": int(contacts)}
        if not _valid_click(sample):
            return
        with _USE_LOCK:
            path = _use_folder() / "click-ai.json"
            path.parent.mkdir(parents=True, exist_ok=True)
            if path.is_symlink() or path.resolve() != path:
                return
            rows = []
            if path.is_file() and path.stat().st_size < 65536:
                try:
                    old = json.loads(path.read_bytes())
                    if old.get("schema") == "local-suite.click-stats/1" and isinstance(old.get("samples"), list):
                        rows = [row for row in old["samples"][-63:] if _valid_click(row)]
                except (ValueError, AttributeError, RecursionError):
                    pass
            temp = path.with_suffix("." + uuid.uuid4().hex + ".part")
            try:
                with temp.open("x", encoding="ascii") as file:
                    json.dump({"schema":"local-suite.click-stats/1", "samples":rows+[sample]}, file)
                os.replace(temp, path)
            finally:
                temp.unlink(missing_ok=True)
    except Exception:

        return



def _feedback_counts(root):
    """Totais locais. A confirmação do receptor não prova o arquivamento no GitHub."""
    import sqlite3
    from contextlib import closing

    db = (root / "registro" / "feedback-v1.sqlite3").absolute()
    try:
        if not db.is_file() or db.resolve() != db or db.stat().st_size > 16 * 1024**2:
            return None
        now = int(time.time())
        with closing(sqlite3.connect(db.as_uri() + "?mode=ro", uri=True, timeout=0.2)) as con:
            con.execute("PRAGMA trusted_schema=OFF")
            if not con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='reports'").fetchone():
                return None
            counts = con.execute("SELECT count(CASE WHEN done=1 THEN 1 END), count(CASE WHEN done=0 THEN 1 END) "
                                 "FROM reports WHERE updated BETWEEN ? AND ?", (now-30*86400, now)).fetchone()
        return "%d:%d" % counts
    except (OSError, ValueError, RuntimeError, sqlite3.Error):
        return None


def collect(root=None, downloads=None):
    if not _BUSY.acquire(blocking=False):
        return {"ok": False, "code": "BUSY"}
    try:
        from radai_bridge_entrada import pasta_downloads

        root = Path(root) if root is not None else installation_root()
        target = Path(downloads if downloads is not None else pasta_downloads())
        script = root / "tools" / "Diagnostico-Local-Suite.ps1"
        shell = Path(os.environ["SystemRoot"]) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
        env = os.environ.copy()
        env.pop("LS_DIAG_FEEDBACK_COUNTS", None)
        counts = _feedback_counts(root)
        if counts is not None:
            env["LS_DIAG_FEEDBACK_COUNTS"] = counts
        result = subprocess.run(
            [str(shell), "-NoLogo", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
             "-File", str(script), "-InstallRoot", str(root), "-OutputDir", str(target), "-Quiet"],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            env=env, timeout=75, creationflags=subprocess.CREATE_NO_WINDOW, check=False,
        )
        filename = result.stdout.decode("ascii", errors="replace").strip()
        if result.returncode or not _NAME.fullmatch(filename) or not (target / filename).is_file():
            return {"ok": False, "code": "WRITE_FAILED"}
        return {"ok": True, "file": filename}
    except (OSError, KeyError, subprocess.TimeoutExpired):
        return {"ok": False, "code": "WRITE_FAILED"}
    finally:
        _BUSY.release()

