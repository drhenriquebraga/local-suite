import hashlib
import http.client
import json
import os
from pathlib import Path
import platform
import queue
import re
import sqlite3
import sys
import tempfile
import threading
import time
import uuid
import zipfile

TASKS = frozenset(('cubero_hn', 'cads_558', 'cads_556_prostate', 'moose_lv', 'total_v3', 'total',
                   'hnlnl', 'neuro', 'lung', 'headneck_muscles', 'head_glands_cavities', 'headneck_bones_vessels'))
STRUCTURES = {'optic_chiasm': 'optic_chiasm', 'brainstem': 'brainstem', 'brain_brainstem': 'brainstem',
              'spinal_cord': 'spinal_cord', 'tronco_cerebral': 'brainstem', 'medula_espinhal': 'spinal_cord'}
for _side, _pt in (('left', 'e'), ('right', 'd')):
    for _roi, _aliases in (('orbit', ('orbit', 'orbita')), ('eye', ('eye', 'olho', 'globo_ocular')),
                           ('optic_nerve', ('optic_nerve', 'nervo_optico')),
                           ('lens', ('lens', 'eye_lens', 'cristalino'))):
        for _alias in _aliases:
            for _suffix in (_side, _pt):
                STRUCTURES[_alias + '_' + _suffix] = _roi + '_' + _side

_TG = {'spinalcord': 'spinal_cord', 'opticchiasm': 'optic_chiasm', 'brainstem': 'brainstem'}
for _code, _key in (('eye', 'eye'), ('lens', 'lens'), ('opticnrv', 'optic_nerve'), ('orbit', 'orbit')):
    for _abbr, _side in (('l', 'left'), ('r', 'right')):
        _TG[_code + '_' + _abbr] = _key + '_' + _side
for _code, _key in _TG.items():
    for _suffix in ('', '_ai', '_ts', '_nv', '_cds', '_cub', '_558'):
        STRUCTURES[_code + _suffix] = _key

_CODES = re.compile(r'\b(winerror|errno)\s+([0-9]{1,5})\b')
_SYSTEM = {'winerror': {'5': 'permissions', '8': 'memory', '14': 'memory', '112': 'disk', '1455': 'memory'},
           'errno': {'12': 'memory', '13': 'permissions', '28': 'disk'}}
_SKIP = ('inelegivel', 'not_applicable', 'cancelled', 'cancelado', 'canceled')
_HINTS = ('memory', 'permissions', 'timeout', 'disk', 'model', 'laterality')
_CATEGORIES = (
    ('disk', ('disk_full', 'enospc', 'no space left', 'temporariocurto', 'espaço em disco')),
    ('permissions', ('permissionerror', 'access denied', 'destinosemescrita', 'acesso negado')),
    ('memory', ('memoryerror', 'out of memory', 'unable to allocate', 'memória', 'memoria', 'cuda oom', 'bad_alloc', 'cannot allocate memory', 'paging file', 'commit limit')),
    ('timeout', ('timeout', 'tempo limite', 'travou', 'travada')),
    ('laterality', ('lateralidade_recusada', 'lateralidade')),
    ('model', ('pacote_incompleto', 'peso incompleto', 'missing_weights', 'modelo ausente', 'pesoincompleto')),
)
_VERSION = re.compile(r'[0-9]{1,4}(?:\.[0-9]{1,4}){1,3}\Z')
_HOST = 'drhenriquebraga.com.br'
_PATH = '/_distribuicao/radioterapia-ai/local-suite/feedback/v1/'
_QUEUE = queue.Queue(maxsize=32)
_LOCK = threading.Lock()
_worker = None


def _version(value):
    return value if isinstance(value, str) and _VERSION.fullmatch(value) else 'unknown'


def _band(mib):
    if type(mib) is not int or not 0 <= mib < 2**52:
        return 'unknown'
    for limit, label in ((8, 'lt8'), (16, '8-15'), (32, '16-31'), (64, '32-63')):
        if mib < 1024 * limit:
            return label
    return '64plus'


def _object(value):
    return value if isinstance(value, dict) else {}


def _diagnostics(report, collection):
    installation = _object(report.get('installation'))
    adapters = _object(report.get('graphics')).get('adapters')
    adapters = [_object(a) for a in adapters[:16]] if isinstance(adapters, list) else []
    def vram(adapter):
        value = adapter.get('registry_vram_mib')
        return value if type(value) is int and value > 0 else 0
    adapter = max(adapters, key=vram, default={})
    vendor = adapter.get('vendor')
    signals = _object(report.get('incident_signals'))
    counts = _object(signals.get('matches'))
    write = 'unknown'
    if type(signals.get('sources_read')) is int and signals['sources_read'] > 0:
        disk, denied = counts.get('disk_full'), counts.get('access_denied')
        if type(disk) is int and type(denied) is int:
            write = 'disk_full' if disk > 0 else 'access_denied' if denied > 0 else 'none'
    return {
        'collection': collection, 'python': '%s.%s' % sys.version_info[:2],
        'os': {'win32': 'windows', 'linux': 'linux', 'darwin': 'macos'}.get(sys.platform, 'other'),
        'arch': {'amd64': 'x64', 'x86_64': 'x64', 'aarch64': 'arm64', 'arm64': 'arm64',
                 'i386': 'x86', 'i686': 'x86', 'x86': 'x86'}.get(platform.machine().lower(), 'other'),
        'ram_gib_band': _band(_object(report.get('memory')).get('physical_total_mib')),
        'disk_free_gib_band': _band(_object(_object(report.get('disk')).get('installation')).get('available_mib')),
        'vram_gib_band': _band(vram(adapter) or None),
        'gpu': vendor if vendor in ('nvidia', 'amd', 'intel', 'microsoft', 'other') else 'unknown',
        'installed_bundle': _version(installation.get('installed_bundle')),
        'lung_bundle': _version(_object(installation.get('lung')).get('weight_bundle_version')),
        'neuro_bundle': _version(_object(installation.get('neuro')).get('weight_bundle_version')),
        'write_problem': write,
    }


def _collect():
    import radai_archive
    import radai_station_report
    try:
        if radai_archive.em_pasta_sincronizada(tempfile.gettempdir())[0]:
            return _diagnostics({}, 'unavailable')
        with tempfile.TemporaryDirectory(prefix='suite-feedback-') as scratch:
            result = radai_station_report.collect(downloads=scratch)
            if not result.get('ok'):
                return _diagnostics({}, {'BUSY': 'busy', 'WRITE_FAILED': 'write_failed'}.get(result.get('code'), 'unavailable'))
            name = result['file']
            if Path(name).name != name:
                raise ValueError('filename')
            with zipfile.ZipFile(Path(scratch) / name) as archive:
                record = archive.getinfo('diagnostico.json')
                if record.file_size > 4 * 1024**2:
                    raise ValueError('size')
                report = json.loads(archive.read(record).decode('utf-8-sig'))
                if _object(report).get('schema') != 'local-suite.station-diagnostics/2':
                    raise ValueError('schema')
            return _diagnostics(report, 'ok')
    except Exception:
        return _diagnostics({}, 'unavailable')


def _send(payload, config, scope):
    body = json.dumps(payload, ensure_ascii=True, separators=(',', ':')).encode('ascii')
    if len(body) > 2048:
        return False
    connection = http.client.HTTPSConnection(_HOST, timeout=5)
    try:
        connection.request('HEAD', _PATH)
        response = connection.getresponse()
        try:
            if response.status not in (200, 204) or response.getheader('X-Local-Suite-Feedback') != '1':
                return False
            response.read()
        finally:
            response.close()
        if not scope or _consent(config) != scope:
            return False
        connection.request('POST', _PATH, body, {'Content-Type': 'application/json'})
        return connection.getresponse().status in (200, 201, 202, 204)
    finally:
        connection.close()


def _consent(config):
    import radai_config
    return radai_config.escopo_relatos(config)


def _deliver(config, scope, key, details):
    import radai_archive
    import radai_version
    version = _version(radai_version._entrega_txt())
    if not scope or _consent(config) != scope or version == 'unknown':
        return
    folder = Path(config).resolve().parent / 'registro'
    if radai_archive.em_pasta_sincronizada(str(folder))[0]:
        return
    folder.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(str(folder / 'feedback-v1.sqlite3'), timeout=2)
    try:
        with db:
            db.execute('CREATE TABLE IF NOT EXISTS reports (k TEXT PRIMARY KEY, id TEXT NOT NULL, updated INTEGER NOT NULL, done INTEGER NOT NULL)')
            now = int(time.time())
            db.execute('DELETE FROM reports WHERE updated < ?', (now - 30*86400,))
            claim = db.execute('INSERT OR IGNORE INTO reports VALUES (?,?,?,0)', (key, str(uuid.uuid4()), now))
            if not claim.rowcount and not db.execute('UPDATE reports SET updated=? WHERE k=? AND done=0 AND updated<?',
                                                      (now, key, now-180)).rowcount:
                return
            event_id = db.execute('SELECT id FROM reports WHERE k=?', (key,)).fetchone()[0]
        payload = dict(details, schema='local-suite/failure-report/1', event_id=event_id, suite_version=version,
                       diagnostics=_collect())
        for attempt in range(2):
            if _consent(config) != scope:
                return
            try:
                accepted = _send(payload, config, scope)
            except (OSError, http.client.HTTPException):
                accepted = False
            if accepted:
                with db:
                    db.execute('UPDATE reports SET done=1 WHERE k=?', (key,))
                return
            if not attempt:
                time.sleep(1)
    finally:
        db.close()


def _run():
    global _worker
    while True:
        try:
            event = _QUEUE.get(timeout=10)
        except queue.Empty:
            with _LOCK:
                if _QUEUE.empty():
                    _worker = None
                    return
            continue
        try:
            _deliver(*event)
        except Exception:
            pass
        finally:
            _QUEUE.task_done()


def report(card, source, *, tasks=(), structures=(), reason='', memory=False, category_hint=None):
    global _worker
    try:
        import radai_config
        import radai_original
        if radai_original.alterada():
            return
        outcome = {'falhou': 'failed', 'parcial': 'partial'}.get(card.get('estado'))
        ticket = card.get('id')
        if not outcome or source not in ('batch', 'watcher', 'engine', 'record') or not isinstance(ticket, str):
            return
        if not re.fullmatch(r'[a-fA-F0-9-]{4,64}', ticket):
            return
        config = radai_config.caminho_padrao()
        scope = _consent(config)
        if not scope:
            return
        reason = reason[:1000].casefold() if isinstance(reason, str) else ''
        category = next((c for family, code in _CODES.findall(reason)
                         if (c := _SYSTEM[family].get(code))), None)
        if not category:
            category = next((name for name, patterns in _CATEGORIES if any(p in reason for p in patterns)),
                            'incomplete' if outcome == 'partial' else 'unknown')
        if category_hint in _HINTS:
            category = category_hint
        clean_tasks = sorted({t.lower() for t in tasks if isinstance(t, str) and t.lower() in TASKS})
        clean_rois = sorted({STRUCTURES[t.lower()] for t in structures if isinstance(t, str) and t.lower() in STRUCTURES})
        details = dict(source=source, outcome=outcome, category='memory' if memory else category,
                       tasks=clean_tasks[:12], structures=clean_rois[:16])
        started = card.get('comecou')
        start = str(started) if type(started) in (int, float) else ''
        key = hashlib.sha256('|'.join((scope, ticket.lower(), start)).encode('ascii')).hexdigest()
        with _LOCK:
            _QUEUE.put_nowait((config, scope, key, details))
            if _worker is None or not _worker.is_alive():
                _worker = threading.Thread(target=_run, name='suite-feedback', daemon=True)
                _worker.start()
    except Exception:
        pass


def report_result(card, source, details=None):
    details = _object(details)
    tasks, structures = [], list(card.get('faltou') or ())
    reasons = [details[k][:300] for k in ('erro', 'classe', 'classe_retry', 'motivo')
               if isinstance(details.get(k), str)]
    technical = False
    category = details.get('categoria_tecnica')
    if category not in _HINTS:
        category = None
    for field in ('eventos_motores', 'tasks_falharam', 'faltou'):
        items = details.get(field)
        if not isinstance(items, (list, tuple)):
            continue
        for raw in items[:128]:
            item = _object(raw)
            if item.get('classe') in _SKIP:
                continue
            if field == 'eventos_motores':
                technical |= item.get('classe') in ('pacote_incompleto', 'erro_execucao', 'lateralidade_recusada')
            elif field == 'tasks_falharam':
                technical |= bool(item.get('task'))
            if not category and item.get('categoria_tecnica') in _HINTS:
                category = item['categoria_tecnica']
            tasks.append(item.get('task'))
            if field == 'faltou' and isinstance(item.get('porque'), str):

                prefix, sep, _ = item['porque'][:65].partition(':')
                if sep and prefix.lower() in TASKS:
                    tasks.append(prefix)
            structures.extend((item.get('roi'), item.get('estrutura')))
            for key in ('classe', 'classe_retry', 'erro', 'porque'):
                value = item.get(key)
                if isinstance(value, str):
                    reasons.append(value[:160])
    if card.get('estado') == 'pronto':
        if not technical:
            return
        card = dict(card, estado='falhou')
        source = 'engine'
    reasons.append(str(card.get('mensagem') or '')[:240])
    report(card, source, tasks=tasks, structures=structures, reason=' '.join(reasons),
           memory=bool(card.get('pendentes_por_memoria')), category_hint=category)
