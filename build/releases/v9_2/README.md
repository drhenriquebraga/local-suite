# Local Suite 9.2

Local Suite 9.2 is a critical update for the brainstem–spinal cord junction and queue selection. Eligible head-and-neck and cranial exports reconstruct the junction from stable sections and divide it at one axial boundary. Review the resulting RTSTRUCT against the source CT before use.

Nidus adds matching scanner-saved TOF projections as visual references, zoom and pan for drawing, and bounded-memory reconstruction. This update also includes protocol duplication, queued click-assisted contouring, MPR preloading, referenced plugin RTSTRUCT review, queue identity and selection fixes, and automatic launch after local installation. Head-and-neck processing retries missing paired eyes and optic nerves while preserving validated results. Windows startup checks that the browser profile is writable in the current account and can open the default browser when the dedicated profile is unavailable. Technical failure feedback has a separate permission, off by default, and uses only the technical fields included in the diagnostics. The main offline bundle remains version 9.0. Lung and Neuro weights remain separate.

## Reproduce the Windows installer

Use the [public 9.1 installer](https://github.com/drhenriquebraga/local-suite/releases/tag/v9.1) as the baseline. In this directory, use Python 3.12.10 for Windows x64 with zlib 1.3.1.

```powershell
python rebuild.py RADIOTERAPIA_AI_LOCAL_SUITE_SETUP_v9.1.zip RADIOTERAPIA_AI_LOCAL_SUITE_SETUP_v9.2.zip
```

Expected SHA-256: `7a6183778204c2e634cdf816f2ed12d3ecfbf9af97de89d774d107223b4f44bd`.
