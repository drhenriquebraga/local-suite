"""Resumo técnico de uma falha e medidas da máquina, só com códigos do catálogo. Nada aqui abre conexão."""
import json
import re
import shutil
import sys

import radai_sets

TASKS = frozenset(('cubero_hn', 'cads_558', 'cads_556_prostate', 'moose_lv', 'total_v3', 'hnlnl', 'neuro', 'lung')
                  + radai_sets.TASKS_DO_FULL + radai_sets.TASKS_INDIVIDUAIS) | radai_sets.TASKS_TAMBEM_INDIVIDUAIS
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
    ('disk', ('disk_full', 'enospc', 'no space left', 'temporariocurto', 'espaço em disco', 'espaco no disco')),
    ('permissions', ('permissionerror', 'access denied', 'destinosemescrita', 'acesso negado', 'nao consigo gravar na pasta')),
    ('memory', ('recursoprevisto', 'memoryerror', 'out of memory', 'unable to allocate', 'memória', 'memoria', 'cuda oom', 'bad_alloc', 'cannot allocate memory', 'paging file', 'commit limit')),
    ('timeout', ('timeout', 'tempo limite', 'travou', 'travada')),
    ('laterality', ('lateralidade_recusada', 'lateralidade')),
    ('model', ('pacote_incompleto', 'peso incompleto', 'missing_weights', 'modelo ausente', 'pesoincompleto')),
    ('source', ('corte(s) da serie', 'nao achei cortes da serie', 'nao achei a pasta da serie', 'abrir o pacote da serie')),
    ('empty', ('nenhuma estrutura gerada',)),
)
_SIGNATURE = re.compile(r'[0-9a-f]{10}')
_VERSION = re.compile(r'[0-9]{1,4}(?:\.[0-9]{1,4}){1,3}\Z')


def _version(value):
    return value if isinstance(value, str) and _VERSION.fullmatch(value) else 'unknown'


def _band(mib):
    if type(mib) is not int or not 0 <= mib < 2**52:
        return 'unknown'
    for limit, label in ((8, 'lt8'), (16, '8-15'), (32, '16-31'), (64, '32-63')):
        if mib < 1024 * limit:
            return label
    return '64plus'


def _whole(mib):
    """A placa de 8 GB e a máquina de 16 GB informam um pouco menos; vale o tamanho inteiro mais próximo."""
    return round(mib / 1024) * 1024 if mib else None


def _object(value):
    return value if isinstance(value, dict) else {}


def _json(path):
    try:
        return _object(json.loads(path.read_text(encoding='utf-8-sig')))
    except (OSError, ValueError):
        return {}


def _bundle(root):
    package = _json(root / 'pacote.json')
    if package.get('component') == 'principal':
        return _version(package.get('version'))
    try:
        with open(root / 'MANIFESTO.txt', encoding='utf-8', errors='replace') as source:
            found = re.search(r'(?im)^\s*vers[aã]o[. \t]*:[ \t]*([0-9.]+)[ \t]*$', source.read(16384))
    except OSError:
        found = None
    return _version(found.group(1) if found else None)


def measures():
    """Faixas de memória, disco e vídeo, e versões. Não identificam a estação."""
    import radai_cleaner
    import radai_devices
    import radai_registro
    import radai_station_report
    root = radai_station_report.installation_root()
    board = max(radai_devices.placas_do_registro(), key=lambda b: b.get('memoria_mb') or 0, default={})
    vendor = board.get('vendor')
    return {
        'windows': radai_registro.windows(),
        'python': '%s.%s' % sys.version_info[:2],
        'memoria_gb': _band(_whole(radai_cleaner.memoria_da_estacao().get('total_mb'))),
        'disco_gb': _band(shutil.disk_usage(root).free >> 20),
        'placa': vendor if vendor in ('nvidia', 'amd', 'intel', 'microsoft') else 'other' if board else 'unknown',
        'placa_gb': _band(_whole(board.get('memoria_mb'))),
        'pacote': _bundle(root),
        'neuro': _version(_json(root / 'Plugins' / 'NEURO RT' / 'installation.json').get('resource_bundle_version')),
    }


def _error_names(candidates):
    """Só nomes de exceções que existem no programa; o resto do texto pode trazer pasta ou nome de pessoa."""
    known, pending = set(), [BaseException]
    while pending:
        kind = pending.pop()
        known.add(kind.__name__)
        pending.extend(kind.__subclasses__())
    return [c for c in dict.fromkeys(candidates) if c in known][:4]


def report(card, *, tasks=(), structures=(), reason='', memory=False, category_hint=None, errors=(), signature=''):
    import radai_original
    if radai_original.alterada():
        return None
    outcome = {'falhou': 'failed', 'parcial': 'partial', 'pronto': 'recovered'}.get(card.get('estado'))
    if not outcome:
        return None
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
    result = dict(desfecho=outcome, categoria='memory' if memory else category,
                  tarefas=clean_tasks[:12], estruturas=clean_rois[:16])
    result.update((k, v) for k, v in (('erros', errors), ('assinatura', signature)) if v)
    return result


def report_result(card, details=None):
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
    if card.get('estado') == 'pronto' and not technical:
        return None
    reasons.append(str(card.get('mensagem') or '')[:240])
    signature = str(details.get('assinatura') or '')
    return report(card, tasks=tasks, structures=structures, reason=' '.join(reasons),
                  memory=bool(card.get('pendentes_por_memoria')), category_hint=category,
                  errors=_error_names([str(details.get('tipo_da_falha'))] + [r.partition(':')[0] for r in reasons]),
                  signature=signature if _SIGNATURE.fullmatch(signature) else '')
