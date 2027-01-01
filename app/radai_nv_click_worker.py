"""Per-editor, local-only VISTA worker. A single MONAI evaluator owns the checkpoint."""
import contextlib
import json
import os
from pathlib import Path
import sys


def watch_parent():
    if os.name!="nt": return
    import ctypes
    import threading
    from ctypes import wintypes
    kernel=ctypes.WinDLL("kernel32",use_last_error=True)
    kernel.OpenProcess.argtypes=[wintypes.DWORD,wintypes.BOOL,wintypes.DWORD]
    kernel.OpenProcess.restype=wintypes.HANDLE
    kernel.WaitForSingleObject.argtypes=[wintypes.HANDLE,wintypes.DWORD]
    kernel.WaitForSingleObject.restype=wintypes.DWORD
    handle=kernel.OpenProcess(0x00100000,False,os.getppid())
    if handle:
        def wait():
            if kernel.WaitForSingleObject(handle,0xffffffff)==0: os._exit(0)
        threading.Thread(target=wait,daemon=True).start()


def serve(bundle, folder):
    import nibabel as nib
    import numpy as np
    import torch
    from monai.bundle import ConfigParser
    from monai.utils import set_determinism
    set_determinism(seed=123)
    from monai.data import Dataset, ThreadDataLoader

    sys.path.insert(0, str(bundle))
    os.chdir(folder)
    parser = ConfigParser()
    parser.read_config(str(bundle / "configs/inference.json"))
    parser["bundle_root"] = bundle.as_posix()
    parser["output_dir"] = folder.as_posix()
    parser["separate_folder"] = False
    parser["postprocessing"]["transforms"] = [t for t in parser["postprocessing"]["transforms"] if t.get("_target_")!="SaveImaged"]
    free = [] if os.environ.get("RADAI_NV_CPU") == "1" else [
        (torch.cuda.mem_get_info(i)[0],i) for i in range(torch.cuda.device_count())]
    available, device_idx=max(free,default=(0,0))
    device_name="cuda:%d"%device_idx if available>=3*1024**3 else "cpu"
    parser["device"]="$torch.device(%r)"%device_name

    evaluator = parser.get_parsed_content("evaluator")
    evaluator.amp = evaluator.device.type == "cuda"
    parser.get_parsed_content("checkpointloader")(evaluator)
    transform = parser.get_parsed_content("preprocessing")
    print(json.dumps({"ready": True, "device": evaluator.device.type}), file=wire, flush=True)
    for line in sys.stdin:
        try:
            request = json.loads(line)
            source = str(folder / "crop.nii.gz")
            params = dict(request["input"], image=source)
            evaluator.data_loader = ThreadDataLoader(Dataset([params], transform), batch_size=1, num_workers=0)
            with torch.inference_mode():
                evaluator.run()
            pred = evaluator.state.output[0]["pred"]
            ref = nib.load(source)
            labels = pred.detach().cpu().numpy()[0]
            if labels.shape != ref.shape or not np.allclose(pred.affine.detach().cpu().numpy(), ref.affine, atol=.01):
                raise ValueError("invalid model output geometry")
            if not np.isfinite(labels).all():
                raise ValueError("invalid model output values")
            np.save(folder / "result.npy", np.asarray(labels, dtype=np.uint8))
            reply = {"ok": True, "device":evaluator.device.type}
            evaluator.state.output = evaluator.state.batch = None
            del pred, labels
        except Exception as exc:
            import traceback
            traceback.print_exc(file=sys.stderr)
            reply = {"error": "NV_OOM" if "out of memory" in str(exc).lower() else "NV_ERROR"}
        print(json.dumps(reply), file=wire, flush=True)


if __name__ == "__main__":
    watch_parent()
    wire = sys.stdout
    with contextlib.redirect_stdout(sys.stderr):
        try:
            serve(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve())
        except Exception as exc:
            import traceback
            traceback.print_exc(file=sys.stderr)
            print(json.dumps({"error":"NV_OOM" if "out of memory" in str(exc).lower() else "NV_ERROR"}),file=wire,flush=True)

