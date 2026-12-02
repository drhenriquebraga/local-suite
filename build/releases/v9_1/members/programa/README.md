# Local Suite 9.1

## Planning structures

**Choosing what runs.** Auto uses the anatomy detected in the series. Custom lets the operator choose protocols, tasks and individual structures. The historical MEASURED timing label covers four tasks so far: the base itself (`total_v3`), `trunk_cavities`, `breasts` and `abdominal_muscles`. Use the workstation's diagnostic measurements when comparing processing times.

The heart is composed with its pericardium when the body cavity task ran. For this CT task, on MR it never runs. In the default CT task selection in CUSTOM its switch starts on, and only switching it off removes that source from the selection. The pleural and pericardial effusion task is anatomy of the chest. Review the selected outputs for the series before queuing it. Optional findings requested in a custom run are recorded with their source and require medical review.

Head and neck nodal levels use the model of Weissmann et al. (2023). The nodal union is an anatomical aid for review. The Bibliography and licenses page lists the models, publications and license terms.

## Installing resources

The Windows preparer downloads TotalSegmentator archives directly, not by the library's own downloader. At runtime, if a requested TotalSegmentator weight is missing, the library tries to download it from its published source. Offline stations need the corresponding resources in advance. The preparer installs pinned Python packages and obtains CUDA builds of torch from PyTorch's own index.

The model registry provides SHA-256 checksums for these entries: `cads_558`, `cranio_buti`, `cubero_hn`, `hnlnl`, `jhu_rectum`, `moose`, `moose_ribs`, `nv_segment_ct` and `rocards_lad`. The ROCardS plugin requires its own activation. The setup manifest sums the files on disk that `build/artefatos.py` lists and names any weight folder that was already on disk and had no download-time check during preparation.

## Network and data

The control panel runs on the workstation. The operator can check for updates, install dependencies and activate optional components. The source-level check flags direct Python networking calls outside a short list of authorised modules. It tests suite code. Third-party processes and libraries have their own behaviour.
