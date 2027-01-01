# -*- coding: utf-8 -*-
"""As imagens do cine: cada fase no lugar do paciente, nos três planos, sem inventar corte e com teto de memória."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

RAIZ = Path(os.getcwd())
sys.path[:0] = [str(RAIZ / 'app'), str(RAIZ / 'tools')]
import _componentes
_componentes.ligar_caminho()
import numpy as np
from pydicom.uid import generate_uid

import radai_lung as L
import radai_lung_4d as F
import radai_lung_cine as C
import serie_4d_sintetica as G


class Cine(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        casa = tempfile.TemporaryDirectory(prefix='radai_cine_', ignore_cleanup_errors=True)
        cls.addClassCleanup(casa.cleanup)
        estudo, frame = generate_uid(), generate_uid()

        linhas = []
        for i, (fase, z0, n) in enumerate(((0, 60, 64), (30, 63, 62), (60, 60, 63))):
            pasta = os.path.join(casa.name, str(fase))
            zs = [z0 + k * 3.0 for k in range(n) if fase != 60 or z0 + k * 3.0 not in (201.0, 204.0)]
            linhas.append({'pasta': pasta, 'uid': G.escrever(pasta, G.descricao_da_fase(fase), estudo, frame, fase, i + 2, lado=128, posicoes=zs)})
        series = L.resolver_series(linhas, {})
        for i, s in enumerate(series):
            s['_lung_id'] = 's%d' % i
        cls.series, _ = F.organizar(series)
        cls.cine = C.Cine(cls.series)
        cls.addClassCleanup(cls.cine.fechar)

    def ver(self, id_, plano, mm):
        """A imagem em HU, como a tela a recupera dos códigos com a tabela de descrever()."""
        a, onde = self.cine.imagem(id_, plano, mm)
        self.assertEqual(np.uint8, a.dtype)
        return np.array(self.cine.descrever()['niveis'])[a], onde

    def centro_mm(self, id_, plano, centro):
        """Meio da esfera medido na imagem, em mm do paciente, com a escala de descrever()."""
        d = self.cine.descrever()
        de, ate = np.array(d['de_mm']), np.array(d['ate_mm'])
        a, _ = self.ver(id_, plano, centro[C.PLANOS[plano]])
        h, v = {'axial': (0, 1), 'coronal': (0, 2), 'sagital': (1, 2)}[plano]
        mm_h = de[h] + np.arange(a.shape[1]) * (ate[h] - de[h]) / (a.shape[1] - 1)
        mm_v = de[v] + np.arange(a.shape[0]) * (ate[v] - de[v]) / (a.shape[0] - 1)
        if v == 2:
            mm_v = mm_v[::-1]
        perto = (np.abs(mm_h - centro[h])[None] < 26) & (np.abs(mm_v - centro[v])[:, None] < 30)
        linhas, colunas = np.nonzero((a > -400) & perto)
        return mm_h[colunas].mean(), mm_v[linhas].mean()

    def test_a_esfera_aparece_no_mesmo_lugar_do_paciente_nos_tres_planos(self):
        for i, fase in enumerate((0, 30, 60)):
            centro = G.centro_da_esfera(fase)
            for plano, (h, v) in {'axial': (0, 1), 'coronal': (0, 2), 'sagital': (1, 2)}.items():
                with self.subTest(fase=fase, plano=plano):
                    a, b = self.centro_mm('s%d' % i, plano, centro)
                    self.assertLess(abs(a - centro[h]), 2.5)
                    self.assertLess(abs(b - centro[v]), 2.5)

    def test_todas_as_fases_tem_o_mesmo_quadro(self):
        for plano, mm in (('axial', 150), ('coronal', 0), ('sagital', -80)):
            self.assertEqual(1, len({self.ver('s%d' % i, plano, mm)[0].shape for i in range(3)}))

    def test_corte_que_falta_fica_vazio_a_vista(self):
        _, onde = self.ver('s2', 'axial', 202.5)
        self.assertIsNone(onde)
        _, onde = self.ver('s0', 'axial', 202.0)
        self.assertEqual(201.0, onde)
        a, _ = self.ver('s2', 'coronal', -10)
        d = self.cine.descrever()
        linha = int(round((d['ate_mm'][2] - 202.5) / d['passo_mm'][2]))
        self.assertEqual(-2048, a[linha].max())
        self.assertGreater(a[linha - 4].max(), -1000)

    def test_memoria_tem_teto_e_solta_ao_fechar(self):
        cine = C.Cine(self.series)
        teto, C.MEMORIA = C.MEMORIA, 1
        try:
            for i in range(3):
                cine.imagem('s%d' % i, 'coronal', 0)
            self.assertEqual(1, len(cine._volumes))
        finally:
            C.MEMORIA = teto
        cine.fechar()
        self.assertEqual(0, cine.memoria())
        self.assertIsNone(cine._relogio)

    def test_os_8_bits_guardam_o_pulmao_com_folga_de_cinza(self):
        hu = np.arange(-1024, 300)
        erro = np.abs(C.NIVEIS[C.Cine._codificar(hu)] - hu)
        self.assertLessEqual(erro.max(), 8)

    def test_serie_que_nao_esta_aberta_diz_o_que_fazer(self):
        with self.assertRaisesRegex(L.Explicado, 'Abra a pasta de novo'):
            self.cine.imagem('outra', 'axial', 0)


if __name__ == '__main__':
    unittest.main(verbosity=2)
