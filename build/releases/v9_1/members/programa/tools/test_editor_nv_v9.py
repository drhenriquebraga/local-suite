"""Asymmetric DICOM acquisition, prompt conversion and reversible NV proposals."""
import io
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'app'), str(ROOT/'tools')]
import numpy as np
import pydicom
from PIL import Image
import SimpleITK as sitk
import radai_contour_edit as editor
import radai_nv_click as nv
import radai_patient_view as patient
import radai_viewseg as view
import radai_thumbnail as thumb
from test_editor_mpr_8315 import phantom


class LocalViewer(unittest.TestCase):
    def test_public_phantom_orientation(self):
        for position,dirs in [('HFS',(1,1,1)),('HFP',(-1,-1,1)),('FFS',(-1,1,-1)),('FFP',(1,-1,-1))]:
            with self.subTest(position=position),tempfile.TemporaryDirectory() as tmp:
                folder=Path(tmp)
                uid,paths=phantom(folder,'CT')
                rows,cols=36,44
                direction=np.diag(dirs)
                headers=[]
                for k,p in enumerate(paths):
                    ds=pydicom.dcmread(p)
                    ds.PatientPosition=position
                    ds.ImageOrientationPatient=[float(x) for x in direction[:,:2].T.ravel()]
                    ds.ImagePositionPatient=[11.,-36.,22.+k*2*dirs[2]]
                    bits=np.full((rows,cols),-1000,dtype='<i2')
                    # asymmetric anterior + left marker; the storage order follows the DICOM
                    bits[(3 if dirs[1]==1 else rows-4),(cols-6 if dirs[0]==1 else 5)] = 100+k
                    ds.PixelData=bits.tobytes(); ds.save_as(p)
                    headers.append(dict(iop=ds.ImageOrientationPatient,ipp=ds.ImagePositionPatient,
                        linhas=rows,colunas=cols,pixel_spacing=ds.PixelSpacing,espessura=2,caminho=str(p)))
                session=editor.Session(folder,uid,paths); grid=session.display; index=grid.shape[0]//2
                png=session.image('lps_axial',index,center=0,width=200)
                s=dict(arquivos=headers,modalidade='CT',uid=uid,descricao='PHANTOM')
                img=sitk.GetImageFromArray(session.geo['volume'])
                img.SetOrigin(session.geo['origin']); img.SetSpacing(tuple(session.geo['spacing'][::-1]))
                img.SetDirection(tuple(direction.astype(float).ravel()))
                with patch.object(view,'_serie',return_value=(session.geo['volume'],img,{})):
                    other=view.corte_png(folder,uid,index,'mediastino')[0]
                # Exercise the actual thumbnail endpoint including patient-space coding.
                import radai_pixels_lote
                with patch.object(thumb,'resolver',return_value=(folder,uid)),patch.object(thumb,'_serie_do_bilhete',return_value=s),patch.object(thumb,'etiqueta',return_value='p'+position),patch.object(radai_pixels_lote.pixels,'corte',side_effect=lambda s,i:pydicom.dcmread(paths[i]).pixel_array):
                    preview,info=thumb.png('p'+position,index,'mediastino',lado=512)
                for rendered in (png, other, preview):
                    pix=np.asarray(Image.open(io.BytesIO(rendered)))
                    if pix.ndim==3:pix=pix[:,:,0]
                    y,x=np.unravel_index(pix.argmax(),pix.shape)
                    self.assertGreater(x,pix.shape[1]*.7)
                    self.assertLess(y,pix.shape[0]*.3)
                pts,fg=nv.voxel(session,{"plane":"axial","index":index,"x":(cols-5.5)/cols,"y":3.5/rows,"label":1})
                self.assertEqual(fg,1)
                self.assertGreater(session.geo['volume'][tuple(pts)],0)

    def test_display_rt_polygon_uses_identical_lps_mapping(self):
        for dx,dy in ((1,1),(-1,-1),(-1,1),(1,-1)):
            dz=dx*dy
            image=sitk.Image(44,36,12,sitk.sitkInt16)
            image.SetDirection(tuple(float(a) for a in np.diag([dx,dy,dz]).ravel()))
            grid=patient.image_grid(image)
            z=5
            pts=np.array([[33,4],[37,4],[37,9],[33,9]],dtype=float)
            patient_zyx=np.column_stack((np.full(len(pts),z),pts[:,1]-.5,pts[:,0]-.5))
            native=patient_zyx@grid.matrix.T+grid.offset
            k=int(round(native[0,0]))
            roi={"nome":"marker","cor":[255,0,0],"cortes":{k:[native[:,[2,1]]+.5]}}
            with patch.object(view,'_serie',return_value=(np.zeros((12,36,44)),image,{})),patch.object(view,'_rs_lido',return_value={"rois":[roi]}),patch.object(view,'_arquivo_rs',return_value='qa'),patch.object(view,'_e_o_mapa',return_value=False):
                layers=patient.svg_patient('qa','uid','RS.dcm',z)['estruturas']
            self.assertEqual(layers[0]['d'],view._caminho_svg(pts))

    def test_oblique_sparse_image_and_grid(self):
        angle=np.deg2rad(17);c,s=np.cos(angle),np.sin(angle)
        grid=patient.PatientGrid((20,30,40),(2.,1.2,1.),(3.,-8.,12.),[[1,0,0],[0,c,-s],[0,s,c]])
        v=np.indices(grid.original_shape,dtype=np.float32)
        arr=v[0]*100+v[1]*5+v[2]; k=grid.shape[0]//2
        ax=patient.sample_files(grid,0,k,lambda z:arr[z],arr.shape)
        np.testing.assert_allclose(ax,grid.sample(arr,0,k,order=1,fill=-1024),atol=.001)

    def test_new_roi_identity_undo_redo_and_geometry(self):
        with tempfile.TemporaryDirectory() as tmp:
            uid,paths=phantom(Path(tmp),'CT')
            ss=editor.Session(Path(tmp),uid,paths)
            token='only-current-preview'; index=(4,7,28)
            mask=np.zeros(ss.geo['volume'].shape,bool);mask[3:8,5:12,24:33]=1
            ss.previews[token]=dict(mask=mask,revision=0,roi=0,nv=dict(roi='Liver_ai'),clicks=1)
            self.assertEqual(ss.rois,{})
            self.assertTrue(nv.overlay(ss,token,'lps_axial',0,4)['polygons'])
            state=nv.apply(ss,token);n=state['rois'][0]['id']
            self.assertTrue(ss.mask(n)[index])
            ss.history();self.assertFalse(ss.rois)
            ss.history(True);np.testing.assert_array_equal(ss.mask(n),mask)
            with self.assertRaises(editor.EditError): nv.apply(ss,token)
            ss.save()
            result=pydicom.dcmread(next(iter(ss.saved.values())))
            roi=result.StructureSetROISequence[0]
            self.assertEqual(roi.ROIGenerationAlgorithm,"SEMIAUTOMATIC")
            self.assertIn("VISTA-3D",roi.ROIDescription)
            self.assertEqual(result.ApprovalStatus,"UNAPPROVED")

    def test_accepted_suggestion_gets_free_name_and_optional_smoothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            uid,paths=phantom(Path(tmp),'CT')
            ss=editor.Session(Path(tmp),uid,paths)
            mask=np.zeros(ss.geo['volume'].shape,bool);mask[2:9,4:13,22:35]=1;mask[5,4,22]=0
            def preview(token):
                ss.previews[token]=dict(mask=mask.copy(),revision=ss.revision,roi=0,nv=dict(roi='Liver_ai'),clicks=1)
                return token
            first=nv.apply(ss,preview('a'))
            second=nv.apply(ss,preview('b'),2.0)
            third=nv.apply(ss,preview('c'))
            names=[r['name'] for r in third['rois']]
            self.assertEqual(names,['Liver_ai','Liver_ai (2)','Liver_ai (3)'])
            ids=[r['id'] for r in third['rois']]
            np.testing.assert_array_equal(ss.mask(ids[0]),mask)
            self.assertFalse(np.array_equal(ss.mask(ids[1]),mask))
            self.assertLess(abs(int(ss.mask(ids[1]).sum())-int(mask.sum())),mask.sum()*.25)
            for bad in (-1,10.5,float('nan'),'2',True):
                ss.previews['x']=dict(mask=mask.copy(),revision=ss.revision,roi=0,nv=dict(roi='Liver_ai'),clicks=1)
                with self.assertRaises(editor.EditError): nv.apply(ss,'x',bad)
            ss.history();self.assertEqual([r['name'] for r in ss.state()['rois']],['Liver_ai','Liver_ai (2)'])

    def test_free_name_is_case_insensitive_and_fits_the_limit(self):
        rois={1:dict(name='Heart_ai'),2:dict(name='heart_ai (2)')}
        self.assertEqual(editor.nome_livre(rois,'HEART_AI'),'HEART_AI (3)')
        self.assertEqual(editor.nome_livre(rois,'Lung_ai'),'Lung_ai')
        longo='A'*64
        self.assertEqual(editor.nome_livre({1:dict(name=longo)},longo),'A'*60+' (2)')

    def test_smooth_structure_is_undoable_and_validated(self):
        with tempfile.TemporaryDirectory() as tmp:
            uid,paths=phantom(Path(tmp),'CT')
            ss=editor.Session(Path(tmp),uid,paths)
            mask=np.zeros(ss.geo['volume'].shape,bool);mask[2:9,4:13,22:35]=1;mask[5,4:6,22:24]=0
            ss.previews['t']=dict(mask=mask,revision=0,roi=0,nv=dict(roi='Box'),clicks=1)
            n=nv.apply(ss,'t')['rois'][0]['id']
            before=ss.mask(n).copy()
            ss.smooth(n,3.0)
            self.assertFalse(np.array_equal(ss.mask(n),before))
            ss.history();np.testing.assert_array_equal(ss.mask(n),before)
            for bad in (0,0.0,-2,11,None,'3',float('inf')):
                with self.assertRaises(editor.EditError): ss.smooth(n,bad)
            empty=ss.new_roi('Vazia',[10,200,30])
            number=[r['id'] for r in empty['rois'] if r['name']=='Vazia'][0]
            with self.assertRaises(editor.EditError): ss.smooth(number,2.0)

    def test_native_one_mm_to_model_one_point_five_mm_round_trip(self):
        zz,yy,xx=np.ogrid[:120,:140,:158];center=np.array([57,71,84])
        original=(zz-center[0])**2+(yy-center[1])**2+(xx-center[2])**2<=225
        flip=np.diag([-1.,-1.,1.,1.])
        model,affine,points,step=nv.model_input(original.astype('f4'),(1,1,1),flip,center[None,:])
        recovered=nv.restore_binary(model>=.5,step,original.shape)
        dice=2*(original&recovered).sum()/(original.sum()+recovered.sum())
        native_world=(flip@np.r_[center[::-1],1])[:3]
        click_world=(affine@np.r_[points[0,::-1],1])[:3]
        self.assertLess(np.linalg.norm(native_world-click_world),1.3)
        self.assertGreater(dice,.97)
        self.assertTrue(recovered[tuple(center)])
        print("1 mm -> 1.5 mm -> 1 mm: Dice %.5f; click displacement %.3f mm"%(dice,np.linalg.norm(native_world-click_world)))

    def test_late_model_reply_cannot_write_after_source_or_session_change(self):
        import threading
        from concurrent.futures import ThreadPoolExecutor
        with tempfile.TemporaryDirectory() as tmp:
            uid,paths=phantom(Path(tmp),'CT')
            for change in ('source','cancel','series'):
                session=editor.Session(Path(tmp),uid,paths)
                other=editor.Session(Path(tmp),uid,paths)
                ready,finish=threading.Event(),threading.Event()
                allow=dict(labels=[dict(id=3,key='liver',roi='Liver_ai',name='Liver')])
                def delayed(worker,params):
                    import nibabel as nib
                    result=np.full(nib.load(str(worker.folder/'crop.nii.gz')).shape[::-1],3,dtype=np.uint8)
                    ready.set()
                    self.assertTrue(finish.wait(15))
                    return result,'cpu'
                data=dict(csrf=session.csrf,revision=0,samples=[dict(plane='axial',index=5,x=.5,y=.5,label=1)],label=3,roi=0)
                try:
                    with patch.object(nv,'catalog',return_value=allow),patch.object(nv.Worker,'run',delayed),ThreadPoolExecutor(max_workers=1) as exe:
                        future=exe.submit(nv.infer,session,data)
                        self.assertTrue(ready.wait(15))
                        with session.lock:
                            if change=='source':session.bump()
                            elif change=='cancel':session.nv_epoch=1
                            else:session.closed=True
                        finish.set()
                        with self.assertRaises(editor.EditError) as rejected: future.result(timeout=15)
                        self.assertIn(rejected.exception.code,('STALE_REVISION','NV_CANCEL'))
                        self.assertFalse(session.previews or session.dirty or other.dirty or other.previews)
                finally:
                    finish.set();nv.release(session.id)

    def test_disallow_lesions_in_automatic_identification(self):
        import radai_nv_engine as engine
        self.assertFalse(engine.CLASSES_DE_ENTREGA & engine.CLASSES_DE_ACHADO.keys())

if __name__=='__main__': unittest.main()

