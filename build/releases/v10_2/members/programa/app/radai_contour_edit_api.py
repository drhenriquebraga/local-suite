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
    def same_origin(request):
        origin=request.headers.get('origin')
        if origin and origin.rstrip('/') != str(request.base_url).rstrip('/'):
            core.fail('INVALID_ORIGIN','Origem da requisição inválida.',403)
        if request.headers.get('sec-fetch-site')=='cross-site':
            core.fail('INVALID_ORIGIN','Origem da requisição inválida.',403)

    async def body(request,limit=MAX_PAYLOAD):
        same_origin(request)
        data=bytearray()
        async for chunk in request.stream():
            data.extend(chunk)
            if len(data)>limit:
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
            return await run_in_threadpool(core.open_session,d.get('b'),d.get('source','thumbnail'),d.get('uid'),d.get('rs'),d.get('drafts'))
        except Exception as exc: return error(exc)

    @app.get(PREFIX+'/state')
    def state(s:str):
        try:
            session=core.get_session(s,'state')
            with session.lock: return session.state()
        except Exception as exc: return error(exc)

    @app.get(PREFIX+'/image')
    def image(s:str,plane:str='axial',index:int=0,center:float=None,width:float=None):
        try:
            session=core.get_session(s,'image')
            with session.lock: png=session.image(plane,index,center,width)
            return Response(png,media_type='image/png',headers={'Cache-Control':'no-store'})
        except Exception as exc: return error(exc)

    @app.get(PREFIX+'/volume')
    def volume(s:str):
        from fastapi.responses import StreamingResponse
        try:
            session=core.get_session(s,'volume')
            info=session.volume_info()
            headers={'Cache-Control':'no-store','X-Volume':json.dumps(info,separators=(',',':'))}
            return StreamingResponse(session.volume_slices(),media_type='application/octet-stream',headers=headers)
        except Exception as exc: return error(exc)

    @app.get(PREFIX+'/roi-bits')
    def roi_bits(s:str,roi:int,compare:bool=False):
        try:
            session=core.get_session(s,'roi-bits')
            with session.lock: header,bits=session.compared(compare).roi_bits(roi)
            head=json.dumps(header,separators=(',',':')).encode('utf-8')
            return Response(len(head).to_bytes(4,'little')+head+bits,media_type='application/octet-stream',headers={'Cache-Control':'no-store'})
        except Exception as exc: return error(exc)

    @app.get(PREFIX+'/overlay')
    def overlay(s:str,roi:int,plane:str='axial',index:int=0,preview_id:str=None,compare:bool=False):
        try:
            session=core.get_session(s,'overlay')
            with session.lock: return session.compared(compare).overlay(roi,plane,index,preview_id)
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
                data['_epoch']=getattr(session,'nv_epoch',0)
            if 'samples' not in data and isinstance(data.get('points'),list):
                labels=data.get('labels',[])
                if len(data['points'])!=len(labels):core.fail('NV_POINT','Pontos inválidos.')
                data['samples']=[dict(plane=str(data.get('plane','')).removeprefix('lps_'),index=data.get('index'),x=p[0],y=p[1],label=l) for p,l in zip(data['points'],labels) if isinstance(p,list) and len(p)==2]
            data['_execution']=core.secrets.token_urlsafe(18)
            import threading
            stop=threading.Event();page=getattr(session,'page',1);kept=False
            async with desconexao_do_pedido(request) as disconnected:
                job=asyncio.create_task(run_in_threadpool(nv.infer,session,data,stop.is_set))
                nv.follow(session,job)
                try:
                    await asyncio.wait((job,disconnected),return_when=asyncio.FIRST_COMPLETED)
                    if not disconnected.done(): return await job
                    kept=await nv.page_left(session,page)
                    if kept: return Response(status_code=499)
                    core.fail('NV_CANCEL','Inferência interrompida.',409)
                finally:
                    if not kept and (not job.done() or disconnected.done()):
                        stop.set()
                        await run_in_threadpool(nv.cancel_manual,session,data['_execution'])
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

    @app.post(PREFIX+'/leave')
    async def leave(request:Request):
        try:
            d=await body(request)
            await run_in_threadpool(core.leave,d.get('s'),d.get('csrf'),d.get('page'),d.get('screen'))
            return {'left':True}
        except Exception as exc: return error(exc)

    @app.post(PREFIX+'/attach')
    async def attach(request:Request):
        try:
            d=await body(request)
            return await run_in_threadpool(core.attach,d.get('ids'),d.get('reload',False))
        except Exception as exc: return error(exc)

    def mutate(name,d):
        session=core.get_session(d.get('s'),name)
        with session.lock:
            core.check_preview()
            session.check(d.get('csrf'),d.get('revision'))
            session.stopped=()
            if name=='lock': return session.lock_roi(d.get('roi'),d.get('locked'))
            if name.startswith('nv-'):
                import radai_nv_click as nv
                if name=='nv-catalog':
                    data=nv.catalog(session,d.get('lang','en'))
                    if not data.get('error_code'): data.update(templates=nv.templates(data['labels']),device=nv.station_device())
                    return data
                if name=='nv-release':
                    nv.invalidate(session)
                    return {'released':True}
                if name=='nv-apply': return nv.apply(session,d.get('preview_id'),d.get('smooth_mm',0))
            if name=='import':
                if type(d.get('discard',False)) is not bool:core.fail('INVALID_INPUT','Solicitação inválida.')
                return session.import_rs(d.get('rs'),d.get('discard',False))
            if name=='new-roi': return session.new_roi(d.get('name'),d.get('color',[255,80,80]))
            if name=='rename': return session.rename(d.get('roi'),d.get('name'))
            if name=='recolor': return session.recolor(d.get('roi'),d.get('color'))
            if name=='stroke': return session.stroke(d.get('roi'),d.get('plane'),d.get('index'),d.get('points'),d.get('diameter_mm',5),d.get('operation','brush'))
            if name=='compare': return session.compare(d.get('rs'))
            if name=='pull': return session.pull(d.get('roi'),d.get('plane'),d.get('index'),d.get('start'),d.get('end'),d.get('radius_mm',15),d.get('reach_mm',15))
            if name=='copy-slice': return session.copy_slice(d.get('roi'),d.get('plane'),d.get('index'),d.get('step'),d.get('mode'))
            if name in ('undo','redo'): return session.history(name=='redo')
            if name=='center': return session.center(d.get('roi'))
            if name=='smooth': return session.smooth(d.get('roi'),d.get('mm'))
            if name=='to-code': return session.to_code(d.get('roi'))
            if name=='scene': return session.scene(d.get('known'),d.get('rois'),d.get('studio'))
            if name=='cardiac-study':

                return Response(json.dumps(session.cardiac_study(),separators=(',',':')),media_type='application/json')
            if name=='prepare-roi': return session.prepare_roi(d.get('roi'))
            if name=='nodes': return session.nodes()
            if name=='interpolate':
                if type(d.get('apply',False)) is not bool:core.fail('INVALID_INPUT','Solicitação inválida.')
                return session.interpolate(d.get('roi'),d.get('plane'),d.get('start'),d.get('end'),d.get('apply',False),d.get('preview_id'))
            if name=='save':
                rois=d.get('rois')
                if rois is not None and (not isinstance(rois,list) or len(rois)>4096 or any(type(r) is not int for r in rois)):
                    core.fail('INVALID_INPUT','Solicitação inválida.')
                receipt=session.save(rois)
                core.list_in_archive(session,receipt)
                return receipt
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

    for operation in ('nv-catalog','nv-release','nv-apply','import','compare','new-roi','rename','recolor','lock','stroke','pull','copy-slice','smooth','to-code','undo','redo','interpolate','center','scene','cardiac-study','prepare-roi','nodes','save','close'):
        def handler(name):
            async def endpoint(request:Request):
                try:
                    d=await body(request)
                    if name in ('scene','cardiac-study','prepare-roi'):
                        return await executar(request,preview,name,d)
                    return await run_in_threadpool(mutate,name,d)
                except Exception as exc: return error(exc)
            endpoint.__name__='contour_edit_'+name.replace('-','_')
            return endpoint
        app.add_api_route(PREFIX+'/'+operation,handler(operation),methods=['POST'])

    @app.post(PREFIX+'/copilot')
    async def copilot(request:Request):
        import radai_copiloto
        try:
            d=await body(request)
            return await executar(request,radai_copiloto.medir,core.get_session(d.get('s')),d)
        except Exception as exc: return error(exc)

    @app.get(PREFIX+'/download')
    def download(s:str,file:str):
        try:
            session=core.get_session(s)
            with session.lock: path=session.saved.get(file)
            if path is None or not path.is_file():
                core.fail('FILE_NOT_FOUND','A cópia não está mais disponível.',404)
            return FileResponse(str(path),filename=path.name,media_type='application/dicom',headers={'Cache-Control':'no-store'})
        except Exception as exc: return error(exc)

    import radai_estudo
    radai_estudo.montar(app,body,same_origin,error)
