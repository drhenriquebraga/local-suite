import os
from pathlib import Path
import runpy
import sys
import tempfile
import subprocess
root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root / 'tools'), str(root.parent / 'AUTO_CONTORNO' / 'tools')]
import _componentes
_componentes.ligar_caminho()
with tempfile.TemporaryDirectory(prefix='radai_core_regression_') as profile:
    for key in ('LOCALAPPDATA', 'APPDATA', 'RADAI_TMP', 'RADAI_CALIB_DIR', 'RADAI_REGISTRO_DIR'):
        os.environ[key] = str(Path(profile) / key)
        Path(os.environ[key]).mkdir()
    os.environ.update(RADAI_URL_VERSOES='0', RADAI_NOTIFICACAO='0')
    import radai_archive
    radai_archive._livre_gb = lambda path: 100.0
    _popen = subprocess.Popen
    _bootstrap = ('import sys;sys.path[:0]=%r;import radai_archive;'
                  'radai_archive._livre_gb=lambda path:100.0;' % sys.path)
    class _filho(_popen):
        def __init__(self, args, *a, **kw):
            if isinstance(args, (list, tuple)) and args and os.path.normcase(str(args[0])) == os.path.normcase(sys.executable):
                args = list(args)
                if len(args) > 2 and args[1] == '-c':
                    args[2] = _bootstrap + args[2]
                elif len(args) > 1 and str(args[1]).endswith('.py'):
                    code = _bootstrap + 'import runpy;sys.argv=%r;runpy.run_path(%r,run_name="__main__")' % (args[1:], args[1])
                    args = [args[0], '-I', '-B', '-c', code]
            super().__init__(args, *a, **kw)
    subprocess.Popen = _filho
    name = sys.argv[1]
    if name not in ('test_batch', 'test_watcher', 'test_rotulos', 'test_full_oar', 'test_engine'):
        raise ValueError('Bateria fora da lista sintética.')
    if len(sys.argv) > 2:
        namespace = runpy.run_path(str(root / 'tools' / (name + '.py')))
        selected = namespace[sys.argv[2]]
        selected()
        checks = namespace.get('_RESULTADOS', [])
        failed = [(n, d) for n, ok, d in checks if not ok]
        print('%d/%d checagens; falhas=%r' % (len(checks) - len(failed), len(checks), failed))
        raise SystemExit(bool(failed))
    runpy.run_path(str(root / 'tools' / (name + '.py')), run_name='__main__')
