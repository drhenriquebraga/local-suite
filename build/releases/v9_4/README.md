# Local Suite 9.4

Local Suite 9.4 adds NV-Segment-CT as an optional CT comparator and a click-assisted contour editor: the operator places points on a structure and NV-Segment-CT proposes the contour, in three views, with protocol queues that run only on NV-Segment-CT. The PRV LAD Coronary replaces the coronary plugin. It is rule-based code built on the MOOSE cardiac chambers and has no trained weights. The Forge, for building CT cohorts, drawing structures and training models, opens from Settings. The compact installation profile is now called Lung Screening. The synthetic CT pilot was removed.

The Terms of Use 3.7 state that the author assigns no medical purpose to Local Suite. It is not a medical device, and every output is a draft subject to medical review. The terms describe who answers for a published build, for a clinic's in-house build and for a third-party product, and TRADEMARK.md covers the project's names. Each workstation accepts the terms again after this update.

This release contains the lightweight Windows installer. It uses offline bundle 9.0 and includes Neuro RT with Nidus 1.3.21 and Lung RT 1.1.17.

## Reproduce the Windows installer

Use the [public 9.3 installer](https://github.com/drhenriquebraga/local-suite/releases/tag/v9.3) as the baseline. In this directory, use Python 3.12.10 for Windows x64 with zlib 1.3.1.

```powershell
python rebuild.py RADIOTERAPIA_AI_LOCAL_SUITE_SETUP_v9.3.zip RADIOTERAPIA_AI_LOCAL_SUITE_SETUP_v9.4.zip
```

Expected SHA-256: `1e2437470a8c210424beac9834822f38b0c3a4129077c72a6433120621a8e4d3`.
