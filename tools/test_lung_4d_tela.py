# -*- coding: utf-8 -*-
"""A tela do 4D no navegador: o cine e a cadência medida, o nódulo de cada fase, a lacuna, a troca de dono, o 3D no clique e o ITV."""
import json
import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

RAIZ = Path(__file__).resolve().parent.parent
os.chdir(RAIZ)
sys.path[:0] = [str(RAIZ / 'app'), str(RAIZ / 'tools')]
import _componentes
_componentes.ligar_caminho()
import uvicorn
from playwright.sync_api import sync_playwright
from pydicom.uid import generate_uid

import radai_lung as L
import serie_4d_sintetica as G
import test_pulmao_sem_plugin

FASES = (0, 10, 20, 30, 40, 50, 60, 70, 80, 90)
SEM_NODULO = 30
CLIQUE = 'Clique para atualizar a reconstrução 3D'


def exame(casa, lado=128, cortes=32, z0=111, fases=FASES):
    estudo, frame, linhas = generate_uid(), generate_uid(), []

    def por(nome, descricao, fase, numero, **kw):
        pasta = str(Path(casa) / nome)
        linhas.append({'pasta': pasta, 'uid': G.escrever(pasta, descricao, estudo, frame, fase, numero, **kw)})
    for i, f in enumerate(fases):
        por('f%02d' % f, G.descricao_da_fase(f), f, i + 2, lado=lado, cortes=cortes, z0=z0)
    por('media', '4D AVG', None, 30, lado=lado, cortes=cortes, z0=z0)
    por('completa', 'TORAX COMPLETO 1 MM', None, 40, lado=100, cortes=96, passo_mm=1.0, z0=z0 + 1)
    return linhas


def rede_com_lacuna(vazia=SEM_NODULO):
    vez = []

    def rede(ref, cfg):
        vez.append(1)
        m = G.rede_de_mentira(ref, cfg)
        return None if FASES[(len(vez) - 1) % len(FASES)] == vazia else m
    return rede


class Tela(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        Painel = test_pulmao_sem_plugin.PainelComPastaAntiga
        Painel.setUpClass()
        cls.addClassCleanup(Painel.doClassCleanups)
        casa = tempfile.TemporaryDirectory(prefix='radai_4d_tela_', ignore_cleanup_errors=True)
        cls.addClassCleanup(casa.cleanup)
        cls.linhas = exame(casa.name)
        cls.casa = Path(casa.name)
        porta = int(os.environ.get('RADAI_PORTA_DE_TESTE') or 0)
        servidor = uvicorn.Server(uvicorn.Config(Painel.vigia.app, host='127.0.0.1', port=porta, log_level='error', lifespan='off'))
        fio = threading.Thread(target=servidor.run, daemon=True)
        fio.start()
        while not servidor.started:
            time.sleep(.1)
        cls.addClassCleanup(fio.join, 20)
        cls.addClassCleanup(setattr, servidor, 'should_exit', True)
        cls.endereco = 'http://127.0.0.1:%d' % servidor.servers[0].sockets[0].getsockname()[1]
        pw = sync_playwright().start()
        cls.addClassCleanup(pw.stop)
        cls.navegador = pw.chromium.launch()
        cls.addClassCleanup(cls.navegador.close)

    def abrir(self, idioma='pt-BR', tema='escuro'):
        contexto = self.navegador.new_context(viewport={'width': 1366, 'height': 768}, locale=idioma)
        self.addCleanup(contexto.close)
        contexto.add_init_script("localStorage.setItem('radai_idioma','%s');localStorage.setItem('radai_tema','%s')" % (idioma, tema))
        self.p = p = contexto.new_page()
        p.set_default_timeout(180000)
        self.erros, self.malhas = [], []
        p.on('pageerror', lambda e: self.erros.append(str(e)[:300]))
        p.on('request', lambda r: '4d/malhas' in r.url and self.malhas.append(r.url))
        p.goto(self.endereco + '/contourlab/4d', wait_until='domcontentloaded')
        p.wait_for_function("window.RadaiDicomToolbar&&window.uiConfirmar&&document.querySelector('#ferramentas .rdt-toolbar')")
        p.evaluate("l=>{carregar({series:l})}", self.linhas)
        p.wait_for_function("cine||get('erro').textContent")
        self.assertEqual('', p.inner_text('#erro'))

    def carregado(self):
        self.p.wait_for_function('fases.every(pronta)')

    def procurar(self):
        with patch.object(L, 'inferir', rede_com_lacuna()), patch('radai_lung_receipts.ler', return_value=None):
            self.p.click('#rodar')
            self.responder()
            self.p.wait_for_function('ativo', timeout=30000)
            self.p.wait_for_function('!ativo&&resultado&&Object.keys(resultado.fases).length===fases.length', timeout=900000)

    def responder(self):
        self.p.click('.rt-pergunta .rt-fala-acoes button:last-child, #ui-pnl-veu.vis .ui-bt.pri')

    def fase(self):
        return self.p.inner_text('#fases [aria-pressed=true]')

    def miolo(self):
        """Soma dos pontos do corte axial à vista: muda quando a imagem muda."""
        return self.p.evaluate("(()=>{const c=telas.axial.canvas,d=c.getContext('2d').getImageData(0,0,c.width,c.height).data;let s=0;for(let i=0;i<d.length;i+=4)s+=d[i];return s})()")

    def test_o_cine_toca_o_que_ja_chegou_e_responde_ao_teclado_e_ao_mouse(self):
        self.abrir()
        p = self.p
        self.assertEqual(3, p.locator('.q4-quadro[data-plano]:visible').count())
        p.wait_for_function("/^Fases carregadas: \\d+ de 10$/.test(get('carregadas').textContent)")
        p.wait_for_function('fases.filter(pronta).length>1')
        p.click('#tocar')
        p.wait_for_function('pintadas>1')
        self.carregado()
        self.assertEqual('', p.inner_text('#carregadas'))
        p.select_option('#velocidade', '20')
        antes = p.evaluate('[pintadas,performance.now()]')
        p.wait_for_timeout(6000)
        depois = p.evaluate('[pintadas,performance.now()]')
        cadencia = (depois[0] - antes[0]) * 1000 / (depois[1] - antes[1])
        print('cadência: %.1f fases por segundo nos três planos' % cadencia)
        self.assertGreaterEqual(cadencia, 10)
        p.keyboard.press('Space')
        p.wait_for_function('!rodando')

        p.click('#fases button:first-child')
        self.assertEqual('0%', self.fase())
        p.focus('[data-plano=axial] canvas')
        p.keyboard.press('ArrowRight')
        self.assertEqual('10%', self.fase())
        self.assertIn('10%', p.inner_text('[data-plano=axial] figcaption'))
        p.keyboard.press('ArrowLeft')
        p.keyboard.press('ArrowLeft')
        self.assertEqual('90%', self.fase())

        p.check('#volta')
        vistas = p.evaluate("""async()=>{const v=[];verFase(fases[0]);tocar(true);const a=verFase;
          const fim=performance.now()+2600;let u='';while(performance.now()<fim){if(vista!==u){u=vista;v.push(fases.indexOf(vista));}await new Promise(requestAnimationFrame);}tocar(false);return v;}""")
        self.assertGreater(len(vistas), 12)
        self.assertLessEqual(max(abs(a - b) for a, b in zip(vistas, vistas[1:])), 1, vistas)

        z = p.evaluate('pos[2]')
        p.focus('[data-plano=axial] canvas')
        p.keyboard.press('ArrowUp')
        self.assertAlmostEqual(z + 3, p.evaluate('pos[2]'), places=2)
        self.carregado()
        claro = self.miolo()
        p.select_option('#janela', '40,400')
        self.assertNotEqual(claro, self.miolo())
        p.hover('[data-plano=coronal] canvas')
        p.keyboard.down('Control')
        p.mouse.wheel(0, -120)
        p.keyboard.up('Control')
        p.wait_for_function('zoom>1.1')
        y = p.evaluate('pos[1]')
        p.mouse.wheel(0, -120)
        p.wait_for_function('y=>pos[1]!==y', arg=y)
        self.assertEqual([], self.erros)

    def test_do_nodulo_ao_itv_com_lacuna_troca_de_dono_e_3d_no_clique(self):
        self.abrir()
        p = self.p
        self.carregado()
        self.assertEqual(CLIQUE, p.locator('#atualizar3d').text_content())
        self.assertFalse(p.is_visible('#atualizar3d'))
        self.procurar()
        self.assertEqual(1, p.locator('.q4-nodulo').count())
        self.assertIn('Contorno em 9 de 10 fases procuradas', p.inner_text('#nodulos'))

        self.assertEqual(['30%'], p.locator('#fases .vazia').all_inner_texts())
        self.assertEqual(1, p.locator('#curva rect[stroke-dasharray]').count())
        self.assertEqual(2, p.locator('#curva path').nth(2).get_attribute('d').count('M'))
        self.assertIn('Sem contorno deste nódulo: 30%', p.inner_text('#lacunas'))
        amplitude = p.locator('#legenda b').all_inner_texts()
        self.assertAlmostEqual(24, float(amplitude[2].replace(',', '.')), delta=1.6)

        x = p.get_attribute('#agora', 'x1')
        p.click('#fases button:nth-child(6)')
        self.assertNotEqual(x, p.get_attribute('#agora', 'x1'))

        p.wait_for_timeout(800)
        self.assertEqual([], self.malhas)
        p.click('#atualizar3d')
        p.wait_for_function('montado&&!montando')
        self.assertEqual(10, len(self.malhas))
        self.assertFalse(p.is_visible('#atualizar3d'))
        a = p.evaluate("(()=>{verFase(fases[0]);const c=get('cena');cena.draw();return c.toDataURL()})()")
        b = p.evaluate("(()=>{verFase(fases[5]);const c=get('cena');cena.draw();return c.toDataURL()})()")
        self.assertNotEqual(a, b, 'o nódulo anda no 3D')

        p.fill('.q4-nodulo input', 'LSD')
        p.keyboard.press('Enter')
        p.wait_for_function("resultado.nodulos[0].nome==='LSD'")
        p.select_option('#corrigir select', '|novo')
        p.wait_for_function('resultado.nodulos.length===2')
        self.assertTrue(p.is_visible('#atualizar3d'))
        self.assertEqual(10, len(self.malhas))
        p.select_option('#corrigir select', '|N001')
        p.wait_for_function('resultado.nodulos.length===1')

        p.click('#caixaItv>summary')
        self.assertIn('TORAX COMPLETO', p.locator('#alvo option:checked').inner_text())
        p.fill('#margem', '3')
        p.click('#montar')
        p.wait_for_function('resultado.itvs.length===1')
        dito = p.inner_text('#itvs')
        for t in ('ITV de LSD: ', 'Margem: 3,0 mm', 'Na série TORAX COMPLETO', 'Somadas 9 de 10 fases. Sem contorno: 30%.', 'Rascunho para revisão médica.'):
            self.assertIn(t, dito)
        self.assertEqual(10, len(self.malhas))
        p.click('#exportar')
        p.wait_for_selector('.rt-fala-itens li')
        self.assertIn('Somadas 9 de 10 fases', p.inner_text('.rt-fala-itens'))
        self.responder()
        p.wait_for_function("!ativo&&get('statusGravar').textContent.includes('ITV gravado')")
        self.assertEqual(1, len(list((self.casa / 'completa').glob('RS_RadAI_ITV4D_*.dcm'))))
        self.assertEqual([], self.erros)


if __name__ == '__main__':
    unittest.main()
