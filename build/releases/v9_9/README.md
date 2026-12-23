# Local Suite 9.9

- Heart drafts have a revised upper limit, a smoother outline and a left ventricle that includes the myocardium.
- The watcher shows which other workstations are working on the selected folder.
- Settings has a new About section, and this update asks you to accept the updated terms.

PRV_DA stays inside the heart outline, and a single misplaced slice no longer discards the rest of the groove it follows. The pelvic drafts have a simpler composition step. The contour editor marks contours at the image edge, and the 3D view has an adjustable spacing between structures.

The app checks whether its code matches this release. A copy with changed code keeps working with a neutral look, shows the credit to the original code and does not install updates automatically. Its new code comes from this repository.

The code of Lung RT and Neuro RT is now under Apache-2.0. Versions already published under MIT keep that licence. The names, the author's photo, the avatar and the artwork are not covered by Apache-2.0.

The setup helps you assemble your own build, and whoever assembles or uses a build answers for it. It updates program files on a compatible bundle 9.0 installation. Model files are obtained separately.

This is not medical software. It is code for teaching and research in machine learning on DICOM images. Every output is a draft that requires physician review.

## Reproduce the Windows installer

Use the [public 9.8 installer](https://github.com/drhenriquebraga/local-suite/releases/tag/v9.8) as the baseline. In this directory, use Python 3.12.10 for Windows x64 with zlib 1.3.1.

```powershell
python rebuild.py RADIOTERAPIA_AI_LOCAL_SUITE_SETUP_v9.8.zip RADIOTERAPIA_AI_LOCAL_SUITE_SETUP_v9.9.zip
```

Expected SHA-256: `bf1596d40f9281b98c876f4c8a2a538bc2d9a42c6b85aec1878e8696db832f39`.
