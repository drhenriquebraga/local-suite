"""Instala somente a dobra escolhida a partir do depósito versionado do autor."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from zipfile import ZipFile


TRAINER = "nnUNetTrainer__nnUNetPlans__3d_fullres"
TETO_S = 7200
ORIGEM = "models/nnUNet/3d_fullres/Task355_CTseg/nnUNetTrainerV2__nnUNetPlansv2.1/"


def converter(arquivo, destino):
    destino = Path(destino)
    python = Path(os.environ.get("RADAI_PY_CONVERSAO") or sys.executable)
    with tempfile.TemporaryDirectory(dir=destino, prefix="conversao-") as tmp:
        scratch = Path(tmp)
        v1 = scratch / "origem"
        v2 = scratch / "Dataset355_CuberoCT" / TRAINER
        with ZipFile(arquivo) as z:
            for nome in ("plans.pkl", "fold_0/model_final_checkpoint.model"):
                alvo = v1 / nome
                alvo.parent.mkdir(parents=True, exist_ok=True)
                with z.open(ORIGEM + nome) as src, alvo.open("wb") as dst:
                    shutil.copyfileobj(src, dst, 1 << 20)
        subprocess.run([str(python), "-I", str(Path(__file__).with_name("radai_cubero_converter.py")),
                        str(v1), str(v2), "0"], check=True, timeout=TETO_S)
        for novo in v2.rglob("*"):
            if novo.is_file():
                alvo = destino / novo.relative_to(scratch)
                alvo.parent.mkdir(parents=True, exist_ok=True)
                os.replace(novo, alvo)
