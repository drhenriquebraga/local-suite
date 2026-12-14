# Local Suite 9.4

Local Suite runs and compares third-party radiotherapy segmentation models on a Windows workstation. The CT segmentation engine, ContourLab, DICOM Bridge, Recon 3D, Elastic RT, 3D Printed Bolus, Lung RT and Neuro RT with Nidus share the same processing queue. This repository contains their code. The installer includes the Lung and Neuro applications. Their optional model weights are distributed separately.

The contour editor supports protocol-based queues of structures for click-assisted segmentation. Nidus uses matching projections saved by the scanner as a visual reference and maps drawing coordinates to the source volume. Users can inspect the result of brainstem and spinal cord junction reconstruction in the exported contours. Medical review of the source images and contours is required.

**Not a medical device.** The author assigns no medical purpose to Local Suite. It has no ANVISA registration, CE marking or FDA clearance, and it has not been validated for clinical use. Every output is a draft subject to medical review. A clinic that compiles a build and uses it only within its own service answers for that build under its own regulator's rules. Whoever repackages, registers or sells a derived product becomes its legal manufacturer and answers for its validation, quality system, registration and post-market surveillance. The tests and publications of this project validate no one else's product. Derived builds must not use the project's names or the author's name; see [TRADEMARK.md](TRADEMARK.md) and [NOTICE](NOTICE).

## Planning structures

**Choosing what runs.** Auto uses the anatomy detected in the series. Custom lets the operator choose protocols, tasks and individual structures. The historical MEASURED timing label covers four tasks so far: the base itself (`total_v3`), `trunk_cavities`, `breasts` and `abdominal_muscles`. Use the workstation's diagnostic measurements when comparing processing times.

The heart is composed with its pericardium when the body cavity task ran. For this CT task, on MR it never runs. In the default CT task selection in CUSTOM its switch starts on, and only switching it off removes that source from the selection. The pleural and pericardial effusion task is anatomy of the chest. Review the selected outputs for the series before queuing it. Optional findings requested in a custom run are recorded with their source and require medical review.

Head and neck nodal levels use the model of Weissmann et al. (2023). The nodal union is an anatomical aid for review. The Bibliography and licenses page lists the models, publications and license terms.

## Installing resources

The Windows preparer downloads TotalSegmentator archives directly, not by the library's own downloader. At runtime, if a requested TotalSegmentator weight is missing, the library tries to download it from its published source. Offline stations need the corresponding resources in advance. The preparer installs pinned Python packages and obtains CUDA builds of torch from PyTorch's own index.

The model registry provides SHA-256 checksums for these entries: `cads_558`, `cranio_buti`, `cubero_hn`, `hnlnl`, `jhu_rectum`, `moose`, `moose_ribs`, and `nv_segment_ct`. The PRV LAD Coronary (`prv_da`) has no weights: it is rule-based code by Dr. Henrique Braga (prv-lad-coronary, Apache-2.0) built on the MOOSE cardiac chambers. The setup manifest sums the files on disk that `build/artefatos.py` lists and names any weight folder that was already on disk and had no download-time check during preparation.

## Network and data

The control panel runs on the workstation. The operator can check for updates, install dependencies and activate optional components. The source-level check flags direct Python networking calls outside a short list of authorised modules. It tests suite code. Third-party processes and libraries have their own behaviour.
