# -*- coding: utf-8 -*-
"""Converte os pesos nnU-Net v1 do Cubero (Task355_CTseg) para uma pasta de
modelo treinado do nnU-Net v2, sem treinar nada: a rede Generic_UNet do v1 e a
PlainConvUNet do v2 tem a mesma topologia; os pesos sao copiados por nome e
forma, e a conversao para se qualquer peso faltar ou sobrar.

Uso: python -I converter_cubero.py <pasta_v1_treinador> <pasta_v2_saida> [dobras]
"""
import os, sys, json
import torch

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from radai_cubero_restrito import carregar, abrir_conferido, DOBRAS_SHA256

V1, V2 = sys.argv[1], sys.argv[2]
DOBRAS = [int(x) for x in (sys.argv[3] if len(sys.argv) > 3 else "0,1,2,3,4").split(",")]
ROTULOS = ["brain", "brainstem", "spinal_canal", "eye", "optic_nerve", "inner_ear", "parotid_gland", "mandible",
           "TMJ", "oral_cavity", "lips", "submandibular_gland", "larynx", "upper_constrictor", "middle_constrictor",
           "lower_constrictor", "thyroid", "esophagus", "esophageal_inlet"]

p1 = carregar(os.path.join(V1, "plans.pkl"))
est = p1["plans_per_stage"][max(p1["plans_per_stage"].keys())]
ip = p1["dataset_properties"]["intensityproperties"][0]
n_est = len(est["conv_kernel_sizes"])
feats = [min(p1["base_num_features"] * 2 ** i, 320) for i in range(n_est)]
arch = {
    "n_stages": n_est, "features_per_stage": feats, "conv_op": "torch.nn.modules.conv.Conv3d",
    "kernel_sizes": [list(map(int, k)) for k in est["conv_kernel_sizes"]],
    "strides": [[1, 1, 1]] + [list(map(int, k)) for k in est["pool_op_kernel_sizes"]],
    "n_conv_per_stage": [int(p1["conv_per_stage"])] * n_est,
    "n_conv_per_stage_decoder": [int(p1["conv_per_stage"])] * (n_est - 1),
    "conv_bias": True, "norm_op": "torch.nn.modules.instancenorm.InstanceNorm3d",
    "norm_op_kwargs": {"eps": 1e-05, "affine": True}, "dropout_op": None, "dropout_op_kwargs": None,
    "nonlin": "torch.nn.LeakyReLU", "nonlin_kwargs": {"inplace": True},
}
sp = [float(x) for x in est["current_spacing"]]
plans = {
    "dataset_name": "Dataset355_CuberoCT", "plans_name": "nnUNetPlans",
    "original_median_spacing_after_transp": sp,
    "original_median_shape_after_transp": [int(x) for x in est["median_patient_size_in_voxels"]],
    "image_reader_writer": "SimpleITKIO", "transpose_forward": list(map(int, p1["transpose_forward"])),
    "transpose_backward": list(map(int, p1["transpose_backward"])),
    "configurations": {"3d_fullres": {
        "data_identifier": "nnUNetPlans_3d_fullres", "preprocessor_name": "DefaultPreprocessor", "batch_size": 2,
        "patch_size": [int(x) for x in est["patch_size"]],
        "median_image_size_in_voxels": [float(x) for x in est["median_patient_size_in_voxels"]], "spacing": sp,
        "normalization_schemes": ["CTNormalization"], "use_mask_for_norm": [False],
        "resampling_fn_data": "resample_data_or_seg_to_shape", "resampling_fn_seg": "resample_data_or_seg_to_shape",
        "resampling_fn_data_kwargs": {"is_seg": False, "order": 3, "order_z": 0, "force_separate_z": None},
        "resampling_fn_seg_kwargs": {"is_seg": True, "order": 1, "order_z": 0, "force_separate_z": None},
        "resampling_fn_probabilities": "resample_data_or_seg_to_shape",
        "resampling_fn_probabilities_kwargs": {"is_seg": False, "order": 1, "order_z": 0, "force_separate_z": None},
        "architecture": {"network_class_name": "dynamic_network_architectures.architectures.unet.PlainConvUNet",
                         "arch_kwargs": arch, "_kw_requires_import": ["conv_op", "norm_op", "dropout_op", "nonlin"]},
        "batch_dice": False}},
    "experiment_planner_used": "convertido_do_nnunet_v1", "label_manager": "LabelManager",
    "foreground_intensity_properties_per_channel": {"0": {
        "max": float(ip["mx"]), "mean": float(ip["mean"]), "median": float(ip["median"]), "min": float(ip["mn"]),
        "percentile_00_5": float(ip["percentile_00_5"]), "percentile_99_5": float(ip["percentile_99_5"]),
        "std": float(ip["sd"])}},
}
dataset = {"channel_names": {"0": "CT"}, "labels": dict([("background", 0)] + [(n, i + 1) for i, n in enumerate(ROTULOS)]),
           "numTraining": len(ip.get("local_props", {})), "file_ending": ".nii.gz",
           "licence": "CC BY 4.0 (Zenodo 17303778), convertido de nnU-Net v1 para v2 sem retreino"}
assert int(p1["num_classes"]) == len(ROTULOS)

from dynamic_network_architectures.architectures.unet import PlainConvUNet
rede = PlainConvUNet(input_channels=1, num_classes=len(ROTULOS) + 1, deep_supervision=False,
                     n_stages=n_est, features_per_stage=feats, conv_op=torch.nn.Conv3d,
                     kernel_sizes=arch["kernel_sizes"], strides=arch["strides"],
                     n_conv_per_stage=arch["n_conv_per_stage"], n_conv_per_stage_decoder=arch["n_conv_per_stage_decoder"],
                     conv_bias=True, norm_op=torch.nn.InstanceNorm3d, norm_op_kwargs=arch["norm_op_kwargs"],
                     nonlin=torch.nn.LeakyReLU, nonlin_kwargs={"inplace": True})
alvo = rede.state_dict()


def chave_v1(k2):
    k = k2.replace("decoder.encoder.", "encoder.")
    k = k.replace(".all_modules.0.", ".conv.").replace(".all_modules.1.", ".norm.")
    p = k.split(".")
    if p[0] == "encoder" and p[1] == "stages":
        s, j, camada, x = int(p[2]), int(p[5]), p[6], p[7]
        camada = "instnorm" if camada == "norm" else "conv"
        if s < n_est - 1:
            return "conv_blocks_context.%d.blocks.%d.%s.%s" % (s, j, camada, x)
        return "conv_blocks_context.%d.%d.blocks.0.%s.%s" % (s, j, camada, x)
    if p[0] == "decoder" and p[1] == "stages":
        u, j, camada, x = int(p[2]), int(p[4]), p[5], p[6]
        camada = "instnorm" if camada == "norm" else "conv"
        return "conv_blocks_localization.%d.%d.blocks.0.%s.%s" % (u, j, camada, x)
    if p[0] == "decoder" and p[1] == "transpconvs":
        return ("tu.%s.weight" % p[2]) if p[3] == "weight" else None
    if p[0] == "decoder" and p[1] == "seg_layers":
        return ("seg_outputs.%s.weight" % p[2]) if p[3] == "weight" else None
    raise KeyError(k2)


os.makedirs(V2, exist_ok=True)
with open(os.path.join(V2, "plans.json"), "w", encoding="utf-8") as f:
    json.dump(plans, f, indent=1)
with open(os.path.join(V2, "dataset.json"), "w", encoding="utf-8") as f:
    json.dump(dataset, f, indent=1)

for d in DOBRAS:
    if d not in range(len(DOBRAS_SHA256)):
        raise ValueError("Dobra ausente no depósito publicado.")
    caminho = os.path.join(V1, "fold_%d" % d, "model_final_checkpoint.model")
    # GUARDA: o formato v1 inclui metadados. O descritor lido deve ter o SHA da publicação.
    with abrir_conferido(caminho, DOBRAS_SHA256[d]) as original:
        ck = torch.load(original, map_location="cpu", weights_only=False)
    sd1 = ck["state_dict"]
    novo, usados = {}, set()
    for k2, t2 in alvo.items():
        k1 = chave_v1(k2)
        if k1 is None:
            novo[k2] = torch.zeros_like(t2)
            continue
        t1 = sd1[k1]
        if tuple(t1.shape) != tuple(t2.shape):
            raise SystemExit("forma diverge em %s <- %s: %s x %s" % (k2, k1, tuple(t1.shape), tuple(t2.shape)))
        novo[k2] = t1.clone()
        usados.add(k1)
    sobra = sorted(set(sd1) - usados)
    if sobra:
        raise SystemExit("pesos do v1 sem destino: %s" % sobra[:10])
    rede.load_state_dict(novo, strict=True)
    os.makedirs(os.path.join(V2, "fold_%d" % d), exist_ok=True)
    torch.save({"network_weights": novo, "trainer_name": "nnUNetTrainer",
                "init_args": {"plans": plans, "configuration": "3d_fullres", "fold": d, "dataset_json": dataset},
                "inference_allowed_mirroring_axes": (0, 1, 2), "current_epoch": int(ck.get("epoch", 0))},
               os.path.join(V2, "fold_%d" % d, "checkpoint_final.pth"))
    print("dobra %d: %d tensores copiados do v1, %d bias zerados (transposta e saida sem bias no v1), epoca %s"
          % (d, len(usados), sum(1 for k in alvo if chave_v1(k) is None), ck.get("epoch")))
print("pasta v2 em", V2)
