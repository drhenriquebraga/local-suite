"""O atlas só pode ser promovido com dados independentes, cobertura e margem em mm."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import unittest
from importar_caixas_hn import validar, FACES, GRUPOS, ORIGEM, D62_SHA256

def amostra(n=35, excluir=False):
    casos=[str(c) for c in range(n)]
    alvos={a for grupo in GRUPOS.values() for a in grupo}
    dados={}
    for i,c in enumerate(casos):
        caixa={f:(10 if f.endswith('0') else 20)+i for f in FACES}
        ancoras=dict(caixa,xc=15+i,yc=15+i,zc=15+i)
        dados[c]={'alvos':{a:caixa for a in alvos},'ancoras':{'brain':ancoras},
                  'campo':{f:(0 if f.endswith('0') else 200) for f in FACES}}
    if excluir:
        del dados[casos[-1]]['alvos']['todos_hnm_p1']
    return dict(casos=casos,dados=dados,origem=ORIGEM,sujeitos={c:c for c in casos})

class Coorte(unittest.TestCase):
    def test_duas_aquisicoes_do_mesmo_sujeito_ficam_fora_juntas(self):
        from unittest.mock import patch
        import importar_caixas_hn as real
        am = amostra()
        for velho, novo in (('0','0522c0727a'), ('1','0522c0727b')):
            am['casos'][am['casos'].index(velho)] = novo
            am['dados'][novo] = am['dados'].pop(velho)
            am['sujeitos'].pop(velho)
            am['sujeitos'][novo] = novo
        treinos=set()
        derivar=real.derivar
        def conferir(dados, alvo, ids):
            treinos.add(tuple(ids))
            return derivar(dados,alvo,ids)
        with patch.object(real,'derivar',conferir):
            rel,atlas=validar(am)
        self.assertEqual(rel['sujeitos_unicos'],34)
        self.assertTrue(all(('0522c0727a' in t)==('0522c0727b' in t) for t in treinos))
        self.assertIsNotNone(atlas)
    def test_reprova_amostra_incompleta_e_repeticao(self):
        for n in (11,13,34,36):
            with self.subTest(coorte=n),self.assertRaisesRegex(ValueError,'35 casos'):
                validar(amostra(n))
        coorte=amostra()
        coorte['casos'][-1]=coorte['casos'][0]
        with self.assertRaisesRegex(ValueError,'35 casos'):
            validar(coorte)
    def test_guarda_do_ecm_exige_todos(self):
        rel,atlas=validar(amostra(excluir=True))
        self.assertNotIn('musculos_p1',atlas['grupos'])
        self.assertNotIn('todos_hnm_p1',atlas['regras'])
        self.assertIn('orbitas',atlas['grupos'])
        self.assertEqual(rel['por_grupo']['musculos_p1']['rota'],'campo_habitual')
        self.assertEqual(rel['por_grupo']['musculos_p1']['medidos'],34)
    def test_guarda_e_ancora_sem_uids(self):
        for n in (12,35):
            with self.subTest(coorte=n):
                rel,atlas=validar(amostra(n))
                self.assertEqual(rel['margens_aprovadas_mm'],{k:5 for k in GRUPOS if k!='olhos_cristalinos'})
                self.assertEqual(atlas['procedencia']['casos_com_mapa'],n)
                self.assertNotIn('dados',atlas)
                self.assertNotIn('casos',atlas)

    def test_procedencia_e_participante_obrigatorios(self):
        for chave in ('origem','sujeitos'):
            am=amostra(12)
            del am[chave]
            with self.subTest(faltante=chave),self.assertRaises(ValueError):
                validar(am)
        am=amostra(12)
        am['sujeitos']['1']=am['sujeitos']['0']
        with self.assertRaisesRegex(ValueError,'participantes'):
            validar(am)
        am=amostra(12)
        am['dados']['0']['alvos']['hipofaringe']=dict(am['dados']['0']['alvos']['hipofaringe'],x0=float('nan'))
        with self.assertRaisesRegex(ValueError,'física'):
            validar(am)

    def test_margem_sem_folga_recusa_so_o_grupo(self):
        am=amostra(12)
        alvos=am['dados']['0']['alvos']
        alvos['hipofaringe']=dict(alvos['hipofaringe'],x0=155,x1=157)
        rel,atlas=validar(am)
        self.assertNotIn('hipofaringe',atlas['grupos'])
        self.assertEqual(rel['por_grupo']['hipofaringe']['medidos'],12)
        self.assertIn('orbitas',atlas['grupos'])

    def test_olhos_exigem_comparacao_da_variante_real(self):
        from unittest.mock import patch
        import radai_v9_caixas as cx
        certo={'sha256_bancada_d62':D62_SHA256, 'casos_bancada_d62':12,
               'pares_dice_d62':{'eye_left':12,'eye_right':12,'eye_lens_left':12,'eye_lens_right':10}}
        for falso in (dict(certo,sha256_bancada_d62='a'*64), dict(certo,pares_dice_d62={})):
            with self.assertRaisesRegex(ValueError,'D62'):
                validar(amostra(12),falso)
        _,atlas=validar(amostra(12),certo)
        atlas['procedencia']['sha256_medidas']='f'*64
        with patch.object(cx,'_atlas',return_value=atlas):
            self.assertEqual(cx.margem_do_grupo('olhos_cristalinos'),15)
            atlas['grupos']['olhos_cristalinos']['margem_mm']=10
            self.assertIsNone(cx.margem_do_grupo('olhos_cristalinos'))
            self.assertEqual(cx.margem_do_grupo('orbitas'),5)

    def test_exige_certificados_consistentes_da_coorte(self):
        from unittest.mock import patch
        import radai_v9_caixas as cx
        import SimpleITK as sitk
        import numpy as np
        _,atlas=validar(amostra(excluir=True))
        atlas['procedencia']['sha256_medidas']='f'*64
        ref=sitk.Image((100,100,100),sitk.sitkUInt8)
        mascara=np.zeros((100,100,100),dtype=bool)
        mascara[30:40,30:40,30:40]=True
        with patch.object(cx,'_atlas',return_value=atlas):
            self.assertIsNotNone(cx.caixa_de_grupo(ref,{'brain':mascara},'orbitas'))
            self.assertIsNone(cx.caixa_de_grupo(ref,{},'orbitas'))
            self.assertIsNone(cx.caixa_de_grupo(ref,{'brain':mascara},'musculos_p1'))
            atlas['grupos']['orbitas']['com_folga']=34
            self.assertIsNone(cx.caixa_de_grupo(ref,{'brain':mascara},'orbitas'))
            atlas['grupos']['orbitas']['com_folga']=35
            atlas['procedencia']['casos_com_mapa']=12
            self.assertIsNone(cx.caixa_de_grupo(ref,{'brain':mascara},'orbitas'))
        with patch.object(cx,'_atlas',return_value={}):
            self.assertIsNone(cx.margem_do_grupo('orbitas'))
if __name__=='__main__':unittest.main(verbosity=2)
