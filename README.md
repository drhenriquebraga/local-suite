# Local Suite 9.9

Local Suite is open-source code for assembling your own radiotherapy AI segmentation workbench, for education and research.

> **Not a medical device.** It has no regulatory clearance and no clinical validation. Every output is a draft that requires physician review. This is not medical software; it is code for teaching and research in machine learning on DICOM images.

## What it does

Local Suite runs third-party segmentation models on a Windows workstation, post-processes their results and writes them as unapproved DICOM RTSTRUCT files, so that people can study and compare them. Processing is local.

| Module | Purpose |
|---|---|
| ContourLab | Runs and compares segmentation models, and edits contours |
| DicomBridge | Diagnoses and converts DICOM series |
| Recon 3D | Multiplanar and 3D views |
| Elastic RT | Deformable registration between two series |
| 3D Printed Bolus | Draft bolus and applicator meshes |
| Lung RT, Neuro RT | Optional lung and brain study tools |
| The Forge | Prepares CT cohorts for training your own models |

The segmentation models belong to their authors. Local Suite integrates them and claims no authorship over them.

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
