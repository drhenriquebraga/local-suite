"""Confere o lado das estruturas no RTSTRUCT pronto. Só avisa: não renomeia, não apaga e não muda contorno."""
import re

import numpy as np

PAR_MM = 3.0
SOZINHA_MM = 15.0
_PONTOS = (0x3006, 0x0050)
_LADO = re.compile(r"_(left|right)(?=_|$)|_([LR])$")
# GUARDA: nas câmaras o lado é nome, e não lado do corpo: o ventrículo direito passa da linha média em tórax normal.
_CAMARAS = ("heart_", "cardiac_heart_")


def _centro(rc):
    """Centro do volume em X (mm, cresce para a esquerda do paciente) e o tamanho, em qualquer plano de aquisição."""
    soma = area = 0.0
    for c in getattr(rc, "ContourSequence", None) or ():
        if int(getattr(c, "NumberOfContourPoints", 0) or 0) < 3:
            continue
        p = np.array(bytes(c.get_item(_PONTOS).value).rstrip(b" \0").split(b"\\"), float).reshape(-1, 3)
        n = np.cross(p[1:-1] - p[0], p[2:] - p[0])
        total = n.sum(0)
        modulo = float(np.linalg.norm(total))
        if modulo:
            soma += float((n @ (total / modulo)) @ (p[0, 0] + p[1:-1, 0] + p[2:, 0])) / 3
            area += modulo
    return (soma / area, area) if area else None


def conferir(ds, nomes):
    """Avisos do arquivo: tipo, nomes das ROIs e distância. nomes é a chave da estrutura → o nome da ROI."""
    # GUARDA: o par sai da chave, nunca do nome da ROI, que a clínica escolhe.
    chaves = {k: str(k).rsplit(":", 1)[-1] for k in nomes if not str(k).startswith(("uniao:", "vazia:"))}
    lados = {k: _LADO.search(c) for k, c in chaves.items()}
    coluna = [k for k, c in chaves.items() if c.startswith("vertebrae")]
    usar = {nomes[k] for k in chaves if lados[k] or k in coluna or chaves[k] in ("spinal_cord", "liver", "spleen")}
    numeros = {int(r.ROINumber): str(r.ROIName) for r in ds.StructureSetROISequence}
    por_nome = {}
    for rc in ds.ROIContourSequence:
        nome = numeros.get(int(rc.ReferencedROINumber))
        if nome in usar:
            por_nome[nome] = _centro(rc)
    centros = {k: por_nome[nomes[k]] for k in chaves if por_nome.get(nomes[k])}
    x = {k: c[0] for k, c in centros.items()}
    avisos = []

    def avisar(tipo, mm, *quais):
        avisos.append({"tipo": tipo, "nomes": [nomes[k] for k in quais], "mm": round(mm, 1)})

    for figado in (k for k in x if chaves[k] == "liver"):
        baco = figado[:-len("liver")] + "spleen"
        if baco in x and x[figado] - x[baco] > PAR_MM:
            avisar("figado", x[figado] - x[baco], figado, baco)
    referencia = [centros[k] for k in coluna if k in centros] or [centros[k] for k in x if chaves[k] == "spinal_cord"]
    meio = sum(c * a for c, a in referencia) / sum(a for _c, a in referencia) if referencia else None
    for k in sorted(k for k in x if lados[k]):
        achado, base = lados[k], len(k) - len(chaves[k])
        lado = achado.group(1) or achado.group(2)
        esquerda = lado in ("left", "L")
        outro = {"left": "right", "right": "left", "L": "R", "R": "L"}[lado]
        par = k[:base + achado.end() - len(lado)] + outro + k[base + achado.end():]
        if par in x:
            if esquerda and x[par] - x[k] > PAR_MM:
                avisar("par", x[par] - x[k], k, par)
        elif meio is not None and not chaves[k].startswith(_CAMARAS):
            errado = meio - x[k] if esquerda else x[k] - meio
            if errado > SOZINHA_MM:
                avisar("sozinha", errado, k)
    return avisos


def linha(avisos):
    return "Conferir o lado: " + "; ".join("%s (%.0f mm)" % (" e ".join(a["nomes"]), a["mm"]) for a in avisos)
