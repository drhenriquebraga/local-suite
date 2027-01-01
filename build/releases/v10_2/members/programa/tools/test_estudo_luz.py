"""A luz do Estudo de caso na cena 3D: malhas.bin, modos, realce, sombra, queda automática e contexto perdido.

O navegador do teste desenha por software; a página esconde o nome da placa para a luz nova rodar assim mesmo.
"""
import json
import os
import struct
import sys
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(RAIZ / "app"), str(RAIZ / "tools")]
import _cleanup

os.environ.setdefault("RADAI_CALIB_DIR", _cleanup.temporaria("radai_estudo_luz_"))
import radai_contour_scene_ui
import radai_dicom_tools
from test_editor_cursor_ia_browser import _chromium

PLACA = """const c=WebGL2RenderingContext.prototype,ext=c.getExtension,par=c.getParameter;
c.getExtension=function(e){return e==='WEBGL_debug_renderer_info'?{UNMASKED_RENDERER_WEBGL:-1}:ext.call(this,e)};
c.getParameter=function(n){return n===-1?'ANGLE (Google, Vulkan 1.3 ('+(window.software||'Placa')+'))':par.call(this,n)};"""
# GUARDA: relógio da placa: `placa` diz quantos ms cada quadro leva, sem depender da máquina do teste.
RELOGIO = """window.placa=0;window.medidas=0;let agora=0;performance.now=()=>agora;
WebGL2RenderingContext.prototype.clientWaitSync=function(s){agora+=window.placa;medidas++;return this.ALREADY_SIGNALED};"""
# GUARDA: põe à mostra o que foi criado na placa e ainda não foi solto.
CONTADOR = """window.vivos={};const c=WebGL2RenderingContext.prototype;
for(const t of ['Buffer','Texture','Framebuffer','Program','Shader','VertexArray']){const s=vivos[t]=new Set(),cria=c['create'+t],solta=c['delete'+t];
 c['create'+t]=function(...a){const o=cria.apply(this,a);s.add(o);return o};c['delete'+t]=function(o){s.delete(o);return solta.call(this,o)}}"""
PAGINA = """<!doctype html><body style="margin:0"><canvas style="display:block;width:320px;height:240px"></canvas><aside></aside>"""
AJUDA = """
 window.canvas=document.querySelector('canvas');window.estados=[];
 window.abrir=(bytes,opcoes={luz:'estudo'})=>{window.v=RadaiContourScene.create(canvas,{...opcoes,onState:s=>estados.push(s)});
  if(bytes.length)v.malhas(new Uint8Array(bytes).buffer,{session:'t',rois:{Frente:{roi:'frente',color:[255,0,0]},Fundo:{roi:'fundo',color:[0,0,255]}}});
  v.angles(0,0);v.draw();};
 window.cor=(x,y)=>{v.draw();const gl=canvas.getContext('webgl2')||canvas.getContext('webgl'),c=new Uint8Array(4);
  gl.readPixels(Math.round(x*canvas.width),Math.round(y*canvas.height),1,1,gl.RGBA,gl.UNSIGNED_BYTE,c);
  if(gl.getError())throw Error('Falha WebGL');return [...c].slice(0,3)};
 // Pontos da tela em que o teste dá verdadeiro; `parado` não redesenha.
 window.conta=(teste,parado)=>{if(!parado)v.draw();const gl=canvas.getContext('webgl2')||canvas.getContext('webgl'),q=new Uint8Array(4*canvas.width*canvas.height);
  gl.readPixels(0,0,canvas.width,canvas.height,gl.RGBA,gl.UNSIGNED_BYTE,q);if(gl.getError())throw Error('Falha WebGL');
  let n=0;for(let i=0;i<q.length;i+=4)if(teste(q[i],q[i+1],q[i+2]))n++;return n};
 window.claro=(r,g,b)=>Math.max(r,g,b)>75;window.amarelo=(r,g,b)=>r>120&&g>110&&b<90;
 window.ANEIS=[-9,0,9].map(z=>[...Array(63)].map((_,a)=>[30*Math.cos(a/10),-60,z+30*Math.sin(a/10)]));
 window.LINHA=[[-50,-70,0],[50,-70,0]];
 window.ate=async(teste,ms=6000)=>{for(let i=0;i<ms/20;i++){if(teste())return true;await new Promise(r=>setTimeout(r,20))}return false};
"""


def caixa(centro, meio):
    cx, cy, cz = centro
    v = [(cx + x * meio[0], cy + y * meio[1], cz + z * meio[2]) for z in (-1, 1) for y in (-1, 1) for x in (-1, 1)]
    f = [(0, 2, 1), (1, 2, 3), (4, 5, 6), (5, 7, 6), (0, 1, 4), (1, 5, 4), (2, 6, 3), (3, 6, 7), (0, 4, 2), (2, 4, 6),
         (1, 3, 5), (3, 7, 5)]
    return v, f


DUAS = (("Frente", (0, -40, 0), (20, 10, 20)), ("Fundo", (0, 40, 0), (60, 10, 60)))


def malhas(folga=0, caixas=DUAS, desvio=0, **troca):
    """malhas.bin de duas caixas: a pequena na frente (y menor é anterior), a grande atrás. `folga` desalinha o texto."""
    itens, pontos, faces, v0, t0 = [], b"", b"", 0, 0
    for n, (nome, centro, meio) in enumerate(caixas):
        v, f = caixa(centro, meio)
        f = [tuple(i + desvio for i in t) for t in f]
        itens.append(dict(chave=nome.lower(), nome=nome, camada=1, rotulo=n + 1, v0=v0, nv=len(v), t0=t0, nt=len(f)))
        pontos += b"".join(struct.pack("<3f", *p) for p in v)
        faces += b"".join(struct.pack("<3I", *t) for t in f)
        v0, t0 = v0 + len(v), t0 + len(f)
    texto = json.dumps({**dict(formato=1, conjunto="a", itens=itens), **troca}).encode()
    texto += b" " * (-len(texto) % 4 + folga)
    return list(b"LSM1" + struct.pack("<I", len(texto)) + texto + pontos + faces)


@unittest.skipUnless(_chromium(), "Chromium do Playwright ausente")
class Luz(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from playwright.sync_api import sync_playwright
        pw = sync_playwright().start()
        cls.addClassCleanup(pw.stop)
        cls.navegador = pw.chromium.launch(executable_path=_chromium(), args=["--enable-unsafe-swiftshader"])
        cls.addClassCleanup(cls.navegador.close)

    def abrir(self, dados=None, antes="", escala=1, **opcoes):
        pagina = self.navegador.new_page(viewport=dict(width=400, height=300), device_scale_factor=escala)
        self.addCleanup(pagina.close)
        self.erros = []
        pagina.on("pageerror", lambda e: self.erros.append(str(e)))
        pagina.set_content(PAGINA)
        for codigo in (PLACA, RELOGIO, antes, radai_dicom_tools.JS + radai_contour_scene_ui.JS, AJUDA):
            pagina.add_script_tag(content="(()=>{%s})()" % codigo)
        pagina.evaluate("([b,o])=>abrir(b,o)", [malhas() if dados is None else dados, opcoes or dict(luz="estudo")])
        return pagina

    def test_malhas_do_arquivo_com_cor_ordem_e_texto_de_qualquer_tamanho(self):
        for folga in (0, 1, 3):
            p = self.abrir(malhas(folga))
            self.assertEqual("estudo", p.evaluate("v.estado.luz"))
            self.assertEqual(24, p.evaluate("v.triangles"))
            frente, fundo = p.evaluate("[cor(.5,.5),cor(.5,.7)]")
            self.assertGreater(frente[0], 150)
            self.assertLess(frente[2], 90)
            self.assertGreater(fundo[2], 150)
            self.assertEqual("frente", p.evaluate("v.pick(160,120).id"))
            self.assertEqual([], self.erros)

    def test_arquivo_estranho_e_recusado(self):
        p = self.abrir()
        texto = b"{nada}".ljust(8)
        for ruim in (malhas()[:-4], [0] + malhas()[1:], malhas(formato=2), malhas(formato=2, itens=None), malhas(itens=None), [1, 2, 3], [],
                     malhas(desvio=900), list(b"LSM1" + struct.pack("<I", 8) + texto), malhas(itens=[dict(nome="A", v0=-1, nv=1, t0=0, nt=1)])):
            self.assertEqual("BAD_MESHES", p.evaluate(
                "b=>{try{v.malhas(new Uint8Array(b).buffer,{session:'t'});return 'aceitou'}catch(e){return e.message}}", ruim))
        self.assertEqual(24, p.evaluate("v.triangles"))

    def test_nomes_repetidos_se_separam_por_camada_e_rotulo(self):
        p = self.abrir([], antes="")
        dados = malhas(caixas=(("Aorta", (-40, 0, 0), (10, 10, 10)), ("Aorta", (40, 0, 0), (10, 10, 10))))
        carga = "([b,rois])=>{try{v.malhas(new Uint8Array(b).buffer,{session:'t',rois});return v.uploads}catch(e){return e.message}}"
        self.assertEqual("REPEATED_ROI", p.evaluate(carga, [dados, {"Aorta": dict(roi=1)}]))
        self.assertEqual(0, p.evaluate("v.triangles"))
        self.assertEqual(2, p.evaluate(carga, [dados, {"1:1": dict(roi=1), "1:2": dict(roi=2)}]))
        self.assertEqual(["1", "2"], p.evaluate("()=>{v.angles(0,0);return [82,238].map(x=>v.pick(x,120)?.id)}"))

    def test_estrutura_so_com_contorno_aparece_na_luz_nova(self):
        p = self.abrir([])
        p.evaluate("""()=>{window.so=k=>v.update({session:'c',curves:[],meshes:[{roi:'anel',color:[90,255,90],geometry_revision:1,lines:ANEIS},
          ...(k?[{roi:'caixa',color:[200,0,0],geometry_revision:1,vertices:[[-40,0,-40],[40,0,-40],[0,0,40]],faces:[[0,1,2]]}]:[])]});
          window.verde=(r,g,b)=>g>75&&g>r&&g>b;so();v.angles(0,0)}""")
        cheio = p.evaluate("conta(verde)")
        self.assertGreater(cheio, 400)
        p.evaluate("so(1)")
        self.assertGreater(p.evaluate("conta(verde)"), 200, "à frente de uma sólida")
        p.evaluate("v.opacidades({anel:.4})")
        self.assertEqual(0, p.evaluate("conta((r,g,b)=>g>150)"))
        self.assertGreater(p.evaluate("conta((r,g,b)=>g>45&&g>r)"), 200)
        p.evaluate("()=>{v.opacidades({anel:1});window.perda=canvas.getContext('webgl2').getExtension('WEBGL_lose_context');perda.loseContext()}")
        p.wait_for_timeout(100)
        p.evaluate("perda.restoreContext()")
        self.assertTrue(p.evaluate("ate(()=>v.estado.luz==='simples'&&v.draw())"))
        self.assertGreater(p.evaluate("conta(verde)"), 200, "volta depois de refazer a cena")
        self.assertEqual([], self.erros)

    def test_linha_aparece_recua_e_nao_e_apagada_por_transparente(self):
        p = self.abrir([])
        p.evaluate("""()=>{v.update({session:'c',curves:[{roi:'da',color:[255,240,60],geometry_revision:1,points:LINHA}],meshes:[{roi:'pele',color:[90,90,200],
          geometry_revision:1,vertices:[[-60,-90,-60],[60,-90,-60],[0,-90,80]],faces:[[0,1,2]]}]});v.angles(0,0);v.opacidades({pele:0})}""")
        inteira = p.evaluate("conta(amarelo)")
        self.assertGreater(inteira, 300)
        p.evaluate("v.opacidades({pele:.3})")
        self.assertEqual(inteira, p.evaluate("conta(amarelo)"), "transparente não grava profundidade")
        p.evaluate("v.opacidades({pele:0,da:.1})")
        self.assertEqual(0, p.evaluate("conta(amarelo)"))
        p.evaluate("()=>{v.opacidades({pele:1});v.realce('pele',.1)}")
        self.assertEqual(0, p.evaluate("conta(amarelo)"))
        self.assertTrue(p.evaluate("v.realce('da',.1)"))
        self.assertGreater(p.evaluate("conta(amarelo)"), 300)

    def test_malha_com_mais_de_65535_vertices(self):
        p = self.abrir([])
        p.evaluate("""()=>{const pos=new Float32Array(3*70000),idx=new Uint32Array(6);
          [[-50,0,-50],[50,0,-50],[-50,0,50],[50,0,50]].forEach((q,i)=>pos.set(q,3*(69996+i)));idx.set([69996,69997,69998,69997,69999,69998]);
          v.update({session:'g',meshes:[{roi:'g',color:[200,80,80],geometry_revision:1,pos,idx}]});v.angles(0,0)}""")
        self.assertGreater(p.evaluate("cor(.5,.5)")[0], 100)

    def test_malha_grande_demais_e_recusada_antes_de_mexer_na_cena(self):
        p = self.abrir()
        self.assertEqual("RESOURCE_LIMIT", p.evaluate("""()=>{try{v.update({session:'t',meshes:[{roi:'x',color:[1,1,1],pos:new Float32Array(9),
          idx:new Uint32Array(9000003)}]});return 'aceitou'}catch(e){return e.message}}"""))
        self.assertEqual("frente", p.evaluate("v.pick(160,120).id"))

    def test_tela_densa_desenha_no_maximo_em_dobro(self):
        p = self.abrir(escala=3)
        self.assertEqual([640, 480], p.evaluate("[canvas.width,canvas.height]"))

    def test_sem_a_opcao_nada_muda_e_sem_placa_usa_o_desenho_de_hoje(self):
        pixels = []
        for antes, opcoes, contexto in (("", dict(luz=""), "webgl"), ("window.software='SwiftShader';", dict(luz="estudo"), "webgl2"),
                                        ("window.software='Microsoft Basic Render Driver';", dict(luz="estudo"), "webgl2"),
                                        ("const g=HTMLCanvasElement.prototype.getContext;HTMLCanvasElement.prototype.getContext="
                                         "function(t,o){return t==='webgl2'?null:g.call(this,t,o)};", dict(luz="estudo"), "webgl")):
            p = self.abrir(antes=antes, **opcoes)
            self.assertEqual(dict(luz="simples", sombra=False, oclusao=False), p.evaluate("v.estado"))
            self.assertTrue(p.evaluate("t=>!!canvas.getContext(t)", contexto))
            pixels.append(p.evaluate("""()=>{v.draw();const gl=canvas.getContext('webgl2')||canvas.getContext('webgl');
              const q=new Uint8Array(4*canvas.width*canvas.height);
              gl.readPixels(0,0,canvas.width,canvas.height,gl.RGBA,gl.UNSIGNED_BYTE,q);return Array.from(q)}"""))
            self.assertEqual([], self.erros)
        self.assertEqual(pixels[0], pixels[1])
        self.assertEqual(pixels[0], pixels[2])
        self.assertEqual(pixels[0], pixels[3])
        self.assertGreater(len(set(pixels[0])), 3)

    def test_opacidades_num_quadro_so_e_realce_que_se_desfaz(self):
        p = self.abrir()
        quadros = p.evaluate("""()=>{let n=0;const gl=canvas.getContext('webgl2'),c=gl.clear;
          gl.clear=function(...a){if(a[0]&gl.COLOR_BUFFER_BIT)n++;return c.apply(this,a)};v.opacidades({frente:0,fundo:.5});gl.clear=c;return n}""")
        self.assertEqual(1, quadros)
        some = p.evaluate("cor(.5,.5)")
        self.assertGreater(some[2], some[0])
        p.evaluate("v.opacidades({frente:1,fundo:1})")
        antes = p.evaluate("[cor(.5,.5),cor(.5,.7)]")
        p.evaluate("v.realce('fundo',.22)")
        self.assertGreater(p.evaluate("cor(.5,.5)")[2], 100, "a escolhida aparece através da que recuou")
        dourado = p.evaluate("""()=>{v.draw();const gl=canvas.getContext('webgl2'),q=new Uint8Array(4*canvas.width*canvas.height);
          gl.readPixels(0,0,canvas.width,canvas.height,gl.RGBA,gl.UNSIGNED_BYTE,q);let n=0;
          for(let i=0;i<q.length;i+=4)if(Math.abs(q[i]-255)+Math.abs(q[i+1]-226)+Math.abs(q[i+2]-150)<30)n++;return n}""")
        self.assertGreater(dourado, 100)
        p.evaluate("v.realce(null)")
        self.assertEqual(antes, p.evaluate("[cor(.5,.5),cor(.5,.7)]"))
        p.evaluate("()=>{v.opacidades({fundo:0});v.realce('frente',.22)}")
        self.assertLess(max(p.evaluate("cor(.5,.7)")), 60, "o que estava oculto continua oculto")

    def test_escolher_o_que_nao_esta_no_3d_nao_apaga_o_resto(self):
        p = self.abrir()
        antes = p.evaluate("conta(claro)")
        self.assertFalse(p.evaluate("v.realce('haste',.1)"))
        self.assertEqual(antes, p.evaluate("conta(claro)"))
        self.assertTrue(p.evaluate("v.realce('fundo',.1)"))
        self.assertLess(p.evaluate("cor(.5,.5)")[0], 150)
        self.assertFalse(p.evaluate("v.realce('haste',.1)"))
        self.assertEqual(antes, p.evaluate("conta(claro)"), "a escolha anterior se desfaz")
        self.assertTrue(p.evaluate("v.realce(null)"))

    def test_caso_novo_nao_herda_a_escolha_nem_a_opacidade(self):
        p = self.abrir()
        p.evaluate("""b=>{v.realce('fundo',.1);v.opacidades({frente:.2});
          v.malhas(new Uint8Array(b).buffer,{session:'outro',rois:{Frente:{roi:'frente',color:[255,0,0]},Fundo:{roi:'fundo',color:[0,0,255]}}});v.angles(0,0)}""", malhas())
        self.assertGreater(p.evaluate("cor(.5,.5)")[0], 150)

    def test_opacidade_vale_para_o_que_ainda_vai_carregar(self):
        p = self.abrir([])
        p.evaluate("""b=>{v.opacidades({Frente:0});v.malhas(new Uint8Array(b).buffer,{session:'t',rois:{Fundo:{color:[0,0,255]}}});v.angles(0,0)}""", malhas())
        self.assertEqual("Fundo", p.evaluate("v.pick(160,120).id"))

    def test_transparentes_da_mais_funda_para_a_da_frente_e_borda_so_quando_pedida(self):
        p = self.abrir()
        p.evaluate("v.opacidades({frente:.5,fundo:.5})")
        r, _g, b = p.evaluate("cor(.5,.5)")
        self.assertGreater(r, b + 20)
        p.evaluate("v.opacidades({frente:.5,fundo:.5},{borda:true})")
        self.assertLess(p.evaluate("cor(.5,.5)")[0], r - 20, "de frente para a câmera, a borda realçada clareia o miolo")
        p.evaluate("v.opacidades({frente:.5,fundo:.5})")
        self.assertEqual(r, p.evaluate("cor(.5,.5)")[0], "sem pedir, a borda desliga")

    def test_transparente_encostada_na_solida_nao_mancha(self):
        p = self.abrir(malhas(caixas=(("Frente", (0, 0, 0), (40, 40, 40)), ("Fundo", (0, -.15, 0), (40, 40, 40)))))
        p.evaluate("v.opacidades({fundo:0})")
        so = p.evaluate("cor(.5,.5)")
        p.evaluate("v.opacidades({fundo:.5})")
        self.assertEqual(so, p.evaluate("cor(.5,.5)"))

    def test_transparente_pinta_a_face_de_tras_antes_da_frente(self):
        p = self.abrir([])

        prisma = """(roi,idx)=>v.update({session:roi,meshes:[{roi,color:[220,220,220],geometry_revision:1,idx:new Uint32Array(idx),
          pos:new Float32Array([-30,0,40,30,0,40,-30,150,-40,30,150,-40, -30,150,-40,30,150,-40,-30,150,40,30,150,40])}]})"""
        frente, tras = [0, 2, 1, 1, 2, 3], [6, 7, 4, 7, 5, 4]
        p.evaluate("window.prisma=" + prisma)
        solo = []
        for nome, faces in (("f", frente), ("t", tras)):
            p.evaluate("([n,i])=>{prisma(n,i);v.angles(0,0);v.enquadrar({lao:0,cra:0})}", [nome, faces])
            solo.append(p.evaluate("cor(.5,.5)")[0])
        self.assertGreater(solo[1], solo[0] + 60)
        p.evaluate("i=>{prisma('dois',i);v.opacidades({dois:.5});v.enquadrar({lao:0,cra:0})}", frente + tras)
        meio = p.evaluate("cor(.5,.5)")[0]
        self.assertAlmostEqual(.5 * solo[0] + .25 * solo[1] + 4, meio, delta=8)

    def test_oclusao_escurece_o_canto_com_raio_de_64_mm(self):
        p = self.abrir([])
        p.evaluate("b=>v.malhas(new Uint8Array(b).buffer,{session:'p',rois:{Fundo:{color:[150,150,150]}}})",
                   malhas(caixas=(("Frente", (-60, 30, 0), (20, 10, 100)), ("Fundo", (40, 50, 0), (120, 10, 100)))))

        queda = p.evaluate("""()=>{v.enquadrar({lao:0,cra:0});const mm=v.pick(200,120).point[0]-v.pick(199,120).point[0],x0=v.pick(200,120).point[0];
          const em=d=>(200+(-40+d-x0)/mm)/320,le=()=>[12,26,70].map(d=>{const gl=canvas.getContext('webgl2'),c=new Uint8Array(4);
            gl.readPixels(Math.round(em(d)*canvas.width),120,1,1,gl.RGBA,gl.UNSIGNED_BYTE,c);return c[2]});
          v.angles(0,0);const sem=le();v.enquadrar({lao:0,cra:0});const com=le();return sem.map((s,i)=>s-com[i])}""")

        self.assertGreater(queda[0], 15)
        self.assertGreater(queda[1], 3)
        self.assertLessEqual(queda[2], 1)

    def test_fechar_solta_tudo_da_placa(self):
        p = self.abrir(antes=CONTADOR)
        usados = p.evaluate("""b=>{v.sombra(true);v.opacidades({fundo:.5});v.realce('frente');v.draw();const n=vivos.VertexArray.size;
          for(let i=0;i<3;i++)v.malhas(new Uint8Array(b[i]).buffer,{session:'t'});return [n,vivos.VertexArray.size]}""",
                            [malhas(conjunto=c) for c in "bcd"])
        self.assertEqual([3, 3], usados, "um por estrutura e um vazio")
        vivos = p.evaluate("()=>{v.dispose();return Object.fromEntries(Object.entries(vivos).map(([k,s])=>[k,s.size]))}")
        self.assertLessEqual(vivos.pop("Shader"), 6, "só os do desenho comum")
        self.assertEqual({k: 0 for k in vivos}, vivos)

    def test_sombra_abre_desligada_e_escurece_o_que_esta_atras(self):
        p = self.abrir()
        self.assertEqual(dict(luz="estudo", sombra=False, oclusao=True), p.evaluate("v.estado"))
        claro = p.evaluate("cor(.56,.37)")
        p.evaluate("v.sombra(true)")
        self.assertEqual([dict(luz="estudo", sombra=True, oclusao=True)], p.evaluate("estados"))
        linha = "Array.from({length:60},(_,i)=>cor(.2+i*.01,.36)[2])"
        com = p.evaluate(linha)
        p.evaluate("v.sombra(false)")
        sem = p.evaluate(linha)
        self.assertGreater(max(a - b for a, b in zip(sem, com)), 15, claro)
        self.assertEqual([], self.erros)

    def test_sombra_acompanha_a_vista_separada(self):
        p = self.abrir()

        lugar = """()=>{const le=()=>{v.draw();const gl=canvas.getContext('webgl2'),q=new Uint8Array(4*320*240);
            gl.readPixels(0,0,320,240,gl.RGBA,gl.UNSIGNED_BYTE,q);return q};
          v.sombra(false);const a=le();v.sombra(true);const b=le();let s=0,n=0;
          for(let y=2;y<240;y+=6)for(let x=2;x<320;x+=6){const i=4*(320*(239-y)+x)+2;
            if(a[i]-b[i]>30){const t=v.pick(x+.5,y+.5);if(t?.id==='fundo'){s+=t.point[0];n++}}}
          return n?s/n:null}"""
        junto = p.evaluate(lugar)
        p.evaluate("()=>{v.explode(.12);v.enquadrar({lao:0,cra:0})}")
        self.assertGreater(p.evaluate(lugar), junto + 4)

    def test_sombra_que_nao_compila_fica_desligada(self):
        p = self.abrir()
        antes = p.evaluate("conta(claro)")
        p.evaluate("""()=>{const c=WebGL2RenderingContext.prototype,g=c.getShaderParameter;c.getShaderParameter=()=>false;v.sombra(true);c.getShaderParameter=g}""")
        self.assertEqual([dict(luz="estudo", sombra=False, oclusao=True)], p.evaluate("estados"))
        self.assertTrue(p.evaluate("v.draw()"))
        self.assertEqual(antes, p.evaluate("conta(claro)"))

    def test_giro_desenha_sem_oclusao_e_volta_ao_soltar(self):
        p = self.abrir()
        p.evaluate("""()=>{const gl=canvas.getContext('webgl2'),f=gl.bindFramebuffer;window.alvos=0;
          gl.bindFramebuffer=function(a,b){if(b)alvos++;return f.call(this,a,b)}}""")
        p.mouse.move(100, 100)
        p.mouse.down()
        p.mouse.move(140, 100, steps=4)
        self.assertEqual(0, p.evaluate("alvos"))
        p.mouse.up()
        self.assertGreater(p.evaluate("alvos"), 0)
        p.evaluate("v.interaction('pan')")
        p.mouse.move(100, 100)
        p.mouse.down()
        p.evaluate("alvos=0")
        p.mouse.move(120, 100, steps=3)
        self.assertEqual(0, p.evaluate("alvos"), "arrastar para mover")
        p.mouse.up()
        self.assertGreater(p.evaluate("alvos"), 0)
        p.evaluate("()=>{alvos=0;v.magnify(1.1)}")
        self.assertEqual(0, p.evaluate("alvos"))
        self.assertTrue(p.evaluate("ate(()=>alvos>0)"))

    def test_placa_lenta_perde_a_sombra_e_depois_a_oclusao(self):
        p = self.abrir(antes="window.placa=60;")
        self.assertTrue(p.evaluate("ate(()=>!v.estado.oclusao)"))
        p.evaluate("()=>{canvas.style.width='300px';v.draw();v.sombra(true)}")
        self.assertTrue(p.evaluate("ate(()=>!v.estado.oclusao&&!v.estado.sombra)"))
        self.assertEqual([[False, False], [False, True], [True, True], [False, True], [False, False]], p.evaluate("estados.map(e=>[e.sombra,e.oclusao])"))
        self.assertGreater(p.evaluate("cor(.5,.5)")[0], 150)

    def test_placa_ocupada_por_um_instante_nao_perde_a_luz(self):
        p = self.abrir()
        p.wait_for_timeout(800)
        self.assertTrue(p.evaluate("""async()=>{placa=60;medidas=0;v.sombra(true);
          if(!await ate(()=>medidas>=3))return false;placa=5;return ate(()=>medidas>=6)}"""))
        self.assertEqual([dict(luz="estudo", sombra=True, oclusao=True)], p.evaluate("estados"))

    def test_oclusao_volta_a_ser_tentada_ao_trocar_de_modo_e_a_barra_nao_repete_quadros(self):
        p = self.abrir(antes="window.placa=60;")
        self.assertTrue(p.evaluate("ate(()=>!v.estado.oclusao)"))
        quadros = """async f=>{let n=0;const gl=canvas.getContext('webgl2'),c=gl.clear;
          gl.clear=function(...a){if(a[0]&gl.COLOR_BUFFER_BIT)n++;return c.apply(this,a)};eval(f);await new Promise(r=>setTimeout(r,500));gl.clear=c;return n}"""
        self.assertEqual(4, p.evaluate(quadros, "for(let i=0;i<4;i++)v.opacidades({fundo:.1*i})"))
        self.assertFalse(p.evaluate("v.estado.oclusao"))
        p.evaluate("()=>{placa=5;v.opacidades({fundo:.5});v.enquadrar({lao:0,cra:0})}")
        self.assertTrue(p.evaluate("v.estado.oclusao"))
        self.assertTrue(p.evaluate("estados.at(-1).oclusao"))

    def test_placa_rapida_fica_com_tudo(self):
        p = self.abrir(antes="window.placa=49;")
        p.evaluate("v.sombra(true)")
        p.wait_for_timeout(700)
        self.assertEqual([dict(luz="estudo", sombra=True, oclusao=True)], p.evaluate("estados"))

    def test_contexto_perdido_refaz_a_cena_uma_vez_e_depois_avisa(self):
        p = self.abrir()
        p.evaluate("""()=>{const gl=canvas.getContext('webgl2');window.perda=gl.getExtension('WEBGL_lose_context');
          v.opacidades({fundo:.5});perda.loseContext()}""")
        p.wait_for_timeout(100)
        self.assertFalse(p.evaluate("v.draw()"))
        p.evaluate("perda.restoreContext()")
        self.assertTrue(p.evaluate("ate(()=>estados.length===1)"))
        self.assertEqual([dict(luz="simples", sombra=False, oclusao=False)], p.evaluate("estados"))
        self.assertGreater(p.evaluate("cor(.5,.5)")[0], 150)
        self.assertLess(p.evaluate("cor(.5,.7)")[2], 200)
        p.evaluate("()=>{v.angles(30,10);v.realce('frente');v.sombra(true);v.realce(null);v.opacidades({fundo:1})}")
        p.evaluate("perda.loseContext()")
        self.assertTrue(p.evaluate("ate(()=>v.estado.luz==='sem')"))
        self.assertEqual("sem", p.evaluate("estados.at(-1).luz"))
        self.assertFalse(p.evaluate("v.draw()"))
        self.assertEqual([], self.erros)

    def test_contexto_que_nao_volta_vira_aviso_em_cinco_segundos(self):
        p = self.abrir(antes="window.setTimeout=(f=>(g,ms)=>f(g,ms===5000?200:ms))(setTimeout);")
        p.evaluate("()=>{window.perda=canvas.getContext('webgl2').getExtension('WEBGL_lose_context');perda.loseContext()}")
        self.assertTrue(p.evaluate("ate(()=>v.estado.luz==='sem',2000)"))
        self.assertEqual(["sem"], p.evaluate("estados.map(e=>e.luz)"))

    def test_enquadra_o_que_foi_pedido_e_sem_pedido_o_que_e_solido(self):
        p = self.abrir()
        for chamada, esperado in (("v.enquadrar({lao:0,cra:0,foco:['frente']})", 38), ("v.enquadrar({lao:0,cra:0})", 114)):
            p.evaluate(chamada)
            p.evaluate("v.opacidades({frente:1,fundo:1})")
            largura = p.evaluate("""()=>{const v0=v.pick(160,120).point;let a=null;
              for(let x=0;x<=320;x++){const r=v.pick(x,120);if(r&&r.id==='frente'){a??=x;var b=x}}return b-a}""")
            # GUARDA: a caixa da frente tem 40 mm; a altura útil (240 px) mostra o foco com folga de 6%.
            self.assertAlmostEqual(225.6 if "frente" in chamada else 75.2, largura, delta=3, msg=str(esperado))
        p.evaluate("()=>{v.opacidades({fundo:.1});v.enquadrar({lao:0,cra:0})}")
        self.assertIsNone(p.evaluate("v.pick(20,120,.3)"))

    def test_gravacao_de_video_continua(self):
        p = self.abrir()
        p.evaluate("""()=>{window.fetch=async()=>({ok:true,json:async()=>({ok:true})});window.baixados=[];
          const c=HTMLCanvasElement.prototype.captureStream;HTMLCanvasElement.prototype.captureStream=function(q){window.filme=this;return c.call(this,q)};
          HTMLAnchorElement.prototype.click=function(){baixados.push(this.download)};
          window.painel=RadaiContourScene.controls(document.querySelector('aside'),v,'pt-BR');v.draw();
          document.querySelector('aside input[type=checkbox]').click();document.querySelector('.rce-rec').click()}""")
        self.assertTrue(p.evaluate("ate(()=>document.querySelector('.rce-rec').getAttribute('aria-pressed')==='true')"))
        for grau in (10, 20, 30):
            p.evaluate("g=>v.angles(g,0)", grau)
            p.wait_for_timeout(300)
        ponto = p.evaluate("[...filme.getContext('2d').getImageData(filme.width/2,filme.height/2,1,1).data]")
        self.assertGreater(ponto[0], 100, "o quadro do vídeo traz a cena")
        p.evaluate("document.querySelector('.rce-rec').click()")
        self.assertTrue(p.evaluate("ate(()=>baixados.length===1,9000)"))
        self.assertEqual([], self.erros)


if __name__ == "__main__":
    unittest.main()
