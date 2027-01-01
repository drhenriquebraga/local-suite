# -*- coding: utf-8 -*-
"""Escala e espaçamento achados pela TC: fantoma sintético, com a rede trocada por um dublê."""
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _cleanup
_cleanup.adotar_prefixo("radai_teste_escala_")
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "app"))
os.environ["RADAI_CALIB_DIR"] = tempfile.mkdtemp(prefix="radai_teste_escala_acervo_")

import numpy as np
import SimpleITK as sitk
from scipy import ndimage

import radai_image_escala as E

FALHAS, OK = [], []
ROTULOS = None


def checar(nome, cond, detalhe=""):
    (OK if cond else FALHAS).append(nome)
    print(("    OK     " if cond else "    FALHA  ") + nome
          + ("" if cond else "  " + str(detalhe)[:500]), flush=True)



ORGAOS = {5: ((-70, -18, 45), (62, 55, 58), 70, 120), 1: ((92, 12, 50), (30, 38, 38), 58, 165),
          3: ((-62, 48, -12), (22, 24, 46), 44, 190), 2: ((64, 46, 4), (22, 24, 46), 47, 200),
          36: ((95, 10, -105), (24, 26, 34), 300, 60), 37: ((-90, 14, -100), (22, 26, 38), 320, 50),
          18: ((4, 66, -95), (34, 16, 34), 260, 70), 48: ((44, 30, -50), (18, 20, 44), 30, 95),
          49: ((-46, 28, -46), (19, 21, 42), 33, 100), 19: ((2, 50, 40), (17, 15, 92), 220, 45),
          46: ((40, 74, 34), (18, 12, 70), 66, 75), 47: ((-40, 74, 28), (18, 12, 70), 62, 80)}


def fantoma(semente=0):
    """(HU, RM, rótulos) numa grade de 2 mm, com detalhe assimétrico; centro no meio da grade."""
    rng = np.random.default_rng(semente)
    z, y, x = np.meshgrid(*[(np.arange(n) - (n - 1) / 2.) * 2. for n in (170, 130, 190)],
                          indexing="ij", sparse=True)
    f = 1 - .0006 * np.abs(z) + .0002 * z
    hu = np.full((170, 130, 190), -1000, np.float32)
    rm, rot = np.zeros_like(hu), np.zeros_like(hu)
    corpo = (x / (168 * f)) ** 2 + (y / (112 * f)) ** 2 < 1
    hu[corpo], rm[corpo] = -90, 215
    dentro = (x / (148 * f)) ** 2 + ((y - 4) / (92 * f)) ** 2 < 1
    hu[dentro], rm[dentro] = 38, 80
    for _ in range(170):
        c = rng.uniform((-140, -85, -160), (140, 95, 160))
        r = rng.uniform(4, 15, 3)
        k = tuple(slice(*np.searchsorted(e.ravel(), (a - b, a + b)))
                  for e, a, b in zip((z, y, x), c[::-1], r[::-1]))
        q = (((x[:, :, k[2]] - c[0]) / r[0]) ** 2 + ((y[:, k[1]] - c[1]) / r[1]) ** 2
             + ((z[k[0]] - c[2]) / r[2]) ** 2 < 1) & dentro[k]
        hu[k][q], rm[k][q] = ((-80, 210), (20, 150), (90, 40), (150, 15))[rng.integers(4)]
    for k, ((cx, cy, cz), (a, b, c), h, m) in ORGAOS.items():
        g = 1 + .12 * (semente % 3)
        q = ((x - cx) / (a * g)) ** 2 + ((y - cy) / b) ** 2 + ((z - cz) / (c / g)) ** 2 < 1
        hu[q], rm[q], rot[q] = h, m, k
    return hu, rm, rot


def tc_de(hu):
    im = sitk.GetImageFromArray(hu[::2].astype(np.int16))
    im.SetSpacing((2., 2., 4.))
    im.SetOrigin((-160., -95., 300.))
    return im


def pilha_de(v, escala, entre, n, plano="axial", lado=200, ordem=1):
    """Cortes do volume centrados no fantoma, no padrão da tela; ordem 0 = rótulos."""
    b = E._base(plano)
    k = (np.arange(n) - (n - 1) / 2.) * entre
    u = (np.arange(lado) - (lado - 1) / 2.) * escala
    g = np.stack(np.meshgrid(k, u, u, indexing="ij"))[::-1].reshape(3, -1)
    x = b @ g + np.array([4., -3, 6])[:, None]
    i = x[::-1] / 2. + (np.array(v.shape)[:, None] - 1) / 2.
    p = ndimage.map_coordinates(v, i, order=ordem, cval=0).reshape(n, lado, lado)
    if ordem:
        p = np.clip(p + np.random.default_rng(0).normal(0, 3, p.shape) * (p > 5), 0, 255)
        p[:, 4:9, 4:50] = 255
    return p.astype(np.uint8)


class Dubla(object):
    """No lugar da rede: os rótulos do fantoma, na TC e na pilha, na geometria em que ela é lida."""
    fechadas, da_tc, da_pilha, pedido, cabeca = 0, {}, None, None, False

    def __init__(self, parar=None):
        self.parar = parar

    def rotular(self, v):
        """Na cena de cabeça, a estrutura do meio recebe o nome de encéfalo."""
        if self.parar:
            self.parar()
        r = self.do_fantoma(v)
        return np.where(r == 19, E.ENCEFALO, r).astype(np.uint8) if Dubla.cabeca else r

    def do_fantoma(self, v):
        if v.min() < -500:
            r = Dubla.da_tc.get(float(v.sum()))
            if r is not None:
                return r
            r = Dubla.da_tc[float(v.sum())] = np.zeros(v.shape, np.uint8)
            v = ndimage.median_filter(v, 3)
            for c, o in ORGAOS.items():
                lab, k = ndimage.label(ndimage.binary_opening(
                    np.abs(v - o[2]) < (1.6 if o[2] < 100 else 15)))
                if k:
                    t = np.bincount(lab.ravel())
                    t[0] = 0
                    r[lab == t.argmax()] = c if t.max() > 150 else 0
            return r
        plano, escala, entre, ordem = Dubla.pedido
        p = Dubla.da_pilha
        bi = np.linalg.inv(E._base(plano) * [escala, escala, entre * ordem]) * E.GRADE_DA_REDE
        meio = (np.array(p.shape[::-1]) - 1) / 2.
        return ndimage.affine_transform(
            p, bi[::-1, ::-1], (meio - bi @ ((np.array(v.shape[::-1]) - 1) / 2.))[::-1],
            output_shape=v.shape, order=0)

    def fechar(self):
        Dubla.fechadas += 1


CHAVES = {"confiavel", "motivo", "padrao", "achado", "matriz", "segundos", "metodos"}
MOTIVOS = {"ok", "tronco", "discordam", "margem", "lado", "pouca_anatomia", "poucos_cortes", "nota_baixa",
           "espelhada", "sem_rede"}


def detectar(pilha, tc, escala=1.2, entre=5., plano="axial", muda=lambda x: x, **k):
    Dubla.da_pilha, pilha = muda(ROTULOS), muda(pilha)
    return E.detectar(pilha, tc, plano=plano, escala_mm=escala, espacamento_mm=entre, **k)


def no_espelho(x):
    """A rede dá o nome pelo lado em que a estrutura aparece."""
    return (E._TROCA[x] if x is ROTULOS else x)[:, :, ::-1]


def erro(r, escala, entre):
    a = r["achado"]
    return (100 * abs(a["escala_mm"] / escala - 1), 100 * abs(a["espacamento_mm"] / entre - 1)) if a else (99, 99)


def resumo(r):
    return json.dumps({k: r[k] for k in ("confiavel", "motivo", "padrao", "achado", "metodos")},
                      ensure_ascii=False)


def teste_a_decisao():
    """Uma medida por vez sai do lugar: cada recusa tem o seu motivo, e só o crânio inteiro confirma."""
    import radai_image_screen as T
    th = lambda s, d: np.r_[np.log([s, d]), np.zeros(6), 1.]

    def medir(corpo=False, cabeca=True, lado=6., nota=.6, fora=(.1, .02), meio=(1., 5.), outro=(1.01, 5.1),
              vezes=(1., 5.05)):
        return dict(lado=lado, nota=nota, fundo=fora, fim=th(1, 5), tecido=th(1, 5),
                    metades=[th(1, 5), th(*meio)], repeticoes=[th(*vezes)] * 10,
                    melhor=dict(corpo=corpo, cabeca=cabeca, th=th(1, 5), intensidade=th(*outro),
                                metades=[th(1, 5)] * 4))
    tronco = dict(corpo=True, cabeca=False)
    for motivo, muda in (("ok", {}), ("espelhada", dict(lado=-6.)), ("lado", dict(lado=1.)),
                         ("nota_baixa", dict(nota=.3)), ("nota_baixa", dict(fora=(.5, .1))),
                         ("discordam", dict(meio=(1.04, 5.))), ("discordam", dict(meio=(1., 5.4))),
                         ("discordam", dict(outro=(1.06, 5.))), ("tronco", tronco),
                         ("tronco", dict(tronco, lado=1.)), ("espelhada", dict(tronco, lado=-6.)),
                         ("nota_baixa", dict(nota=.3, lado=-6.)), ("nota_baixa", dict(tronco, fora=(.5, .1), lado=-6.)),
                         ("margem", dict(vezes=(1., 5.35))), ("margem", dict(vezes=(1.025, 5.))),
                         ("pouca_anatomia", dict(cabeca=False))):
        r = E._decidir(medir(**muda))
        checar("decisão com %s: %s" % (muda or "tudo certo", motivo), r[:2] == (motivo == "ok", motivo), r[:2])
    fina, larga = (E._margem(medir(vezes=v)) for v in ((1., 5.), (1.01, 5.2)))
    checar("a margem nunca é menor que o erro do método e cresce com o espalhamento",
           (fina >= E.ERRO_DO_METODO["cranio"]).all() and (larga > fina).all(), (fina, larga))
    checar("no tronco a margem é a do tronco",
           (E._margem(medir(**tronco)) >= E.ERRO_DO_METODO["corpo"]).all())
    checar("sem anatomia em comum: recusa sem palpite", E._decidir(None) == (False, "pouca_anatomia", None, None))
    checar("todo motivo de recusa tem a sua frase na tela", set(T.MOTIVOS) == MOTIVOS - {"ok"},
           set(T.MOTIVOS) ^ MOTIVOS)


def teste_a_margem_do_padrao():
    """Medidas postas à mão: o padrão só entra se a distância dele ao achado couber na margem."""
    th = lambda s, d: np.r_[np.log([s, d]), np.zeros(6), 1.]

    class Caso(object):
        def __init__(self, cortes, *a):
            self.corpo, self.origem = np.ones(1, bool), np.zeros(3)
            self.alvo = type("Alvo", (), {"classe": {1: 1}})
    guarda = E._Rede, E._Caso, E._investigar
    E._Rede, E._Caso = Dubla, Caso
    try:
        for certo, serve in (((1., 5.), True), ((1.015, 5.2), False)):
            a = dict(corpo=False, cabeca=True, th=th(*certo), intensidade=th(*certo), apoio=9., metades=[])
            m = dict(melhor=a, fim=th(*certo), lado=6., tecido=th(*certo), nota=.6, fundo=(.2, .06),
                     metades=[th(*certo)] * 2, repeticoes=[th(*certo)] * 10, padrao=(.58, th(1., 5.)))
            E._investigar = lambda caso, e, d: m
            r = E.detectar(np.zeros((20, 32, 32), np.uint8), None, plano="axial", escala_mm=1., espacamento_mm=5.)
            h, inc = r["achado"], r["achado"]["incerteza"]
            checar("melhor encaixe em %s mm e %s mm: a margem cobre a distância até ele" % certo,
                   r["confiavel"] and r["padrao"]["encaixa"] is serve and r["padrao"]["perto"]
                   and max(erro(r, *certo)) <= max(inc.values()) and inc["espacamento_pct"] >= 6, (h, r["padrao"]))
    finally:
        E._Rede, E._Caso, E._investigar = guarda


def teste_a_rede_que_cai():
    """A queda na placa se refaz uma vez no processador; o texto do erro sai sem caminho."""
    class Rede(E._Rede):
        def __init__(self):
            self.cancelar = self.proc = None
            self.modo, self.vezes = "gpu", []

        def _pedir(self, v):
            self.vezes.append(self.modo)
            if self.modo != "cpu" or v is None:
                raise RuntimeError("caiu")
            return "rotulos"
    r = Rede()
    checar("caiu na placa: tenta de novo no processador", r.rotular(np.zeros(1)) == "rotulos" and r.vezes == ["gpu", "cpu"], r.vezes)
    try:
        r.rotular(None)
        checar("caiu no processador: para", False)
    except RuntimeError:
        checar("caiu no processador: para", r.vezes[2:] == ["cpu"], r.vezes)
    p = os.path.join(tempfile.mkdtemp(prefix="radai_teste_escala_erro_"), "erro.txt")
    with open(p, "w", encoding="utf-8") as f:
        f.write("Traceback\nRuntimeError: CUDA out of memory em C:\\Users\\FULANO\\x.npy\n")
    checar("o registro leva o fim do erro, sem caminho",
           E._fim_do_erro(p) == "RuntimeError: CUDA out of memory em (arquivo)", E._fim_do_erro(p))
    import radai_config
    antes = radai_config.chave_configurada
    radai_config.chave_configurada = lambda nome: "cpu"
    try:
        checar("a estação posta no processador vale para a escala", E._modo_da_placa((90, 90, 90)) == "cpu")
    finally:
        radai_config.chave_configurada = antes


def main():
    global ROTULOS
    teste_a_decisao()
    teste_a_margem_do_padrao()
    teste_a_rede_que_cai()
    rede, grade = E._Rede, E._pilha_em_grade

    def anotar(cortes, *geometria):
        Dubla.pedido = geometria
        return grade(cortes, *geometria)
    E._pilha_em_grade = anotar
    E.PEDACOS, E.AMOSTRAS = 100, 26
    E._Rede = Dubla
    try:
        hu, rm, rot = fantoma()
        tc = tc_de(hu)
        p = pilha_de(rm, 1.7, 7.5, 28)
        ROTULOS = pilha_de(rot, 1.7, 7.5, 28, ordem=0)
        passos = []
        ao_contrario = lambda x: x[::-1]
        r = detectar(p, tc, muda=ao_contrario, progresso=lambda f, t: passos.append((f, t)))
        p = ao_contrario(p)
        checar("contrato: as sete chaves e um motivo conhecido",
               set(r) == CHAVES and r["motivo"] in MOTIVOS, r)
        checar("escala até 2% e espaçamento até 5%",
               erro(r, 1.7, 7.5)[0] < 2 and erro(r, 1.7, 7.5)[1] < 5, resumo(r))
        checar("acha que os cortes estão ao contrário", r["achado"]["ordem"] == -1, resumo(r))
        checar("tronco: propõe os valores e não confirma",
               not r["confiavel"] and r["motivo"] == "tronco", resumo(r))
        checar("o ajuste padrão não encaixa", r["padrao"]["encaixa"] is False, r["padrao"])
        checar("o progresso só anda para a frente, com texto", len(passos) > 4 and passos == sorted(
            passos, key=lambda x: x[0]) and all(t for _, t in passos), passos)
        import radai_phrases as F
        linguas = {F.normalizar(l[0]): sum(bool(x) for x in l) for l in F.TABELA}
        fases = {t for _, t in passos}
        checar("as oito fases do andamento saem nas doze línguas",
               len(fases) == 8 and all(linguas.get(F.normalizar(t)) == 12 for t in fases), fases)
        checar("o resultado cabe no recibo", json.loads(json.dumps(r)) == r)
        m = np.array(r["matriz"])
        c = m @ np.array([99.5, 99.5, 13.5, 1])
        certo = np.array([-160 + 189 + 4, -95 + 129 - 3, 300 + 169 + 6])
        checar("a matriz põe o centro da pilha no lugar (6 mm)",
               np.linalg.norm(c[:3] - certo) < 6, (c[:3], certo))
        a, b = E.fundir(p, tc, r["matriz"], plano="axial", indice=14, eixo=0, lado_px=160)
        checar("fusão: dois quadros iguais em uint8",
               a.shape == b.shape == (160, 160) and a.dtype == b.dtype == np.uint8 and a.any() and b.any())
        d = np.logical_xor(ndimage.binary_opening(a > 20, iterations=3),
                           ndimage.binary_opening(b > 20, iterations=3)).mean()
        checar("fusão: o contorno do corpo coincide", d < .05, d)
        a, b = E.fundir(p, tc, r["matriz"], plano="axial", indice=100, eixo=1, lado_px=160)
        checar("fusão no outro plano: o corpo coincide",
               np.logical_and(a > 20, b > 20).sum() > .85 * (a > 20).sum(), (a > 20).sum())

        p = ao_contrario(p)
        Dubla.cabeca = True
        r = detectar(p, tc, escala=1.6, entre=7., muda=no_espelho)
        checar("imagem espelhada: avisa e não confia",
               not r["confiavel"] and r["motivo"] == "espelhada", resumo(r))
        r = detectar(p, tc, escala=1.7, entre=7.5)
        inc = r["achado"]["incerteza"]
        checar("crânio com o ajuste padrão certo: confirma, e a margem cobre o erro",
               r["confiavel"] and r["padrao"]["perto"] and r["achado"]["ordem"] == 1
               and erro(r, 1.7, 7.5)[0] <= inc["escala_pct"] and erro(r, 1.7, 7.5)[1] <= inc["espacamento_pct"], resumo(r))
        r = detectar(p, tc_de(fantoma(5)[0]))
        checar("TC de outra pessoa: não confia", not r["confiavel"], resumo(r))
        r = detectar(p[10:15], tc)
        checar("cinco cortes: recusa", not r["confiavel"] and r["motivo"] == "poucos_cortes"
               and r["achado"] is None and r["matriz"] is None, r)

        vezes, antes = [0], Dubla.fechadas

        def cancelar():
            vezes[0] += 1
            return vezes[0] > 4
        try:
            detectar(p, tc, cancelar=cancelar)
            parou = False
        except E.Cancelado:
            parou = True
        checar("cancelar interrompe e fecha a rede", parou and Dubla.fechadas == antes + 1, vezes)
    finally:
        E._Rede, E._pilha_em_grade = rede, grade

    pesos = os.environ.get("TOTALSEG_WEIGHTS_PATH")
    os.environ["TOTALSEG_WEIGHTS_PATH"] = tempfile.mkdtemp(prefix="radai_teste_escala_vazia_")
    r = detectar(p, tc)
    checar("sem a rede instalada: diz, não quebra", r["motivo"] == "sem_rede" and not r["confiavel"], r)
    if pesos is None:
        del os.environ["TOTALSEG_WEIGHTS_PATH"]
    else:
        os.environ["TOTALSEG_WEIGHTS_PATH"] = pesos
    print("\n  %d verificações, %d falhas" % (len(OK) + len(FALHAS), len(FALHAS)))
    return 1 if FALHAS else 0


if __name__ == "__main__":
    sys.exit(main())
