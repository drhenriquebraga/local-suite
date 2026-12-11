"""Bounded geometric adjustments for a complete central applicator field.

The target's lateral extent is never reduced. Every candidate goes through the
same channel, wall, curvature, mesh and STL round-trip checks as a manual part.
"""
import math

import radai_bolus as B
import radai_bolus_aplicador as A


def _conferir_resultado(result):
    if (not result['exportavel'] or result['pecas'] != 1
            or not result['cobertura']['completa']
            or result['parede_min_mm'] < A.PAREDE_MIN_MM
            or any(c['diametro_medido_mm'] is None for c in result['canais'])):
        raise A.Bloqueio(u"A peça central não passou por todas as conferências "
                        u"de malha, canais e paredes.",
                        {'motivo': 'campo_central_invalido'})


def _expandir_externo(serie, caixa, direcao, extra):
    cx = dict(caixa)
    axis, sign = B._NORMAL[direcao]
    key = 'xyz'[axis] + ('1' if sign > 0 else '0')
    cx[key] = min(float(serie.extensao[axis]), max(0., cx[key] + sign * extra))
    return B.normalizar_caixa(serie, cx)


def gerar(serie, caixa, parametros=None):
    requested = A.padroes()
    requested.update({k: v for k, v in (parametros or {}).items()
                      if k in requested and v is not None and v != ''})
    requested['cobertura_central'] = True
    p = A.conferir_parametros(requested)
    original_box = B.normalizar_caixa(serie, caixa)
    try:
        result = A.gerar(serie, original_box, requested)
        _conferir_resultado(result)
    except B.Recusa as first:
        # Identify the original surface orientation once. Expanding the outer
        # face must not accidentally select a different side of the patient.
        context = A._campos(serie, original_box, p)
        direction = context['direcao']
        del context
        first_error = first
    else:
        result['ajustes_automaticos'] = []
        return result

    seen = set()
    attempts = 1
    candidates = []
    for delta in (0., 2., 5., 10.):
        distance = min(A.FAIXAS['distancia_mm'][1], p['distancia_mm'] + delta)
        thickness = min(A.FAIXAS['corpo_mm'][1], max(
            p['corpo_mm'] + 4. + delta, distance + p['raio_funil_mm'] + A.PAREDE_MIN_MM + 2.))
        q = dict(requested, direcao=direction, distancia_mm=distance, corpo_mm=thickness)
        cx = _expandir_externo(serie, original_box, direction,
                              max(0., thickness - p['corpo_mm']) + 2.)
        candidates.append((cx, q))
    if getattr(first_error, 'detalhe', {}).get('motivo') in ('canal_estreito', 'canal_obstruido'):
        cx, q = candidates[0]
        q = dict(q, canal_mm=min(A.FAIXAS['canal_mm'][1], p['canal_mm'] + .4))
        candidates.insert(0, (cx, q))
    for cx, q in candidates:
        signature = (tuple(sorted(cx.items())), tuple(sorted(q.items())))
        if signature in seen:
            continue
        seen.add(signature)
        attempts += 1
        try:
            result = A.gerar(serie, cx, q)
            _conferir_resultado(result)
        except B.Recusa:
            continue
        # Automatic work must never turn a partial/non-exportable result into
        # an apparently successful adaptation.
        changes = []
        for key in ('corpo_mm', 'distancia_mm', 'canal_mm'):
            if abs(float(requested[key]) - float(q[key])) > 1e-9:
                changes.append({'campo': key, 'antes_mm': float(requested[key]),
                                'depois_mm': float(q[key])})
        result['ajustes_automaticos'] = changes
        result['caixa_original'] = original_box
        result['tentativas_ajuste'] = attempts
        return result
    if isinstance(first_error, A.Bloqueio):
        first_error.detalhe['tentativas_ajuste'] = attempts
        first_error.detalhe['alvo_preservado'] = True
    raise first_error
