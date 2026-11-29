"""Measure the shipped VISTA worker on synthetic CT, offline, with no DICOM identifiers."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model",type=Path, help="Diretório do NV-Segment-CT instalado")
    parser.add_argument("--cpu",action="store_true")
    args=parser.parse_args()
    import nibabel as nib
    import numpy as np
    root=Path(__file__).resolve().parents[1]
    app=root/"app" if (root/"app").is_dir() else root
    sys.path.insert(0,str(app))
    import radai_models
    bundle=(args.model or radai_models.pasta_do_modelo("nv_segment_ct")).resolve()
    if not (bundle/"models"/"model.pt").is_file(): parser.error("NV-Segment-CT indisponível")
    sphere=((np.indices((128,128,128))-64)**2).sum(axis=0)<=100
    image=np.full(sphere.shape,-1000,dtype=np.float32);image[sphere]=70
    rows=[]
    with tempfile.TemporaryDirectory() as folder:
        nib.save(nib.Nifti1Image(image,np.diag([1.5,1.5,1.5,1])),str(Path(folder)/"crop.nii.gz"))
        child=subprocess.Popen([sys.executable,"-B","-u",str(app/"radai_nv_click_worker.py"),str(bundle),folder],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,env=dict(os.environ,RADAI_NV_CPU="1" if args.cpu else "0"))
        try:
            for points,labels in [([[64,64,64]],[1]),([[64,64,64],[75,64,64]],[1,0])]:
                # A fabricated sphere has no anatomical class; exercise the point head.
                start=time.monotonic()
                print(json.dumps({"input":{"points":points,"point_labels":labels}}),file=child.stdin,flush=True)
                reply=json.loads(child.stdout.readline())
                if not reply.get("ok"): raise RuntimeError(reply.get("error"))
                prediction=np.load(Path(folder)/"result.npy",allow_pickle=False)
                bits=(prediction!=0)&(prediction!=255)
                rows.append({"clicks":len(points),"device":reply['device'],"seconds":round(time.monotonic()-start,3),
                             "voxels":int(bits.sum()),"dice":float(2*(bits&sphere).sum()/(bits.sum()+sphere.sum()))})
        finally:
            child.stdin.close()
            if child.poll() is None:
                child.terminate()
            child.wait()
    print(json.dumps({"schema":"local-suite-nv-click/1","synthetic":True,"shape":[128]*3,"measurements":rows}))
    return 0

if __name__=="__main__":raise SystemExit(main())

