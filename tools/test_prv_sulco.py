"""A PRV da DA num coração sintético: linha contínua, arco por trás do tronco pulmonar, descida pelo sulco e ápice."""
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import nibabel as nib
import numpy as np
from scipy import ndimage as ndi

sys.dont_write_bytecode = True
RAIZ = Path(__file__).resolve().parents[1]
FORGE = next(p for p in ("forge/app", "app/forge") if (RAIZ / p / "da_sulco.py").is_file())
ARQUIVOS = [RAIZ / "app/prv_lad_coronary/da_sulco.py", RAIZ / FORGE / "da_sulco.py"]


def carregar(arquivo):
    sys.path.insert(0, str(arquivo.parent))
    try:
        spec = importlib.util.spec_from_file_location("da_sulco_" + arquivo.parent.name, arquivo)
        modulo = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(modulo)
        return modulo
    finally:
        sys.path.pop(0)


def coracao(sp):
    """Câmaras e pericárdio em mm, RAS: +x direita do paciente, +y anterior, +z cabeça. Devolve HU, câmaras e pericárdio."""
    sp = np.asarray(sp, float)
    forma = np.round(np.array([150, 150, 150]) / sp).astype(int)
    X, Y, Z = np.meshgrid(*[np.arange(n) * s for n, s in zip(forma, sp)], indexing="ij")

    def elipse(centro, eixo, comprido, largo):
        e = np.array(eixo, float) / np.linalg.norm(eixo)
        d = [X - centro[0], Y - centro[1], Z - centro[2]]
        t = d[0] * e[0] + d[1] * e[1] + d[2] * e[2]
        return (t / comprido) ** 2 + (d[0] ** 2 + d[1] ** 2 + d[2] ** 2 - t ** 2) / largo ** 2

    eixo = (-0.55, 0.5, -0.67)
    m = np.zeros(forma, np.uint8)
    m[(elipse((92, 88, 56), eixo, 42, 24) <= 1)] = 5
    m[((X - 80) ** 2 + (Y - 92) ** 2 <= 14 ** 2) & (Z > 74) & (Z < 128)] = 13
    m[((X - 80) ** 2 + (Y - 92) ** 2 <= 14 ** 2) & (Z > 60) & (Z <= 74)] = 5
    ve = elipse((68, 66, 52), eixo, 46, 27)
    m[ve <= 1] = 1
    m[elipse((68, 66, 52), eixo, 35, 17) <= 1] = 4
    m[(X - 92) ** 2 + (Y - 40) ** 2 + ((Z - 78) / 0.8) ** 2 <= 22 ** 2] = 2
    m[((X - 99) ** 2 + (Y - 66) ** 2 <= 12 ** 2) & (Z > 62) & (Z < 128)] = 6
    solido = m > 0
    P = ndi.distance_transform_edt(~ndi.binary_closing(np.pad(solido, 12), iterations=int(12 / sp.min()))[12:-12, 12:-12, 12:-12],
                                   sampling=sp) <= 7
    P &= Z < 118
    hu = np.where(P, -90.0, -800.0)
    hu[solido] = 45.0
    return hu.astype(np.float32), m.astype(np.int16), P


class LinhaDaDA(unittest.TestCase):
    SP = np.array([1.5, 1.5, 1.5])

    @classmethod
    def setUpClass(cls):
        cls.modulos = [carregar(a) for a in ARQUIVOS]
        cls.D = cls.modulos[0]
        cls.hu, cls.m, cls.P = coracao(cls.SP)
        cls.sem = np.zeros(cls.m.shape, bool)
        cls.tronco, cls.da, cls.info = cls.D.tracar(cls.hu, cls.m, cls.P, cls.sem, cls.SP)
        cls.solido = cls.m > 0

    def dist(self, rotulos, p):
        d = self.D.edt(np.isin(self.m, rotulos), self.SP)
        return self.D.amostrar(d, np.atleast_2d(p) / self.SP)

    def test_as_duas_copias_dao_a_mesma_linha(self):
        _, outra, _ = self.modulos[1].tracar(self.hu, self.m, self.P, self.sem, self.SP)
        np.testing.assert_allclose(self.da, outra)

    def test_a_linha_e_um_caminho_so(self):
        inteira = np.vstack([self.tronco, self.da[1:]])
        self.assertLess(np.linalg.norm(np.diff(inteira, axis=0), axis=1).max(), 1.0)
        self.assertLess(self.D.curvatura(self.da), 60.0)

    def test_o_tronco_sai_da_esquerda_da_aorta(self):
        oss = self.tronco[0]
        self.assertLess(float(self.dist([6], oss)[0]), 5.0)
        self.assertLess(oss[0], 99.0)
        self.assertLessEqual(self.D.comprimento(self.tronco)[-1], self.D.TRONCO_MAX_MM + 0.6)

    def test_o_arco_passa_por_tras_do_tronco_pulmonar_e_acima_do_ventriculo(self):
        comeco = self.da[0]
        self.assertLess(comeco[1], 92.0)
        self.assertLess(float(self.dist([5, 13], comeco)[0]), 12.0)
        topo = np.flatnonzero((self.m == 1).any((0, 1)))[-1] * self.SP[2]
        base = np.flatnonzero((self.m == 13).any((0, 1)))[0] * self.SP[2]
        self.assertGreater(comeco[2], (topo + base) / 2)
        s = self.D.comprimento(self.da)
        self.assertGreater(self.da[s <= 15, 2].min(), base)
        self.assertLess(self.da[s <= 15, 0].min(), 72.0)
        self.assertGreater(self.D.inicio_da_descida(self.da), 10.0)

    def test_depois_do_arco_so_desce_ate_o_apice(self):
        s = self.D.comprimento(self.da)
        z = self.da[s >= self.D.inicio_da_descida(self.da) + 5, 2]
        self.assertLess(np.diff(z).max(), 0.25)
        mio = np.argwhere(self.m == 1) * self.SP
        self.assertLess(self.da[-1, 2] - mio[:, 2].min(), 20.0)

    def test_ondulacao_no_comeco_nao_encerra_o_arco(self):
        x = np.r_[np.arange(0, 30, 0.5), np.full(120, 30.0)]
        z = np.r_[np.zeros(60), -np.arange(120) * 0.5]
        z[8:20] -= 2.5 * np.sin(np.linspace(0, np.pi, 12))
        linha = self.D.reamostrar(np.stack([x, np.zeros(180), z], 1))
        self.assertAlmostEqual(self.D.inicio_da_descida(linha), 32.0, delta=4.0)

    def test_a_descida_fica_no_sulco_anterior(self):
        s = self.D.comprimento(self.da)
        meio = self.da[(s > 0.45 * s[-1]) & (s < 0.85 * s[-1])]
        self.assertLess(self.dist([1, 4], meio).max(), 9.0)
        self.assertLess(self.dist([5], meio).max(), 11.0)
        self.assertGreater(self.D.frente_do_septo(self.m, self.SP)[tuple(np.round(meio / self.SP).astype(int).T)].min(), -5.0)

    def test_o_prv_e_um_tubo_inteiro_dentro_do_coracao(self):
        inteira = np.vstack([self.tronco, self.da[1:]])
        for borda in (0, 1):
            t = self.D.prv(inteira, self.SP, self.m.shape, (2.0, 2.0, 2.0), (2.0, 3.0), 30.0, self.solido, self.P, borda)
            self.assertEqual(ndi.label(t, np.ones((3, 3, 3)))[1], 1)
            zs = np.flatnonzero(t.any((0, 1)))
            self.assertEqual(len(zs), zs[-1] - zs[0] + 1)
            self.assertFalse((t & ~self.P).any())
            self.assertTrue((ndi.map_coordinates(t.astype(np.float32), (inteira / self.SP).T, order=0) > 0).all())

    def test_a_imagem_do_vaso_vence_a_posicao_esperada(self):
        s = self.D.comprimento(self.da)
        n = int(22 / self.D.PASSO_MM)
        desvio = np.interp(s, [0, 5, 14, 24], [0, 4, 4, 0])[:, None] * np.array([-0.35, -0.35, 0.87])
        vaso = (self.da + desvio)[:n]
        hu = self.hu.copy()
        fora = np.ones(self.m.shape, bool)
        fora[tuple(np.round(self.D.reamostrar(vaso, 0.4) / self.SP).astype(int).T)] = False
        hu[(ndi.distance_transform_edt(fora, sampling=self.SP) <= 1.6) & ~self.solido & self.P] = 120.0
        _, com, _ = self.D.tracar(hu, self.m, self.P, self.sem, self.SP)
        alvo = vaso[int(6 / self.D.PASSO_MM):int(14 / self.D.PASSO_MM)]
        erro = lambda linha: np.linalg.norm(alvo[:, None] - linha[None], axis=2).min(1).mean()
        self.assertLess(erro(com), 1.5)
        self.assertLess(erro(com), erro(self.da))

    def test_sem_aorta_no_campo_comeca_no_sulco_e_avisa(self):
        m = np.where(self.m == 6, 0, self.m)
        tronco, da, info = self.D.tracar(self.hu, m, self.P, self.sem, self.SP)
        self.assertIsNone(tronco)
        self.assertIn("falta o arco", info["origem"])
        self.assertGreater(self.D.comprimento(da)[-1], 40.0)

    def com_descendente(self, m, arco):
        """A descendente encostada na parede posterior do VE, mais perto dele que a raiz; com `arco`, ligada à ascendente."""
        X, Y, Z = np.meshgrid(*[np.arange(n) * s for n, s in zip(m.shape, self.SP)], indexing="ij")
        aorta = (X - 74) ** 2 + (Y - 25) ** 2 <= 10 ** 2
        if arco:
            t = np.clip(((X - 99) * -25 + (Y - 66) * -41) / (25 ** 2 + 41 ** 2), 0, 1)
            aorta |= ((X - 99 + 25 * t) ** 2 + (Y - 66 + 41 * t) ** 2 <= 10 ** 2) & (Z > 104)
        return np.where(aorta & (Z < 128) & (m == 0), 6, m)

    def test_a_descendente_nao_vira_raiz_da_aorta(self):
        for arco in (False, True):
            with self.subTest(arco_baixo=arco):
                m = self.com_descendente(self.m, arco)
                tronco, da, _ = self.D.tracar(self.hu, m, self.P & (m != 6) | (self.m > 0), self.sem, self.SP)
                self.assertIsNotNone(tronco, "a linha perdeu o tronco")
                self.assertLess(np.linalg.norm(tronco[0] - self.tronco[0]), 4.0)

    def test_so_com_a_descendente_no_campo_nao_ha_tronco(self):
        m = self.com_descendente(np.where(self.m == 6, 0, self.m), False)
        tronco, _, info = self.D.tracar(self.hu, m, self.P, self.sem, self.SP)
        self.assertIsNone(tronco)
        self.assertIn("falta o arco", info["origem"])

    def test_aorta_que_a_rede_acabou_acima_da_valva_ainda_serve(self):
        d = self.D.edt(np.isin(self.m, (1, 4)), self.SP)
        m = np.where((self.m == 6) & (d < 16), 0, self.m)
        tronco, _, _ = self.D.tracar(self.hu, m, self.P, self.sem, self.SP)
        self.assertIsNotNone(tronco)

    def test_sulco_tapado_nao_manda_a_linha_pela_frente_do_ventriculo_direito(self):
        """As câmaras encostam no pericárdio e não sobra gordura no sulco; livre, só a volta pela frente do VD."""
        x, y, z = [np.arange(n).reshape([-1 if k == e else 1 for k in range(3)]) * self.SP[e] for e, n in enumerate(self.m.shape)]
        vd = np.argwhere(self.m == 5).mean(0) * self.SP
        P = self.P & (self.solido | (x > vd[0]) | (y < 50) | (z < 46) | (z > 66))
        tronco, da, info = self.D.tracar(self.hu, self.m, P, self.sem, self.SP)
        self.assertTrue(info["tapado"])
        self.assertFalse(self.info["tapado"])
        inteira = np.vstack([tronco, da[1:]])
        onde = tuple(np.round(inteira / self.SP).astype(int).T)
        self.assertFalse(self.D.frente_do_vd(self.m)[onde].any())
        normal = np.vstack([self.tronco, self.da[1:]])
        self.assertLess(np.linalg.norm(inteira[:, None] - normal[None], axis=2).min(1).max(), 9.0)

        fora = np.ones(self.m.shape, bool)
        fora[onde] = False
        vaso = (ndi.distance_transform_edt(fora, sampling=self.SP) <= 1.5) & P & (z > 48) & (z < 64)
        t = [self.D.prv(inteira, self.SP, self.m.shape, (2.0,) * 3, (2.0, 3.0), 30.0, self.solido, P, 0, q) for q in (False, True)]
        self.assertFalse(t[0][vaso].all())
        self.assertTrue(t[1][vaso].all())
        self.assertEqual(ndi.label(t[1], np.ones((3, 3, 3)))[1], 1)

    def test_sem_ventriculo_direito_recusa(self):
        with self.assertRaises(SystemExit):
            self.D.tracar(self.hu, np.where(self.m == 5, 0, self.m), self.P, self.sem, self.SP)

    def test_pontos_soltos_voltam_a_ordem_do_vaso(self):
        p = self.da[::12] / self.SP
        r = self.D.em_sequencia(p[np.random.default_rng(3).permutation(len(p))], self.SP)
        np.testing.assert_allclose(r, p)


class PelaLinhaDeComando(unittest.TestCase):
    def test_corte_grosso_e_outra_orientacao(self):
        sp = np.array([1.2, 1.2, 3.0])
        hu, m, P = coracao(sp)
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            afim = np.diag([-sp[0], -sp[1], sp[2], 1.0])
            for nome, v in (("tc", hu.astype(np.int16)), ("camaras", m.astype(np.uint8)), ("pericardio", P.astype(np.uint8))):
                nib.save(nib.Nifti1Image(v[::-1, ::-1], afim), t / (nome + ".nii.gz"))
            r = subprocess.run([sys.executable, "-B", str(ARQUIVOS[0]), "--tc", str(t / "tc.nii.gz"), "--camaras",
                                str(t / "camaras.nii.gz"), "--pericardio", str(t / "pericardio.nii.gz"), "--saida", str(t)],
                               capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(r.returncode, 0, r.stderr[-600:])
            ficha = json.loads((t / "ficha_prv.json").read_text(encoding="utf-8"))
            linha = json.loads((t / "linha_central.json").read_text(encoding="utf-8"))
            prv = np.asarray(nib.load(t / "PRV_DA_rascunho.nii.gz").dataobj)[::-1, ::-1] > 0
        self.assertEqual((ficha["componentes"], ficha["lacunas_axiais"], ficha["linha_dentro_do_prv"]), (1, [], 1.0))
        self.assertTrue(60 < ficha["comprimento_mm"] < 160 and 3 < ficha["volume_ml"] < 14, ficha)
        self.assertGreater(ficha["tronco_mm"], 3)
        self.assertGreater(ficha["arco_horizontal_mm"], ficha["tronco_mm"] + 5)
        self.assertEqual(linha["trechos"]["bifurcacao_mm"], ficha["tronco_mm"])
        self.assertFalse((prv & ~P).any())

        ponta = np.array(linha["linha"][0])
        aorta = ndi.distance_transform_edt(m != 6, sampling=sp)
        self.assertLess(aorta[tuple(np.round(ponta).astype(int))], 6.0)
        ate = np.array(linha["linha"])[:int(ficha["tronco_mm"] / 0.5)]
        self.assertTrue(prv[tuple(np.round(ate).astype(int).T)].all())

    def test_pontos_desenhados_mandam_na_linha(self):
        sp = np.array([1.5, 1.5, 1.5])
        hu, m, P = coracao(sp)
        D = carregar(ARQUIVOS[0])
        _, da, _ = D.tracar(hu, m, P, np.zeros(m.shape, bool), sp)
        pontos = (da[::24] / sp).round(1)
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            for nome, v in (("tc", hu.astype(np.int16)), ("camaras", m.astype(np.uint8)), ("pericardio", P.astype(np.uint8))):
                nib.save(nib.Nifti1Image(v, np.diag([*sp, 1.0])), t / (nome + ".nii.gz"))
            (t / "p.json").write_text(json.dumps(dict(pontos=pontos[::-1].tolist())), encoding="utf-8")
            r = subprocess.run([sys.executable, "-B", str(ARQUIVOS[0]), "--tc", str(t / "tc.nii.gz"), "--camaras",
                                str(t / "camaras.nii.gz"), "--pericardio", str(t / "pericardio.nii.gz"), "--saida", str(t),
                                "--pontos", str(t / "p.json")], capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(r.returncode, 0, r.stderr[-600:])
            linha = json.loads((t / "linha_central.json").read_text(encoding="utf-8"))
        self.assertEqual(linha["trechos"]["origem"], "pontos desenhados à mão")
        perto = np.linalg.norm((pontos[:, None] - np.array(linha["linha"])[None]) * sp, axis=2).min(1)
        self.assertLess(perto.max(), 2.0)


if __name__ == "__main__":
    unittest.main()
