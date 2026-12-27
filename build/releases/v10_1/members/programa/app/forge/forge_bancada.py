"""A bancada da Forja: mapa de órgãos, operações com margem, estudo dos voxels e o código de cada desenho.

Só contas sobre matrizes, sem ler nem gravar arquivo: quem abre o caso, confere a versão e salva é forge_servidor.py.
As matrizes seguem a grade RAS do editor: x cresce para a direita do paciente, y para a frente e z para a cabeça.
"""
import numpy as np
from scipy import ndimage as ndi
from scipy.signal import fftconvolve

ESQUEMA = "TheForge.Codigo.v1"
MARGEM_MAX_MM = 100.0
OPERACOES = {"somar": "Somar", "retirar": "Retirar", "recortar": "Ficar só dentro de", "margem": "Margem na própria estrutura",
             "alisar": "Alisar", "maior_peca": "Só a maior peça"}
LADOS = ("esquerda", "direita", "frente", "tras", "cima", "baixo")
TECIDOS = (("Gás", -32768, -250), ("Gordura", -250, -30), ("Partes moles", -30, 130), ("Osso, contraste e metal", 130, 32767))
PASSO_HU, HU_MIN, HU_MAX = 20, -300, 500
VIZINHO_MAX_MM = 60.0




def faixas(mask, origem=(0, 0, 0)):
    """{z: [[y, x, n], ...]} em índices da TC inteira. origem é o canto do recorte dentro dela."""
    saida = {}
    ox, oy, oz = (int(v) for v in origem)
    for z in np.flatnonzero(mask.any(axis=(0, 1))):
        corte = np.zeros((mask.shape[1], mask.shape[0] + 2), np.int8)
        corte[:, 1:-1] = mask[:, :, z].T
        d = np.diff(corte, axis=1)
        ys, xs = np.nonzero(d == 1)
        fim = np.nonzero(d == -1)[1]
        saida[str(int(z) + oz)] = [[int(y) + oy, int(x) + ox, int(f - x)] for y, x, f in zip(ys, xs, fim)]
    return saida


def de_faixas(d, forma):
    """O inverso de faixas(), na grade da TC inteira."""
    m = np.zeros(forma, bool)
    for z, linhas in d.items():
        for y, x, n in linhas:
            m[x:x + n, y, int(z)] = True
    return m




def levar(arr, de, para):
    """O pedaço "para" da TC, tirado de uma matriz que só cobre o pedaço "de". O que ela não cobre vem zerado."""
    if tuple(de) == tuple(para):
        return arr
    saida = np.zeros([f.stop - f.start for f in para], arr.dtype)
    comum = [slice(max(d.start, p.start), min(d.stop, p.stop)) for d, p in zip(de, para)]
    if all(f.stop > f.start for f in comum):
        aqui = tuple(slice(f.start - p.start, f.stop - p.start) for f, p in zip(comum, para))
        saida[aqui] = arr[tuple(slice(f.start - d.start, f.stop - d.start) for f, d in zip(comum, de))]
    return saida


def caixa_de(mask, folga=(0, 0, 0)):
    """Fatias do menor recorte que contém a máscara, com folga em voxels. None quando está vazia."""
    fatias = []
    for d in range(3):
        ix = np.flatnonzero(mask.any(axis=tuple(i for i in range(3) if i != d)))
        if not ix.size:
            return None
        fatias.append(slice(max(int(ix[0]) - int(folga[d]), 0), min(int(ix[-1]) + int(folga[d]) + 1, mask.shape[d])))
    return tuple(fatias)


def seis_lados(valor):
    """Um valor em mm para cada lado. Um número só vale para todos."""
    m = {k: float(valor.get(k, 0) or 0) for k in LADOS} if isinstance(valor, dict) else dict.fromkeys(LADOS, float(valor or 0))
    if any(not np.isfinite(v) or abs(v) > MARGEM_MAX_MM for v in m.values()):
        raise ValueError(f"A margem vai de -{MARGEM_MAX_MM:.0f} a {MARGEM_MAX_MM:.0f} mm.")
    return m


def margens(valor):
    """As seis margens de uma operação; sinal negativo encolhe, e não se mistura com positivo no mesmo passo."""
    m = seis_lados(valor)
    if min(m.values()) < 0 < max(m.values()):
        raise ValueError("Use margens todas para fora ou todas para dentro. Faça duas operações para misturar.")
    return m


def expandir(mask, sp, valor):
    """A máscara com margem em mm, por lado. Encolher é expandir o que está fora com os lados trocados."""
    m = margens(valor)
    if not any(m.values()) or not mask.any():
        return mask.copy()
    if min(m.values()) < 0:
        trocado = {"esquerda": -m["direita"], "direita": -m["esquerda"], "frente": -m["tras"], "tras": -m["frente"],
                   "cima": -m["baixo"], "baixo": -m["cima"]}
        caixa = caixa_de(mask, (1, 1, 1))
        # GUARDA: a borda do volume conta como fora; sem a moldura, uma máscara que encosta nela não encolhe ali.
        dentro = np.pad(mask[caixa], 1)
        saida = np.zeros_like(mask)
        saida[caixa] = (dentro & ~expandir(~dentro, sp, trocado))[1:-1, 1:-1, 1:-1]
        return saida
    r = np.array([max(m["esquerda"], m["direita"]), max(m["frente"], m["tras"]), max(m["cima"], m["baixo"])])
    folga = np.ceil(r / np.asarray(sp)).astype(int) + 1
    caixa = caixa_de(mask, folga)
    parte = mask[caixa]
    saida = np.zeros_like(mask)
    # GUARDA: a margem conta da superfície, que fica meio voxel além do último centro de dentro; sem esse meio voxel,
    # corte grosso perde um corte inteiro de margem para cima e para baixo.
    if len(set(m.values())) == 1:
        saida[caixa] = ndi.distance_transform_edt(~parte, sampling=np.asarray(sp) / (r + np.asarray(sp) / 2)) <= 1 + 1e-6
        return saida
    k = folga
    eixos = []
    for d, (menos, mais) in enumerate((("esquerda", "direita"), ("tras", "frente"), ("baixo", "cima"))):
        mm = np.arange(-k[d], k[d] + 1) * sp[d]
        raio = np.where(mm < 0, m[menos], m[mais])
        raio = np.where(raio > 0, raio + sp[d] / 2, 0)
        # GUARDA: lado com margem zero só aceita o próprio voxel; dividir por zero aceitaria o lado inteiro.
        eixos.append(np.where(mm == 0, 0.0, np.divide(np.abs(mm), raio, out=np.full(mm.shape, 9.0), where=raio > 0)))
    nucleo = (eixos[0][:, None, None] ** 2 + eixos[1][None, :, None] ** 2 + eixos[2][None, None, :] ** 2) <= 1 + 1e-6
    saida[caixa] = fftconvolve(parte.astype(np.float32), nucleo.astype(np.float32), mode="same") > 0.5
    return saida


def maior_peca(mask):
    r, n = ndi.label(mask, np.ones((3, 3, 3)))
    if n < 2:
        return mask.copy()
    return r == 1 + int(np.argmax(np.bincount(r.ravel())[1:]))


def alisar(mask, sp, mm):
    """Alisa sem encolher: média gaussiana cortada no nível que devolve o volume de partida."""
    caixa = caixa_de(mask, np.ceil(3 * mm / np.asarray(sp)).astype(int))
    if caixa is None:
        return mask.copy()
    parte = np.pad(mask[caixa].astype(np.float32), 1)
    suave = ndi.gaussian_filter(parte, mm / np.asarray(sp))[1:-1, 1:-1, 1:-1]
    n = int(mask.sum())
    nivel = max(float(np.partition(suave.ravel(), suave.size - n)[suave.size - n]), 0.2)
    saida = np.zeros_like(mask)
    saida[caixa] = suave >= nivel
    return saida


def operar(mask, passo, camada, sp, z0=0, uniao=None, com_margem=None):
    """Um passo do código sobre a máscara. camada(nome) devolve a outra estrutura; z0 é o corte da TC em que o recorte começa.
    com_margem(nome, margem) devolve a outra já com a margem, contada além do recorte; sem ela, a margem conta só do que está nele.

    fora_de lista o que estava travado: a operação não acrescenta nada ali dentro, e o que já estava desenhado fica.
    uniao(nomes) devolve todas elas de uma vez; sem ela, vêm uma a uma.
    """
    op = passo.get("operacao")
    if op not in OPERACOES:
        raise ValueError("Operação desconhecida.")
    if op == "margem":
        novo = expandir(mask, sp, passo.get("margem_mm"))
    elif op == "alisar":
        mm = float(passo.get("margem_mm") or 0)
        if not 0.5 <= mm <= 15:
            raise ValueError("O alisamento vai de 0,5 a 15 mm.")
        novo = alisar(mask, sp, mm)
    elif op == "maior_peca":
        novo = maior_peca(mask)
    else:
        nome, margem = passo.get("estrutura"), passo.get("margem_mm")
        outra = com_margem(nome, margem) if com_margem else camada(nome)
        if outra is None:
            raise ValueError(f"{nome or 'A outra estrutura'}: sem contorno neste caso.")
        if not com_margem:
            outra = expandir(outra, sp, margem)
        novo = mask | outra if op == "somar" else mask & ~outra if op == "retirar" else mask & outra
    fora = passo.get("fora_de")
    if fora and (novo & ~mask).any():
        if uniao:
            barrado = uniao(fora)
        else:
            barrado = np.zeros(mask.shape, bool)
            for m in (camada(n) for n in fora):
                if m is not None:
                    barrado |= m
        novo = novo & (mask | ~barrado)
    cortes = passo.get("cortes")
    if cortes:
        a, b = sorted(int(v) - int(z0) for v in cortes)
        fica = np.ones(mask.shape[2], bool)
        fica[max(a, 0):max(b + 1, 0)] = False
        novo = np.where(fica[None, None, :], mask, novo)
    return novo




def _r(v, casas=1):
    return round(float(v), casas)


def tecido(hu):
    """O retrato de um grupo de voxels: medidas em HU, histograma e a parte de cada tecido."""
    if not hu.size:
        return None
    p5, p25, p50, p75, p95 = np.percentile(hu, (5, 25, 50, 75, 95))
    bordas = np.arange(HU_MIN, HU_MAX + PASSO_HU, PASSO_HU)
    hist = np.histogram(np.clip(hu, HU_MIN, HU_MAX - 1), bordas)[0]
    return dict(media=_r(hu.mean()), dp=_r(hu.std()), p5=_r(p5), p25=_r(p25), mediana=_r(p50), p75=_r(p75), p95=_r(p95),
                histograma=dict(inicio=HU_MIN, passo=PASSO_HU, contagem=[int(v) for v in hist]),
                tecidos={n: _r(100.0 * np.count_nonzero((hu >= a) & (hu < b)) / hu.size) for n, a, b in TECIDOS})


class Partes:
    """Conta em que estruturas da TC cai um grupo de voxels. Recebe uma estrutura por vez, para uma passada só servir a vários grupos."""

    def __init__(self, grupo, ml):
        self.onde, self.ml, self.linhas = np.flatnonzero(grupo), ml, []

    def juntar(self, nome, plana):
        n = int(np.count_nonzero(plana[self.onde])) if self.onde.size else 0
        if n and n >= 0.002 * self.onde.size:
            self.linhas.append(dict(estrutura=nome, ml=_r(n * self.ml, 2), pct=_r(100.0 * n / self.onde.size)))

    def lista(self):
        return sorted(self.linhas, key=lambda d: -d["ml"])


def encostada(pele, m, sp, raio):
    """Que parte dos voxels da pele do desenho tem a estrutura m a até raio mm. Só olha a vizinhança da pele, sem varrer o volume."""
    r = np.floor(raio / sp + 1e-9).astype(int)
    g = np.stack(np.meshgrid(*(np.arange(-k, k + 1) for k in r), indexing="ij"), -1).reshape(-1, 3)
    g = g[((g * sp) ** 2).sum(1) <= raio ** 2 + 1e-6]
    cheia = np.pad(m, [(k, k) for k in r])
    passo = np.array([cheia.shape[1] * cheia.shape[2], cheia.shape[2], 1])
    aqui, plana, toca = (pele + r) @ passo, cheia.ravel(), np.zeros(len(pele), bool)
    for d in g @ passo:
        toca |= plana[aqui + d]
    return 100.0 * np.count_nonzero(toca) / max(len(pele), 1)


def estudar(mask, partida, hu, sp, camadas, marcos=None, z0=0):
    """O que o desenho diz: tamanho, tecido, o que cobre, a que distância fica dos vizinhos e em que níveis começa e acaba.
    camadas() percorre (nome, máscara) dos órgãos do caso. marcos diz quais servem de nível e onde cada um vai na TC inteira:
    {nome: (primeiro corte, corte depois do último)}. z0 é o corte da TC em que o recorte começa."""
    sp = np.asarray(sp, float)
    ml = float(np.prod(sp)) / 1000
    n = int(np.count_nonzero(mask))
    saida = dict(volume_ml=_r(n * ml, 2), voxels=n)
    if not n:
        return saida
    com_partida = partida is not None and partida.any()

    caixa = caixa_de(mask | partida if com_partida else mask, np.ceil(VIZINHO_MAX_MM / sp).astype(int))
    dentro, hu = mask[caixa], hu[caixa]
    por_corte = np.count_nonzero(dentro, axis=(0, 1))
    zc = np.flatnonzero(por_corte)
    zs, area = zc + (caixa[2].start or 0), por_corte[zc] * sp[0] * sp[1] / 100
    saida.update(cortes=[int(zs[0]) + z0, int(zs[-1]) + z0], altura_mm=_r((zs[-1] - zs[0] + 1) * sp[2]),
                 cortes_vazios=int(zs[-1] - zs[0] + 1 - zs.size), pecas=int(ndi.label(dentro, np.ones((3, 3, 3)))[1]),
                 area_cm2=dict(mediana=_r(np.median(area)), maxima=_r(area.max())), tecido=tecido(hu[dentro]))
    tamanho = []
    for d in range(2):
        ix = np.flatnonzero(dentro.any(axis=tuple(i for i in range(3) if i != d)))
        tamanho.append(_r((ix[-1] - ix[0] + 1) * sp[d]))
    saida["tamanho_mm"] = dict(largura=tamanho[0], profundidade=tamanho[1], altura=saida["altura_mm"])

    grupos = dict(cobre=dentro)
    if com_partida:
        antes = partida[caixa]
        grupos.update(incluido=dentro & ~antes, retirado=antes & ~dentro)
    partes = {k: Partes(g, ml) for k, g in grupos.items()}
    fora_mm = ndi.distance_transform_edt(~dentro, sampling=sp)
    pele = np.argwhere(dentro & ~ndi.binary_erosion(dentro))
    raio = 1.8 * sp.max()
    vizinhos, niveis = [], []
    topo, base = (z0 + zs[-1] + 1) * sp[2], (z0 + zs[0]) * sp[2]
    for nome, (a, b) in (marcos or {}).items():
        a, b = a * sp[2], b * sp[2]
        niveis.append(dict(estrutura=nome, limite_superior=dict(do_topo_mm=_r(topo - b), da_base_mm=_r(topo - a)),
                           limite_inferior=dict(do_topo_mm=_r(base - b), da_base_mm=_r(base - a))))
    for nome, m in camadas():
        m = m[caixa]
        plana = m.ravel()
        for p in partes.values():
            p.juntar(nome, plana)
        viz = m & ~dentro
        minima = float(np.min(fora_mm, where=viz, initial=np.inf))
        if minima <= VIZINHO_MAX_MM:
            vizinhos.append(dict(estrutura=nome, distancia_mm=_r(minima), contato_pct=_r(encostada(pele, viz, sp, raio) if minima <= raio else 0)))
    saida["cobre"] = partes["cobre"].lista()
    saida["vizinhos"] = sorted(vizinhos, key=lambda d: (d["distancia_mm"], -d["contato_pct"]))
    saida["niveis"] = niveis

    if com_partida:
        mudou = {k: dict(ml=_r(partes[k].onde.size * ml, 2), tecido=tecido(hu[grupos[k]]), onde=partes[k].lista()) if partes[k].onde.size else dict(ml=0.0)
                 for k in ("incluido", "retirado")}
        comum = int(np.count_nonzero(dentro & antes))
        saida["mudancas"] = dict(mudou, dice=round(2 * comum / (n + int(np.count_nonzero(antes))), 4))
    return saida


def resumo_estatistico(valores):
    v = np.asarray([x for x in valores if x is not None], float)
    if not v.size:
        return None
    a, m, b = np.percentile(v, (25, 50, 75))
    return dict(mediana=_r(m), q1=_r(a), q3=_r(b), menor=_r(v.min()), maior=_r(v.max()), casos=int(v.size))


def agregar(estudos):
    """As medidas de vários casos juntas: a regra que o desenho do médico segue, com a variação entre pacientes."""
    estudos = [e for e in estudos if e and e.get("voxels")]
    if not estudos:
        return dict(casos=0)

    def coluna(chave, campo, alvo):
        juntos = {}
        for e in estudos:
            for d in e.get(chave) or []:
                juntos.setdefault(d["estrutura"], []).append(alvo(d) if campo is None else d[campo])
        return juntos

    hist = np.sum([e["tecido"]["histograma"]["contagem"] for e in estudos], axis=0)
    contato, distancia = coluna("vizinhos", "contato_pct", None), coluna("vizinhos", "distancia_mm", None)
    cobre = coluna("cobre", "pct", None)
    niveis = {}
    for e in estudos:
        for d in e.get("niveis") or []:
            for limite in ("limite_superior", "limite_inferior"):
                for medida, mm in d[limite].items():
                    niveis.setdefault((d["estrutura"], limite, medida), []).append(mm)
    linhas_nivel = [dict(estrutura=e, limite=l, medida=m, **resumo_estatistico(v)) for (e, l, m), v in niveis.items() if len(v) >= max(2, len(estudos) // 2)]

    linhas_nivel.sort(key=lambda d: (d["limite"], d["q3"] - d["q1"], abs(d["mediana"])))
    return dict(casos=len(estudos), volume_ml=resumo_estatistico([e["volume_ml"] for e in estudos]),
                altura_mm=resumo_estatistico([e["altura_mm"] for e in estudos]),
                largura_mm=resumo_estatistico([e["tamanho_mm"]["largura"] for e in estudos]),
                profundidade_mm=resumo_estatistico([e["tamanho_mm"]["profundidade"] for e in estudos]),
                hu_mediana=resumo_estatistico([e["tecido"]["mediana"] for e in estudos]),
                hu_p5=resumo_estatistico([e["tecido"]["p5"] for e in estudos]), hu_p95=resumo_estatistico([e["tecido"]["p95"] for e in estudos]),
                histograma=dict(inicio=HU_MIN, passo=PASSO_HU, contagem=[int(v) for v in hist]),
                tecidos={n: resumo_estatistico([e["tecido"]["tecidos"][n] for e in estudos]) for n, _a, _b in TECIDOS},
                cobre=sorted((dict(estrutura=k, em_casos=len(v), **resumo_estatistico(v)) for k, v in cobre.items()), key=lambda d: -d["mediana"])[:20],
                vizinhos=sorted((dict(estrutura=k, em_casos=len(v), distancia_mm=resumo_estatistico(v), contato_pct=resumo_estatistico(contato[k]))
                                 for k, v in distancia.items()), key=lambda d: d["distancia_mm"]["mediana"])[:20],
                niveis=linhas_nivel[:24],
                dice_com_a_partida=resumo_estatistico([(e.get("mudancas") or {}).get("dice") for e in estudos]))
