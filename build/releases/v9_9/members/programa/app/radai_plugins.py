import hashlib
import importlib.util
import json
import os
import re
import stat
import sys
import threading
import time
from pathlib import Path, PureWindowsPath

PLUGIN_ID = 'neuro-rt'
HOST_CONTRACT = 'local-suite/plugins/1'
PLUGIN_PATHS = {'neuro-rt': 'Plugins/NEURO RT', 'lung-rt': 'Plugins/LUNG RT'}
CODE_UPDATE_VIA_SUITE = 'O código dos plugins é atualizado pelo instalador principal da Local Suite.'
_MOUNT_LOCK = threading.RLock()
_UPDATE_PROVIDER = None


def preparo_em_andamento():
    import radai_lung_plugin
    if radai_lung_plugin.preparing():
        return True
    provider = _UPDATE_PROVIDER
    if provider is None:
        return False
    checking = getattr(provider, 'verification_in_progress', None)
    if callable(checking) and checking():
        return True
    value = provider.status()
    return (value.get('state') in ('waiting', 'downloading', 'preparing', 'verifying',
                                  'activating', 'restarting', 'external_install') or
            value.get('error_code') == 'ROLLBACK_INCOMPLETE')


def check_plugin_release(plugin_id, installed_version):
    if _UPDATE_PROVIDER is None:
        raise RuntimeError("Conector NeuroRT ainda não montado.")
    return _UPDATE_PROVIDER.check_plugin_release(plugin_id, installed_version)


def request_plugin_update(plugin_id, action):
    if _UPDATE_PROVIDER is None:
        raise RuntimeError("Conector NeuroRT ainda não montado.")
    return _UPDATE_PROVIDER.request_plugin_update(plugin_id, action)


def _inside(root, relative):
    if not isinstance(relative, str) or not relative:
        raise ValueError('Caminho relativo inválido.')
    win = PureWindowsPath(relative)
    parts = relative.replace('\\', '/').split('/')
    reserved = {'CON', 'PRN', 'AUX', 'NUL'} | {p + str(n) for p in ('COM', 'LPT') for n in range(1, 10)}
    if (win.drive or win.root or any(p in ('', '.', '..') or p.endswith((' ', '.'))
            or p.split('.')[0].upper() in reserved for p in parts)
            or any(ord(c) < 32 or c in '<>:"|?*' for c in relative)):
        raise ValueError('Caminho fora do contrato de instalação.')
    root = Path(root).absolute()
    raw_path = root.joinpath(*parts)
    for parent in (raw_path, *raw_path.parents):
        try:
            info = parent.lstat()
        except FileNotFoundError:
            pass
        else:
            if stat.S_ISLNK(info.st_mode) or getattr(info, 'st_file_attributes', 0) & 0x400:
                raise ValueError('A instalação do plugin não permite links ou redirecionamentos.')
        if parent == root:
            break
    root = root.resolve()
    path = raw_path.resolve()
    if not path.is_relative_to(root):
        raise ValueError('Caminho escapa da instalação.')
    return path


def _version(value):
    if not isinstance(value, str) or not re.fullmatch(r'\d+(?:\.\d+)*', value):
        raise ValueError('Versão inválida.')
    parts = [int(n) for n in value.split('.')]
    while len(parts) > 1 and parts[-1] == 0:
        parts.pop()
    return tuple(parts)


def _json(path):
    value = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(value, dict):
        raise ValueError('Metadados de instalação inválidos.')
    return value


def discover_plugin(suite_root, plugin_id=PLUGIN_ID, host_info=None, *, cancelled=None, progress=None):
    result = {'plugin_id': plugin_id, 'state': 'absent', 'reason': '', 'active_version': None}
    try:
        if plugin_id not in PLUGIN_PATHS:
            raise ValueError('Plugin não autorizado.')
        plugin = _inside(suite_root, PLUGIN_PATHS[plugin_id])
        result['plugin_root'] = str(plugin)
        state_file = plugin / 'installation.json'
        if not state_file.is_file():
            return result
        state = _json(state_file)
        if state.get('schema') != plugin_id + '/installation/1':
            raise ValueError('Schema de instalação inválido.')
        result['state'] = state.get('state', 'failed')
        result['installation_state'] = state
        recover_base = (plugin_id == PLUGIN_ID and result['state'] == 'failed'
                        and bool(state.get('active_version')))
        if recover_base:
            result['state'] = 'ready'
        if result['state'] == 'installed_pending_restart' and state.get('active_version'):
            result['pending_version'] = state.get('pending_version')
            result['state'] = 'ready'
        if result['state'] != 'ready':
            result['reason'] = 'Instalação aguardando preparo ou ativação.'
            return result
        version = state.get('active_version')
        _version(version)
        code_relative = state.get('code_path', 'versions/' + version) if plugin_id == 'lung-rt' else 'versions/' + version
        if plugin_id == 'lung-rt' and not (code_relative == 'versions/' + version or code_relative.startswith('versions/' + version + '/')):
            raise ValueError('Código não corresponde à versão ativa.')
        code = _inside(plugin, code_relative)
        if plugin_id == 'lung-rt':
            import radai_lung_install as lung_sdk
            raw_inventory = (code / 'release-manifest.json').read_bytes()
            inventory_sha = hashlib.sha256(raw_inventory).hexdigest()
            if inventory_sha not in lung_sdk.TRUSTED_CODE_INVENTORIES or state.get('inventory_sha256') != inventory_sha:
                raise ValueError('Inventário LUNG RT não corresponde à release autorizada pelo host.')
        manifest = _json(code / 'module.json')
        if (manifest.get('schema') != plugin_id + '/plugin-manifest/1'
                or manifest.get('id') != plugin_id or manifest.get('version') != version
                or manifest.get('host_contract') != HOST_CONTRACT):
            raise ValueError('Manifesto não corresponde à instalação.')
        if recover_base and manifest.get('base_tools') != ['nidus']:
            result.update(state='failed', reason='Instalação aguardando preparo ou ativação.')
            return result
        minimum = manifest.get('host_min_version')
        host_info = host_info or {}
        if (minimum is None or host_info.get('contract') != HOST_CONTRACT
                or _version(host_info.get('version')) < _version(minimum)):
            result.update(state='incompatible', reason='Atualize o Local Suite para a versão exigida pelo plugin.')
            return result
        python_rule = manifest.get('python', '')
        python_minimum = re.search(r'>=(\d+)\.(\d+)', python_rule)
        python_maximum = re.search(r'<(\d+)\.(\d+)', python_rule)
        if ((python_minimum and sys.version_info[:2] < tuple(map(int, python_minimum.groups()))) or
                (python_maximum and sys.version_info[:2] >= tuple(map(int, python_maximum.groups())))):
            result.update(state='incompatible', reason='O Python desta versão do Local Suite não atende o plugin.')
            return result
        inventory = _json(code / 'release-manifest.json')
        if (inventory.get('schema') != plugin_id + '/release-package/1'
                or inventory.get('plugin_id') != plugin_id or inventory.get('version') != version):
            raise ValueError('Inventário da release não corresponde ao plugin.')
        files = inventory.get('files')
        if not isinstance(files, list) or not files:
            raise ValueError('Inventário de código ausente.')
        completed, processed, published_at = 0, 0, 0.0
        total_bytes = sum(e.get('size', 0) for e in files if isinstance(e, dict)
                          and type(e.get('size')) is int and e['size'] >= 0)
        def report(force=False):
            nonlocal published_at
            now = time.monotonic()
            if callable(progress) and (force or now - published_at >= .25):
                progress({'stage': 'validating', 'transaction_id': 'host-verification-' + str(os.getpid()),
                          'completed_files': completed,
                          'total_files': len(files), 'processed_bytes': processed,
                          'total_unpacked_bytes': total_bytes})
                published_at = now
        report(True)
        covered = set()
        for entry in files:
            if cancelled and cancelled():
                result.update(state='checking', reason='Verificação interrompida pelo encerramento do Local Suite.')
                return result
            name = entry.get('path')
            if not isinstance(name, str):
                raise ValueError('Entrada de inventário inválida.')
            if name.startswith('code/'):
                relative = name[5:]
                file = _inside(code, relative)
                if relative in covered:
                    raise ValueError('Inventário repete arquivo.')
                covered.add(relative)
            elif name.startswith(('models/', 'runtimes/')):
                file = _inside(plugin, name)
            else:
                raise ValueError('Artefato fora das áreas do plugin.')
            digest = entry.get('sha256')
            if (not isinstance(digest, str) or not re.fullmatch('[0-9a-f]{64}', digest)
                    or type(entry.get('size')) is not int or not file.is_file()
                    or file.stat().st_size != entry['size']):
                raise ValueError('Artefato da instalação incompleto ou inválido.')
            sha = hashlib.sha256()
            with file.open('rb') as handle:
                for block in iter(lambda: handle.read(1024 * 1024), b''):
                    if cancelled and cancelled():
                        result.update(state='checking', reason='Verificação interrompida pelo encerramento do Local Suite.')
                        return result
                    sha.update(block)
                    processed += len(block)
                    report()
            if sha.hexdigest() != digest:
                raise ValueError('Integridade de artefato não confirmada.')
            completed += 1
            report()
        report(True)
        adapter = manifest.get('adapter', '')
        if not isinstance(adapter, str) or adapter.count(':') != 1:
            raise ValueError('Adaptador inválido.')
        adapter_file, function = adapter.split(':')
        _inside(code, adapter_file)
        if (adapter_file not in covered or 'module.json' not in covered
                or not re.fullmatch('[A-Za-z_]\\w*', function)):
            raise ValueError('Adaptador não protegido pelo inventário.')
        allowed_receipts = {'release-manifest.json', 'install-receipt.json'}
        actual = set()
        for file in code.rglob('*'):
            relative = file.relative_to(code).as_posix()
            _inside(code, relative)
            if '__pycache__' in file.relative_to(code).parts or file.suffix.lower() in ('.pyc', '.pyo'):
                raise ValueError('Bytecode não é permitido no código instalado do plugin.')
            if file.is_file():
                actual.add(relative)
        if actual - allowed_receipts != covered:
            raise ValueError('A instalação contém arquivos não previstos no inventário.')
        result.update(state='ready', reason='', active_version=version,
                      code_dir=str(code), manifest=manifest, adapter_file=adapter_file,
                      adapter_function=function)
    except (OSError, ValueError, TypeError, AttributeError, KeyError) as error:
        result.update(state='failed', reason=str(error))
    return result


def mount_plugin(app, installation, host_services):
    with _MOUNT_LOCK:
        return _mount_plugin(app, installation, host_services)


def _mount_plugin(app, installation, host_services):
    if installation.get('state') != 'ready':
        return {'mounted': False, 'reason': installation.get('reason', 'Plugin indisponível.')}
    plugin_id = installation.get('plugin_id', PLUGIN_ID)
    if plugin_id not in PLUGIN_PATHS:
        raise ValueError('Plugin não autorizado.')
    mount_key = 'neuro_plugin_mount' if plugin_id == PLUGIN_ID else 'lung_plugin_mount'
    previous = getattr(app.state, mount_key, None)
    if previous is not None:
        if previous['version'] != installation['active_version']:
            raise RuntimeError('Reabra o Local Suite para ativar a nova versão do plugin.')
        return previous
    if host_services is None:
        raise RuntimeError('Serviços compartilhados do host não foram fornecidos.')
    sys.dont_write_bytecode = True
    code = Path(installation['code_dir']).resolve()
    path = _inside(code, installation['adapter_file'])
    if str(code) not in sys.path:
        sys.path.insert(0, str(code))
    spec = importlib.util.spec_from_file_location('_radai_' + plugin_id.replace('-', '_') + '_adapter', path)
    adapter = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(adapter)
    service = getattr(adapter, installation['adapter_function'])(app, code, host_services=host_services)
    receipt = {'mounted': True, 'version': installation['active_version'], 'service': service}
    setattr(app.state, mount_key, receipt)
    if plugin_id == PLUGIN_ID:
        app.state.neuro_plugin_mount = receipt
    return receipt


def _support(installation, name):
    sys.dont_write_bytecode = True
    path = _inside(installation['code_dir'], 'integration/' + name + '.py')
    key = '_local_suite_neuro_' + name
    spec = importlib.util.spec_from_file_location(key, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[key] = module
    spec.loader.exec_module(module)
    return module


def build_host_services(installation, host_info, cfg=None):
    cfg = cfg or {}
    provided = cfg.get('neuro_host_services')
    if provided is not None and not isinstance(provided, dict):
        return provided(host_info) if callable(provided) else provided
    bindings = _support(installation, 'default_host_services').bindings_for_host(host_info, cfg)
    bindings.update(dict(provided or {}))

    def queue_factory():
        import radai_queue_state
        required = ('enqueue_neuro', 'try_neuro_turn', 'report_neuro',
                    'finish_neuro', 'cancel_neuro')
        if not all(callable(getattr(radai_queue_state, n, None)) for n in required):
            raise RuntimeError('A fila compartilhada do host precisa ser atualizada.')
        return _support(installation, 'queue_bridge').QueueBridge(radai_queue_state)

    return _support(installation, 'host_services').build_host_services(
        host_info, bindings, queue_bridge_factory=queue_factory)


def _host_info(suite_root, cfg):
    version = cfg.get('neuro_host_version')
    if version is None:
        import radai_version
        version = radai_version._entrega_txt()
    return {'contract': HOST_CONTRACT, 'version': str(version),
            'suite_root': str(suite_root), 'python_executable': sys.executable}


def _installation_hint(suite_root):
    result = {'plugin_id': PLUGIN_ID, 'state': 'absent', 'reason': '', 'active_version': None}
    try:
        plugin = _inside(suite_root, 'Plugins/NEURO RT')
        result['plugin_root'] = str(plugin)
        pointer = _inside(plugin, 'installation.json')
        if not pointer.is_file():
            return result
        if pointer.stat().st_size > 64 * 1024:
            raise ValueError('Estado da instalação excede o limite permitido.')
        state = _json(pointer)
        if state.get('schema') != 'neuro-rt/installation/1':
            raise ValueError('Estado da instalação inválido.')
        if state.get('active_version'):
            _version(state['active_version'])
        result.update(state='checking', reason='Verificando a instalação do NEURO RT em segundo plano.')
    except (OSError, ValueError, TypeError, KeyError):
        result.update(state='failed', reason='Não foi possível ler o estado da instalação do NEURO RT.')
    return result


def montar(app, cfg=None):
    global _UPDATE_PROVIDER
    import secrets
    from fastapi import HTTPException, Request
    from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
    from starlette.concurrency import run_in_threadpool

    previous = getattr(app.state, 'neuro_plugin_entry', None)
    if previous is not None:
        return previous
    cfg = dict(cfg or {})
    base = Path(__file__).resolve().parent
    if base.name == 'app' and (base.parent / 'tools').is_dir():
        base = base.parent
    suite_root = Path(cfg.get('suite_root') or base).resolve()


    preview = (not cfg.get('suite_root') and (suite_root / 'app/radai_panel.py').is_file()
               and (suite_root / 'tools/_componentes.py').is_file()
               and not (suite_root / 'python/python.exe').is_file()
               and not (suite_root / 'Plugins/NEURO RT/installation.json').exists())
    if preview:
        import shutil
        profile = os.environ.get('RADAI_CONFIG') or str(suite_root)
        key = hashlib.sha256(profile.encode('utf8')).hexdigest()[:16]
        runtime = Path(os.environ.get('LOCALAPPDATA') or Path.home()) / 'LocalSuite' / 'Preview' / key
        runtime.mkdir(parents=True, exist_ok=True)
        for name in ('radai_panel.py', 'radai_ui.py'):
            shutil.copyfile(suite_root / 'app' / name, runtime / name)
        shutil.copyfile(suite_root / 'entrega.txt', runtime / 'entrega.txt')
        suite_root = runtime
    info = _host_info(suite_root, cfg)
    def preparar_codigo_integrado():
        import logging
        import radai_plugin_bootstrap
        inicio = time.monotonic()
        try:
            if preview:
                radai_plugin_bootstrap.ensure_base(suite_root, 'neuro-rt', installed_only=False)
            else:
                radai_plugin_bootstrap.ensure_base(suite_root, 'neuro-rt')
        except Exception:
            logging.getLogger(__name__).exception('NEURO RT: preparo do código integrado indisponível')
        finally:
            logging.getLogger(__name__).info('NEURO RT: preparo do código integrado em %.3f s', time.monotonic() - inicio)

    installation = {'plugin_id': PLUGIN_ID, 'state': 'checking', 'active_version': None,
                    'reason': 'Verificando a instalação do NEURO RT em segundo plano.'}
    entry = {'installation': installation, 'receipt': None,
             'token': secrets.token_urlsafe(32), 'host_services': None}
    entry.update(load_lock=threading.RLock(), load_complete=threading.Event(),
                 closed=threading.Event(), load_thread=None,
                 load_started=False, bootstrap_done=threading.Event(), verification={},
                 release_check={'state': 'idle', 'reason': ''},
                 local_sources={}, external_installer=None)
    app.state.neuro_plugin_entry = entry
    import radai_neuro_install
    def restart():
        import radai_shutdown
        port = int((cfg.get('arranque') or {}).get('PORT'))
        return radai_shutdown.reabrir_para_plugin(app, port)
    cfg.setdefault('neuro_restart', restart)
    def external_install(plan):
        import radai_plugin_setup
        state = getattr(app.state, 'radai_reabertura', None)
        if not state or not callable(state.get('encerrar')):
            raise ValueError('O encerramento controlado da suíte está indisponível.')
        if entry['external_installer'] is None:
            port = int((cfg.get('arranque') or {}).get('PORT'))
            entry['external_installer'] = radai_plugin_setup.ExternalInstaller(suite_root, port, state['encerrar'])
        return entry['external_installer'].launch(plan)
    cfg.setdefault('neuro_external_install', external_install)
    provider = radai_neuro_install.build_provider(suite_root, info, cfg)
    entry['update_provider'] = provider


    provider.verification_in_progress = lambda: (entry['load_started'] and
        not entry['bootstrap_done'].is_set() and not entry['load_complete'].is_set())
    _UPDATE_PROVIDER = provider
    cfg.setdefault('neuro_install', provider.install)

    def load_installation():
        try:
            if entry['closed'].is_set():
                return
            preparar_codigo_integrado()
            entry['bootstrap_done'].set()
            if entry['closed'].is_set():
                return
            entry['installation'] = dict(entry['installation'], reason='Verificando a instalação do NEURO RT.')
            def progress(value):
                entry['verification'] = value
            verified = discover_plugin(suite_root, host_info=info,
                cancelled=entry['closed'].is_set, progress=progress)
            if entry['closed'].is_set():
                return
            if verified['state'] != 'ready':
                entry['installation'] = verified
                return
            entry['installation'] = dict(verified, state='loading', reason='Conectando o NEURO RT à fila da suíte.')
            if entry['closed'].is_set():
                return
            services = build_host_services(verified, info, cfg)
            if entry['closed'].is_set():
                return
            receipt = mount_plugin(app, verified, services)
            app.openapi_schema = None
            if entry['closed'].is_set():
                close = getattr(receipt.get('service'), 'close', None)
                if callable(close):
                    close()
                return
            entry.update(installation=verified, host_services=services, receipt=receipt)
        except Exception:
            import logging
            logging.getLogger(__name__).exception('Falha na montagem em segundo plano do plugin NEURO RT')
            if not entry['closed'].is_set():
                entry['installation'] = dict(entry['installation'], state='failed',
                    reason='Não foi possível conectar o plugin. Reabra ou repare a instalação.')
        finally:
            entry['load_complete'].set()

    def ensure_background_work():
        with entry['load_lock']:
            if entry['closed'].is_set():
                return
            if entry['installation']['state'] == 'checking' and not entry['load_started']:
                entry['load_started'] = True
                entry['load_thread'] = threading.Thread(target=load_installation, name='neuro-verify-mount', daemon=True)
                entry['load_thread'].start()

    async def close_background_work():
        entry['closed'].set()
        worker = entry['load_thread']
        if worker is not None and worker.is_alive():
            await run_in_threadpool(worker.join, .5)

    app.router.add_event_handler('shutdown', close_background_work)

    def local(request):
        client = request.client.host if request.client else ''
        allowed = ('127.0.0.1', '::1', 'localhost')
        if client == 'testclient':
            allowed += ('testserver',)
        if client not in allowed + ('testclient',) or request.url.hostname not in allowed:
            raise HTTPException(403, 'Acesso local obrigatório.')
        if request.headers.get('sec-fetch-site') == 'cross-site':
            raise HTTPException(403, 'Origem não permitida.')

    def public_status():
        from radai_plugin_setup import last_result

        current = entry['installation']
        consent = provider.consent_status()
        service = (entry.get('receipt') or {}).get('service')
        loaded_paths = getattr(getattr(service, 'settings', None), 'plugin_paths', None)
        code_version = (getattr(loaded_paths, 'active_version', None) or
            (current.get('active_version') if current['state'] in ('ready', 'loading') else None))
        weight_status = getattr(service, 'weights_status', None)
        weights = (weight_status() if callable(weight_status) else {
            'state': 'checking' if current['state'] in ('checking', 'loading') else 'missing',
            'version': None, 'recipe_sha256': None, 'missing_components': []})
        code_ready = current['state'] in ('ready', 'loading') and bool(current.get('code_dir'))
        base_ready = code_ready and bool((entry['receipt'] or {}).get('mounted'))
        return {'plugin_id': PLUGIN_ID, 'host_pid': os.getpid(), 'state': current['state'],
                'reason': current.get('reason', ''),
                'active_version': current.get('active_version'),
                'code_version': code_version,
                'code_ready': code_ready, 'base_ready': base_ready,
                'weights': weights,
                'mounted': bool((entry['receipt'] or {}).get('mounted')),
                'install_available': callable(cfg.get('neuro_install')),
                'token': entry['token'],
                'release_check': entry.get('release_check'),
                'verification': dict(entry.get('verification') or {}),
                'update': provider.status(),
                'last_result': last_result(suite_root, PLUGIN_ID),
                'consent': {'policy': provider.consent_policy(),
                            'installation_accepted': consent.get('installation_accepted') is True,
                            'first_use_accepted': consent.get('first_use_accepted') is True}}

    @app.get('/neuro/instalar')
    def landing(request: Request):
        local(request)
        import radai_plugin_setup_ui
        return HTMLResponse(radai_plugin_setup_ui.landing('neuro'), headers={'Cache-Control': 'no-store'})

    def mini_sem_recursos(*, nidus):
        import radai_menu
        import radai_modules
        import radai_ui
        page = radai_modules.pagina_completa('neuro', neuro_sem_pesos=True, nidus_pronto=nidus)
        return HTMLResponse(radai_ui.com_portao(radai_menu.aplicar(page, 'neuro')),
                            headers={'Cache-Control': 'no-store'})

    @app.get('/api/plugins/neuro-rt')
    def status(request: Request):
        local(request)
        ensure_background_work()
        return JSONResponse(public_status(), headers={'Cache-Control': 'no-store'})

    async def accept_installation_terms(payload):
        try:
            current = await run_in_threadpool(provider.consent_status)
            if current.get('installation_accepted') is not True or 'consent' in payload:
                acknowledgement = payload.get('consent')
                if not isinstance(acknowledgement, dict):
                    raise ValueError('Aceite explícito ausente.')
                await run_in_threadpool(provider.accept_consent, acknowledgement)
        except (ValueError, TypeError, OSError):
            raise HTTPException(400, 'Leia e aceite a versão atual do termo do plugin NEURO RT.')

    def authorize(request):
        local(request)
        if (request.headers.get('origin') not in (None, str(request.base_url).rstrip('/')) or
                not secrets.compare_digest(request.headers.get('x-neuro-plugin-token', ''), entry['token'])):
            raise HTTPException(403, 'Origem ou token inválido.')

    async def read_payload(request):
        raw = await request.body()
        if not 0 < len(raw) <= 8192:
            raise HTTPException(400, 'Pedido inválido.')
        try:
            payload = json.loads(raw)
        except (ValueError, UnicodeError):
            raise HTTPException(400, 'Pedido inválido.')
        if not isinstance(payload, dict):
            raise HTTPException(400, 'Pedido inválido.')
        return payload

    def weights_operation(purpose):
        if purpose == 'code':
            raise HTTPException(400, {'code': 'SUITE_CODE_UPDATE_REQUIRED', 'message': CODE_UPDATE_VIA_SUITE})
        return 'weights'

    async def selected_plan(source_id, operation, purpose='weights'):
        if not isinstance(source_id, str) or not 1 <= len(source_id) <= 96:
            raise ValueError('Fonte local inválida.')
        source = entry['local_sources'].get(source_id)
        if not source or time.monotonic() - source['checked_at'] > 900:
            raise ValueError('Confira novamente o pacote local.')
        purpose = weights_operation(purpose)
        if purpose is not None and source.get('operation') != purpose:
            raise ValueError('Confira o pacote na opção correta de código ou pesos.')
        if purpose == 'weights' and source['description'].get('kind') != 'offline_bundle':
            raise ValueError('Escolha o bundle de pesos completo preparado para levar.')
        current = entry['installation'].get('active_version')
        if purpose=='code' and current and _version(source['description']['version']) < _version(current):
            raise HTTPException(400,{'code':'CODE_DOWNGRADE_BLOCKED',
                'message':'O código deste pacote é mais antigo. Use o pacote de pesos offline ou um SETUP atualizado.'})
        payload = dict(source['description'], action=operation, code_only=False, resources_only=True)
        plan = await run_in_threadpool(radai_neuro_install.prepare_external_plan,
                                      payload, source_folder=source['folder'])
        if not isinstance(plan, dict) or plan.get('version') != source['description']['version']:
            raise ValueError('O pacote local mudou; confira novamente.')
        return plan

    async def automatic_weights_plan(operation):
        import radai_plugin_bootstrap
        folder = await run_in_threadpool(radai_plugin_bootstrap.seed_for_install,suite_root,PLUGIN_ID)
        return await run_in_threadpool(radai_neuro_install.prepare_external_plan,
            {'mode':'local','local_source_accepted':True,'action':operation,'resources_only':True},
            source_folder=folder)

    @app.post('/api/plugins/neuro-rt/refresh')
    async def refresh(request: Request):
        authorize(request)
        payload = await read_payload(request)
        if payload:
            raise HTTPException(400, 'Pedido inválido.')
        callback = getattr(provider, 'refresh_plugin_release', None)
        if not callable(callback):
            raise HTTPException(503, 'Atualize a suíte para verificar o plugin novamente.')
        result = await run_in_threadpool(callback, PLUGIN_ID, entry['installation'].get('active_version'))
        if not isinstance(result, dict):
            raise HTTPException(502, 'Não foi possível consultar a versão disponível.')
        entry['release_check'] = result
        return JSONResponse(result, headers={'Cache-Control': 'no-store'})

    def remember_source(folder, description, source_format, operation='weights'):
        now = time.monotonic()
        entry['local_sources'] = {k: v for k, v in entry['local_sources'].items() if now - v['checked_at'] <= 900}
        if len(entry['local_sources']) >= 8:
            entry['local_sources'].pop(next(iter(entry['local_sources'])))
        source_id = secrets.token_urlsafe(24)
        entry['local_sources'][source_id] = {'folder': folder, 'description': description, 'checked_at': now,'operation':operation}
        visible = {k: description[k] for k in ('version', 'kind', 'size', 'offline_ready', 'summary') if k in description}
        return JSONResponse(dict(visible, source_id=source_id, format=source_format,operation=operation), headers={'Cache-Control': 'no-store'})

    @app.post('/api/plugins/neuro-rt/connectivity')
    async def connectivity(request: Request):
        from radai_plugin_sources import connectivity as probe, suite_release_origin

        authorize(request)
        if await read_payload(request):
            raise HTTPException(400, 'Pedido inválido.')

        return await probe(suite_release_origin)

    @app.post('/api/plugins/neuro-rt/local/upload')
    async def upload_setup(request: Request):
        import zipfile
        from radai_plugin_sources import SetupUploadError, receive_setup

        authorize(request)
        purpose = request.query_params.get('operation','weights')
        if purpose not in ('code','weights'):
            raise HTTPException(400,'Operação de instalação inválida.')
        purpose = weights_operation(purpose)
        try:
            inspector = lambda path: radai_neuro_install.inspect_local_zip(path, resources_only=purpose=='weights', suite_root=suite_root)
            description = await receive_setup(request,suite_root,PLUGIN_ID,inspector,
                16*1024**3 if purpose=='weights' else radai_neuro_install._load_private_installer().MAX_SETUP_SIZE)
            _version(description.get('version'))
        except SetupUploadError as error:
            raise HTTPException(error.status, {'code': error.code, 'message': str(error)}) from None
        except (OSError, ValueError, TypeError, KeyError, UnicodeError, zipfile.BadZipFile) as error:
            code = 'PACKAGE_UNTRUSTED' if getattr(error, 'source_hint', '') == 'update_suite' else 'PACKAGE_INVALID'
            raise HTTPException(400, {'code': code, 'message': 'Selecione o ZIP autorizado do SETUP do NEURO RT.'}) from None
        return remember_source(description['source_folder'],description,
            'offline_bundle' if purpose=='weights' else 'setup_zip',purpose)

    @app.post('/api/plugins/neuro-rt/local/inspect')
    async def inspect_local(request: Request):
        authorize(request)
        purpose = request.query_params.get('operation','weights')
        if purpose not in ('code','weights'):
            raise HTTPException(400,'Operação de instalação inválida.')
        purpose = weights_operation(purpose)
        payload = await read_payload(request)
        folder = payload.get('folder')
        if (set(payload) != {'folder'} or not isinstance(folder, str) or not folder or
                len(folder) > 4096 or not Path(folder).is_absolute()):
            raise HTTPException(400, 'Escolha a pasta completa do instalador ou pacote offline.')
        callback = getattr(radai_neuro_install, 'inspect_local_source', None)
        if not callable(callback):
            raise HTTPException(503, 'Atualize a suíte para usar o pacote local.')
        try:
            description = await run_in_threadpool(callback, folder)
            if not isinstance(description, dict):
                raise ValueError()
            _version(description.get('version'))
            if 'operation' not in request.query_params and description.get('kind')=='offline_bundle':
                purpose='weights'
            if purpose=='weights' and description.get('kind') != 'offline_bundle':
                raise ValueError('Escolha o bundle de pesos completo preparado para levar.')
        except (OSError, ValueError, TypeError) as error:
            hint = getattr(error, 'source_hint', None)
            if hint not in ('extract_setup', 'update_suite', 'prepare_again'):
                hint = 'prepare_again'
            raise HTTPException(400, {'source_hint': hint,
                'message': 'O pacote local não pôde ser confirmado. Selecione a pasta completa de um instalador ou bundle compatível do NEURO RT.'})
        source_format = 'offline_bundle' if description.get('kind') == 'offline_bundle' else 'setup_folder'
        return remember_source(description.get('source_folder') or folder,description,source_format,purpose)

    @app.post('/api/plugins/neuro-rt/install')
    async def install(request: Request):
        local(request)
        origin = request.headers.get('origin')
        if (origin not in (None, str(request.base_url).rstrip('/')) or
                not secrets.compare_digest(request.headers.get('x-neuro-plugin-token', ''), entry['token'])):
            raise HTTPException(403, 'Origem ou token inválido.')
        body = await request.body()
        if not 0 < len(body) <= 4096:
            raise HTTPException(400, 'Pedido inválido.')
        try:
            payload = json.loads(body)
        except (ValueError, UnicodeError):
            raise HTTPException(400, 'Pedido inválido.')
        if (not isinstance(payload, dict) or not {'confirm'} <= set(payload) or
                set(payload) - {'confirm', 'consent', 'source_id','operation'} or payload['confirm'] is not True
                or payload.get('operation') not in (None,'code','weights')):
            raise HTTPException(400, 'Confirmação explícita obrigatória.')
        purpose = weights_operation(payload.get('operation'))
        callback = cfg.get('neuro_install')
        if not callable(callback):
            raise HTTPException(501, 'Instalação ainda não conectada nesta versão do Local Suite.')
        await accept_installation_terms(payload)
        try:
            if 'source_id' in payload:
                plan = await selected_plan(payload['source_id'],'install',purpose)
                result = await run_in_threadpool(provider.request_plugin_update, PLUGIN_ID, 'comecar', plan=plan)
            else:
                plan = await automatic_weights_plan('install')
                result = await run_in_threadpool(provider.request_plugin_update,PLUGIN_ID,'comecar',plan=plan)
        except (ValueError, TypeError, OSError):
            raise HTTPException(400, 'Não foi possível iniciar o preparo. Confira a fonte local e o estado da instalação.')
        if not isinstance(result, dict):
            raise HTTPException(500, 'O instalador não devolveu um estado válido.')
        return JSONResponse(result, status_code=202, headers={'Cache-Control': 'no-store'})

    @app.post('/api/plugins/neuro-rt/update')
    async def update(request: Request):
        local(request)
        if (request.headers.get('origin') not in (None, str(request.base_url).rstrip('/')) or
                not secrets.compare_digest(request.headers.get('x-neuro-plugin-token', ''), entry['token'])):
            raise HTTPException(403, 'Origem ou token inválido.')
        body = await request.body()
        if not 0 < len(body) <= 4096:
            raise HTTPException(400, 'Pedido inválido.')
        try:
            payload = json.loads(body)
            if (not isinstance(payload, dict) or not {'action'} <= set(payload) or
                    set(payload) - {'action', 'consent', 'source_id','operation'}
                    or payload.get('operation') not in (None,'code','weights')
                    or payload.get('action') not in ('comecar', 'esperar', 'interromper')):
                raise ValueError()
            await accept_installation_terms(payload)
            purpose = weights_operation(payload.get('operation'))
            if 'source_id' in payload:
                operation = 'interrupt_then_update' if payload['action'] == 'interromper' else 'update'
                plan = await selected_plan(payload['source_id'],operation,purpose)
                result = await run_in_threadpool(provider.request_plugin_update, PLUGIN_ID, payload['action'], plan=plan)
            else:
                operation = 'interrupt_then_update' if payload['action']=='interromper' else 'update'
                plan = await automatic_weights_plan(operation)
                result = await run_in_threadpool(provider.request_plugin_update,PLUGIN_ID,payload['action'],plan=plan)
        except (ValueError, TypeError, UnicodeError):
            raise HTTPException(400, 'Ação de atualização inválida.')
        return JSONResponse(result, status_code=202, headers={'Cache-Control': 'no-store'})

    @app.get('/api/plugins/neuro-rt/startup')
    def startup_state(request: Request):
        local(request)
        return JSONResponse({'mounted': bool((entry['receipt'] or {}).get('mounted')),
                             'finished': entry['load_complete'].is_set()},
                            headers={'Cache-Control': 'no-store'})

    def pending_page():
        import radai_menu
        import radai_modules
        import radai_ui

        script = """<script>
(function(){
 async function poll(){
  try {
   const r = await fetch('/api/plugins/neuro-rt/startup', {cache:'no-store'});
   if(!r.ok) return;
   const s = await r.json();
   if(s.mounted || s.finished){ location.reload(); return; }
  } catch(e) {}
  setTimeout(poll, 700);
 }
 setTimeout(poll, 350);
})();
</script>"""
        page = radai_modules.pagina_completa('neuro')
        page = page.replace('<div class="md-grade"', '<p role="status" data-radai-frase>Preparando o NEURO RT…</p><div class="md-grade"', 1)
        page = page.replace('</body>', script + '</body>', 1)
        return HTMLResponse(radai_ui.com_portao(radai_menu.aplicar(page, 'neuro')),
                            headers={'Cache-Control': 'no-store'})

    def while_mounting():
        return entry['load_started'] and not entry['load_complete'].is_set()

    @app.get('/neuro')
    def neuro(request: Request):
        local(request)
        ensure_background_work()
        if while_mounting():
            return pending_page()
        if (entry['receipt'] or {}).get('mounted'):
            service = entry['receipt'].get('service')
            tools = getattr(service, 'tools', None)
            if callable(tools):
                available = {t['id'] for t in tools() if t.get('enabled')}
                if not available - {'nidus'}:
                    return mini_sem_recursos(nidus='nidus' in available)
            return RedirectResponse('/neuro/', status_code=307)
        return mini_sem_recursos(nidus=False)

    @app.get('/neuro/nidus')
    def nidus(request: Request):
        local(request)
        if while_mounting():
            return pending_page()
        if not (entry['receipt'] or {}).get('mounted'):
            return RedirectResponse('/neuro', status_code=307)
        return RedirectResponse('/nidus/projecao', status_code=307)

    @app.get('/recon3d/neuroanatomia')
    def neuro_results(request: Request):
        local(request)
        return RedirectResponse('/recon3d/anatomia?modo=neuro', status_code=307)

    def study_route(category):
        def study(request: Request):
            local(request)
            if while_mounting():
                return pending_page()
            if not (entry['receipt'] or {}).get('mounted'):
                return RedirectResponse('/neuro/instalar', status_code=307)
            return RedirectResponse('/neuro/?category=' + category, status_code=307)
        return study

    for category in ('glioma', 'metastasis', 'meningioma', 'anatomia'):
        app.get('/neuro/' + category)(study_route(category))



    ensure_background_work()
    return entry
