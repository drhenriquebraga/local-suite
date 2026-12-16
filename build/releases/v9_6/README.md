# Local Suite 9.6

For research and education only. This software is not a medical device. All generated contours are unapproved drafts that require qualified review.

## Click AI Studio

- Open the 3D reconstruction, three linked slice views, contour tools and Click AI from one ContourLab card. Review a suggestion before adding it to the session. Only Save writes a new RTSTRUCT.
- Click AI now checks adjacent overlapping regions, up to eight blocks per suggestion. Review the edges carefully, including any warnings about incomplete coverage. Smoothing is applied before review.
- Add individual targets and whole protocols to the click queue. The thorax click list includes the breast targets.
- Refine the brainstem and spinal cord junction while checking the raster. The default cochlea color is red.

## Workstation diagnostics

The local collector now summarizes recent failures, portal resources, Click AI measurements and reporting status. Optional technical failure reports use the existing consent and field allowlist. No images are attached to these reports.

The minimum offline bundle remains 9.0. Existing users can check for updates in Local Suite. The installer and the standalone diagnostic kit are separate downloads.

## Reproduce the Windows installer

Use the [public 9.5.1 installer](https://github.com/drhenriquebraga/local-suite/releases/tag/v9.5.1) as the baseline. In this directory, use Python 3.12.10 for Windows x64 with zlib 1.3.1.

```powershell
python rebuild.py RADIOTERAPIA_AI_LOCAL_SUITE_SETUP_v9.5.1.zip RADIOTERAPIA_AI_LOCAL_SUITE_SETUP_v9.6.zip
```

Expected SHA-256: `af47d9e730bee34f5ecf3e67ad307103ab26effa08f9e916ba7cfad2e618e6a4`.
