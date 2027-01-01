"""A estrutura ausente não condena o caso. Uma falha de execução continua parcial."""
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

PROGRAM = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(PROGRAM / "app"), str(PROGRAM / "tools")]
import radai_queue as Q
import radai_queue_state as fila


class Cartoes(unittest.TestCase):
    def test_detalhe_apenas_dados_locais_permitidos(self):
        fonte = dict(pid="QA-17", modalidade="CT", cortes=210, pasta="Q:/exames", nascimento="19000101")
        self.assertEqual(fila.detalhe_publico(fonte), {"pid": "QA-17", "modalidade": "CT", "cortes": 210})
        self.assertNotIn("pid", fila.detalhe_publico({"pid": "Q:\\exames"}))
        self.assertNotIn("pid", fila.CAMPOS_DO_ARQUIVO)

    def test_migracao_conservadora(self):
        c = dict(estado=Q.PARCIAL, tipo=Q.SERIE, origem=Q.RODAR_AGORA,
                 mensagem="ROI sem contorno válido: zygomatic_arch_left")
        self.assertTrue(fila._parcial_antiga_so_anatomica(c))
        for extra in ({"estado": Q.FALHOU}, {"motivo": "modelo indisponível"}, {"nao_contornavel":"TC inválida"},
                      {"faltou": ["mandible"]}, {"pendentes_por_memoria": [{"task": "total_v3"}]},
                      {"mensagem": c["mensagem"]+". Falha na conexão."},
                      {"mensagem": "Reto Johns Hopkins indisponível"}):
            self.assertFalse(fila._parcial_antiga_so_anatomica(dict(c, **extra)))

    def test_hora_do_fim_sobrevive_ao_fechar(self):
        c = Q.terminar({"id": "a", "tipo": Q.SERIE, "estado": Q.RODANDO}, Q.FALHOU)
        self.assertAlmostEqual(c["terminou_em"], time.time(), delta=5)
        self.assertEqual(fila._ao_arquivo(c)["terminou_em"], c["terminou_em"])
        self.assertNotIn("terminou_em", Q.terminar(c, Q.ESPERANDO))

    def test_motivo_da_falha_em_frase(self):
        from radai_falhas import frase_da_tela
        from radai_phrases import TABELA
        catalogo = {linha[0]: linha for linha in TABELA}
        for texto, comeco in (
                ("RuntimeError: achei so 0 corte(s) da serie em <caminho>", "Não achei as imagens"),
                ("RuntimeError: nao achei a pasta da serie (<caminho>", "Não achei as imagens"),
                ("FileNotFoundError: [Errno 2] No such file or directory: <caminho>", "Não achei as imagens"),
                ("RuntimeError: achei so 3 corte(s) da serie em <caminho>", "A pasta tem cortes de menos"),
                ("MemoryError:", "Faltou memória"),
                ("FalhaDaTask: Primeira excecao: MemoryError: DLL load failed", "Faltou memória"),
                ("adiada: o temporario tem 1.4 GB livres e a serie pede ~7.0 GB. Libere espaco no disco", "Faltou espaço"),
                ("OSError: [Errno 28] No space left on device", "Faltou espaço"),
                ("PermissionError: [Errno 13] Permission denied: <caminho>", "Falta permissão"),
                ("TimeoutError: a task total_v3 passou do tempo limite", "O processamento passou do tempo"),
                ("PesoIncompleto: falta o arquivo da rede", "O pacote de pesos"),
                ("RuntimeError: nenhuma estrutura gerada", "Nenhuma estrutura saiu"),
                ("ValueError: Geometria DICOM incompleta: confira os cortes.", "Os cortes desta série"),
                ("nao consegui abrir o pacote da serie (File is not a zip file)", "Não consegui abrir o ZIP"),
                ("ImportError: DLL load failed while importing _C", "O programa não consegue rodar"),
                ("ValueError: A série mudou após a seleção. Recarregue a pasta.", "A série mudou após a seleção."),
                (fila.FRASE_FECHOU_NO_MEIO, "o programa fechou no meio"),
                ("KeyError: 'total'", "O processamento parou por um erro"),
                ("", "O processamento parou por um erro")):
            with self.subTest(texto):
                frase = frase_da_tela(texto)
                self.assertTrue(frase.startswith(comeco), frase)
                self.assertEqual(len(set(catalogo[frase])), 12)
        self.assertTrue(frase_da_tela("RuntimeError: x", True).startswith("Parte do resultado"))
        self.assertEqual(frase_da_tela("completada às 10:20; substituiu a parcial", True), "", "a entrega parcial já tem frase própria")
        cartao = {"tipo": Q.SERIE, "estado": Q.FALHOU, "mensagem": "MemoryError: x"}
        tela, recusada = fila.para_tela([cartao, dict(cartao, nao_contornavel="A série tem um arquivo só.")])
        self.assertEqual((tela["mensagem"], recusada["tela"]), ("MemoryError: x", "A série tem um arquivo só."))
        self.assertTrue(tela["tela"].startswith("Faltou memória"))

    def test_vigia_nao_mistura_series(self):
        cards=[dict(id=i, estado=Q.RODANDO, tipo=Q.SERIE, executor=Q.VIGIA, origem=Q.VIGIA, uid=i)
               for i in ("A","B")]
        with patch.object(fila,"_CARDS",cards), patch.object(fila,"_mudou"):
            fila.progresso_vigia("A",["hnlnl"],"running")
            fila.progresso_vigia("A",["hnlnl"],"completed")
            fila.progresso_vigia("A",["__pos"],"running")
            self.assertEqual(cards[0]["andamento"]["tarefas"], {"hnlnl":"completed","__pos":"running"})
            self.assertNotIn("andamento",cards[1])

    def test_entrega_real_com_roi_ausente_e_falha_independente(self):
        import engine
        import pydicom
        from radai_output import Saida
        from test_hn_study_protocol import series, cube
        with tempfile.TemporaryDirectory() as tmp:
            raiz = Path(tmp)
            series(raiz / "CT")
            out = raiz / "out"
            out.mkdir()
            s = Saida(engine, raiz / "CT", out, "RS_RadAI_qa.dcm", tasks=["total_v3"], modalidade="CT")
            eventos = []
            s.ao_progresso = lambda nome, estado: eventos.append((nome,estado))
            with patch.object(engine,"curar",side_effect=lambda m, extras, log=None:(dict(m),{k:"ts" for k in m})), \
                 patch.object(engine,"preparar_full",side_effect=lambda m,**kwargs:(dict(m),{})):
                res = s.full_e_oar({"total_v3":{"brain":cube(8,25,25)}}, modo="perso",
                                    protocolo={"modalidade":"CT","estruturas":["brain","zygomatic_arch_left"]},
                                    prv_da=False, arcos_costais_moose=False, reto_jhu=False)
            ds = pydicom.dcmread(res["entregue"])
            self.assertTrue(ds.ROIContourSequence)
            self.assertIn("zygomatic_arch_left",res["rois_sem_contorno"])
            self.assertIsNone(res["parcial"])
            self.assertEqual(eventos[-2:],[("__pos","completed"),("__gravar","running")])
            nome_gravado = str(ds.StructureSetROISequence[0].ROIName)
            propostas = {"brain": nome_gravado, "estrutura_esperada": "ausente_no_DICOM"}
            conferidas = s._publicar_entrega(res["entregue"], out / "releitura.dcm", propostas)
            self.assertEqual(conferidas, {"brain": nome_gravado})
            self.assertEqual(s.ausentes_no_rt, ["estrutura_esperada"])
            c = Q.novo_card(Q.SERIE, uid="1.2.3")
            self.assertEqual(fila._aplicar_desfecho(c,Q.PRONTO,sem_estrutura=res["rois_sem_contorno"])["estado"],Q.PRONTO)
            self.assertEqual(fila._aplicar_desfecho(c,Q.PRONTO,faltou=["hnlnl"])["estado"],Q.PARCIAL)

if __name__=="__main__":
    unittest.main(verbosity=2)
