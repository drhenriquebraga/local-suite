from pathlib import Path
import os
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
HOST = Path(os.environ.get('LOCAL_SUITE_TEST_SOURCE', ROOT.parent / 'AUTO_CONTORNO'))
sys.path[:0] = [str(ROOT / 'app'), str(HOST / 'app')]
from fastapi import FastAPI
import radai_lung_screen as L


class LungNavigation(unittest.TestCase):
    def test_four_d_uses_common_header_without_duplicate_backlink(self):
        app = FastAPI()
        L.montar(app, {})
        page = next(route.endpoint for route in app.routes if route.path == '/lung/4d')()
        self.assertNotIn('<a href="/lung">← LUNG RT</a>', page)
        self.assertIn('4D CT &amp; ITV', page)
        self.assertIn('class="ui-ic"', page)

    def test_the_old_nodule_address_opens_run_now(self):
        from starlette.testclient import TestClient
        app = FastAPI()
        L.montar(app, {})
        answer = TestClient(app).get('/lung/nodulos', follow_redirects=False)
        self.assertEqual((answer.status_code, answer.headers['location']), (303, '/lote?achados=lung_nodules'))
        self.assertEqual(L.L.TASK, 'lung_nodules')

    def test_the_old_module_address_opens_contourlab(self):
        from unittest.mock import patch
        from starlette.testclient import TestClient
        import radai_install_profile
        import radai_menu
        import radai_porta
        import radai_router
        app = FastAPI()
        radai_router.montar(app)
        with TestClient(app, base_url='http://127.0.0.1') as client:
            answer = client.get('/lung', follow_redirects=False)
            self.assertEqual((answer.status_code, answer.headers['location']), (307, '/autocontorno'))
            self.assertNotIn('lung', radai_porta.ordem())
            with patch.object(radai_install_profile, 'perfil', return_value='lung-rt'):
                self.assertEqual(client.get('/lung').status_code, 200)
                self.assertIn('lung', radai_porta.ordem())
                self.assertNotIn('estudo', radai_menu.modulos())

    def test_nodule_app_left_menu_page_trail_and_help(self):
        import json
        import radai_breadcrumb
        import radai_menu
        import radai_modules
        self.assertNotIn('/lung/nodulos', radai_modules.pagina('lung') + radai_menu.html('lung'))
        self.assertIn('/contourlab/4d', radai_modules.pagina('lung'))
        self.assertNotIn('lung_nodulos', radai_breadcrumb.ARVORE)
        self.assertNotIn('/lung/nodulos', json.loads((ROOT / 'app/data/guias-telas.json').read_text(encoding='utf-8')))


if __name__ == '__main__':
    unittest.main(verbosity=2)
