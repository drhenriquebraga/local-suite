# -*- coding: utf-8 -*-
"""Registro de quem instala e relato de erro: folhas que a própria pessoa lê e envia pelo navegador.

O registro fica na pasta de dados da estação. A folha é uma página só, sem programa dentro, com um
formulário comum: abre pelo app ou como arquivo, em qualquer computador.
"""
import hashlib
import html
import io
import json
import os
import re
import shutil
import sys
import uuid
from datetime import datetime

# GUARDA: nada aqui abre conexão. O que sai da estação sai pelo navegador, depois do clique em Enviar.
FORMATO = "local-suite/registro/1"
ENDERECO = "https://drhenriquebraga.com.br/local-suite/registro/"
# GUARDA: True só depois que ENDERECO responder com a página. Enquanto é False não há botão Enviar nem lembrete de envio,
# no app e no instalador, e a folha só se salva.
ENVIO_NO_AR = False
NOME_DO_ARQUIVO = "instalacao.json"
NOME_DA_FOLHA = "registro-local-suite.html"
NOME_DO_RELATO = "relato-local-suite.html"

CAMPOS = (("nome", u"Nome completo", 120), ("email", u"E-mail", 254), ("instituicao", u"Instituição", 160),
          ("cidade", u"Cidade", 120), ("pais", u"País", 80))
OBRIGATORIOS = ("nome", "email", "instituicao")
FUNCOES = {"medico": u"Médico", "fisico": u"Físico médico", "dosimetrista": u"Dosimetrista", "ti": u"TI",
           "pesquisa": u"Pesquisa", "outro": u"Outro"}
FINALIDADES = {"ensino": u"Ensino", "pesquisa": u"Pesquisa", "avaliacao": u"Avaliação"}
CATEGORIAS = {"memory": u"Memória insuficiente", "permissions": u"Pasta sem permissão de escrita",
              "timeout": u"Tempo esgotado", "disk": u"Disco cheio", "model": u"Pesos incompletos",
              "laterality": u"Lado não confirmado", "incomplete": u"Estrutura faltando",
              "source": u"Pasta ou imagens do exame não encontradas", "empty": u"Nenhuma estrutura gerada",
              "unknown": u"Sem classificação"}
DESFECHOS = {"failed": u"A série não terminou", "partial": u"A série terminou com partes faltando",
             "recovered": u"A série terminou, mas um modelo falhou", "": u"Relato geral, sem uma série"}
FAIXAS = {"lt8": u"< 8 GB", "64plus": u"≥ 64 GB"}
MARCAS = {"nvidia": u"NVIDIA", "amd": u"AMD", "intel": u"Intel", "microsoft": u"Microsoft"}
_EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")


def _alterada():
    import radai_original
    return radai_original.alterada()


def _arquivo():
    import radai_records
    return os.path.join(radai_records.raiz(), NOME_DO_ARQUIVO)


def _texto(valor, teto):
    return u" ".join(re.sub(u"[\x00-\x1f\x7f]", u" ", u"%s" % (valor or u"")).split())[:teto]


def _agora():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def identificacao(campos):
    """Os dados limpos e os campos obrigatórios que faltam ou não servem."""
    dados = dict((k, _texto(campos.get(k), teto)) for k, _r, teto in CAMPOS)
    for k, opcoes in (("funcao", FUNCOES), ("finalidade", FINALIDADES)):
        dados[k] = campos.get(k) if campos.get(k) in opcoes else u""
    faltam = [k for k in OBRIGATORIOS if not dados[k]]
    if dados["email"] and not _EMAIL.fullmatch(dados["email"]):
        faltam.append("email")
    return dados, faltam


def _processador():
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as k:
            return _texto(winreg.QueryValueEx(k, "ProcessorNameString")[0], 80)
    except Exception:
        return u""


def windows():
    so = sys.getwindowsversion()
    return "Windows %s (%d)" % (11 if so.build >= 22000 else so.major, so.build)


def maquina(pasta, idioma):
    import radai_cleaner
    import radai_devices
    placa = max(radai_devices.placas_do_registro(), key=lambda p: p.get("memoria_mb") or 0, default={})
    return {"windows": windows(),
            "cpu": _processador(), "ram_gb": int(round(radai_cleaner.memoria_da_estacao()["total_mb"] / 1024.0)),
            "placa": _texto(placa.get("nome"), 80), "disco_livre_gb": shutil.disk_usage(pasta).free >> 30,
            "idioma": idioma}


def _codigo_do_instalador():
    import radai_original
    try:
        return hashlib.sha256((radai_original.RAIZ / radai_original.LISTA).read_bytes()).hexdigest()
    except OSError:
        return u""


def _termos_do_app():
    try:
        import radai_consent
        a = radai_consent.aceite()
        return _texto(u" · ".join((a["versao"], a["quando"][:16], a["impressao"])), 160)
    except Exception:
        return u""


def _idioma(idioma=None):
    import radai_languages
    return radai_languages.canonico(idioma) or radai_languages.padrao_efetivo()


def envelope(tipo, dados, versao=None):
    import radai_version
    versao = versao or radai_version._entrega_txt()
    return {"formato": FORMATO, "tipo": tipo, "id": str(uuid.uuid4()), "criado_em": _agora(),
            "versao": versao if re.fullmatch(r"\d{1,4}(\.\d{1,4}){1,3}", versao or "") else "unknown", "dados": dados}


def _gravar(registro, caminho):
    os.makedirs(os.path.dirname(caminho), exist_ok=True)
    tmp = caminho + ".novo"
    with io.open(tmp, "w", encoding="utf-8") as f:
        json.dump(registro, f, ensure_ascii=False, indent=1)
    os.replace(tmp, caminho)


def ler(caminho=None):
    try:
        with io.open(caminho or _arquivo(), encoding="utf-8-sig") as f:
            registro = json.load(f)
        if registro["formato"] == FORMATO and uuid.UUID(registro["id"]) and registro["dados"]["nome"]:
            return registro
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        pass
    return {}


def registrar(campos, caminho=None, tipo="instalacao", termos=u"", idioma=None, versao=None):
    """Grava na estação quem instalou, ou quem montou o pacote. `termos` é o recibo do instalador. Devolve o registro."""
    import radai_archive
    dados, faltam = identificacao(campos)
    if faltam:
        raise ValueError(", ".join(faltam))
    caminho = os.path.abspath(caminho or _arquivo())
    pasta = os.path.dirname(caminho)
    if radai_archive.em_pasta_sincronizada(pasta)[0]:
        raise OSError("the folder of the record syncs with the cloud")
    os.makedirs(pasta, exist_ok=True)
    if tipo == "pacote":
        dados["destino"] = {"instituicao": _texto(campos.get("destino_instituicao"), 160),
                            "cidade": _texto(campos.get("destino_cidade"), 120)}
    dados.update(termos_instalador=_texto(termos, 160), instalador_sha256=_codigo_do_instalador(),
                 maquina=maquina(pasta, _idioma(idioma)))
    registro = dict(envelope(tipo, dados, versao), enviado_em=None)
    _gravar(registro, caminho)
    return registro


def _quando_saiu(r):
    return r.get("enviado_em") or r.get("enviado_antes_em")


def corrigir(campos):
    """Troca só quem instalou. O número, a data, a versão, os termos e o computador são a prova da instalação."""
    dados, faltam = identificacao(campos)
    if faltam:
        raise ValueError(", ".join(faltam))
    r = ler()
    if any(r["dados"].get(k) != v for k, v in dados.items()):
        r = dict(r, dados=dict(r["dados"], corrigido_em=_agora(), **dados), enviado_em=None, enviado_antes_em=_quando_saiu(r))
        _gravar(r, _arquivo())
    return r


def _com_os_termos(r):
    """O aceite dos Termos no app vem depois da instalação: entra na folha até o primeiro envio."""
    termos = r and r["tipo"] == "instalacao" and not _quando_saiu(r) and _termos_do_app()
    return dict(r, dados=dict(r["dados"], termos=termos)) if termos else r


def quem_instalou():
    r = ler()
    return {"nome": r["dados"]["nome"], "instituicao": r["dados"].get("instituicao") or u"",
            "criado_em": r.get("criado_em")} if r else {}


def pendente():
    """"falta" sem registro, "enviar" com a folha por enviar, vazio no resto. A cópia modificada não pede nada."""
    if _alterada():
        return ""
    r = ler()
    return "falta" if not r else "" if r.get("enviado_em") or not ENVIO_NO_AR else "enviar"


def marcar_enviado(caminho=None):
    r = _com_os_termos(ler(caminho))
    if r and not r.get("enviado_em"):
        _gravar(dict(r, enviado_em=_agora()), caminho or _arquivo())
    return bool(r)




CSS = u"""
*{box-sizing:border-box}
body{margin:0;background:var(--bg-0);color:var(--text);font:14px/1.6 var(--font-display)}
.rg{max-width:720px;margin:0 auto;padding:36px 24px 56px}
.rg .rot{margin:0;font:400 11px/1 var(--font-mono);letter-spacing:.14em;text-transform:uppercase;color:var(--text-dim)}
.rg h1{margin:12px 0 0;font-size:28px;line-height:1.25;letter-spacing:-.02em}
.rg h2{margin:0 0 6px;font-size:13px;color:var(--accent)}
.rg p{margin:10px 0 0;color:var(--text-muted)}
.rg section{margin:16px 0 0;padding:14px 16px;border:1px solid var(--line);border-radius:var(--r-xl);background:var(--panel)}
.rg dl{margin:0}
.rg dl div{display:flex;gap:16px;padding:6px 0;border-top:1px solid var(--line)}
.rg dl div:first-child{border-top:0}
.rg dt{flex:0 0 190px;color:var(--text-muted)}
.rg dd{flex:1 1 0;min-width:0;margin:0;overflow-wrap:anywhere}
.rg ul{margin:0;padding-inline-start:18px;color:var(--text-muted)}
.rg label{display:block;margin:12px 0 0;font-weight:600}
.rg label:first-of-type{margin-top:0}
.rg input,.rg select,.rg textarea{display:block;width:100%;margin:5px 0 0;padding:9px 11px;border:1px solid var(--line-strong);
 border-radius:var(--r-md);background:var(--panel-2);color:var(--text);font:inherit}
.rg textarea{min-height:96px;resize:vertical}
.rg .num{margin:6px 0 0;font-size:12.5px;color:var(--text-dim)}
.rg .dois{display:grid;grid-template-columns:1fr 1fr;gap:12px 16px;margin:12px 0 0}
.rg .acao{display:flex;flex-wrap:wrap;align-items:center;gap:10px 14px;margin:16px 0 0}
.rg .acao p{margin:0;flex:1 1 260px}
.rg .bt{padding:10px 24px;border:1px solid transparent;border-radius:var(--r-md);background:var(--ok);color:var(--ok-txt);
 font:600 14px/1.2 var(--font-display);cursor:pointer}
.rg .bt.op{background:var(--panel-2);border-color:var(--line-strong);color:var(--text)}
.rg .erro,.rg .aviso{padding:10px 14px;border:1px solid var(--borda-perigo);border-radius:var(--r-md);background:var(--fundo-perigo);color:var(--text)}
.rg .aviso{border-color:var(--borda-aviso);background:var(--fundo-aviso)}
.rg a,.rg .lk{color:var(--accent)}
.rg .lk{padding:0;border:0;background:none;font:inherit;text-decoration:underline;cursor:pointer}
.rg :focus-visible{outline:2px solid var(--accent);outline-offset:2px}
@media (max-width:560px){.rg dl div{flex-direction:column;gap:0}.rg dt{flex:none}.rg .dois{grid-template-columns:1fr}}
"""


def _esc(v):
    return html.escape(u"%s" % v, quote=True)


def _tradutor(idioma):
    import radai_languages as L
    frases = L.FRASES.get(idioma, {})
    return lambda t: _esc(frases.get(L.normalizar(t), t))


def _pagina(titulo, corpo, idioma, local):
    import radai_languages
    import radai_ui
    rtl = any(c == idioma and r for c, _s, _n, r in radai_languages.IDIOMAS)
    # GUARDA: o arquivo declara que não carrega nada e que o formulário só pode ir a este endereço.
    # GUARDA: com same-origin o site não recebe o endereço da estação, e o app reconhece o pedido de salvar; com noreferrer ele o recusa.
    cabeca = radai_ui.TEMA_JS if local else (
        u'<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; '
        u'base-uri \'none\'; form-action %s">' % (ENDERECO if ENVIO_NO_AR else u"'none'"))
    return (u'<!doctype html><html lang="%s" dir="%s"><head><meta charset="utf-8">'
            u'<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="referrer" content="same-origin">'
            u'%s<title>%s · Local Suite</title>'
            u'<style>%s%s</style></head><body><main class="rg"><p class="rot" translate="no">Local Suite</p>'
            u'<h1>%s</h1>%s</main></body></html>'
            % (idioma, u"rtl" if rtl else u"ltr", cabeca, titulo, radai_ui.TOKENS, CSS, titulo, corpo))


def _ja_enviou(t):
    return u'<p class="aviso" role="note">%s</p>' % t(u"Você já enviou este registro. A correção precisa ser enviada de novo.")


def _bloco(titulo, pares, t):
    linhas = u"".join(u'<div><dt>%s</dt><dd><bdi>%s</bdi></dd></div>' % (t(r), v) for r, v in pares if v)
    return u"<section><h2>%s</h2><dl>%s</dl></section>" % (t(titulo), linhas) if linhas else u""


def _dito(opcoes, chave, t):
    return t(opcoes[chave]) if chave in opcoes else u""


def _faixa(v):
    return u"" if v in (None, "unknown") else _esc(FAIXAS.get(v, u"%s GB" % v.replace("-", u"–")))


def _blocos(registro, t):
    d, tipo = registro["dados"], registro["tipo"]
    m = d.get("maquina") or {}
    cru = lambda v: u"" if v in (None, "", "unknown") else u'<span translate="no">%s</span>' % _esc(v)
    if tipo == "relato":
        return (_bloco(u"O que aconteceu", (
                    (u"Situação", _dito(DESFECHOS, d.get("desfecho") or "", t)),
                    (u"Tipo de falha", _dito(CATEGORIAS, d.get("categoria"), t)),
                    (u"Nome do erro", cru(u", ".join(d.get("erros") or ()))), (u"Assinatura da falha", cru(d.get("assinatura"))),
                    (u"Tarefas", cru(u", ".join(d.get("tarefas") or ()))),
                    (u"Estruturas", cru(u", ".join(d.get("estruturas") or ())))), t)
                + _bloco(u"Computador", (
                    (u"Versão", cru(registro["versao"])), (u"Pacote de pesos", cru(m.get("pacote"))),
                    (u"NEURO RT", cru(m.get("neuro"))), (u"Windows", cru(m.get("windows"))),
                    (u"Python", cru(m.get("python"))), (u"Memória", _faixa(m.get("memoria_gb"))),
                    (u"Placa de vídeo", u" · ".join(x for x in (
                        cru(MARCAS.get(m.get("placa"))), _faixa(m.get("placa_gb"))) if x)),
                    (u"Disco livre", _faixa(m.get("disco_gb")))), t))
    destino = d.get("destino") or {}
    gb = lambda v: u"%d GB" % v if v else u""
    return (_bloco(u"Quem montou o pacote" if tipo == "pacote" else u"Quem instalou",
                   [(r, cru(d.get(k))) for k, r, _x in CAMPOS]
                   + [(u"Função", _dito(FUNCOES, d.get("funcao"), t)),
                      (u"Finalidade", _dito(FINALIDADES, d.get("finalidade"), t)),
                      (u"Corrigido em", cru((d.get("corrigido_em") or u"")[:16].replace("T", " ")))], t)
            + _bloco(u"Destino do pacote", ((u"Instituição", cru(destino.get("instituicao"))),
                                            (u"Cidade", cru(destino.get("cidade")))), t)
            + _bloco(u"Computador", ((u"Windows", cru(m.get("windows"))), (u"Processador", cru(m.get("cpu"))),
                                     (u"Memória", gb(m.get("ram_gb"))), (u"Placa de vídeo", cru(m.get("placa"))),
                                     (u"Disco livre", gb(m.get("disco_livre_gb"))),
                                     (u"Idioma", cru(m.get("idioma")))), t)
            + _bloco(u"Versão e termos", (
                (u"Versão", cru(registro["versao"])), (u"Termos aceitos", cru(d.get("termos"))),
                (u"Condições aceitas no instalador", cru(d.get("termos_instalador"))),
                (u"Código do instalador (SHA-256)", cru(d.get("instalador_sha256")))), t))


def _sobre_os_dados(tipo, t):
    if tipo == "relato":
        frases = (u"Não vão o exame, nomes, pastas nem o registro completo do programa.",
                  u"Vão para drhenriquebraga.com.br, e só o autor do projeto original os lê.",
                  u"Ficam guardados por 1 ano.")
    else:
        frases = (u"Servem para registrar quem instalou a Local Suite e os termos aceitos, e para contato sobre a instalação.",
                  u"Não vão o nome do computador, o usuário do Windows, as pastas nem dados de exame.",
                  u"Vão para drhenriquebraga.com.br, e só o autor do projeto original os lê.",
                  u"Ficam guardados por 5 anos.")
    frases += (u"O site também recebe o endereço IP da conexão e o guarda por 12 meses.",
               u"Para corrigir ou apagar, abra drhenriquebraga.com.br/local-suite/registro e informe o número do registro.")
    return u"<section><h2>%s</h2><ul>%s</ul></section>" % (
        t(u"Sobre estes dados"), u"".join(u"<li>%s</li>" % t(f) for f in frases))


def folha(tipo, dados, registro=None, idioma=None, local=False, extra=u"", texto=u""):
    """A folha pronta para enviar. Todo o conteúdo que sai está escrito nela."""
    idioma = _idioma(idioma)
    t = _tradutor(idioma)
    registro = registro or envelope(tipo, dados)
    titulo = t({"pacote": u"Registro de quem montou o pacote", "relato": u"Relato de erro"}.get(
        tipo, u"Registro de quem instalou"))
    blocos = u'<p class="num">%s <code translate="no">%s</code> · <span translate="no">%s</span></p>%s' % (
        t(u"Número do registro"), registro["id"], _esc(registro["criado_em"][:16].replace("T", " ")), _blocos(registro, t))
    if _alterada():
        aviso = (u"Esta cópia foi modificada. O relato não vai para o autor do projeto original: salve o diagnóstico em "
                 u"Downloads e entregue a quem fez a mudança." if tipo == "relato"
                 else u"Esta cópia foi modificada. O registro fica só nesta estação.")
        return _pagina(titulo, u"<p>%s</p>%s%s" % (t(aviso), blocos, extra), idioma, local)
    if tipo != "relato" and not ENVIO_NO_AR:
        return _pagina(titulo, u"<p>%s</p>%s%s" % (
            t(u"Estes dados ficam só neste computador. O envio ao site do autor ainda não está disponível nesta versão."),
            blocos, extra), idioma, local)
    campos = dict((k, registro[k]) for k in ("formato", "tipo", "id", "criado_em", "versao"))
    campos.update(dados=json.dumps(registro["dados"], ensure_ascii=False, separators=(",", ":")), idioma=idioma, site=u"")
    escondidos = u"".join(u'<input type="hidden" name="%s" value="%s">' % (k, _esc(v)) for k, v in campos.items())
    livre = (u'<section><label for="rg_texto">%s</label><textarea id="rg_texto" name="texto" maxlength="2000" dir="auto" '
             u'aria-describedby="rg_nao"%s>\n%s</textarea><p id="rg_nao">%s</p></section>'
             % (t(u"O que você estava fazendo? (opcional)"), u"" if ENVIO_NO_AR or local else u" readonly", _esc(texto),
                t(u"Não escreva nome, prontuário nem dado de paciente. Se quiser resposta, deixe um e-mail." if ENVIO_NO_AR
                  else u"Não escreva nome, prontuário nem dado de paciente."))
             if tipo == "relato" else u"")
    if not ENVIO_NO_AR:
        corpo = u'<p>%s</p>%s' % (t(u"O envio ao site do autor ainda não está disponível nesta versão. Salve a folha para guardar "
                                    u"o relato. Ela não leva o exame, nomes nem pastas."), blocos)
        if not local:
            return _pagina(titulo, corpo + livre + extra, idioma, local)
        return _pagina(titulo, corpo + u'<form id="rg_envio" method="post" action="/relato" accept-charset="utf-8">%s%s'
                       u'<div class="acao"><button class="bt" type="submit">%s</button></div></form>%s' % (
                           escondidos, livre, t(u"Salvar a folha"), extra), idioma, local)
    corpo = (u'%s<p>%s</p>%s<form id="rg_envio" method="post" action="%s" accept-charset="utf-8" rel="noopener"%s>%s%s%s'
             u'<div class="acao"><button class="bt" type="submit">%s</button><p>%s</p></div></form>%s'
             % (_ja_enviou(t) if registro.get("enviado_antes_em") and not registro.get("enviado_em") else u"",
                t(u"Confira os dados. Nada sai deste computador até você clicar em Enviar."), blocos, ENDERECO,
                u' target="_blank"' if local else u"", escondidos, livre, _sobre_os_dados(tipo, t),
                t(u"Enviar"), t(u"O site responde «Recebido» e mostra o número do registro."), extra))
    return _pagina(titulo, corpo, idioma, local)


def _formulario(valores, erro, idioma=None, enviado=False):
    idioma = _idioma(idioma)
    t = _tradutor(idioma)

    def caixa(k, rotulo, teto):
        preciso = k in OBRIGATORIOS
        return (u'<label for="rg_%s">%s%s</label><input id="rg_%s" name="%s" type="%s" maxlength="%d" autocomplete="%s" '
                u'dir="auto" value="%s"%s>' % (
                    k, t(rotulo), u' <span aria-hidden="true">*</span>' if preciso else u"", k, k,
                    "email" if k == "email" else "text", teto,
                    {"nome": "name", "email": "email", "instituicao": "organization", "cidade": "address-level2",
                     "pais": "country-name"}[k], _esc(valores.get(k) or u""), u" required" if preciso else u""))

    def escolha(k, rotulo, opcoes):
        return u'<label for="rg_%s">%s</label><select id="rg_%s" name="%s"><option value=""></option>%s</select>' % (
            k, t(rotulo), k, k, u"".join(u'<option value="%s"%s>%s</option>' % (
                v, u" selected" if v == valores.get(k) else u"", t(r)) for v, r in opcoes.items()))

    c = dict((k, caixa(k, r, teto)) for k, r, teto in CAMPOS)
    corpo = (u'<p>%s</p>%s%s<form method="post" action="/registro"><section>%s%s%s<div class="dois"><div>%s</div><div>%s</div>'
             u'<div>%s</div><div>%s</div></div></section>'
             u'<div class="acao"><button class="bt" type="submit">%s</button></div></form>' % (
                 t(u"A Local Suite guarda nesta estação quem a instalou, a versão e alguns dados do computador. "
                   u"Depois você confere a folha e decide se envia." if ENVIO_NO_AR else
                   u"A Local Suite guarda nesta estação quem a instalou, a versão e alguns dados do computador. Nada é enviado."),
                 _ja_enviou(t) if enviado else u"",
                 u'<p class="erro" role="alert">%s</p>' % t(erro) if erro else u"", c["nome"], c["email"], c["instituicao"],
                 escolha("funcao", u"Função", FUNCOES), escolha("finalidade", u"Finalidade", FINALIDADES),
                 c["cidade"], c["pais"], t(u"Gravar")))
    return _pagina(t(u"Registro de quem instalou"), corpo, idioma, True)




def _da_serie(de):
    import radai_failure_report
    import radai_queue_state
    card = next((c for c in radai_queue_state.cards() if de and de in (c.get("id"), c.get("uid"))), None)
    if not card:
        return {}
    return dict(card.get("relato") or radai_failure_report.report_result(card) or {})


def _rodape(salvar, t, extra=u""):
    return u'<p>%s %s%s</p>' % (t(u"Sem internet neste computador? Salve a folha e abra em outro."),
                                salvar % t(u"Salvar a folha"), extra)


def montar(app):
    from urllib.parse import parse_qs

    from fastapi import Request
    from fastapi.responses import HTMLResponse, RedirectResponse, Response

    import radai_web
    sem_guardar = {"Cache-Control": "no-store"}

    def pagina(corpo, status=200):
        return HTMLResponse(corpo, headers=sem_guardar, status_code=status)

    def arquivo_da_folha(corpo, nome):
        # GUARDA: com text/html o app costuraria os próprios scripts no arquivo que a pessoa leva.
        return Response(corpo, media_type="application/octet-stream",
                        headers=dict(sem_guardar, **{"Content-Disposition": 'attachment; filename="%s"' % nome}))

    def formulario(valores, erro=u"", status=200):
        return pagina(_formulario(valores, erro, enviado=bool(_quando_saiu(ler()))), status)

    def de_fora(request):
        peer = request.client.host if request.client else ""
        hosts = ("localhost", "127.0.0.1", "::1") + (("testserver",) if peer == "testclient" else ())
        return (peer not in ("localhost", "127.0.0.1", "::1", "testclient") or request.url.hostname not in hosts
                or request.headers.get("origin") not in (None, str(request.base_url).rstrip("/"))
                or request.headers.get("sec-fetch-site") == "cross-site")

    async def enviados(request):
        corpo = await request.body()
        return dict((k, v[0]) for k, v in parse_qs(corpo[:98304].decode("utf-8"), max_num_fields=20).items())

    @app.get("/registro")
    def _registro(arquivo: int = 0, corrigir: int = 0):
        r = _com_os_termos(ler())
        if not r or corrigir:
            return formulario(r.get("dados") or {})
        if arquivo:
            return arquivo_da_folha(folha(r["tipo"], r["dados"], r), NOME_DA_FOLHA)
        t = _tradutor(_idioma())
        corrige = u' · <a href="/registro?corrigir=1">%s</a>' % t(u"Corrigir os dados")
        if _alterada():
            return pagina(folha(r["tipo"], r["dados"], r, local=True))
        if not ENVIO_NO_AR:
            return pagina(folha(r["tipo"], r["dados"], r, local=True,
                                extra=u'<p><a href="/registro?arquivo=1">%s</a>%s</p>' % (t(u"Salvar a folha"), corrige)))
        if r.get("enviado_em"):
            fim = u'<section role="status">%s</section>' % (t(u"Enviado em %s.") % _esc(r["enviado_em"][:10]))
        else:
            fim = (u'<section><form method="post" action="/registro" class="acao" style="margin:0">'
                   u'<input type="hidden" name="acao" value="enviado"><button class="bt op" type="submit">%s</button><p>%s</p>'
                   u'</form></section>' % (t(u"Já enviei"), t(
                       u"Depois que o site responder «Recebido», confirme aqui. O lembrete deixa de aparecer.")))
        return pagina(folha(r["tipo"], r["dados"], r, local=True,
                            extra=fim + _rodape(u'<a href="/registro?arquivo=1">%s</a>', t, corrige)))

    @app.post("/registro")
    async def _gravar_registro(request: Request):
        if de_fora(request):
            return HTMLResponse(u"", status_code=403)
        try:
            campos = await enviados(request)
        except ValueError:
            return HTMLResponse(u"", status_code=400)
        if campos.get("acao") == "enviado":
            await radai_web.no_threadpool(marcar_enviado)
        elif identificacao(campos)[1]:
            return formulario(campos, u"Preencha nome, e-mail e instituição.", 422)
        else:
            try:
                await radai_web.no_threadpool(corrigir if ler() else registrar, campos)
            except OSError:
                return formulario(campos, u"Não foi possível gravar o registro nesta estação.", 500)
        return RedirectResponse("/registro", status_code=303, headers=sem_guardar)

    @app.get("/relato")
    def _relato(de: str = ""):
        import radai_failure_report
        dados = dict(_da_serie(de[:200]), maquina=radai_failure_report.measures())
        extra = u"" if _alterada() or not ENVIO_NO_AR else _rodape(
            u'<button class="lk" type="submit" form="rg_envio" formaction="/relato" formtarget="_self">%s</button>', _tradutor(_idioma()))
        return pagina(folha("relato", dados, local=True, extra=extra))

    @app.post("/relato")
    async def _salvar_relato(request: Request):
        """O arquivo sai do que está na tela: o mesmo número e o texto já escrito."""
        if de_fora(request):
            return HTMLResponse(u"", status_code=403)
        try:
            c = await enviados(request)
            r = dict((k, c[k]) for k in ("formato", "tipo", "criado_em", "versao"))
            r.update(id=str(uuid.UUID(c["id"])), dados=json.loads(c["dados"]))
            if (r["formato"], r["tipo"]) != (FORMATO, "relato"):
                raise ValueError("another sheet")
            corpo = folha("relato", r["dados"], r, c.get("idioma"), texto=c.get("texto") or u"")
        except (ValueError, KeyError, TypeError, AttributeError):
            return HTMLResponse(u"", status_code=400)
        return arquivo_da_folha(corpo, NOME_DO_RELATO)


def main(argv):
    """Uso do instalador: gravar <pedido.json> <registro.json> <folha.html> | folha <registro.json> <folha.html>."""
    acao, caminhos = argv[0], argv[1:]
    if acao == "gravar":
        with io.open(caminhos[0], encoding="utf-8-sig") as f:
            pedido = json.load(f)
        idioma = pedido.get("idioma")
        r = registrar(pedido["campos"], caminhos[1], pedido.get("tipo") or "instalacao", pedido.get("termos") or u"",
                      idioma, pedido.get("versao"))
    else:
        r = ler(caminhos[0])
        idioma = ((r.get("dados") or {}).get("maquina") or {}).get("idioma")
    if not r or r.get("enviado_em") or _alterada() or not ENVIO_NO_AR:
        return 3
    r = _com_os_termos(r)
    with io.open(caminhos[-1], "w", encoding="utf-8") as f:
        f.write(folha(r["tipo"], r["dados"], r, idioma))
    return 0


if __name__ == "__main__":
    # GUARDA: o Python embarcado não põe a pasta do arquivo no caminho de busca.
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    sys.exit(main(sys.argv[1:]))
