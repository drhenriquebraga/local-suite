import re
import numpy as np

from radai_triage import MEDIA_DITA, MEDIA_ESCRITA, PROJECAO


def _texto(ds):
    return ' '.join(str(ds.get(k, '') or '') for k in ('SeriesDescription', 'ProtocolName', 'ImageType'))


def papel(ds):
    """O que a série é no estudo 4D: fase, media, projecao (MIP e MinIP) ou completa."""
    texto = str(ds.get('SeriesDescription', '') or '') + ' ' + str(ds.get('ImageType', '') or '')
    if PROJECAO.search(texto):
        return 'projecao'
    if MEDIA_DITA.search(texto) or MEDIA_ESCRITA.search(texto):
        return 'media'
    return 'fase' if fase_respiratoria(ds) is not None else 'completa'


_NUMERO = r'(\d{1,3}(?:[.,]\d+)?)'
# GUARDA: porcentagem que o próprio texto diz ser da respiração, como Ph 95%, T=50%, Gated 30.0% e 0% EX.
_FASE_ESCRITA = re.compile(
    r'(?:\b(?:PH|PHASE|FASE|T|GATED|GATING|RESP\w*)\s*[=:]?\s*' + _NUMERO + r'\s*%'
    r'|' + _NUMERO + r'\s*%\s*-?\s*(?:EX|IN|EXP|INSP|EXH\w*|INH\w*|EXPIR\w*|INSPIR\w*)\b)', re.I)
_PORCENTAGEM = re.compile(_NUMERO + r'\s*%')
_CONTRASTE = re.compile(r'\b(?:CONTRAST\w*|IODO|IODINE|VENOUS|ARTERIAL)\b', re.I)
_CICLO = re.compile(r'\b4D(?:CT)?\b|RESPIR|\bRESP\b|\bGAT(?:ED|ING)\b', re.I)
RESPIRA = re.compile(r'4D|RESPIR|\bRESP\b', re.I)

_FASE_SEM_SINAL = re.compile(r'\b(?:T|PH|PHASE|FASE)\s*[=:]?\s*(\d{1,3})(?![\d.,]*\d|\s*%)', re.I)

_ITERATIVA = re.compile(r'\b(?:ASIR|IDOSE|SAFIRE|ADMIRE|AIDR)\w*(?:\s*-\s*V)?\s*[-=:]?\s*' + _NUMERO + r'\s*%', re.I)
_SENTIDO = re.compile(r'%\s*-?\s*(IN|EX)(?:SP|P|H\w*|PIR\w*|SPIR\w*)?\b', re.I)
# GUARDA: porcentagem que não é da respiração: reconstrução iterativa e ciclo cardíaco.
_OUTRA_PORCENTAGEM = re.compile(
    r'\b(?:ASIR\w*|IDOSE\w*|SAFIRE\w*|ADMIRE\w*|AIDR\w*|CLEAR|BLEND\w*'
    r'|KERNEL|CARDIA\w*|CORON\w*|DIAST\w*|S[IY]ST\w*|R-?R)\b', re.I)
# GUARDA: sem 4D nem respiração no texto, estas palavras dizem que Ph, Gated e Phase são do coração ou do contraste.
_OUTRO_CICLO = re.compile(r'\b(?:CTA|ANGIO\w*|CALCIUM|HEART|PORTAL|VENOS[AO]|ARTERIA\w*|TARDIA|DELAYED)\b', re.I)


def fase_do_cabecalho(ds):
    for key in ('NominalPercentageOfRespiratoryPhase', 'RespiratoryTriggerDelayThreshold'):
        bruto = ds.get(key) if hasattr(ds, 'get') else getattr(ds, key, None)
        if bruto is not None:
            try:
                value = float(bruto)
                if 0 <= value <= 100:
                    return value
            except (TypeError, ValueError):
                pass
    return None


def ler_fase(ds):
    """(porcentagem, certeza). Sem certeza, o número está escrito sem dizer que é da respiração."""
    texto = _ITERATIVA.sub(' ', _texto(ds).replace('_', ' '))
    if MEDIA_DITA.search(texto) or MEDIA_ESCRITA.search(texto) or PROJECAO.search(texto):
        return None, False
    contraste = _CONTRASTE.search(texto) or str(ds.get('ContrastBolusAgent', '') or '').strip()
    respira = RESPIRA.search(texto)
    outro = not respira and bool(contraste or _OUTRA_PORCENTAGEM.search(texto) or _OUTRO_CICLO.search(texto))
    m = None if outro else _FASE_ESCRITA.search(texto) or (respira and _FASE_SEM_SINAL.search(texto))
    valor = float(next(g for g in m.groups() if g).replace(',', '.')) if m else None
    if valor is None or valor > 100:
        valor = fase_do_cabecalho(ds)
    if valor is not None:
        return valor, True
    if outro:
        return None, False
    ciclo = bool(_CICLO.search(texto))
    # GUARDA: a TC 4D pode ter contraste. Sem ciclo no texto, a porcentagem da série contrastada não é da respiração.
    if _OUTRA_PORCENTAGEM.search(texto) or (contraste and not ciclo):
        return None, False
    m = _PORCENTAGEM.search(texto)
    if m and float(m[1].replace(',', '.')) <= 100:
        return float(m[1].replace(',', '.')), ciclo
    if re.search(r'respir|\b4d\b|\bphase\b|\bfase\b', texto, re.I):
        value = ds.get('TemporalPositionIdentifier')
        if value is not None:
            return float(value), ciclo
    return None, False


def fase_respiratoria(ds):
    return ler_fase(ds)[0]


def sentido_da_fase(ds):
    """'in' ou 'ex' quando o aparelho separa a inspiração da expiração: 50% In e 50% Ex são momentos diferentes."""
    m = _SENTIDO.search(str(ds.get('SeriesDescription', '') or '').replace('_', ' '))
    return m[1].lower() if m else None


def momento(s):
    """O que distingue uma fase da outra, já na ordem da respiração: inspiração de 0 a 100% e expiração de volta."""
    fase = s.get('fase_respiratoria') or 0
    return (200 - fase, 1) if s.get('sentido') == 'ex' else (fase, 0)


def rotulo_da_fase(s):
    if s.get('rotulo'):
        return s['rotulo']
    return '%g%%' % s['fase_respiratoria'] + {'in': ' In', 'ex': ' Ex'}.get(s.get('sentido'), '')


def _familia(s):
    return s.get('referencial'), re.sub(r'[\d.,%/]+(ms)?', '', str(s.get('desc') or '')).strip().upper()


def _cobertura(series):
    """Quantos mm cada fase cobre a menos que a maioria, em cima e embaixo: {rótulo: mm}."""
    pontas = {rotulo_da_fase(s): (s['arquivos'][0][1], s['arquivos'][-1][1]) for s in series if s.get('plano')}
    if len(pontas) < 3:
        return {}
    de, ate = np.median(list(pontas.values()), axis=0)
    return {k: v for k, (a, b) in pontas.items() if (v := max(0, a - de) + max(0, ate - b)) > 6}


def organizar(series, teto=20):
    """Põe em ordem as séries de um estudo: fases na ordem da respiração, média, completa, projeções.

    De cada fase fica uma reconstrução: `no_cine` diz que ela toca, `marcada` que também entra na busca e na soma.
    Devolve (séries, avisos). Nota e aviso são [frase, valores].
    """
    series = [dict(s, marcada=False, no_cine=False, nota=None) for s in series]
    fases = [s for s in series if s.get('fase_respiratoria') is not None]
    incertas = {}
    for s in fases:
        if not s.get('fase_certa', True):
            incertas.setdefault(_familia(s)[1], set()).add(s['fase_respiratoria'])
    # GUARDA: porcentagem que não diz de que é só vale como fase quando várias séries irmãs trazem outras.
    for s in fases:
        if len(incertas.get(_familia(s)[1], '...')) < 3:
            s.update(fase_respiratoria=None, papel='completa')
    fases = [s for s in fases if s['fase_respiratoria'] is not None]
    valores = sorted({s['fase_respiratoria'] for s in fases})
    if len(valores) > 1 and valores[-1] <= 20 and min(np.diff(valores)) == 1 and all(v == int(v) for v in valores):

        for s in fases:
            s['rotulo'] = '%g/%g' % (s['fase_respiratoria'], valores[-1])
    familias = {}
    for s in fases:
        familias.setdefault(_familia(s), []).append(s)

    ordem = sorted(familias.values(), key=lambda f: (len({momento(s) for s in f}), sum(s['cortes'] for s in f)), reverse=True)
    frame, escolhidas, repetidas = ordem[0][0].get('referencial') if ordem else None, {}, set()
    visiveis = [s for s in fases if s.get('arquivos')]

    soltas = (len({momento(s) for s in visiveis}) > 1 and
              len({momento(s) for s in visiveis if s.get('referencial') == frame}) < 2)
    for familia in ordem:
        for s in sorted(familia, key=lambda s: (s.get('problema') is None, s['cortes'], s.get('numero') or 0), reverse=True):
            if not s.get('arquivos') or not soltas and s.get('referencial') != frame:
                continue
            if momento(s) in escolhidas:
                s['nota'] = ['Fase repetida: a suíte usa a outra reconstrução.', []]
                repetidas.add(momento(s))
            else:
                escolhidas[momento(s)] = s
    na_ordem = [escolhidas[k] for k in sorted(escolhidas)]
    boas = [s for s in na_ordem if not s.get('problema')]
    for s in na_ordem:
        s['no_cine'] = True
    for s in boas[:teto]:
        s['marcada'] = not soltas
    if frame and not soltas:
        for s in series:
            if s.get('referencial') and s['referencial'] != frame:
                s['nota'] = ['Outra referência espacial: não serve de referência para gravar o ITV deste 4D.', []]
    junta = lambda itens: ', '.join(itens)
    avisos = []
    if soltas:
        avisos.append(['Cada fase deste 4D tem uma referência espacial própria. O cine toca, mas a suíte não soma os contornos: '
                       'eles podem não cair no mesmo lugar. Exporte as fases do tomógrafo com a mesma referência.', []])
    valores = [s['fase_respiratoria'] for s in na_ordem]
    if len(valores) >= 4 and not any(s.get('sentido') or s.get('rotulo') for s in na_ordem):
        passos = [b - a for a, b in zip(valores, valores[1:])]
        passo = max(sorted(set(passos)), key=passos.count)
        faltam = [f for f in np.arange(valores[0] % passo, 100, passo) if min(abs(f - v) for v in valores) > passo / 4]
        if faltam:
            avisos.append(['Faltam fases neste 4D: %s. O cine pula essas posições. Confira se todas foram exportadas.',
                           [junta('%g%%' % f for f in faltam)]])
    if len(boas) > teto:
        avisos.append(['O 4D tem %s fases, e a suíte usa até %s. Confira quais ficaram marcadas.', [str(len(boas)), str(teto)]])
    com_vao = [rotulo_da_fase(s) for s in na_ordem if s.get('problema')]
    if com_vao:
        avisos.append(['Estas fases tocam no cine, mas ficam fora da busca e do ITV: %s. Veja o motivo em Séries do exame.', [junta(com_vao)]])
    sem_imagem = sorted({momento(s): rotulo_da_fase(s) for s in fases if not s.get('arquivos') and momento(s) not in escolhidas}.items())
    if sem_imagem:
        avisos.append(['Estas fases não abriram: %s. Veja o motivo em Séries do exame.', [junta(r for _, r in sem_imagem)]])
    fora = sorted({momento(s): rotulo_da_fase(s) for s in fases if s.get('arquivos') and momento(s) not in escolhidas}.items())
    if fora:
        avisos.append(['Estas fases têm outra referência espacial e ficaram de fora: %s.', [junta(r for _, r in fora)]])
    if repetidas:
        avisos.append(['Há mais de uma reconstrução destas fases: %s. A suíte usa a que tem mais cortes. Para trocar, abra Séries do exame.',
                       [junta(rotulo_da_fase(escolhidas[k]) for k in sorted(repetidas))]])
    curtas = [rotulo_da_fase(s) for s in boas if not s.get('regular')]
    if curtas:
        avisos.append(['Faltam cortes nestas fases: %s. No cine, o vão fica preto. Para contornar, a suíte preenche vãos de até 10 mm '
                       'com os cortes vizinhos: confira ali.', [junta(curtas)]])
    menores = _cobertura(na_ordem)
    if menores:
        avisos.append(['Estas fases cobrem menos o corpo que as outras: %s. Confira se o nódulo aparece inteiro nelas.',
                       [junta('%s (%.0f mm)' % x for x in menores.items())]])
    if boas and not soltas and not any(s.get('regular') and s.get('referencial') == frame for s in series):
        avisos.append(['Nenhuma série deste 4D tem todos os cortes. Dá para ver o cine, mas não gravar o contorno. '
                       'Exporte a média ou uma fase completa do tomógrafo.', []])
    lugar = {'fase': 0, 'media': 1, 'completa': 2, 'projecao': 3}
    series.sort(key=lambda s: (lugar.get(s.get('papel'), 4), momento(s), not s['no_cine'], -s['cortes'], s.get('numero') or 0))
    return series, avisos


def componentes(mask, ref, teto=None):
    from engine import MascaraCompacta, _compacta_terminal
    from radai_geom import rotular
    from scipy import ndimage
    m = _compacta_terminal(mask)
    if m is None or m.caixa is None:
        return
    labels, count = rotular(m._sub)
    if teto is not None and count > teto:
        raise ValueError('As lesões excedem o limite de componentes para o consenso 4D.')
    for component, caixa in enumerate(ndimage.find_objects(labels, max_label=count), 1):
        if caixa is None:
            continue
        sub = labels[caixa] == component
        n = int(np.count_nonzero(sub))
        global_ = tuple(slice(s.start + o.start, s.stop + o.start)
                        for s, o in zip(caixa, m.caixa))
        centro = []
        for eixo in range(3):
            pesos = sub.sum(axis=tuple(j for j in range(3) if j != eixo), dtype=np.int64)
            soma_global = global_[eixo].start * n + int(np.dot(pesos, np.arange(len(pesos))))
            centro.append(soma_global / n)
        center = np.asarray(ref.TransformContinuousIndexToPhysicalPoint(tuple(centro[::-1])))
        yield component, center, n, MascaraCompacta(m.shape, global_, sub)


PASSO_LONGO_MM = 20.0


def _custo(a, b):
    """Distância entre os centros, em mm, com um acréscimo quando o tamanho muda muito. a e b: (centro, volume)."""
    longe = float(np.linalg.norm(np.subtract(a[0], b[0])))
    return longe, longe + min(10.0, 5.0 * abs(np.log2(max(a[1], 1e-3) / max(b[1], 1e-3))))


def _ligar(alvos, livres, limite):
    """Pares (alvo, livre) de menor custo total. GUARDA: par além do limite custa mais que todos os outros juntos; sem isso,
    uma marca distante empurra o nome de um nódulo para o vizinho."""
    from scipy.optimize import linear_sum_assignment
    if not alvos or not livres:
        return []
    custos = [[_custo(a, b) if a is not None else None for b in livres] for a in alvos]
    tabela = np.array([[c[1] if c and c[0] <= limite else 1e4 for c in linha] for linha in custos])
    return [(i, j) for i, j in zip(*linear_sum_assignment(tabela)) if tabela[i, j] < 1e4]


def _entre_vizinhas(rota, fase, nphases):
    """Onde o nódulo deve estar nesta fase, pelas duas fases mais próximas no ciclo em que ele aparece. rota: {fase: (centro, volume)}."""
    outras = [f for f in rota if f != fase]
    if not outras:
        return None
    antes = min(outras, key=lambda f: (fase - f) % nphases)
    depois = min(outras, key=lambda f: (f - fase) % nphases)
    a, b = (fase - antes) % nphases, (depois - fase) % nphases
    peso = b / (a + b)
    return tuple(np.asarray(rota[antes][k]) * peso + np.asarray(rota[depois][k]) * (1 - peso) for k in (0, 1))


def identificar(pecas, nphases, distancia_mm=30.0, associacoes=None, anteriores=None, aceitos=()):
    """Diz que contornos de cada fase são o mesmo nódulo. pecas: {fase: [(componente, centro LPS em mm, volume em mm³, grupo)]}.

    Pedaços do mesmo grupo (opcional) andam juntos. associacoes {'fase:componente': 'N001'} é a escolha da pessoa e manda;
    '' deixa o contorno fora. O resto se liga pelo lugar nas fases vizinhas e pelo tamanho. anteriores {(fase, componente): identidade}
    mantém os nomes já mostrados. aceitos {(fase, componente)} são as associações que a suíte sugeriu e a pessoa só manteve: a dúvida
    delas continua a aparecer. Devolve ({(fase, componente): identidade}, um resumo por nódulo).
    """
    dono, livres, fixos = {}, {}, {}
    for p in range(nphases):
        soltos = {}
        for c, centro, volume, *grupo in pecas.get(p, ()):
            fixa = (associacoes or {}).get('%d:%d' % (p, c))
            if fixa is not None and (not isinstance(fixa, str) or not re.fullmatch(r'(N\d{3})?', fixa)):
                raise ValueError('Identidade de lesão inválida.')
            if fixa is not None:
                dono[p, c] = fixa
            (fixos.setdefault((p, fixa), []) if fixa else soltos.setdefault(grupo[0] if grupo else 'c%d' % c, []) if fixa is None
             else []).append((c, np.asarray(centro, float), float(volume)))
        livres[p] = list(soltos.values())

    def junto(itens):
        volume = sum(v for _, _, v in itens)
        return sum(c * v for _, c, v in itens) / max(volume, 1e-9) if volume else np.mean([c for _, c, _ in itens], axis=0), volume

    rotas = {}
    for (p, quem), itens in fixos.items():
        rotas.setdefault(quem, {})[p] = junto(itens)
    posse = {}
    for p in range(nphases):
        objetos = [junto(x) for x in livres[p]]
        quem = [k for k in rotas if (p, k) not in fixos]
        perto = lambda k: rotas[k][min(rotas[k], key=lambda f: (f > p, abs(f - p)))]
        for i, j in _ligar([perto(k) for k in quem], objetos, distancia_mm):
            posse[p, j] = quem[i]
        for j, objeto in enumerate(objetos):
            rotas.setdefault(posse.setdefault((p, j), ('novo', p, j)), {})[p] = objeto

    for _ in range(5):
        mudou = False
        for p in range(nphases):
            objetos = [junto(x) for x in livres[p]]
            for j in range(len(objetos)):
                rotas[posse[p, j]].pop(p, None)
            quem = [k for k in rotas if rotas[k] and (p, k) not in fixos]
            novos = {j: quem[i] for i, j in _ligar([_entre_vizinhas(rotas[k], p, nphases) for k in quem], objetos, distancia_mm)}
            for j, objeto in enumerate(objetos):
                k = novos.get(j, ('novo', p, j))
                mudou |= k != posse[p, j]
                posse[p, j] = k
                rotas.setdefault(k, {})[p] = objeto
        if not mudou:
            break

    chaves = [k for k in rotas if rotas[k] and isinstance(k, tuple)]
    votos = {}
    for (p, j), k in posse.items():
        for c, _, _ in livres[p][j]:
            velho = (anteriores or {}).get((p, c))
            if velho and k in chaves:
                votos[k, velho] = votos.get((k, velho), 0) + 1
    nome, usados = {k: k for k in rotas if isinstance(k, str)}, {k for k in rotas if isinstance(k, str)}
    for (k, velho), _ in sorted(votos.items(), key=lambda x: (-x[1], x[0][1])):
        if k not in nome and velho not in usados:
            nome[k] = velho
            usados.add(velho)
    for k in sorted(chaves, key=lambda k: (min(rotas[k]), k)):
        if k not in nome:
            nome[k] = next(n for n in ('N%03d' % i for i in range(1, 10000)) if n not in usados)
            usados.add(nome[k])
    duvidas = set()
    for (p, j), k in posse.items():
        for c, _, _ in livres[p][j]:
            dono[p, c] = nome[k]
    ligados = [(p, k, livres[p][j]) for (p, j), k in posse.items()]
    ligados += [(p, k, itens) for (p, k), itens in fixos.items() if any((p, c) in aceitos for c, _, _ in itens)]
    for p, k, itens in ligados:
        daqui = {x: _entre_vizinhas(rotas[x], p, nphases) for x in rotas if rotas[x]}
        longe = {x: _custo(onde, junto(itens))[0] for x, onde in daqui.items() if onde is not None}
        if k in longe and (longe[k] > PASSO_LONGO_MM or any(v <= min(distancia_mm, 1.5 * longe[k] + 2) for x, v in longe.items() if x != k)):
            duvidas.add((p, nome[k]))
    summaries = []
    for k in rotas:
        if not rotas[k]:
            continue
        rows, id_ = [None] * nphases, nome[k]
        for p, (centro, volume) in rotas[k].items():
            rows[p] = {'fase': p, 'componentes': [c for c, _, _, *_ in pecas[p] if dono.get((p, c)) == id_],
                       'centro_lps_mm': [float(v) for v in centro], 'volume_mm3': volume, 'duvida': (p, id_) in duvidas,
                       'associacao': 'manual' if (p, id_) in fixos else 'sugerida'}
        baseline = rows[0]
        for row in rows:
            if row is not None:
                delta = (np.array(row['centro_lps_mm']) - baseline['centro_lps_mm']) if baseline else None
                row['deslocamento_lps_mm'] = delta.tolist() if delta is not None else None
                row['vetor_mm'] = float(np.linalg.norm(delta)) if delta is not None else None
        summaries.append({'id': id_, 'fases': rows,
                          'contribuintes': [i for i, x in enumerate(rows) if x is not None],
                          'lacunas': [i for i, x in enumerate(rows) if x is None]})
    return dono, sorted(summaries, key=lambda s: s['id'])


def _borda(sub):
    from scipy import ndimage
    return np.argwhere(sub & ~ndimage.binary_erosion(sub))


def _agrupar(caixas, bordas):
    """Pedaços separados por um só voxel vazio são o mesmo contorno partido: recebem o mesmo grupo."""
    from scipy.spatial import cKDTree
    grupo, arvores = list(range(len(caixas))), {}
    for i, j in ((i, j) for i in range(len(caixas)) for j in range(i)):
        if any(a.start - b.stop > 1 or b.start - a.stop > 1 for a, b in zip(caixas[i], caixas[j])):
            continue
        arvores.setdefault(j, cKDTree(bordas[j]))
        if arvores[j].query(bordas[i], p=np.inf, distance_upper_bound=2.5)[0].min() <= 2:
            velho, novo = grupo[i], grupo[j]
            grupo = [novo if g == velho else g for g in grupo]
    return grupo


def recortar(mask, ref):
    """Cada contorno da fase num recorte pequeno que guarda o lugar dele no paciente. As fases inteiras não ficam na memória."""
    import SimpleITK as sitk
    voxel, fora, caixas, bordas = float(np.prod(ref.GetSpacing())), [], [], []
    for componente, centro, n, m in componentes(mask, ref, teto=128):
        imagem = sitk.GetImageFromArray(np.pad(m._sub, 1).astype(np.uint8))
        imagem.SetSpacing(ref.GetSpacing())
        imagem.SetDirection(ref.GetDirection())
        imagem.SetOrigin(ref.TransformIndexToPhysicalPoint([int(c.start) - 1 for c in reversed(m.caixa)]))
        caixas.append(m.caixa)
        bordas.append(_borda(m._sub) + [c.start for c in m.caixa])
        fora.append({'componente': componente, 'centro': [float(v) for v in centro], 'volume_mm3': n * voxel, 'imagem': imagem,
                     'na_ponta': m.caixa[0].start == 0 or m.caixa[0].stop == m.shape[0]})
    for peca, grupo in zip(fora, _agrupar(caixas, bordas)):
        peca['grupo'] = grupo
    return fora


def folga_mm(a, b):
    """Menor distância entre as superfícies de dois recortes, em mm."""
    import SimpleITK as sitk
    from scipy.spatial import cKDTree
    pontos = [np.array(i.GetOrigin()) + _borda(sitk.GetArrayFromImage(i) > 0)[:, ::-1] * i.GetSpacing() @ np.reshape(i.GetDirection(), (3, 3)).T
              for i in (a, b)]
    return float(cKDTree(pontos[0]).query(pontos[1])[0].min())


def _na_grade(imagem, alvo):
    """O contorno noutra grade: entra o voxel que tem metade ou mais dentro dele.

    GUARDA: interpolar a distância até a borda alisa o degrau entre os cortes, mas encolhe o nódulo pequeno em mais de 10%.
    """
    import SimpleITK as sitk
    n, passo = np.array(alvo.GetSize()), np.array(alvo.GetSpacing())
    razao = passo / imagem.GetSpacing()

    f = np.where(razao > 1.01, 2 * np.ceil(razao) + 1, 1).astype(int)
    fino = sitk.Image([int(v) for v in n * f], sitk.sitkUInt8)
    fino.SetSpacing([float(v) for v in passo / f])
    fino.SetDirection(alvo.GetDirection())
    fino.SetOrigin(alvo.TransformContinuousIndexToPhysicalPoint([float(v) for v in (1 / f - 1) / 2]))
    a = sitk.GetArrayFromImage(sitk.Resample(imagem, fino, sitk.Transform(3, sitk.sitkIdentity), sitk.sitkNearestNeighbor, 0))
    return a.reshape(n[2], f[2], n[1], f[1], n[0], f[0]).mean(axis=(1, 3, 5)) >= .5


SENTIDOS = (('esquerda', 'direita'), ('posterior', 'anterior'), ('cranial', 'caudal'))

CORES = ((255, 255, 0), (79, 209, 197), (240, 120, 180), (120, 160, 255), (255, 130, 90), (150, 200, 80))


def cor_do_nodulo(id_):
    return list(CORES[(int(id_[1:]) - 1) % len(CORES)])


def montar_itv(imagens, grade, margem_mm=0.0):
    """União dos contornos de um nódulo na grade da série de referência, com margem em mm.

    grade é o que radai_lung.geometria devolve. Sai (máscara na grade inteira, recorte com lugar no paciente,
    {partes soltas, união sem margem em mm³, cortada: margem que não coube no exame [(para onde, mm)]}).
    """
    import itertools
    import SimpleITK as sitk
    import radai_geom
    from engine import MascaraCompacta
    from radai_lung import Explicado
    n, passo, origem = (np.array(grade[k], dtype=float) for k in ('size_xyz', 'spacing_xyz', 'origin_lps'))
    direcao = np.reshape(grade['direction'], (3, 3))
    cantos = [i.TransformContinuousIndexToPhysicalPoint(c) for i in imagens for c in itertools.product(*((.5, k - 1.5) for k in i.GetSize()))]
    indice = (np.array(cantos) - origem) @ direcao / passo
    if (indice.min(0) < -.51).any() or (indice.max(0) > n - .49).any():
        raise Explicado('O nódulo sai do campo da série de referência. Escolha outra série para gravar o ITV.')
    folga = np.ceil(margem_mm / passo) + 1
    de = np.clip(np.floor(indice.min(0) - folga), 0, n - 1)
    ate = np.clip(np.ceil(indice.max(0) + folga), 0, n - 1)
    alvo = sitk.Image([int(v) for v in ate - de + 1], sitk.sitkUInt8)
    alvo.SetSpacing([float(v) for v in passo])
    alvo.SetDirection([float(v) for v in direcao.ravel()])
    alvo.SetOrigin([float(v) for v in origem + direcao @ (de * passo)])
    uniao = np.zeros(alvo.GetSize()[::-1], bool)
    for imagem in imagens:
        fase = _na_grade(imagem, alvo)
        if not fase.any():
            raise Explicado('O nódulo é pequeno demais para os cortes da série de referência. Escolha uma série de cortes mais finos.')
        uniao |= fase
    partes = radai_geom.rotular(uniao, np.ones((3, 3, 3), bool))[1]
    uniao_mm3, cortada = float(np.count_nonzero(uniao) * np.prod(passo)), []
    for k in range(3) if margem_mm else ():
        ocupa = np.flatnonzero(uniao.any(axis=tuple(e for e in range(3) if e != 2 - k)))
        for sinal, sobra in ((-1, ocupa[0] + de[k]), (1, n[k] - 1 - ocupa[-1] - de[k])):
            falta = margem_mm - sobra * passo[k]
            if falta > passo[k] / 2:
                rumo = direcao[:, k] * sinal
                eixo = int(np.argmax(np.abs(rumo)))
                cortada.append((SENTIDOS[eixo][rumo[eixo] < 0], round(float(falta), 1)))
    if margem_mm:
        uniao = radai_geom.expandir_fino(uniao, float(margem_mm), radai_geom.Grade.de_sitk(alvo))
    recorte = sitk.GetImageFromArray(uniao.astype(np.uint8))
    recorte.CopyInformation(alvo)
    m = MascaraCompacta.de(uniao)
    caixa = tuple(slice(int(c.start + d), int(c.stop + d)) for c, d in zip(m.caixa, de[::-1]))
    return MascaraCompacta(tuple(int(v) for v in n[::-1]), caixa, m._sub), recorte, {'partes': partes, 'uniao_mm3': uniao_mm3, 'cortada': cortada}


PULMAO_MM = 3.0


def guardar_pulmoes(mask, ref):
    """Os pulmões da fase em pixel largo e um bit por voxel: servem só para o 3D."""
    import radai_recon3d as recon
    if mask is None:
        return None
    x, y, z = ref.GetSpacing()
    f = max(1, int(round(PULMAO_MM / max(x, y))))
    m = recon._reduzir_media(np.asarray(mask, bool), (1, f, f)) >= .5
    return {'bits': np.packbits(m), 'forma': m.shape, 'passo': (z, y * f, x * f), 'direcao': ref.GetDirection(),
            'origem': ref.TransformContinuousIndexToPhysicalPoint(((f - 1) / 2, (f - 1) / 2, 0))} if m.any() else None


def malha_dos_pulmoes(p):
    import radai_recon3d as recon
    m = np.unpackbits(p['bits'], count=int(np.prod(p['forma']))).reshape(p['forma']).astype(bool)
    return recon.malha_de_rotulo(m, p['passo'], p['origem'], p['direcao'], teto_triangulos=16000, passos_mm=(3., 4., 5., 6., 8.))[:2]


def malha(imagem):
    import SimpleITK as sitk
    import radai_recon3d as recon
    return recon.malha_de_rotulo(sitk.GetArrayFromImage(imagem) > 0, imagem.GetSpacing()[::-1], imagem.GetOrigin(),
                                 imagem.GetDirection(), teto_triangulos=6000, passos_mm=(1., 1.5, 2., 3.))[:2]
