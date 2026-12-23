"""Traça a linha central da DA pelo sulco interventricular anterior e gera o PRV_DA na grade nativa da TC.

A linha não depende de contraste. Em cada corte, acha a junção anterior do septo (o miocárdio do VE encostado no VD)
e o ponto do sulco logo à frente dela, na gordura epicárdica. Liga esses pontos por caminho de custo mínimo, que é
curvo: não entra nas câmaras, no miocárdio nem nos grandes vasos, e fica dentro do pericárdio. Acima do sulco, o
trecho proximal sai da gordura entre o tronco pulmonar e o apêndice atrial esquerdo, pelo caminho mais curto dentro
do pericárdio. Abaixo do VD, segue a superfície do VE até o ápice. Onde a TC mostra o vaso (contraste,
calcificação ou partes moles na gordura do sulco), essa evidência baixa o custo. Pontos desenhados à mão, quando
informados, entram no lugar dos automáticos.

O PRV_DA é um tubo em volta da linha, com raio do vaso mais margem, dentro do pericárdio. A margem é menor no trecho
horizontal, antes de a DA entrar no sulco e descer, e maior na descida. Das câmaras e dos grandes vasos (miocárdio,
átrios, ventrículos, aorta e artéria pulmonar do MOOSE) o PRV só guarda uma borda de 1 voxel encostada no resto dele.

As câmaras são o mapa de rótulos do MOOSE clin_ct_cardiac (1 miocárdio, 2 átrio esquerdo, 3 átrio direito,
4 ventrículo esquerdo, 5 ventrículo direito, 6 aorta, 13 artéria pulmonar). A TC pode vir em qualquer orientação: o
cálculo corre em RAS e a máscara volta para a grade original. Método de referência: Braga, PRV_DA por regras
anatômicas sobre as câmaras do MOOSE, sem pesos treinados.

Uso: python da_sulco.py --tc ct.nii.gz --camaras MOOSE_cardiaco.nii.gz --pericardio pericardio_corrigido.nii.gz
       --saida <pasta> [--pontos trajeto.json] [--margem-mm 3] [--margem-horizontal-mm 2] [--sem-evidencia]
"""
import sys

sys.stdout.reconfigure(encoding="utf-8")

import argparse
import json
from datetime import datetime
from pathlib import Path

import nibabel as nib
import numpy as np
from nibabel.affines import apply_affine
from scipy import ndimage as ndi
from skimage.graph import MCP_Geometric

sys.path.insert(0, str(Path(__file__).resolve().parent))  # GUARDA: Python embarcado com ._pth ignora a pasta do script
from canonico import gravar_como_original, ler, mascara_ras, sha  # noqa: E402

REFERENCIA = "Braga, PRV_DA por regras anatômicas sobre as câmaras do MOOSE (sem pesos treinados)"
AUTOR_DO_METODO = "Dr. Henrique Braga"

MIO, AE, AD, VE, VD, AO, AP = 1, 2, 3, 4, 5, 6, 13
CAVIDADES = (AE, AD, VE, VD, AO, AP)
PROIBIDO = 1e4


def edt(mascara, sp):
    """Distância em mm até a máscara; GUARDA: sem nenhum voxel na máscara, devolve infinito em vez de erro."""
    if not mascara.any():
        return np.full(mascara.shape, np.inf, np.float32)
    return ndi.distance_transform_edt(~mascara, sampling=sp).astype(np.float32)


def evidencia_vaso(hu, sp, longe_das_camaras):
    """Ponto denso cercado de gordura no plano axial: vaso contrastado, calcificação ou partes moles do vaso sem
    contraste. GUARDA: só conta a 2,5 mm ou mais das câmaras e do miocárdio; na borda delas, o volume parcial imita
    o mesmo sinal em toda a superfície do coração."""
    gordura = ((hu > -190) & (hu < -40)).astype(np.float32)
    r = max(1, int(round(3.0 / sp[0])))
    fracao = ndi.uniform_filter(gordura, size=(2 * r + 1, 2 * r + 1, 1))
    return (hu > -30) & (fracao >= 0.45) & longe_das_camaras


def pontos_do_sulco(A, dLV, dRV, mio, vd, ev, usar_ev, sp, raio_busca_mm=12.0):
    """Um ponto por corte: o fundo do sulco à frente da junção anterior do septo."""
    pontos = {}
    for z in range(A.shape[2]):
        if not (mio[:, :, z].any() and vd[:, :, z].any()):
            continue
        juncao = mio[:, :, z] & (dRV[:, :, z] <= 3.0)
        if not juncao.any():
            continue
        xy = np.argwhere(juncao)
        jx, jy = xy[np.argmax(xy[:, 1])]  # GUARDA: em RAS, +y é anterior; a junção posterior fica de fora
        gx, gy = np.meshgrid(np.arange(A.shape[0]), np.arange(A.shape[1]), indexing="ij")
        perto = np.hypot((gx - jx) * sp[0], (gy - jy) * sp[1]) <= raio_busca_mm
        cand = A[:, :, z] & perto & (gy >= jy - 1)
        if not cand.any():
            continue
        g = dLV[:, :, z] + dRV[:, :, z]
        if usar_ev and (cand & ev[:, :, z]).any():
            cand = cand & ev[:, :, z]
        g = np.where(cand, g, np.inf)
        x, y = np.unravel_index(int(np.argmin(g)), g.shape)
        pontos[z] = (int(x), int(y), z)
    return pontos


def sem_saltos(pontos, sp, maximo_mm=12.0):
    """Fica com a sequência coerente mais longa, de cima para baixo. A junção às vezes cai do lado errado num corte
    isolado; se esse corte for o primeiro, ele sai, em vez de fazer descartar o sulco inteiro."""
    p = np.array([pontos[z] for z in sorted(pontos, reverse=True)], float)
    if not len(p):
        return []
    tamanho, anterior = np.ones(len(p), int), np.full(len(p), -1)
    for i in range(1, len(p)):
        ligam = np.linalg.norm((p[:i] - p[i]) * sp, axis=1) <= maximo_mm + sp[2] * (p[:i, 2] - p[i, 2] - 1)
        if ligam.any():
            anterior[i] = int(np.argmax(np.where(ligam, tamanho[:i], 0)))
            tamanho[i] = tamanho[anterior[i]] + 1
    bons, i = [], int(np.argmax(tamanho))
    while i >= 0:
        bons.append(tuple(int(v) for v in p[i]))
        i = anterior[i]
    return bons[::-1]


def continuar_ate_o_apice(A, dLV, mio, inicio, sp):
    """Abaixo do fim do VD, segue a superfície epicárdica do VE, corte a corte, até acabar o miocárdio."""
    seq, (x, y, z) = [], inicio
    for zz in range(z - 1, -1, -1):
        if not mio[:, :, zz].any():
            break
        cand = A[:, :, zz] & (dLV[:, :, zz] >= 1) & (dLV[:, :, zz] <= 4)
        if not cand.any():
            break
        xy = np.argwhere(cand)
        d = np.hypot((xy[:, 0] - x) * sp[0], (xy[:, 1] - y) * sp[1])
        k = int(np.argmin(d))
        if d[k] > 8:
            break
        x, y = int(xy[k, 0]), int(xy[k, 1])
        seq.append((x, y, zz))
    return seq


def origem_proximal(A, ap, apendice, topo, sp, ev=None, subida_mm=18.0, raio_mm=35.0):
    """Origem da DA acima do sulco: a gordura entre o tronco pulmonar e o apêndice atrial esquerdo, onde os dois
    ficam mais perto um do outro, até subida_mm acima do topo do sulco e a até raio_mm dele."""
    if not ap.any() or not apendice.any():
        return None
    z0, z1 = topo[2] + 1, min(A.shape[2] - 1, topo[2] + int(round(subida_mm / sp[2])))
    soma = edt(ap, sp) + edt(apendice, sp)
    janela = np.zeros(A.shape, bool)
    janela[:, :, z0:z1 + 1] = True
    gx, gy, gz = np.ogrid[:A.shape[0], :A.shape[1], :A.shape[2]]
    perto_do_topo = ((gx - topo[0]) * sp[0]) ** 2 + ((gy - topo[1]) * sp[1]) ** 2 + ((gz - topo[2]) * sp[2]) ** 2 <= raio_mm ** 2
    cand = A & janela & perto_do_topo & (edt(ap, sp) <= 12) & (edt(apendice, sp) <= 15)
    if not cand.any():
        return None
    if ev is not None and (cand & ev).any():
        cand = cand & ev
    return tuple(int(v) for v in np.unravel_index(int(np.argmin(np.where(cand, soma, np.inf))), A.shape))


def caminho(custo, pontos, sp):
    """Caminho de custo mínimo entre pontos consecutivos: a interpolação curva, que contorna as câmaras."""
    total = [tuple(pontos[0])]
    for a, b in zip(pontos[:-1], pontos[1:]):
        mcp = MCP_Geometric(custo, sampling=tuple(sp))
        mcp.find_costs([tuple(a)], [tuple(b)])
        trecho = mcp.traceback(tuple(b))
        total.extend(tuple(int(c) for c in p) for p in trecho[1:])
    return np.asarray(total, float)


def ao_permitido(p, A, ind):
    c = tuple(np.clip(np.round(p).astype(int), 0, np.array(A.shape) - 1))
    return c if A[c] else (int(ind[0][c]), int(ind[1][c]), int(ind[2][c]))


def suavizar(pts, sp, A, ind, sigma_mm=2.5, passo_mm=0.5):
    """Reamostra por comprimento de arco, suaviza e devolve ao espaço permitido o que cair fora dele."""
    mm = pts * sp
    seg = np.r_[0, np.cumsum(np.linalg.norm(np.diff(mm, axis=0), axis=1))]
    s = np.arange(0, seg[-1] + 1e-6, passo_mm)
    rs = np.stack([np.interp(s, seg, mm[:, k]) for k in range(3)], 1)
    sm = np.stack([ndi.gaussian_filter1d(rs[:, k], sigma_mm / passo_mm, mode="nearest") for k in range(3)], 1)
    vox = sm / sp
    for i, p in enumerate(vox):
        c = tuple(np.clip(np.round(p).astype(int), 0, np.array(A.shape) - 1))
        if not A[c]:
            vox[i] = ao_permitido(p, A, ind)
    arco = np.r_[0, np.cumsum(np.linalg.norm(np.diff(vox * sp, axis=0), axis=1))]
    return vox, arco


def prv(vox, s, forma, sp, raios, margens, s_desce, solido, envelope, borda=1):
    """Tubo de raio variável ao longo da linha, no pericárdio, sem o sólido cardíaco além de uma borda de `borda` voxels.

    raios: vaso nos terços proximal, médio e distal. margens: (horizontal, descida); a troca acontece em `s_desce` mm
    de arco, numa rampa de 5 mm para o tubo não ter degrau.
    """
    linha = np.zeros(forma, bool)
    arco = np.zeros(forma, np.float32)
    for p, si in zip(vox, s):
        c = tuple(np.clip(np.round(p).astype(int), 0, np.array(forma) - 1))
        linha[c] = True
        arco[c] = si
    dist, ind = ndi.distance_transform_edt(~linha, sampling=sp, return_indices=True)
    sv = arco[ind[0], ind[1], ind[2]]
    del ind
    raio = np.interp(sv / max(s[-1], 1e-6), [0, 0.33, 0.66, 1.0], [raios[0], raios[0], raios[1], raios[2]])
    margem = np.interp(sv, [s_desce - 2.5, s_desce + 2.5], margens) if s_desce > 0 else margens[1]
    tubo = (dist <= raio + margem) & envelope
    fora = tubo & ~solido
    saida = fora
    if borda > 0:
        # GUARDA: vizinhança de face (6), para a borda ter 1 voxel de espessura e não √3 na diagonal
        saida = fora | (tubo & solido & ndi.binary_dilation(fora, ndi.generate_binary_structure(3, 1), iterations=borda))
    lab, n = ndi.label(saida, np.ones((3, 3, 3)))
    if n > 1:
        saida = lab == (int(np.argmax(ndi.sum(saida, lab, range(1, n + 1)))) + 1)
    return saida | (linha & ~solido)


def main(a):
    ct0, ct = ler(a.tc)
    sp = np.asarray(ct.header.get_zooms()[:3], float)
    m_total = mascara_ras(a.camaras, ct0, "As câmaras").astype(np.int16)
    peri_total = mascara_ras(a.pericardio, ct0, "O pericárdio") > 0

    mg = np.ceil(15 / sp).astype(int)
    caixa = []
    for d in range(3):
        ix = np.flatnonzero(peri_total.any(axis=tuple(i for i in range(3) if i != d)))
        caixa.append(slice(max(int(ix[0]) - mg[d], 0), min(int(ix[-1]) + mg[d] + 1, peri_total.shape[d])))
    caixa = tuple(caixa)
    o = np.array([c.start for c in caixa])
    hu = np.asarray(ct.dataobj)[caixa].astype(np.float32)
    m, P = m_total[caixa], peri_total[caixa]
    mio, vd, ap = m == MIO, m == VD, m == AP
    apendice = (mascara_ras(a.apendice, ct0, "O apêndice")[caixa] > 0) if a.apendice else (m == AE)
    solido = np.isin(m, (MIO,) + CAVIDADES)
    A = P & ~solido
    _, ind = ndi.distance_transform_edt(~A, sampling=sp, return_indices=True)
    dLV, dRV = edt(mio, sp), edt(vd, sp)
    ev = evidencia_vaso(hu, sp, edt(solido, sp) >= 2.5) & A
    usar_ev = not a.sem_evidencia

    com_vd = vd.any(axis=(0, 1))[None, None, :].astype(np.float32)
    custo = 0.3 + (dLV / 3.0) ** 2 + com_vd * (np.maximum(dRV - 3.0, 0) / 3.0) ** 2
    custo = np.where(dRV < 2.5, custo + 25.0, custo)
    custo_livre = np.ones(A.shape, np.float32)
    if usar_ev and ev.any():
        perto_ev = 0.3 + (edt(ev, sp) / 1.5) ** 2
        custo = np.minimum(custo, perto_ev)
        custo_livre = np.minimum(custo_livre, perto_ev)
    custo = np.where(A, custo, PROIBIDO).astype(np.float64)
    custo_livre = np.where(A, custo_livre, PROIBIDO).astype(np.float64)

    trechos = {}
    sulco = pontos_do_sulco(A, dLV, dRV, mio, vd, ev, usar_ev, sp)
    if a.pontos:
        manuais = json.loads(Path(a.pontos).read_text(encoding="utf-8"))["pontos"]
        guia = [tuple(int(v) for v in p[:3]) for p in manuais]
        guia = [ao_permitido(np.array(p) - o, A, ind) for p in sorted(guia, key=lambda p: -p[2])]
        origem = "pontos desenhados à mão, levados ao espaço permitido e ligados por caminho de custo mínimo"
        proximal = []
    else:
        if not sulco:
            raise SystemExit("Sulco anterior não encontrado: confira as câmaras.")
        bons = sem_saltos(sulco, sp)
        guia = bons[:: a.cada]
        if guia[-1] != bons[-1]:
            guia.append(bons[-1])
        apice = continuar_ate_o_apice(A, dLV, mio, guia[-1], sp)
        guia += apice[2::3] if len(apice) > 2 else apice[-1:]
        trechos["sulco"] = dict(cortes=[int(bons[0][2] + o[2]), int(bons[-1][2] + o[2])], pontos=len(bons),
                               descartados_por_salto=len(sulco) - len(bons))
        trechos["apice"] = dict(cortes_a_mais=len(apice))
        orig = origem_proximal(A, ap, apendice, guia[0], sp, ev if usar_ev else None)
        proximal = []
        if orig is not None:
            proximal = caminho(custo_livre, [orig, guia[0]], sp)[:-1]
            comp = float(np.sum(np.linalg.norm(np.diff(np.vstack([proximal, guia[0]]) * sp, axis=0), axis=1)))
            reta = float(np.linalg.norm((np.array(orig) - np.array(guia[0])) * sp))
            trechos["proximal"] = dict(origem=[int(v) for v in np.array(orig) + o], comprimento_mm=round(comp, 1),
                                       reta_mm=round(reta, 1),
                                       referencia="apêndice atrial esquerdo" if a.apendice else "átrio esquerdo do MOOSE")
            # GUARDA: caminho muito mais longo que a reta contornou o VE pelo sulco atrioventricular (trajeto da
            # circunflexa); melhor começar no topo do sulco e deixar o trecho proximal para a revisão
            if comp > 50.0 or comp > 1.6 * max(reta, 1.0):
                trechos["proximal"]["descartado"] = "caminho tortuoso demais para ser a DA proximal"
                proximal = []
        origem = ("sulco: ponto à frente da junção anterior do septo, a cada %d cortes; ápice pela superfície do VE; "
                  "proximal: da gordura entre o tronco pulmonar e o apêndice atrial esquerdo até o topo do sulco, "
                  "pelo caminho mais curto no pericárdio" % a.cada)

    bruto = caminho(custo, guia, sp)
    if len(proximal):
        bruto = np.vstack([proximal, bruto])
    vox, s = suavizar(bruto, sp, A, ind)
    del ind


    s_desce = 0.0
    if sulco:
        topo = np.array(sem_saltos(sulco, sp)[0], float)
        s_desce = float(s[int(np.argmin(np.linalg.norm((vox - topo) * sp, axis=1)))])
    trechos["horizontal"] = dict(ate_mm=round(s_desce, 1), margem_mm=a.margem_horizontal_mm,
                                 descida_margem_mm=a.margem_mm, rampa_mm=5.0)
    raios = (a.raio_proximal, a.raio_medio, a.raio_distal)
    saida_local = prv(vox, s, m.shape, sp, raios, (a.margem_horizontal_mm, a.margem_mm), s_desce, solido, P,
                      a.borda_camaras_voxels)

    cheio = np.zeros(m_total.shape, np.uint8)
    cheio[caixa] = saida_local.astype(np.uint8)
    destino = a.saida / a.arquivo
    gravar_como_original(cheio, ct0, destino)
    zs_prv = np.flatnonzero(cheio.any(axis=(0, 1)))
    lacunas = [int(z) for z in range(zs_prv[0], zs_prv[-1] + 1) if not cheio[:, :, z].any()]
    ncomp = int(ndi.label(cheio, np.ones((3, 3, 3)))[1])
    em_ev = float(np.mean([ev[tuple(np.clip(np.round(p).astype(int), 0, np.array(m.shape) - 1))] for p in vox]))
    (a.saida / "linha_central.json").write_text(json.dumps(dict(
        grade="linha: índices de voxel da TC virada para RAS canônico; linha_mm: coordenadas do mundo (RAS, mm)",
        passo_mm_aprox=0.5, comprimento_mm=round(float(s[-1]), 1), trechos=trechos,
        pontos_de_passagem=[[int(v) for v in np.array(p) + o] for p in guia], linha=(vox + o).round(2).tolist(),
        linha_mm=apply_affine(ct.affine, vox + o).round(2).tolist()),
        ensure_ascii=False), encoding="utf-8")
    ficha = dict(
        estrutura="PRV_DA", status="rascunho", ponto_de_partida="vazio", gerado_em=datetime.now().isoformat(timespec="seconds"),
        autoria=dict(desenho=a.autoria, revisao_medica="pendente", **({"coautoria": a.coautoria} if a.coautoria else {})),
        referencia=REFERENCIA, autor_do_metodo=AUTOR_DO_METODO,
        metodo=dict(
            linha=origem, evidencia_de_imagem=usar_ev, trechos=trechos,
            custo="0,3 + (d_mio_VE/3)² + (max(d_VD - 3, 0)/3)² nos cortes com VD; +25 a menos de 2,5 mm do VD; "
                  "perto de ponto denso na gordura, no máximo 0,3 + (d_ponto/1,5)²; proibido fora do pericárdio, no miocárdio e nas cavidades",
            envelope=f"pericárdio corrigido ({a.pericardio.name})",
            prv=f"raio do vaso {a.raio_proximal}/{a.raio_medio}/{a.raio_distal} mm (terços proximal, médio, distal) "
                f"+ margem {a.margem_horizontal_mm} mm no trecho horizontal (até {s_desce:.0f} mm de arco) e "
                f"{a.margem_mm} mm na descida; das câmaras, aorta e artéria pulmonar só uma borda de "
                f"{a.borda_camaras_voxels} voxel; dentro do pericárdio",
            script=Path(__file__).name, sha256_script=sha(__file__)),
        comprimento_mm=round(float(s[-1]), 1), fracao_da_linha_sobre_evidencia=round(em_ev, 3),
        voxels=int(cheio.sum()), volume_ml=round(float(cheio.sum() * np.prod(sp) / 1000), 2),
        cortes=[int(zs_prv[0]), int(zs_prv[-1])], lacunas_axiais=lacunas, componentes=ncomp,
        tc=a.tc.name, sha256_tc=sha(a.tc), camaras=a.camaras.name, sha256_camaras=sha(a.camaras),
        pericardio=a.pericardio.name, sha256_pericardio=sha(a.pericardio), arquivo=destino.name, sha256=sha(destino),
        aviso="Rascunho de IA sujeito a revisão médica. Não usar em decisão clínica.")
    (a.saida / "ficha_prv.json").write_text(json.dumps(ficha, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: ficha[k] for k in ("comprimento_mm", "volume_ml", "cortes", "lacunas_axiais", "componentes",
                                            "fracao_da_linha_sobre_evidencia")} | {"trechos": trechos}, ensure_ascii=False))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--tc", type=Path, required=True)
    ap.add_argument("--camaras", type=Path, required=True)
    ap.add_argument("--pericardio", type=Path, required=True)
    ap.add_argument("--saida", type=Path, required=True)
    ap.add_argument("--pontos", type=Path, help="JSON com 'pontos' [[x,y,z],...] desenhados à mão, em índices da TC em RAS")
    ap.add_argument("--margem-mm", type=float, default=3.0, help="margem na descida, no sulco interventricular")
    ap.add_argument("--margem-horizontal-mm", type=float, default=2.0, help="margem no trecho horizontal, antes de descer")
    ap.add_argument("--borda-camaras-voxels", type=int, default=1, help="quanto do sólido cardíaco o PRV pode guardar")
    ap.add_argument("--raio-proximal", type=float, default=2.0)
    ap.add_argument("--raio-medio", type=float, default=1.5)
    ap.add_argument("--raio-distal", type=float, default=1.0)
    ap.add_argument("--apendice", type=Path, help="máscara do apêndice atrial esquerdo (TotalSegmentator); sem ela, o átrio esquerdo do MOOSE")
    ap.add_argument("--cada", type=int, default=3, help="um ponto do sulco a cada N cortes")
    ap.add_argument("--arquivo", default="PRV_DA_rascunho.nii.gz", help="nome da máscara gravada na pasta de saída")
    ap.add_argument("--autoria", default="da_sulco.py, traçado automático", help="quem desenhou o rascunho")
    ap.add_argument("--coautoria", help="coautores do rascunho, se houver")
    ap.add_argument("--sem-evidencia", action="store_true", help="só anatomia, como numa TC em que o vaso não aparece")
    main(ap.parse_args())
