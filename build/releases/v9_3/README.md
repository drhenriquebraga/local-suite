# Local Suite 9.3

Local Suite 9.3 updates the fallback used when a requested orbital structure is missing and fixes a performance-recording error that could interrupt a head-and-neck retry when the crop reached its boundary. Nidus adds a radial tool menu to the projection viewer.

For paired prostate and seminal vesicle contours, the update keeps the prostate fixed when filling an eligible gap on the seminal vesicle side. When enabled, the pelvic workflow can reuse a JHU rectum result already computed for the series. Review the draft contours against the source images before clinical use.

The Windows installer includes Neuro RT with Nidus 1.3.21 and Lung RT 1.1.17. The main offline bundle remains version 9.0.

## Reproduce the Windows installer

Use the [public 9.2 installer](https://github.com/drhenriquebraga/local-suite/releases/tag/v9.2) as the baseline. In this directory, use Python 3.12.10 for Windows x64 with zlib 1.3.1.

```powershell
python rebuild.py RADIOTERAPIA_AI_LOCAL_SUITE_SETUP_v9.2.zip RADIOTERAPIA_AI_LOCAL_SUITE_SETUP_v9.3.zip
```

Expected SHA-256: `f94847edec2f607a629f3ce32eecd02270453d71abecb00a00378b6fbefc73da`.
