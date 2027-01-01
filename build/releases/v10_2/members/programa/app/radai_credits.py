# -*- coding: utf-8 -*-
import os
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROTA = "/creditos"


def caminho_notice():
    for c in (HERE.parent / "NOTICE", HERE / "NOTICE"):
        if c.is_file():
            return c
    return None


def ler_notice():
    p = caminho_notice()
    if p is None:
        return ""
    try:
        return p.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


try:
    import radai_cover
    _FOLHA = radai_cover.CSS_DOC
except Exception:
    _FOLHA = u"body{background:var(--bg-0,#060d1a);color:var(--text,#e6edf7);font-family:Arial;margin:0;padding:18px}"

_CABECA = u"""<!doctype html><html lang="pt-BR"><head><meta charset="utf-8">
<title>Créditos e licenças · Local Suite</title><style>""" + _FOLHA + u"""
</style></head><body><header class="rc-topo"><a class="rc-marca" href="/" title="Local Suite"><span class="rc-nome">Local <span class="g">Suite</span></span></a><span class="rc-seta">&#8594;</span><span class="rc-tela" data-radai-frase>Créditos e licenças</span><div class="dir"><a class="rc-voltar" href="/">&#8592; Voltar ao menu</a></div></header>
<div class="env">
<div class="rc-capa">
 <span class="rc-chip"><i>§</i> Atribuição</span>
 <h1>Créditos e licenças</h1>
 <p class="rc-frase">Quem reconhece o órgão é software de terceiro. Aqui está quem.</p>
 <div class="rc-risca"></div>
</div>

<div class="cx destaque">
<p><b>Não somos autores dos modelos de segmentação.</b> Quem reconhece um órgão
na tomografia é software de terceiro, listado abaixo com autoria, licença,
versão e a declaração do próprio autor.</p>
<p>A Local Suite integra essas ferramentas; o autor não lhe atribui finalidade médica. O preparador
usa a conexão da estação para obter as dependências nas fontes indicadas.
O <a href="/licencas-ferramentas">catálogo de ferramentas e licenças</a>
identifica a finalidade, os autores e os termos do código e dos pesos de cada componente.</p>
</div>
"""

_RODAPE = u"""<div class="cx"><h2 data-radai-frase>Modo de processamento dedicado</h2>
<a href="https://libraries.dev/voice-ring" rel="noopener noreferrer">Voice Ring · libraries.dev</a> ·
<a href="https://transitions.dev/transitions/thinking-states/" rel="noopener noreferrer">Thinking States · transitions.dev</a></div></div>
<footer class="decl"><span class="m"></span>
<span><b>Ferramenta de apoio. Não validada para uso clínico.</b>
<span data-radai-frase>Toda saída é rascunho sujeito a revisão médica.</span></span></footer>
</body></html>"""

_SEM_NOTICE = u"""<div class="cx falta">
<b>O arquivo NOTICE não foi encontrado nesta instalação.</b><br><br>
Ele carrega a autoria, a licença e a declaração de cada componente de terceiro —
e preservá-lo é <b>condição da Apache-2.0</b>, a licença que nos permite usar o
TotalSegmentator. Sem ele, esta instalação está fora da licença.<br><br>
Avise quem montou o pacote. O arquivo vive na raiz do projeto e deve ser
copiado junto com os módulos.
</div>"""


_CRITERIO = u"""
<h2>Licenças, e o que elas permitem a você</h2>

<div class="cx destaque">
<p>O catálogo registra os termos publicados pelas equipes responsáveis.</p>
<ul>
 <li><b>Buti et al.</b> — estruturas do encéfalo em TC (tronco
 encefálico, quiasma, cerebelo, ventrículos e linha média) — pesos sob
 <b>MIT</b>: uso comercial permitido.</li>
 <li><b>CADS</b>, variante <code>open</code> — <b>CC BY-SA 4.0</b>: comercial,
 com ShareAlike. O ShareAlike não alcança o contorno que sai do modelo;
 alcança peso derivado de <i>fine-tune</i>, que teria de ser redistribuído sob
 a mesma licença.</li>
 <li><b>JHU-MICA</b> — a arquitetura do modelo pélvico tem licença MIT.
 A publicação oficial dos checkpoints não declara licença separada para os pesos.</li>
 <li><b>MuscleMap</b> — pesos sob <b>MIT</b>: uso comercial permitido. É a rede
 de músculos que limita as drenagens da mama.</li>
 <li><b>MOOSE</b> — <b>CC BY 4.0</b>: comercial, sem ShareAlike, e <b>exige
 atribuição</b> — ela está no <code>NOTICE</code> que viaja no pacote.</li>
 <li><b>Cubero et al.</b> — pesos da Task355_CTseg de cabeça e pescoço sob <b>CC BY 4.0</b>.
 A suíte converte a dobra 0 de nnU-Net v1 para v2. <a href="https://doi.org/10.5281/zenodo.17303778" target="_blank" rel="noopener noreferrer">Pesos e mapa de estruturas</a>.</li>
 <li><b>Níveis linfonodais cervicais</b> (Weissmann et al., 2023) —
 <b>CC0-1.0</b>, domínio público.</li>
 <li><b>NV-Segment-CT</b> — pesos sob a <b>NVIDIA Open Model License</b>: uso
 comercial permitido. O cartão do modelo diz que ele é para pesquisa e não
 para uso clínico, e essa frase é do autor, não da licença.</li>
 <li><b>PRV LAD Coronary</b> (Dr. Henrique Braga) — <b>Apache-2.0</b>, sem pesos
 treinados. Add-on do MOOSE que traça o PRV_DA por regras anatômicas sobre as
 câmaras do MOOSE e o pericárdio do TotalSegmentator.
 <a href="https://github.com/drhenriquebraga/prv-lad-coronary" target="_blank" rel="noopener noreferrer">github.com/drhenriquebraga/prv-lad-coronary</a>.</li>
 <li><b>Via óptica e hipófise</b> (Dr. Henrique Braga) — <b>Apache-2.0</b>, sem pesos
 treinados. O modelo do osso da sela é a média de recortes do conjunto de TC do
 TotalSegmentator (<b>CC BY 4.0</b>), sem imagem de pessoa.</li>
 <li><b>TotalSegmentator</b> — código sob Apache-2.0. Consulte os termos
 dos pesos na ficha da tarefa no catálogo.</li>
</ul>
</div>

<div class="cx">
<p>A origem do código e dos pesos fica registrada no preparo. O catálogo
identifica também os pesos para os quais o fornecedor não publicou termos
específicos.</p>
</div>

<h3>O que vem no pacote</h3>
<ul>
 <li><b>TotalSegmentator</b> — Apache-2.0. <b>Embarcado.</b> É ele que reconhece
 os órgãos. Roda com o recorte no corpo (a opção <code>body_seg</code> da
 biblioteca): um modelo grosseiro, a 6 mm, localiza o corpo, e a tarefa roda só
 dentro dele, na resolução dela. A estatística de uso que a biblioteca envia de
 fábrica fica desligada. Preservar o aviso de copyright e o NOTICE é condição
 da licença, e os dois empacotadores abortam se faltarem. A partir da versão
 8.7, nos pacotes montados e também na instalação direta, os checkpoints dele
 saem sem o estado do
 otimizador, que só serve ao treino — os pesos da rede ficam idênticos byte a
 byte —, e o NOTICE declara a modificação.</li>
 <li><b>Tarefas de achado do TotalSegmentator</b> — nódulos pulmonares
 (<code>lung_nodules</code>), lesões hepáticas na TC (<code>liver_lesions</code>) e na RM
 (<code>liver_lesions_mr</code>). O operador pode pedir a tarefa no PERSONALIZADO ou por protocolo de estudo.
 Escolher um protocolo próprio da estação que inclua lesão hepática exige declaração a cada envio à fila.
 Em toda TC de tórax, a busca de nódulos roda no AUTO, no Vigia e nos protocolos de tórax. No PERSONALIZADO, o operador pode tirá-la.
 Na RM abdominal, o Vigia e o «Rodar agora» acrescentam a pesquisa de lesões hepáticas quando a base identifica fígado.
 Nódulos na TC e lesões hepáticas na RM entram no destino escolhido quando há resultado. Outros achados solicitados e comparadores selecionados identificam sua origem no RTSTRUCT.</li>

 <li><b>O derrame pleural e pericárdico é anatomia do tórax</b>
 (<code>pleural_pericard_effusion</code>) neste pacote: roda no
 AUTO com o tórax identificado, nasce ligado no PERSONALIZADO da TC, e o
 derrame pode sair como ROI no FULL ou por seleção explícita no PERSONALIZADO. No STUDY do AUTO, o
 pericárdico vai dentro do coração de radioterapia (<code>Heart_ai</code>), e
 os pulmões saem sem o pleural — desenhar não é afirmar.<br>
 Referência do modelo de derrame: <a href="https://doi.org/10.1097/RLI.0000000000000869"
 target="_blank" rel="noopener">doi:10.1097/RLI.0000000000000869</a></li>
 <li><b>A porta da suíte</b> — a tela de entrada, no navegador — leva a
 biblioteca de animação <b>Motion</b> (MIT), com as dependências dela (MIT e
 0BSD), e a fonte <b>Anton</b> (SIL Open Font License 1.1).
 <b>Embarcadas</b>, com o texto de cada licença no NOTICE.</li>
 <li><b>PyTorch, nnU-Net, SimpleITK, pydicom, rt_utils, FastAPI</b> e as demais
 bibliotecas que o pacote fixa — licenças permissivas (BSD, Apache-2.0, MIT, e
 a da matplotlib, derivada da licença do Python). <b>Embarcados.</b> A lista
 completa, com a versão e o endereço de cada licença, é a do NOTICE, logo
 abaixo.</li>
 <li><b>NV-Segment-CT (NVIDIA)</b> — <b>embarcado</b>, 832 MB. Código
 Apache-2.0 (a inferência vem do bundle MONAI), <b>pesos</b> sob a
 <b>NVIDIA Open Model License</b>, que <b>permite uso comercial</b>. O caveat
 clínico não sai junto com o comercial: o cartão do modelo diz <i>for
 research purposes and not for clinical usage</i>, e ler "comercialmente
 usável" como "liberado para rotina" é a leitura que esta linha impede. A
 licença íntegra viaja na pasta do modelo.</li>
 <li><b>CADS — variante <code>open</code>, tarefa 556</b> — <b>embarcado</b>,
 413 MB. Código Apache-2.0, <b>pesos</b> sob <b>CC BY-SA 4.0</b>: permite uso
 comercial, com ShareAlike. É a variante <code>open</code> de propósito — a
 <code>reference</code> tem licença customizada cujo texto não está publicado,
 e a <code>research</code> é CC BY-NC-SA. No protocolo Próstata, a CADS 556
 fornece as vesículas seminais na caixa da pelve. O comparador da CADS continua disponível separadamente.</li>
 <li><b>MOOSE (ENHANCE.PET)</b> — os dois modelos de comparação somam 305 MB.
 Código Apache-2.0, <b>pesos</b> sob <b>CC BY 4.0</b>: uso comercial
 permitido, sem ShareAlike, e <b>exige atribuição</b>. Câmaras cardíacas e
 composição corporal, em arquivo próprio: o protocolo de delineamento do grupo
 é de medicina nuclear. O Dataset444 é independente e complementa a porção
 posterior das costelas no STUDY. O arquivo de download tem 459.952.870 bytes.</li>
 <li><b>JHU-MICA</b> — modelo pélvico em duas etapas para TC masculina.
 O preparador busca os arquivos na release oficial. O texto da licença MIT
 da arquitetura acompanha a instalação em <code>data/LICENCA-JHU-MICA.txt</code>.
 A release dos checkpoints não especifica uma licença própria para os pesos.</li>
 <li><b>MuscleMap 1.4</b> (McKay, Weber, Wesselink e colaboradores,
 <a href="https://doi.org/10.3390/jimaging10110262" target="_blank" rel="noopener">J Imaging 2024;10(11):262</a>) —
 rede de músculos do corpo inteiro, <a href="https://zenodo.org/records/21929873" target="_blank" rel="noopener">publicada no Zenodo</a>.
 Código e pesos sob <b>MIT</b>. O texto da licença acompanha a instalação em <code>data/LICENCA-MUSCLEMAP.txt</code>.
 Ela só roda quando uma drenagem da mama é pedida, e os músculos limitam os níveis.</li>
 <li><b>Drenagens pélvicas, pacote à parte</b> — cinco redes, nos arquivos originais dos autores.
 <a href="https://doi.org/10.5281/zenodo.19889617" target="_blank" rel="noopener">Cervix-Cancer-CBCT-Segmentator</a>
 (Simon e Han, Université de Rennes) e
 <a href="https://doi.org/10.5281/zenodo.7839889" target="_blank" rel="noopener">Total lymph node segmentation</a>
 (Choi et al.): <b>pesos</b> sob <b>CC BY 4.0</b>, que <b>exige atribuição</b>.
 <a href="https://github.com/TJ-MedRT/UMTVSeg" target="_blank" rel="noopener">UMTVSeg</a> (Xu et al.): código MIT, pesos
 publicados sem licença declarada. <a href="https://draw.chavi.ai/models/" target="_blank" rel="noopener">DRAW 720 e 722</a>
 (Tata Medical Center, IIT Kharagpur, iniciativa CHAVI): Apache-2.0 no catálogo dos autores, sem licença no repositório dos
 arquivos.</li>
 <li><b>Níveis linfonodais de cabeça e pescoço (Weissmann et al., 2023)</b> —
 <b>embarcado</b>, 1,22 GB. <b>CC0-1.0</b>, domínio público: código e pesos, a
 licença mais permissiva deste pacote — não exige sequer a atribuição, que
 damos assim mesmo. O modelo foi treinado pelo consenso de Grégoire et al.
 2014 (a atualização de 2013), e os vinte níveis saem com os nomes desse
 consenso (<code>Lvl_Ia</code> a <code>Lvl_VIII_R</code>), pelo mapa entre o
 rótulo do modelo e o nível que os autores publicaram com os pesos — fixado
 para aquela versão dos pesos; com outra versão, voltam os nomes neutros
 (<code>LNL01</code> a <code>LNL20</code>). No AUTO de cabeça e pescoço e nos perfis Simples e Avançado, os níveis de Ia a VIIb saem individualmente como CONTROL para revisão médica.</li>
 <li><b>Cubero et al.</b> — a Task355_CTseg fornece as parótidas do STUDY de cabeça e pescoço.
 A suíte separa os lados, suaviza cada glândula e recorta as interseções com os ossos já segmentados.</li>
 <li><b>Buti et al. — estruturas do encéfalo em TC</b> — <b>embarcado</b>,
 124 MB. <b>Pesos</b> sob <b>MIT</b>: uso comercial permitido. Treinado em TC
 do conjunto GLIS-RT (The Cancer Imaging Archive). O tronco encefálico e o
 quiasma entram no conjunto completo e no entregue; o cerebelo, os
 ventrículos e a linha média, só no conjunto completo. O encéfalo e os nervos
 ópticos continuam os do TotalSegmentator.</li>
</ul>
<p class="sub">Os pesos de terceiro que não vêm do PyPI — NV-Segment-CT,
CADS, MOOSE, os níveis cervicais e o encéfalo em TC — o preparador baixa da
origem de cada um,
percorrendo o registro de modelos do próprio programa. Um modelo novo entra ali,
e não numa lista escrita à mão. Os pesos do TotalSegmentator, desde a v8.2,
o preparador também baixa por conta própria, dos endereços que a
biblioteca fixada monta, e confere o tamanho, o CRC e — onde a origem o
publica — o SHA-256 de cada arquivo antes de extrair. Nos pacotes montados
e na instalação direta, os checkpoints dos níveis cervicais, do encéfalo em
TC, do MOOSE e do CADS também saem sem o estado do otimizador, com cerca de
metade do tamanho de cada checkpoint e a rede idêntica byte a byte, e o
NOTICE declara a modificação de cada um. Os três motores de
comparação só rodam quando pedidos, na comparação de modelos do PERSONALIZADO
do «Rodar agora», e só em TC; o Vigia não os roda. Os níveis cervicais rodam
no AUTO quando o pescoço é detectado e no PERSONALIZADO quando pedidos.
A chave de suavização controla o acabamento das estruturas selecionadas.</p>

<h3>O que NÃO vem, e por quê</h3>
<ul>
 <li><b>nnInteractive (DKFZ)</b> — pesos sob <b>CC BY-NC-SA 4.0</b>, não
 comercial e ShareAlike. <b>Fica fora do pacote</b>: o preparador não o baixa,
 nenhuma tela o chama, e o programa recusa rodá-lo, porque não há entrada dele
 no registro de modelos.</li>
 <li><b>Models Genesis (ASU)</b> — licença própria da universidade, <b>não
 comercial</b>. Fica fora, e hoje nem é usado.</li>
 <li><b>Seleção das tarefas.</b> <span data-radai-frase>No AUTO, a anatomia da série define as tarefas. No PERSONALIZADO, o operador escolhe o protocolo e as tarefas.</span> A busca de nódulos roda em toda TC de tórax no AUTO, no Vigia e nos protocolos de tórax. O complemento hepático
 da RM abdominal inclui lesões quando a base encontra fígado. O registro guarda as tarefas executadas.
 Os cistos renais e o derrame fazem parte da anatomia. O modelo desenha os cistos com o rótulo dele
 para o rim não contar o cisto como parênquima. O derrame é descontado dos pulmões. Desenhar não é afirmar.</li>

 <li><b>Modelo que diga o que o achado É.</b> Nenhum componente deste pacote
 devolve probabilidade de malignidade ou classe diagnóstica, e não há onde
 escrever isso: o que sai é contorno, com o rótulo do próprio modelo e
 <code>UNAPPROVED</code>. Medir tamanho, distância e densidade é quantificar;
 dizer o que aquilo é, não. Ver os termos de uso.</li>
 <li><b>Qualquer API hospedada.</b> Nenhuma imagem vai para servidor externo:
 a inferência do NV-Segment-CT roda dos pesos locais, e há teste na bateria
 que quebra se alguém acrescentar um envio.</li>
</ul>

<h3>Referências visuais do processamento dedicado</h3>
<p>O anel de processamento da Local Suite tem como referência visual o <b>voice-ring</b>.
As mensagens animadas de progresso seguem a referência <b>Thinking States</b> do
transitions.dev. A Suite desenha o anel localmente e apresenta o progresso da fila.</p>

<h3>A atribuição completa, como o NOTICE a declara</h3>
"""


def chave_do_texto():
    p = caminho_notice()
    estado = None
    if p is not None:
        try:
            st = os.stat(str(p))
            estado = (str(p), st.st_size, st.st_mtime_ns)
        except OSError:
            estado = (str(p), None, None)
    return (_CABECA, _CRITERIO, _SEM_NOTICE, _RODAPE, ler_notice,
            caminho_notice, estado)


def conteudo():
    txt = ler_notice()
    if not txt:
        return _CRITERIO + _SEM_NOTICE
    seguro = txt.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return _CRITERIO + u"<pre>" + seguro + u"</pre>"


def pagina():

    return _CABECA + conteudo() + _RODAPE


def montar(app):
    from fastapi.responses import RedirectResponse

    @app.get(ROTA, include_in_schema=False)
    def _tela():
        return RedirectResponse("/licencas-ferramentas#creditos", status_code=307)

    return app
