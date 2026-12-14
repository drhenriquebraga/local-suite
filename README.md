# Local Suite 9.4.1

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

## The Forge

The Forge is a local web app, included with the suite, for assembling CT cohorts and drawing structures to train contouring models. It opens from its card on the home page, runs on the workstation and listens only on 127.0.0.1; its interface is in Brazilian Portuguese. It indexes freely licensed CT datasets, filters cases by estimated body region, contrast and structure volume, and keeps them in versioned projects. The editor shows axial, coronal and sagittal views with brush, eraser and pencil tools. A batch step runs openly licensed models installed with the suite, such as MOOSE and TotalSegmentator tasks, and the PRV LAD Coronary rules, to produce starting contours. Every contour, whether from a model, from the rules or drawn by hand, is a draft that a physician must review; each case record keeps the reviewer, the starting point and what changed. The Forge does not train models: it prepares the cohort, and an included guide describes training on a rented GPU.

No CT, mask or training file is part of the repository or the installer. Datasets are downloaded on the workstation from their public records on Zenodo (TotalSegmentator CT v2.0.1 and the six LCTSC cases of an open cardiac substructure atlas), or downloaded by the user from the source site and imported (COVID-19-20, LCTSC). Each dataset keeps its own licence, shown in the app; check it before use. The other fourteen cases of the cardiac atlas carry a non-commercial licence and are not extracted. Model weights are the ones the suite already installs, and The Forge refuses a model as the starting point for a new model when the model's declared licence does not allow the licence chosen for the new one. An offline bundle script copies downloaded datasets to a workstation without internet access.

## Network and data

The control panel runs on the workstation. The operator can check for updates, install dependencies and activate optional components. The source-level check flags direct Python networking calls outside a short list of authorised modules. It tests suite code. Third-party processes and libraries have their own behaviour. The Forge downloads a dataset only when the operator asks, from its public record on Zenodo, and checks each file's MD5. If the weights of a TotalSegmentator task that The Forge uses are missing, TotalSegmentator downloads them from its GitHub releases on first use.
