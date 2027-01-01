"""Monta o ZIP por fluxo. Só arquivos de dependência identificados pela versão podem vir da estação."""
from collections import defaultdict
from contextlib import ExitStack, contextmanager
from functools import lru_cache
import gzip
import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile
import zipfile

MIB = 1 << 20
MARCA = '.montador-local-suite'
BUILD = Path(__file__).resolve().parent


def digest(reader, output=None):
    state = hashlib.sha256()
    while chunk := reader.read(4 * MIB):
        state.update(chunk)
        if output is not None:
            output.write(chunk)
    return state.hexdigest()


def tamanho(path):
    try:
        return path.stat().st_size
    except OSError:
        return -1


def inventario(ctx, motor):
    import requisitos
    import radai_tasks
    with gzip.open(BUILD / 'inventario-portatil.json.gz', 'rt', encoding='utf8') as fp:
        catalogo = json.load(fp)
    if (catalogo['fingerprint'] != requisitos.calcular(str(motor.RAIZ))['impressao']):
        raise ValueError('O catálogo do pacote portátil deve ser atualizado para os requisitos desta versão.')
    tasks = motor.tasks_do_perfil(ctx)
    datasets = set(radai_tasks.datasets_do_pacote(list(tasks)))
    grupos = defaultdict(dict)
    for rel, info in catalogo['files'].items():
        parts = Path(rel).parts
        tipo = parts[0]
        if tipo == 'ts_weights' and int(parts[1].split('_')[0][7:]) not in datasets:
            continue
        if tipo == 'modelos' and (parts[1] in ctx['modelos_omitidos'] or
                ctx['profile'] == 'lung-rt' and parts[1] not in motor.modelos_do_perfil(ctx)):
            continue
        key = tipo if tipo == 'python' else '/'.join(parts[:2])
        grupos[key][rel] = info[:2]
    presentes = {int(k.split('/Dataset')[1].split('_')[0]) for k in grupos if k.startswith('ts_weights/')}
    if presentes != datasets:
        raise ValueError('O inventário de dependências não cobre o perfil solicitado: ' + str(datasets - presentes))
    return grupos


def catalogo_runtime():
    with gzip.open(BUILD / 'inventario-portatil.json.gz', 'rt', encoding='utf8') as reader:
        return json.load(reader)


@lru_cache(maxsize=1)
def inteiros():
    """Do checkpoint sem o estado do otimizador para o publicado: soma -> (bytes, soma)."""
    catalogo = catalogo_runtime()
    return {catalogo['files'][rel][1]: tuple(info) for rel, info in catalogo['inteiros'].items()}


@lru_cache(maxsize=1)
def limpos():
    """A soma, por arquivo do pacote, do checkpoint sem o estado do otimizador."""
    catalogo = catalogo_runtime()
    return {rel: catalogo['files'][rel][1] for rel in catalogo['inteiros']}


def identidade(origem, info):
    """Soma que a origem tem de ter: a da lista ou, no checkpoint inteiro, a do arquivo publicado."""
    inteiro = inteiros().get(info[1])
    if inteiro and (origem[1].file_size if isinstance(origem, tuple) else tamanho(origem)) == inteiro[0]:
        return inteiro[1]
    return info[1]


def complemento_python(motor, rows, disponiveis, tmp, ctx, estacao, caches):

    catalogo = catalogo_runtime()
    por_pacote = defaultdict(list)
    for rel in rows:
        if rel not in disponiveis:
            item = catalogo['files'][rel]
            dono = catalogo['distributions'][item[2]] if len(item) == 3 else 'python-embed'
            por_pacote[dono].append(rel)
    runtime = dict(ctx, bundle=tmp, py=tmp/'python/python.exe', destino=tmp, cache=tmp/'cache')
    runtime['cache'].mkdir()
    py = estacao/'python/python.exe' if estacao else None
    if not py or not py.is_file() or 'python-embed' in por_pacote:
        for base in caches:
            f = base/'python-embed.zip'
            if f.is_file():
                import artefatos
                if artefatos.conferir(str(f), 'cache/python-embed.zip')[0]:
                    shutil.copyfile(f, runtime['cache']/f.name)
                    break
        motor.etapa_runtime(runtime)
        for rel in por_pacote.pop('python-embed', ()):
            yield rel, tmp/rel, rows[rel][1]
        if not py or not py.is_file():
            motor.etapa_pip(runtime)
            py = runtime['py']
    for pacote, faltam in sorted(por_pacote.items()):
        with tempfile.TemporaryDirectory(prefix='wheel-', dir=tmp) as wheel_tmp:
            destino = Path(wheel_tmp)
            wheels = [f for cache in caches if cache.is_dir() for f in cache.glob('*.whl')]
            def instalar(indices):
                import subprocess
                comando = [str(py), '-B', '-m', 'pip', '--isolated', 'install', '--no-deps',
                           '--no-compile', '--ignore-installed', '--target', str(destino), *indices, pacote]
                return subprocess.run(comando, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=3600,
                                      text=True, encoding='utf8', errors='replace')
            offline = ['--no-index']
            for folder in sorted(set(f.parent for f in wheels)):
                offline.extend(['--find-links', str(folder)])
            r = instalar(offline) if wheels else None
            if r is None or r.returncode:
                r = instalar(['--index-url', 'https://pypi.org/simple', '--extra-index-url',
                              'https://download.pytorch.org/whl/'+ctx['cuda']])
            if r.returncode:
                raise RuntimeError('Falha ao obter '+pacote+': '+r.stdout[-900:])
            for rel in faltam:
                path = Path(rel)
                if path.parts[:3] == ('python','Lib','site-packages'):
                    f = destino.joinpath(*path.parts[3:])
                else:
                    f = destino.joinpath(*path.parts[1:])
                    if not f.is_file():
                        f = destino/'bin'/path.name
                sha = rows[rel][1]
                if path.name in {'RECORD','INSTALLER','REQUESTED','direct_url.json'} or path.parts[1]=='Scripts':


                    sha = None
                if not f.is_file():
                    raise ValueError('O wheel '+pacote+' não forneceu '+rel)
                yield rel, f, sha


def verificar_local(rel, info, pastas, zips, projeto):
    size, expected = info


    for z in zips:
        try:
            m = z.getinfo(projeto + '/' + rel)
            if m.file_size == size:
                with z.open(m) as reader:
                    if digest(reader) == expected:
                        return (z, m)
        except (KeyError, zipfile.BadZipFile, OSError):
            continue
    for base in pastas:
        f = base / rel


        try:
            with f.open('rb') as reader:
                if os.fstat(reader.fileno()).st_size == size and digest(reader) == expected:
                    return f
        except (OSError, PermissionError):
            continue
    inteiro = inteiros().get(expected)
    return verificar_local(rel, inteiro, pastas, zips, projeto) if inteiro else None


def abrir(origem):
    return origem[0].open(origem[1]) if isinstance(origem, tuple) else origem.open('rb')


def escrever(z, nome, origem, sha=None):
    with abrir(origem) as reader, z.open(nome, 'w', force_zip64=True) as out:
        result = digest(reader, out)
    if sha and result != sha:
        raise ValueError('O arquivo foi alterado durante a montagem: ' + nome)
    return result


def enxugar(motor, py, rel, origem, sha, limpo, copia):
    """Faz a cópia sem o estado do otimizador. Falso: não deu, e o pacote leva o arquivo inteiro."""
    try:
        conferir_espaco(copia.parent, copia.parent, 0, 2 * inteiros()[limpo][0])
        with abrir(origem) as reader, copia.open('wb') as out:
            if digest(reader, out) != sha:
                raise OSError('the file changed during the check')
    except OSError as erro:
        motor.log(f'  !! {rel}: the training data was KEPT ({erro}).')
        return False
    return motor._enxugar_e_relatar(py, copia, rel, esperado=limpo)[1].get('estado') == 'enxugado'


def extrair_python(z, prefixo, rows, pasta):
    """Uma estação de preparo nova pode não ter torch. O runtime já conferido e gravado no próprio ZIP tem a versão correta."""
    for rel in rows:
        dst = pasta / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        with z.open(prefixo+rel) as entrada, dst.open('wb') as saida:
            shutil.copyfileobj(entrada, saida, 4*MIB)
    return pasta / 'python/python.exe'


def conferir_espaco(destino, temporario, final, extra):
    volumes = {}
    for pasta, necessario in ((destino, final), (temporario, extra)):
        volume = pasta.stat().st_dev
        existente = volumes.get(volume, (pasta, 0))
        volumes[volume] = (pasta, existente[1] + necessario)
    for pasta, total in volumes.values():
        livre = shutil.disk_usage(pasta).free
        if livre < total:
            raise OSError(f'Espaço insuficiente em {pasta.anchor}: {livre / 2**30:.2f} GiB livres, '
                          f'{total / 2**30:.2f} GiB estimados (ZIP {final / 2**30:.2f}, '
                          f'temporários {extra / 2**30:.2f} GiB).')


def complemento_ts(motor, grupo, rows, disponiveis, caches, tmp, config=None):
    import artefatos
    dataset = grupo.split('/')[1]
    nome = dataset + '.zip'
    spec = artefatos.PESOS_TS[nome]
    arq = None
    for pasta in caches:
        candidato = pasta / nome
        if tamanho(candidato) == spec['bytes'] and artefatos.conferir_peso_ts(str(candidato), nome, dataset)[0]:
            arq = candidato
            break
    if arq is None:
        arq = tmp / nome
        url = 'https://github.com/wasserth/TotalSegmentator/releases/download/' + spec['release'] + '/' + nome
        import pesos_do_preparo
        import radai_config
        local = pesos_do_preparo.fonte_ts(config or tmp / radai_config.NOME_CONFIG,
                                          {"zip": nome, "url": url}, spec)
        if local is None:
            motor._transferir(url, arq, motor._relogio_de_progresso())
        else:
            shutil.copyfile(local, arq)
        ok, msg, _ = artefatos.conferir_peso_ts(str(arq), nome, dataset)
        if not ok:
            raise ValueError(msg)
    with zipfile.ZipFile(arq) as z:
        for rel in rows:
            if rel not in disponiveis:
                m = z.getinfo(rel.split('/', 1)[1])


                with z.open(m) as reader:
                    original = digest(reader)
                yield rel, (z, m), original


def complemento_modelo(motor, grupo, rows, disponiveis, tmp, python_conversao=None, config=None):
    import radai_models
    ident = grupo.split('/')[1]
    for rel in rows:
        if rel in disponiveis:
            target = tmp / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            source = disponiveis[rel]
            with abrir(source) as reader, target.open('wb') as out:
                if digest(reader, out) != identidade(source, rows[rel]):
                    raise ValueError('Cópia local do modelo mudou: ' + rel)
    anterior = os.environ.get('RADAI_MODELOS_DIR')
    python_anterior = os.environ.get('RADAI_PY_CONVERSAO')
    try:
        os.environ['RADAI_MODELOS_DIR'] = str(tmp / 'modelos')
        if ident == 'cubero_hn' and python_conversao is not None:
            os.environ['RADAI_PY_CONVERSAO'] = str(python_conversao)
        import pesos_do_preparo
        import radai_config
        pesos_do_preparo.conferir_marcas(radai_models.pasta_do_modelo(ident), ident, radai_models.MODELOS[ident])
        with pesos_do_preparo.fontes_da_estacao(config or tmp / radai_config.NOME_CONFIG):
            radai_models.baixar(ident)
        motor.conferir_modelos_exigidos(tmp, [ident])
        for rel in rows:
            if rel not in disponiveis:
                yield rel, tmp/rel, identidade(tmp/rel, rows[rel])
    finally:
        if python_anterior is None:
            os.environ.pop('RADAI_PY_CONVERSAO', None)
        else:
            os.environ['RADAI_PY_CONVERSAO'] = python_anterior
        if anterior is None:
            os.environ.pop('RADAI_MODELOS_DIR', None)
        else:
            os.environ['RADAI_MODELOS_DIR'] = anterior


def limpar_sobras(base, prefixo):
    """Apaga as pastas de trabalho que uma montagem interrompida deixou em `base`."""
    for pasta in Path(base).glob(prefixo + '*'):
        marca = pasta / MARCA
        if pasta.is_symlink() or not marca.is_file():
            continue
        try:
            # GUARDA: a montagem em andamento mantém a marca aberta, e o Windows recusa apagá-la.
            marca.unlink()
        except OSError:
            continue
        shutil.rmtree(pasta, ignore_errors=True)
        if pasta.is_dir():
            marca.touch()


@contextmanager
def pasta_de_trabalho(base, prefixo):
    """Pasta temporária marcada como do montador: a próxima montagem limpa o que esta deixar se for interrompida."""
    limpar_sobras(base, prefixo)
    with tempfile.TemporaryDirectory(prefix=prefixo, dir=base) as pasta:
        with open(Path(pasta) / MARCA, 'x'):
            yield pasta


def exigir_destino_local(*pastas):
    import radai_archive
    for pasta in pastas:
        caminho = Path(pasta).resolve()
        sincronizada, motivo = radai_archive.em_pasta_sincronizada(str(caminho))
        if sincronizada:
            raise ValueError(f"Escolha uma pasta local para montar o pacote. {caminho} sincroniza com a nuvem ({motivo}).")


def montar(motor, ctx, estacao=None, caches=()):
    import artefatos
    import radai_models
    exigir_destino_local(ctx["preparo"], ctx["saida"], tempfile.gettempdir())
    grupos = inventario(ctx, motor)
    base = Path(ctx['preparo'])
    target = ctx['saida'] / (ctx['produto'] + '_BUNDLE_v' + ctx['versao'] + '.zip')
    target.parent.mkdir(parents=True, exist_ok=True)
    extras = [Path(p) for p in os.environ.get('LOCAL_SUITE_BUNDLE_CACHE','').split(os.pathsep) if p]
    cache_paths = [Path(x).resolve() for x in (*caches, *extras)]
    acervo = Path(os.environ.get('SystemDrive', 'C:') + '/')/'AI_BUNDLES'
    if acervo.is_dir():
        cache_paths.append(acervo)
    downloads = Path.home()/'Downloads'
    if downloads.is_dir():
        cache_paths.append(downloads)
    pastas = [p.resolve() for p in (estacao, base / '_montagem' / ctx['projeto'], *cache_paths) if p and p.is_dir()]
    arquivos = {p for p in cache_paths if p.is_file() and p.suffix.lower() == '.zip'}
    for path in [base, *cache_paths]:
        if path.is_dir():
            arquivos.update(path.glob('*BUNDLE*.zip'))
            arquivos.update(path.glob(ctx['projeto'] + '_v*/*BUNDLE*.zip'))
    caches_ts = [*cache_paths, base / '_montagem/cache/pesos_ts']
    if estacao:
        caches_ts.append(estacao / '_instalacao/cache/pesos_ts')
    scratch_base = Path(tempfile.gettempdir())
    with ExitStack() as life:
        scratch = Path(life.enter_context(pasta_de_trabalho(scratch_base, 'suite-portatil-')))

        zips = []
        for p in sorted(arquivos):
            try:
                zips.append(life.enter_context(zipfile.ZipFile(p)))
            except (OSError, zipfile.BadZipFile):
                continue
        fontes = {}
        faltas = {}
        final = 0
        extra = 0
        componentes = 0
        for grupo, rows in grupos.items():
            # GUARDA: o disco tem de caber os checkpoints inteiros, porque a limpeza pode não acontecer.
            tamanhos = {rel: inteiros().get(sha, (n,))[0] for rel, (n, sha) in rows.items()}
            for numero, (rel, info) in enumerate(rows.items(), 1):
                if numero % 2500 == 0:
                    motor.log(f'  {grupo}: conferindo arquivo {numero} de {len(rows)}.')
                f = verificar_local(rel, info, pastas, zips, ctx['projeto'])
                if f is not None:
                    fontes[rel] = f
                    if identidade(f, info) == info[1]:
                        tamanhos[rel] = info[0]
            size = sum(tamanhos.values())
            final += size + len(rows) * 400
            faltas[grupo] = sum(r[0] for rel, r in rows.items() if rel not in fontes)
            if faltas[grupo]:
                if grupo == 'python':
                    catalogo = catalogo_runtime()
                    por_dono = defaultdict(int)
                    donos_ausentes = set()
                    for rel, (n, _) in rows.items():
                        file_info = catalogo['files'][rel]
                        dono = file_info[2] if len(file_info) == 3 else -1
                        por_dono[dono] += n
                        if rel not in fontes:
                            donos_ausentes.add(dono)
                    extra = max(extra, max(por_dono[k] for k in donos_ausentes) * 2)
                elif grupo.startswith('ts_weights/'):
                    componentes = max(componentes, artefatos.PESOS_TS[grupo.split('/')[1]+'.zip']['bytes'])
                else:
                    baixados = sum(n for _, n in radai_models.MODELOS[grupo.split('/')[1]]['arquivos'])
                    componentes = max(componentes, size + max(size, baixados))
            motor.log(f'  {grupo}: {sum(rel in fontes for rel in rows)}/{len(rows)} arquivos locais conferidos.')
        python_local = estacao / 'python/python.exe' if estacao else None
        if not python_local or not python_local.is_file():
            python_local = None
        runtime = 0 if python_local else sum(n for n, _ in grupos['python'].values())
        conversao = 3 * 1024**3 if faltas.get('modelos/cubero_hn') else 0
        ao_lado = max(componentes, conversao) + runtime
        extra = max(extra, componentes, conversao and conversao + runtime)
        motor.log(f'ZIP no destino ~{final/2**30:.2f} GiB. Temporários em {scratch.anchor} '
                  f'~{extra/2**30:.2f} GiB + código e galeria.')
        conferir_espaco(target.parent, scratch, final + 128*MIB, extra + 128*MIB)
        limpar = any(sha in inteiros() and (rel not in fontes or identidade(fontes[rel], (n, sha)) != sha)
                     for rows in grupos.values() for rel, (n, sha) in rows.items())
        work = dict(ctx, destino=scratch, bundle=scratch/'app', cache=scratch/'cache',
                    reutilizar_instalacao=estacao)
        work['cache'].mkdir()
        import galeria_publica
        galeria, _ = galeria_publica.catalogo(motor.RAIZ/'app/data')
        for cache_dir in [*cache_paths, base/'_montagem/cache',
                          *((estacao/'_instalacao/cache',) if estacao else ())]:
            fonte = cache_dir/galeria['filename'] if cache_dir.is_dir() else cache_dir
            if tamanho(fonte) == galeria['bytes'] and galeria_publica.confere(fonte, galeria['sha256']):
                shutil.copyfile(fonte, work['cache']/galeria['filename'])
                break
        work['bundle'].mkdir()
        motor._montar_codigo(work)
        motor._gravar_selecao_modelos(work, work['bundle'])
        instaladores = motor._avulsos_do_pacote(work)
        with pasta_de_trabalho(target.parent, '.suite-zip-') as output_tmp:
            partial = Path(output_tmp) / target.name
            hashes = {}
            with zipfile.ZipFile(partial, 'w', allowZip64=True) as out:
                prefixo = ctx['projeto'] + '/'
                copia = scratch / 'peso.pth'

                def gravar(rel, origem, sha, limpo):
                    if limpar and sha != limpo and limpo in inteiros() and enxugar(
                            motor, python_local, rel, origem, sha, limpo, copia):
                        origem, sha = copia, limpo
                    hashes[rel] = escrever(out, prefixo+rel, origem, sha)
                    copia.unlink(missing_ok=True)

                for grupo in ['python', *(g for g in grupos if g != 'python')]:
                    rows = grupos[grupo]
                    if grupo != 'python' and limpar and python_local is None:
                        try:
                            conferir_espaco(target.parent, scratch, final - tamanho(partial), ao_lado + 128*MIB)
                            python_local = extrair_python(out, prefixo, grupos['python'], scratch/'runtime')
                        except OSError as erro:
                            motor.log(f'  !! The training data will be KEPT in the models ({erro}).')
                            shutil.rmtree(scratch/'runtime', ignore_errors=True)
                            limpar = False
                    for rel, info in rows.items():
                        if rel in fontes:
                            gravar(rel, fontes[rel], identidade(fontes[rel], info), info[1])
                    if not faltas[grupo]:
                        continue
                    motor.log('  Completando recursos ausentes de ' + grupo)
                    with tempfile.TemporaryDirectory(dir=scratch, prefix='componente-') as folder:
                        sub = Path(folder)
                        config = (Path(estacao) if estacao else sub) / "radai_watcher.config"
                        if grupo == 'python':
                            novos = complemento_python(motor, rows, fontes, sub, work, estacao, caches_ts)
                        elif grupo.startswith('ts_weights/'):
                            novos = complemento_ts(motor, grupo, rows, fontes, caches_ts, sub, config)
                        else:
                            conversor = python_local
                            if grupo == 'modelos/cubero_hn' and conversor is None:
                                conversor = extrair_python(out, prefixo, grupos['python'], sub)
                            novos = complemento_modelo(motor, grupo, rows, fontes, sub, conversor, config)
                        for rel, src, sha in novos:
                            gravar(rel, src, sha, rows[rel][1])
                with (work['bundle']/'plugins.txt').open('a', encoding='utf8') as fp:
                    fp.write('LEVADO='+','.join(motor.tasks_do_perfil(ctx))+'\n')
                    fp.write('MODELOS_LEVADOS='+','.join(sorted(g.split('/')[1] for g in grupos if g.startswith('modelos/')))+'\n')
                for p in motor._arquivos_do_bundle(work['bundle'], ctx['modelos_omitidos']):
                    out.write(p, prefixo+p.relative_to(work['bundle']).as_posix())
                for name, source in instaladores:
                    if name == 'MANIFESTO.txt':

                        with source.open('w', encoding='utf8') as fp:
                            fp.write('Local Suite '+ctx['versao']+'\nComponentes conferidos e gravados no pacote:\n')
                            for rel, sha in sorted(hashes.items()):
                                fp.write(sha+'  '+rel+'\n')
                            fp.write('\nCheckpoints sem o estado do otimizador, com a soma do arquivo publicado:\n')
                            for rel, sha in sorted(hashes.items()):
                                if sha in inteiros():
                                    fp.write(inteiros()[sha][1]+'  '+rel+'\n')
                    out.write(source, name)

            motor.etapa_distribuir(dict(ctx, pacote=partial))
            for z in zips:
                z.close()
            os.replace(partial, target)
    motor.log('Pacote completo: ' + str(target))
    return target
