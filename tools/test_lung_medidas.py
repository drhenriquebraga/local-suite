"""Medida de cada nódulo pulmonar: eixos, volume, lado, lobo, posição no pulmão e vasos próximos."""
from functools import lru_cache
import os
from pathlib import Path
import sys
import tempfile
import unittest

RAIZ = Path(__file__).resolve().parents[1]
_PERFIL = tempfile.TemporaryDirectory(prefix="radai_registro_test_", ignore_cleanup_errors=True)
for _k in ("LOCALAPPDATA", "APPDATA", "RADAI_TMP", "RADAI_CALIB_DIR", "RADAI_REGISTRO_DIR"):
    os.environ[_k] = str(Path(_PERFIL.name) / _k)
    Path(os.environ[_k]).mkdir()
os.environ.update(RADAI_URL_VERSOES="0", RADAI_NOTIFICACAO="0")
sys.path[:0] = [str(RAIZ / "app"), str(RAIZ / "tools")]
import numpy as np
import SimpleITK as sitk
import radai_lung_medidas as R

FORMA, SP = (64, 110, 160), np.array([3.0, 2.0, 2.0])
ORIGEM = np.array([-96.0, -110.0, -160.0])

GRANDE, OVAL = ((-40.0, 20.0, -75.0), (8.0, 8.0, 8.0)), ((30.0, -10.0, 60.0), (6.0, 6.0, 12.0))


@lru_cache(None)
def cena(nodulos=(GRANDE, OVAL), giro=(1, 0, 0, 0, 1, 0, 0, 0, 1)):
    """TC sintética com dois pulmões. `giro` é a direção da série: a anatomia fica no mesmo lugar do paciente."""
    d = np.array(giro, float).reshape(3, 3)

    qual = np.abs(d).argmax(0)
    sp, n = SP[::-1][qual], np.array(FORMA[::-1])[qual]
    origem = ORIGEM[::-1] + (np.array(FORMA[::-1]) - 1) * SP[::-1] / 2 - d @ ((n - 1) * sp / 2)
    q = np.stack(np.meshgrid(*[np.arange(k) for k in n[::-1]], indexing="ij"), -1)
    q = (origem + (q[..., ::-1] * sp) @ d.T)[..., ::-1].round(6)
    dentro = lambda c, r: (((q - np.array(c)) / np.array(r)) ** 2).sum(-1) < 1
    direito, esquerdo = dentro((0, 0, -70), (82, 70, 48)), dentro((0, 0, 70), (76, 66, 44))
    nod = np.zeros(q.shape[:3], bool)
    for c, r in nodulos:
        nod |= dentro(c, r)
    hu = np.where(dentro((0, 0, 0), (400, 100, 150)), 20, -1000).astype(np.int16)
    hu[direito | esquerdo] = -850
    hu[nod] = 40
    lobos = np.where(q[..., 0] > 20, np.where(direito, 1, 4), np.where(direito, 3, 5)) * (direito | esquerdo)
    lobos[direito & (q[..., 0] <= 20) & (q[..., 1] < -20)] = 2
    ref = sitk.GetImageFromArray(hu)
    ref.SetSpacing(sp.tolist())
    ref.SetOrigin(origem.tolist())
    ref.SetDirection(d.ravel().tolist())
    return ref, nod, direito | esquerdo, lobos.astype(np.uint8)[tuple(slice(p // 2, None, p) for p in R._passo(sp[::-1]))]


def _z(graus):
    c, s = np.cos(np.radians(graus)), np.sin(np.radians(graus))
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])


OBLIQUA = _z(20) @ np.array([[1, 0, 0], [0, np.cos(.3), -np.sin(.3)], [0, np.sin(.3), np.cos(.3)]])
GIROS = {
    "de bruços": np.diag([-1, -1, 1]), "pés primeiro": np.diag([-1, 1, -1]),
    "de bruços e pés primeiro": np.diag([1, -1, -1]), "girada 90": _z(90), "girada 180": _z(180), "girada 270": _z(270),
    "coronal": np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0]]), "sagital": np.array([[0, 0, 1], [1, 0, 0], [0, 1, 0]]),
    "oblíqua": OBLIQUA, "oblíqua girada": _z(90) @ OBLIQUA,
}


class Medidas(unittest.TestCase):
    def test_eixos_de_uma_elipse(self):
        a = np.linspace(0, 2 * np.pi, 80, endpoint=False)
        for giro in (0, .4, 1.2):
            u, v = 10 * np.cos(a), 4 * np.sin(a)
            longo, curto = R.eixos(np.c_[u * np.cos(giro) - v * np.sin(giro), u * np.sin(giro) + v * np.cos(giro)])
            self.assertAlmostEqual(longo, 20, delta=.05)
            self.assertAlmostEqual(curto, 8, delta=.1)
        self.assertEqual(R.eixos(np.ones((3, 2))), (0.0, 0.0))

    def test_tamanho_lado_lobo_e_posicao(self):
        ref, nod, pulmoes, lobos = cena()
        itens, aneis = R.medir(nod, sitk.GetArrayViewFromImage(ref), ref, pulmoes, lobos)
        self.assertEqual([i["id"] for i in itens], ["N1", "N2"], "do maior para o menor")
        a, b = itens
        self.assertAlmostEqual(a["volume_mm3"], 4 / 3 * np.pi * 8 ** 3, delta=250)
        self.assertAlmostEqual(a["eixo_longo_mm"], 16, delta=1.5)

        self.assertAlmostEqual(b["eixo_longo_mm"], 24, delta=2)
        self.assertAlmostEqual(b["eixo_curto_mm"], 12, delta=2)
        np.testing.assert_allclose(a["centro_lps_mm"], (-75, 20, -40), atol=1.5)
        self.assertEqual((a["lado"], a["lobo"]), ("direito", "lung_lower_lobe_right"))
        self.assertEqual((b["lado"], b["lobo"]), ("esquerdo", "lung_upper_lobe_left"))
        self.assertAlmostEqual(a["posicao"]["apice_base"], .75, delta=.04)
        self.assertAlmostEqual(b["posicao"]["apice_base"], .3, delta=.04)
        self.assertGreater(a["posicao"]["frente_tras"], .6, "nódulo atrás")
        self.assertTrue(all(0 <= n < len(itens) for _, _, n in aneis))
        self.assertGreater(a["superficie_mm"], 5)
        corte = tuple(slice(*c) for c in a["caixa_zyx"])
        self.assertEqual(int(nod[corte].sum()), int(round(a["volume_mm3"] / SP.prod())), "a caixa contém o nódulo inteiro e só ele")

    def test_a_orientacao_da_serie_nao_muda_o_resultado(self):
        def tudo(giro, com_lobos):
            ref, nod, pulmoes, lobos = cena(giro=tuple(np.ravel(giro)))
            return R.medir(nod, sitk.GetArrayViewFromImage(ref), ref, pulmoes, lobos if com_lobos else None)[0]
        for com_lobos in (True, False):
            reto = tudo(np.eye(3), com_lobos)
            self.assertEqual([i["lado"] for i in reto], ["direito", "esquerdo"])
            for nome, giro in GIROS.items():
                obliqua = nome.startswith("oblíqua")
                for a, b in zip(reto, tudo(giro, com_lobos)):
                    with self.subTest(serie=nome, lobos=com_lobos, nodulo=a["id"]):
                        self.assertEqual((a["lado"], a["lobo"], a["indeterminado"]), (b["lado"], b["lobo"], ""))
                        self.assertAlmostEqual(a["volume_mm3"], b["volume_mm3"], delta=.16 * a["volume_mm3"] if obliqua else 0)
                        np.testing.assert_allclose(a["centro_lps_mm"], b["centro_lps_mm"], atol=.5 if obliqua else .11)
                        for k in a["posicao"]:
                            self.assertAlmostEqual(a["posicao"][k], b["posicao"][k], delta=.05, msg=k)

    def test_caixas_pequenas_giradas_no_plano(self):
        forma = (9, 65, 65)
        pulmoes, nod = np.zeros(forma, bool), np.zeros(forma, bool)
        pulmoes[2:7, 25:40, 12:21] = pulmoes[2:7, 25:40, 44:53] = True
        nod[4, 32, 16] = nod[4, 32, 48] = True
        d = np.eye(3)
        for giro in range(4):
            ref = sitk.GetImageFromArray(np.zeros(forma, np.int16))
            ref.SetSpacing((4.0, 4.0, 4.0))
            ref.SetDirection(d.ravel().tolist())
            ref.SetOrigin((-(d @ (128.0, 128.0, 16.0))).tolist())
            lados = {tuple(i["centro_lps_mm"]): (i["lado"], i["posicao"]["frente_tras"])
                     for i in R.medir(nod, sitk.GetArrayViewFromImage(ref), ref, pulmoes)[0]}
            self.assertEqual(lados, {(-64.0, 0.0, 0.0): ("direito", .5), (64.0, 0.0, 0.0): ("esquerdo", .5)}, giro)
            pulmoes, nod = (np.rot90(a, 1, axes=(1, 2)) for a in (pulmoes, nod))
            d = d @ [[0, -1, 0], [1, 0, 0], [0, 0, 1]]

    def test_um_pulmao_so(self):
        for nome, giro in {"axial": np.eye(3), **GIROS}.items():
            ref, nod, pulmoes, _ = cena(giro=tuple(np.ravel(giro)))
            x = sitk.GetArrayFromImage(sitk.PhysicalPointSource(sitk.sitkVectorFloat32, ref.GetSize(), ref.GetOrigin(),
                                                                ref.GetSpacing(), ref.GetDirection()))[..., 0]
            for lado, fica in (("direito", x < 0), ("esquerdo", x > 0)):
                with self.subTest(serie=nome, pulmao=lado):
                    itens = R.medir(nod, sitk.GetArrayViewFromImage(ref), ref, pulmoes & fica)[0]
                    dele, = (i for i in itens if i["lado"])
                    outro, = (i for i in itens if not i["lado"])
                    self.assertEqual((dele["lado"], dele["centro_lps_mm"][0] < 0), (lado, lado == "direito"))
                    self.assertTrue(dele["posicao"])
                    self.assertEqual((outro["posicao"], outro["indeterminado"]), (None, R.SO_O_OUTRO_PULMAO))
                    self.assertGreater(abs(outro["centro_lps_mm"][0]), 50, "o centro continua")

    def test_sem_pulmao_nenhum(self):
        ref, nod, pulmoes, _ = cena()
        for p in (None, np.zeros_like(pulmoes)):
            for i in R.medir(nod, sitk.GetArrayViewFromImage(ref), ref, p)[0]:
                self.assertEqual((i["lado"], i["posicao"], i["indeterminado"]), ("", None, R.SEM_PULMAO))
                self.assertEqual(len(i["centro_lps_mm"]), 3)

    def test_sem_os_lobos_o_lado_sai_da_mascara_dos_pulmoes(self):
        ref, nod, pulmoes, _ = cena()
        a, b = R.medir(nod, sitk.GetArrayViewFromImage(ref), ref, pulmoes)[0]
        self.assertEqual((a["lado"], b["lado"], a["lobo"]), ("direito", "esquerdo", ""))

        junta = pulmoes.copy()
        junta[20:44, 20:50, 60:100] = True
        a, b = R.medir(nod, sitk.GetArrayViewFromImage(ref), ref, junta)[0]
        self.assertEqual((a["lado"], b["lado"]), ("direito", "esquerdo"))

    def test_vaso_do_proprio_nodulo_e_de_mais_ninguem(self):
        ref, nod, pulmoes, _ = cena()
        a, b = (n for n in R.medir(nod, sitk.GetArrayViewFromImage(ref), ref, pulmoes)[0])
        perto = [dict(centro=a["indice_zyx"], arteria=dict(distancia_mm=0.0, calibre_mm=2.24, contato=True), veia=None)]
        a, b = R.medir(nod, sitk.GetArrayViewFromImage(ref), ref, pulmoes, vasos=perto)[0]
        self.assertEqual((a["vasos"], a["arteria"], a["veia"]), (True, dict(distancia_mm=0.0, calibre_mm=2.2, contato=True), None))
        self.assertEqual((b["vasos"], b["arteria"]), (False, None))

    def test_lobos_do_recorte_da_rede(self):
        rotulos = {10: "lung_upper_lobe_left", 14: "lung_lower_lobe_right", 1: "spleen"}
        cheio = np.zeros(FORMA, np.uint8)
        cheio[10:50, 20:80, 20:60], cheio[10:50, 20:80, 100:140], cheio[5:9] = 14, 10, 1
        caixa = {"zyx": [[4, 60], [10, 100], [8, 150]]}
        with tempfile.TemporaryDirectory() as t:
            inteiro, recorte, outro = (Path(t) / n for n in ("a.npy", "b.npy", "c.npy"))
            np.save(inteiro, cheio.transpose(2, 1, 0))
            np.save(recorte, cheio[4:60, 10:100, 8:150].transpose(2, 1, 0))
            np.save(outro, np.zeros((3, 3, 3), np.uint8))
            a = R.lobos_do_recorte([outro, inteiro], rotulos, FORMA, SP)
            b = R.lobos_do_recorte([inteiro, recorte], rotulos, FORMA, SP, caixa)
            self.assertIsNone(R.lobos_do_recorte([outro], rotulos, FORMA, SP))
        np.testing.assert_array_equal(a, b)
        self.assertEqual(set(np.unique(a)), {0, 3, 4})
        passo = R._passo(SP)
        np.testing.assert_array_equal(a == 3, (cheio == 14)[tuple(slice(p // 2, None, p) for p in passo)])
        mapa = R.lobos_das_mascaras({"lung_upper_lobe_left": cheio == 10}, SP)
        np.testing.assert_array_equal(mapa == 4, a == 4)
        self.assertIsNone(R.lobos_das_mascaras({"heart": cheio > 0}, SP))


def _bolas(diametros, sp=(1.5, 1.5, 1.5)):
    """Uma esfera por diâmetro, bem separadas, e o rótulo de cada uma."""
    r = np.zeros((40, 40, 40 * len(diametros)), np.uint8)
    for i, d in enumerate(diametros):
        q = np.indices(r.shape).astype(float) - np.array([20.0, 20.0, 40.0 * i + 20])[:, None, None, None]
        r[((q * np.array(sp)[:, None, None, None]) ** 2).sum(0) <= (d / 2) ** 2] = i + 1
    return r


class NodulosPequenos(unittest.TestCase):
    def test_ponto_menor_que_3_mm_sai_da_conta_e_volta_a_ser_pulmao(self):
        rot = np.where(_bolas((12, 4, 6)) > 0, 2, 1).astype(np.uint8)
        rot[5, 5, 5:7] = 2
        antes = rot.copy()
        novo, ficam, saem = R.sem_micronodulos(rot, (1.5, 1.5, 1.5))
        self.assertEqual((ficam, saem), (3, 1))
        self.assertTrue((novo[5, 5, 5:7] == 1).all())
        self.assertEqual(int((novo == 2).sum()), int((antes == 2).sum()) - 2)
        np.testing.assert_array_equal(rot, antes)

        self.assertEqual(R.sem_micronodulos(rot, (5.0, 1.2, 1.2))[1:], (4, 0))
        self.assertEqual(R.sem_micronodulos(np.ones((4, 4, 4), np.uint8), (1, 1, 1))[1:], (0, 0))

    def test_no_contorno_cada_nodulo_guarda_o_proprio_volume(self):
        import engine
        import radai_geom
        bolas = _bolas((16, 12, 6, 4))
        for nome in ("lung_nodules", "liver_lesions"):
            masks, detalhe, finas = {nome: engine.MascaraCompacta.de(bolas > 0)}, [], []
            engine._suavizar_individuais(masks, [nome], radai_geom.Grade((1.5, 1.5, 1.5)), 1.5, detalhe, finas)
            liso = np.asarray(masks[nome])
            for i in range(1, 5):
                faixa = slice(40 * (i - 1), 40 * i)
                antes, depois = int((bolas[..., faixa] > 0).sum()), int(liso[..., faixa].sum())
                self.assertAlmostEqual(depois / antes, 1.0, delta=.05, msg="%s, peça %d: %d -> %d" % (nome, i, antes, depois))

    def test_a_tarefa_filtra_a_saida_da_rede_e_conta_no_registro(self):
        import engine
        from unittest import mock
        rot = np.where(_bolas((12, 6)) > 0, 2, 1).astype(np.uint8)
        rot[5, 5, 5:7] = 2
        with mock.patch.object(engine, "_log") as log:
            cruas = {}
            engine._mascaras_do_arr(rot, "lung_nodules", None, cruas, False, espacamento=(1.5, 1.5, 1.5))
            dito = " ".join(str(c.args[1]) for c in log.call_args_list)
            self.assertIn("2 na busca; 1 ponto(s) com menos de 3 mm fora da conta e do contorno", dito)
            self.assertFalse(np.asarray(cruas["lung_nodules"]["lung_nodules"])[5, 5, 5])
            self.assertEqual(cruas["lung_nodules"].pontos_fora, 1)
            log.reset_mock()
            engine._mascaras_do_arr(np.ones_like(rot), "lung_nodules", None, {}, False, espacamento=(1.5, 1.5, 1.5))
            self.assertIn("a busca não encontrou nódulo", " ".join(str(c.args[1]) for c in log.call_args_list))


if __name__ == "__main__":
    unittest.main()
