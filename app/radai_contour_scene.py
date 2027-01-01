"""Superfícies de exibição. O acabamento visual nunca altera uma máscara do editor."""
import numpy as np

MAX_CROP_VOXELS = 12_000_000
MAX_ROI_FACES = 250_000
MAX_SCENE_FACES = 500_000
STUDIO_FACES = 2_000_000
NEW_ROI_FACES = 30_000


def _studio_target(session, shown):
    """Triângulos por estrutura: a pequena usa os que a forma pede e as grandes dividem o resto da cena."""
    import radai_recon3d as recon
    g = session.geo
    for number in shown:
        roi = session.rois[number]
        if 'shape_faces' in roi:
            continue
        rings = [np.asarray(c.get('ContourData', []), dtype=float)
                 for c in (roi.get('contours') or {}).get('ContourSequence', [])]
        rings = [(p.reshape(-1, 3) @ g['direction'])[:, :2] for p in rings if p.size >= 9 and p.size % 3 == 0]
        roi['shape_faces'] = recon.triangulos_da_forma([(0, rings)], g['spacing'][0]) if rings else NEW_ROI_FACES
    share = recon.teto_por_estrutura([session.rois[n]['shape_faces'] for n in shown], STUDIO_FACES)
    return int(min(MAX_ROI_FACES / 1.15, share))


def _original_surface(session, number, roi, target):
    """Reconstrói os vetores originais no plano da TC, sem rasterizar para edição."""
    from radai_contour_edit import check_preview
    import radai_recon3d as recon
    rc = roi.get('contours')
    if number in session.dirty or not rc or rc.get('SourcePixelPlanesCharacteristicsSequence'):
        return None
    contours = rc.get('ContourSequence', [])
    kinds = {str(c.get('ContourGeometricType','')) for c in contours}
    ds = session.original

    if kinds != {'CLOSEDPLANAR_XOR'} and not (
            kinds == {'CLOSED_PLANAR'} and ds is not None
            and ds.get('Manufacturer') in ('Local Suite','Radioterapia.AI')
            and ds.get('ManufacturerModelName') == 'RadAI motor'):
        return None
    g = session.geo
    sop = {str(h.SOPInstanceUID):i for i,h in enumerate(g['headers'])}
    spacing = np.asarray(g['spacing'][::-1])
    shape = np.asarray(g['volume'].shape[::-1])
    rings = []
    for c in contours:
        check_preview()
        pts = np.asarray(c.get('ContourData',[]), dtype=float)
        if pts.size < 9 or pts.size % 3 or not np.isfinite(pts).all():
            return None
        plane = (pts.reshape(-1,3)-g['origin']) @ g['direction']
        xyz = plane / spacing
        k = int(round(float(xyz[:,2].mean())))


        if (not 0 <= k < shape[2] or np.max(np.abs(xyz[:,2]-k))*spacing[2] > .05
                or (xyz[:,:2] < -1).any() or (xyz[:,:2] > shape[:2]).any()
                or any(sop.get(str(r.get('ReferencedSOPInstanceUID',''))) != k
                       for r in c.get('ContourImageSequence',[]))):
            return None
        rings.append(plane)
    session._memory(160*1024**2)
    try:
        points, faces, _ = recon.malha_da_estrutura(
            rings, np.arange(shape[2])*spacing[2], teto_triangulos=target,
            face_externa=recon.e_casca(roi['name']), **recon.opcoes_da_malha(roi['name'], rings))
    except ValueError:
        return None
    check_preview()
    if not len(faces) and getattr(session, 'leitura', False):
        # GUARDA: peça menor que a célula some inteira do 3D; a célula acompanha o lado menor dela, como em malhas.bin.
        side = min(float(np.ptp(p[:, :2], axis=0).min()) for p in rings)
        points, faces, _ = recon.malha_da_estrutura(rings, np.arange(shape[2])*spacing[2], teto_triangulos=target,
                                                    passo_mm=max(side / 6, .05), suavizar_mm=0)
    if not len(faces):
        return None
    return g['origin'] + points @ g['direction'].T, faces


def _studio_surface(session, mask, lo, hi, target):
    """Acabamento da Reconstrução 3D apenas para a prévia. Mantém a origem LPS do recorte."""
    import radai_recon3d as recon
    from radai_contour_edit import check_preview
    g = session.geo
    crop = mask[tuple(slice(a,b) for a,b in zip(lo,hi))]
    spacing = np.asarray(g["spacing"],dtype=float)
    origin = g["origin"] + g["direction"] @ (lo*spacing)[::-1]

    step = np.ones(3, dtype=int)
    while np.prod(np.ceil(crop.shape/step)) > 2_000_000:
        step[np.argmin(step*spacing)] += 1
    if np.any(step>1):

        session._memory(int(crop.size)*8)
        reduced = recon._reduzir_media(crop, step) >= .5
        if not reduced.any():
            return None
        crop = reduced
        origin += g["direction"] @ ((step-1)*spacing*.5)[::-1]
    check_preview()
    session._memory(int(crop.size)*112+48*1024**2)
    if not crop.any():
        return None
    try:
        vertices,faces,info = recon.malha_de_rotulo(
            crop, spacing*step, origin, g["direction"], teto_triangulos=target,
            passos_mm=(1.,1.5,2.,3.,4.,6.,8.,10.),recusar_acima=True)
    except ValueError:
        return None
    check_preview()
    if not len(faces) or info.get("excedeu"):
        return None
    return vertices,faces


def scene(session,known=None,rois=None,studio=None):
    from radai_contour_edit import EditError, fail, check_preview
    if studio is not None and (not isinstance(studio,list) or not 1<=len(studio)<=1024 or not isinstance(rois,list) or len(rois)!=1
                               or any(type(i) is not int or i not in session.rois for i in studio)):
        fail('INVALID_INPUT','Pedido de reconstrução inválido.')
    if known is None:known={}
    if not isinstance(known,dict) or len(known)>1024 or any(not isinstance(k,str) or type(v) is not int or v<0 for k,v in known.items()):
        fail('INVALID_INPUT','Inventário de prévia inválido.')
    if rois is None:
        candidates = session.rois.items()
    else:
        if not isinstance(rois,list) or len(rois)>1024 or any(type(i) is not int or i not in session.rois for i in rois):
            fail('INVALID_ROI','Seleção de estruturas inválida.')
        candidates = ((i,session.rois[i]) for i in dict.fromkeys(rois))

        for old in session.mesh_cache.keys() - set(rois):
            session.mesh_cache.pop(old)
    if getattr(session,'leitura',False):

        for number in {*(session.rois if rois is None else rois),*(studio or ())}:
            check_preview()
            session.study_layer(number)
    meshes,skipped,total=[],[],0
    def add_original_lines(number, roi):
        nonlocal total

        segments=sum(len(ring) for ring in roi['rings'])
        if segments>MAX_ROI_FACES or total+segments>MAX_SCENE_FACES:
            skipped.append(dict(roi=number,reason='RESOURCE_LIMIT'))
            return
        total+=segments
        base=dict(roi=number,name=roi['name'],color=roi['color'],geometry_revision=session.revision,coordinate_system='LPS_mm')
        if known.get(str(number))==session.revision:
            base['unchanged']=True
        else:
            base.update(lines=[ring.tolist() for ring in roi['rings']],vertices=[],faces=[])
        meshes.append(base)

    for number,roi in sorted(candidates,key=lambda pair:(pair[0] not in session.dirty,pair[0])):
        check_preview()
        edge = studio and roi.get('reason') == 'FOV_EDGE' and roi.get('rings')
        if roi.get('rings') and not edge:
            add_original_lines(number,roi)
            continue
        if not roi.get('editable',True) and not edge:
            skipped.append(dict(roi=number,reason='UNSUPPORTED_CONTOUR'));continue
        was_loaded=number in session.masks
        try:
            cached=None if studio else session.mesh_cache.get(number)
            if cached is None:
                target=_studio_target(session,studio) if studio else None
                surface=_original_surface(session,number,roi,target) if studio else None
                if surface is None and edge:
                    add_original_lines(number,roi)
                    continue
                if surface is None:
                    m=session.mask(number)
                    occupied=[np.flatnonzero(np.any(m,axis=tuple(j for j in range(3) if j!=i))) for i in range(3)]
                if surface is None and not len(occupied[0]) and getattr(session,'leitura',False):
                    skipped.append(dict(roi=number,reason='EMPTY_STRUCTURE'));continue
                if surface is None and not len(occupied[0]):
                    cached=dict(vertices=[],faces=[],coordinate_system='LPS_mm',geometry_revision=session.revision)
                else:
                    if surface is None:
                        lo=np.array([v[0] for v in occupied]);hi=np.array([v[-1]+1 for v in occupied]);shape=hi-lo
                        voxels=int(np.prod(shape+2))
                        if studio:
                            surface = _studio_surface(session,m,lo,hi,target)
                    if surface is not None:
                        lps,faces=surface
                    else:

                        if voxels>MAX_CROP_VOXELS:fail('RESOURCE_LIMIT','A região excede o limite desta prévia 3D.')
                        session._memory(voxels*16)
                        crop=np.pad(m[tuple(slice(a,b) for a,b in zip(lo,hi))].astype(np.float32),1)
                        from skimage.measure import marching_cubes
                        check_preview()
                        vertices,faces,_,_=marching_cubes(crop,level=.5,allow_degenerate=False)
                        ijk=vertices+lo-1
                        lps=session.geo['origin']+(ijk[:,::-1]*np.asarray(session.geo['spacing'][::-1]))@session.geo['direction'].T
                    if len(faces)>MAX_ROI_FACES:fail('RESOURCE_LIMIT','A superfície excede o limite desta prévia 3D.')
                    session._memory(len(lps)*160+len(faces)*180)
                    cached=dict(vertices=np.round(lps,5).tolist(),faces=faces.tolist(),coordinate_system='LPS_mm',geometry_revision=session.revision)
            if total+len(cached['faces'])>MAX_SCENE_FACES:
                skipped.append(dict(roi=number,reason='RESOURCE_LIMIT'));continue
            check_preview()
            if not studio:session.mesh_cache[number]=cached
            total+=len(cached['faces'])
            if known.get(str(number))==cached['geometry_revision']:
                meshes.append(dict(roi=number,name=roi['name'],color=roi['color'],unchanged=True,
                                   coordinate_system='LPS_mm',geometry_revision=cached['geometry_revision']))
            else:meshes.append(dict(roi=number,name=roi['name'],color=roi['color'],**cached))
        except EditError as exc:
            if exc.code == 'AMBIGUOUS_HOLES' and roi.get('rings'):
                add_original_lines(number,roi)
            else:
                skipped.append(dict(roi=number,reason=exc.code))
        finally:


            if not was_loaded and number not in session.dirty:
                session.masks.pop(number,None)
    retained={m['roi'] for m in meshes}
    for number in list(session.mesh_cache):
        if number not in retained:session.mesh_cache.pop(number,None)
    return dict(session=session.id,revision=session.revision,uid=session.geo['uid'],
                frame_uid=session.geo['frame'],meshes=meshes,skipped=skipped)
