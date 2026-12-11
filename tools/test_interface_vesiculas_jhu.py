"""Confere a interface vesículas–próstata após a escrita dos anéis pelo TPS."""
from datetime import datetime
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
import pydicom

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "app"), str(ROOT / "tools")]
import engine
import make_test_series as phantom
import radai_rt
import radai_vesiculas


class InterfaceVesiculas(unittest.TestCase):
    def test_regra_respeita_a_orientacao_do_paciente(self):
        forma = (20, 22, 24)
        x, y, z = np.indices(forma)
        pr = (z >= 2) & (z <= 10) & (abs(y-12) <= 4) & (abs(x-10) <= 6)
        sv = (z >= 13) & (z <= 18) & (abs(y-13) <= 3) & (abs(x-10) >= 3)
        jhu = (z >= 10) & (z <= 19) & (abs(y-12) <= 4)
        m = engine.MascaraCompacta.de
        eixos = np.diag([1.0, 1.3, 1.7])
        normal, novos, _ = radai_vesiculas.complementar(m(pr), m(sv), m(jhu), eixos)
        self.assertGreater(novos, 0)
        def reordenar(a):
            return np.transpose(a[::-1, :, ::-1], (1,2,0))
        matriz = (eixos * [-1,1,-1])[:, [1,2,0]]
        outra, quantos, _ = radai_vesiculas.complementar(
            m(reordenar(pr)), m(reordenar(sv)), m(reordenar(jhu)), matriz)
        self.assertEqual(quantos, novos)
        np.testing.assert_array_equal(outra.cheia(), reordenar(normal.cheia()))

    def test_prioridade_prostata_no_arquivo_e_origem_do_complemento(self):
        shape = (22, 52, 52)
        z, y, x = np.indices(shape)
        prostata = (z >= 2) & (z <= 10) & (abs(y-23) < 8) & (abs(x-25) < 11)
        lobos = (abs(x-18) < 4) | (abs(x-32) < 4)
        sv = (z >= 12) & (z <= 19) & (abs(y-25) < 5) & lobos
        sv |= (z >= 8) & (z <= 12) & (abs(x-18) <= 2) & (abs(y-26) <= 2)
        jhu = (z >= 9) & (z <= 18) & (abs(y-24) < 6) & lobos
        jhu |= (x < 5) & (y < 6)
        compacta = engine.MascaraCompacta.de
        origens = {"prostate": "total_v3", "seminal_vesicles": "cads_556_prostate"}
        with tempfile.TemporaryDirectory() as temp, patch.dict(os.environ, {"RADAI_CALIB_DIR": temp, "RADAI_REGISTRO_DIR": temp}):
            pasta = Path(temp)
            with patch.object(phantom,"ROWS",52), patch.object(phantom,"COLS",52):
                phantom.escreve_serie(str(pasta/"ct"), "FANTOMA", datetime(2026,1,1), shape[0])
            def exportar(id_, entradas, selecionadas, doadora, tps):
                meta = {}
                with patch.object(engine,"tps_destino",return_value=tps):
                    obj, nomes = engine.build_rtstruct(str(pasta/"ct"), dict(entradas), origem=origens,
                            suavizar_mm=1.5, adiar=True, modalidade="CT", exigir_grade=True,
                            externo=np.ones(shape,bool), perfil_contornos=perfil, esforco_vertices=esforco, meta=meta, vesiculas_jhu=doadora)
                    destino = pasta/(id_+".dcm")
                    try:
                        obj.gravar_selecao(selecionadas,str(destino))
                    finally:
                        obj.liberar()
                leitor = radai_rt.abrir(str(pasta/"ct"),destino,com_ct=False)
                try:
                    arrays = {k:leitor.mascara(nomes[k]) for k in selecionadas}
                finally:
                    leitor.fechar()
                ds = pydicom.dcmread(destino)
                self.assertEqual(set(nomes[k] for k in selecionadas),{str(it.ROIName) for it in ds.StructureSetROISequence})
                return arrays,meta
            base = {"prostate":prostata,"seminal_vesicles":sv}
            for tps,perfil,esforco in ((engine.TPS_MONACO,"padrao",None),
                                       (engine.TPS_ECLIPSE,"padrao",None),
                                       (engine.TPS_ECLIPSE,"fast","alto")):
                with self.subTest(tps=tps,perfil=perfil):
                    antes,_ = exportar("antes",base,set(base),None,tps)
                    depois,meta = exportar("depois",base,set(base),compacta(jhu),tps)
                    p0, v0 = antes["prostate"], antes["seminal_vesicles"]
                    np.testing.assert_array_equal(p0,depois["prostate"])
                    v1 = depois["seminal_vesicles"]
                    self.assertFalse((p0 & v1).any())
                    novos = v1 & ~v0
                    self.assertTrue(novos.any())
                    self.assertFalse((novos & ~jhu).any())
                    self.assertFalse((v0 & ~p0 & ~v1).any())
                    self.assertEqual(int(novos.sum()),meta["acabamento_terminal"]["vesiculas_jhu"]["adicionados_vox"])
                    isolada,_ = exportar("so-vesiculas",base,{"seminal_vesicles"},compacta(jhu),tps)
                    np.testing.assert_array_equal(isolada["seminal_vesicles"],v1)
                    sem_base,_ = exportar("sem-cads",{"prostate":prostata},{"prostate"},compacta(jhu),tps)
                    np.testing.assert_array_equal(sem_base["prostate"],p0)

if __name__=="__main__":
    unittest.main()
