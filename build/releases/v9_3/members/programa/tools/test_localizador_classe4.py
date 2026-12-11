"""Passagem da classe 4 e compatibilidade dos mapas do reto em grades sintéticas."""
import hashlib
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

RAIZ = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAIZ / "app"), str(RAIZ / "tools")]
import numpy as np
import SimpleITK as sitk
import engine
import radai_cache_tasks as cache
import radai_recortes_ct as campos
import radai_rectum_jhu as jhu


def mapa_com_intersecao(forma):
    mapa = np.zeros(forma, np.uint8)
    mapa[7:12, 7:13, 7:14] = 1
    mapa[10:13, 9:15, 10:15] |= 2
    return mapa


class LocalizadorJHU(unittest.TestCase):
    def test_recorte_restitui_ambos_os_bits_e_guarda_as_faces(self):
        ref = sitk.Image((35, 39, 44), sitk.sitkInt16)
        limites = ((5, 30), (8, 35), (3, 30))
        caixa = {"zyx": limites, "fracao": .4}
        cortes = tuple(slice(a, b) for a, b in limites)
        base = mapa_com_intersecao(tuple(b-a for a,b in limites))
        for borda, falha in ((False, False), (True, False), (False, True)):
            with self.subTest(borda=borda, falha=falha):
                mapa = base.copy()
                if borda:
                    mapa[0, 7, 7] |= 2
                aux = {}
                with patch.object(campos, "propor", return_value=(caixa, "")), patch.object(
                        jhu, "_segmentar_novo", return_value=(mapa, {"mapa_com_classe_4": True})) as rede, patch.object(
                        jhu, "_vesiculas_compactas", side_effect=MemoryError if falha else jhu._vesiculas_compactas):
                    reto, dados = jhu.segmentar(ref, pasta_pesos=Path.cwd(), base_ts={}, auxiliares=aux)
                rede.assert_called_once()
                self.assertEqual(dados["recorte_pelve"], caixa)
                self.assertEqual(int(reto.sum()), int(np.count_nonzero(mapa & 1)))
                np.testing.assert_array_equal(reto[cortes], (mapa & 1) != 0)
                if borda or falha:
                    self.assertFalse(aux)
                else:
                    sv = aux["vesiculas_jhu"]
                    self.assertIsInstance(sv, engine.MascaraCompacta)
                    self.assertEqual(sv.shape, reto.shape)
                    self.assertIsNone(sv._cheia)
                    self.assertEqual(int(sv.sum()), int(np.count_nonzero(mapa & 2)))
                    np.testing.assert_array_equal(sv[cortes], (mapa & 2) != 0)

    def test_prostata_de_suporte_no_study_e_jhu_desligado(self):
        from test_hn_study_protocol import OUTPUT, cube, series, rois, pydicom
        reto = cube(4, 47, 28)
        glandula_ts = cube(4, 23, 20)
        glandula_cads = cube(4, 23, 24)
        vesiculas = cube(7, 27, 27)
        doadora = engine.MascaraCompacta.de(cube(6, 24, 26))
        mapas = {"total_v3": {"prostate": glandula_ts},
                 "cads_556_prostate": {"prostate": glandula_cads, "seminal_vesicle": vesiculas}}
        gravador = engine.build_rtstruct
        entradas = []
        def observar(stage, masks, **opcoes):
            entradas.append((opcoes.get("vesiculas_jhu"), np.asarray(masks["prostate"]).copy()
                             if "prostate" in masks else None))
            return gravador(stage, masks, **opcoes)

        def segmentar(ref, *, auxiliares, **opcoes):
            auxiliares["vesiculas_jhu"] = doadora
            return reto.copy(), {}

        with tempfile.TemporaryDirectory() as temp, patch.object(jhu, "segmentar", side_effect=segmentar) as rede, \
                patch.object(engine, "build_rtstruct", observar):
            pasta = Path(temp)
            series(pasta / "tc")
            for excluidas, desligadas, n in (((), (), 1), (["ProstaticArea_ai"], (), 2),
                                             (["ProstaticArea_ai"], ["jhu_rectum"], 2)):
                writer = OUTPUT.Saida(engine, pasta/"tc", pasta, "RS_teste.dcm", modalidade="CT",
                                      tasks=list(mapas), suavizar_mm=1.5)
                res = writer.full_e_oar(mapas, modo="perso", protocolos=["prostata"], regioes=["pelve"],
                                        oar_fora=excluidas, tasks_desligadas=desligadas, reto_jhu=True)
                presentes, _, _ = rois(pydicom.dcmread(res["entregue"]))
                self.assertIn("SeminalVes_ai", presentes)
                self.assertEqual("ProstaticArea_ai" in presentes, not excluidas)
                self.assertEqual(entradas[-1][0] is doadora, not desligadas)
                self.assertEqual(rede.call_count, n)
            np.testing.assert_array_equal(entradas[0][1], entradas[1][1])
            self.assertTrue(np.any(entradas[1][1] & glandula_cads & ~glandula_ts))

    def test_cache_atual_e_binario_anterior_somente_na_mesma_serie(self):
        ref = sitk.Image((25, 23, 21), sitk.sitkInt16)
        forma = tuple(reversed(ref.GetSize()))
        mapa = mapa_com_intersecao(forma)
        with tempfile.TemporaryDirectory() as temp:
            pasta = Path(temp)
            fontes = [pasta / k for k in jhu._arquivos_usados(())]
            for p in fontes:
                p.write_bytes(b"peso de teste")
            fonte_antiga = pasta / "radai_rectum_jhu.py"
            fonte_antiga.write_bytes(b"executor binario")
            fontes.extend((fonte_antiga, Path(jhu.__file__).with_name("radai_rectum_jhu_rede.py"),
                            Path(jhu.__file__).with_name("radai_rectum_jhu_manifest.py")))
            anterior = {fonte_antiga.name: hashlib.sha256(fonte_antiga.read_bytes()).hexdigest()}

            @cache.por_serie
            def gravar_antigo(serie):
                cache.volume_dos_motores(ref)
                cache.rotulos_de_motor("jhu_rectum", (0, 0, 0, *forma), forma, "cpu", "JHU-nativo-v1:",
                                       lambda: fontes, lambda: mapa & 1)
                return cache.motores_usados()

            @cache.por_serie
            def obter(serie, imagem):
                cache.volume_dos_motores(imagem)
                aux = {}
                reto, dados = jhu.segmentar(imagem, pasta_pesos=pasta, auxiliares=aux)
                np.testing.assert_array_equal(reto, (mapa & 1) != 0)
                return cache.motores_usados(), aux, dados

            with patch.dict(os.environ, {"RADAI_CACHE_TASKS_DIR": str(pasta/"cache")}), patch.object(
                    cache, "_livre_gb", return_value=cache.FOLGA_DO_DISCO_GB + 1), patch.object(
                    cache, "armado", return_value=True), patch.object(jhu, "ASSINATURA_BINARIA", anterior), patch.object(
                    jhu, "_segmentar_novo", return_value=(mapa, {"mapa_com_classe_4": True})) as rede:
                novo, aux, _ = obter({}, ref)
                np.testing.assert_array_equal(aux["vesiculas_jhu"].cheia(), (mapa & 2) != 0)
                antigo = gravar_antigo({})
                self.assertNotEqual(novo["jhu_rectum"], antigo["jhu_rectum"])
                for esperado in (antigo, novo):
                    so_pos = {"so_pos": True, "so_pos_motores": esperado}
                    usado, aux, dados = obter(so_pos, ref)
                    self.assertEqual(usado, esperado)
                    self.assertTrue(dados["do_cache"])
                    self.assertEqual("vesiculas_jhu" in aux, esperado == novo)
                    outra = sitk.Image(ref)
                    outra.SetOrigin((10., 0., 0.))
                    with self.assertRaises(cache.ReprocessamentoSemMapa):
                        obter(so_pos, outra)
                rede.assert_called_once()


if __name__ == "__main__":
    unittest.main()
