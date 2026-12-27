"""A cena 3D do editor: o que falta por memória volta a ser pedido, as peças aparecem aos poucos e o ponto escolhido fica à vista."""
import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import radai_contour_editor_ui as ui

BANCADA = r"""
const corte=(a,b)=>{const i=JS.indexOf(a);if(i<0)throw Error('sumiu '+a);return JS.slice(i,JS.indexOf(b,i));};
const el=()=>({hidden:false,textContent:'',style:{},inert:false});
function cena(){
 const st={falha:null,pedidos:[],desenhos:[]};
 const E={session:{session:'S',revision:1,csrf:'c',rois:[1,2,3,4].map(i=>({id:i,name:'R'+i,color:[1,2,3],geometry:'1.0'}))},
  visible:new Set([1,2,3,4]),opacity:new Map(),meshes:new Map(),sceneSerial:0,initialReady:true,
  sceneViewer:{session:'S',update(r){if(r.meshes)st.desenhos.push(r.meshes.map(m=>m.roi).join(''));},present(){},opacity(){}}};
 const amb={E,cfg:{},reference:()=>({}),mountViewer(){},t:k=>k,errorText:k=>'erro '+k,sceneButton:el(),sceneMessage:el(),sceneCanvas:el(),cameras:el(),
  window:{dispatchEvent(){}},CustomEvent:class{},
  fetch:async(u,o)=>{
   const id=JSON.parse(o.body).rois[0];st.pedidos.push(id);
   if(id===3&&st.falha==='rede')throw Error('sem rede');
   if(id===3&&st.falha)return {ok:true,json:async()=>({meshes:[],skipped:[{roi:3,reason:st.falha}]})};
   return {ok:true,json:async()=>({meshes:[{roi:id,faces:[[0,1,2]],lines:id===4?[[[0,0,0]]]:[],vertices:[]}],skipped:[]})};}};
 const corpo=corte('  function readOnlyText(','\n')+'\n'+corte('  function sceneKey(){','  function scheduleScene(){')
  +corte('  function sceneNotes(','  async function requestScene(')+corte('  async function requestScene(','  function close(discard)');
 const pedir=new Function(...Object.keys(amb),corpo+';return requestScene;')(...Object.values(amb));
 return {E,st,amb,passo:async()=>{st.pedidos=[];st.desenhos=[];await pedir();return {pedidos:st.pedidos,desenhos:st.desenhos,aviso:amb.sceneMessage.hidden?'':amb.sceneMessage.textContent};}};
}
(async()=>{
 const saida={};
 for(const falha of ['LOW_MEMORY','RESOURCE_LIMIT','UNSUPPORTED_CONTOUR']){
  const c=cena();c.st.falha=falha;const antes=await c.passo();c.st.falha=null;saida[falha]=[antes,await c.passo()];
 }
 const r=cena();r.st.falha='rede';saida.rede=await r.passo();
 const l=cena();l.E.session.rois[3].reason='OFF_PLANE';saida.linhas=(await l.passo()).aviso;
 saida.ponto={};
 for(const zoom of [1,2,4]){
  const plano=()=>({n:512,w:512,h:512,sx:1,sy:1,zoom,pan:[9,9],index:0,canvas:{width:600,height:600,getBoundingClientRect:()=>({width:600,height:600})}});
  const F={session:{display_origin:[0,0,0],display_spacing:[1,1,1]},planes:{axial:plano(),coronal:plano(),sagittal:plano()}};
  const g=new Function('E','window','showPlanes',corte('  function goTo(','  // Leva a estrutura do 3D')+corte('  function matrix(','  function point(')+';return {goTo,matrix};')(F,{},()=>{});
  g.goTo([120,256,100]);const m=g.matrix(F.planes.axial);
  saida.ponto[zoom]=[m.x+120.5*m.sx,m.y+256.5*m.sy,F.planes.axial.index,F.planes.coronal.index,F.planes.sagittal.index];
 }
 console.log(JSON.stringify(saida));
})().catch(e=>{console.error(e);process.exit(1);});
"""


@unittest.skipUnless(shutil.which("node"), "sem Node nesta máquina")
class Cena(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        p = subprocess.run([shutil.which("node"), "-"], input="const JS=%s;%s" % (json.dumps(ui.JS), BANCADA),
                           capture_output=True, text=True, encoding="utf-8", timeout=60)
        if p.returncode:
            raise AssertionError(p.stderr[-1500:])
        cls.r = json.loads(p.stdout)

    def test_falta_de_memoria_nao_prende_a_estrutura_fora_da_cena(self):
        for falha in ("LOW_MEMORY", "RESOURCE_LIMIT"):
            antes, depois = self.r[falha]
            self.assertIn("R3", antes["aviso"])
            self.assertEqual((depois["pedidos"], depois["desenhos"][-1], depois["aviso"]), ([3], "1243", ""))

    def test_recusa_da_propria_geometria_nao_e_pedida_de_novo(self):
        depois = self.r["UNSUPPORTED_CONTOUR"][1]
        self.assertEqual(depois["pedidos"], [])
        self.assertIn("erro UNSUPPORTED_CONTOUR", depois["aviso"])

    def test_as_pecas_aparecem_aos_poucos_e_ficam_depois_de_um_erro(self):
        self.assertEqual(self.r["LOW_MEMORY"][0]["desenhos"], ["1", "12", "12", "124"])
        self.assertEqual(self.r["rede"]["desenhos"], ["1", "12"])

    def test_contorno_fora_dos_cortes_nao_e_anunciado_como_falha(self):
        self.assertEqual(self.r["linhas"], "sceneLines · R4. offPlane")

    def test_o_ponto_escolhido_no_3d_fica_a_vista_com_zoom(self):
        for zoom, (x, y, *cortes) in self.r["ponto"].items():
            self.assertEqual(cortes, [100, 256, 120])
            self.assertTrue(0 < x < 600 and 0 < y < 600, (zoom, x, y))
        self.assertAlmostEqual(self.r["ponto"]["4"][0], 300)


if __name__ == "__main__":
    unittest.main()
