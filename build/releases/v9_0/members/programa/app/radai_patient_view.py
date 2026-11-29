"""Presentation geometry shared with the contour editor, independent of storage order."""
import numpy as np
from radai_mpr_geometry import PatientGrid


def image_grid(img):
    return PatientGrid(img.GetSize()[::-1],img.GetSpacing()[::-1],img.GetOrigin(),img.GetDirection())


def dicom_grid(series):
    files=series.get("arquivos",())
    if not files: return None
    first=files[0]
    try:
        u,v=np.asarray(first["iop"],float).reshape(2,3)
        ori=np.column_stack((u,v,np.cross(u,v)))
        origin=np.asarray(first["ipp"],float)
        spacing=np.asarray(first["pixel_spacing"],float)
        if origin.shape!=(3,) or spacing.shape!=(2,) or not np.allclose(ori.T@ori,np.eye(3),atol=1.e-4): return None
        dz=first.get("espessura") or 1
        if len(files)>1:
            step=(np.array(files[-1]["ipp"],float)-origin)/(len(files)-1)
            dz=float(step@ori[:,2])
            if abs(dz)<1.e-5 or not np.allclose(step,ori[:,2]*dz,atol=.02): return None
            # An irregular old series still displays the acquired slice.
            mid=len(files)//2
            if not np.allclose(np.asarray(files[mid]["ipp"],float),origin+mid*step,atol=.1): return None
            if dz<0: ori[:,2]*=-1
        if not np.all(np.isfinite(spacing)) or min(spacing)<=0: return None
        grid=PatientGrid((len(files),int(first["linhas"]),int(first["colunas"])),(abs(dz),*spacing),origin,ori)
        axis=2-int(np.argmax(abs(ori[:,2])))
        return grid,axis
    except (KeyError,TypeError,ValueError,np.linalg.LinAlgError):
        return None


def plane_coordinates(grid,axis,index):
    others=[i for i in range(3) if i!=axis]
    y,x=np.ogrid[:grid.shape[others[0]],:grid.shape[others[1]]]
    offset=grid.offset+grid.matrix[:,axis]*index
    return [offset[i]+grid.matrix[i,others[0]]*y+grid.matrix[i,others[1]]*x for i in range(3)]


def sample_files(grid,axis,index,reader,shape,frame_fill=-1024):
    """Fetch only source frames intersecting this plane, including oblique interpolation."""
    coords=plane_coordinates(grid,axis,index)
    nz,ny,nx=shape
    iz,iy,ix=coords
    if grid.axes is not None and grid.axes[axis]==0:
        z=int(round(float(iz[0,0])))
        arr=np.asarray(reader(z))
        raw=arr[np.rint(iy).astype(int),np.rint(ix).astype(int)]
    else:
        from scipy.ndimage import map_coordinates
        lo=np.floor(iz).astype(int)
        frac=iz-lo
        raw=np.zeros(iz.shape,np.float32)
        for zs,weights in ((lo,1-frac),(lo+1,frac)):
            valid=weights>1.e-7
            for z in np.unique(zs[valid]):
                use=(zs==z)&valid
                values=frame_fill if z<0 or z>=nz else map_coordinates(
                    np.asarray(reader(int(z)),dtype=np.float32),[iy[use],ix[use]],order=1,
                    mode='grid-constant',cval=frame_fill,prefilter=False)
                raw[use]+=values*weights[use]
    return raw[::-1] if axis else raw


def svg_patient(pasta,uid,rs,cut,parar=None):
    import radai_viewseg as view
    from radai_dicom import verificar_leitura
    verificar_leitura(parar)
    ct,img,geo=view._serie(pasta,uid)
    grid=image_grid(img)
    k=min(max(int(cut),0),grid.shape[0]-1)
    ismap=view._e_o_mapa(pasta,uid,rs)
    if ismap:
        sparse=view._mapa_lido(pasta,uid)
        rois=sparse.info.values()
    else:
        path=view._arquivo_rs(pasta,uid,rs)
        if not path: return {"rs":rs,"corte":k,"estruturas":[]}
        rois=view._rs_lido(path,geo)["rois"]
    cardinal=grid.axes is not None and grid.axes[0]==0
    if cardinal:
        native=int(round(grid.matrix[0,0]*k+grid.offset[0]))
    else:
        coords=plane_coordinates(grid,0,k)
        z,y,x=[np.rint(v).astype(int) for v in coords]
        valid=(z>=0)&(z<ct.shape[0])&(y>=0)&(y<ct.shape[1])&(x>=0)&(x<ct.shape[2])
        indices=np.unique(z[valid])
    out=[]
    for r in rois:
        verificar_leitura(parar)
        if cardinal and native not in r['cortes']: continue
        if cardinal and not ismap:
            paths=[]
            for pts in r['cortes'][native]:
                raw=np.column_stack((np.full(len(pts),native),pts[:,1]-.5,pts[:,0]-.5))
                display=(raw-grid.offset)@grid.inverse.T
                paths.append(view._caminho_svg(display[:,[2,1]]+.5))
            path=' '.join(paths)
        elif cardinal:
            oy,ox,v=sparse.fatias[r["chave"]][native]
            bitmap=np.zeros(ct.shape[1:],bool)
            bitmap[oy:oy+v.shape[0],ox:ox+v.shape[1]]=v==r["indice"]
            zz,yy,xx=plane_coordinates(grid,0,k)
            path=view.bordas_svg(bitmap[np.rint(yy).astype(int),np.rint(xx).astype(int)])
        else:
            bitmap=np.zeros(z.shape,bool)
            for j in indices:
                verificar_leitura(parar)
                if j not in r['cortes']: continue
                use=valid&(z==j)
                if ismap:
                    oy,ox,v=sparse.fatias[r['chave']][j]
                    use&=(y>=oy)&(y<oy+v.shape[0])&(x>=ox)&(x<ox+v.shape[1])
                    bitmap[use]=v[y[use]-oy,x[use]-ox]==r['indice']
                else:
                    native_mask=np.zeros(ct.shape[1:],bool)
                    for pts in r['cortes'][j]:
                        native_mask^=view._mascara_do_poligono(pts.tolist(),*native_mask.shape)
                    bitmap[use]=native_mask[y[use],x[use]]
            path=view.bordas_svg(bitmap)
        if path: out.append({"n":r["nome"],"c":r["cor"],"d":path})
    return {"rs":rs,"corte":k,"estruturas":out}

