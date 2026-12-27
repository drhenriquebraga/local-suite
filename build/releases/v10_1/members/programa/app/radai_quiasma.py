"""Via óptica e hipófise pela base do crânio, para a TC sem contraste.

O quiasma quase não aparece na TC. O que aparece é o osso em volta (clinoides, tubérculo e dorso da sela) e a cisterna
mais escura que o cerca. Este módulo parte dos nervos ópticos que as redes já entregam, acha o plano mediano pela simetria
da base do crânio, encaixa no osso do exame um modelo médio da região da sela e afina a altura e o lado pela cisterna.
Do quiasma saem os tratos e a haste, e cada nervo é completado até ele. Nenhuma rede aqui. Saída: rascunho para revisão médica.

Convenção: volumes [z, y, x], z para a cabeça, y para trás, x para a esquerda do paciente. Distâncias em mm.
"""
import base64
import json
from pathlib import Path
import zlib

import numpy as np
from scipy import ndimage as ndi
from scipy.optimize import minimize

import radai_via_optica as via

CHAVE = "quiasma_hipofise"
DESTINOS = ("optic_chiasm", "optic_tract_left", "optic_tract_right", "pituitary", "pituitary_stalk")
SO_DAQUI = frozenset(DESTINOS) - {"optic_chiasm"}
NERVOS = ("optic_nerve_left", "optic_nerve_right")
MODELO = Path(__file__).resolve().parent / "data" / "sela-modelo.json"
PONTA_MM = 3.0
TRECHO_MM = 8.0
AVANCO_POR_MM = 0.601
PESO_DA_ABERTURA = 0.5
NERVO_MIN_MM3 = 60.0
SEPARACAO_MIN_MM = 18.0
PERTO_DO_MEIO_MM = 5.0
LARGURA_MM = (12.0, 24.0)
RECUO_MM, SUBIDA_MM = 8.9, 1.1
OSSO_HU = 250.0
VOLUME_ML = 0.58
CONCORDANCIA_MIN = 0.55
FIM_DA_BUSCA = 0.7
SIMETRIA_MIN = 0.60
RETA_DO_TRONCO = -32.5
GIRO_LIVRE = 10.0
TRONCO_MIN_ML = 14.0


class SemPartida(ValueError):
    """Faltam os dois nervos ópticos, ou eles não formam um par plausível."""


def modelo(caminho=None):
    """Média do osso e da parte mole em volta da sela, sem imagem de pessoa.

    GUARDA: o modelo viaja em JSON porque o empacotador recusa todo formato de imagem ou máscara.
    """
    with open(caminho or MODELO, encoding="utf-8") as f:
        matrizes = json.load(f)["matrizes"]
    return {k: np.frombuffer(zlib.decompress(base64.b64decode(m["dados"])), "<f4").reshape(m["forma"]).astype(np.float32)
            for k, m in matrizes.items()}


def _grade(m, nome):
    return [m["%s_%s" % (nome, e)] for e in "zyx"]


def _pontos(eixos):
    return np.stack([a.ravel() for a in np.meshgrid(*eixos, indexing="ij")], 1)


def _tirar(vol, sp, p, ordem=1):
    return ndi.map_coordinates(vol, (p / sp).T, order=ordem, mode="nearest")


def _pedacos(mascara, sp):
    """Pontos, em mm, de cada pedaço com tamanho de nervo. Voxel solto da rede fica de fora."""
    onde = ndi.find_objects(mascara.view(np.uint8))
    if not onde:
        return []
    lab, n = ndi.label(mascara[onde[0]], np.ones((3, 3, 3)))
    vol = np.bincount(lab.ravel(), minlength=n + 1) * sp.prod()
    inicio = np.array([s.start for s in onde[0]])
    return [(np.argwhere(lab == i) + inicio) * sp for i in range(1, n + 1) if vol[i] >= NERVO_MIN_MM3]


def lados(mascaras, sp):
    """Junta os nervos recebidos e separa em esquerdo e direito pela posição.

    GUARDA: rede treinada com espelhamento troca o nome dos lados em parte dos exames; a posição não erra.
    """
    mascaras = [np.asarray(a) > 0 for a in mascaras]
    u = np.logical_or.reduce(mascaras)
    if not u.any():
        raise SemPartida("sem nervo óptico")
    partes, folga = _pedacos(u, sp), 0.0
    if len(partes) < 2:

        partes, folga = [p for a in mascaras for p in _pedacos(a, sp)], SEPARACAO_MIN_MM
    x = np.array([p[:, 2].mean() for p in partes])
    if len(partes) < 2 or x.max() - x.min() < folga:
        raise SemPartida("só um nervo óptico")
    meio = (x.min() + x.max()) / 2
    if folga:
        partes = [p[np.abs(p[:, 2] - meio) > PERTO_DO_MEIO_MM] for p in partes]
    return (np.concatenate([p for p, c in zip(partes, x) if c > meio]),
            np.concatenate([p for p, c in zip(partes, x) if c <= meio]))


def _eixos(ux):
    ux = np.array([0.0, ux[1], ux[2]])
    ux /= np.linalg.norm(ux)
    return np.stack([np.array([1.0, 0, 0]), np.array([0, ux[2], -ux[1]]), ux])


def _pontas(esq, dir_, uy):
    return tuple(p[p @ uy >= (p @ uy).max() - PONTA_MM].mean(0) for p in (esq, dir_))


def referencial(esq, dir_):
    """Origem, eixos (linhas z, y, x) e pontas de trás dos dois nervos.

    A profundidade usa a distância entre os nervos, que cai de modo regular da órbita ao quiasma. Por isso vale também
    quando um deles, ou os dois, param antes do canal óptico.
    """
    ux = esq.mean(0) - dir_.mean(0)
    for _ in range(3):
        B = _eixos(ux)
        fim = min((esq @ B[1]).max(), (dir_ @ B[1]).max())
        trecho = [p[(p @ B[1] > fim - TRECHO_MM) & (p @ B[1] <= fim + 0.1)] for p in (esq, dir_)]
        if min(len(p) for p in trecho) < 8:
            raise SemPartida("nervos sem trecho em comum")
        ux = trecho[0].mean(0) - trecho[1].mean(0)
    meio = (trecho[0].mean(0) + trecho[1].mean(0)) / 2
    e, d = _pontas(esq, dir_, B[1])
    ponta = e if e @ B[1] >= d @ B[1] else d
    abertura = 2 * abs(float((ponta - meio) @ B[2]))
    if not 8 <= abertura <= 46:
        raise SemPartida("pontas dos nervos fora do padrão")
    c = meio + (float((ponta - meio) @ B[1]) + AVANCO_POR_MM * abertura) * B[1]
    c[0] = ponta[0] + SUBIDA_MM
    e, d = _pontas(esq, dir_, np.array([0, 1.0, 0]))
    entre = float(np.linalg.norm((e - d)[1:]))
    if not LARGURA_MM[0] <= entre <= LARGURA_MM[1] or abs(e[0] - d[0]) > 9 or abs(e[1] - d[1]) > 9:
        return c, B, (e, d)
    B = _eixos(e - d)
    p = (e + d) / 2 + RECUO_MM * B[1] + np.array([SUBIDA_MM, 0, 0])
    return p + PESO_DA_ABERTURA * float((c - p) @ B[1]) * B[1], B, (e, d)


def flexao(esq, dir_, tronco, sp):
    """Graus que a cabeça está girada para cima ou para baixo em relação ao modelo, pela reta das pontas dos nervos ao tronco.

    GUARDA: o encaixe no osso só procura 15 graus para cada lado. Além disso ele erra 3 mm e ainda se aprova. Tronco cortado
    pela borda do exame, ou incompleto, muda a reta: sem 14 mL ele não vale.
    """
    if tronco is None or len(tronco) * sp.prod() < TRONCO_MIN_ML * 1000:
        return None
    fim = min(esq[:, 1].max(), dir_[:, 1].max())
    pontas = [p[p[:, 1] >= fim - 2 * PONTA_MM].mean(0) for p in (esq, dir_)]
    z, y, _ = tronco.mean(0) - (pontas[0] + pontas[1]) / 2
    return float(np.degrees(np.arctan2(z, y))) - RETA_DO_TRONCO


def _girar(rola, guina):
    b, c = np.radians((rola, guina))
    return (np.array([[np.cos(b), 0, np.sin(b)], [0, 1, 0], [-np.sin(b), 0, np.cos(b)]])
            @ np.array([[1, 0, 0], [0, np.cos(c), np.sin(c)], [0, -np.sin(c), np.cos(c)]]))


def plano_mediano(hu, sp, c, B):
    """Origem e eixos corrigidos pela simetria da base do crânio, e a nota do espelho.

    GUARDA: as redes param em profundidades diferentes nos dois nervos. A reta entre as pontas sai girada e leva o centro
    para o lado; o osso não depende disso.
    """
    p = _pontos([np.arange(-15, 22.1, 3.0), np.arange(-36, 36.1, 3.0), np.arange(3, 42.1, 3.0)])
    vol = ndi.gaussian_filter(np.clip(hu, -150, 700).astype(np.float32), 1.0 / sp)

    def custo(q):
        R = _girar(q[1], q[2]) @ B
        o = c + q[0] * B[2]
        a, b = (ndi.map_coordinates(vol, ((o + (p * [1, 1, s]) @ R) / sp).T, order=1, mode="constant", cval=np.nan) for s in (1, -1))
        k = np.isfinite(a) & np.isfinite(b)
        if k.sum() < 0.2 * len(p):
            return 1.0
        a, b = a[k] - a[k].mean(), b[k] - b[k].mean()
        espelho = float((a * b).sum() / np.sqrt((a * a).sum() * (b * b).sum() + 1e-6))
        return 1e-4 * ((q[0] / 3) ** 2 + (q[1] / 8) ** 2 + (q[2] / 12) ** 2) - espelho

    partidas = sorted((custo((x, 0, g)), x, 0.0, g) for x in np.arange(-6, 6.1, 2) for g in np.arange(-24, 24.1, 6))[:2]
    r = min((minimize(custo, q, method="Nelder-Mead", options=dict(initial_simplex=np.array(q) + np.vstack([np.zeros(3), np.diag([1.5, 4, 4])]),
                                                                  maxiter=90, xatol=0.05, fatol=1e-5)) for _, *q in partidas), key=lambda r: r.fun)
    if -r.fun < SIMETRIA_MIN:
        return c, B, -float(r.fun)
    return c + r.x[0] * B[2], _girar(r.x[1], r.x[2]) @ B, -float(r.fun)


def _inclinar(g):
    a = np.radians(g)
    return np.array([[np.cos(a), np.sin(a), 0], [-np.sin(a), np.cos(a), 0], [0, 0, 1]])


def _media_ponderada(nota, grade, dureza):
    p = np.exp(dureza * (nota - nota.max()))
    return (grade * (p / p.sum())[..., None]).reshape(-1, grade.shape[-1]).sum(0)


def _correlacao(x, m, w):
    x = x - (x * w).sum()
    return float((x * m * w).sum() / np.sqrt((x * x * w).sum() + 1e-6))


def _padrao(m, w):
    m = m - (m * w).sum()
    return m / np.sqrt((m * m * w).sum())


def pelo_osso(hu, sp, c, B, m):
    """Altura, avanço e inclinação do modelo ósseo em relação ao referencial dos nervos, já no plano mediano."""
    eixos = _grade(m, "osso")
    pts = _pontos(eixos)
    w = np.exp(-(pts[:, 0] ** 2 / 162.0 + pts[:, 1] ** 2 / 338.0 + pts[:, 2] ** 2 / 392.0))
    k = w > m["osso_corte"]
    pts, w = pts[k], w[k] / w[k].sum()
    alvo = _padrao(m["osso"].ravel()[k], w)
    vol = ndi.gaussian_filter(np.clip(hu, -150, 450).astype(np.float32), 0.4 / sp)
    dz, dy, inc = m["passos_z"], m["passos_y"], m["passos_i"]
    grade = np.stack(np.meshgrid(dz, dy, inc, indexing="ij"), -1)
    nota = np.zeros(grade.shape[:3], np.float32)
    for i, g in enumerate(inc):
        giro = pts @ _inclinar(g).T
        for a, z in enumerate(dz):
            for b, y in enumerate(dy):
                nota[a, b, i] = _correlacao(_tirar(vol, sp, c + (giro + [z, y, 0]) @ B), alvo, w)
    previa = (((grade - m["osso_media"]) / m["osso_dp"]) ** 2).sum(-1)
    final = nota - float(m["osso_peso"]) * previa
    return _media_ponderada(final, grade, 60.0), float(nota.ravel()[int(final.argmax())])


def pela_cisterna(hu, sp, c, B, centro, m):
    """Afina altura e lado pelo tecido mole; a profundidade fica com os nervos."""
    eixos = _grade(m, "mole")
    pts = _pontos(eixos)
    w = np.exp(-(pts[:, 0] ** 2 / 32.0 + pts[:, 1] ** 2 / 72.0 + pts[:, 2] ** 2 / 98.0))
    w /= w.sum()
    alvo = _padrao(m["mole"].ravel(), w)
    vol = ndi.gaussian_filter(np.clip(hu, -20, 60).astype(np.float32), 1.0 / sp)
    grade = np.stack(np.meshgrid(np.arange(-3, 3.1, 1.0), np.arange(-3, 3.1, 1.0), indexing="ij"), -1)
    nota = np.zeros(grade.shape[:2], np.float32)
    for a in np.ndindex(nota.shape):
        z, x = grade[a]
        nota[a] = _correlacao(_tirar(vol, sp, c + (centro + [z, 0, x] + pts) @ B), alvo, w)
    nota -= (np.array([0.02, 0.005]) * (grade / [0.95, 1.08]) ** 2).sum(-1)
    z, x = _media_ponderada(nota, grade, 40.0)
    return centro + np.array([z, 0, x])


def _levar(forma, sp, origem, eixos, B, mapa, giro=None):
    """Leva um mapa do modelo para a grade do exame."""
    raio = max(abs(float(e[0])) for e in eixos) * 1.8 + 6
    cx = tuple(slice(max(0, int((origem[i] - raio) / sp[i])), min(forma[i], int((origem[i] + raio) / sp[i]) + 1)) for i in range(3))
    q = (np.stack(np.meshgrid(*[np.arange(s.start, s.stop) for s in cx], indexing="ij"), -1) * sp - origem) @ B.T
    if giro is not None:
        q = q @ giro
    coord = np.stack([(q[..., i] - eixos[i][0]) / (eixos[i][1] - eixos[i][0]) for i in range(3)])
    out = np.zeros(forma, np.float32)
    out[cx] = ndi.map_coordinates(mapa, coord.reshape(3, -1), order=1, mode="constant").reshape(q.shape[:3])
    return out


def _maior(m):
    lab, n = ndi.label(m, np.ones((3, 3, 3)))
    if n < 2:
        return m
    t = np.bincount(lab.ravel())
    t[0] = 0
    return lab == int(t.argmax())


def fossa(hu, sp, c, B, achado, m):
    """Hipófise: o que há dentro da sela, entre tubérculo, dorso, assoalho e o plano do diafragma."""
    giro = _inclinar(achado[2])
    origem = c + np.array([achado[0], achado[1], 0.0]) @ B
    eixos = _grade(m, "osso")
    dentro = _levar(hu.shape, sp, origem, eixos, B, m["fossa"], giro)
    nucleo, margem = dentro >= 0.5, dentro >= 0.3
    mole = ndi.gaussian_filter(np.clip(hu, -200, 600).astype(np.float32), 0.4 / sp)
    livre = (mole < 150) & (mole > -60)
    a = margem & livre
    a = ndi.binary_opening(a, np.ones((1, 2, 2))) | (nucleo & livre)
    lab, n = ndi.label(a)
    if not n or not (nucleo & a).any():
        return np.zeros(hu.shape, bool)
    t = np.bincount(lab[nucleo & a], minlength=n + 1)
    t[0] = 0
    return ndi.binary_fill_holes(lab == int(t.argmax()))


def montar(hu, sp, nervos, m=None, volume_ml=VOLUME_ML, tronco=None):
    """Devolve quiasma, tratos, hipófise, haste e a ficha do encaixe.

    `nervos` é a lista de máscaras das redes; `tronco`, os pontos do tronco encefálico em mm, que dão a flexão da cabeça.
    """
    m = m or modelo()
    sp = np.asarray(sp, float)
    esq, dir_ = lados(nervos, sp)
    giro = flexao(esq, dir_, tronco, sp)
    G = _inclinar(-giro if giro is not None and abs(giro) > GIRO_LIVRE else 0.0)
    c, B, _ = referencial(esq @ G.T, dir_ @ G.T)
    c, B, simetria = plano_mediano(hu, sp, c @ G, B @ G)
    achado, nota = pelo_osso(hu, sp, c, B, m)
    centro = np.array([float(m["reta_z"][0] + m["reta_z"][1] * achado[0]), float(m["reta_y"][0] + m["reta_y"][1] * achado[1]), 0.0])
    centro = pela_cisterna(hu, sp, c, B, centro, m)
    mapa = _levar(hu.shape, sp, c + centro @ B, _grade(m, "forma"), B, m["forma"])
    n = max(1, int(round(volume_ml * 1000 / sp.prod())))
    corte = max(0.10, float(np.partition(mapa.ravel(), -n)[-n]))
    quiasma = _maior((mapa >= corte) & (hu < OSSO_HU))
    hipofise = fossa(hu, sp, c, B, achado, m) & ~quiasma
    esquerdo, direito = via.tratos(quiasma, sp, B, _mascara(tronco, sp, hu.shape))
    # GUARDA: inclinação encostada no fim da busca quer dizer que a certa ficou de fora, e a nota do osso não acusa.
    no_fim = not m["passos_i"][0] + FIM_DA_BUSCA < achado[2] < m["passos_i"][-1] - FIM_DA_BUSCA
    return dict(quiasma=quiasma, trato_esquerdo=esquerdo, trato_direito=direito, hipofise=hipofise,
                haste=via.haste(quiasma, hipofise, sp, B), concordancia=nota, simetria=simetria,
                confiavel=nota >= CONCORDANCIA_MIN and not no_fim, plano=(c, B), centro_mm=c + centro @ B, encaixe=achado, giro=giro)


def _mascara(pontos, sp, forma):
    m = np.zeros(forma, bool)
    if pontos is not None:
        k = np.round(pontos / sp).astype(int)
        m[tuple(k[((k >= 0) & (k < forma)).all(1)].T)] = True
    return m


def _sinais(ref):
    """Sentido de cada eixo da série para cabeça, dorso e esquerda do paciente."""
    d = np.diag(np.asarray(ref.GetDirection(), float).reshape(3, 3))[::-1]
    if np.abs(d).min() < 0.9:
        raise SemPartida("aquisição inclinada em relação ao paciente")
    return tuple(slice(None, None, 1 if v > 0 else -1) for v in d)


def na_serie(ref, nervos, fontes=None, m=None, tronco=None, reserva=None, partida=None):
    """Via óptica e hipófise na grade da série.

    `nervos` são as máscaras de partida, da rede `partida`, e voltam inteiras em `nervos`, com o lado dado pela posição.
    `tronco` é a máscara do tronco encefálico. `fontes` traz {outra rede: {nervo: máscara}}: cada nervo recebe em `elos` o que
    falta para chegar ao quiasma e em `sobras` o que está fora do trajeto. Quando o osso não confirma a posição, `orgaos` vem
    vazio, com `motivo`, e os elos vão até `reserva`, o quiasma da rede. Levanta SemPartida quando nem os nervos sustentam o
    resultado.
    """
    import SimpleITK as sitk
    from engine import MascaraCompacta

    hu, sp, vira = sitk.GetArrayViewFromImage(ref), np.asarray(ref.GetSpacing(), float)[::-1], _sinais(ref)
    nervos = [np.asarray(n)[vira] > 0 for n in nervos if n is not None]
    if not nervos:
        raise SemPartida("sem nervo óptico")
    pontos = np.concatenate([np.argwhere(n) for n in nervos])
    if not len(pontos):
        raise SemPartida("sem nervo óptico")
    # GUARDA: o recorte segue os pedaços com tamanho de nervo. Um voxel solto da rede lá atrás levava o recorte com ele.
    p = np.concatenate([q for n in nervos for q in _pedacos(n, sp)] or [pontos * sp])
    fim = p[:, 1].max()
    alvo = np.array([p[p[:, 1] > fim - TRECHO_MM, 0].mean(), fim, (p[:, 2].min() + p[:, 2].max()) / 2])
    cx = tuple(slice(max(0, int((alvo[i] - a) / sp[i])), min(hu.shape[i], int((alvo[i] + b) / sp[i]) + 1))
               for i, (a, b) in enumerate(((50, 50), (65, 70), (55, 55))))
    recorte = np.array(hu[vira][cx])
    if tronco is not None:
        tronco = np.argwhere(np.asarray(tronco)[vira]) * sp - np.array([s.start for s in cx]) * sp
    r = montar(recorte, sp, [n[cx] for n in nervos], m, tronco=tronco)
    motivo = "" if r["confiavel"] else "o osso da sela não confirmou a posição (%.2f)" % r["concordancia"]
    quiasma = r["quiasma"]
    if motivo:
        if reserva is None or not np.asarray(reserva).any():
            raise SemPartida(motivo)
        quiasma = np.asarray(reserva)[vira][cx] > 0

    def devolver(parte, onde=cx):
        cheia = np.zeros(hu.shape, bool)
        cheia[vira][onde] = parte
        return MascaraCompacta.de(cheia)

    c, B = r["plano"]
    inicio = np.array([s.start for s in cx])
    separados, lo, hi = {}, pontos.min(0), pontos.max(0) + 1
    a_esquerda = (((pontos - inicio) * sp - c) @ B[2]) > 0
    for chave, quais in zip(NERVOS, (a_esquerda, ~a_esquerda)):
        parte = np.zeros(hi - lo, bool)
        parte[tuple((pontos[quais] - lo).T)] = True
        separados[chave] = devolver(parte, tuple(map(slice, lo, hi)))
    u = np.logical_or.reduce([n[cx] for n in nervos])
    esquerda = ((np.stack(np.meshgrid(*[np.arange(k) for k in recorte.shape], indexing="ij"), -1) * sp - c) @ B[2]) > 0
    meio = np.argwhere(quiasma).mean(0) * sp
    elos, sobras = {}, {}
    # GUARDA: a rede de partida entra com o lado já decidido pela posição. Com o nome dela, o trecho iria para o outro nervo.
    for rede, mapa in {**(fontes or {}), **({partida: separados} if partida else {})}.items():
        for chave in NERVOS:
            nervo = np.asarray(mapa[chave])[vira][cx] > 0 if chave in (mapa or {}) else None
            if nervo is None or not nervo.any():
                continue

            k = np.argwhere(nervo)
            passou = np.zeros_like(nervo)
            passou[tuple(k[((k * sp - meio) @ B[1]) > 0].T)] = True
            if (nervo & ~passou).any():
                nervo &= ~passou
            else:
                passou[:] = False
            do_lado = bool(esquerda[nervo].mean() > 0.5)
            feito = via.completar(nervo, u & ~passou & (esquerda == do_lado), quiasma, recorte, sp, B, do_lado)
            if feito:
                elos.setdefault(rede, {})[chave] = devolver(feito[0])
                fora = (feito[1] | passou) & ~feito[0]
                if fora.any():
                    sobras.setdefault(rede, {})[chave] = devolver(fora)
    ml = sp.prod() / 1000
    partes = {} if motivo else dict(zip(DESTINOS, (quiasma, r["trato_esquerdo"], r["trato_direito"], r["hipofise"], r["haste"])))
    return dict(orgaos={k: devolver(v) for k, v in partes.items() if v.any()}, motivo=motivo, elos=elos, sobras=sobras,
                nervos=separados,
                ficha=dict(concordancia=r["concordancia"], simetria=r["simetria"], giro=r["giro"],
                           quiasma_ml=float(r["quiasma"].sum() * ml), hipofise_ml=float(r["hipofise"].sum() * ml)))


_DESCRICOES = {
    "optic_chiasm": "Quiasma optico por regras anatomicas (Braga), a partir dos nervos opticos, da sela turcica e da cisterna",
    "pituitary": "Hipofise por regras anatomicas (Braga), pelo que ha dentro da sela turcica",
    "pituitary_stalk": "Haste da hipofise por regras anatomicas (Braga), de tras do quiasma ao topo da hipofise",
    "optic_tract_left": "Trato optico por regras anatomicas (Braga), os primeiros 15 mm a partir do quiasma",
}
_DESCRICOES["optic_tract_right"] = _DESCRICOES["optic_tract_left"]
_NAO_APARECE = ("pituitary_stalk", "optic_tract_left", "optic_tract_right")


def descricao(chave, ficha):
    """Texto da ROI no RTSTRUCT, sem acento por causa do DICOM."""
    return ("%s, sem rede propria. Encaixe osseo %s. %s" % (
        _DESCRICOES[chave], ("%.2f" % ficha["concordancia"]).replace(".", ","),
        "Nao aparece na TC: confira na RM antes de usar." if chave in _NAO_APARECE else "Estrutura pequena: confira inteira antes de usar."))
