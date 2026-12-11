import os
from pathlib import Path
import sys
import tempfile
import time
import unittest

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent/"app"), str(HERE)]
import numpy as np
import pydicom
import SimpleITK as sitk
import engine
from radai_output import Saida
from radai_pos_filho import executar
from test_engine import _serie_rm, _mascaras_de_pelve


def medir_memoria():
    import radai_memory_history
    return radai_memory_history._sample()["private_max_mib"] * 1048576


def contornos(path):
    ds=pydicom.dcmread(str(path))
    nomes={str(r.ROINumber):str(r.ROIName) for r in ds.StructureSetROISequence}
    return {nomes[str(r.ReferencedROINumber)]:[(str(c.ContourGeometricType),
            tuple(str(x) for x in c.ContourData),
            tuple(str(i.ReferencedSOPInstanceUID) for i in c.ContourImageSequence))
            for c in r.ContourSequence] for r in ds.ROIContourSequence}


class Pos(unittest.TestCase):
    def test_tc(self):
        self.comparar("CT")

    def test_rm(self):
        self.comparar("MR")

    def test_ct_com_fonte_cubero(self):
        self.comparar("CT", cubero=True)

    def comparar(self, modalidade, cubero=False):
        with tempfile.TemporaryDirectory() as temp:
            raiz=Path(temp)
            serie=raiz/"serie"
            serie.mkdir()
            if modalidade=="MR":
                _serie_rm(str(serie))
            else:
                from test_engine import escreve_serie
                from datetime import datetime
                escreve_serie(str(serie), "FANTOMA_TC", datetime(2026,9,22,10,0), 24)
            ref=engine.load_sitk(str(serie))
            forma=tuple(reversed(ref.GetSize()))
            masks=_mascaras_de_pelve(forma)
            tags=dict(enumerate(masks,1))
            ml=np.zeros(forma,dtype=np.int16)
            for n,nome in tags.items():
                ml[masks[nome]]=n
            del masks
            resultados=[]
            lidos=[]
            for nome in ("pai","filho"):
                out=raiz/nome
                out.mkdir()
                task="total_mr" if modalidade=="MR" else "total_v3"
                saida=Saida(engine,serie,out,"RS_RadAI_teste.dcm",tasks=[task],modalidade=modalidade,
                            log=lambda s: print(s, flush=True) if "processo" in s else None)
                eventos=[]
                saida.ao_progresso = lambda tarefa, estado: eventos.append((tarefa, estado))
                raw=engine.MasksCruas(ml,tags)
                args=dict(cruas={task:raw},modo="auto", volume_hu=(sitk.GetArrayViewFromImage(ref) if modalidade=="CT" else None), arcos_costais_moose=False,
                          reto_jhu=False,coronaria_rocards=False)
                if cubero:
                    m=np.zeros(forma,dtype=bool)
                    z,y,x=[n//2 for n in forma]
                    m[z-2:z+3,y-6:y+7,x-8:x+9]=True
                    args["cruas"]["cubero_hn"]={"lips":engine.MascaraCompacta.de(m)}
                    args.update(modo="perso",tasks_marcadas=["cubero_hn"])
                t=time.monotonic()
                antes=medir_memoria()
                def recuo_local(*a,**k):
                    self.fail("O processo de acabamento recusou a máscara compacta.")
                retorno=(executar(saida,_local=recuo_local if cubero else None,**args)
                         if nome=="filho" else saida.full_e_oar(**args))
                if cubero:
                    self.assertIn("Lips_cub",contornos(retorno["entregue"]))
                print("POS",nome,"segundos",round(time.monotonic()-t,2),
                      "privados_delta_MiB",round((medir_memoria()-antes)/1048576,1),flush=True)
                self.assertEqual([e for e in eventos if e[0].startswith("__")],
                                 [("__pos", "completed"), ("__gravar", "running")])
                resultados.append(contornos(retorno["entregue"]))
                lidos.append(sorted(k for i,k in saida.rotulos_para_cache if i==id(raw)))
                self.assertEqual(saida.gravados,["oar"])
                self.assertTrue(saida.tamanhos_publicados)
            self.assertTrue(resultados[0])
            self.assertEqual(resultados[0],resultados[1])
            self.assertEqual(lidos[0],lidos[1])


if __name__=="__main__":
    unittest.main(verbosity=2)

