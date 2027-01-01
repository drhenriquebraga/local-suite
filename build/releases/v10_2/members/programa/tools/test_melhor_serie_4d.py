"""A melhor série de um exame com 4D: completa fora do ciclo, depois a média, depois uma fase."""
import os
from pathlib import Path
import sys
import tempfile
import unittest

APP = Path(__file__).resolve().parents[1] / "app"
sys.path[:0] = [str(APP), str(Path(__file__).resolve().parent)]
sys.stdout.reconfigure(encoding="utf-8")
import _cleanup
_cleanup.adotar_prefixo("radai_melhor4d_")
os.environ["RADAI_CALIB_DIR"] = _cleanup.temporaria("radai_melhor4d_")
import radai_lung_4d as quatro_d
import radai_triage as triagem


def serie(uid, desc, cortes, esp, hora="101500", **mais):
    return dict({"uid": uid, "desc": desc, "cortes": cortes, "count": cortes, "espessura_mm": esp,
                 "modalidade": "CT", "axial": True, "estudo": "E1", "date": "20261230", "hora": hora}, **mais)


def fases(passo=5, molde="4D 4D RG Ph %d%%/2640ms CTA 3.0", ate=95, **mais):
    return [serie("F%d" % p, molde % p, 104 + i % 3, 3.29, "1016%02d" % i, **mais)
            for i, p in enumerate(range(0, ate + 1, passo))]


TORAX = serie("TORAX", "VOLUME_TORAX_SBRT VOLUME_TORAX_SBRT Lung 1.0", 379, 1.0, "100200")
MEDIA = serie("MEDIA", "4D 4D AVG 3.0", 105, 3.29, "101700")
MIP = serie("MIP", "4D 4D MIP 3.0", 105, 3.29, "101800")
MINIP = serie("MINIP", "4D MinIP 3.0", 105, 3.29, "101900")


def recomendada(series):
    fora = [x for x in triagem.escolher_para_contorno(series) if x["sugerida"]]
    assert len(fora) == 1, [x["uid"] for x in fora]
    return fora[0]


class MelhorSerie(unittest.TestCase):
    def test_caso_do_medico_a_completa_ganha_das_vinte_fases(self):
        x = recomendada(fases() + [TORAX])
        self.assertEqual(x["uid"], "TORAX")
        self.assertIn("fora do ciclo respiratório", x["porque_sugerida"])
        self.assertIn("20 fases", x["porque_sugerida"])

    def test_a_completa_ganha_da_media_e_das_projecoes(self):
        self.assertEqual(recomendada(fases() + [MEDIA, MIP, MINIP, TORAX])["uid"], "TORAX")

    def test_sem_completa_a_media(self):
        x = recomendada(fases() + [MIP, MEDIA, MINIP])
        self.assertEqual(x["uid"], "MEDIA")
        self.assertIn("média das 20 fases", x["porque_sugerida"])

    def test_media_vale_tambem_com_poucas_fases(self):
        self.assertEqual(recomendada(fases(25, ate=75) + [MEDIA])["uid"], "MEDIA")

    def test_completa_de_outra_regiao_nao_ganha_da_media(self):
        cranio = serie("CRANIO", "CRANIO 1.0", 180, 1.0, "102500")
        self.assertEqual(recomendada(fases() + [MEDIA, cranio])["uid"], "MEDIA")
        self.assertTrue(recomendada(fases() + [cranio])["uid"].startswith("F"))

    def test_so_fases_fica_a_do_meio_do_ciclo(self):
        x = recomendada(fases())
        self.assertEqual(x["uid"], "F50")
        self.assertIn("fase do 4D", x["porque_sugerida"])

    def test_projecao_nunca(self):
        self.assertEqual(triagem.escolher_simulacao([MIP, MINIP]), {})

    def test_projecao_com_nome_colado_ou_variante_nunca_ganha(self):
        for nome in ("tMIP 3.0", "Min IP 3.0", "MIN-IP 3.0", "Max IP", "MIP3.0", "MIPs", "4DMIP", "MIP_4D", "MIP10", "tMinIP",
                     "Maximum Intensity", "MIN_IP", "Intensidade MIP", "4D MAX", "4D Min 3.0"):
            projecao = serie("PROJ", nome, 105, 3.29, "230000")
            self.assertEqual(recomendada(fases() + [projecao, TORAX])["uid"], "TORAX", nome)
            self.assertEqual(recomendada(fases() + [projecao, MEDIA])["uid"], "MEDIA", nome)
            self.assertEqual(recomendada(fases() + [projecao])["uid"], "F50", nome)

    def test_projecao_sem_nome_e_reconhecida_pelo_cabecalho(self):
        for tipo in ("DERIVED\\SECONDARY\\AXIAL\\MIP", "DERIVED\\PRIMARY\\MIN_IP", "DERIVED\\SECONDARY\\MAX_IP"):
            projecao = serie("PROJ", "TORAX 3.0", 95, 3.6, "230000", tipo_imagem=tipo)
            self.assertEqual(recomendada(fases() + [projecao, MEDIA])["uid"], "MEDIA", tipo)
            self.assertEqual(recomendada(fases() + [projecao])["uid"], "F50", tipo)

    def test_media_com_nome_colado_ou_so_no_cabecalho(self):
        for nome in ("AVG3.0", "AVGIP", "AveIP", "4DAVG", "MeanIP", "MEAN 3.0", "MÉDIA 3.0", "AIP 3.0"):
            x = recomendada(fases() + [serie("M", nome, 105, 3.29), MIP])
            self.assertEqual(x["uid"], "M", nome)
            self.assertIn("média das 20 fases", x["porque_sugerida"], nome)
            self.assertEqual(recomendada(fases() + [serie("M", nome, 105, 3.29, "230000"), TORAX])["uid"], "TORAX", nome)
        x = recomendada(fases() + [serie("M", "TORAX 3.0", 105, 3.29, tipo_imagem="DERIVED\\SECONDARY\\AXIAL\\AVERAGE")])
        self.assertIn("média das 20 fases", x["porque_sugerida"])

    def test_completa_fina_ganha_da_fase_e_da_media(self):
        for esp, cortes in ((0.5, 760), (0.625, 560), (0.8, 440)):
            fina = serie("FINA", "TORAX", cortes, esp, "090000")
            x = recomendada(fases() + [MEDIA, fina])
            self.assertEqual(x["uid"], "FINA", esp)
            self.assertIn("série completa", x["porque_sugerida"])
            self.assertEqual(recomendada(fases() + [fina, TORAX])["uid"], "TORAX", "havendo as duas, a de 1 mm")

    def test_a_ausencia_da_completa_so_e_dita_quando_e_verdade(self):
        ausencia = ("não há neste exame", "nem uma série completa")
        longa = serie("LONGA", "CORPO INTEIRO 3.0", 360, 3.0)
        cita = serie("CITA", "4D RECON 2.0", 190, 2.0)
        igual = serie("IGUAL", "TORAX 3.0", 105, 3.29, "230000")
        for outra in (longa, cita, igual):
            x = recomendada(fases() + [MEDIA, outra])
            self.assertEqual(x["uid"], "MEDIA", outra["uid"])
            self.assertFalse(any(a in x["porque_sugerida"] for a in ausencia), x["porque_sugerida"])
            self.assertIn("não deu para confirmar", x["porque_sugerida"])
        for outra in (cita, igual):
            x = recomendada(fases() + [outra])
            self.assertEqual(x["uid"], outra["uid"])
            self.assertNotIn("fora do ciclo", x["porque_sugerida"])
        x = recomendada(fases() + [MEDIA, serie("LIVRE", "LIVRE PRE 4D 2.0", 190, 2.0)])
        self.assertEqual(x["uid"], "LIVRE")

    def test_rm_do_mesmo_estudo_nao_e_fase_nem_completa(self):
        rm = serie("RM", "T1 RESP 30%", 200, 1.2, "230000", modalidade="MR")
        linhas = {x["uid"]: x for x in triagem.escolher_para_contorno(fases() + [MEDIA, rm])}
        self.assertTrue(linhas["MEDIA"]["sugerida"])
        self.assertNotIn("ciclo_4d", linhas["RM"])

    def test_o_vigia_aceita_a_media_marcada_como_derivada_no_aparelho(self):
        import radai_batch
        import radai_watcher
        from pydicom.dataset import Dataset
        lote, vigia = {}, {}
        for s in fases(10, ate=90) + [MEDIA]:
            ds = Dataset()
            ds.SeriesInstanceUID, ds.StudyInstanceUID, ds.Modality, ds.SeriesDescription = s["uid"], "1.2", "CT", s["desc"]
            ds.ImageType = ["DERIVED", "SECONDARY", "AXIAL", "AVERAGE"] if s["uid"] == "MEDIA" else ["ORIGINAL", "PRIMARY", "AXIAL"]
            radai_batch._juntar(lote, ds, "P")
            lote[s["uid"]].update(cortes=s["cortes"], espessura_mm=3.29, estudo="E1")
            rec = {"desc": s["desc"], "modality": "CT", "count": s["cortes"], "esp_dec": 3.29, "estudo": "E1", "uid": s["uid"]}
            radai_watcher._orientacao_e_cor(rec, ds)
            vigia[s["uid"]] = rec
        self.assertEqual(list(radai_watcher.escolher_simulacao(vigia)), ["MEDIA"])
        self.assertEqual(recomendada(list(lote.values()))["uid"], "MEDIA")
        self.assertTrue(triagem.captura_secundaria(["DERIVED", "SECONDARY", "SCREEN SAVE"]))
        self.assertTrue(triagem.captura_secundaria(["DERIVED", "SECONDARY", "AVERAGE"], "1.2.840.10008.5.1.4.1.1.7"))

    def test_inspiracao_e_expiracao_num_grupo_e_dois_4d_em_dois(self):
        def grupos(series):
            fora = {}
            for x in triagem.escolher_para_contorno(series):
                fora.setdefault(x.get("ciclo_4d"), []).append(x["uid"])
            return sorted(len(v) for v in fora.values())
        ex = [serie("E%d" % p, "Thorax 4D 3.0 B30f %d%% Ex" % p, 105, 3.0, "1000%02d" % p) for p in (0, 25, 50)]
        ins = [serie("I%d" % p, "Thorax 4D 3.0 B30f %d%% In" % p, 105, 3.0, "1001%02d" % (p % 60)) for p in (100, 50, 25)]
        self.assertEqual(grupos(ex + ins), [6])
        outro = [dict(f, uid="B" + f["uid"], hora="15" + f["hora"][2:]) for f in fases(10, ate=90)]
        self.assertEqual(grupos(fases(10, ate=90) + outro), [10, 10])

    def test_coracao_e_contraste_nao_viram_4d(self):
        sem = serie("SEM", "TORAX SEM CONTRASTE 1.0", 300, 1.0)
        for nome in ("TORAX CONTRASTE FASE 50%", "ABD PORTAL PHASE 70% ASIR 3.0", "SAFIRE 50% IN 3.0"):
            x = recomendada([serie("X", nome, 105, 3.0, "110000"), sem])
            self.assertEqual(x["uid"], "X", nome)
            self.assertNotIn("4D", x["porque_sugerida"], nome)
        coracao = [serie("C%d" % p, "Cardiac Ph %d%% 1.0" % p, 140, 1.0, "11%02d00" % (p % 60)) for p in range(0, 100, 10)]
        fc = [serie("S%d" % i, "TORAX 100%% FC%d 2.0" % i, 150, 2.0) for i in range(5)] + [
            serie("Z%d" % i, "ABD %d 1.0" % i, 300, 1.0) for i in range(5)]
        for exame in (coracao + [sem], fc):
            self.assertFalse(any("ciclo_4d" in x for x in triagem.escolher_para_contorno(exame)))

    def test_entre_completas_a_que_cobre_mais_ganha_da_recente(self):
        curta = serie("CURTA", "TORAX 1.0 B", 330, 1.0, "110000")
        self.assertEqual(recomendada(fases() + [TORAX, curta])["uid"], "TORAX")
        self.assertEqual(recomendada([dict(TORAX), curta])["uid"], "TORAX")

    def test_o_vigia_escolhe_a_mesma(self):
        import radai_watcher
        for grupo in (fases() + [MEDIA, TORAX], fases() + [MEDIA], fases()):
            pelo_lote = recomendada(grupo)
            vigia = {}
            for s in grupo:
                v = {k: s[k] for k in ("uid", "desc", "count", "estudo", "date", "axial")}
                v.update(modality="CT", dir="P/" + s["uid"], z0=0.0, z1=s["espessura_mm"] * (s["count"] - 1),
                         esp_dec=None)
                vigia[s["uid"]] = v
            self.assertEqual(radai_watcher.escolher_simulacao(vigia),
                             {pelo_lote["uid"]: pelo_lote["porque_sugerida"]})

    def test_o_cabecalho_basta(self):
        sem_nome = [dict(f, desc="TORAX 3.0", fase_cabecalho=float(i * 5)) for i, f in enumerate(fases())]
        self.assertEqual(recomendada(sem_nome + [TORAX])["uid"], "TORAX")

    def test_a_tela_recebe_as_fases_num_grupo_so_e_a_media_marcada(self):
        linhas = {x["uid"]: x for x in triagem.escolher_para_contorno(fases() + [MEDIA, TORAX])}
        self.assertEqual(len({linhas["F%d" % p]["ciclo_4d"] for p in range(0, 100, 5)}), 1)
        self.assertEqual(linhas["F95"]["fase_4d"], 95.0)
        self.assertTrue(linhas["MEDIA"]["media_4d"])
        self.assertNotIn("ciclo_4d", linhas["TORAX"])
        self.assertNotIn("media_4d", linhas["TORAX"])

    def test_exame_comum_com_porcentagem_no_nome_nao_vira_4d(self):
        comum = [serie("A", "TORAX ASiR 40% 3.0", 110, 3.0), serie("B", "TORAX CONTRASTE 50% 5.0", 66, 5.0),
                 serie("C", "TORAX 100% FC51 1.0", 330, 1.0)]
        self.assertEqual(recomendada(comum)["uid"], "B")
        self.assertFalse(any("ciclo_4d" in x for x in triagem.escolher_para_contorno(comum)))


class LeituraDaFase(unittest.TestCase):
    def test_nomes_de_varios_fabricantes(self):
        for nome, valor in (("4D 4D RG Ph 95%/2403ms CTA 3.0", 95), ("4D 4D RG Ph 0%/2640ms CTA 3.0", 0),
                            ("T=50%", 50), ("CT 4D T=0%", 0), ("Gated, 30.0%", 30), ("Gated 30.0%", 30),
                            ("Thorax 4D 3.0 B30f 0% EX", 0), ("50% In", 50), ("4D_THORAX_70%", 70),
                            ("Resp 12,5%", 12.5), ("4D ASiR 40% T=20%", 20)):
            self.assertEqual(quatro_d.ler_fase({"SeriesDescription": nome}), (float(valor), True), nome)

    def test_4d_com_contraste_continua_4d(self):
        self.assertEqual(quatro_d.fase_respiratoria(
            {"SeriesDescription": "4D RG Ph 40%/2403ms CTA 3.0", "ContrastBolusAgent": "IODO"}), 40)

    def test_o_que_nao_e_fase(self):
        for nome in ("AVG 40%", "4D_AVG", "4D MIP 50%", "4D MÉDIA 0-90%", "CONTRASTE 40%", "ASiR 40%", "ASIR-V 50%",
                     "iDose 40%", "Coronarias 75%", "CTA CARDIACA BestDiast 75%", "CTA CORONARY GATED 75%",
                     "CTA CORONARIA Ph 75%", "CARDIAC Ph 40%", "CTA Gated 40%", "tMIP 0-90%", "4D MIP3.0 0-90%", "R-R 40%", "TORAX 1.0", "Ph 150%"):
            self.assertIsNone(quatro_d.fase_respiratoria({"SeriesDescription": nome}), nome)

    def test_numero_sem_dizer_de_que_fica_sem_certeza(self):
        self.assertEqual(quatro_d.ler_fase({"SeriesDescription": "CT THORAX 30%"}), (30.0, False))

    def test_as_duas_varreduras_leem_a_fase_do_cabecalho(self):
        import radai_batch
        import radai_watcher
        from pydicom.dataset import Dataset
        ds = Dataset()
        ds.SeriesInstanceUID, ds.StudyInstanceUID, ds.Modality = "1.2.3", "1.2", "CT"
        ds.NominalPercentageOfRespiratoryPhase = 30.0
        achados, rec = {}, {}
        radai_batch._juntar(achados, ds, "P")
        radai_watcher._orientacao_e_cor(rec, ds)
        self.assertEqual((achados["1.2.3"]["fase_cabecalho"], rec["fase_cabecalho"]), (30.0, 30.0))
        for campos in (radai_batch._TAGS, radai_watcher.TAGS_UTEIS):
            self.assertIn("NominalPercentageOfRespiratoryPhase", campos)


if __name__ == "__main__":
    pasta = tempfile.TemporaryDirectory()
    os.environ.setdefault("RADAI_CONFIG", os.path.join(pasta.name, "config.txt"))
    unittest.main(verbosity=1)
