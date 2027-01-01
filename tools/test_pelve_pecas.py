"""Somar ou tirar ilíacos comuns, externos, inguinais e canal anal: o pedido, da tela ao arquivo, e a montagem na pelve inventada."""
import json
import pickle
import sys
import unittest
import zlib
from pathlib import Path
from unittest.mock import patch

sys.dont_write_bytecode = True
sys.path[:0] = [str(Path(__file__).resolve().parents[1] / "app"), str(Path(__file__).resolve().parent)]
import numpy as np
from scipy import ndimage as nd
import engine as E
import radai_batch as B
import radai_config as C
import radai_pelve as P
import radai_pelve_contorno as K
import radai_pelve_exec as px
import radai_pelve_soma as S
import radai_phrases as F
import radai_queue_state as Q
import test_pelve_estruturas as bacia
import test_pelve_lote as lote
from test_pelve_lote import pela_fila, tela

SEMPRE = {
    "prostata_pelve": ("PELVIS_UNION_ai", "LNL_PELVIS_ai", "ProstateSV_ai", *P.CADEIAS),
    "pelve_ginecologica": ("PELVIS_UNION_ai", "LNL_PELVIS_ai", "UterusRef_ai", *P.CADEIAS),
    "reto_pelve": ("RECTUM_UNION_ai", "Mesorectum_ai", *P.CADEIAS[4:]),
    "loja_prostatica": ("BED_UNION_ai", "ProstateBed_ai", "LNL_PELVIS_ai", *P.CADEIAS),
}
COMUNS, EXTERNOS, INGUINAIS, CANAL = P.CADEIAS[:2], P.CADEIAS[2:4], ("LN_Inguinal_R_ai", "LN_Inguinal_L_ai"), ("AnalCanalVol_ai",)

ESCOLHAS = (
    ("prostata_pelve", ["comum", "externa", "inguinal"], "prostata_pelve+inguinal", INGUINAIS, ()),
    ("prostata_pelve", ["externa"], "prostata_pelve-comum", (), COMUNS),
    ("pelve_ginecologica", [], "pelve_ginecologica-comum-externa", (), COMUNS + EXTERNOS),
    ("loja_prostatica", ["comum", "inguinal"], "loja_prostatica+inguinal-externa", INGUINAIS, EXTERNOS),
    ("reto_pelve", ["externa"], "reto_pelve+externa", ("PELVIS_UNION_ai", *EXTERNOS), ()),
    ("reto_pelve", ["externa", "inguinal", "canal"], "reto_pelve+externa+inguinal+canal", ("PELVIS_UNION_ai", *EXTERNOS, *INGUINAIS, *CANAL), ()),
)


def base_do(cod):
    return P.PERFIS[cod][0]


class Pedido(unittest.TestCase):
    def setUp(self):
        p = patch.object(P, "disponivel", return_value=True)
        p.start()
        self.addCleanup(p.stop)

    def test_sem_escolha_sai_o_de_sempre(self):
        for cod, nomes in SEMPRE.items():
            self.assertEqual(P.entregas(cod), nomes)
            for guardado in ({}, {"pelve_c19": dict(perfil=cod, avulsa=False)}, {"pelve_c19": {"somar": list(P.somadas(dict(perfil=cod)))}}):
                with self.subTest(perfil=cod, guardado=guardado):
                    s = pela_fila(tela([cod], **guardado))
                    self.assertEqual(B.escolha_da_serie(s)["pelve_c19"], dict(perfil=cod, avulsa=False))
                    self.assertEqual(Q.detalhe_publico(s)["protocolos"], [cod])

    def test_a_escolha_passa_pela_fila_e_volta(self):
        for cod, somar, codigo, entram, saem in ESCOLHAS:
            uma = pela_fila(tela([cod], pelve_c19={"somar": somar}))
            for vez, s in (("gravada", uma), ("repetida", pela_fila(uma)), ("copiada", pela_fila(dict(uma, uid="OUTRA")))):
                with self.subTest(codigo=codigo, vez=vez):
                    e = B.escolha_da_serie(s)
                    self.assertEqual(e["pelve_c19"], dict(perfil=cod, avulsa=False, somar=somar))
                    self.assertEqual(e["protocolos"], (base_do(cod),))
                    self.assertEqual(Q.detalhe_publico(s)["protocolos"], [codigo])
            certo = {*SEMPRE[cod], *entram} - {*saem}
            self.assertEqual(set(P.entregas(cod, somar=somar)), certo)
            previa = [x["nome"] for x in B.previa_da_entrega(uma)["oar"]["estruturas"]]
            self.assertEqual({n for n in previa if n in P._NOMES}, certo)
            self.assertEqual(len(previa), len(set(previa)))

    def test_a_escolha_livre_que_nasceu_do_protocolo_leva_as_pecas(self):
        s = tela(personalizado_derivado=True, origem_personalizada=dict(protocolos=["reto_pelve"]), pelve_c19={"somar": ["externa"]})
        self.assertEqual(B.escolha_da_serie(pela_fila(pela_fila(s)))["pelve_c19"], dict(perfil="reto_pelve", avulsa=False, somar=["externa"]))

    def test_trocar_de_protocolo_leva_so_o_que_o_novo_aceita(self):
        reto = pela_fila(tela(["reto_pelve"], pelve_c19={"somar": ["externa", "inguinal", "canal"]}))
        tarefas = {p[2]: int(c == "prostata_pelve") for c, p in P.PERFIS.items()}
        e = B.escolha_da_serie(pela_fila(dict(reto, protocolos=["prostata_pelve"], tasks=tarefas)))
        self.assertEqual(e["pelve_c19"], dict(perfil="prostata_pelve", avulsa=False, somar=["externa", "inguinal"]))
        sozinha = B.escolha_da_serie(pela_fila(dict(reto, protocolos=["loja_sem_drenagens"], tasks={c: 0 for c in P.CHAVES})))
        self.assertEqual(sozinha["pelve_c19"], dict(perfil="loja_prostatica", avulsa=False, drenagens=False))

    def test_o_que_nao_e_peca_nao_entra_no_pedido(self):
        for lixo in (["femur", "externa", 7], "externa", {"externa": 1}, None):
            with self.subTest(lixo=lixo):
                pedido = B.escolha_da_serie(pela_fila(tela(["reto_pelve"], pelve_c19={"somar": lixo})))["pelve_c19"]
                self.assertEqual(pedido.get("somar"), ["externa"] if isinstance(lixo, list) else None)

    def test_duas_escolhas_nao_dividem_o_mesmo_cartao(self):
        vistas = [Q._projecao_da_escolha(pela_fila(tela([c], pelve_c19={"somar": s}))) for c, s, *_ in ESCOLHAS]
        vistas += [Q._projecao_da_escolha(pela_fila(tela([c]))) for c in SEMPRE]
        for i, v in enumerate(vistas):
            self.assertNotIn(v, vistas[:i])

    def test_o_nome_na_fila(self):
        self.assertEqual(P.rotulo("reto_pelve+externa+inguinal"), "Reto, com ilíacos externos, com inguinais")
        self.assertEqual(P.rotulo("loja_prostatica+inguinal-externa"), "Loja Prostática, com inguinais, sem ilíacos externos")
        for cod in ("reto_pelve+femur", "femur+externa", "", None):
            self.assertIsNone(P.rotulo(cod), cod)
        for cod, somar, codigo, *_ in ESCOLHAS:
            self.assertTrue(P.rotulo(codigo).startswith(P.PERFIS[cod][1] + ", "), codigo)

        self.assertFalse([p["rotulo"] for p in B.opcoes_da_tela("CT")["protocolos"] if ", " in p["rotulo"]])

    def test_o_que_a_tela_recebe(self):
        protos = {p["cod"]: p for p in B.opcoes_da_tela("CT")["protocolos"]}
        com = {c: {q["cod"]: q["ligada"] for q in p["pecas"]} for c, p in protos.items() if p.get("pecas")}
        self.assertEqual(com, {**dict.fromkeys(("prostata_pelve", "pelve_ginecologica", "loja_prostatica"), dict(comum=True, externa=True, inguinal=False)),
                               "reto_pelve": dict(comum=False, externa=False, inguinal=False, canal=False)})

    def test_textos_nas_doze_linguas(self):
        textos = {x for botao in P.BOTOES.values() for x in botao} | set(P.ROTULOS_DAS_PECAS.values())
        textos |= {"Somar ao volume", "O resto do volume não muda.", "Ligue as drenagens pélvicas para somar ou tirar."}
        textos |= {"(%s)" % m for m in MOTIVOS}
        iguais = {("es", "Ilíacos externos"), ("es", "Canal anal"), ("fr", "Canal anal")}
        linguas = F.construir()
        self.assertGreaterEqual(len(linguas), 11)
        for t in textos:
            self.assertEqual([c for c, d in linguas.items() if F.normalizar(t) not in d and (c, t) not in iguais], [], t)

    def test_nomes_novos_no_arquivo_e_na_lista(self):
        nomes = json.loads((Path(P.__file__).parent / "data" / "nomes_anatomicos.json").read_text(encoding="utf-8"))
        for nome in P.NOMES_DAS_PECAS:
            self.assertLessEqual(len(nome), 16)
            self.assertEqual(E.nome_clinico(nome[:-3]), nome)
            self.assertTrue(P.e_volume(nome[:-3]))
        texto = json.dumps(nomes, ensure_ascii=False)
        for nome in (*INGUINAIS, *CANAL):
            self.assertIn('"%s"' % nome[:-3], texto)



MOTIVOS = ("o vaso femoral não foi seguido até o fim do ísquio", "a TC acaba antes do fim do ísquio",
           "a TC acaba antes da margem anal, ou o canal anal não foi reconhecido", "sem volume nesta TC", "falha ao montar")


class ProtocoloProprio(unittest.TestCase):
    def pedidos(self, estruturas, **mais):
        return P.pedidos_pessoais(dict(modalidade="CT", estruturas=list(estruturas), merges=[], **mais))

    def test_a_copia_antiga_continua_igual(self):
        for cod in P.PERFIS:
            with self.subTest(perfil=cod):
                pedido, = self.pedidos(P.saidas_da_copia(cod))
                self.assertNotIn("somar", pedido)
                self.assertEqual(set(pedido["destinos"]), {*P.entregas(cod)} - {*(P.RESULTADOS if cod == "loja_prostatica" else ())})

        sem = [n for n in P.saidas_da_copia("prostata_pelve") if n not in COMUNS]
        self.assertNotIn("somar", self.pedidos(sem)[0])

    def test_a_estrutura_listada_pede_a_peca(self):
        pedido, = self.pedidos([*P.saidas_da_copia("prostata_pelve"), *INGUINAIS])
        self.assertEqual((pedido["perfil"], pedido["somar"]), ("prostata_pelve", ["comum", "externa", "inguinal"]))
        pedido, = self.pedidos([*P.saidas_da_copia("reto_pelve"), *CANAL])
        self.assertEqual((pedido["perfil"], pedido["somar"]), ("reto_pelve", ["canal"]))

        prostata, reto = self.pedidos([*P.saidas_da_copia("prostata_pelve"), *CANAL])
        self.assertEqual((prostata.get("somar"), reto["perfil"], reto["somar"], list(reto["destinos"])), (None, "reto_pelve", ["canal"], list(CANAL)))
        pedido, = self.pedidos(INGUINAIS[:1])
        self.assertEqual((pedido["perfil"], pedido["somar"], pedido["destinos"]), (None, ["comum", "externa", "inguinal"], {INGUINAIS[0]: INGUINAIS[0]}))

    def test_o_botao_tira_da_uniao(self):
        sem = [n for n in P.saidas_da_copia("pelve_ginecologica") if n not in COMUNS]
        guardado = C._limpar_protocolo(dict(id="p1", nome="Gineco", modalidade="CT", estruturas=sem, merges=[], pelve_somar=["externa", "femur"]))
        self.assertEqual(guardado["pelve_somar"], ["externa"])
        self.assertEqual(P.pedidos_pessoais(guardado)[0]["somar"], ["externa"])
        lido, = C._protocolos_do_pacote(json.loads(json.dumps([guardado])))
        self.assertEqual(lido["pelve_somar"], ["externa"])
        self.assertNotEqual(C._conteudo_protocolo(lido), C._conteudo_protocolo({**lido, "pelve_somar": []}))
        with self.assertRaises(C.ErroPersonalizacao):
            C._protocolos_do_pacote([dict(guardado, pelve_somar="externa")])

    def test_a_uniao_de_tudo_no_reto(self):
        pedido, = self.pedidos([*P.saidas_da_copia("reto_pelve"), "PELVIS_UNION_ai", *EXTERNOS])
        self.assertEqual((pedido["perfil"], pedido["somar"]), ("reto_pelve", ["externa"]))
        self.assertIn("PELVIS_UNION_ai", pedido["destinos"])


ALVO_HU = 20


def com_coxas():
    """A TC de test_pelve_estruturas com um alvo à frente do reto, a coxa em gordura, os vasos femorais no caminho das ilíacas, músculos em volta deles e a
    margem anal."""
    org, reto = bacia.Posicoes.org, bacia.Posicoes.reto.copy()
    z, y, x = np.ogrid[tuple(slice(n) for n in reto.shape)]
    ct = bacia.Posicoes.ct.copy()
    corpo = ((x - bacia.MEIO) / 80) ** 2 + ((y - 75) / 72) ** 2 < 1
    reto[:10] = False
    baixo = corpo & (z < 40)
    ct[baixo & ~np.isin(ct, (5, 35, 60, 700, -90))] = -100
    ct[baixo & (ct == 35) & ~reto] = -100
    for s in (-1, 1):
        yv, xv = 100 - (76 - z) * .9, bacia.MEIO + s * (16 + (76 - z) * .42)
        tubo = lambda dy, dx, r: baixo & ((y - yv - dy) ** 2 + (x - xv - s * dx) ** 2 <= r * r) & ~np.isin(ct, (35, 700))
        for dy, dx, r in ((15, 4, 9), (15, -12, 8), (-6, 18, 6)):
            ct[tubo(dy, dx, r)] = 50
        ct[tubo(0, 0, 3) | tubo(6, 0, 4)] = 45
    ct[(np.hypot(y - 74, x - bacia.MEIO) < 12) & (z >= 16) & (z < 31) & (ct == -90)] = ALVO_HU

    ct[:8, 86:] = -1000
    return ct, reto


class Divisa(unittest.TestCase):
    """O volume principal de um lado, a externa do outro, e entre os dois um corte reto."""

    @classmethod
    def setUpClass(cls):
        z, y, x = np.indices((70, 60, 70))
        cls.rot = np.zeros(z.shape, np.uint8)
        cls.rot[(np.hypot(y - 30, x - 36) < 15) & (z >= 8) & (z < 60)] = 7
        cls.rot[(np.hypot(y - 30, x - 36) < 15) & (x >= 36) & (z >= 14) & (z < 56)] = 3
        cls.fixo = (np.hypot(y - 30, x - 28) < 4) & (cls.rot == 7)
        cls.novo = S.encaixe(cls.rot, cls.fixo, px.MM, K.ALTAS[0], K.BAIXAS[0])

    @staticmethod
    def externa(rot):
        return np.isin(rot, (3, K.ALTAS[0], K.BAIXAS[0]))

    def largura(self, rot):
        """Quantos voxels a divisa avança e recua, na direção em que ela era reta."""
        externa = self.externa(rot)
        return np.ptp(np.where(externa & nd.binary_dilation((rot > 0) & ~externa))[2])

    def test_so_muda_de_quem_e_cada_voxel(self):
        np.testing.assert_array_equal(self.novo > 0, self.rot > 0)
        np.testing.assert_array_equal(self.novo[self.fixo], self.rot[self.fixo])
        self.assertFalse(((self.rot == 3) & (self.novo == 7)).any(), "o volume principal não avança sobre a externa")
        np.testing.assert_array_equal(K.sem_pontas(self.novo) == 3, self.externa(self.novo))

    def test_a_divisa_deixa_de_ser_reta(self):
        self.assertEqual(self.largura(self.rot[16:54]), 0)
        self.assertGreaterEqual(self.largura(self.novo[16:54]), 4)

    def test_as_pontas_da_externa_sao_cupulas(self):
        for rot, menor in ((self.rot, False), (self.novo, True)):
            por_corte = (rot == 3).sum((1, 2))
            zs = np.flatnonzero(por_corte)
            self.assertEqual([bool(por_corte[z] < .5 * por_corte[35]) for z in (zs[0], zs[-1])], [menor] * 2)
        self.assertTrue((self.novo == K.ALTAS[0]).any(), "o que sai da ponta fica marcado, para a vizinha")

    def test_o_contorno_de_uma_estrutura_nao_depende_das_outras_do_corte(self):
        mm = np.array([.5, .5])
        reta = np.stack((np.arange(81.), np.zeros(81)), 1)
        for n in range(3, 40):
            outra = np.stack((np.arange(n) * .9 + 100, np.sin(np.arange(n))), 1)
            np.testing.assert_array_equal(K._enxugar([outra, reta], mm)[1], K._enxugar([reta], mm)[0])


class Virilha(unittest.TestCase):
    """Os músculos em volta do vaso femoral, vistos na imagem: é neles que a inguinal para."""

    def test_o_musculo_e_parede_e_o_linfonodo_nao(self):
        z, y, x = np.indices((40, 90, 90))
        disco = lambda cy, cx, r: (y - cy) ** 2 + (x - cx) ** 2 <= r * r
        vaso, de_lado, fundo, no = disco(45, 45, 4), disco(38, 62, 7), disco(62, 45, 10), disco(40, 31, 5) & (z >= 15) & (z < 25)
        ct, nada = np.where(vaso | de_lado | fundo | no, 50, -100).astype(np.int16), np.zeros(z.shape, bool)
        ct[20][de_lado[20]] = -100
        todos, de_fora = S.paredes(ct, vaso, nada, nada, 2, 38, "E", px.MM)
        for m, dentro in ((de_lado, True), (fundo, True), (no, False), (vaso, False)):
            miolo = nd.binary_erosion(m[4:36], np.ones((1, 3, 3), bool), iterations=2)
            self.assertEqual(set(todos[4:36][miolo].tolist()), {dentro})
        self.assertEqual({bool(de_fora[z_][de_lado[z_]].any()) for z_ in range(4, 36)}, {True}, "o músculo que falha num corte só continua parede")
        self.assertFalse((de_fora & fundo).any())


class FimDaExterna(unittest.TestCase):
    """Onde a externa acaba e a inguinal começa: no topo da cabeça do fêmur, menos no quadril que subiu."""

    def test_no_quadril_alto_quem_manda_e_a_rede(self):
        nada = np.zeros((70, 24, 24), bool)
        do_app, choi, visto = nada.astype(np.uint8), nada.astype(np.uint8), {}
        org = {k: nada.copy() for k in (*px.OSSOS[:6], *(n + l for n in ("iliopsoas_", "iliac_artery_", "iliac_vena_") for l in ("left", "right")))}
        lados = dict(D=(slice(3, 9), 3, 11, 18, 24), E=(slice(14, 20), 4, 10, 17, 50))
        for x, numero, externa, inguinal, cabeca in lados.values():
            choi[10:, 8:16, x], choi[:10, 8:16, x], do_app[cabeca:, 8:16, x] = externa, inguinal, numero

        choi[32:44], org["iliac_artery_left"][20:, 12, 17] = 0, True

        def montar(ct, org, volume, rede, vaso, marcos, *resto):
            visto.update(rede=rede, fim={l: p["fim_da_externa"] for l, p in marcos["lados"].items()})
            return {}, {}
        for no_volume, fim in ((False, dict(D=24, E=28)), (True, dict(D=24, E=50))):
            marcos = dict(promontorio=60, lados={l: dict(cabeca=v[4]) for l, v in lados.items()})
            with self.subTest(externa_no_volume=no_volume), patch.object(S, "sem_musculo", montar):
                px.pecas_em_volta(None, None, None, nada, org, nada, do_app, choi, nada, nada, marcos, ("externa",), no_volume, False)
                self.assertEqual(visto["fim"], fim)
                for l, (x, numero, *_) in lados.items():
                    coluna = visto["rede"][:, 10:15, x.start + 1:x.stop - 1]
                    self.assertEqual(set(coluna[fim[l]:].flat), {numero}, "a externa não tem falha")
                    self.assertEqual(set(coluna[:fim[l]].flat) - {0}, {7 + numero}, "daí para baixo é inguinal")


class Montagem(unittest.TestCase):
    """Da TC às estruturas, na pelve inventada e sem rede nenhuma: o volume principal não muda, e cada peça encaixa nele."""

    @classmethod
    def setUpClass(cls):
        bacia.Posicoes.setUpClass()
        cls.ct, cls.reto = com_coxas()
        cls.caso, cls.feitos = bacia.Posicoes("rodar"), {}

    def rodar(self, cod, somar=None, corte=0, **trocas):
        """(máscaras, contornos, motivos, notas) de um pedido. corte tira os primeiros cortes da TC."""
        chave = cod, None if somar is None else tuple(somar), corte
        if chave in self.feitos and not trocas:
            return pickle.loads(zlib.decompress(self.feitos[chave]))
        inteira, motivos, notas, bruto = px.processar, [], {}, {}

        def processar(ref, cruas, pedido, *resto, **k):
            bruto.update(inteira(ref, cruas, dict(pedido, **({} if somar is None else {"somar": list(somar)})), *resto, **k))
            return bruto
        org = {k: m[corte:] for k, m in bacia.Posicoes.org.items()}
        with patch.multiple(bacia.Posicoes, ct=self.ct[corte:], reto=self.reto[corte:], org=org, forma=self.ct[corte:].shape), \
                patch.multiple(px, processar=processar, **trocas):
            r = self.caso.rodar("HFS", cod, motivos=motivos, notas=notas,
                                primario=None if cod in P.ALVO_MONTADO else lambda ct: np.abs(ct - ALVO_HU) <= 2)
        fora = r, {n: getattr(m, "aneis", None) for n, m in bruto.items()}, motivos, notas
        if not trocas:
            self.feitos[chave] = zlib.compress(pickle.dumps(fora), 1)
        return fora

    def iguais(self, um, outro, nomes):
        for n in nomes:
            np.testing.assert_array_equal(um[0][n], outro[0][n], n)
            self.assertTrue(all(np.array_equal(um[1][n][k], outro[1][n][k]) for k in um[1][n]), n + ": o contorno mudou")

    def test_o_volume_principal_e_o_mesmo_com_e_sem_as_pecas(self):
        casos = (("reto_pelve", tuple(P.PECAS)), ("reto_pelve", ("comum",)), ("pelve_ginecologica", ("comum", "externa", "inguinal")),
                 ("pelve_ginecologica", ()), ("loja_prostatica", ("externa", "inguinal")))
        for cod, somar in casos:
            with self.subTest(perfil=cod, somar=somar):
                antes, agora = self.rodar(cod), self.rodar(cod, somar)
                self.assertEqual(set(antes[0]), set(P.entregas(cod)))
                self.assertEqual(set(agora[0]), set(P.entregas(cod, somar=list(somar))))
                self.assertEqual(agora[2], antes[2])
                mudam = {"PELVIS_UNION_ai", "LNL_PELVIS_ai", "BED_UNION_ai"} | ({*EXTERNOS} if "inguinal" in somar else set())

                if "canal" in somar:
                    mudam.add("RECTUM_UNION_ai")
                    ganho, fim = agora[0]["RECTUM_UNION_ai"] & ~antes[0]["RECTUM_UNION_ai"], np.flatnonzero(antes[0]["RECTUM_UNION_ai"].any((1, 2)))[0]
                    self.assertFalse((antes[0]["RECTUM_UNION_ai"] & ~agora[0]["RECTUM_UNION_ai"]).any())
                    self.assertTrue(ganho.any() and not ganho[:fim].any() and not ganho[fim + int(S.PASSA_MM[0] / px.MM[0]) + 1:].any())
                self.iguais(antes, agora, set(antes[0]) & set(agora[0]) - mudam)

    def test_a_soma_e_o_volume_e_as_pecas_sem_sobra(self):
        for cod, uniao, principal in (("reto_pelve", "PELVIS_UNION_ai", ["RECTUM_UNION_ai"]),
                                      ("pelve_ginecologica", "PELVIS_UNION_ai", [P.PERFIS["pelve_ginecologica"][4], *P.CADEIAS[4:]])):
            with self.subTest(perfil=cod):
                m = self.rodar(cod, [p for p in P.PECAS if p in P.PECAS_DO_PERFIL[cod]])[0]
                pecas = [m[n] for n in P.NOMES_DAS_PECAS if n in m]
                base = np.logical_or.reduce([m[n] for n in principal])
                self.assertEqual(sum(p.astype(np.uint8) for p in pecas).max(), 1, "uma peça sobre a outra")
                self.assertFalse((np.logical_or.reduce(pecas) & base).any())
                np.testing.assert_array_equal(m[uniao], base | np.logical_or.reduce(pecas))
                for n, p in zip(P.NOMES_DAS_PECAS, pecas):
                    self.assertGreater(p.sum() * 3.375e-3, 3, n)

    def test_a_divisa_segue_o_volume_e_nao_e_uma_reta(self):
        m = self.rodar("reto_pelve", P.PECAS)[0]
        for a, b in (("RECTUM_UNION_ai", EXTERNOS[0]), ("RECTUM_UNION_ai", EXTERNOS[1]), (EXTERNOS[0], INGUINAIS[0])):
            contato = m[a] & nd.binary_dilation(m[b])
            zs = np.flatnonzero(contato.any((1, 2)))
            self.assertGreaterEqual(zs[-1] - zs[0] + 1, 3, (a, b))

    def test_so_as_comuns_levam_o_trecho_das_externas_acima_do_volume(self):
        so, todas = self.rodar("reto_pelve", ["comum"])[0], self.rodar("reto_pelve", P.PECAS)[0]
        topo = int(np.flatnonzero(todas["RECTUM_UNION_ai"].any((1, 2)))[-1]) + 1
        for i in (0, 1):

            inteira = (todas[EXTERNOS[i]] | todas[COMUNS[i]])[topo:]
            self.assertGreater(inteira.sum(), 1000)
            self.assertGreater((so[COMUNS[i]][topo:] & inteira).sum(), .9 * inteira.sum(), (int(todas[EXTERNOS[i]][topo:].sum()), int(so[COMUNS[i]][topo:].sum()), int(inteira.sum())))
        self.assertFalse(set(so) & {*EXTERNOS, *INGUINAIS, *CANAL})

    def test_a_tc_que_acaba_antes_deixa_a_peca_de_fora_e_diz_por_que(self):
        cheia, curta = self.rodar("reto_pelve", P.PECAS), self.rodar("reto_pelve", P.PECAS, corte=16)
        self.assertFalse(set(curta[0]) & {*INGUINAIS, *CANAL})
        self.assertLessEqual({"RECTUM_UNION_ai", "PELVIS_UNION_ai", *EXTERNOS}, set(curta[0]))
        self.assertEqual({curta[3][n] for n in INGUINAIS}, {MOTIVOS[1]})
        self.assertEqual(curta[3][CANAL[0]], MOTIVOS[2])
        self.assertIn("Sem LN_Inguinal_R_ai: a TC acaba antes", curta[3]["PELVIS_UNION_ai"])
        self.assertNotIn("Sem ", curta[3].get("RECTUM_UNION_ai", ""))
        pedido = dict(perfil="reto_pelve", avulsa=False, somar=list(P.PECAS))
        faltam = P.com_o_motivo(P.faltas(pedido, curta[0]), curta[3])
        self.assertEqual(faltam, [*(n + " (%s)" % MOTIVOS[1] for n in INGUINAIS), CANAL[0] + " (%s)" % MOTIVOS[2]])
        self.assertFalse(set(cheia[3]) & {*INGUINAIS, *CANAL})

    def test_a_peca_que_falha_nao_leva_o_volume_junto(self):
        def quebra(*a, **k):
            raise MemoryError
        certo, r = self.rodar("reto_pelve"), self.rodar("reto_pelve", ["externa"], pecas_em_volta=quebra)
        self.assertEqual(tuple(r[0]), P.entregas("reto_pelve"))
        self.iguais(certo, r, r[0])
        self.assertEqual({r[3][n] for n in EXTERNOS}, {MOTIVOS[4]})


if __name__ == "__main__":
    unittest.main()
