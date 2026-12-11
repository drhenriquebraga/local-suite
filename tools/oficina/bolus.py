# -*- coding: utf-8 -*-
import io
import os

LETRA_DO_BOLUS = (u"bólus, não sabia do padrão 1-30mm, é melhor, mais livre, "
                  u"pode manter a sua sugestão previa")
ARQUIVO_DA_LETRA = u"pedido_do_autor_26set_DECISOES_FINAIS_VERBATIM.md"
CITACAO_INVENTADA = u"«1-30 mm é melhor, mais livre»"
DOCS_DA_V83 = (u"CLAUDE.md", u"docs/ENTREGA-V83-26SET2026.md")


def _sem_comentario(txt):
    return u" ".join(l.strip().lstrip(u"#").strip()
                     for l in (txt or u"").splitlines()).replace(u"  ", u" ")


_TITULO_ABERTO = u"\n## O que ficou aberto"


def _itens_abertos(doc):
    doc = (doc or u"").replace(u"\r\n", u"\n")
    i = doc.find(_TITULO_ABERTO)
    if i < 0:
        return []
    f = doc.find(u"\n## ", i + 5)
    secao_ = doc[i:f if f > i else len(doc)]
    return [u" ".join(b.split()) for b in secao_.split(u"\n- ")[1:]]


def _faixa_divergente(src_bolus, docs):
    fora = []
    s = u" ".join(_sem_comentario(src_bolus).split())
    if CITACAO_INVENTADA in s:
        fora.append(u"radai_bolus cita a frase que nao e a letra")
    for nome, doc in docs:
        t = u" ".join((doc or u"").replace(u"**", u"").split())
        if not t:
            fora.append(u"%s: nao li" % nome)
            continue
        if any(u"bólus" in it and u"espessura" in it
               for it in _itens_abertos(doc)):
            fora.append(u"%s: a faixa do bolus esta em «O que ficou aberto»"
                        % nome)
        if (u"não está em nenhum dos arquivos VERBATIM" in t
                or u"não está nos arquivos VERBATIM" in t):
            fora.append(u"%s: diz que a frase nao esta nos VERBATIM" % nome)
        if ARQUIVO_DA_LETRA not in t or LETRA_DO_BOLUS not in t:
            fora.append(u"%s: nao cita o arquivo e a letra" % nome)
        if CITACAO_INVENTADA in t:
            fora.append(u"%s: cita a frase que nao e a letra" % nome)
    return fora


def _reabrir(doc):
    doc = (doc or u"").replace(u"\r\n", u"\n")
    i = doc.find(_TITULO_ABERTO)
    if i < 0:
        return (doc + _TITULO_ABERTO + u"\n\n- **A faixa da espessura do "
                u"bólus**: confirmar com ele.\n")
    f = doc.find(u"\n", i + 5)
    return (doc[:f] + u"\n\n- **A faixa da espessura do bólus**: confirmar "
            u"com ele.\n" + doc[f:]) if i >= 0 and f > i else doc


def _ler_doc(b, n):
    if n == u"CLAUDE.md":
        return io.open(os.path.join(b.RAIZ, n), encoding="utf-8").read()
    return b.ler(n)


def teste_a_faixa_tem_a_letra(b):
    b.secao(u"a faixa da espessura tem a letra do autor, e não é pergunta "
            u"aberta")
    src = b.ler(u"app/radai_bolus.py")
    docs = [(n, _ler_doc(b, n)) for n in DOCS_DA_V83]
    div = _faixa_divergente(src, docs)
    b.checar(u"os documentos citam a letra (%s), o motor não cita a frase "
             u"inventada, e ninguém reabre a faixa" % ARQUIVO_DA_LETRA, not div,
             u" | ".join(div))
    b.checar(u"  isca: a citação de antes no motor reprova",
             bool(_faixa_divergente(src + u"\nX = u\"%s\"\n"
                                    % CITACAO_INVENTADA, docs)))
    b.checar(u"  isca: a faixa de volta em «O que ficou aberto» reprova, nos "
             u"dois documentos",
             all(bool(_faixa_divergente(src, [(n, _reabrir(d))]))
                 and _reabrir(d) != d.replace(u"\r\n", u"\n")
                 for n, d in docs))
    b.checar(u"  isca: a frase «não está em nenhum dos arquivos VERBATIM» "
             u"reprova", bool(_faixa_divergente(src, [(
                 docs[0][0], docs[0][1] + u"\nque não está em nenhum dos "
                                          u"arquivos VERBATIM\n")])))
