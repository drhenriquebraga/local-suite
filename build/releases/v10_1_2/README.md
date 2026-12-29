# Local Suite 10.1.2

- Pelvic lymph node contours are back in male patients. Versions 10.1 and 10.1.1 left them out of the Prostate with Pelvis protocol, the Rectum protocol and AUTO on a male pelvis with the optional pelvic lymph node pack.

In those cases the suite delivered the other structures and wrote in the log that the pelvic lymph nodes were unavailable for the series. In the Rectum protocol, the mesorectum and the union contour were missing too. A female pelvis and the Prostate Bed protocol were not affected.

If you ran one of these protocols on a male patient in 10.1 or 10.1.1, run the case again to get the missing contours. Nothing else changed in the contours, and this update does not ask you to accept the terms again.

The setup helps you assemble your own build, and whoever assembles or uses a build answers for it. It updates program files on a compatible bundle 9.0 installation. Model files are obtained separately.

This is not medical software. It is code for teaching and research in machine learning on DICOM images. Every output is a draft that requires physician review.

## Reproduce the Windows installer

Use the [public 10.1.1 installer](https://github.com/drhenriquebraga/local-suite/releases/tag/v10.1.1) as the baseline. In this directory, use Python 3.12.10 for Windows x64 with zlib 1.3.1.

```powershell
python rebuild.py RADIOTERAPIA_AI_LOCAL_SUITE_SETUP_v10.1.1.zip RADIOTERAPIA_AI_LOCAL_SUITE_SETUP_v10.1.2.zip
```

Expected SHA-256: `500a163d00615db5871b094259214686b957551db9707a3e5479de0921922529`.
