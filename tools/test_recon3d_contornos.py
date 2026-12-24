"""Volumes e Contornos na tela Reconstrução 3D, desenhados pelo navegador de verdade."""
import sys
import unittest
from pathlib import Path
from urllib.parse import urlsplit

AQUI = Path(__file__).resolve().parent
sys.path[:0] = [str(AQUI.parent / "app"), str(AQUI)]
from test_editor_cursor_ia_browser import _chromium


CENA = """()=>{const esfera=r=>{const p=[],n=[],f=[],N=40;for(let i=0;i<=N;i++)for(let j=0;j<=N;j++){
  const a=Math.PI*i/N,b=2*Math.PI*j/N,v=[Math.sin(a)*Math.cos(b),Math.sin(a)*Math.sin(b),Math.cos(a)];
  n.push(...v);p.push(...v.map(x=>x*r));if(i<N&&j<N){const k=i*(N+1)+j;f.push(k,k+1,k+N+1,k+1,k+N+2,k+N+1)}}
  return Object.assign(r3gMalhaDe(p,n,f,false),{lo:[-r,-r,-r],hi:[r,r,r]})};
 R3M.estr=[{nome:'Fora',cor:[255,60,60]},{nome:'Dentro',cor:[60,255,60]}];R3M.cam=[];R3M.rs='rs';
 R3M.lig={Fora:true,Dentro:true};R3M.alfa={Fora:1,Dentro:1};
 r3gSubir('rs|Fora',esfera(80),[255,60,60]);r3gSubir('rs|Dentro',esfera(35),[60,255,60]);
 r3gCena([[-90,-90,-90],[90,90,90]]);r3mPintarLista()}"""
CONTAR = """()=>{r3gDesenhar();const gl=R3G.gl,w=gl.drawingBufferWidth,h=gl.drawingBufferHeight,q=new Uint8Array(4*w*h);
 gl.readPixels(0,0,w,h,gl.RGBA,gl.UNSIGNED_BYTE,q);let v=0,g=0;
 for(let i=0;i<q.length;i+=4){if(q[i]>60&&q[i]>2*q[i+1])v++;if(q[i+1]>60&&q[i+1]>2*q[i])g++}
 return {vermelho:v/(w*h),verde:g/(w*h),erro:gl.getError()}}"""



FENDA = """([g,b])=>{const p=[],n=[],f=[];
 [[[-60,-50],[-b/2,-50],[-g/2,50],[-60,50]],[[b/2,-50],[60,-50],[60,50],[g/2,50]]].forEach((c,k)=>{
  c.forEach(([x,z])=>{p.push(x,0,z);n.push(0,-1,0)});f.push(4*k,4*k+1,4*k+2,4*k,4*k+2,4*k+3)});
 r3gSubir('rs|Fora',Object.assign(r3gMalhaDe(p,n,f,false),{lo:[-60,-1,-50],hi:[60,1,50]}),[255,60,60]);
 r3Vista('ant');r3gDesenhar();const gl=R3G.gl,w=gl.drawingBufferWidth,h=gl.drawingBufferHeight,q=new Uint8Array(4*w*h);
 gl.readPixels(0,0,w,h,gl.RGBA,gl.UNSIGNED_BYTE,q);let riscos=0;
 for(let y=0;y<h;y++){let t=0,antes=false;for(let x=0;x<w;x++){const i=4*(y*w+x),v=q[i]>60&&q[i]>2*q[i+1];
  if(v&&!antes)t++;antes=v}if(t>2)riscos++}return riscos}"""


@unittest.skipUnless(_chromium(), "Chromium do Playwright ausente")
class Contornos(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from playwright.sync_api import sync_playwright
        import radai_menu
        import radai_recon3d_screen as tela
        cls.pagina = radai_menu.aplicar(tela.pagina("geral"), "recon_anatomia")
        pw = sync_playwright().start()
        cls.addClassCleanup(pw.stop)
        cls.nav = pw.chromium.launch(executable_path=_chromium(), headless=True, args=["--enable-unsafe-swiftshader"])
        cls.addClassCleanup(cls.nav.close)

    def abrir(self, antes=""):
        p = self.nav.new_page(viewport=dict(width=1600, height=1000), reduced_motion="reduce")
        self.addCleanup(p.close)
        self.erros = []
        p.on("pageerror", lambda e: self.erros.append(str(e)))

        def servir(rota):
            caminho = urlsplit(rota.request.url).path
            if caminho == "/recon3d/anatomia":
                return rota.fulfill(body=self.pagina, content_type="text/html; charset=utf-8")
            if caminho == "/api/recon3d/estado":
                return rota.fulfill(json={"forma": [215, 120, 71], "segmentada": True, "cranial": 1})
            if caminho.endswith(".js"):
                return rota.fulfill(content_type="application/javascript", body="")
            return rota.fulfill(json={})
        p.route("**/*", servir)
        if antes:
            p.add_init_script(antes)
        p.set_default_timeout(8000)
        p.goto("http://127.0.0.1/recon3d/anatomia?modo=geral&b=fixture", wait_until="domcontentloaded")
        p.wait_for_function("window.R3 && R3.forma && window.R3M && R3M.modo")
        return p, p.get_by_role("radio", name="Volumes", exact=True), p.get_by_role("radio", name="Contornos", exact=True)

    def test_contornos_mostram_a_estrutura_escondida_pela_outra(self):
        p, volumes, contornos = self.abrir()
        self.assertEqual((volumes.get_attribute("aria-checked"), contornos.get_attribute("aria-checked")), ("true", "false"))
        p.evaluate(CENA)
        cheio = p.evaluate(CONTAR)
        self.assertGreater(cheio["vermelho"], .1)
        self.assertEqual(cheio["verde"], 0, "nos volumes a esfera de fora esconde a de dentro")
        contornos.click()
        self.assertEqual((volumes.get_attribute("aria-checked"), contornos.get_attribute("aria-checked")), ("false", "true"))
        traco = p.evaluate(CONTAR)
        self.assertGreater(traco["verde"], 0)
        self.assertLess(traco["vermelho"], .1 * cheio["vermelho"], "a borda é um traço, não a superfície")

        p.evaluate("()=>{R3M.lig.Fora=false}")
        so_dentro = p.evaluate(CONTAR)
        self.assertEqual((so_dentro["vermelho"], so_dentro["verde"]), (0, traco["verde"]))
        p.evaluate("()=>{R3M.lig.Fora=true;r3Vista('esq')}")
        self.assertGreater(p.evaluate(CONTAR)["verde"], 0)
        volumes.click()
        p.evaluate("()=>{r3Vista('inicial')}")
        de_volta = p.evaluate(CONTAR)
        self.assertEqual(de_volta["verde"], 0)
        self.assertAlmostEqual(de_volta["vermelho"], cheio["vermelho"], delta=.02)
        self.assertEqual((cheio["erro"], traco["erro"], de_volta["erro"], self.erros), (0, 0, 0, []))

    def test_fenda_de_poucos_pixels_nao_vira_risco(self):
        p, _volumes, contornos = self.abrir()
        p.evaluate(CENA)
        contornos.click()
        p.evaluate("()=>{R3M.lig.Dentro=false}")
        self.assertEqual(p.evaluate(FENDA, [0, 0]), 0)
        for vao in ([1, 1], [4, 0]):
            self.assertLess(p.evaluate(FENDA, vao), 6, "vão %s" % vao)
        self.assertGreater(p.evaluate(FENDA, [20, 20]), 100, "vão largo continua aberto")
        self.assertEqual(self.erros, [])

    def test_sem_webgl_o_seletor_fica_desligado(self):
        _p, volumes, contornos = self.abrir("HTMLCanvasElement.prototype.getContext=(f=>function(t,...r){"
                                            "return /webgl/.test(t)?null:f.call(this,t,...r)})(HTMLCanvasElement.prototype.getContext)")
        self.assertTrue(volumes.is_disabled() and contornos.is_disabled())
        self.assertEqual(self.erros, [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
