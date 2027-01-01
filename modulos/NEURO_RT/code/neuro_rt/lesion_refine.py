"""Borda fina das metástases e vasos do encéfalo em volta delas, do resultado da rede até o contorno e a tela.

O cálculo mora na suíte (radai_lesao_rm e radai_vasos_rm). Aqui ficam a chamada, o pacote privado que acompanha a máscara
da metástase e a gravação do que a tela lê. Sem o cálculo, o estudo sai com a máscara da rede e um aviso.

Quem monta as vistas chama `write_views(job, manifest, image, destination)`.
"""
from dataclasses import replace
import hashlib
import json
from pathlib import Path
import shutil
import traceback

from .study_protocols import LESION, METASTASIS as MODEL, VESSELS
from .study_types import ContractMessage, MaskArtifact

HOST_MODULES = ('radai_lesao_rm', 'radai_vasos_rm')
SCHEMA = 'neuro-rt/lesions/1'
PACKAGE_KIND, PACKAGE_NAME = 'lesion_package', 'lesions.npz'
RINGS = ('z', 'fim', 'area', 'xy')
BRAIN = 'brain_predictions/labels_Brain.nii.gz'
VIEW_MM, VIEW_SIDE_MM, FAR = .5, 40., 255
SEAM_MM, JOINED_VOXELS = 3., 1.2e7
# GUARDA: estes códigos saem na tela pela tradução; código fora destas listas é descartado em result_store.
BORDER_REASONS = ('host_outdated', 'failed', 'thick_slices', 'no_brain', 'no_contrast')
VESSEL_REASONS = ('corte_grosso', 'encefalo_vazio', 'encefalo_invalido', 'sem_contraste', 'nenhum_visto', 'erro')
_BORDER_FROM_HOST = {'corte_grosso': 'thick_slices', 'encefalo_vazio': 'no_brain', 'encefalo_invalido': 'no_brain',
                     'sem_contraste': 'no_contrast'}


def host_signature(host_app):
    """Identidade do cálculo instalado na suíte, ou None quando ela ainda não o tem."""
    from integration.host_imports import host_module_path
    digest = hashlib.sha256()
    for name in HOST_MODULES:
        path = host_module_path(host_app, name) if host_app else None
        if path is None:
            return None
        digest.update(path.read_bytes())
    return digest.hexdigest()


def refinement_failed(result):
    """Resultado em que o cálculo parou por erro: a repetição pedida pelo usuário calcula de novo."""
    return any(w.code in ('fine_border_unavailable', 'vessels_unavailable', 'vessels_partial')
               and w.details.get('reason') in ('failed', 'erro') for w in result.warnings)


def _message(code, text, **details):
    return ContractMessage(code, text, details)


def refine(masks, prepared, raw_dir, context):
    """Devolve as máscaras com a borda fina e os vasos, e os avisos. Falha do cálculo devolve as de hoje."""
    from .adapters.base import RunCancelled
    tumour = next((mask for mask in masks if mask.model_id == MODEL and mask.class_id == LESION), None)
    if tumour is None:
        return masks, []
    try:
        return _refine(masks, tumour, prepared, Path(raw_dir), context)
    except RunCancelled:
        raise
    except _Unavailable as reason:
        code = str(reason)
    except Exception as error:
        # GUARDA: o texto do erro pode trazer caminho do estudo; só o tipo e a linha do código vão para o registro.
        code = 'failed'
        where = ' < '.join('%s:%d' % (Path(f.filename).name, f.lineno)
                           for f in reversed(traceback.extract_tb(error.__traceback__)[-4:]))
        print('Borda fina indisponivel: %s em %s' % (type(error).__name__, where), flush=True)
    return masks, [_message('fine_border_unavailable', 'A metástase saiu com a máscara da rede, sem a borda fina e sem os vasos.',
                            reason=code)]


class _Unavailable(Exception):
    pass


def _refine(masks, tumour, prepared, raw_dir, context):
    import numpy as np
    import SimpleITK as sitk
    from .geometry_pipeline import verify_reference_geometry
    from .imaging import geometry
    from .scientific_io import read_image, write_image
    if host_signature(getattr(context, 'host_app', None)) is None:
        raise _Unavailable('host_outdated')
    from integration.host_imports import prepare_host_imports
    prepare_host_imports(context.host_app)
    import radai_lesao_rm as engine
    network = read_image(str(tumour.path))
    rede = sitk.GetArrayFromImage(network) > 0
    if not rede.any():
        return masks, []
    brain = read_image(str(raw_dir / BRAIN))
    image = read_image(str(prepared.channel_paths[0]))
    if not verify_reference_geometry(image, network).valid:
        raise ValueError('A imagem do modelo está fora da grade da máscara.')
    if not verify_reference_geometry(brain, network).valid:
        brain = sitk.Resample(brain, network, sitk.Transform(3, sitk.sitkIdentity), sitk.sitkNearestNeighbor, 0, sitk.sitkUInt8)
    direction = np.asarray(network.GetDirection(), float).reshape(3, 3)
    spacing = np.asarray(network.GetSpacing(), float)[::-1]
    context.checkpoint('refining', .1)
    done = engine.refinar_na_serie(
        sitk.GetArrayFromImage(image).astype(np.float32), spacing, rede, sitk.GetArrayFromImage(brain) > 0,
        orientacao=direction.T[::-1], cancelar=context.cancel_requested,
        avisar=lambda ready, total: context.checkpoint('refining', min(.95, .1 + .85 * ready / max(total, 1))))
    lesion, vessel = done['estruturas'][engine.METASTASE], done['estruturas'][engine.VASOS]
    entries, crops = _entries(done, sitk.GetArrayViewFromImage(image), rede, spacing, np.asarray(network.GetOrigin(), float),
                              direction)
    fine = lesion is not None and any(crop is not None for crop in done['recortes'])
    if fine and not _keeps_every_lesion(rede, lesion['mascara']):
        raise ValueError('A borda fina deixou de fora uma lesão da rede.')
    state = done['motivo_vasos'] if done['motivo_vasos'] in VESSEL_REASONS else '' if not done['motivo_vasos'] else 'erro'
    summary = {'schema': SCHEMA, 'engine': int(done['versao']), 'acquired_mm': [float(v) for v in network.GetSpacing()],
               'lesions': entries, 'vessels': state or 'ok'}
    folder = Path(context.job_dir).resolve() / 'lesions'
    folder.mkdir(parents=True, exist_ok=True)
    arrays = {'summary': np.frombuffer(json.dumps(summary, allow_nan=False).encode(), np.uint8),
              'fine': np.array(fine), 'network': np.packbits(rede), 'shape': np.array(rede.shape)}
    for number, crop in enumerate(crops):
        arrays.update({'crop%d_%s' % (number, name): value for name, value in crop.items()})
    output, details = list(masks), {'engine': summary['engine'], 'vessels': summary['vessels'], 'lesions': entries,
                                    'review_points': _points(done['conferir'], network.GetOrigin(), direction)}
    if fine:
        arrays.update({'%s_%s' % (LESION, name): lesion['aneis'][name] for name in RINGS})
    if vessel is not None:
        arrays.update({'%s_%s' % (VESSELS, name): vessel['aneis'][name] for name in RINGS})
    package = folder / PACKAGE_NAME
    with package.open('wb') as stream:
        np.savez_compressed(stream, **arrays)
    provenance = {**tumour.provenance, 'lesion_package': str(package), 'lesion_refinement': details}

    def save(bits, name):
        restored = sitk.GetImageFromArray(np.asarray(bits, np.uint8))
        restored.CopyInformation(network)
        path = folder / (name + '.nii.gz')
        write_image(restored, str(path))
        return str(path), geometry(restored)

    refined = replace(tumour, provenance=provenance)
    if fine:
        path, grid = save(lesion['mascara'], LESION)
        refined = replace(refined, path=path, geometry=grid)
    output[output.index(tumour)] = refined
    if vessel is not None:
        path, grid = save(vessel['mascara'], VESSELS)
        output.append(MaskArtifact(MODEL, VESSELS, path, grid, 'reference',
                                   {'derived_from': LESION, 'reference_ticket': context.reference.ticket}))
    warnings = []
    if not fine:
        warnings.append(_message('fine_border_unavailable', 'A metástase saiu com a máscara da rede, sem a borda fina.',
                                 reason=_BORDER_FROM_HOST.get(done['motivo_vasos'], 'failed')))
    else:
        kept = [row['number'] for row in entries if row['state'] == 'kept']
        if kept:
            warnings.append(_message('lesion_border_kept', 'Lesões que ficaram com a borda da rede.', numbers=kept))
    if state:
        warnings.append(_message('vessels_unavailable' if vessel is None else 'vessels_partial',
                                 'Os vasos em volta das lesões faltam ou estão incompletos.', reason=state))
    if done['falhas']:
        print('Borda fina, etapas com falha: ' + ', '.join(done['falhas']), flush=True)
    context.checkpoint('refining', .97)
    return output, warnings


def _keeps_every_lesion(network, fine):
    import numpy as np
    from scipy import ndimage as ndi
    near = np.ones((3, 3, 3), bool)
    labels, count = ndi.label(network, near)
    # GUARDA: a borda pode sair um pixel para o lado numa lesão de poucos pixels; por isso a vizinhança entra na conta.
    seen = np.unique(labels[ndi.binary_dilation(fine, near) & network])
    return len(seen[seen > 0]) == count


def _points(found, origin, direction):
    return [{'center_lps': _lps(row['centro_mm'], origin, direction), 'diameter_mm': _number(row.get('diametro_mm'))}
            for row in found]


def _lps(mm_zyx, origin, direction):
    import numpy as np
    return [round(float(v), 4) for v in np.asarray(origin, float) + direction @ np.asarray(mm_zyx, float)[::-1]]


def _number(value, digits=4):
    import math
    return None if value is None or not math.isfinite(float(value)) else round(float(value), digits)


def _coded(field, step):
    """Distância com sinal em bytes: 128 na borda, 32 por milímetro, menor que 128 dentro."""
    import numpy as np
    return np.clip(np.rint(128 + np.asarray(field, np.float32) * step * 32), 0, 255).astype(np.uint8)


def _entries(done, image, network, spacing, origin, direction):
    """As linhas de lesoes.json e os recortes que a tela mostra, na mesma ordem."""
    entries, crops = [], []
    for row, crop in zip(done['lesoes'], done['recortes']):
        if crop is None:
            shown = _plain_crop(row, image, network, spacing)
        else:
            step = crop['quantum_mm']
            border = _coded(crop['lesao'], step)
            shown = {'image': crop['imagem'], 'lesion': border, 'spacing': crop['passo_mm'], 'corner': crop['canto_mm'],
                     'vessel': None if crop['vaso'] is None else _coded(crop['vaso'], step)}
        near, number = row.get('vaso'), int(row['numero'])
        reason = row['motivo'] or None
        entries.append({
            'number': number, 'file': 'lesao_%03d.bin' % number, 'shape': [int(n) for n in shown['image'].shape],
            'spacing_mm': [float(v) for v in shown['spacing']], 'origin_lps': _lps(shown['corner'], origin, direction),
            'axes_lps': [[float(v) for v in axis] for axis in direction.T[::-1]],
            'center_lps': _lps(row['centro_mm'], origin, direction),
            'volume_cm3': _number(row['volume_ml']), 'network_volume_cm3': _number(row['volume_rede_ml']),
            'long_axis_mm': _number(row['longo_mm'], 2), 'short_axis_mm': _number(row['curto_mm'], 2),
            'diameter_3d_mm': _number(row['longo_3d_mm'], 2),
            'state': 'refined' if row['situacao'] == 'refinada' else 'kept', 'reason': reason,
            'uncertain': _number(row['incerta'], 3),
            'vessel': {'distance_mm': _number(near['distancia_mm'], 2) if near else None,
                       'caliber_mm': _number(near['calibre_mm'], 2) if near else None,
                       'touches': bool(near and near['encosta'])},
            'warnings': [str(code) for code in row['avisos']]})
        fields = {'image': shown['image'], 'lesion': shown['lesion']}
        if shown['vessel'] is not None:
            fields['vessel'] = shown['vessel']
        crops.append(fields)
    return entries, crops


def _plain_crop(row, image, network, spacing):
    """Recorte de exibição da lesão sem cálculo: a imagem em volta e a distância até a máscara da rede."""
    import numpy as np
    from scipy import ndimage as ndi
    import radai_vasos_rm as host
    center = np.asarray(row['centro_mm'], float) / spacing
    labels, _ = ndi.label(network, np.ones((3, 3, 3), bool))
    places = np.argwhere(network)
    mine = labels[tuple(places[np.argmin((((places - center) * spacing) ** 2).sum(1))])]
    lesion = labels == mine
    box = host.em_volta(ndi.find_objects(lesion.astype(np.uint8))[0], spacing, network.shape, lado_mm=VIEW_SIDE_MM, volta_mm=10.)
    part = np.asarray(image[box], np.float32)
    grid = host.Grade(part.shape, spacing, max(VIEW_MM, float(np.prod(np.array(part.shape) * spacing) / 4e6) ** (1 / 3)))
    fine = grid.imagem(part)
    low, high = np.percentile(part, 2), np.percentile(part, 99.8)
    shown = np.clip((fine - low) / max(float(high - low), 1e-6), 0, 1)
    corner = grid.mm([0, 0, 0]) + [x.start * s for x, s in zip(box, spacing)]
    # GUARDA: a distância interpolada de uma lesão de um pixel não chega a ser negativa; sem isto ela sumiria do recorte.
    nearest = [np.clip(np.rint(grid.mm(np.arange(n)[:, None])[:, k] / spacing[k]).astype(int), 0, part.shape[k] - 1)
               for k, n in enumerate(grid.forma)]
    field = grid.sinal(lesion[box], 4.)
    field = np.where(lesion[box][np.ix_(*nearest)], np.minimum(field, -.1), field)
    return {'image': (shown * 255).round().astype(np.uint8), 'lesion': _coded(field, 1.), 'vessel': None,
            'spacing': grid.sp, 'corner': corner}


def _package(job, manifest):
    """O pacote da metástase deste estudo, aberto só de dentro da pasta privada; None quando não há."""
    import numpy as np
    job = Path(job).resolve()
    results = manifest.get('results', []) if isinstance(manifest, dict) else [r.to_dict() for r in manifest.results]
    for result in results:
        for mask in result.get('masks', []):
            path = mask.get('provenance', {}).get('lesion_package')
            if mask.get('class_id') != LESION or not isinstance(path, str):
                continue
            source = Path(path).resolve()
            if source.is_relative_to(job) and source.is_file():
                with np.load(source, allow_pickle=False) as stored:
                    return {name: stored[name] for name in stored.files}
    return None


def ready_contours(job, manifest):
    """Contornos prontos por classe, no formato que o gravador da suíte recebe em aneis_prontos."""
    stored = _package(job, manifest) or {}
    return {key: {name: stored['%s_%s' % (key, name)] for name in RINGS}
            for key in (LESION, VESSELS) if '%s_%s' % (key, RINGS[0]) in stored}


def write_views(job, manifest, image, destination):
    """Grava lesoes.json e os recortes em `destination` e devolve o que entra no manifesto e na cena.

    `manifest` é o JSON do estudo e `image` a referência já lida. A suíte precisa estar no caminho de importação.
    Devolve {'artifacts': [...], 'meshes': {(modelo, classe): (vértices LPS, faces)}, 'summary': dict ou None}. Sem pacote,
    tudo vem vazio e as vistas ficam como antes. Classe ausente em `meshes` continua com a malha da máscara.
    """
    stored = _package(job, manifest)
    if stored is None:
        return {'artifacts': [], 'meshes': {}, 'summary': None}
    summary = json.loads(stored['summary'].tobytes().decode())
    destination = Path(destination)
    artifacts = []
    for number, row in enumerate(summary['lesions']):
        shown = stored['crop%d_image' % number]
        vessel = stored.get('crop%d_vessel' % number)
        with (destination / row['file']).open('wb') as stream:
            stream.write(shown.tobytes())
            stream.write(stored['crop%d_lesion' % number].tobytes())
            stream.write(vessel.tobytes() if vessel is not None else bytes([FAR]) * shown.size)
        artifacts.append({'kind': 'lesion', 'path': 'views/' + row['file'], 'logical_name': row['file']})
    from .result_store import atomic_json
    atomic_json(destination / 'lesoes.json', summary)
    artifacts.append({'kind': 'lesion', 'path': 'views/lesoes.json', 'logical_name': 'lesoes.json'})
    meshes = {}
    if bool(stored['fine']):
        meshes[MODEL, LESION] = _lesion_surface(stored, summary['lesions'])
        meshes[MODEL, VESSELS] = _vessel_surface(stored, summary['lesions'], _delivered_mm3(job, manifest, VESSELS))
    return {'artifacts': artifacts, 'meshes': {k: v for k, v in meshes.items() if v is not None}, 'summary': summary}


def _lesion_surface(stored, rows):
    """Superfície de cada lesão no seu recorte, em LPS."""
    import numpy as np
    parts = []
    for number, row in enumerate(rows):
        field = stored.get('crop%d_lesion' % number)
        if field is not None:
            step = np.array(row['spacing_mm'], float)
            parts.append(_closed(field.astype(np.float32) - 128, np.array(row['origin_lps'], float), step, row['axes_lps']))
    return _together(parts)


def _vessel_surface(stored, rows, delivered_mm3):
    """Superfície única dos vasos em LPS: recortes que se tocam viram um campo só antes da superfície.

    GUARDA: costurar malhas prontas de recortes vizinhos deixa a superfície aberta na emenda. O campo de cada recorte pesa
    pela distância até a beira dele, e por isso a passagem de um para o outro não tem degrau.
    """
    import numpy as np
    from scipy import ndimage as ndi
    crops = []
    for number, row in enumerate(rows):
        field = stored.get('crop%d_vessel' % number)
        if field is None:
            continue
        axes, step = np.array(row['axes_lps'], float), np.array(row['spacing_mm'], float)
        if crops:
            corner = axes @ (np.array(row['origin_lps'], float) - origin)
        else:
            origin, corner = np.array(row['origin_lps'], float), np.zeros(3)
        crops.append((field, corner, corner + (np.array(field.shape) - 1) * step, step))
    if not any((field < 128).any() for field, *_ in crops):
        return None
    joined = []
    for group in _touching(crops):
        low, high = np.min([c[1] for c in group], 0), np.max([c[2] for c in group], 0)
        step = np.median([c[3] for c in group], 0)
        step = step * max(1., float(np.prod((high - low) / step + 1) / JOINED_VOXELS) ** (1 / 3))
        shape = np.maximum(2, np.ceil((high - low) / step - 1e-6).astype(int) + 1)
        total, weight = np.zeros(shape, np.float32), np.zeros(shape, np.float32)
        for field, start, stop, own in group:
            first = np.maximum(0, np.ceil((start - low) / step - 1e-6).astype(int))
            last = np.minimum(shape, np.floor((stop - low) / step + 1e-6).astype(int) + 1)
            here = tuple(slice(a, b) for a, b in zip(first, last))
            value = ndi.affine_transform(field.astype(np.float32), step / own, (low + first * step - start) / own,
                                         tuple(last - first), order=1, mode='nearest')
            depth = np.full(value.shape, SEAM_MM, np.float32)
            for k in range(3):
                at = low[k] + np.arange(first[k], last[k]) * step[k]
                edge = np.minimum(at - start[k], stop[k] - at).clip(0) + 1e-2
                depth = np.minimum(depth, edge.reshape([-1 if n == k else 1 for n in range(3)]))
            total[here] += value * depth
            weight[here] += depth
        seen = weight > 0
        total[seen] /= weight[seen]
        total[~seen] = FAR
        joined.append((total - 128, origin + low @ axes, step))
    level = _level_of(joined, delivered_mm3)
    return _together([_closed(field - level, corner, step, axes) for field, corner, step in joined])


def _touching(crops):
    """Recortes em grupos: no mesmo grupo ficam os que têm volume em comum, direto ou por meio de outro."""
    groups = []
    for crop in crops:
        near, away = [], []
        for group in groups:
            (near if any((crop[1] < c[2]).all() and (c[1] < crop[2]).all() for c in group) else away).append(group)
        groups = away + [[crop] + [c for group in near for c in group]]
    return groups


def _level_of(fields, delivered_mm3):
    """Quanto a superfície sai do zero, no código da distância, para ter o volume da máscara entregue; até 0,25 mm.

    GUARDA: a máscara entregue guarda o pixel tocado pelo vaso fino, e a superfície no zero sai com menos volume que ela.
    """
    import numpy as np
    if not delivered_mm3:
        return 0.
    near = [(field[np.abs(field) < 40], (field <= -40).sum(), float(step.mean()) * 32, float(np.prod(step)))
            for field, _, step in fields]
    low, high = 0., 8.
    for _ in range(9):
        level = (low + high) / 2
        filled = sum((deep + np.clip(.5 - (value - level) / width, 0, 1).sum()) * size for value, deep, width, size in near)
        low, high = (level, high) if filled < delivered_mm3 else (low, level)
    return (low + high) / 2


def _closed(field, corner, step, axes):
    """Superfície fechada de um campo de distância, com a face para fora; None quando não há nada dentro."""
    import numpy as np
    from skimage.measure import marching_cubes
    if not (field < 0).any():
        return None
    axes = np.array(axes, float)
    level = np.pad(field, 1, constant_values=32.)
    points, faces, _, _ = marching_cubes(np.where(level == 0, .01, level), 0.)
    # GUARDA: os eixos vêm na ordem z, y, x, que é a de mão esquerda na série comum; a face tem de olhar para fora da lesão.
    return corner + ((points - 1) * step) @ axes, faces[:, ::-1] if np.linalg.det(axes) < 0 else faces


def _together(parts):
    import numpy as np
    parts, total, triangles = [part for part in parts if part is not None], 0, []
    for points, faces in parts:
        triangles.append(faces + total)
        total += len(points)
    return (np.concatenate([points for points, _ in parts]), np.concatenate(triangles)) if parts else None


def _delivered_mm3(job, manifest, class_id):
    """Volume da máscara gravada no estudo, em mm3; 0 quando ela não está lá."""
    import numpy as np
    import SimpleITK as sitk
    from .scientific_io import read_image
    results = manifest.get('results', []) if isinstance(manifest, dict) else [r.to_dict() for r in manifest.results]
    for mask in (mask for result in results if result.get('model_id') == MODEL for mask in result.get('masks', [])):
        path = Path(mask['path']).resolve()
        if mask.get('class_id') == class_id and path.is_relative_to(Path(job).resolve()) and path.is_file():
            stored = read_image(str(path))
            return float(np.count_nonzero(sitk.GetArrayViewFromImage(stored)) * np.prod(stored.GetSpacing()))
    return 0.


def rehome(mask, source, digest, folder):
    """Copia o pacote guardado para a pasta da repetição, conferido, e aponta a máscara para a cópia."""
    from .integrity import sha256_file
    target = Path(folder) / PACKAGE_NAME
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, target)
    if sha256_file(target) != digest:
        raise ValueError('Pacote das lesões alterado durante a cópia.')
    return replace(mask, provenance={**mask.provenance, 'lesion_package': str(target)})
