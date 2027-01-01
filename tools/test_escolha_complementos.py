"""Verifica o rascunho real do Rodar agora e seu trânsito até o planejador de entrega."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

APP = Path(__file__).resolve().parents[1] / "app"
sys.path.insert(0, str(APP))
import radai_batch as lote
import radai_config as config


class Complementos(unittest.TestCase):
    def test_prv_da_embutido_sem_aceite_proprio_com_referencia_braga(self):
        ct = lote.opcoes_da_tela("CT")
        linha, = [it for it in ct["tasks"] if it["task"] == "prv_da"]
        self.assertNotIn("plugin_bloqueado", linha)
        self.assertEqual(linha["fonte_breve"], "Braga")
        self.assertIn("Dr. Henrique Braga", lote.COMPLEMENTOS_CT["prv_da"]["ajuda"])
        self.assertIn("Rascunho sujeito a revisão médica", lote.COMPLEMENTOS_CT["prv_da"]["ajuda"])
        self.assertTrue({"torax", "mama", "torax_mama", "sbrt_pulmao"} <= set(lote.COMPLEMENTOS_CT["prv_da"]["protocolos"]))
        proprio = {"id":"antigo", "nome":"Estação", "modalidade":"CT", "estruturas":["heart","prv_da"],
                   "merges":[{"nome":"CoracaoDA", "de":["heart","prv_da"]}]}
        pedido = {"modalidade":"CT", "modo":"perso", "protocolo_proprio":"antigo",
                  "tasks":{"prv_da":1}, "tasks_marcadas":["prv_da"]}
        with patch.object(lote, "protocolo_proprio_da_escolha", return_value=proprio):
            previa = lote.previa_da_entrega(pedido)
        self.assertTrue(previa["complementos_previstos"]["prv_da"])
        self.assertEqual({it["chave"] for it in previa["oar"]["estruturas"]}, {"heart", "prv_da", "uniao:CoracaoDA"})
        fontes = []
        for nome in ("_linhaTask", "_ehAchado", "_swHTML", "_ajHTML", "_nomeNaTela", "complementoLigado"):
            inicio = lote.PAGINA.index("function " + nome + "(")
            proxima = lote.PAGINA.index("\nfunction ", inicio + 1)
            fontes.append(lote.PAGINA[inicio:proxima])
        script = "\n".join(fontes) + "\nconst esc=String, window={}; const t=" + json.dumps(linha) + """
t.instalado=true;
const html=_linhaTask(t,true,false,true);
console.log(JSON.stringify({html,ligado:complementoLigado({}, {complementos:{prv_da:true}},t)}));
"""
        proc = subprocess.run([shutil.which("node") or "node","-"], input=script, capture_output=True,
                              text=True, encoding="utf8", timeout=10, check=True)
        estado = json.loads(proc.stdout)
        self.assertTrue(estado["ligado"])
        self.assertRegex(estado["html"], r'<input [^>]+ checked disabled>')
        self.assertIn('<em class="p4-fonte">Braga</em>', estado["html"])
        self.assertRegex(estado["html"], r'<button (?![^>]*disabled)[^>]*data-p4-aj="task"[^>]*>\?</button>')

    def test_rascunho_de_protocolo_antigo_e_sbrt(self):

        with tempfile.TemporaryDirectory() as pasta, patch.dict(os.environ, {"RADAI_CONFIG": str(Path(pasta) / "config.txt")}):
            antigo = {"id": "meu-protocolo-v1", "nome": "Minha pelve", "modalidade": "CT",
                      "estruturas": ["urinary_bladder", "rectum"], "merges": []}
            p = Path(pasta) / config.NOME_DOS_PROTOCOLOS
            n = Path(pasta) / config.NOME_DOS_NOMES
            p.write_text(json.dumps({"protocolos": [antigo]}), encoding="utf8")
            n.write_text(json.dumps({"modo": "proprios", "nomes": {"Bladder": "Vesica_A"}}), encoding="utf8")
            originais = p.read_bytes(), n.read_bytes()
            ct = lote.opcoes_da_tela("CT")
            self.assertIn(antigo["id"], {it["id"] for it in ct["protocolos_proprios"]})
            self.assertEqual(config.nomes_proprios(), {"Bladder": "Vesica_A"})
            rm = lote.opcoes_da_tela("MR")
            self.assertFalse(set(lote.COMPLEMENTOS_CT) & {t["task"] for t in rm["tasks"]})
            tarefas = [ct["base_item"]["task"], *(t["task"] for t in ct["tasks"])]
            self.assertEqual(len(tarefas), len(set(tarefas)))
            pelvicas = {"lnl_pelvis_m", "lnl_pelvis_f", "lnl_pelvis_reto", "lnl_pelvis_loja"}
            self.assertTrue(pelvicas <= set(tarefas))
            self.assertEqual(len(set(tarefas) - pelvicas), 29)
            self.assertEqual(sum(it["task"] == "prv_da" for it in ct["tasks"]), 1)
            for t in ct["tasks"]:
                if t.get("complemento"):
                    t["instalado"] = True
            for grupo in ct["comparacao"]:
                grupo["instalado"] = True
                for t in grupo.get("tarefas", ()):
                    t["instalado"] = True
            script = self._escolher(ct)
            r = subprocess.run([shutil.which("node") or "node", "-"], input=script,
                               text=True, encoding="utf8", capture_output=True, timeout=20)
            self.assertEqual(r.returncode, 0, r.stderr)
            resultados = json.loads(r.stdout)
            self.assertEqual(lote.escolha_da_serie(resultados["pelve_sem_jhu"])["tasks"]["jhu_rectum"], 0)
            for nome in ("sbrt_pulmao", "sbrt_figado"):
                estado = resultados[nome]
                self.assertTrue(estado["padrao"])
                self.assertNotIn("moose_ribs", estado["antes"]["tasks"])
                self.assertEqual(estado["antes"]["tasks_marcadas"], [])
                serie = lote._com_escolhas_da_tela({"series": [estado["depois"]]})[0]
                e = lote.escolha_da_serie(serie)
                self.assertEqual(e["protocolos"], (nome,))
                self.assertTrue(e["personalizado_derivado"])
                self.assertEqual(e["tasks"]["moose_ribs"], 0)
                self.assertEqual(estado["antes"]["tasks"], {k: v for k,v in estado["depois"]["tasks"].items()
                                                            if k != "moose_ribs"})
                self.assertTrue(lote.torax_pedido(serie))
                self.assertNotIn("moose_ribs", lote.tasks_iniciais(serie)[0])
                self.assertEqual(estado["depois"]["protocolos"], [])
            custom = lote.escolha_da_serie(resultados["proprio"])
            self.assertEqual(custom["protocolo_proprio"], antigo["id"])
            self.assertTrue(custom["personalizado_derivado"])
            self.assertIn("moose_ribs", custom["tasks_marcadas"])
            self.assertFalse(set(lote.tasks_do_perso(custom)) & set(lote.COMPLEMENTOS_CT))
            self.assertEqual(lote.protocolo_proprio_da_escolha(custom)["nome"], antigo["nome"])
            self.assertEqual(lote.protocolo_proprio_da_escolha(custom)["estruturas"], antigo["estruturas"])
            self.assertEqual((p.read_bytes(), n.read_bytes()), originais)
            for nome in ("da_task_off", "da_estrutura_off"):
                escolha = lote.escolha_da_serie(resultados[nome])
                self.assertFalse(lote.prv_da_solicitado(escolha))
                self.assertIn("prv_da", escolha["oar_fora"])
                self.assertEqual(escolha["tasks"]["prv_da"], 0)
            self.assertTrue(lote.prv_da_solicitado(lote.escolha_da_serie(resultados["da_reposta"])))
            self.assertNotIn("prv_da", resultados["da_novo_protocolo"]["tasks"])
            self.assertNotIn("prv_da", resultados["da_novo_protocolo"]["oar_fora"])
            self.assertTrue(resultados["uniao_ativa"])
            self.assertEqual(resultados["uniao_optout"]["tasks"]["moose_ribs"], 0)

            self.assertTrue(resultados["full_automatico"])
            self.assertEqual(resultados["full_manual"]["tasks_marcadas"], ["moose_ribs", "jhu_rectum"])
            self._verificar_comparadores(resultados)
            self._verificar_quiasma(resultados["quiasma"])

    def _verificar_quiasma(self, r):
        """Acompanha o encéfalo em TC do Buti nos protocolos de crânio e de cabeça e pescoço, e a chave dele só o desliga."""
        liga = lambda caso: (r[caso]["buti"], r[caso]["braga"])
        for caso in ("cranio", "cabeca_pescoco", "cabeca_pescoco_simples"):
            self.assertEqual(liga(caso), (True, True), caso)
        self.assertEqual(liga("torax"), (False, False))
        self.assertEqual(liga("so_braga_fora"), (True, False))
        self.assertEqual(liga("sem_buti"), (False, False))
        self.assertEqual(liga("buti_de_volta"), (True, True))
        self.assertEqual(liga("torax_com_braga"), (True, True))
        self.assertEqual(liga("sem_peso"), (True, False))
        for caso, pede, hipofise in (("cranio", True, True), ("so_braga_fora", False, False),
                                     ("buti_de_volta", True, True), ("torax_com_braga", True, True)):
            escolha = lote.escolha_da_serie(lote._com_escolhas_da_tela({"series": [r[caso]["pedido"]]})[0])
            self.assertEqual(lote.quiasma_solicitado(escolha), pede, caso)
            self.assertTrue(lote.motores_do_perso(escolha)["cranio_ct"], caso)
            chaves = {it["chave"] for it in lote.previa_da_entrega(r[caso]["pedido"])["oar"]["estruturas"]}
            self.assertIn("optic_chiasm", chaves, caso)
            self.assertEqual("pituitary" in chaves, hipofise, caso)

    def _verificar_comparadores(self, resultados):
        import radai_moose_engine as moose
        import SimpleITK as sitk
        for caso, esperados in (("legado",("body_composition",)), ("sem_corpo",()),
                                ("corpo",("body_composition",)), ("nenhum",())):
            recebida = lote._com_escolhas_da_tela({"series":[resultados["comparadores"][caso]]})[0]
            e = lote.escolha_da_serie(recebida)
            self.assertEqual(lote.comparadores_moose(e), esperados)
            self.assertEqual(lote.motores_da_serie(recebida)[0]["mse"], bool(esperados))
            if not esperados:
                continue
            with patch.object(moose, "disponivel", return_value=(True,"")), \
                 patch.object(moose, "rodar", return_value=(True,"")) as rodar, \
                 patch.object(moose, "masks_da_saida", return_value={}):
                moose.contornar(".", ref=sitk.Image(3,3,3,sitk.sitkInt16), modelos=lote.comparadores_moose(e))
            self.assertCountEqual([c.args[0] for c in rodar.call_args_list], esperados)
        mr = dict(resultados["comparadores"]["corpo"], modalidade="MR")
        self.assertFalse(lote.comparadores_moose(lote.escolha_da_serie(mr)))

    @staticmethod
    def _escolher(ct):

        nomes = ("_ppsDaSerie", "_ppDaSerie", "vertebrasDaSerie", "_escolheVertebras", "_ppDeBase", "_vertebrasGuardadas", "_protocoloDasVertebras", "_travadasPeloPp", "_porTask", "_arrastavel",
                 "_levadas", "complementoLigado", "tasksLigadas", "_acompanhantes", "_soAsDele", "ligarProtocolo",
                 "ligarProtocoloProprio", "ligarSelecaoLivre", "chaveDaTask", "tasksDeFabrica",
                 "protocolosLigados", "protocolos3dLigados", "chavesDeFabrica", "chavesFinais", "_compBloqueada",
                 "comparacaoDe", "mudarComparador", "reiniciarProtocolo", "payloadDaSerie", "_tirarDoOar",
                 "_protocolo", "_pecasDaSerie", "_pecaLigada", "_somaMudou", "_neuroLigadas", "_drenagensDaMama",
                 "_ligadoNaChave")
        fontes = []
        for nome in nomes:
            start = lote.PAGINA.index("function " + nome + "(")
            fim = re.search(r"\n(?:function |var |// GUARDA:|@[A-Z0-9_]+@)", lote.PAGINA[start:])
            fontes.append(lote.PAGINA[start:start + fim.start()])
        return "\n".join(fontes) + "\nconst opt=" + json.dumps(ct, ensure_ascii=True) + """
const CAMPOS_DA_ESCOLHA=[], s={modalidade:'CT'}, resultado={};
function _opcDaSerie(){return opt}
function modoDe(){return 'perso'}
function modalidadeDe(s){return s.modalidade}
let e; function escolhaDe(){return e}
function inicio(){return {modo:'perso',prot:{},p3d:{},mao:{},comp:{},oar_fora:{},marcadas:{},complementos:{}}}
for(const cod of ['sbrt_pulmao','sbrt_figado']){
  e=inicio(); ligarProtocolo(s,e,cod,true);
  const antes=payloadDaSerie(s), padrao=!!tasksLigadas(s,e).moose_ribs;
  chaveDaTask(s,e,'moose_ribs',false);
  resultado[cod]={antes,padrao,depois:payloadDaSerie(s)};
}
e=inicio(); ligarProtocolo(s,e,'prostata',true);
chaveDaTask(s,e,'jhu_rectum',false); resultado.pelve_sem_jhu=payloadDaSerie(s);
e=inicio(); ligarProtocoloProprio(s,e,true,'meu-protocolo-v1');
chaveDaTask(s,e,'moose_ribs',true);
resultado.proprio=payloadDaSerie(s);
e=inicio(); e.destinos_complementos={moose_ribs:true}; e.oar_fora={ribs_left:true,ribs_right:true};
resultado.uniao_ativa=!!tasksLigadas(s,e).moose_ribs;
chaveDaTask(s,e,'moose_ribs',false); resultado.uniao_optout=payloadDaSerie(s);
e=inicio(); ligarProtocolo(s,e,'sbrt_pulmao',true); e.anatomia_geral_full=true;
resultado.full_automatico=!!tasksLigadas(s,e).moose_ribs;
chaveDaTask(s,e,'moose_ribs',true); chaveDaTask(s,e,'jhu_rectum',true);
resultado.full_manual=payloadDaSerie(s);
e=inicio(); ligarProtocolo(s,e,'sbrt_pulmao',true);
e.coracao_na_entrega=true; e.destinos_complementos={prv_da:true};
chaveDaTask(s,e,'prv_da',false); resultado.da_task_off=payloadDaSerie(s);
const SERIES=[s], PREV_ULT={};
function chaveDe(){return 's'}
function pedirPrevia(){} function pintarCarrinho(){}
const botao={closest:()=>({getAttribute:()=>0,querySelectorAll:()=>[]}),getAttribute:()=>'prv_da'};
_tirarDoOar(botao,false); resultado.da_reposta=payloadDaSerie(s);
_tirarDoOar(botao,true); resultado.da_estrutura_off=payloadDaSerie(s);
ligarProtocolo(s,e,'sbrt_figado',true); resultado.da_novo_protocolo=payloadDaSerie(s);
e=inicio(); e.comp={mse:1};
resultado.comparadores={legado:payloadDaSerie(s)};
mudarComparador(s,e,'mse_body_composition',false,'mse');
resultado.comparadores.sem_corpo=payloadDaSerie(s);
mudarComparador(s,e,'mse',true,null);
resultado.comparadores.corpo=payloadDaSerie(s);
mudarComparador(s,e,'mse',false,null);
resultado.comparadores.nenhum=payloadDaSerie(s);
const quiasma=resultado.quiasma={}, doQuiasma=opt.tasks.find(t=>t.task==='quiasma_hipofise');
function anotar(caso){const on=tasksLigadas(s,e); quiasma[caso]={buti:!!on.cranio_ct,braga:!!on.quiasma_hipofise,pedido:payloadDaSerie(s)}}
for(const cod of ['cabeca_pescoco','cabeca_pescoco_simples','torax','cranio']){e=inicio(); ligarProtocolo(s,e,cod,true); anotar(cod)}
doQuiasma.instalado=false; anotar('sem_peso'); doQuiasma.instalado=true;
chaveDaTask(s,e,'quiasma_hipofise',false); anotar('so_braga_fora');
chaveDaTask(s,e,'cranio_ct',false); anotar('sem_buti');
chaveDaTask(s,e,'cranio_ct',true); anotar('buti_de_volta');
e=inicio(); ligarProtocolo(s,e,'torax',true); chaveDaTask(s,e,'quiasma_hipofise',true); anotar('torax_com_braga');
console.log(JSON.stringify(resultado));"""

    def test_coronaria_so_acompanha_destino_cardiaco(self):
        for serie, presente, retirada in (
                ({}, True, False),
                ({"modo": "perso", "protocolos": ["sbrt_pulmao"]}, True, False),
                ({"modo": "perso", "tasks": {"prv_da": 0}}, False, True),
                ({"modo": "perso", "oar_fora": ["prv_da"]}, False, True),
                ({"modo": "perso", "oar_fora": ["heart"]}, False, False),
                ({"modo": "perso", "tasks": {"prv_da": 1}, "oar_fora": ["heart"]}, True, False),
                ({"modo": "perso", "anatomia_geral_full": True}, True, False),
                ({"modo": "perso", "anatomia_geral_full": True, "tasks": {"prv_da": 0}}, False, True),
                ({"modo": "perso", "anatomia_geral_full": True, "tasks": {"prv_da": 1}}, True, False),
                ({"modalidade": "MR"}, False, False)):
            with self.subTest(serie=serie):
                p = lote.previa_da_entrega(serie)
                self.assertEqual(p["complementos_previstos"]["prv_da"], presente)
                self.assertEqual(any(it["chave"] == "prv_da" for it in p["oar"]["estruturas"]), presente)
                self.assertEqual(any(it["chave"] == "prv_da" for it in p["oar"]["fora"]), retirada)
                self.assertNotIn("prv_da", p["tasks"])
        proprio = {"id": "da-e-pulmao", "nome": "DA e pulmão", "modalidade": "CT",
                   "estruturas": ["prv_da", "lung_left"], "merges": []}
        with patch.object(lote, "protocolo_proprio_da_escolha", return_value=proprio):
            serie = {"modo": "perso", "modalidade": "CT", "protocolo_proprio": "da-e-pulmao"}
            previa = lote.previa_da_entrega(serie)
            self.assertEqual({it["chave"] for it in previa["oar"]["estruturas"]}, {"prv_da", "lung_left"})
            self.assertTrue(previa["complementos_previstos"]["prv_da"])
            for veto in ({"oar_fora": ["prv_da"]}, {"tasks": {"prv_da": 0}}):
                self.assertFalse(lote.previa_da_entrega(dict(serie, **veto))["complementos_previstos"]["prv_da"])
        uniao = dict(proprio, estruturas=[], merges=[{"nome":"MinhaUniao", "de":["prv_da","lung_left"]}])
        with patch.object(lote, "protocolo_proprio_da_escolha", return_value=uniao):
            previa = lote.previa_da_entrega(serie)
            self.assertTrue(previa["complementos_previstos"]["prv_da"])
            self.assertEqual([it["chave"] for it in previa["oar"]["estruturas"]], ["uniao:MinhaUniao"])
            for veto in ({"oar_fora": ["uniao:MinhaUniao"]}, {"tasks": {"prv_da": 0}}):
                self.assertFalse(lote.previa_da_entrega(dict(serie, **veto))["complementos_previstos"]["prv_da"])

    def test_coronaria_em_cada_protocolo_ct_e_preserva_exclusao_da_estacao(self):
        for protocolo in lote._md().protocolos_de("CT"):
            previa = lote.previa_da_entrega({"modo": "perso", "protocolos": [protocolo["cod"]]})
            chaves = {it["chave"] for it in previa["oar"]["estruturas"]}
            self.assertEqual("heart" in chaves, "prv_da" in chaves, protocolo["cod"])
        for serie in ({"modo": "auto"}, {"modo": "auto", "regioes": ["torax"]}, {"modo": "auto", "regioes": ["abdome", "torax"]},
                      {"modo": "auto", "anatomia_geral_full": True}, {"modo": "perso", "anatomia_geral_full": True},
                      {"modo": "perso", "protocolos": ["cabeca_pescoco", "torax"]}, {"modo": "perso", "protocolos_3d": ["anatomia_toracica"]}):
            previa = lote.previa_da_entrega(dict(serie, modalidade="CT"))
            chaves = {it["chave"] for it in previa["oar"]["estruturas"]}
            self.assertEqual(previa["coracao_na_entrega"], previa["complementos_previstos"]["prv_da"], serie)
            self.assertEqual("heart" in chaves, "prv_da" in chaves, serie)
        for modelo in config.protocolos_padrao_como_proprios():
            if modelo["modalidade"] == "CT":
                self.assertEqual("Heart_ai" in modelo["estruturas"], "PRV_DA_ai" in modelo["estruturas"], modelo["nome"])
                if "Heart_ai" in modelo["estruturas"]:
                    self.assertIsNot(modelo.get("da_com_coracao"), False, modelo["nome"])
        antigo = {"id": "cardio", "nome": "Cardio", "modalidade": "CT", "estruturas": ["Heart_ai"], "merges": []}
        novo = dict(antigo, da_com_coracao=False)
        self.assertNotEqual(config._conteudo_protocolo(antigo), config._conteudo_protocolo(novo))
        for p, espera in ((antigo, True), (novo, False)):
            guardado, = config._protocolos_do_pacote([p])
            with patch.object(lote, "protocolo_proprio_da_escolha", return_value=guardado):
                for full in (False, True):
                    previa = lote.previa_da_entrega({"modo": "perso", "protocolo_proprio": "cardio", "anatomia_geral_full": full})
                    self.assertTrue(previa["coracao_na_entrega"])
                    self.assertEqual(previa["complementos_previstos"]["prv_da"], espera)
                    manual = lote.previa_da_entrega({"modo": "perso", "protocolo_proprio": "cardio",
                                                   "tasks": {"prv_da": 1}, "anatomia_geral_full": full})
                    self.assertTrue(manual["complementos_previstos"]["prv_da"])

    def test_exclusao_exportada_e_importada_e_colisao_com_uniao(self):
        import radai_config_transferencia as xfer
        import radai_sets
        linhas = radai_sets.estruturas_para_tabela("CT")
        p = {"nome": "Cardio", "modalidade": "CT", "id": "cardio", "estruturas": ["Heart_ai"],
             "merges": [], "da_com_coracao": False}
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
            origem, destino = Path(a)/"config.txt", Path(b)/"config.txt"
            config.gravar_protocolo(p, linhas, origem)
            outros = dict(p)
            del outros["da_com_coracao"]
            config.gravar_protocolo(outros, linhas, destino)
            dados = xfer.exportar(origem, [], "8.30.3", ["protocolos"], {})
            pedido = {"dados": dados, "substituir_protocolos": True}
            args = (destino, [], {"CT":linhas}, {})
            resumo = xfer.transferir(pedido, *args)
            self.assertEqual(len(resumo["personalizadas"]["conflitos"]), 1)
            xfer.transferir(dict(pedido, revisao=resumo["revisao"]), *args, aplicar=True)
            guardado, = [p for p in config.ler_protocolos(destino) if p["id"] == "cardio"]
            self.assertIs(guardado["da_com_coracao"], False)
        uniao = {"nome":"DA_ai", "de":["Heart_ai","DA_ai"]}
        _, erros = config.conferir_protocolo(dict(outros, merges=[uniao]), linhas)
        self.assertIn("uniao:0", erros)

    def test_previa_dos_membros_da_uniao_e_do_full(self):
        protocolo = {"id":"costelas", "nome":"Arcos", "modalidade":"CT", "estruturas":[],
                     "merges":[{"nome":"ArcosUnidos", "de":["ribs_left","ribs_right"]}]}
        serie = {"modo":"perso", "modalidade":"CT", "protocolo_proprio":"costelas"}
        with patch.object(lote, "protocolo_proprio_da_escolha", return_value=protocolo):
            p = lote.previa_da_entrega(serie)
            self.assertTrue(p["complementos_previstos"]["moose_ribs"])
            self.assertEqual([it["chave"] for it in p["oar"]["estruturas"]], ["uniao:ArcosUnidos"])
            p = lote.previa_da_entrega(dict(serie, oar_fora=["uniao:ArcosUnidos"]))
            self.assertFalse(p["complementos_previstos"]["moose_ribs"])
        serie = {"modo":"perso", "modalidade":"CT", "regioes":["pelve"]}
        normal = lote.previa_da_entrega(serie)
        full = lote.previa_da_entrega(dict(serie, anatomia_geral_full=True))
        self.assertEqual(normal["tasks"], full["tasks"])
        self.assertEqual([a["cod"] for a in full["arquivos"]], ["oar", "full"])
        chaves = {it["chave"] for it in full["oar"]["estruturas"]}
        self.assertEqual(chaves, {it["chave"] for it in normal["oar"]["estruturas"]})
        self.assertFalse({"ribs_left","ribs_right","sternum","costal_cartilages"} & chaves)
        self.assertIn("rectum", chaves)
        self.assertEqual(full["complementos_previstos"], normal["complementos_previstos"])
        self.assertTrue(full["complementos_previstos"]["jhu_rectum"])

    def test_full_so_executa_os_complementos_explicitos(self):
        import radai_study_modelos as study
        saida = SimpleNamespace(engine=SimpleNamespace(), modalidade="CT", _img_lida=object(), log=lambda _:None)
        with patch("radai_ribs_posterior.refinar", side_effect=RuntimeError("teste")) as ribs, \
             patch("radai_rectum_jhu.segmentar", side_effect=RuntimeError("teste")) as jhu:
            for escolhidas in ((), ("moose_ribs",), ("jhu_rectum",), ("moose_ribs","jhu_rectum")):
                masks = {"rectum":object()}
                r = study.aplicar(saida, masks, {}, {"rectum","ribs_left"}, ["pelve"], None,
                                  "cpu", None, full=True, marcadas=escolhidas)
                self.assertTrue(r["pelve_jhu"])
                self.assertNotIn("rectum", masks)
                self.assertEqual(ribs.called, "moose_ribs" in escolhidas)
                self.assertEqual(jhu.called, "jhu_rectum" in escolhidas)
                ribs.reset_mock()
                jhu.reset_mock()

    def test_plano_real_do_gravador_full_e_merge(self):
        import engine
        import radai_output as entrega
        from radai_study_modelos import COSTELAS
        class PlanoRecebido(BaseException):
            pass
        sd = entrega.Saida(engine, ".", ".", "RS.dcm", grade=SimpleNamespace(spacing=(1.0, 1.0, 1.0)), modalidade="CT")
        base = {k:object() for k in ("rib_left_1","rib_right_1","sternum","costal_cartilages")}
        protocolo = {"nome":"Arcos", "estruturas":[],
                     "merges":[{"nome":"ArcosUnidos","de":["ribs_left","ribs_right"]}]}
        with patch.object(engine, "curar", return_value=(dict(base),{})), \
             patch("radai_study_modelos.aplicar", side_effect=PlanoRecebido) as modelo:
            with self.assertRaises(PlanoRecebido):
                sd.full_e_oar({"total":base}, modo="perso", protocolo=protocolo)
            self.assertEqual(modelo.call_args.args[3] & COSTELAS, {"ribs_left","ribs_right"})
            self.assertFalse(modelo.call_args.kwargs["full"])

        def study_vazio_e_full(*args, **kwargs):
            if not kwargs.get("full"):
                raise entrega.SemContornoSelecionado("isca: o STUDY sai vazio")
            raise PlanoRecebido()
        with patch.object(engine, "curar", return_value=(dict(base),{})),              patch("radai_study_modelos.aplicar", side_effect=study_vazio_e_full) as modelo:
            with self.assertRaises(PlanoRecebido):
                sd.full_e_oar({"total":base}, modo="perso", anatomia_geral_full=True)
            self.assertFalse(modelo.call_args_list[0].kwargs["full"])
            self.assertTrue({"ribs_left","ribs_right","sternum","costal_cartilages"} <= modelo.call_args.args[3])
            self.assertTrue(modelo.call_args.kwargs["full"])
            self.assertFalse(modelo.call_args.kwargs["marcadas"])

    def test_todas_as_imagens_e_traducoes(self):
        from radai_phrases import TABELA
        legendas = {f[0]: f[:12] for f in TABELA if len(f) >= 12 and all(f[:12])}
        pasta = APP / "data" / "ajuda-tasks"
        arquivos = [f.stem for f in pasta.iterdir() if f.suffix in (".png", ".webp")]
        self.assertEqual(sorted(arquivos), sorted(lote.FONTES_DAS_FIGURAS))
        self.assertFalse(set(lote.CAPTURAS_LOCAIS) & set(lote.FONTES_DAS_FIGURAS))
        for credito in lote.FONTES_DAS_FIGURAS.values():
            for campo in ("url", "licenca", "autor", "titulo"):
                self.assertTrue(credito[campo])
        for grupo in lote.FIGURAS_DAS_TASKS.values():
            for ident, legenda in grupo:
                self.assertIn(ident, arquivos)
                self.assertEqual(len(legendas[legenda]), 12)
        for v in lote.COMPLEMENTOS_CT.values():
            self.assertEqual(len(legendas[v["rotulo"]]), 12)
            self.assertEqual(len(legendas[v["ajuda"]]), 12)
        for mod in ("CT", "MR"):
            catalogo = lote.opcoes_da_tela(mod)
            for task in [catalogo["base_item"], *catalogo["tasks"]]:
                self.assertTrue(task["figuras"], task["task"])
                self.assertTrue(task["fonte_breve"], task["task"])

    def test_captura_facultativa_so_por_nome_e_impressao(self):
        from hashlib import sha256
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as tmp, patch("radai_archive.raiz", return_value=tmp):
            pasta = Path(tmp) / "ajudas-locais"
            pasta.mkdir()
            nome = "costelas-modelos"
            dados = b"figura da estacao de teste"
            (pasta / (nome + ".png")).write_bytes(dados)
            self.assertIsNone(lote._captura_local(nome))
            self.assertIsNone(lote._captura_local("../" + nome))
            with patch.dict(lote.CAPTURAS_LOCAIS, {nome:("moose_ribs", sha256(dados).hexdigest(), "TC")}):
                self.assertEqual(lote._captura_local(nome), dados)


if __name__ == "__main__":
    unittest.main(verbosity=2)
