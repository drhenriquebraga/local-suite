"""Complemento caudal das vesículas com o localizador JHU já obtido no reto."""
import numpy as np
from scipy import ndimage
from nibabel import orientations as ori


def eixos_ras(cabecalhos, spacing):
    """Colunas da matriz: um passo Z,Y,X da máscara em mm no paciente RAS."""
    row, col = np.asarray(cabecalhos[0].ImageOrientationPatient, float).reshape(2, 3)
    normal = np.cross(row, col)
    if len(cabecalhos) > 1:
        origem = np.asarray(cabecalhos[0].ImagePositionPatient, float)
        fim = np.asarray(cabecalhos[-1].ImagePositionPatient, float)
        if np.dot(fim - origem, normal) < 0:
            normal = -normal
    lps = np.column_stack((normal, col, row)) * np.asarray(spacing)
    return np.array([[-1.], [-1.], [1.]]) * lps


def complementar(prostata, vesiculas, doadora, eixos):
    """Usa o raster final da próstata e das vesículas. Nunca escreve nos operandos."""
    from engine import MascaraCompacta
    spacing = np.linalg.norm(eixos, axis=0)
    lim = [m.caixa for m in (prostata, vesiculas)]
    margem = np.ceil(10 / spacing).astype(int)
    caixa = tuple(slice(max(0, min(c[i].start for c in lim) - margem[i]),
                        min(n, max(c[i].stop for c in lim) + margem[i]))
                  for i, n in enumerate(prostata.shape))
    affine = np.eye(4)
    affine[:3, :3] = eixos
    para_ras = ori.io_orientation(affine)
    local = [m.recorte(caixa) for m in (prostata, vesiculas, doadora)]
    p, v, j = [ori.apply_orientation(a, para_ras) for a in local]

    mm = eixos @ ori.inv_ornt_aff(para_ras, local[0].shape)[:3, :3]
    esp = np.linalg.norm(mm, axis=0)
    base = v & ~p
    sobrepostos = int(np.count_nonzero(v & p))
    adicao = np.zeros_like(base)
    candidatos = j & ~p & ~v
    if base.any() and candidatos.any():
        dp, ip = ndimage.distance_transform_edt(~p, sampling=esp, return_indices=True)
        dv, iv = ndimage.distance_transform_edt(~base, sampling=esp, return_indices=True)
        idx = np.where(candidatos & (dp <= 6) & (dv <= 6) & (dp + dv <= 9))
        if idx[0].size:
            pontos = np.array(idx)
            viz_p = ip[(slice(None),) + idx]
            viz_v = iv[(slice(None),) + idx]
            vet_p = mm @ (viz_p - pontos)
            vet_v = mm @ (viz_v - pontos)
            aceitos = (vet_p * vet_v).sum(axis=0) <= -0.35 * dp[idx] * dv[idx]
            pos = mm @ pontos
            sv = mm @ np.array(np.where(base))
            centro = (mm[0] @ np.mean(np.where(p), axis=1))
            lado_v = sv[0] > centro
            teto = [np.quantile(sv[2, lado_v == lado], .35) if np.any(lado_v == lado)
                    else -np.inf for lado in (False, True)]
            aceitos &= pos[2] <= np.asarray(teto)[(pos[0] > centro).astype(int)]
            aceitos &= (vet_v[2] >= -1.e-6) & (vet_p[2] <= esp[2] + 1.e-6)
            adicao[tuple(pontos[:, aceitos])] = True
            adicao &= ndimage.binary_propagation(base, mask=base | adicao)
    novos = int(adicao.sum())
    if not (novos or sobrepostos):
        return vesiculas, novos, sobrepostos
    volta = ori.ornt_transform(ori.axcodes2ornt(('R','A','S')), para_ras)
    final = ori.apply_orientation(base | adicao, volta)
    return MascaraCompacta(prostata.shape, caixa, np.ascontiguousarray(final)), novos, sobrepostos
