"""Vértebras marcadas como alvo: escolha, cores e separação no RTSTRUCT, com exame sintético."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_hn_study_protocol import series, E, OUTPUT
import numpy as np
import pydicom
import radai_batch as batch
import radai_modes as modes
import radai_queue_state as fila
import radai_vertebras as v


def pedido(**k):
    return dict({"modo": "perso", "modalidade": "CT", "protocolos": ["coluna"], "pasta": "x", "uid": "1.2"}, **k)


class Escolha(unittest.TestCase):
    def test_codigos(self):
        self.assertEqual(len(v.CODIGOS), 25)
        self.assertEqual(v.normalizar(["l1", " T10 ", "T10", "X9", None, "T13", "S"]), ("T10", "L1", "S"))
        self.assertEqual(v.normalizar("T11; t9"), ("T9", "T11"))
        for ruim in (None, 5, {}, "", [[]]):
            self.assertEqual(v.normalizar(ruim), ())
        self.assertEqual(v.chaves(("C1", "S")), ("vertebrae_C1", "sacrum"))
        self.assertTrue(set(v.chaves(v.CODIGOS)) <= set(E.TS_MAP) | {"sacrum"})

    def test_so_o_corpo(self):
        pede = ["t10:CORPO", "L1", "C1:corpo", "S:corpo", "T10", "X:corpo", ":corpo"]
        self.assertEqual(v.normalizar(pede), ("C1", "T10:corpo", "L1", "S"), "C1 e o sacro não têm corpo à parte")
        self.assertEqual(v.normalizar(v.normalizar(pede)), v.normalizar(pede))
        self.assertEqual(v.normalizar(pede, com_corpo=False), ("C1", "T10", "L1", "S"))
        self.assertEqual((v.corpos(pede), v.chaves(["T10:corpo", "L1"])), (("T10",), ("vertebral_body_T10", "vertebrae_L1")))
        lista = v.lista(pede)
        self.assertEqual(len(lista), 25)
        self.assertEqual(set(lista) ^ set(v.chaves(v.CODIGOS)), {"vertebrae_T10", "vertebral_body_T10"})
        self.assertEqual([E.nome_clinico(k) for k in ("vertebral_body_T10", "vertebral_body_C7")], ["VB_T10_ai", "VB_C7_ai"])
        self.assertEqual(v.cores(["T10:corpo"])["vertebral_body_T10"], v.VERMELHOS[0])
        self.assertIn("Só o corpo", v.observacoes(["T10:corpo"])["vertebral_body_T10"])

    def test_vermelhos_que_se_distinguem(self):
        cor = np.array(v.VERMELHOS, float)
        self.assertTrue((cor[:, 0] > cor[:, 1:].max(1) + 40).all())
        for i in range(len(cor)):
            self.assertGreater(np.linalg.norm(cor[i] - cor[(i + 1) % len(cor)]), 90, i)
            for j in range(i):
                self.assertGreater(np.linalg.norm(cor[i] - cor[j]), 45, (i, j))
        self.assertEqual(set(v.cores(v.CODIGOS).values()), set(v.VERMELHOS))
        duas = v.cores(["T9", "T8"])
        self.assertEqual((len(duas), duas["vertebrae_T8"], duas["vertebrae_T9"]), (25, *v.VERMELHOS[:2]))

        nenhuma = [v.cores(())[k] for k in v.chaves(v.CODIGOS)]
        self.assertEqual(set(nenhuma), set(v.OSSO))
        self.assertTrue(all(a != b for a, b in zip(nenhuma, nenhuma[1:])))

    def test_so_vale_no_protocolo_dele(self):
        e = batch.escolha_da_serie(pedido(vertebras_alvo=["T10", "L1"]))
        self.assertEqual(e["vertebras_alvo"], ("T10", "L1"))
        self.assertTrue({*v.chaves(v.CODIGOS), "sacrum", "spinal_cord", "heart", "vertebrae_body", "intervertebral_discs"} <= batch.escopo_da_escolha(e))
        self.assertFalse(v.GRUPOS & batch.escopo_da_escolha(e))

        junto = batch.escopo_da_escolha(batch.escolha_da_serie(pedido(protocolos=["abdome", "coluna"])))
        self.assertFalse(v.GRUPOS & junto)
        self.assertIn("vertebrae_lumbar", batch.escopo_da_escolha(batch.escolha_da_serie(pedido(protocolos=["abdome"]))))
        for outro in (dict(protocolos=["abdome"]), dict(modo="auto"), dict(protocolos=[])):
            self.assertEqual(batch.escolha_da_serie(pedido(vertebras_alvo=["T10"], **outro))["vertebras_alvo"], ())
        derivada = batch.escolha_da_serie(pedido(protocolos=[], personalizado_derivado=True, vertebras_alvo=["C7"],
                                                 origem_personalizada={"protocolos": ["coluna"]}))
        self.assertEqual(derivada["vertebras_alvo"], ("C7",))

    def test_previa_mostra_cada_vertebra(self):
        def nomes(**k):
            return [x["nome"] for x in batch.previa_da_entrega(pedido(**k))["oar"]["estruturas"]]
        sem, com = nomes(), nomes(vertebras_alvo=["T10", "L1"])
        self.assertEqual(sem, com)
        self.assertEqual([n for n in sem if n.startswith("Vertebrae_")], ["Vertebrae_%s_ai" % c for c in v.CODIGOS[:-1]])
        self.assertEqual({"Sacrum_ai", "SpinalCord_ai", "CaudaEquina_ai", "Heart_ai", "Esophagus_ai", "Kidney_L_ai"} - set(sem), set())
        self.assertNotIn("Vertebrae_T9_ai", nomes(oar_fora=["vertebrae_T9"]))
        corpo = nomes(vertebras_alvo=["T10:corpo", "L1"])
        self.assertEqual(set(corpo) ^ set(sem), {"Vertebrae_T10_ai", "VB_T10_ai"})
        self.assertFalse({"Vertebrae_T10_ai", "VB_T10_ai"} & set(nomes(vertebras_alvo=["T10:corpo"], oar_fora=["vertebral_body_T10"])))
        e = batch.escolha_da_serie(pedido(vertebras_alvo=["T10:corpo"], tasks={"vertebrae_body": 0}))
        self.assertEqual((e["vertebras_alvo"], e["tasks"]["vertebrae_body"]), (("T10:corpo",), 1), "sem o mapa dos corpos não há o que separar")

        rm = nomes(modalidade="MR", protocolos=["coluna_rm"], vertebras_alvo=["T10:corpo"])
        self.assertEqual([n for n in rm if n.startswith("Vertebrae_")], ["Vertebrae_%s_ai" % c for c in v.CODIGOS[:-1]])
        self.assertEqual({"Sacrum_ai", "SpinalCord_ai"} - set(rm), set())
        self.assertNotIn("Heart_ai", rm)

    def test_a_escolha_passa_pela_fila_e_pelo_arquivo_dela(self):
        for extra, espera in (({}, ["T10", "L1"]), ({"protocolos": ["abdome"]}, None), ({"modo": "auto"}, None)):
            s, = batch._com_escolhas_da_tela({"series": [pedido(vertebras_alvo=["l1", "T10", "zz"], **extra)]})
            self.assertEqual(s.get("vertebras_alvo"), espera)
        self.assertIn("vertebras_alvo", fila._ESCOLHA)
        self.assertIn("vertebras_alvo", fila.ESCOLHA_PERSISTIDA)
        a, b, c = (fila._projecao_da_escolha(pedido(vertebras_alvo=x)) for x in (["T10"], ["T11"], ["T10:corpo"]))
        self.assertNotEqual(a, b)
        self.assertNotEqual(a, c)
        s, = batch._com_escolhas_da_tela({"series": [pedido(vertebras_alvo=["T10:corpo"])]})
        self.assertEqual(s["vertebras_alvo"], ["T10:corpo"])

    def test_a_tela_recebe_a_lista_e_as_cores(self):
        for modalidade, cod in (("CT", "coluna"), ("MR", "coluna_rm")):
            p, = [p for p in batch.opcoes_da_tela(modalidade)["protocolos"] if p.get("expande") == "vertebras"]
            self.assertEqual((p["cod"], p["rotulo"]), (cod, "Coluna"))
            self.assertEqual([len(x) for x in p["vertebras"]], [7, 12, 5, 1])
            self.assertEqual(p["cores_alvo"][0], list(v.VERMELHOS[0]))
            self.assertEqual(len(p["com_corpo"]), 23 if modalidade == "CT" else 0)
        self.assertEqual({p["cod"] for p in modes.PROTOCOLOS if p.get("expande") == "vertebras"}, v.PROTOCOLOS)


class Corpo(unittest.TestCase):
    """O mapa dos corpos vem único: cada pedaço volta para a vértebra dele."""
    SP = (3.0, 1.0, 1.0)

    def setUp(self):
        z, y, x = np.ogrid[:40, :80, :80]
        self.inteiras, self.mapa = {}, np.zeros((40, 80, 80), bool)
        for i, c in enumerate(("T11", "T10", "T9")):
            alto = (z >= 2 + 12 * i) & (z < 12 + 12 * i)
            corpo = alto & ((y - 30) ** 2 + (x - 40) ** 2 < 17 ** 2)
            arco = alto & (y >= 44) & (y < 66) & (abs(x - 40) < 12)
            self.inteiras["vertebrae_" + c] = corpo | arco

            self.mapa |= ((z >= 1 + 12 * i) & (z < 13 + 12 * i)) & ((y - 30) ** 2 + (x - 40) ** 2 < 18 ** 2)

    def corta(self, pede, **troca):
        return v.recortar_corpos({**self.inteiras, "vertebrae_body": self.mapa, **troca}, pede, self.SP)

    def test_cada_corpo_na_sua_vertebra_e_sem_o_arco(self):
        saida = self.corta(["T10:corpo", "T9:corpo", "T11"])
        self.assertEqual(set(saida), {"T10", "T9"})
        t10, t9 = (saida[c].cheia() for c in ("T10", "T9"))
        self.assertFalse((t10 & t9).any())
        self.assertFalse(t10[:, 49:].any(), "o arco posterior ficou de fora")
        self.assertEqual((np.flatnonzero(t10.any((1, 2)))[[0, -1]]).tolist(), [13, 24])
        self.assertGreater((t10 & self.inteiras["vertebrae_T10"]).sum(), .97 * (self.mapa & self.inteiras["vertebrae_T10"]).sum())

    def test_sem_mapa_ou_sem_corpo_reconhecido_nao_devolve_nada(self):
        self.assertEqual(v.recortar_corpos(self.inteiras, ["T10:corpo"], self.SP), {})
        self.assertEqual(self.corta(["T10"]), {})
        self.assertEqual(self.corta(["L3:corpo"]), {})
        migalha = np.zeros_like(self.mapa); migalha[16:18, 30:33, 40:43] = True
        self.assertEqual(self.corta(["T10:corpo"], vertebrae_body=migalha), {})

    def test_solto_e_furo(self):
        mapa = self.mapa.copy(); mapa[18:20, 28:31, 38:42] = False; mapa[15:17, 60:63, 38:42] = True
        t10 = self.corta(["T10:corpo"], vertebrae_body=mapa)["T10"].cheia()
        self.assertTrue(t10[18:20, 28:31, 38:42].all())
        self.assertFalse(t10[15:17, 60:63].any())


class Entrega(unittest.TestCase):
    def test_marcada_so_com_o_corpo(self):
        for com_mapa in (True, False):
            with self.subTest(com_mapa=com_mapa), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                series(root / "tc")
                from test_hn_study_protocol import cube
                forma = cube(5, 20, 20).shape
                z, y, x = np.ogrid[:forma[0], :forma[1], :forma[2]]
                meio, passo = forma[1] // 2, max(forma[0] // 3, 2)
                inteira = lambda i: (z >= i * passo) & (z < (i + 1) * passo) & (abs(y - meio) < 9) & (abs(x - meio) < 6)
                mapas = {"total_v3": {"vertebrae_" + n: inteira(i) for i, n in enumerate(("T12", "T11", "T10"))}}
                if com_mapa:
                    mapas["vertebrae_body"] = {"vertebrae_body": (abs(y - (meio - 4)) < 5) & (abs(x - meio) < 6) & (z < 3 * passo)}
                saida = OUTPUT.Saida(E, root / "tc", root, "RS_RadAI_20200101_12345678.dcm", tasks=list(mapas),
                                     versao="teste", suavizar_mm=0, modalidade="CT")
                res = saida.full_e_oar(mapas, modo="perso", protocolos=["coluna"], prv_da=False, vertebras_alvo=("T10", "T11:corpo"))
                ds = pydicom.dcmread(res["entregue"])
                nome = {r.ROINumber: r.ROIName for r in ds.StructureSetROISequence}
                cor = {nome[c.ReferencedROINumber]: tuple(int(i) for i in c.ROIDisplayColor) for c in ds.ROIContourSequence}
                saiu, nao = ("VB_T11_ai", "Vertebrae_T11_ai")[::1 if com_mapa else -1]
                self.assertIn(saiu, cor)
                self.assertNotIn(nao, cor)
                self.assertTrue({"Vertebrae_T10_ai", "Vertebrae_T12_ai"} <= set(cor))
                self.assertEqual(cor[saiu], v.VERMELHOS[1])
                self.assertIn("sem os elementos posteriores" if com_mapa else "saiu inteira", " | ".join(getattr(o, "ROIObservationDescription", "") for o in ds.RTROIObservationsSequence))

    def test_cada_vertebra_na_sua_roi_e_a_marcada_em_vermelho(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            series(root / "tc")
            forma = None
            from test_hn_study_protocol import cube
            forma = cube(5, 20, 20).shape
            z, y, x = np.ogrid[:forma[0], :forma[1], :forma[2]]
            def bloco(a, b):
                return (z >= a) & (z < b) & (abs(y - forma[1] // 2) < 7) & (abs(x - forma[2] // 2) < 7)
            passo = max(forma[0] // 4, 2)
            mapas = {"total_v3": {"vertebrae_" + n: bloco(i * passo, (i + 1) * passo) for i, n in enumerate(("L1", "T12", "T11", "T10"))}}
            saida = OUTPUT.Saida(E, root / "tc", root, "RS_RadAI_20200101_12345678.dcm", tasks=["total_v3"],
                                 versao="teste", suavizar_mm=0, modalidade="CT")
            res = saida.full_e_oar(mapas, modo="perso", protocolos=["coluna"], prv_da=False, vertebras_alvo=("T9", "T11", "T12"))

            self.assertEqual(res["rois_sem_contorno"], ["vertebrae_T9"])
            ds = pydicom.dcmread(res["entregue"])
            nome = {r.ROINumber: r.ROIName for r in ds.StructureSetROISequence}
            cor = {nome[c.ReferencedROINumber]: tuple(int(i) for i in c.ROIDisplayColor) for c in ds.ROIContourSequence}
            cortes = {nome[c.ReferencedROINumber]: {round(float(k.ContourData[2]), 2) for k in c.ContourSequence}
                      for c in ds.ROIContourSequence if "ContourSequence" in c}
            self.assertEqual(set(cortes), {"Vertebrae_%s_ai" % c for c in ("L1", "T10", "T11", "T12")})
            self.assertEqual(cor, {"Vertebrae_T11_ai": v.VERMELHOS[1], "Vertebrae_T12_ai": v.VERMELHOS[2],
                                   "Vertebrae_T10_ai": v.cores(())["vertebrae_T10"], "Vertebrae_L1_ai": v.cores(())["vertebrae_L1"]})

            self.assertEqual({len(c) for c in cortes.values()}, {passo})
            self.assertEqual(len(set().union(*cortes.values())), 4 * passo)
            nota = {nome[r.ReferencedROINumber]: str(getattr(r, "ROIObservationDescription", "")) for r in ds.RTROIObservationsSequence}
            self.assertIn("alvo", nota["Vertebrae_T11_ai"])
            self.assertNotIn("alvo", nota["Vertebrae_T10_ai"])

            res = OUTPUT.Saida(E, root / "tc", root, "RS_RadAI_20200101_87654321.dcm", tasks=["total_v3"], versao="teste",
                               suavizar_mm=0, modalidade="CT").full_e_oar(mapas, modo="perso", protocolos=["coluna"], prv_da=False)
            ds = pydicom.dcmread(res["entregue"])
            self.assertEqual({r.ROIName for r in ds.StructureSetROISequence}, set(cortes))
            self.assertEqual({tuple(int(i) for i in c.ROIDisplayColor) for c in ds.ROIContourSequence}, set(v.OSSO))
            self.assertEqual(res["rois_sem_contorno"], [])

            proprio = {"id": "meu", "nome": "Meu", "modalidade": "CT", "estruturas": ["Vertebrae_T10_ai", "Vertebrae_L1_ai"], "merges": []}
            res = OUTPUT.Saida(E, root / "tc", root, "RS_RadAI_20200101_11112222.dcm", tasks=["total_v3"], versao="teste",
                               suavizar_mm=0, modalidade="CT").full_e_oar(mapas, modo="perso", protocolo=proprio, prv_da=False)
            ds = pydicom.dcmread(res["entregue"])
            self.assertEqual({r.ROIName for r in ds.StructureSetROISequence}, {"Vertebrae_T10_ai", "Vertebrae_L1_ai"})
            with patch.object(batch, "protocolo_proprio_da_escolha", return_value=proprio):
                previa = batch.previa_da_entrega(pedido(protocolos=[], protocolo_proprio="meu"))
            self.assertEqual({x["nome"] for x in previa["oar"]["estruturas"]}, {"Vertebrae_T10_ai", "Vertebrae_L1_ai"})


class SoAsMarcadas(unittest.TestCase):
    """No protocolo próprio, o arquivo traz só as vértebras marcadas, e o resto do pedido inteiro."""
    COLUNA = dict(protocolos=[], personalizado_derivado=True, origem_personalizada={"protocolos": ["coluna"]},
                  tasks={"vertebrae_body": 1, "cranio_ct": 1}, tasks_marcadas=["cranio_ct"])
    DO_ZERO = dict(protocolos=[], personalizado_derivado=True, origem_personalizada={},
                   tasks={"vertebrae_body": 1}, tasks_marcadas=["vertebrae_body"])
    MARCA = dict(vertebras_alvo=["T10", "L1:corpo"], vertebras_so_marcadas=True)

    def nomes(self, **k):
        return {x["nome"] for x in batch.previa_da_entrega(pedido(**k))["oar"]["estruturas"]}

    @staticmethod
    def vertebras(nomes):
        return {n for n in nomes if n.startswith(("Vertebrae_", "vertebrae_", "VB", "Sacrum"))}

    def test_escolha_vale_no_proprio_e_so_nele(self):
        for base in (self.COLUNA, self.DO_ZERO, dict(protocolos=[], protocolo_proprio="meu")):
            e = batch.escolha_da_serie(pedido(**{**base, **self.MARCA}))
            self.assertEqual((e["vertebras_alvo"], e["vertebras_so_marcadas"]), (("T10", "L1:corpo"), True))
            self.assertEqual(e["tasks"]["vertebrae_body"], 1)

        for base in ({}, dict(modo="auto"), dict(protocolos=["abdome"])):
            self.assertFalse(batch.escolha_da_serie(pedido(**{**base, **self.MARCA}))["vertebras_so_marcadas"])
        self.assertFalse(batch.escolha_da_serie(pedido(**self.DO_ZERO, vertebras_so_marcadas=True))["vertebras_so_marcadas"])

    def test_pedido_antigo_sai_como_antes(self):
        antigo = pedido(**self.COLUNA, vertebras_alvo=["T10"])
        self.assertFalse(batch.escolha_da_serie(antigo)["vertebras_so_marcadas"])
        self.assertEqual(self.vertebras(self.nomes(**self.COLUNA, vertebras_alvo=["T10"])),
                         self.vertebras(self.nomes(**self.COLUNA)))
        self.assertEqual(batch.escolha_da_serie(pedido(**self.DO_ZERO, vertebras_alvo=["T10"]))["vertebras_alvo"], ())

    def test_previa_so_com_as_marcadas_e_o_resto(self):
        for base in (self.COLUNA, self.DO_ZERO):
            sem, com = self.nomes(**base), self.nomes(**base, **self.MARCA)
            self.assertEqual(self.vertebras(com), {"Vertebrae_T10_ai", "VB_L1_ai"})
            self.assertEqual(sem - self.vertebras(sem), com - self.vertebras(com), "o resto do pedido não muda")
        self.assertIn("SpinalCord_ai", com)
        self.assertTrue({"Brain_ai", "Brainstem_ai"} <= self.nomes(**self.COLUNA, **self.MARCA))
        self.assertNotIn("Brain_ai", self.nomes())
        self.assertEqual(self.vertebras(self.nomes(**self.COLUNA, **self.MARCA, oar_fora=["vertebral_body_L1"])), {"Vertebrae_T10_ai"})
        rm = dict(modalidade="MR", protocolos=[], personalizado_derivado=True, origem_personalizada={"protocolos": ["coluna_rm"]})
        self.assertEqual(self.vertebras(self.nomes(**rm, vertebras_alvo=["L4", "S"], vertebras_so_marcadas=True)),
                         {"Vertebrae_L4_ai", "Sacrum_ai"})
        proprio = {"id": "meu", "nome": "Meu", "modalidade": "CT", "merges": [],
                   "estruturas": ["Vertebrae_T9_ai", "Vertebrae_T10_ai", "SpinalCord_ai"]}
        with patch.object(batch, "protocolo_proprio_da_escolha", return_value=proprio):
            meu = dict(protocolos=[], protocolo_proprio="meu")
            self.assertEqual(self.nomes(**meu), {"Vertebrae_T9_ai", "Vertebrae_T10_ai", "SpinalCord_ai"})
            self.assertEqual(self.nomes(**meu, **self.MARCA), {"Vertebrae_T10_ai", "VB_L1_ai", "SpinalCord_ai"})

    def test_passa_pela_fila_e_pelo_arquivo_dela(self):
        s, = batch._com_escolhas_da_tela({"series": [pedido(**self.COLUNA, **self.MARCA)]})
        self.assertEqual((s["vertebras_alvo"], s["vertebras_so_marcadas"]), (["T10", "L1:corpo"], True))
        guardado = fila._ao_arquivo({"carga": s})["escolha"]
        relido = batch.escolha_da_serie(dict(guardado, origem_personalizada=s["origem_personalizada"]))
        self.assertEqual((relido["vertebras_alvo"], relido["vertebras_so_marcadas"]), (("T10", "L1:corpo"), True))
        self.assertNotEqual(*(fila._projecao_da_escolha(dict(s, vertebras_so_marcadas=x)) for x in (True, False)))
        for outro in ({}, dict(modo="auto")):
            s, = batch._com_escolhas_da_tela({"series": [pedido(**{**outro, **self.MARCA})]})
            self.assertNotIn("vertebras_so_marcadas", s)

    def test_o_arquivo_so_tem_as_marcadas(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            series(root / "tc")
            z, y, x = np.ogrid[:16, :64, :64]
            inteira = lambda i: (z >= i * 4) & (z < (i + 1) * 4) & (abs(y - 32) < 9) & (abs(x - 32) < 6)
            mapas = {"total_v3": {"vertebrae_" + n: inteira(i) for i, n in enumerate(("L1", "T12", "T11", "T10"))}}
            mapas["total_v3"]["spinal_cord"] = (abs(y - 44) < 3) & (abs(x - 32) < 3) & (z < 16)
            mapas["vertebrae_body"] = {"vertebrae_body": (abs(y - 28) < 5) & (abs(x - 32) < 6) & (z < 16)}
            encefalo = {"orgaos": {"brain_brainstem": (z >= 6) & (abs(y - 14) < 5) & (abs(x - 14) < 5)}, "origem": {"brain_brainstem": "cranio_ct"}}
            meu = {"id": "meu", "nome": "Meu", "modalidade": "CT", "estruturas": ["Vertebrae_T11_ai", "SpinalCord_ai"],
                   "merges": [{"nome": "Alvo", "de": ["Vertebrae_T11_ai", "Vertebrae_T12_ai"]}]}

            def rodar(n, **k):
                res = OUTPUT.Saida(E, root / "tc", root, "RS_RadAI_20200101_%08d.dcm" % n, tasks=list(mapas), versao="teste",
                                   suavizar_mm=0, modalidade="CT").full_e_oar(mapas, modo="perso", prv_da=False, **k)
                ds = pydicom.dcmread(res["entregue"])
                nome = {r.ROINumber: r.ROIName for r in ds.StructureSetROISequence}
                return res, {nome[c.ReferencedROINumber]: tuple(int(i) for i in c.ROIDisplayColor) for c in ds.ROIContourSequence}

            marca = dict(vertebras_alvo=("T10", "L1:corpo", "T9"), vertebras_so_marcadas=True)
            coluna = dict(protocolos=["coluna"], tasks_marcadas=["cranio_ct"], extras=encefalo)
            so = {"Vertebrae_T10_ai", "VB_L1_ai"}
            res, cor = rodar(1, **coluna, **marca)
            self.assertEqual(self.vertebras(cor), so)
            self.assertIn("SpinalCord_ai", cor)
            self.assertTrue([n for n in cor if n.startswith("Brain")], cor)
            self.assertEqual((cor["Vertebrae_T10_ai"], cor["VB_L1_ai"]), v.VERMELHOS[1:3])
            self.assertEqual(res["rois_sem_contorno"], ["vertebrae_T9"], "a marcada que a TC não tem é avisada")

            zero = dict(tasks_marcadas=["vertebrae_body"], tasks_explicitas=["vertebrae_body"])
            _, antes = rodar(2, **zero)
            res, cor = rodar(3, **zero, **marca)
            self.assertFalse(so & set(antes))
            self.assertEqual(self.vertebras(cor), so)
            self.assertEqual(set(antes) - self.vertebras(antes), set(cor) - self.vertebras(cor))
            self.assertEqual(res["rois_sem_contorno"], ["vertebrae_T9"])

            _, cor = rodar(4, protocolo=meu, **marca)
            self.assertEqual(set(cor), so | {"SpinalCord_ai", "Alvo_ai"} if "Alvo_ai" in cor else so | {"SpinalCord_ai", "Alvo"})

            res, _ = rodar(5, **coluna, **marca, anatomia_geral_full=True)
            full = {r.ROIName for r in pydicom.dcmread(res["full"]).StructureSetROISequence}
            self.assertTrue({"Vertebrae_T11_ai", "Vertebrae_T12_ai"} <= full, full)


if __name__ == "__main__":
    unittest.main()
