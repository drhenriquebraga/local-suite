import json
import os
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
HOST = ROOT.parent / 'AUTO_CONTORNO'
sys.path[:0] = [str(HOST / 'tools')]
import _componentes
_componentes.ligar_caminho()
PROFILE = Path(tempfile.mkdtemp(prefix='radai_lung_fixture_v814_'))
for name in ('LOCALAPPDATA', 'APPDATA', 'RADAI_TMP', 'RADAI_CALIB_DIR', 'RADAI_REGISTRO_DIR'):
    os.environ[name] = str(PROFILE / name)
    Path(os.environ[name]).mkdir()
os.environ.update(RADAI_URL_VERSOES='0', RADAI_NOTIFICACAO='0')

from datetime import datetime
import make_test_series
import pydicom
from fastapi import FastAPI
from fastapi.responses import RedirectResponse
import radai_batch
import radai_lung_screen
import radai_languages
import radai_varrer
import radai_ui
app = FastAPI()
cfg = {'min_cortes': 5, 'device': 'cpu', 'maquina': 'SYNTHETIC', 'marcadores': {
    'claim': lambda *a: True, 'renovar': lambda *a: True,
    'unclaim': lambda *a: None, 'lock_e_meu': lambda *a: (True, 'SYNTHETIC'),
    'has_marker': lambda *a: False, 'read_marker': lambda *a: {}}}
radai_batch.montar(app, cfg)
radai_lung_screen.montar(app, cfg)
radai_varrer.montar(app)
radai_languages.montar(app)
radai_languages.montar_idioma_da_estacao(app)
radai_ui.montar_icone(app)
DATA = PROFILE / 'SYNTHETIC_4D'
study, frame = pydicom.uid.generate_uid(), pydicom.uid.generate_uid()
for phase, name in ((0, 'Respiratory 0%'), (50, 'Respiratory 50%'), (90, 'AVG')):
    folder = DATA / str(phase)
    make_test_series.escreve_serie(str(folder), 'SYNTHETIC-4D', datetime.now(), 12)
    for file in folder.glob('*.dcm'):
        ds = pydicom.dcmread(file)
        ds.StudyInstanceUID, ds.FrameOfReferenceUID = study, frame
        ds.SeriesDescription = name
        ds.SeriesNumber = phase + 1
        ds.save_as(file, enforce_file_format=True)

@app.get('/')
def home():
    return RedirectResponse('/lung/4d')

@app.get('/fixture')
def fixture():
    return {'profile': str(PROFILE), 'data': str(DATA), 'synthetic': True}

@app.get('/api/status')
def status():
    return {'active': False, 'paused': True, 'overnight': False}

if __name__ == '__main__':
    print(json.dumps({'profile': str(PROFILE), 'data': str(DATA), 'port': 8914}), flush=True)
    import uvicorn
    uvicorn.run(app, host='127.0.0.1', port=8914)
