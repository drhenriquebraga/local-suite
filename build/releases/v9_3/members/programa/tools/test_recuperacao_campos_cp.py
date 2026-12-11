"""Recuperação de rótulos em campos complementares de cabeça e pescoço."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

import numpy as np
import SimpleITK as sitk
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import engine
import radai_v9_motores as motores
import radai_v9_ts as ts
from radai_recortes_ct import CampoCompletoNecessario


class RecuperacaoDeCampos(unittest.TestCase):
    def test_cubero_recupera_um_lado_sem_substituir_o_outro(self):
        ref = sitk.Image([50,50,50],sitk.sitkInt16)
        forma = (50,50,50)
        cx, amplo = ((2,48),)*3, ((0,50),)*3
        chamadas = []
        def prever(task,rec,c,forma,exe,dev,log,cancel,raiz,espelho,tabela,to,dados,ampla):
            chamadas.append(ampla)
            m = np.zeros(forma,bool)
            if ampla:
                m[26,25,13:16] = True
                m[26,25,33:36] = True
            else:
                m[25,25,32:35] = True
            return {"optic_nerve":engine.MascaraCompacta.de(m)}
        with patch.object(motores, "_caixa", return_value=cx), patch.object(motores,"disponivel",return_value=(True,"")), patch.object(
                motores.campos, "limites_fisicos", return_value=((25,0,0),(25,0,0))), patch.object(
                motores.campos,"caixa_de_grupo",return_value=cx), patch.object(motores.campos,"cabeca_pescoco",return_value=amplo), patch.object(motores,"_prever",side_effect=prever):
            for pedidos, tentativas in (({"optic_nerve_left","optic_nerve_right"}, [False,True]),
                                       ({"optic_nerve_left"}, [False])):
                chamadas.clear()
                out = motores.contornar("cubero_hn",ref,{"total_v3":{"skull":1}},destinos=pedidos,ao_medir=lambda *a,**kw:None)
                self.assertEqual(chamadas,tentativas)
                self.assertEqual(set(out),pedidos)
                self.assertTrue(out["optic_nerve_left"].fatia_z(25)[25,32])
                if "optic_nerve_right" in out:
                    self.assertTrue(out["optic_nerve_right"].fatia_z(26)[25,13])

    def test_olhos_validados_sobrevivem_a_falha_da_hipofaringe(self):
        ref=sitk.Image([20,20,20],sitk.sitkInt16)
        amplo=np.zeros((20,20,20),np.uint8)
        amplo[16,10,10]=13
        amplo[10,9,14]=2
        caixas=[dict(zyx=((0,20),)*3,rotulos_vigiados=(1,2,3,4),ancora="olhos_cristalinos"),
                dict(zyx=((0,20),)*3,rotulos_vigiados=(13,),ancora="hipofaringe")]
        olho=np.zeros_like(amplo)
        olho[10,10,8:12]=[1,2,3,4]
        table=engine.TS_CLASS_MAP[engine._nome_biblioteca("head_glands_cavities")]
        def rodar(ref,task,dev,jid,**kw):
            if kw["caixa"]["ancora"]=="hipofaringe":
                raise CampoCompletoNecessario("classe necessária 13 ausente no recorte")
            kw["cruas"][task]=engine.MasksCruas(olho,table)
        habitual = {"zyx": ((0,20),)*3, "ancora": "campo_corporal"}
        def inferir(ref,task,dev,jid,**kw):
            if (kw.get("caixa") or {}).get("ancora") in ("olhos_cristalinos", "hipofaringe"):
                return rodar(ref,task,dev,jid,**kw)
            self.assertEqual(kw.get("caixa"), esperado)
            kw["cruas"][task] = engine.MasksCruas(amplo,table)
            return {}
        for c in caixas:
            c["vigiar_faces"]=True
        for esperado in (habitual, None):
            with self.subTest(campo=esperado), patch.object(ts, "campos_para", return_value=caixas):
                perfil={"tasks": {}}
                token=engine._desempenho._perfil_ativo.set(perfil)
                try:
                    resposta=engine.rodar_tasks(ref,["head_glands_cavities"],"cpu","sintetico",rodar=inferir,
                                                portao=False,recortar=False,cruas={},suavizar=False,caixa=esperado)
                finally:
                    engine._desempenho._perfil_ativo.reset(token)
                self.assertEqual(resposta["falharam"],[])
                obtido=resposta["cruas"]["head_glands_cavities"]._arr
                self.assertTrue(np.array_equal(obtido[10],olho[10]))
                self.assertEqual(obtido[16,10,10],13)
                self.assertEqual(amplo[10,9,14],2)
                caixa_medida=perfil["tasks"]["head_glands_cavities"].get("caixa_zyx")
                self.assertEqual(caixa_medida, [[0,20]]*3 if esperado else None)


if __name__ == "__main__":
    unittest.main()
