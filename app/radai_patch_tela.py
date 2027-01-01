"""Patch adicional nas Configurações: o estado dos dois itens, um botão para baixar o que falta e uma área para o ZIP único."""
import json
from pathlib import Path
import secrets
import threading
import time

import radai_patch_adicional as patch
import radai_plugin_setup_ui as setup
import radai_ui

TITULO = "Patch adicional #%d" % patch.NUMERO
PLUGIN = "patch-adicional"
VALIDADE_S = 900

ITENS = (("neuro-rt", "neuro", "NEURO RT"), ("pelve-c19", "pelve", "Drenagens pélvicas"))


def _aceitar(root, app, aceites):
    import radai_plugin_bootstrap as plugins
    if "neuro-rt" in aceites and not plugins.accepted(root):
        app.state.neuro_plugin_entry["update_provider"].accept_consent(aceites["neuro-rt"])


def montar(app, cfg=None):
    from fastapi import HTTPException, Request
    from fastapi.responses import JSONResponse
    from starlette.concurrency import run_in_threadpool
    import radai_config
    import radai_install_profile
    if getattr(app.state, "patch_adicional", None):
        return app.state.patch_adicional
    cfg = dict(cfg or {})
    root = Path(cfg.get("suite_root") or radai_install_profile.raiz()).resolve()
    entry = {"token": secrets.token_urlsafe(32), "fontes": {}, "trava": threading.Lock(), "preparando": False}
    app.state.patch_adicional = entry

    def local(request, mudanca=False):
        locais = ("localhost", "127.0.0.1", "::1")
        cliente = request.client.host if request.client else ""
        if cliente not in locais or request.url.hostname not in locais or request.headers.get("sec-fetch-site") == "cross-site":
            raise HTTPException(403, "Acesso local obrigatório.")
        if mudanca and (request.headers.get("origin") not in (None, str(request.base_url).rstrip("/")) or
                        not secrets.compare_digest(request.headers.get("x-patch-token", ""), entry["token"])):
            raise HTTPException(403, "Origem ou token inválido.")

    def exigir_completa():
        if not radai_install_profile.completo(root):
            raise HTTPException(409, "Disponível na Local Suite completa")

    def descartar():
        """Tira do disco o ZIP que ninguém vai instalar. O que está em uso pelo instalador externo fica."""
        from radai_plugin_sources import descartar_envio
        if not entry["preparando"]:
            for fonte in entry["fontes"].values():
                descartar_envio(fonte["path"])
            entry["fontes"] = {}

    @app.get("/api/patch-adicional")
    def estado(request: Request):
        local(request)
        from radai_plugin_setup import install_queue_status, last_result
        return JSONResponse({"token": entry["token"], "preparando": entry["preparando"], "fila": install_queue_status(),
                             "completa": radai_install_profile.completo(root), "envio": radai_config.envio_externo() is True,
                             "anterior": last_result(root, PLUGIN)}, headers={"Cache-Control": "no-store"})

    @app.post("/api/patch-adicional/upload")
    async def receber(request: Request):
        local(request, True)
        exigir_completa()
        from radai_plugin_sources import SetupUploadError, receive_setup
        await run_in_threadpool(descartar)

        def conferir(caminho):
            return {"path": str(caminho), "itens": [i["id"] for i in patch.itens_do(caminho)]}
        try:
            fonte = await receive_setup(request, root, PLUGIN, conferir, patch.LIMITE)
        except SetupUploadError as erro:
            raise HTTPException(erro.status, {"code": erro.code, "message": str(erro)}) from None
        except (ValueError, OSError) as erro:
            texto = str(erro) if isinstance(erro, patch.PatchInvalido) else patch.NAO_E_PATCH
            raise HTTPException(400, {"code": "PACKAGE_INVALID", "message": texto}) from None
        chave = secrets.token_urlsafe(24)
        entry["fontes"] = {chave: dict(fonte, em=time.monotonic())}
        return {"fonte": chave, "itens": fonte["itens"]}

    @app.post("/api/patch-adicional/descartar")
    def descartar_fontes(request: Request):
        local(request, True)
        descartar()
        return {"ok": True}

    async def ler_pedido(request):
        cru = await request.body()
        try:
            pedido = json.loads(cru) if 0 < len(cru) <= 8192 else None
        except (ValueError, UnicodeError):
            pedido = None
        aceites = pedido.get("aceites", {}) if isinstance(pedido, dict) else None
        itens = pedido.get("itens") if isinstance(pedido, dict) else None
        if (not isinstance(aceites, dict) or not isinstance(itens, list) or not itens or not all(isinstance(i, str) for i in itens)
                or not set(itens) <= set(patch.ITENS) or not set(aceites) <= {"neuro-rt"}
                or not all(isinstance(a, dict) for a in aceites.values())):
            raise HTTPException(400, "Pedido inválido.")
        caminho = None
        if pedido.get("fonte") is not None:
            fonte = entry["fontes"].get(pedido["fonte"]) if isinstance(pedido["fonte"], str) else None
            if not fonte or time.monotonic() - fonte["em"] > VALIDADE_S or not set(itens) <= set(fonte["itens"]):
                raise HTTPException(400, "Confira novamente o pacote local.")
            caminho = fonte["path"]
        return itens, aceites, caminho, pedido.get("confirmar_fila") is True

    @app.post("/api/patch-adicional/instalar")
    async def instalar(request: Request):
        local(request, True)
        import radai_atualizar
        import radai_plugin_setup
        import radai_queue_state as fila
        exigir_completa()
        itens, aceites, caminho, confirmou = await ler_pedido(request)
        if caminho is None and radai_config.envio_externo() is not True:
            raise HTTPException(409, radai_config.FRASE_ENVIO_DESLIGADO)
        encerrar = getattr(app.state, "radai_reabertura", {}).get("encerrar")
        with entry["trava"]:
            if entry["preparando"]:
                raise HTTPException(409, "A instalação já foi iniciada.")
            ocupada = radai_plugin_setup.install_queue_status()
            if ocupada["active"] or fila.fechando_ao_fim() or radai_atualizar.etapa() in radai_atualizar.EM_ANDAMENTO:
                raise HTTPException(409, "Encerre os processamentos antes de instalar.")
            if ocupada["pending"] and not confirmou:
                raise HTTPException(409, "Há itens aguardando na fila. Confirme antes de instalar.")
            if not callable(encerrar):
                raise HTTPException(409, "Reabra a suíte pelo atalho para instalar o plugin.")
            entry["preparando"] = True
        reservada = entregue = False
        try:
            try:
                await run_in_threadpool(_aceitar, root, app, {i: aceites.get(i) or {} for i in itens if i != "pelve-c19"})
            except (ValueError, TypeError, OSError, AttributeError):
                raise HTTPException(400, "Leia e aceite os termos dos plugins.") from None
            reservada = fila.reservar_manutencao_ociosa()
            if not reservada:
                raise HTTPException(409, "Encerre os processamentos antes de instalar.")
            porta = int((cfg.get("arranque") or {}).get("PORT") or cfg.get("port") or 8777)
            instalador = radai_plugin_setup.ExternalInstaller(root, porta, encerrar, plugin_id=PLUGIN)
            resposta = await run_in_threadpool(instalador.launch, dict({"path": caminho} if caminho else {}, itens=itens))
            entregue = True
            return resposta
        except radai_plugin_setup.SetupError as erro:
            raise HTTPException(400, {"code": erro.error_code, "message": str(erro)}) from None
        except (ValueError, OSError):
            raise HTTPException(400, {"code": "INSTALL_IO_ERROR", "message": "Não foi possível ler ou gravar os arquivos do instalador."}) from None
        finally:
            if not entregue:
                entry["preparando"] = False
                if reservada:
                    fila.pedir_fechar_ao_fim(False)
    return entry


def controls():
    linhas = "".join(
        '<li><strong data-radai-frase>%s</strong><output data-pa-item="%s" data-radai-frase>Conferindo os pesos…</output>'
        '<a href="#ps_%s" data-radai-frase>Detalhes</a></li>' % (titulo, item, painel) for item, painel, titulo in ITENS)
    return """<div class="plugin-install" id="patch-adicional">
<div class="pi-status"><ul class="pi-channel">%s</ul></div>
<div class="pi-overview">
  <div class="pi-panel">
    <strong data-radai-frase>Instalação automática</strong>
    <p data-radai-frase>Rode a partir de um computador com Internet e livre acesso aos repositórios.</p>
    <p data-radai-frase>Baixa cerca de 2 GB das páginas dos autores. Reserve 6 GB livres no disco.</p>
    <button type="button" class="ui-bt pri" id="paBaixar" data-radai-frase>Baixar e instalar</button>
  </div>
  <div class="pi-panel">
    <strong data-radai-frase>Atualização offline</strong>
    <input type="file" id="paArquivo" accept=".zip,application/zip" hidden>
    <button type="button" class="ui-envio pi-drop" id="paSoltar">
      <span class="ui-envio-ic" aria-hidden="true">%s</span>
      <span class="ui-envio-tit" data-radai-frase>Arraste o ZIP ou clique para escolher</span>
      <span class="ui-envio-dica"><span data-radai-frase>%s</span> · .zip</span>
    </button>
  </div>
</div>
<div class="pi-transfer" id="paTransferencia">%s<p class="pi-source" id="paAviso" role="status" aria-live="polite"></p></div>
<div class="pi-feedback" id="paErro" role="alert" hidden></div>
</div>""" % (linhas, radai_ui.icone("subir"), TITULO, setup.progress_arc())


def scripts():
    from radai_config import FRASE_ENVIO_DESLIGADO
    return SCRIPT.replace("@TITULO@", json.dumps(TITULO, ensure_ascii=True)).replace(
        "@NOMES@", json.dumps({item: titulo for item, _p, titulo in ITENS}, ensure_ascii=True)).replace(
        "@SEM_REDE@", json.dumps(FRASE_ENVIO_DESLIGADO, ensure_ascii=True))


SCRIPT = r"""<script>(() => {
 'use strict';
 const raiz = document.getElementById('patch-adicional');
 if (!raiz) return;
 const e = id => document.getElementById(id);
 const t = texto => (window.NEURO_INSTALL_CATALOG?.[document.documentElement.lang] || {})[texto]
   || (window.radaiFrase ? window.radaiFrase(texto) : texto);
 const TITULO = @TITULO@, NOMES = @NOMES@, SEM_REDE = @SEM_REDE@;
 const ESTADOS = {ready:'Pesos prontos', partial:'Pesos incompletos', missing:'Pesos não instalados', checking:'Conferindo os pesos…'};
 const ACEITES = {'neuro-rt':'Li e aceito o termo do plugin NEURO RT.'};
 const itens = {};
 let ocupado = false, entregue = false, geral = null;

 const ler = async caminho => window.RadaiPluginSetup.checked(await fetch(caminho, {cache:'no-store'}));
 const consultas = {
   'neuro-rt': async () => {const d = await ler('/api/plugins/neuro-rt');
     return {estado:d.weights?.state, aceito:d.consent?.installation_accepted === true, politica:d.consent?.policy};},
   'pelve-c19': async () => ({estado:(await ler('/api/setup-offline/pelve/estado')).estado, aceito:true})
 };
 const faltam = () => Object.keys(NOMES).filter(id => itens[id]?.estado !== 'ready');
 function avisar(texto) {e('paAviso').textContent = texto;}
 function errar(erro) {
   const d = erro?.detail;
   avisar('');
   e('paErro').textContent = [typeof d === 'string' ? d : d?.message || 'Não foi possível concluir.', d?.code || (erro?.status ? 'HTTP ' + erro.status : '')]
     .filter(Boolean).map(t).join(' · ');
   e('paErro').hidden = false;
 }
 function atualizar() {
   const compacta = geral?.completa === false;
   const parado = ocupado || entregue || !geral || compacta || !faltam().length;
   e('paBaixar').disabled = e('paSoltar').disabled = parado;
   e('paTransferencia').dataset.busy = String(ocupado);
   if (entregue) avisar(t('Instalação externa iniciada. Acompanhe o PowerShell.'));
   else if (compacta) avisar(t('Disponível na Local Suite completa'));
   else if (geral && !faltam().length) avisar(t('Tudo instalado.'));
 }
 async function conferir() {
   await Promise.all(Object.keys(NOMES).map(async id => {
     const campo = raiz.querySelector('[data-pa-item="' + id + '"]');
     try {
       // O NEURO confere os arquivos em segundo plano depois que o app abre.
       for (let volta = 0; volta < 40; volta++) {
         itens[id] = await consultas[id]();
         campo.textContent = t(ESTADOS[itens[id].estado] || ESTADOS.checking);
         campo.dataset.state = ({ready:'ok', partial:'error'})[itens[id].estado] || '';
         if (itens[id].estado !== 'checking') break;
         await new Promise(r => setTimeout(r, 1500));
       }
     } catch {campo.textContent = t('Não foi possível conferir os pesos.'); campo.dataset.state = 'error';}
   }));
   geral = await ler('/api/patch-adicional');
   entregue = geral.preparando;
 }
 function confirmar(lista) {
   return new Promise(resolver => {
     const fora = document.createElement('div'), caixa = document.createElement('div'), marcas = [];
     let decidido = false;
     fora.className = 'plugin-install'; caixa.className = 'pi-terms'; fora.append(caixa);
     const linha = texto => {const p = document.createElement('p'); p.textContent = texto; caixa.append(p); return p;};
     linha(lista.map(id => t(NOMES[id])).join(' · '));
     for (const id of lista) {
       const {aceito, politica} = itens[id] || {};
       if (aceito || !politica) continue;
       const titulo = document.createElement('h4');
       titulo.textContent = politica.title + ' · ' + politica.version;
       caixa.append(titulo);
       for (const clausula of politica.clauses) linha(t(typeof clausula === 'string' ? clausula : clausula.text));
       const rotulo = document.createElement('label'), marca = document.createElement('input'), dizer = document.createElement('span');
       marca.type = 'checkbox'; marca.dataset.item = id; dizer.textContent = t(ACEITES[id]);
       rotulo.append(marca, dizer); caixa.append(rotulo); marcas.push(marca);
     }
     if (lista.includes('pelve-c19')) {
       const fontes = document.createElement('a');
       fontes.href = '/bibliografia'; fontes.target = '_blank'; fontes.rel = 'noopener'; fontes.textContent = t('Referências e licenças');
       linha(t('Use os modelos de acordo com os termos dos autores.') + ' ').append(fontes);
     }
     linha(t('A suíte fecha durante o preparo, mostra o progresso no PowerShell e reabre ao terminar. O Python existente é reutilizado.'));
     const pe = document.createElement('div'), nao = document.createElement('button'), sim = document.createElement('button');
     pe.className = 'pi-actions'; nao.type = sim.type = 'button'; nao.className = 'ui-bt'; sim.className = 'ui-bt pri'; sim.id = 'paConfirmar';
     nao.textContent = t('Cancelar'); sim.textContent = t('Instalar');
     const rever = () => {sim.disabled = marcas.some(m => !m.checked);};
     marcas.forEach(m => m.addEventListener('change', rever)); rever();
     pe.append(nao, sim); caixa.append(pe);
     const modal = window.uiModal({titulo:t(TITULO), no:fora, largura:720, aoFechar() {if (!decidido) resolver(null);}});
     nao.addEventListener('click', () => modal.fechar());
     sim.addEventListener('click', () => {
       decidido = true; modal.fechar();
       resolver(Object.fromEntries(marcas.map(m => [m.dataset.item, {accepted:true, version:itens[m.dataset.item].politica.version,
         digest:itens[m.dataset.item].politica.digest}])));
     });
   });
 }
 function enviar(arquivo) {
   return new Promise((resolver, rejeitar) => {
     const pedido = new XMLHttpRequest();
     pedido.open('POST', '/api/patch-adicional/upload');
     pedido.responseType = 'json';
     pedido.setRequestHeader('Content-Type', 'application/zip');
     pedido.setRequestHeader('X-Patch-Token', geral.token);
     pedido.upload.addEventListener('progress', ev => avisar(t('Enviando ZIP local…') + ' ' + [ev.loaded, ev.total || arquivo.size].map(n => (n / 1e9).toFixed(1)).join(' / ') + ' GB'));
     pedido.upload.addEventListener('load', () => avisar(t('Conferindo o pacote local…')));
     pedido.addEventListener('load', () => pedido.status >= 200 && pedido.status < 300 ? resolver(pedido.response)
       : rejeitar({status:pedido.status, detail:pedido.response?.detail}));
     pedido.addEventListener('error', () => rejeitar({detail:'O app não respondeu.'}));
     pedido.send(arquivo);
   });
 }
 async function instalar(arquivo) {
   if (ocupado || entregue) return;
   ocupado = true; e('paErro').hidden = true; atualizar(); avisar(t('Conferindo os pesos…'));
   let fonte = null;
   try {
     await conferir();
     if (entregue || !faltam().length) return;
     if (geral.fila?.active) throw {detail:'Encerre os processamentos antes de instalar.'};
     if (!arquivo && geral.envio === false) throw {detail:SEM_REDE};
     fonte = arquivo ? await enviar(arquivo) : null;
     avisar('');
     const lista = faltam().filter(id => !fonte || fonte.itens.includes(id));
     if (!lista.length) return avisar(t('Tudo instalado.'));
     if (lista.some(id => !itens[id]?.estado)) throw {detail:'Não foi possível conferir os pesos.'};
     const espera = Boolean(geral.fila?.pending);
     if (espera && !await new Promise(r => window.uiConfirmar({fala:'patch.fila_esperando', sim:'continuar', titulo:t(TITULO),
       corpo:t('Há itens aguardando na fila. Confirme antes de instalar.'), aoSim:() => r(true), aoNao:() => r(false)}))) return;
     const aceites = await confirmar(lista);
     if (!aceites) return;
     await window.RadaiPluginSetup.checked(await fetch('/api/patch-adicional/instalar', {method:'POST',
       headers:{'Content-Type':'application/json', 'X-Patch-Token':geral.token},
       body:JSON.stringify({fonte:fonte?.fonte, itens:lista, aceites, confirmar_fila:espera})}));
     entregue = true;
   } catch (erro) {errar(erro);} finally {
     if (fonte && !entregue) fetch('/api/patch-adicional/descartar', {method:'POST', headers:{'X-Patch-Token':geral.token}}).catch(() => {});
     ocupado = false; atualizar();
   }
 }
 function escolher(arquivos) {
   if (arquivos.length !== 1 || !/\.zip$/i.test(arquivos[0].name)) return errar({detail:'Escolha um único arquivo ZIP.'});
   instalar(arquivos[0]);
 }
 e('paBaixar').addEventListener('click', () => instalar());
 e('paSoltar').addEventListener('click', () => e('paArquivo').click());
 e('paArquivo').addEventListener('change', ev => {if (ev.target.files.length) escolher(ev.target.files); ev.target.value = '';});
 ['dragover', 'dragleave', 'drop'].forEach(tipo => e('paSoltar').addEventListener(tipo, ev => {
   ev.preventDefault();
   const livre = !e('paSoltar').disabled;
   e('paSoltar').classList.toggle('sobre', tipo === 'dragover' && livre);
   if (tipo === 'drop' && livre) escolher(ev.dataTransfer.files);
 }));
 // A conferência lê os recibos no disco: só começa quando o painel aparece.
 const vigia = new MutationObserver(aoAparecer);
 function aoAparecer() {
   if (raiz.closest('[hidden]')) return;
   vigia.disconnect();
   conferir().then(() => {
     atualizar();
     const r = geral.anterior;
     if (!r || r.ok || !r.error_code || !faltam().length) return;
     e('paErro').textContent = [t('A instalação anterior não terminou. Veja o motivo no registro:'), r.log].filter(Boolean).join(' ');
     e('paErro').hidden = false;
   }).catch(errar);
 }
 atualizar();
 vigia.observe(document.body, {attributes:true, attributeFilter:['hidden'], subtree:true});
 aoAparecer();
})();</script>"""
