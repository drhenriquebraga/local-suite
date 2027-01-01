# -*- coding: utf-8 -*-
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest import mock

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "app"))


class IdentidadeDaFila(unittest.TestCase):
    def test_nome_do_vigia_e_prontuario_em_campos_distintos(self):
        import pydicom
        from pydicom.dataset import Dataset

        with tempfile.TemporaryDirectory() as pasta, ExitStack() as recursos:
            cfg = Path(pasta, "vigia.config")
            cfg.write_text("ROOT=\n", encoding="utf-8")
            with mock.patch.dict(os.environ, {
                "RADAI_CONFIG": str(cfg), "LOCALAPPDATA": pasta, "RADAI_CALIB_DIR": pasta,
                "RADAI_FILA_DIR": pasta, "RADAI_REGISTRO_DIR": pasta,
            }):
                import radai_watcher as vigia
                import radai_batch as lote
                if vigia._LOG_FH:
                    recursos.callback(vigia._LOG_FH.close)

                ds = Dataset()
                ds.SeriesInstanceUID = "2.25.101"
                ds.Modality = "CT"
                ds.PatientID = "TESTE-42"
                ds.PatientName = "Fantoma^Ana"
                ds.SeriesDescription = "TC de teste"

                def ler(_arquivo, **opcoes):
                    return Dataset({e.tag: e for e in ds if e.keyword in opcoes["specific_tags"]})

                with mock.patch.object(vigia, "is_dicom", return_value=True), \
                        mock.patch.object(pydicom, "dcmread", side_effect=ler):
                    partes = vigia._ler_partes_da_pasta(pasta, ["sintetico"], None)
                series = {}
                vigia._somar_partes(series, pasta, partes)
                s = series[str(ds.SeriesInstanceUID)]
                manual = {}
                lote._juntar(manual, ds, pasta)
                self.assertEqual(vigia._rotulo_do_vigia(s), manual[s["uid"]]["nome"])
                self.assertEqual(vigia._rotulo_do_vigia(s), "Fantoma Ana")
                self.assertEqual(vigia._identificacao_da_serie(s), {
                    "pid": "TESTE-42", "modalidade": "CT", "cortes": 1, "desc": "TC de teste",
                })
                self.assertEqual(vigia._rotulo_do_vigia(dict(s, nome="")), "TC de teste")

    def test_nova_lista_descarta_o_paciente_anterior(self):
        import radai_batch as lote


        js = lote._pagina().split("var SERIES=[], INCL={};", 1)[1]
        blocos = [
            "var SERIES=[], INCL={};" + js.split("function el(i)", 1)[0],
            "function novasSeries()" + js.split("function novasSeries()", 1)[1].split("var SELECAO_DA_FICHA", 1)[0],
            "function incluidas()" + js.split("function incluidas()", 1)[1].split("var CAMPOS_DA_ESCOLHA", 1)[0],
            "function mandarParaAFila(" + js.split("function mandarParaAFila(", 1)[1].split("var PREV_ABERTA", 1)[0],
        ]
        dublagem = """
const assert = require('node:assert/strict');
const window = globalThis, sessionStorage = {getItem(){}, removeItem(){}, setItem(){}};
let LT_LISTA=0, LT_RASCUNHO={}, ESCOLHA={}, LT_BUSCA_DA_TABELA=null, FP_FAV='', LT_LER=null;
let LT_VARRE=null, LT_CARREGAR={parar(calado){assert.equal(calado, true)}};
let dialogo, carga;
function el(){return {value:'',focus(){}}}
function _ltModo(){} function _ltFora(){} function _notaNoPopup(){} function _achouNaTela(){}
function pintarTabela(){} function ftLimpar(){} function _tituloDoPasso2(){} function ltEscolha(){}
function escolhaDe(){return {modo:'auto'}} function pintarCarrinho(){} function _achadosAPedir(){return []} function _faltaMarcarAchado(){return false}
function payloadDaSerie(s){return {...s}} function uiPainel(o){dialogo=o}
window.uiPainel=window.uiConfirmar=uiPainel;
function fetch(url,op){assert.equal(url,'/api/lote/enfileirar'); carga=JSON.parse(op.body); return new Promise(()=>{})}
"""
        prova = """
const um={nome:'Fantoma A',pid:'A',uid:'2.25.1',pasta:'A',desc:'TC A',tem_rs:true,b:'b1'};
const dois={nome:'Fantoma B',pid:'B',uid:'2.25.2',pasta:'B',desc:'TC B',tem_rs:true,b:'b2'};
SERIES=[um]; porNoCarrinho(um,true); rodar(); const anterior=dialogo;
novasSeries(); assert.deepEqual(incluidas(),[]);
SERIES=[dois]; porNoCarrinho(dois,true); anterior.aoSim(); assert.equal(carga,undefined);
rodar(); assert.match(dialogo.corpo,/Fantoma B/); assert.match(dialogo.corpo,/ID B/);
assert.match(dialogo.corpo,/2\\.25\\.2/); assert.doesNotMatch(dialogo.corpo,/Fantoma A/);
dialogo.aoSim(); assert.deepEqual(carga.series.map(s=>[s.uid,s.substituir]),[['2.25.2',true]]);
"""
        subprocess.run(["node", "-"], input="\n".join([dublagem, *blocos, prova]),
                       capture_output=False, encoding="utf-8", check=True)


if __name__ == "__main__":
    unittest.main()
