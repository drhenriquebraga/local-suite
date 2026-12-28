# Local Suite 10.1.1

Local Suite runs AI segmentation models on CT and MRI scans for contour comparison, 3D review and DICOM RTSTRUCT export in radiotherapy research.

> **Not a medical device.** It has no regulatory clearance and no clinical validation. Every output is a draft that requires physician review. This is not medical software; it is code for teaching and research in machine learning on DICOM images.

## What it does

Local Suite runs third-party segmentation models on a Windows workstation, post-processes their results and writes them as unapproved DICOM RTSTRUCT files, so that people can study and compare them. Processing is local.

| Module | Purpose |
|---|---|
| ContourLab | Compares segmentation models, edits draft contours and opens the cardiac study |
| Click AI Segmentation (Click AI Studio) | Uses NVIDIA’s [NV-Segment-CT](https://huggingface.co/nvidia/NV-Segment-CT) to draft 3D contours from clicks that mark regions to include or exclude on CT |
| DicomBridge | Diagnoses format issues and converts DICOM series |
| Nidus RT | Shows where outlines drawn from two viewing angles intersect in 3D |
| THE FORGE | Prepares CT datasets for training segmentation models |
| 3D Printed Bolus | Creates draft STL meshes for custom boluses, molds and surface brachytherapy applicators |
| Recon 3D | Displays anatomy in multiple planes and as 3D surfaces or silhouettes |
| Elastic RT | Performs deformable registration between two image series |
| Lung | Drafts lung nodule contours on chest CT, adds the vessels around each nodule in the thoracic SBRT protocol, and supports respiratory motion studies on 4D CT |
| NeuroRT (optional) | Uses brain MRI segmentation to study target delineation for central nervous system tumors, with draft contours for physician review |

The segmentation models belong to their authors. Local Suite integrates them and claims no authorship over them.

## Heart drafts

![Cardiac study of a public CT, as silhouettes and as surfaces, with the left anterior descending centerline in yellow](docs/img/cardiac-study.webp)

When a protocol drafts the heart, it also drafts `PRV_DA_ai`, a planning risk volume around the left main and left anterior descending arteries. It follows one continuous centerline and stays inside the heart outline. A custom protocol can leave it out. If the tracing fails, the series log says so.

Cardiac study shows the heart chambers, the great vessels and that centerline in one rotating view. Contours draws every silhouette at once, and Volumes draws the surfaces. The study is a separate NIfTI file and never enters the RTSTRUCT.

The picture is an unreviewed draft on a public CT from the [TotalSegmentator dataset](https://doi.org/10.5281/zenodo.10047292), CC BY 4.0. The heart chambers come from MOOSE.

## Optic pathway drafts

On head CT, the optic nerves, the chiasm, the start of each optic tract, the pituitary gland and its stalk come out connected. The code finds the chiasm and the gland from the bone of the sella and fills the nerve segments that the model missed.

CT rarely shows the tracts or the stalk, so their position is an estimate to check on MRI. When the bone does not confirm the position, the tracts, the gland and the stalk are left out.

## Original author

<img src="app/data/guia-avatar.webp" width="120" align="left" alt="Local Suite illustration">

**Henrique Braga**, physician, radiation oncology, Brazil. Designer and developer of the original code.

GitHub: [drhenriquebraga](https://github.com/drhenriquebraga)

<br clear="left">

## Who answers for each build

The setup helps you assemble your own build. Whoever assembles, changes or uses a build answers for it. The author does not operate, validate or answer for third-party builds.

Whoever repackages, registers or sells a product derived from this code becomes its manufacturer. Automated tests check software function only, not anatomical or clinical accuracy.

If you change the code, the app keeps working with a neutral look: the Local Suite artwork, photo and avatar do not appear, the credit to the original code stays, and new versions are not installed automatically. Get the new code from this repository. See [TRADEMARK.md](TRADEMARK.md).

## Assemble your build

1. Download the [setup](https://github.com/drhenriquebraga/local-suite/releases/latest/download/RADIOTERAPIA_AI_LOCAL_SUITE_SETUP_LATEST.zip). It carries this code and no model weights.
2. Open the ZIP in Windows File Explorer and run `START_HERE_TO_INSTALL_LOCAL_SUITE.cmd`.
3. Review the terms. The setup downloads each component from its own source and checks it.

For a workstation without internet, the same setup prepares a transfer package on another machine.

Requirements: Windows 10 or 11, 64-bit. An NVIDIA GPU is recommended.

## Licences

The code is licensed under [Apache-2.0](LICENSE), Copyright 2026 Henrique Braga. The names, the author's photo, the avatar and the app artwork are not covered by that licence. [NOTICE](NOTICE) lists the third-party models and libraries with their own licences; check each one before use.

Report vulnerabilities privately, without patient data: [SECURITY.md](SECURITY.md).
