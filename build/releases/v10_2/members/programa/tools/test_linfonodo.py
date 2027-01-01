"""Linfonodo perto de vaso e fora das drenagens: os nomes, a conta com formas de resultado conhecido e a sessão do editor."""
from pathlib import Path
import os
import sys
import tempfile
import unittest

sys.stdout.reconfigure(encoding="utf-8")
sys.path[:0] = [str(Path(__file__).resolve().parents[1] / "app"), str(Path(__file__).resolve().parent)]
import _cleanup

os.environ.setdefault("RADAI_CALIB_DIR", _cleanup.temporaria("radai_linfonodo_calib_"))
import numpy as np
import pydicom
from scipy.ndimage import binary_dilation

import radai_contour_edit as nucleo
import radai_linfonodo as conta
from test_copiar_contorno import RETA, giro, serie, sessao

LINFONODOS = """GTVn GTVn1 gtvn_2 GTV_N GTV-N1 GTVnd GTVln GTVn_L iGTVn 1_GTVn LN1 ln_03 LINFONODO_1 LymphNode1 lymph_nodes
LN LNs LN_D LN_1_R LN_4R LK1 ADP_2 LN_PET LN_Suspect_ai
LN suspeito D|LN metastático|LN verdächtig|suspicious LN|LN 転移|Linfonodo suspeito nível II D|Linfonodo PET da cadeia ilíaca
Linfonodo pélvico D|Gânglio 2|Lymph node|Ganglio linfático|nodo linfático|Lymphknoten links|Ganglion|Nœud lymphatique|Adénopathie
Linfonodi|WĘZŁY CHŁONNE|węzeł 1|リンパ節1|ﾘﾝﾊﾟ節|淋巴结|淋巴結2|عقدة لمفية|العقد اللمفاوية|عُقدة ليمفاوية|림프절 1|임파선|লিম্ফ নোড ১|লসিকা গ্রন্থি"""
VASOS = """A_Iliac_L_ai V_Iliac_R A_Aorta_ai V_Venacava_I_ai GreatArteries_ai GreatVeins_ai A_Femoral_L V_Jugular_L_ai IVC
Artéria ilíaca externa D|ilíaca externa direita|Veia femoral|Veia cava inferior|External iliac vein|Vasos ilíacos|vena cava|Vene links|Blutgefäße
Artère iliaque|Veine cave|Vasi iliaci|Tętnica biodrowa|Żyła biodrowa|右外腸骨動脈|下大静脈|髂外动脉|الشريان الحرقفي|الوريد الأجوف|외장골정맥|ইলিয়াক ধমনী|মহাশিরা"""
DRENAGENS = """LN_IliacExt_R_ai LN_Presacral_ai LNL_PELVIS_ai LNL_PELVIS_F_ai PELVIS_UNION_ai PelvisUnion_M_ai RECTUM_UNION_ai Mesorectum_ai BED_UNION_ai
ProstateBed_ai Lvl_II_L_ai LNL_BREAST_R_ai LN_Ax_L1_R_ai LN_Ax_L4_L_ai LN_IMN_L_ai CTV CTV_50 CTVn iCTV CTV_linfonodo LN_II_R LN_Obturator_R CTV_LN_PET
Drenagem pélvica|Cadeia ilíaca externa D|Níveis linfonodais|Aires ganglionnaires pelviennes|Lymphknotenkette|Obszary węzłowe chłonne węzeł|リンパ節領域|淋巴引流区|مناطق العقد اللمفاوية|림프절 영역|Nível II E"""
NADA = """PTV PTVn1 PTV_linfonodo PTV_LN_suspeito LK PET_40 Metastase GTV GTVp GTV_novo ITVn PRV_DA_ai Corpo-CTV Bexiga-GTVn Ring_GTVn GTVn+5 Ganglia_Basal AV_node
Bladder_ai ProstateSV_ai UterusRef_ai IliacCrest_L_ai Musc_Iliopsoas_L lung_nodules_ai V_Seminais SeminalVes_ai CaudaEquina_ai Ventricles_ai Estrutura
Gânglios da base|Basalganglien|Ganglions de la base|Zwoje podstawy|大脳基底核|العقد القاعدية|기저핵|Gânglio trigeminal|Nódulo pulmonar|Crista ilíaca D|Osso ilíaco|Vaso deferente"""


def nomes(texto):
    linhas = texto.split("\n")
    return [n for linha in linhas for n in (linha.split("|") if "|" in linha else linha.split())]


class Nomes(unittest.TestCase):
    def test_linfonodo_vaso_drenagem_e_o_que_nao_conta(self):
        for quer, lista in (("no", LINFONODOS), ("vaso", VASOS), ("drenagem", DRENAGENS), ("", NADA)):
            for nome in nomes(lista):
                with self.subTest(nome=nome):
                    self.assertEqual(conta.papel(nome), quer)
        self.assertEqual([conta.papel(n) for n in ("", None, "???")], ["", "", ""])

    def test_com_nome_da_clinica_vale_o_de_fabrica(self):
        self.assertEqual(conta.papel("Linfonodos ext D"), "no")
        self.assertEqual(conta.papel("Linfonodos ext D", "LN_IliacExt_R_ai"), "drenagem")
        self.assertEqual(conta.papel("Ext D", "A_Iliac_R_ai"), "vaso")


def cena(vao, px=1., dz=1., menor=0):
    """Esfera e tubo no mesmo corte, com vao pixels vazios entre os dois: a distância de face a face é vao * px.
    menor tira essa quantidade de pixels do raio em cada corte da esfera."""
    alto = 2 * int(np.ceil(20 / dz)) + 1
    z, y, x = np.ogrid[:alto, :41, :81]
    raio = np.sqrt(np.maximum(0, 6.5 ** 2 - ((z - alto // 2) * dz / px) ** 2)) - menor
    no = ((y - 20) ** 2 + (x - 14) ** 2 <= raio ** 2) & (raio > 0)
    tubo = np.broadcast_to((y - 20) ** 2 + (x - 26 - vao) ** 2 <= 5.5 ** 2, no.shape)
    return no, tubo, (dz, px, px)


def conferir(no, vaso, drenagem, espaco):
    return conta.conferir(no, [("vaso", vaso)], [("ctv", drenagem)], espaco)


def distancia(a, b, espaco):
    """A mesma distância por força bruta: em cada eixo, o vão entre as faces dos dois voxels mais próximos."""
    a, b = np.argwhere(a), np.argwhere(b)
    vao = np.maximum(np.abs(a[:, None] - b[None]) - 1, 0) * np.asarray(espaco)
    return float(np.sqrt((vao ** 2).sum(2)).min())


class Conta(unittest.TestCase):
    def test_a_distancia_e_de_face_a_face_e_o_limite_e_um_centimetro(self):
        for dz in (1., 3., 5.):
            for vao, px, mm in ((0, 1., 0), (4, 1., 4), (10, .99, 9.9), (10, 1., 10), (10, 1.01, None), (20, 1., None)):
                with self.subTest(corte=dz, mm=vao * px):
                    no, tubo, espaco = cena(vao, px, dz)
                    r = conferir(no, tubo, np.zeros_like(no), espaco)
                    if mm is None:
                        self.assertEqual(r, [])
                    else:
                        self.assertAlmostEqual(r[0]["mm"], mm, 6)
                        self.assertAlmostEqual(r[0]["ml"], no.sum() * dz * px * px / 1000, 9)
                        self.assertEqual((r[0]["parte"], r[0]["vaso"], r[0]["drenagem"]), (1.0, "vaso", None))

    def test_a_distancia_entre_cortes_usa_a_espessura(self):
        no, _tubo, espaco = cena(0, 1., 3.)
        topo = int(np.flatnonzero(no.any((1, 2)))[-1])
        for vazios, mm in ((0, 0), (3, 9), (4, None)):
            vaso = np.zeros_like(no)
            vaso[topo + 1 + vazios:, 18:23, 12:17] = True
            r = conferir(no, vaso, np.zeros_like(no), espaco)
            self.assertEqual([i["mm"] for i in r], [] if mm is None else [mm])

    def test_a_distancia_confere_com_a_forca_bruta(self):
        sorte = np.random.default_rng(5)
        medidas = 0
        for _ in range(60):
            espaco = tuple(sorte.uniform(.7, 4, 3))
            no, vaso = np.zeros((2, 14, 24, 24), bool)
            z, y, x = sorte.integers(1, [10, 18, 18])
            no[z:z + 3, y:y + 4, x:x + 4] = True
            vaso[tuple(sorte.integers(0, [14, 24, 24], (6, 3)).T)] = True
            vaso &= ~no
            certo = distancia(no, vaso, espaco)
            r = conferir(no, vaso, np.zeros_like(no), espaco)
            self.assertEqual(bool(r), certo <= 10)
            if r:
                medidas += 1
                self.assertAlmostEqual(r[0]["mm"], certo, 6)
        self.assertGreater(medidas, 30)

    def test_dentro_e_na_borda_nao_avisa(self):
        for dz in (1., 3., 5.):
            no, tubo, espaco = cena(4, .98, dz)
            for titulo, drenagem in (("folga", binary_dilation(no, np.ones((3, 5, 5)))), ("a mesma borda", no),
                                     ("um pixel fora em toda a volta", cena(4, .98, dz, 1)[0])):
                with self.subTest(corte=dz, drenagem=titulo):
                    self.assertEqual(conferir(no, tubo, drenagem, espaco), [])
            for passo in ((0, 0, 1), (0, 1, 0), (0, -1, -1)):
                self.assertEqual(conferir(no, tubo, np.roll(no, passo, (0, 1, 2)), espaco), [])

    def test_metade_fora_diz_quanto_e_onde(self):
        no, tubo, espaco = cena(4, 1., 3.)
        drenagem = np.zeros_like(no)
        drenagem[:, :, :14] = True
        fora = no & ~drenagem
        r, = conferir(no, tubo, drenagem, espaco)
        self.assertAlmostEqual(r["ml"], fora.sum() * 3 / 1000, 9)
        self.assertAlmostEqual(r["parte"], fora.sum() / no.sum(), 9)
        self.assertEqual(r["drenagem"], "ctv")
        z = no.shape[0] // 2
        self.assertEqual(r["centro"][0], z)
        np.testing.assert_allclose(r["centro"][1:], np.argwhere(fora[z]).mean(0))

    def test_um_corte_inteiro_fora_avisa(self):
        no, tubo, espaco = cena(4, 1., 3.)
        topo = int(np.flatnonzero(no.any((1, 2)))[-1])
        drenagem = binary_dilation(no, conta.UM_PIXEL)
        drenagem[topo] = False
        r, = conferir(no, tubo, drenagem, espaco)
        self.assertEqual((round(r["centro"][0]), round(r["ml"], 6)), (topo, round(no[topo].sum() * 3 / 1000, 6)))

    def test_tremor_do_desenho_nao_avisa_e_tres_milimetros_avisam(self):
        """Contorno desenhado duas vezes, com até meio pixel de tremor; depois, o linfonodo passa 1 e 3 mm da drenagem."""
        from skimage.draw import polygon2mask
        sorte = np.random.default_rng(11)

        def disco(raio, cx=40.):
            t = np.linspace(0, 2 * np.pi, 64, endpoint=False)
            r = raio + np.convolve(sorte.uniform(-.5, .5, 64), np.ones(5) / 5, "same")
            return polygon2mask((81, 81), np.column_stack((40 + r * np.sin(t), cx + r * np.cos(t))))

        for px in (.78, 1.27):
            vaso = np.zeros((9, 81, 81), bool)
            vaso[:, 36:45, 40 + int(12 / px):] = True
            for passa, avisa in ((0, False), (1, False), (3, True)):
                no, drenagem = np.zeros((2, 9, 81, 81), bool)
                for z in range(2, 7):
                    no[z], drenagem[z] = disco(6 / px), disco(6 / px, 40 - passa / px)
                with self.subTest(pixel=px, passa=passa):
                    self.assertEqual(bool(conferir(no, vaso, drenagem, (3., px, px))), avisa)

    def test_dois_linfonodos_na_mesma_estrutura(self):
        no, tubo, espaco = cena(4, 1., 3.)
        dois, a, v = [np.concatenate((m, np.zeros_like(no)), 2) for m in (no, tubo, np.zeros_like(tubo))]
        dois |= np.roll(dois, 81, 2)
        v |= np.roll(a, 81 - 2, 2)
        um = np.zeros_like(dois)
        um[:, :, :81] = True
        vasos = [("A", a), ("V", v)]
        r, = conta.conferir(dois, vasos, [("ctv", um)], espaco)
        self.assertEqual((r["vaso"], r["mm"], r["parte"]), ("V", 2, 1))
        self.assertEqual([(i["vaso"], i["mm"]) for i in conta.conferir(dois, vasos, [("ctv", ~dois)], espaco)], [("A", 4), ("V", 2)])

    def test_sem_vaso_ou_sem_drenagem_nao_ha_o_que_conferir(self):
        no, tubo, espaco = cena(0)
        self.assertEqual(conta.conferir(no, [], [("ctv", ~no)], espaco), [])
        self.assertEqual(conta.conferir(no, [("v", tubo)], [], espaco), [])
        self.assertEqual(conferir(np.zeros_like(no), tubo, np.zeros_like(no), espaco), [])


def montar(s, estruturas):
    """Troca as estruturas de uma sessão pelas da lista; devolve o número de cada uma."""
    for tabela in (s.rois, s.masks, s.dirty, s.prepared, s.roi_geo):
        tabela.clear()
    for nome, mascara in estruturas.items():
        s.new_roi(nome, [255, 60, 60])
        n = max(s.rois)
        s.mask(n)[:] = mascara
        s.bump(n)
    s.undo_stack.clear()
    return {r["name"]: r["id"] for r in s.state()["rois"]}


def pelve(px=1., dz=3.):
    """Esfera a 4 mm do tubo, com a metade de lá fora da drenagem, e um segundo linfonodo todo dentro."""
    no, tubo, espaco = cena(4, px, dz)
    drenagem = np.zeros_like(no)
    drenagem[2:-2, :, 2:14] = True
    dentro = np.zeros_like(no)
    dentro[3:5, 4:9, 4:9] = True
    return dict(GTVn1=no, GTVn2=dentro, A_Iliac_R_ai=tubo, LNL_PELVIS_ai=drenagem, Bladder_ai=no), espaco


class Editor(unittest.TestCase):
    def aberta(self, direcao=RETA, **outras):
        estruturas, espaco = pelve()
        s = sessao(estruturas["GTVn1"].shape, espaco, direcao)
        return s, montar(s, dict(estruturas, **outras))

    def test_o_papel_de_cada_estrutura_vai_no_estado(self):
        s, n = self.aberta()
        self.assertEqual({r["name"]: r["role"] for r in s.state()["rois"]},
                         dict(GTVn1="no", GTVn2="no", A_Iliac_R_ai="vaso", LNL_PELVIS_ai="drenagem", Bladder_ai=""))
        s.rename(n["Bladder_ai"], "Linfonodo")
        self.assertEqual(s.state()["rois"][-1]["role"], "no")

    def test_a_serie_obliqua_da_a_mesma_conta_e_o_ponto_certo(self):
        estruturas, espaco = pelve()
        fora = estruturas["GTVn1"] & ~estruturas["LNL_PELVIS_ai"]
        z = int(fora.sum((1, 2)).argmax())
        voxel = np.array([z, *np.argwhere(fora[z]).mean(0)])
        for direcao in (RETA, giro(25), giro(20, 12)):
            s, n = self.aberta(direcao)
            r = s.nodes()
            self.assertTrue(r["checked"])
            item, = r["nodes"]
            self.assertEqual((item["roi"], item["vessel"], item["drainage"]), (n["GTVn1"], n["A_Iliac_R_ai"], n["LNL_PELVIS_ai"]))
            self.assertAlmostEqual(item["mm"], 4, 6)
            self.assertAlmostEqual(item["ml"], fora.sum() * 3 / 1000, 9)
            volta = np.linalg.inv(direcao) @ (np.array(item["center_lps"]) - s.geo["origin"]) / np.array(espaco[::-1])
            np.testing.assert_allclose(volta[::-1], voxel, atol=1e-9)

    def test_o_recorte_guardado_em_bits_e_igual_a_mascara(self):
        s, n = self.aberta()
        sorte = np.random.default_rng(2)
        for numero in n.values():
            inteira = s.mask(numero).copy()
            caixa = tuple(slice(int(v.min()), int(v.max()) + 1) for v in np.nonzero(inteira))
            self.assertEqual(s._bounds(numero), caixa)
            s.dirty.discard(numero)
            s.prepare_roi(numero)
            s.masks.pop(numero)
            self.assertEqual(s._bounds(numero), caixa)
            for _ in range(30):
                a, b = np.sort(sorte.integers(0, np.array(inteira.shape) + 1, (2, 3)), axis=0)
                janela = tuple(slice(int(i), int(j)) for i, j in zip(a, b))
                np.testing.assert_array_equal(s._cut(numero, janela), inteira[janela])
            self.assertNotIn(numero, s.masks)

    def test_corrigir_a_drenagem_apaga_o_aviso(self):
        s, n = self.aberta()
        self.assertEqual(len(s.nodes()["nodes"]), 1)
        s.mask(n["LNL_PELVIS_ai"])[s.mask(n["GTVn1"])] = True
        s.bump(n["LNL_PELVIS_ai"])
        self.assertEqual(s.nodes()["nodes"], [])

    def test_os_niveis_da_mama_contam_como_cobertura_tambem_com_outro_nome(self):
        import radai_axila
        for chave in radai_axila.chaves():
            for nome, descricao in ((chave + "_ai", ""), ("Axila da clinica", radai_axila.descricao(chave, ["O ombro está cortado."]))):
                s, n = self.aberta()
                roi = s.rois[n["LNL_PELVIS_ai"]]
                roi["name"], roi["original"] = nome, {"ROIDescription": descricao}
                self.assertEqual(s._role(n["LNL_PELVIS_ai"]), "drenagem", (chave, nome))
        self.assertEqual(len(s.nodes()["nodes"]), 1, "o que está fora do nível continua com aviso")

    def test_sem_vaso_ou_sem_drenagem_diz_que_nao_conferiu(self):
        for vazias, conferiu in ((("A_Iliac_R_ai",), False), (("LNL_PELVIS_ai",), False), (("GTVn1", "GTVn2"), True)):
            s, n = self.aberta()
            for nome in vazias:
                s.mask(n[nome])[:] = False
                s.bump(n[nome])
            r = s.nodes()
            self.assertEqual((r["checked"], r["nodes"]), (conferiu, []), vazias)


class Arquivo(unittest.TestCase):
    """RTSTRUCT gravado em disco e lido de novo, como na estação."""
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory(prefix="linfonodo_")
        cls.addClassCleanup(temp.cleanup)
        cls.pasta = Path(temp.name)
        estruturas, espaco = pelve()
        cls.uid, cls.arquivos = serie(cls.pasta, estruturas["GTVn1"].shape, espaco)
        s = nucleo.Session(cls.pasta, cls.uid, cls.arquivos)
        cls.n = montar(s, estruturas)
        cls.rs = cls.pasta / s.save()["basename"]

    def ler(self, ds=None):
        """O arquivo gravado, ou uma cópia mudada dele."""
        s = nucleo.Session(self.pasta, self.uid, self.arquivos)
        if ds is not None:
            outro = self.pasta / "RS_mudado.dcm"
            ds.save_as(outro)
            self.addCleanup(outro.unlink)
            s.rs_files = s._find_rs()
        s.import_rs(self.rs.name if ds is None else outro.name)
        return s

    def test_ao_abrir_o_arquivo(self):
        r = self.ler().nodes()
        self.assertEqual([(i["roi"], round(i["mm"], 6)) for i in r["nodes"]], [(self.n["GTVn1"], 4)])

    def test_nome_da_clinica_com_o_de_fabrica_na_descricao(self):
        ds = pydicom.dcmread(self.rs)
        for r in ds.StructureSetROISequence:
            if str(r.ROIName) != "GTVn1":
                r.ROIDescription = "%s - sugestao IA nao aprovada" % r.ROIName
                r.ROIName = {"LNL_PELVIS_ai": "Linfonodos pelvicos", "A_Iliac_R_ai": "Ext D"}.get(str(r.ROIName), str(r.ROIName))
        s = self.ler(ds)
        self.assertEqual({r["name"]: r["role"] for r in s.state()["rois"]}["Linfonodos pelvicos"], "drenagem")
        self.assertEqual([(i["roi"], i["vessel"]) for i in s.nodes()["nodes"]], [(self.n["GTVn1"], self.n["A_Iliac_R_ai"])])
        s.rename(self.n["LNL_PELVIS_ai"], "GTVn3")
        self.assertEqual(s.state()["rois"][3]["role"], "no")

    def fora_da_grade(self, *numeros):
        """O arquivo com os contornos destas estruturas entre dois cortes, onde o editor só os mostra."""
        ds = pydicom.dcmread(self.rs)
        for rc in ds.ROIContourSequence:
            if int(rc.ReferencedROINumber) in numeros:
                for c in rc.ContourSequence:
                    c.ContourData = [float(v) + (1.4 if i % 3 == 2 else 0) for i, v in enumerate(c.ContourData)]
        return ds

    def test_drenagem_que_a_grade_nao_le_nao_vira_aviso(self):
        r = self.ler(self.fora_da_grade(self.n["LNL_PELVIS_ai"])).nodes()
        self.assertEqual((r["checked"], r["nodes"]), (False, []))

    def test_vaso_que_a_grade_nao_le_nao_cala_o_aviso_dos_outros(self):
        s = self.ler(self.fora_da_grade(self.n["A_Iliac_R_ai"]))
        self.assertEqual((s.nodes()["checked"], s.nodes()["nodes"]), (False, []))
        s.new_roi("V_Iliac_R_ai", [0, 0, 255])
        s.mask(max(s.rois))[:] = pelve()[0]["A_Iliac_R_ai"]
        s.bump(max(s.rois))
        r = s.nodes()
        self.assertEqual((r["checked"], [(i["roi"], i["vessel"]) for i in r["nodes"]]), (False, [(self.n["GTVn1"], max(s.rois))]))

    def test_a_chamada_da_tela(self):
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        import radai_contour_edit_api
        import radai_thumbnail
        app = FastAPI()
        radai_contour_edit_api.montar(app)
        c = TestClient(app)
        aberta = c.post("/api/contour-edit/open", json=dict(b=radai_thumbnail.bilhete(str(self.pasta), self.uid), rs=self.rs.name)).json()
        self.addCleanup(nucleo.close_session, aberta["session"])
        base = dict(s=aberta["session"], csrf=aberta["csrf"], revision=aberta["revision"])
        r = c.post("/api/contour-edit/nodes", json=base)
        self.assertEqual((r.status_code, [i["roi"] for i in r.json()["nodes"]], r.json()["revision"]), (200, [self.n["GTVn1"]], aberta["revision"]))
        self.assertEqual(c.post("/api/contour-edit/nodes", json=dict(base, revision=99)).status_code, 409)
        self.assertEqual(c.post("/api/contour-edit/nodes", json=dict(base, csrf="x")).status_code, 403)


if __name__ == "__main__":
    unittest.main()
