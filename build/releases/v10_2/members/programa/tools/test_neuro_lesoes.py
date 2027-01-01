"""Metástase com borda fina e vasos: da saída da rede ao RTSTRUCT, à tela e à volta para o plugin sem os vasos."""
import copy
from dataclasses import replace
import io
import json
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

from _neuro_base import HOST, PLUGIN, TEMP_ROOT, make_series
import numpy as np
import pydicom
from pydicom.uid import generate_uid
import SimpleITK as sitk

import radai_lesao_rm
import radai_rt
import radai_vasos_rm
from neuro_rt import lesion_refine
from neuro_rt.adapters.base import ModelRunContext, PreparedInputs, RunCancelled
from neuro_rt.adapters.raidionics import RaidionicsAdapter, RawPrediction
from neuro_rt.export import mask_matches_contours, source_planes
from neuro_rt.imaging import geometry, load_input
from neuro_rt.lesion_refine import LESION, MODEL, VESSELS
from neuro_rt.model_registry import load_catalog
from neuro_rt.protocol_presets import ProtocolPresets
from neuro_rt.result_store import ResultStore, public_view, validate_manifest
from neuro_rt.study_protocols import (plan_outputs, restored_plan, restored_request, stored_plan, stored_request,
                                      validate_delivery_plan)
from neuro_rt.study_types import InputBinding, ModelResult, SeriesDescriptor, StudyManifest

CATALOGO = {spec['id']: spec for spec in load_catalog()}


def gravar_serie(pasta, cabeca):
    """A cabeça de brinquedo como série DICOM oblíqua, com o primeiro arquivo no corte mais alto."""
    pasta.mkdir(parents=True)
    serie, estudo, quadro = generate_uid(), generate_uid(), generate_uid()
    molde, _ = make_series(pasta.parent / 'molde', slices=1)
    base = pydicom.dcmread(next((pasta.parent / 'molde').iterdir()))
    z, y, x = cabeca.eixos()
    for k, corte in enumerate(np.clip(cabeca.img, 0, 4000).round().astype(np.uint16)):
        ds = copy.deepcopy(base)
        ds.SOPInstanceUID = ds.file_meta.MediaStorageSOPInstanceUID = generate_uid()
        ds.SeriesInstanceUID, ds.StudyInstanceUID, ds.FrameOfReferenceUID = serie, estudo, quadro
        ds.InstanceNumber = k + 1
        ds.ImagePositionPatient = [round(float(v), 6) for v in cabeca.paciente([k, 0, 0])]
        ds.ImageOrientationPatient = [round(float(v), 9) for v in (*x, *y)]
        ds.PixelSpacing = [float(cabeca.SP[1]), float(cabeca.SP[2])]
        ds.SliceThickness = float(cabeca.SP[0])
        ds.Rows, ds.Columns = corte.shape
        ds.PixelData = corte.tobytes()
        ds.save_as(pasta / ('%03d.dcm' % k), enforce_file_format=True)
    return str(serie), str(quadro)


def aceito_antes(dados):
    """As regras do leitor 1.3.23, que não conhece os vasos nem a lista de lesões."""
    nome = re.compile(r'(?:view\.json|renderer\.js|(?:axial|coronal|sagittal)_[0-9]{3,5}\.svg|roi_[0-9]{3,5}\.stl)')
    assert set(dados) <= set(StudyManifest.__dataclass_fields__)
    for resultado in dados['results']:
        nativas = {c['class_id'] for c in CATALOGO[resultado['model_id']]['classes']}
        for mascara in resultado['masks']:
            assert mascara['class_id'] in nativas, mascara['class_id']
        assert resultado['status'] != 'completed' or resultado['masks']
    for a in dados['artifacts']:
        assert a['kind'] in ('mask', 'view', 'slice', 'mesh', 'rtstruct', 'derived_ct'), a['kind']
        assert Path(a['path']).suffix.lower() not in ('.npz', '.bin'), a['path']
        assert 'logical_name' not in a or nome.fullmatch(a['logical_name']), a


class DoModeloAoArquivo(unittest.TestCase):
    """Uma cabeça sintética oblíqua, a máscara no lugar da rede e o caminho do produto daí para a frente."""

    @classmethod
    def setUpClass(cls):
        from test_lesao_rm import Cabeca
        cls.cabeca = c = Cabeca()
        cls.raiz = Path(tempfile.mkdtemp(dir=TEMP_ROOT))
        cls.dados = cls.raiz / 'dados'
        cls.job = cls.dados / 'jobs' / 'estudo-1'
        original = cls.raiz / 'original'
        uid, quadro = gravar_serie(original, c)
        shutil.copytree(original, cls.job / 'dicom_source')
        cls.imagem, fonte = load_input(original, uid)
        fonte['input_path'] = str(original)
        cls.fonte = fonte
        (cls.job / 'source.json').write_text(json.dumps(fonte))
        (cls.job / 'inputs').mkdir()
        referencia = cls.job / 'inputs/reference.nii.gz'
        sitk.WriteImage(cls.imagem, str(referencia))
        cls.referencia = SeriesDescriptor('serie', uid, 'paciente', 'estudo', 'MR', geometry(cls.imagem),
                                          frame_of_reference_uid=quadro, sop_instance_uids=fonte['sop_uids'])
        cls.contexto = ModelRunContext(CATALOGO[MODEL], [InputBinding('T1c', 'serie')], cls.referencia, {'serie': cls.referencia},
                                       {'serie': referencia}, cls.job / 'models' / MODEL, cls.raiz / 'modelos', 'cpu', host_app=HOST)
        cls.etapas = []
        cls.contexto.progress = lambda etapa, parte: cls.etapas.append((etapa, parte))
        motor = cls.contexto.job_dir / 'raidionics'
        # GUARDA: a matriz do fantoma tem o primeiro corte em cima; a série lida vem de baixo para cima.
        for nome, bits in (('masks/Tumor', c.rede), ('brain_predictions/labels_Brain', c.encefalo)):
            volume = sitk.GetImageFromArray(bits[::-1].astype(np.uint8))
            volume.CopyInformation(cls.imagem)
            (motor / nome).parent.mkdir(parents=True, exist_ok=True)
            sitk.WriteImage(volume, str(motor / (nome + '.nii.gz')))
        cls.motor = motor
        cls.preparado = PreparedInputs([str(referencia)], ['T1c'], geometry(cls.imagem), cls.referencia, [], 'x', str(referencia),
                                       str(cls.contexto.job_dir / 'restored'))
        cls.v1 = {'schema': 'neuro-rt/result/1', 'model_id': MODEL, 'geometry': geometry(cls.imagem), 'status': 'completed',
                  'masks': [{'label': 'Tumor', 'path': 'masks/Tumor.nii.gz', 'voxels': int(c.rede.sum())}]}

        with patch.object(radai_vasos_rm, 'LADO_MM', 44.0), patch.object(radai_vasos_rm, 'EM_VOLTA_MM', 14.0), \
                patch.object(radai_lesao_rm, 'GRUPO_MAX_ML', 200.0):
            cls.resultado = RaidionicsAdapter().normalize_result(RawPrediction(cls.v1, motor, cls.preparado), cls.contexto)
        marcado = replace(cls.resultado, masks=[replace(m, provenance={**m.provenance, 'protocol_id': 'personalizado'})
                                                for m in cls.resultado.masks])
        cls.manifesto = StudyManifest('pedido', 'estudo-1', '1.0', 1, cls.referencia, [MODEL], [marcado], 'completed', 'cpu', 'cpu')
        cls.escrever(cls.manifesto)

    @classmethod
    def escrever(cls, manifesto):
        (cls.job / 'study-manifest.json').write_text(json.dumps(manifesto.to_dict()))

    def mascara(self, classe):
        return next(m for m in self.resultado.masks if m.class_id == classe)

    def bits(self, classe):
        return sitk.GetArrayFromImage(sitk.ReadImage(self.mascara(classe).path)) > 0

    def exportar(self, pedido=None):
        alvo = self.job / 'request.json'
        alvo.unlink(missing_ok=True)
        if pedido:
            alvo.write_text(json.dumps({'studies': [dict(pedido, study_id='estudo-1')]}))
        self.escrever(self.manifesto)
        with (self.job / 'export.log').open('wb') as registro:
            chamada = 'import sys, runpy; sys.path.insert(0, sys.argv.pop(1)); runpy.run_module("neuro_rt.export_study", run_name="__main__")'
            volta = subprocess.run([sys.executable, '-X', 'utf8', '-B', '-c', chamada, str(PLUGIN), '--job-dir', str(self.job),
                                    '--host-app', str(HOST)], cwd=PLUGIN, stdout=registro, stderr=registro, timeout=400)
        self.registro = (self.job / 'export.log').read_text(encoding='utf-8', errors='replace')
        self.assertEqual(volta.returncode, 0, self.registro[-2500:])
        recibo = json.loads((self.job / 'study-manifest.json').read_text())['export_receipt']
        self.assertEqual(recibo['omitted_rois'], [])
        ds = pydicom.dcmread(recibo['published_file'])
        numeros = {int(r.ROINumber): str(r.ROIName) for r in ds.StructureSetROISequence}
        return ds, {numeros[int(rc.ReferencedROINumber)]: rc for rc in ds.ROIContourSequence}

    def test_a_borda_e_os_vasos_saem_da_etapa_do_modelo(self):
        self.assertEqual([m.class_id for m in self.resultado.masks], [LESION, VESSELS])
        self.assertEqual([w.code for w in self.resultado.warnings], ['LEGACY_V1'])
        dados = self.mascara(LESION).provenance['lesion_refinement']
        self.assertEqual((dados['vessels'], [r['number'] for r in dados['lesions']]), ('ok', [1, 2, 3]))
        json.dumps(self.resultado.to_dict(), allow_nan=False)
        rede = sitk.GetArrayFromImage(sitk.ReadImage(str(self.motor / 'masks/Tumor.nii.gz'))) > 0
        self.assertTrue(rede.any() and not np.array_equal(rede, self.bits(LESION)))
        self.assertFalse((self.bits(LESION) & self.bits(VESSELS)).any())
        self.assertIn(('refining', .1), self.etapas)
        self.assertEqual(sorted(p for e, p in self.etapas if e == 'refining'), [p for e, p in self.etapas if e == 'refining'])

    def test_as_medidas_estao_no_lugar_da_lesao_do_paciente(self):
        linhas = self.mascara(LESION).provenance['lesion_refinement']['lesions']
        for linha, nome in zip(linhas, ('anel', 'colada', 'pequena')):
            centro, raio, _ = self.cabeca.LESOES[nome]
            np.testing.assert_allclose(linha['center_lps'], centro, atol=.4, err_msg=nome)
            self.assertAlmostEqual(linha['volume_cm3'] / (4 / 3 * np.pi * raio ** 3 / 1000), 1, delta=.22, msg=nome)
            self.assertAlmostEqual(linha['diameter_3d_mm'], 2 * raio, delta=.9)
            self.assertEqual(linha['state'], 'refined')
        self.assertTrue(linhas[1]['vessel']['touches'])

    def test_o_contorno_pronto_chega_ao_rtstruct_e_devolve_a_mascara(self):
        ds, rois = self.exportar()
        self.assertEqual(set(rois), {'Metastasis_ai', 'BrainVessels_ai'})
        self.assertTrue(all(len(nome) <= 16 for nome in rois))
        planos = source_planes(self.fonte)
        for nome, classe in (('Metastasis_ai', LESION), ('BrainVessels_ai', VESSELS)):
            self.assertTrue(mask_matches_contours(rois[nome], self.bits(classe), planos), nome)
        for roi in ds.StructureSetROISequence:
            self.assertEqual(str(roi.ROIGenerationDescription), radai_rt.PROCEDENCIA_SUBPIXEL_LESAO)
        self.assertNotIn('recusado', self.registro)
        notas = ' '.join(str(o.ROIObservationDescription) for o in ds.RTROIObservationsSequence)
        self.assertIn('/ classe vessels', notas)

        pontos = np.concatenate([np.array(c.ContourData, float).reshape(-1, 3) for c in rois['Metastasis_ai'].ContourSequence])
        longe = np.min([np.abs(np.linalg.norm(pontos - centro, axis=1) - raio) for centro, raio, _ in self.cabeca.LESOES.values()], 0)
        self.assertLess(float(np.percentile(longe, 90)), .5)
        self.assertEqual(ds.ApprovalStatus, 'UNAPPROVED')

    def test_quem_tira_os_vasos_recebe_so_a_metastase(self):
        plano = lambda *classes: {'plan': stored_plan({'anatomy': None, 'findings': [MODEL], 'rois': {MODEL: list(classes)}})}
        self.assertEqual(set(self.exportar(plano(LESION))[1]), {'Metastasis_ai'})
        antigo = {'plan': {'anatomy': None, 'findings': [MODEL], 'rois': {MODEL: [LESION]}}}
        self.assertEqual(set(self.exportar(antigo)[1]), {'Metastasis_ai', 'BrainVessels_ai'}, 'plano gravado antes ganha os vasos')
        self.assertEqual(set(self.exportar({'export_classes': {MODEL: [LESION]}})[1]), {'Metastasis_ai', 'BrainVessels_ai'})

    def vistas(self):
        self.escrever(self.manifesto)
        destino = self.job / 'views'
        destino.mkdir(exist_ok=True)
        dados = json.loads((self.job / 'study-manifest.json').read_text())
        return destino, lesion_refine.write_views(self.job, dados, self.imagem, destino)

    def test_os_arquivos_da_tela_seguem_o_contrato(self):
        destino, saida = self.vistas()
        nomes = [a['logical_name'] for a in saida['artifacts']]
        self.assertEqual(sorted(nomes), ['lesao_001.bin', 'lesao_002.bin', 'lesao_003.bin', 'lesoes.json'])
        self.assertTrue(all(a['kind'] == 'lesion' and a['path'] == 'views/' + a['logical_name'] for a in saida['artifacts']))
        lido = json.loads((destino / 'lesoes.json').read_text(encoding='utf-8'))
        self.assertEqual((lido['schema'], lido['vessels']), ('neuro-rt/lesions/1', 'ok'))
        self.assertNotIn(str(self.raiz.name), json.dumps(lido))
        for linha, nome in zip(lido['lesions'], ('anel', 'colada', 'pequena')):
            centro, raio, _ = self.cabeca.LESOES[nome]
            blocos = np.frombuffer((destino / linha['file']).read_bytes(), np.uint8).reshape(3, *linha['shape'])
            grade = np.indices(linha['shape']).reshape(3, -1).T * linha['spacing_mm']
            verdade = np.linalg.norm(grade @ np.array(linha['axes_lps']) + linha['origin_lps'] - centro, axis=1) - raio
            gravada = (blocos[1].astype(float).ravel() - 128) / 32
            perto = np.abs(verdade) < 1.5
            self.assertLess(float(np.percentile(np.abs(gravada - verdade)[perto], 90)), .5, nome)
            self.assertGreater(np.ptp(blocos[0]), 150)
            self.assertTrue((blocos[2] < 128).any(), 'vaso por perto')

    def test_as_malhas_finas_estao_no_paciente_viradas_para_fora(self):
        _, saida = self.vistas()
        pontos, faces = saida['meshes'][MODEL, LESION]
        longe = np.min([np.abs(np.linalg.norm(pontos - c, axis=1) - r) for c, r, _ in self.cabeca.LESOES.values()], 0)
        self.assertLess(float(np.percentile(longe, 90)), .5)
        a, b, c = (pontos[faces[:, k]] for k in range(3))
        volume = float((a * np.cross(b, c)).sum() / 6000)
        medido = sum(r['volume_cm3'] for r in saida['summary']['lesions'])
        self.assertAlmostEqual(volume / medido, 1, delta=.06, msg='volume com sinal positivo e igual ao da tabela')
        from scipy.spatial import cKDTree
        eixos = np.concatenate([linha for linha, _ in self.cabeca.vasos])
        pontos, faces = saida['meshes'][MODEL, VESSELS]
        self.assertLess(float(np.percentile(cKDTree(eixos).query(pontos)[0], 95)), 2.2, 'os vasos estão onde foram desenhados')
        a, b, c = (pontos[faces[:, k]] for k in range(3))
        volume = float((a * np.cross(b, c)).sum() / 6000)
        entregue = self.bits(VESSELS).sum() * np.prod(self.imagem.GetSpacing()) / 1000
        self.assertAlmostEqual(volume / entregue, 1, delta=.08, msg='o 3D tem o volume da máscara entregue')
        lados = np.sort(np.concatenate([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]]), 1)
        self.assertEqual(set(np.unique(lados, axis=0, return_counts=True)[1].tolist()), {2}, 'a superfície é fechada na emenda')

        normais = np.cross(b - a, c - a)
        area = float(np.linalg.norm(normais, axis=1).sum() / 2)
        sozinho = max(self.area_do_recorte(saida['summary'], k) for k in range(3))
        self.assertLess(area, 2.2 * sozinho)

    def area_do_recorte(self, resumo, k):
        from skimage.measure import marching_cubes, mesh_surface_area
        linha = resumo['lesions'][k]
        campo = np.frombuffer((self.job / 'views' / linha['file']).read_bytes(), np.uint8).reshape(3, *linha['shape'])[2]
        v, f, _, _ = marching_cubes(np.pad(campo.astype(np.float32) - 128.01, 1, constant_values=32), 0., spacing=linha['spacing_mm'])
        return mesh_surface_area(v, f)

    def guardar(self):
        destino, saida = self.vistas()
        malha = destino / 'roi_001.stl'
        malha.write_bytes(b'\0' * 84)
        artefatos = saida['artifacts'] + [{'kind': 'mesh', 'path': 'views/roi_001.stl', 'logical_name': 'roi_001.stl'}]
        dados = Path(tempfile.mkdtemp(dir=self.raiz))
        guarda = ResultStore(dados)
        shutil.copytree(self.job, dados / 'jobs' / 'estudo-1', ignore=shutil.ignore_patterns('dicom_source', 'raidionics', 'exports'))
        trocar = json.loads(json.dumps({**self.manifesto.to_dict(), 'artifacts': artefatos}).replace(
            json.dumps(str(self.job))[1:-1], json.dumps(str(dados / 'jobs' / 'estudo-1'))[1:-1]))
        guarda.save_manifest(trocar)
        return dados, guarda

    def test_o_resultado_guardado_volta_inteiro_e_o_plugin_antigo_continua_lendo(self):
        dados, guarda = self.guardar()
        revisao = dados / 'studies/estudo-1/revisions/1'
        aceito_antes(json.loads((revisao / 'manifest.json').read_text(encoding='utf-8')))
        with self.assertRaises(AssertionError):
            aceito_antes(json.loads(json.dumps(self.manifesto.to_dict())))
        lido = ResultStore(dados).load_manifest('estudo-1')
        self.assertEqual([m.class_id for m in lido.results[0].masks], [LESION, VESSELS])
        publico = public_view(lido).to_dict()
        self.assertEqual(sum(a['kind'] == 'lesion' for a in publico['artifacts']), 4)
        self.assertNotIn('lesion_package', json.dumps(publico))
        self.assertEqual(publico['models'][0]['classes'], [LESION, VESSELS])
        for a in publico['artifacts']:
            self.assertTrue(guarda.resolve_artifact('estudo-1', a['artifact_id']).path.is_file())
        pacote = Path(lido.results[0].masks[0].provenance['lesion_package'])
        self.assertEqual(pacote.parent, revisao / 'artifacts')

    def test_a_repeticao_leva_o_pacote_e_recusa_o_que_mudou(self):
        dados, guarda = self.guardar()
        lido = guarda.load_manifest('estudo-1')
        mascara = lido.results[0].masks[0]
        registro = next(a for a in lido.artifacts if a['path'] == mascara.provenance['lesion_package'])
        novo = dados / 'jobs/estudo-1/attempts/2'
        copia = lesion_refine.rehome(mascara, registro['path'], registro['sha256'], novo / 'masks' / MODEL)
        manifesto = replace(lido, results=[replace(lido.results[0], masks=[copia])])
        self.assertEqual(set(lesion_refine.ready_contours(novo, manifesto)), {LESION, VESSELS})
        self.assertEqual(lesion_refine.ready_contours(novo, lido), {}, 'pacote de fora da pasta do estudo não é aberto')
        with self.assertRaises(ValueError):
            lesion_refine.rehome(mascara, registro['path'], '0' * 64, novo / 'masks' / MODEL)


class SemOCalculo(unittest.TestCase):
    """Suíte antiga, erro, recusa e cancelamento: a lesão sai com a máscara da rede e o motivo."""

    def setUp(self):
        self.raiz = Path(tempfile.mkdtemp(dir=TEMP_ROOT))
        self.rede = np.zeros((24, 30, 32), np.uint8)
        self.rede[10:14, 12:17, 13:18] = 1
        self.rede[3, 4, 5] = 1
        rng = np.random.default_rng(1)
        self.imagem = sitk.GetImageFromArray((1000 + 700 * self.rede + rng.normal(0, 20, self.rede.shape)).astype(np.float32))
        self.imagem.SetSpacing((1., 1., 1.))
        cheia = sitk.GetImageFromArray(np.ones(self.rede.shape, np.uint8))
        cheia.CopyInformation(self.imagem)
        tumor = sitk.GetImageFromArray(self.rede)
        tumor.CopyInformation(self.imagem)
        (self.raiz / 'raidionics/brain_predictions').mkdir(parents=True)
        for imagem, nome in ((self.imagem, 'entrada'), (tumor, 'tumor'), (cheia, 'raidionics/brain_predictions/labels_Brain')):
            sitk.WriteImage(imagem, str(self.raiz / (nome + '.nii.gz')))
        ref = SeriesDescriptor('serie', '1.2.3', 'p', 'e', 'MR', geometry(self.imagem))
        self.contexto = ModelRunContext(CATALOGO[MODEL], [], ref, {}, {}, self.raiz / 'job', self.raiz, 'cpu', host_app=HOST)
        self.preparado = PreparedInputs([str(self.raiz / 'entrada.nii.gz')], ['T1c'], geometry(self.imagem), ref, [], 'x', '', '')
        from neuro_rt.study_types import MaskArtifact
        self.mascaras = [MaskArtifact(MODEL, LESION, str(self.raiz / 'tumor.nii.gz'), geometry(self.imagem))]

    def rodar(self):
        with redirect_stdout(io.StringIO()) as registro:
            saida = lesion_refine.refine(self.mascaras, self.preparado, self.raiz / 'raidionics', self.contexto)
        self.registro = registro.getvalue()
        return saida

    def visiveis(self, avisos):
        manifesto = StudyManifest('p', 'e', '1', 1, replace(self.contexto.reference, series_uid='', source_format='nifti'), [MODEL],
                                  [ModelResult(MODEL, 'completed', self.mascaras, warnings=avisos)], 'completed', 'cpu', 'cpu')
        return public_view(manifesto).to_dict()['models'][0]['warnings']

    def test_suite_sem_o_modulo(self):
        vazia = self.raiz / 'suite/app'
        vazia.mkdir(parents=True)
        self.contexto.host_app = vazia
        mascaras, avisos = self.rodar()
        self.assertIs(mascaras, self.mascaras)
        self.assertEqual(self.visiveis(avisos), [{'code': 'fine_border_unavailable', 'model_id': MODEL, 'reason': 'host_outdated'}])
        self.assertIsNone(lesion_refine.host_signature(vazia))
        self.assertIsNotNone(lesion_refine.host_signature(HOST))

    def test_erro_do_calculo_nao_leva_dado_do_estudo_ao_registro(self):
        with patch.object(radai_lesao_rm, 'refinar_na_serie', side_effect=ValueError('C:/pasta/SOBRENOME^NOME')):
            mascaras, avisos = self.rodar()
        self.assertIs(mascaras, self.mascaras)
        self.assertEqual(self.visiveis(avisos)[0]['reason'], 'failed')
        self.assertIn('ValueError', self.registro)
        self.assertNotIn('SOBRENOME', self.registro + json.dumps([a.to_dict() for a in avisos]))
        self.assertTrue(lesion_refine.refinement_failed(ModelResult(MODEL, 'completed', self.mascaras, warnings=avisos)))

    def test_lesao_que_sumiria_devolve_a_da_rede(self):
        certo = radai_lesao_rm.refinar_na_serie

        def some(*a, **k):
            p = certo(*a, **k)
            p['estruturas']['Metastasis']['mascara'][3, 4, 5] = False
            um = np.ones((4, 4, 4), np.int8)
            p['recortes'][0] = dict(imagem=um.astype(np.uint8), lesao=-um, vaso=None, quantum_mm=.02, passo_mm=[1.] * 3, canto_mm=[0.] * 3)
            return p
        with patch.object(radai_lesao_rm, 'refinar_na_serie', some):
            mascaras, avisos = self.rodar()
        self.assertIs(mascaras, self.mascaras)
        self.assertEqual(avisos[0].details['reason'], 'failed')

    def test_cancelar_nao_vira_aviso(self):
        self.contexto.cancel_requested = lambda: True
        with self.assertRaises(RunCancelled):
            self.rodar()

    def test_corte_grosso_mantem_a_rede_e_mostra_a_lesao(self):
        for nome in ('entrada', 'tumor', 'raidionics/brain_predictions/labels_Brain'):
            imagem = sitk.ReadImage(str(self.raiz / (nome + '.nii.gz')))
            imagem.SetSpacing((1., 1., 3.))
            sitk.WriteImage(imagem, str(self.raiz / (nome + '.nii.gz')))
        mascaras, avisos = self.rodar()
        self.assertEqual([m.path for m in mascaras], [self.mascaras[0].path], 'a máscara da rede é a que vai')
        self.assertEqual([(a.code, a.details['reason']) for a in avisos],
                         [('fine_border_unavailable', 'thick_slices'), ('vessels_unavailable', 'corte_grosso')])
        self.assertEqual(len(self.visiveis(avisos)), 2)
        estudo = {'results': [{'masks': [mascaras[0].to_dict()]}]}
        self.assertEqual(lesion_refine.ready_contours(self.raiz, estudo), {})
        (self.raiz / 'views').mkdir()
        saida = lesion_refine.write_views(self.raiz, estudo, self.imagem, self.raiz / 'views')
        self.assertEqual(saida['meshes'], {})
        self.assertEqual([r['state'] for r in saida['summary']['lesions']], ['kept', 'kept'])
        self.assertEqual(saida['summary']['vessels'], 'corte_grosso')
        for linha in saida['summary']['lesions']:
            blocos = np.frombuffer((self.raiz / 'views' / linha['file']).read_bytes(), np.uint8).reshape(3, *linha['shape'])
            self.assertTrue((blocos[1] < 128).any(), 'a lesão aparece no recorte')
            self.assertTrue((blocos[2] == 255).all())
            meio = np.rint((np.linalg.solve(np.array(linha['axes_lps']).T, np.array(linha['center_lps']) - linha['origin_lps']))
                           / linha['spacing_mm']).astype(int)
            self.assertLess(blocos[(1, *meio)], 128, 'o centro cai dentro dela')

    def test_estudo_sem_pacote_fica_como_antes(self):
        saida = lesion_refine.write_views(self.raiz, {'results': [{'masks': [self.mascaras[0].to_dict()]}]}, self.imagem, self.raiz)
        self.assertEqual(saida, {'artifacts': [], 'meshes': {}, 'summary': None})

    def test_outro_modelo_nao_chama_o_calculo(self):
        self.mascaras = [replace(self.mascaras[0], model_id='MRI_GBM')]
        with patch.object(lesion_refine, '_refine', side_effect=AssertionError):
            self.assertEqual(self.rodar(), (self.mascaras, []))


class Plano(unittest.TestCase):
    """Os vasos acompanham a metástase; o protocolo pode tirá-los; o disco continua legível para o plugin antigo."""

    def plano(self, *classes):
        return {'anatomy': None, 'findings': [MODEL], 'rois': {MODEL: list(classes)}}

    def test_a_escolha_oferece_os_vasos_com_o_nome_do_tps(self):
        self.assertEqual([(s['class_id'], s['roi_name']) for s in plan_outputs('MR', CATALOGO)[MODEL]],
                         [(LESION, 'Metastasis_ai'), (VESSELS, 'BrainVessels_ai')])
        self.assertEqual(len(plan_outputs('MR', CATALOGO)['MRI_GBM']), 1)

    def test_sem_metastase_nao_ha_vaso(self):
        com = {'anatomy': None, 'findings': [MODEL, 'MRI_GBM'], 'rois': {MODEL: [VESSELS], 'MRI_GBM': [LESION]}}
        self.assertEqual(validate_delivery_plan(com, 'MR', CATALOGO)['rois'][MODEL], [])
        with self.assertRaises(ValueError):
            validate_delivery_plan(self.plano(VESSELS), 'MR', CATALOGO)

    def test_ida_e_volta_do_disco(self):
        self.assertEqual(stored_plan(self.plano(LESION, VESSELS)), self.plano(LESION))
        for classes in ((LESION,), (LESION, VESSELS)):
            self.assertEqual(restored_plan(stored_plan(self.plano(*classes))), self.plano(*classes))
        self.assertEqual(restored_plan(self.plano(LESION)), self.plano(LESION, VESSELS), 'plano gravado antes ganha os vasos')
        pedido = {'studies': [{'plan': self.plano(LESION)}, {'plan': None}]}
        self.assertEqual(restored_request(stored_request(pedido)), pedido)

    def test_protocolos_salvos(self):
        import radai_neuro_protocolos_io as entre_estacoes
        with tempfile.TemporaryDirectory(dir=TEMP_ROOT) as pasta:
            salvos = ProtocolPresets(CATALOGO, pasta)
            salvos.save({'name': 'Com vasos', 'modality': 'MR', 'plan': self.plano(LESION, VESSELS)})
            salvos.save({'name': 'So a lesao', 'modality': 'MR', 'plan': self.plano(LESION)})
            disco = json.loads(salvos.path.read_text(encoding='utf-8'))
            entre_estacoes.colecao(disco)
            disco['protocols'].append({'id': 'p' + '0' * 32, 'name': 'De antes', 'modality': 'MR', 'plan': self.plano(LESION)})
            salvos.path.write_text(json.dumps(disco), encoding='utf-8')
            self.assertEqual(disco['protocols'][0]['plan'], self.plano(LESION), 'o plugin antigo lê este')
            self.assertEqual({p['name']: p['plan']['rois'][MODEL] for p in salvos.list('MR')},
                             {'Com vasos': [LESION, VESSELS], 'So a lesao': [LESION], 'De antes': [LESION, VESSELS]})

            for linha in salvos.list('MR'):
                salvos.save(linha)
            self.assertEqual([p['plan']['rois'][MODEL] for p in salvos.list('MR')], [[LESION, VESSELS], [LESION], [LESION, VESSELS]])


if __name__ == '__main__':
    unittest.main()
