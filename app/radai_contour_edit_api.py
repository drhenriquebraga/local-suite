"""HTTP boundary for the host contour editor (opaque tickets, bounded input)."""
import json
from fastapi import Request
from fastapi.responses import JSONResponse, Response, FileResponse
from starlette.concurrency import run_in_threadpool
from radai_leitura_ativa import executar, LeituraCancelada
import radai_contour_edit as core

PREFIX='/api/contour-edit'
MAX_PAYLOAD=512*1024


def montar(app):
    import radai_contour_discovery
    radai_contour_discovery.install(app)
    async def body(request):
        origin=request.headers.get('origin')
        if origin and origin.rstrip('/') != str(request.base_url).rstrip('/'):
            core.fail('INVALID_ORIGIN','Origem da requisição inválida.',403)
        if request.headers.get('sec-fetch-site')=='cross-site':
            core.fail('INVALID_ORIGIN','Origem da requisição inválida.',403)
        data=bytearray()
        async for chunk in request.stream():
            data.extend(chunk)
            if len(data)>MAX_PAYLOAD:
                core.fail('PAYLOAD_LIMIT','Traçado grande demais.',413)
        try:
            result=json.loads(data)
            if not isinstance(result,dict): raise ValueError()
            return result
        except (ValueError,UnicodeDecodeError):
            core.fail('INVALID_INPUT','Solicitação inválida.')

    def error(exc):
        if isinstance(exc,LeituraCancelada):
            return Response(status_code=499)
        if isinstance(exc,core.EditError):
            return JSONResponse({'error':exc.code,'erro':str(exc)},status_code=exc.status)

        import logging
        logging.getLogger(__name__).exception('Contour editor operation failed')
        return JSONResponse({'error':'EDIT_FAILED','erro':'Não foi possível concluir a edição. Confira a geometria e os arquivos de origem.'},status_code=400)

    @app.post(PREFIX+'/open')
    async def open_(request:Request):
        try:
            d=await body(request)
            return await run_in_threadpool(core.open_session,d.get('b'),d.get('source','thumbnail'),d.get('uid'),d.get('rs'))
        except Exception as exc: return error(exc)

    @app.get(PREFIX+'/state')
    def state(s:str):
        try:
            session=core.get_session(s)
            with session.lock: return session.state()
        except Exception as exc: return error(exc)

    @app.get(PREFIX+'/image')
    def image(s:str,plane:str='axial',index:int=0,center:float=None,width:float=None):
        try:
            session=core.get_session(s)
            with session.lock: png=session.image(plane,index,center,width)
            return Response(png,media_type='image/png',headers={'Cache-Control':'no-store'})
        except Exception as exc: return error(exc)

    @app.get(PREFIX+'/volume')
    def volume(s:str):
        from fastapi.responses import StreamingResponse
        try:
            session=core.get_session(s)
            info=session.volume_info()
            headers={'Cache-Control':'no-store','X-Volume':json.dumps(info,separators=(',',':'))}
            return StreamingResponse(session.volume_slices(),media_type='application/octet-stream',headers=headers)
        except Exception as exc: return error(exc)

    @app.get(PREFIX+'/roi-bits')
    def roi_bits(s:str,roi:int):
        try:
            session=core.get_session(s)
            with session.lock: header,bits=session.roi_bits(roi)
            head=json.dumps(header,separators=(',',':')).encode('utf-8')
            return Response(len(head).to_bytes(4,'little')+head+bits,media_type='application/octet-stream',headers={'Cache-Control':'no-store'})
        except Exception as exc: return error(exc)

    @app.get(PREFIX+'/overlay')
    def overlay(s:str,roi:int,plane:str='axial',index:int=0,preview_id:str=None):
        try:
            session=core.get_session(s)
            with session.lock: return session.overlay(roi,plane,index,preview_id)
        except Exception as exc: return error(exc)

    @app.post(PREFIX+'/ai-point')
    @app.post(PREFIX+'/nv-prompt')
    async def nv_prompt(request:Request):
        import asyncio
        import radai_nv_click as nv
        from radai_leitura_ativa import desconexao_do_pedido
        try:
            data=await body(request)
            session=core.get_session(data.get('s'))
            with session.lock:
                session.check(data.get('csrf'),data.get('revision'))
                if data.get('apply') is True: return nv.apply(session,data.get('preview_id'))
            if 'samples' not in data and isinstance(data.get('points'),list):
                labels=data.get('labels',[])
                if len(data['points'])!=len(labels):core.fail('NV_POINT','Pontos inválidos.')
                data['samples']=[dict(plane=str(data.get('plane','')).removeprefix('lps_'),index=data.get('index'),x=p[0],y=p[1],label=l) for p,l in zip(data['points'],labels) if isinstance(p,list) and len(p)==2]
            data['_execution']=core.secrets.token_urlsafe(18)
            import threading
            stop=threading.Event()
            async with desconexao_do_pedido(request) as disconnected:
                job=asyncio.create_task(run_in_threadpool(nv.infer,session,data,stop.is_set))
                try:
                    await asyncio.wait((job,disconnected),return_when=asyncio.FIRST_COMPLETED)
                    if job.done(): return await job
                    stop.set()
                    await run_in_threadpool(nv.release_request,session.id,data['_execution'])
                    await asyncio.gather(job,return_exceptions=True)
                    core.fail('NV_CANCEL','Inferência interrompida.',409)
                finally:
                    if not job.done():
                        stop.set()
                        await run_in_threadpool(nv.release_request,session.id,data['_execution'])
                        await asyncio.gather(job,return_exceptions=True)
        except Exception as exc: return error(exc)

    for path,action in (('/nv-queue','enqueue'),('/nv-queue-state','queue_state'),('/nv-queue-cancel','queue_cancel')):
        def queue_handler(action):
            async def endpoint(request:Request):
                import radai_nv_click as nv
                try:
                    d=await body(request)
                    session=core.get_session(d.get('s'))
                    return await run_in_threadpool(getattr(nv,action),session,d)
                except Exception as exc: return error(exc)
            return endpoint
        app.post(PREFIX+path)(queue_handler(action))

    def mutate(name,d):
        session=core.get_session(d.get('s'))
        with session.lock:
            core.check_preview()
            session.check(d.get('csrf'),d.get('revision'))
            if name.startswith('nv-'):
                import radai_nv_click as nv
                if name=='nv-catalog':
                    data=nv.catalog(session,d.get('lang','en'))
                    if not data.get('error_code'): data['templates']=nv.templates(data['labels'])
                    return data
                if name=='nv-release':
                    session.nv_epoch=getattr(session,"nv_epoch",0)+1
                    nv.close_queue(session.id)
                    session.nv_results={}
                    nv.release(session.id)
                    session.previews={k:p for k,p in session.previews.items() if 'nv' not in p}
                    return {'released':True}
                if name=='nv-apply': return nv.apply(session,d.get('preview_id'),d.get('smooth_mm',0))
            if name=='import':
                if type(d.get('discard',False)) is not bool:core.fail('INVALID_INPUT','Solicitação inválida.')
                return session.import_rs(d.get('rs'),d.get('discard',False))
            if name=='new-roi': return session.new_roi(d.get('name'),d.get('color',[255,80,80]))
            if name=='rename': return session.rename(d.get('roi'),d.get('name'))
            if name=='stroke': return session.stroke(d.get('roi'),d.get('plane'),d.get('index'),d.get('points'),d.get('diameter_mm',5),d.get('operation','brush'))
            if name in ('undo','redo'): return session.history(name=='redo')
            if name=='center': return session.center(d.get('roi'))
            if name=='smooth': return session.smooth(d.get('roi'),d.get('mm'))
            if name=='scene': return session.scene(d.get('known'),d.get('rois'))
            if name=='prepare-roi': return session.prepare_roi(d.get('roi'))
            if name=='interpolate':
                if type(d.get('apply',False)) is not bool:core.fail('INVALID_INPUT','Solicitação inválida.')
                return session.interpolate(d.get('roi'),d.get('plane'),d.get('start'),d.get('end'),d.get('apply',False),d.get('preview_id'))
            if name=='save': return session.save()
            if name=='close':
                core.close_session(session.id)
                return {'closed':True}
            core.fail('INVALID_OPERATION','Operação inválida.')

    def preview(name, data, parar):
        token = core.preview_cancel.set(parar)
        try:
            return mutate(name,data)
        finally:
            core.preview_cancel.reset(token)

    for operation in ('nv-catalog','nv-release','nv-apply','import','new-roi','rename','stroke','smooth','undo','redo','interpolate','center','scene','prepare-roi','save','close'):
        def handler(name):
            async def endpoint(request:Request):
                try:
                    d=await body(request)
                    if name in ('scene','prepare-roi'):
                        return await executar(request,preview,name,d)
                    return await run_in_threadpool(mutate,name,d)
                except Exception as exc: return error(exc)
            endpoint.__name__='contour_edit_'+name.replace('-','_')
            return endpoint
        app.add_api_route(PREFIX+'/'+operation,handler(operation),methods=['POST'])

    @app.get(PREFIX+'/download')
    def download(s:str,file:str):
        try:
            session=core.get_session(s)
            with session.lock: path=session.saved.get(file)
            if path is None or not path.is_file():
                core.fail('FILE_NOT_FOUND','A cópia não está mais disponível.',404)
            return FileResponse(str(path),filename=path.name,media_type='application/dicom',headers={'Cache-Control':'no-store'})
        except Exception as exc: return error(exc)
