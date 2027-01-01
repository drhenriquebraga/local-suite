"""Iscas da revisão 9.0. Releitura das demais ROIs com uma cóclea no lado incorreto."""
from datetime import datetime
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from contextlib import ExitStack

HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE.parent/'app'),str(HERE)]
import numpy as np
import pydicom
import SimpleITK as sitk
import engine
import radai_v9_motores as v
import radai_constructs
import radai_geom
import radai_records
from make_test_series import escreve_serie
from test_constructs import _mandibula_com_ramos

def roi(shape, quadrant):
    m=np.zeros(shape,bool)
    z,y,x=quadrant
    m[z:z+4,y:y+5,x:x+5]=1
    return engine.MascaraCompacta.de(m)

class RevisaoMotores(unittest.TestCase):
    def test_lateralidade_local_e_origem_das_duas_metades_dos_olhos(self):
        with tempfile.TemporaryDirectory() as tmp:
            serie=Path(tmp)/'DICOM'
            escreve_serie(str(serie),'FANTOMA_A1',datetime(2026,11,28),60)
            ref=engine.load_sitk(str(serie))
            shape=tuple(reversed(ref.GetSize()))
            cx=tuple((0,n) for n in shape)
            mand=np.zeros(shape,bool)
            a=_mandibula_com_ramos()
            mand[:a.shape[0],:a.shape[1],:a.shape[2]]=a
            esquerda=roi(shape,(30,20,90))
            direita=roi(shape,(26,25,42))
            meio=roi(shape,(27,18,65))
            x0=ref.TransformIndexToPhysicalPoint((64,0,0))[0]
            calls=[];eventos=[];margens=[]
            def rede(task,rec,c,forma,exe,dev,log,cancel,raiz,espelho,tabela,to,dados,ampla):
                calls.append((espelho,set(tabela)))
                r={}
                for i,k in tabela.items():
                    if i==4:r[k]=engine.MascaraCompacta.de(mand)
                    elif i in (9,):r[k]=direita
                    elif i in (13,15):r[k]=esquerda
                    else:r[k]=meio
                return r
            alvos={'mandible','cochlea_right','cochlea_left','arytenoid_cartilage','glottis','supraglottis','eye_left'}
            with patch.object(v,'_caixa',return_value=cx),patch.object(v,'disponivel',return_value=(True,'')),patch.object(
                    v.campos,'limites_fisicos',return_value=((x0,0,0),(x0,0,0))),patch.object(
                    v.campos,'caixa_de_grupo',side_effect=lambda ref, base, grupo: cx if grupo=='cocleas' else None
                    ),patch.object(v,'_prever',side_effect=rede):
                r=v.contornar('cads_558',ref,{'total_v3':{}},avulsa=True,destinos=alvos,
                              ao_recusar=lambda t,e:eventos.append(v.evento(t,e)),
                              ao_medir=lambda task,caixa,**kw:margens.append(caixa['margem_mm']))
            self.assertEqual(set(r),alvos-{'cochlea_left'})
            self.assertEqual(margens,[None,v.campos.margem_do_grupo('cocleas'),None])
            self.assertEqual(eventos,[{'task':'cads_558','classe':'lateralidade_recusada','roi':'cochlea_left'}])
            self.assertTrue(any(esp and {13,15}<=ids for esp,ids in calls))
            self.assertFalse(any(not esp and bool({12,14}&ids) for esp,ids in calls))
            masks={k:np.asarray(m,dtype=bool) for k,m in r.items()}
            atms=radai_constructs.atms(masks,radai_geom.Grade(tuple(reversed(ref.GetSpacing()))))
            for k,item in atms.items():
                self.assertIsNotNone(item.mascara,k)
                masks[k]=item.mascara
            with patch.object(tempfile,'tempdir',tmp):
                ds,_=engine.build_rtstruct(str(serie),masks,tasks=['cads_558'],cru=True,
                    modalidade='CT',nomes_por_roi={k:k for k in masks})

            rt=pydicom.dcmread(str(ds))
            labels={int(n.ROINumber):n.ROIName for n in rt.StructureSetROISequence}
            present={labels[int(n.ReferencedROINumber)] for n in rt.ROIContourSequence if n.ContourSequence}
            self.assertEqual(len(present),len(alvos)-1+2,present)
            self.assertFalse(any('cochlea_left' in n.lower() for n in present))
            self.assertTrue(all(len(c.ContourImageSequence)==1 for roi_ds in rt.ROIContourSequence for c in roi_ds.ContourSequence))

    def test_tres_classes_e_persistencia_sem_gate_inelegivel(self):
        img=sitk.Image(18,20,14,sitk.sitkInt16)
        base={'total_v3':{'prostate':np.ones((14,20,18),dtype=bool)}}
        sel={'modo':'perso','modalidade':'CT','tasks':{'cubero_hn':True},'tasks_marcadas':['cubero_hn']}
        cenarios=[('peso','pacote_incompleto','missing_weights'),('abdome','inelegivel','not_applicable'),
                  ('runner','erro_execucao','failed')]
        with tempfile.TemporaryDirectory() as p:
            for caso,classe,estado in cenarios:
                with self.subTest(caso=caso),ExitStack() as st:
                    estado_tela=[];registro={};falharam=[];log=[]
                    perfil={'tasks':{}}
                    tk=radai_records._perfil_ativo.set(perfil)
                    st.callback(radai_records._perfil_ativo.reset,tk)
                    if caso=='peso':
                        pt=Path(p)
                        (pt/'plans.json').write_text('{}')
                        (pt/'dataset.json').write_text('{}')
                        st.enter_context(patch.object(v,'pasta',return_value=pt))
                    else:
                        st.enter_context(patch.object(v,'disponivel',return_value=(True,'')))
                    if caso=='runner':
                        campo = ((0,14),(0,20),(0,18))
                        st.enter_context(patch.object(v,'_caixa',return_value=campo))
                        st.enter_context(patch.object(v.campos,'caixa_de_grupo',return_value=campo))
                        st.enter_context(patch.object(v,'_prever',side_effect=RuntimeError('worker saiu com 1')))
                    v.executar_selecao(sel,('pelve',),img,dict(base),device='cpu',log=log.append,
                        progresso=lambda ts,e:estado_tela.append(e),
                        avisar=lambda t,e:v.registrar_evento(registro,falharam,t,e))
                    self.assertEqual(estado_tela,['running',estado])
                    self.assertEqual(registro['eventos_motores'][0]['classe'],classe)
                    self.assertEqual(perfil['tasks']['cubero_hn']['eventos'],[{'classe':classe}])
                    self.assertEqual(bool(falharam),caso!='abdome')
                    if caso=='peso':
                        self.assertIn('Refaça o preparo',registro['eventos_motores'][0]['erro'])
                    if caso=='runner':
                        self.assertEqual(falharam[0]['classe_retry'],'deterministico')

    def test_study_torax_ancora_no_heart_ai_com_pericardio(self):
        self._conferir_coracao('torax_mama', ['moose_lv'])

    def test_mama_sem_full_entrega_so_o_ventriculo_esquerdo(self):
        self._conferir_coracao('mama', [])

    def _conferir_coracao(self, codigo, avulsas):
        from functools import wraps
        from radai_output import Saida
        with tempfile.TemporaryDirectory() as tmp, patch.object(tempfile,'tempdir',tmp):
            d=Path(tmp)
            (d/'saida').mkdir()
            escreve_serie(str(d/'serie'),'FANTOMA_VE',datetime(2026,11,28),32)
            ref=engine.load_sitk(str(d/'serie'))
            forma=tuple(reversed(ref.GetSize()))
            zz,yy,xx=np.ogrid[:forma[0],:forma[1],:forma[2]]
            def elip(z,y,x,rz,ry,rx):
                return ((zz-z)/rz)**2 + ((yy-y)/ry)**2 + ((xx-x)/rx)**2 <= 1.
            cor=elip(15,63,61,11,17,16)
            peri=elip(15,63,66,13,22,27)
            cere=elip(15,62,60,3,4,3)
            cee=elip(15,62,69,3,4,4)
            base=engine.MasksCruas(cor.astype('uint8'),{1:'heart'})
            cav=engine.MasksCruas(peri.astype('uint8'),{1:'pericardium'})
            cruas={'total_v3':base,'trunk_cavities':cav}
            captures={}
            execucao=v.executar_selecao({'modo':'perso','protocolos':[codigo],'tasks_marcadas':avulsas},('torax',),ref,cruas,device='cpu')
            self.assertEqual(execucao,[])
            pre=engine.preparar_full
            @wraps(pre)
            def conferir_pre(*args,**kw):
                m,meta=pre(*args,**kw)
                self.assertIn('heart', m, (list(m),meta.get('nao_sairam'),meta.get('regras_de_gravacao'),captured_log[-20:]))
                captures['heart_final']=np.asarray(m['heart'],bool).copy()
                return m,meta
            def gravar_campo(task,rec,c,forma,exe,dev,log,cancel,raiz,espelho,tabela,to,dados,ampla):
                self.assertEqual(task,'moose_lv')
                captures['campo']=c
                return {'heart_ventricle_left':engine.MascaraCompacta.de(cee),
                        'heart_ventricle_right':engine.MascaraCompacta.de(cere),
                        'heart_myocardium':engine.MascaraCompacta.de(elip(15,62,69,5,6,6) & ~cee)}
            captured_log=[]
            saida=Saida(engine,d/'serie',d/'saida','RS_RadAI_Teste.dcm',tasks=['total_v3','trunk_cavities'],modalidade='CT',log=captured_log.append)
            with patch.object(engine,'preparar_full',conferir_pre),patch.object(v,'disponivel',return_value=(True,'')),patch.object(v,'_prever',side_effect=gravar_campo):
                ret=saida.full_e_oar(cruas,modo='perso',protocolos=[codigo],tasks_marcadas=avulsas,volume_hu=sitk.GetArrayViewFromImage(ref),
                                     arcos_costais_moose=False,reto_jhu=False,prv_da=False)
            ref_campo=lambda m:v.campos.caixa_ancoras(ref,{'heart':m},('heart',),30)
            self.assertTrue(np.any(captures['heart_final'] & ~cor))
            self.assertNotEqual(ref_campo(cor),ref_campo(captures['heart_final']))
            self.assertEqual(captures['campo'],ref_campo(captures['heart_final']))
            rt=pydicom.dcmread(str(ret['entregue']))
            nomes={str(n.ROIName) for n in rt.StructureSetROISequence}
            self.assertIn('Ventricle_L_ai',nomes)
            self.assertEqual('Ventricle_R_ai' in nomes,codigo!='mama',nomes)
            if codigo == 'mama':
                self.assertNotIn('Myocardium_ai', nomes)
            self._conferir_ventriculos(rt, cee)

    def _conferir_ventriculos(self, rt, cavidade):
        import radai_geom
        numero={int(n.ROINumber):str(n.ROIName) for n in rt.StructureSetROISequence}
        aneis={}
        for r in rt.ROIContourSequence:
            for c in r.ContourSequence:
                p=np.asarray(c.ContourData,float).reshape(-1,3)
                aneis.setdefault(numero[int(r.ReferencedROINumber)],{}).setdefault(round(p[0,2],2),[]).append(p[:,:2])
        def cortes(nome):
            return len(aneis[nome])
        self.assertGreater(cortes('Ventricle_L_ai'),int(cavidade.any((1,2)).sum()))
        for nome in ('Ventricle_L_ai','Ventricle_R_ai'):
            for z,meus in aneis.get(nome,{}).items():
                for p in meus:
                    self.assertTrue(radai_geom._dentro_dos_aneis(p,aneis['Heart_ai'][z]).all(),(nome,z))

    def test_retorno_do_filho_preserva_a_classe_do_ve(self):
        faltas=[];status=[]
        def avisar(t,e):faltas.append(v.evento(t,e))
        ve=v.VentriculoPendente(None,None,{},lambda _,e:status.append(e),avisar)
        ve.erro_do_filho({'classe':'lateralidade_recusada','roi':'heart_ventricle_left'})
        self.assertEqual(faltas[0]['classe'],'lateralidade_recusada')
        ve.aplicar(None)
        self.assertEqual(faltas[1]['classe'],'inelegivel')
        self.assertEqual(status,['running','not_applicable'])

if __name__=='__main__':unittest.main(verbosity=2)
