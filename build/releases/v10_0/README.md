# Local Suite 10.0

- PRV_DA follows one continuous centerline, includes the left main artery and comes with every heart draft.
- Cardiac study shows the heart chambers, the great vessels and the left anterior descending centerline in one rotating view.
- The 3D views draw volumes or contours. Contours keeps every structure visible at the same time.

PRV_DA stays inside the heart outline, and a custom protocol can leave it out. When the aortic root is outside the scan, it comes without the left main artery. When the heart chambers reach the outline and cover the groove, the line follows their border there. The series log points out both cases, and says why if the tracing fails.

Cardiac study opens from Click AI Studio when the series has the file. It is a smoothed NIfTI file in the `_RadAI` folder and is never written to the RTSTRUCT.

The setup log is in English, numbers the update steps, shows progress in the long ones and says why an update stopped. This update asks you to accept the updated terms.

The setup helps you assemble your own build, and whoever assembles or uses a build answers for it. It updates program files on a compatible bundle 9.0 installation. Model files are obtained separately.

This is not medical software. It is code for teaching and research in machine learning on DICOM images. Every output is a draft that requires physician review.

## Reproduce the Windows installer

Use the [public 9.9 installer](https://github.com/drhenriquebraga/local-suite/releases/tag/v9.9) as the baseline. In this directory, use Python 3.12.10 for Windows x64 with zlib 1.3.1.

```powershell
python rebuild.py RADIOTERAPIA_AI_LOCAL_SUITE_SETUP_v9.9.zip RADIOTERAPIA_AI_LOCAL_SUITE_SETUP_v10.0.zip
```

Expected SHA-256: `e90c5e1d7f231a8d0a77839da847b2d13bd9afea0c96cc5962ab0ef485ce286e`.
