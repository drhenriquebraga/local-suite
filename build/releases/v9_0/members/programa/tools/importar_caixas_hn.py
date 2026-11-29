"""Qualificar um atlas agregado de 12 ou 35 TCs, deixando cada participante fora do treino.

Informe o caderno, --saida e, para qualificar olhos/cristalinos, --d62 com a
comparação aprovada. O relatório registra também os grupos que conservam o campo habitual.
"""
import argparse
from datetime import date
import hashlib
import json
import math
from pathlib import Path
import sys

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(BASE/'app'))
from radai_v9_caixas import COORTES, D62_SHA256, GRUPOS, ORIGEM, VALIDACAO, evidencia_d62_valida

FACES = tuple(e+l for e in 'xyz' for l in '01')
MARGENS_TESTADAS = tuple(x / 2 for x in range(10, 101, 5))
SHA_CADERNO_PILOTO = '6dbd01c8a7a86b7490cfd3baccf78addff0b51f139c83218aaf266aeeae5d230'

def derivar(dados, alvo, ids):
    validos = [dados[i] for i in ids if alvo in dados[i]['alvos']]
    if len(validos)<3:
        return None
    ancoras = set.intersection(*(set(d['ancoras']) for d in validos))
    r = {'n':len(validos)}
    for f in FACES:
        candidatos=[]
        for nome in sorted(ancoras):
            for ponta in ('0','1','c'):
                fa=f[0]+ponta
                ds=[d['alvos'][alvo][f]-d['ancoras'][nome][fa] for d in validos]
                if not all(math.isfinite(v) for v in ds):
                    raise ValueError('Distância não finita.')
                a,b=min(ds),max(ds)
                candidatos.append((b-a,nome,fa,a,b))
        if not candidatos:
            return None
        _,nome,fa,a,b=min(candidatos)
        # Os limites inferiores/arredondados para fora preservam a cobertura.
        r[f]={'ancora':nome,'face':fa,'de_mm':math.floor(a*10)/10,
              'ate_mm':math.ceil(b*10)/10,'amplitude_mm':round(b-a,1)}
    return r

def validar(caderno, d62=None):
    if d62 is not None and not evidencia_d62_valida(d62):
        raise ValueError('Evidência D62 inválida.')
    dados=caderno['dados']
    casos=sorted(set(caderno['casos']))
    if set(casos)!=set(dados) or len(casos) not in COORTES or len(caderno['casos'])!=len(casos):
        raise ValueError('A importação requer 12 ou 35 casos únicos com dados. Encontrados %d.'%len(casos))
    if caderno.get("origem") != ORIGEM:
        raise ValueError("Origem das medidas anatômicas ausente ou não reconhecida.")
    sujeitos = caderno.get('sujeitos', {})
    if set(sujeitos)!=set(casos) or any(not isinstance(v,str) or not v for v in sujeitos.values()):
        raise ValueError('Identificação de participante inconsistente.')
    # A coorte TCIA inclui duas aquisições públicas rotuladas 0522c0727a/b.
    # Bloqueá-las no mesmo fold também para cadernos do extrator anterior.
    if '0522c0727a' in sujeitos and '0522c0727b' in sujeitos:
        sujeitos = dict(sujeitos, **{c:'0522c0727' for c in ('0522c0727a','0522c0727b')})
    if len(set(sujeitos.values())) not in ((12,) if len(casos) == 12 else (34,35)):
        raise ValueError("Número de participantes incompatível com a coorte.")
    for caso in casos:
        d = dados[caso]
        for caixa in (d['campo'], *d['ancoras'].values(), *d['alvos'].values()):
            if not all(type(caixa.get(f)) in (int,float) and math.isfinite(caixa[f]) for f in FACES
                       ) or any(caixa[e+'0'] >= caixa[e+'1'] for e in 'xyz'):
                raise ValueError('Caixa física inválida no caderno.')
        for ancora in d['ancoras'].values():
            if not all(type(ancora.get(e+'c')) in (int,float) and
                       math.isclose(ancora[e+'c'], (ancora[e+'0'] + ancora[e+'1']) / 2,
                                    abs_tol=0.1) for e in 'xyz'):
                raise ValueError('Centro da âncora inválido no caderno.')
    alvos=sorted({a for nomes in GRUPOS.values() for a in nomes})
    coberturas={a:sum(a in dados[c]['alvos'] for c in casos) for a in alvos}
    resultados={k:{'medidos':0,'sem_ancora':0,'passaram':[0]*len(MARGENS_TESTADAS)} for k in GRUPOS}
    for caso in casos:
        d=dados[caso]
        treino=[c for c in casos if sujeitos[c]!=sujeitos[caso]]
        modelos={a:derivar(dados,a,treino) for a in alvos}
        for grupo,rotulos in GRUPOS.items():
            r=resultados[grupo]
            if not all(a in d['alvos'] for a in rotulos):
                continue
            r['medidos']+=1
            if any(not modelos[a] or any(modelos[a][f]['ancora'] not in d['ancoras'] for f in FACES) for a in rotulos):
                r['sem_ancora']+=1
                continue
            for j,m in enumerate(MARGENS_TESTADAS):
                passou=True
                for f in FACES:
                    limites=[]; reais=[]
                    inferior=f.endswith('0')
                    for a in rotulos:
                        v=modelos[a][f]
                        limites.append(d['ancoras'][v['ancora']][v['face']]+(v['de_mm']-m if inferior else v['ate_mm']+m))
                        reais.append(d['alvos'][a][f])
                    lim=min(limites) if inferior else max(limites)
                    if inferior and lim > d['campo'][f] and min(reais)<lim+5 or (
                       not inferior and lim < d['campo'][f] and max(reais)>lim-5):
                        passou=False
                        break
                r['passaram'][j]+=int(passou)
    rel={'casos':len(casos),'sujeitos_unicos':len(set(sujeitos.values())),
         'por_rotulo':coberturas,'por_grupo':resultados,'margens_avaliadas_mm':MARGENS_TESTADAS}
    margens={}
    for nome,r in resultados.items():
        aceitas=[m for m,n in zip(MARGENS_TESTADAS,r['passaram']) if n==len(casos)]
        if nome == "olhos_cristalinos":
            aceitas = [m for m in aceitas if m == 15 and d62]
        if aceitas:
            margens[nome]=min(aceitas)
            r['rota']='caixa_anatomica'
        else:
            r['rota']='campo_habitual'
            if r['medidos']!=len(casos):
                r['motivo']='faltam referências anatômicas de um ou mais alvos'
            elif r['sem_ancora']:
                r['motivo']='faltam âncoras na validação por participante'
            elif nome == 'olhos_cristalinos' and not d62:
                r['motivo']='falta a comparação do recorte de 15 mm na tarefa de olhos e cristalinos'
            else:
                r['motivo']='as margens avaliadas não atingiram a guarda em todas as TCs'
    rel['margens_aprovadas_mm']=margens
    alvos_aprovados=sorted({alvo for nome in margens for alvo in GRUPOS[nome]})
    origem={'base':'Google DeepMind TCIA CT Scan Dataset',
            'origem':ORIGEM,
            'coordenadas':'LPS DICOM (mm)','casos_com_mapa':len(casos),'sujeitos':len(set(sujeitos.values())),
            'validacao':VALIDACAO,'data':date.today().isoformat()}
    certificados={nome:{'medidos':resultados[nome]['medidos'],'sem_ancora':resultados[nome]['sem_ancora'],
                         'com_folga':resultados[nome]['passaram'][MARGENS_TESTADAS.index(m)],
                         'guarda_mm':5,'margem_mm':m,'alvos':list(GRUPOS[nome])} for nome,m in margens.items()}
    if 'olhos_cristalinos' in certificados:
        for chave in ('sha256_bancada_d62', 'casos_bancada_d62', 'pares_dice_d62'):
            certificados['olhos_cristalinos'][chave] = d62[chave]
    atlas={'schema':2,'procedencia':origem,'grupos':certificados,
           'regras':{a:derivar(dados,a,casos) for a in alvos_aprovados}}
    return rel,atlas

def ler_d62(path):
    if path is None:
        return None
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != D62_SHA256:
        raise ValueError('A evidência D62 não corresponde à comparação aprovada.')
    amostra = json.loads(raw)
    pares = {k:0 for k in ('eye_left','eye_right','eye_lens_left','eye_lens_right')}
    for variantes in amostra.values():
        estreita = variantes['olhos_cristalinos_m15']['estruturas']
        orbital = variantes['orbitas_m15 (hoje)']['estruturas']
        for k in pares:
            if k in estreita and k in orbital:
                pares[k] += 1
    return {'sha256_bancada_d62': D62_SHA256, 'pares_dice_d62': pares,
            'casos_bancada_d62':len(amostra)}

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('medidas',type=Path)
    ap.add_argument('--d62',type=Path)
    ap.add_argument('--saida',type=Path,required=True)
    args=ap.parse_args()
    raw=args.medidas.read_bytes()
    try:
        caderno=json.loads(raw)
        if hashlib.sha256(raw).hexdigest() == SHA_CADERNO_PILOTO:
            # O extrator público desta rodada antecede os campos de procedência.
            caderno.update(origem=ORIGEM, sujeitos={c:c for c in caderno['casos']})
        rel,atlas=validar(caderno, ler_d62(args.d62))
    except (KeyError, ValueError, TypeError) as exc:
        ap.error(str(exc))
    args.saida.parent.mkdir(parents=True,exist_ok=True)
    with args.saida.with_suffix('.relatorio.json').open('x',encoding='utf8') as f:
        json.dump(rel,f,ensure_ascii=False,indent=2)
    atlas['procedencia']['sha256_medidas']=hashlib.sha256(raw).hexdigest()
    with args.saida.open('x',encoding='utf8') as f:
        json.dump(atlas,f,ensure_ascii=False,indent=2)
        f.write('\n')
if __name__=='__main__':
    main()
