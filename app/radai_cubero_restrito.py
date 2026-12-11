# -*- coding: utf-8 -*-
"""Unpickler restrito para os planos do nnU-Net v1: so numpy, OrderedDict e tipos basicos."""
from contextlib import contextmanager
import hashlib
import pickle

PERMITIDOS = {
    ("collections", "OrderedDict"), ("numpy.core.multiarray", "_reconstruct"), ("numpy.core.multiarray", "scalar"),
    ("numpy", "ndarray"), ("numpy", "dtype"), ("_codecs", "encode"), ("builtins", "complex"),
    ("__builtin__", "complex"), ("builtins", "set"), ("__builtin__", "set"), ("numpy._core.multiarray", "_reconstruct"),
    ("numpy._core.multiarray", "scalar"),
}


class Restrito(pickle.Unpickler):
    def find_class(self, modulo, nome):
        if (modulo, nome) not in PERMITIDOS:
            raise pickle.UnpicklingError("global recusado: %s.%s" % (modulo, nome))
        if modulo == "__builtin__":
            modulo = "builtins"
        if modulo.startswith("numpy._core"):
            modulo = modulo.replace("numpy._core", "numpy.core")
        return super().find_class(modulo, nome)


PLANOS_SHA256 = "908f7e00d47cae1b3689030b0c17dc9c6daad8164a3ba29dea68e487ae3becef"
DOBRAS_SHA256 = (
    "a5d8b6424753c6a6a2881163899f9ba9a8404b77c3ff27c3d630c0bef7cfc036",
    "7cf2b89c7fe96be9dbe994b3dcb3ac010ad73dd876e0665a92f3b77e763c953f",
    "1ee156bfb766b5802d17adb2a19635f55f95f24da63237a105fedf7e369091a5",
    "4841bb72476acc7d30dee32d4ed8e8b35e7b5b0bf0d7be880ec4bb5a1b042896",
    "8eb8771f14c29ea23a02ac542a099ddbb3f2e04df99909571ee27292d2613db5",
)


@contextmanager
def abrir_conferido(caminho, sha256):
    with open(caminho, "rb") as arquivo:
        soma = hashlib.sha256()
        for bloco in iter(lambda: arquivo.read(4 << 20), b""):
            soma.update(bloco)
        if soma.hexdigest() != sha256:
            raise ValueError("O arquivo do Cubero diverge do depósito Zenodo 17303778.")
        arquivo.seek(0)
        yield arquivo


def carregar(caminho):
    with abrir_conferido(caminho, PLANOS_SHA256) as f:
        return Restrito(f, encoding="latin1").load()
