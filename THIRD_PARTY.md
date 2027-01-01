# Third-party models and software

Local Suite integrates segmentation models and libraries made by other people. Each one belongs to its authors and keeps its own licence. Local Suite claims no authorship over them, and their authors do not endorse it.

This page is a summary. The full notices are in [NOTICE](NOTICE). The app lists every component, with version and source, under References and licences. When this page and the author's own licence differ, the author's licence applies.

## Segmentation models

The setup downloads each model from its source and checks it. No model weights are stored in this repository.

| Model | Used for | Authors | Code | Weights |
|---|---|---|---|---|
| [TotalSegmentator](https://github.com/wasserth/TotalSegmentator), open tasks | Whole-body anatomy on CT and MRI, lung nodules, vessels, muscles, breasts | J. Wasserthal et al., University Hospital Basel | Apache-2.0 | Apache-2.0 for the open tasks |
| [MOOSE](https://github.com/ENHANCE-PET/MOOSE) | Heart chambers, rib arches, comparison sets | ENHANCE.PET, L. Shiyam Sundar et al. | Apache-2.0 | CC BY 4.0 |
| [MuscleMap 1.4](https://github.com/MuscleMap/MuscleMap) ([weights](https://zenodo.org/records/21929873)), new in 10.2 | Shoulder and upper trunk muscles that limit the axillary levels | M. J. McKay, K. A. Weber II, E. O. Wesselink, J. M. Elliott et al. | MIT | MIT |
| [CADS open](https://github.com/murong-xu/CADS), datasets 556 and 558 | Pelvic, head and neck anatomy | M. Xu et al. | Apache-2.0 | CC BY-SA 4.0 |
| [CT Brain Segmentation Radiotherapy](https://huggingface.co/GregoryButi/CT_Brain_Segmentation_Radiotherapy) | Brain organs at risk on CT | G. Buti et al. | Apache-2.0 (nnU-Net) | MIT |
| [Head and neck, 25 organs at risk](https://doi.org/10.5281/zenodo.17303778) | Head and neck organs at risk on CT | L. Cubero, J. Castelli, R. de Crevoisier, O. Acosta, J. Pascau | Apache-2.0 (nnU-Net) | CC BY 4.0 |
| [HNLNL](https://github.com/putzfn/HNLNL_autosegmentation_trained_models) | Cervical lymph node levels | T. Weissmann, F. Putz et al. | CC0-1.0 | CC0-1.0 |
| [TwoStepMalePelvicCTSeg](https://github.com/JHU-MICA/TwoStepMalePelvicCTSeg) | Rectum on pelvic CT | R. Pemmaraju et al., Johns Hopkins University | MIT | No separate licence stated by the authors |
| [NV-Segment-CT](https://huggingface.co/nvidia/NV-Segment-CT) (optional) | Click AI Studio | NVIDIA and the VISTA project | Apache-2.0 | NVIDIA Open Model License Agreement |

### Optional pelvic lymph node package

| Model | Used for | Authors | Code | Weights |
|---|---|---|---|---|
| [Cervix-Cancer-CBCT-Segmentator](https://doi.org/10.5281/zenodo.19889617) | Uterus, bladder and rectum | A. Simon, S. Han, Université de Rennes | Apache-2.0 (nnU-Net) | CC BY 4.0 |
| [Total lymph node segmentation](https://doi.org/10.5281/zenodo.7839889) | Pelvic lymph node regions | H. S. Choi, H.-C. Kang, E. K. Chie, J. H. Chang, B.-S. Jang | Apache-2.0 (nnU-Net) | CC BY 4.0 |
| [DRAW 720](https://draw.chavi.ai/models/720/) and DRAW 722 | Prostate and pelvic target regions | DRAW Team, Tata Medical Center and IIT Kharagpur, CHAVI | Apache-2.0 (nnU-Net) | Apache-2.0 in the authors' catalogue; the file repository states no licence |
| [UMTVSeg](https://github.com/TJ-MedRT/UMTVSeg) | Uterine volumes and lymph nodes | B. Xu et al., TJ-MedRT | MIT | No separate licence stated by the authors |

Clarify with the authors the terms for using and redistributing the DRAW and UMTVSeg weights.

### Optional NEURO RT patch

| Model | Used for | Authors | Code | Weights |
|---|---|---|---|---|
| [Raidionics models](https://github.com/raidionics/Raidionics-models) | Metastasis, glioma, glioblastoma and meningioma on MRI | D. Bouget et al., SINTEF Digital | BSD-2-Clause | BSD-2-Clause |
| [Attention U-Net 3D](https://github.com/motazalqaoud/Brain-Tumor-Segmentation) | Glioma on four MRI sequences | M. Alqaoud; MONAI Consortium | MIT, Apache-2.0 | MIT |
| [SynthSeg](https://github.com/BBillot/SynthSeg) | Brain anatomy on MRI | B. Billot et al.; DIPY | Apache-2.0, BSD-3-Clause | Apache-2.0 |
| [CerebrA](https://doi.gin.g-node.org/10.12751/g-node.be5e62/) atlas, MNI ICBM152 template and [ANTsPy](https://github.com/ANTsX/ANTsPy) | Atlas regions | A. Manera et al.; L. Collins, McGill; ANTsX | Apache-2.0 | Atlas CC0-1.0; the template keeps the McGill notice |

## Main software

| Component | Licence |
|---|---|
| [nnU-Net](https://github.com/MIC-DKFZ/nnUNet), [MONAI](https://github.com/Project-MONAI/MONAI), [SimpleITK](https://github.com/SimpleITK/SimpleITK) | Apache-2.0 |
| [PyTorch](https://github.com/pytorch/pytorch), [VTK](https://gitlab.kitware.com/vtk/vtk), [NumPy](https://github.com/numpy/numpy), [SciPy](https://github.com/scipy/scipy), [scikit-image](https://github.com/scikit-image/scikit-image) | BSD-3-Clause |
| [pydicom](https://github.com/pydicom/pydicom), [NiBabel](https://github.com/nipy/nibabel), [rt-utils](https://github.com/qurit/rt-utils), [FastAPI](https://github.com/fastapi/fastapi), [ONNX Runtime](https://github.com/microsoft/onnxruntime) | MIT |
| [connected-components-3d](https://github.com/seung-lab/connected-components-3d), FFmpeg libraries shipped with OpenCV | LGPL |
| [certifi](https://github.com/certifi/python-certifi), [tqdm](https://github.com/tqdm/tqdm) | MPL-2.0 |
| CUDA runtime and cuDNN | NVIDIA licence agreements |

## Public images

The pictures in the app and in this repository use public scans: the TotalSegmentator CT dataset v2.0.1 ([CC BY 4.0](https://doi.org/10.5281/zenodo.10047292)), UPENN-GBM ([CC BY 4.0](https://doi.org/10.7937/TCIA.709X-DN49)), BEAMSTER ([CC BY 4.0](https://doi.org/10.6084/m9.figshare.29365844)) and OpenNeuro ds003949 ([CC0](https://openneuro.org/datasets/ds003949)). The contours on them are unreviewed drafts.
