# Local Suite 10.1.1

- Lung vessels around a nodule come only in the Thoracic SBRT protocol. AUTO, the Watcher and Chest draft the nodule alone. The Breast protocol does not search for nodules.
- The heart is cut out of the lung vessels. In 10.1, a run with the whole vessel tree could carry part of an atrium as a vein.
- In Thoracic SBRT, on the public CT we compared, the pulmonary veins now reach the edge of the heart, a stretch 10.1 left out, and the thin shell around the pulmonary trunk is gone.
- Small structures keep their size in the contour. NEURO RT, the ContourLab editor and small CT structures such as the cochlea and the optic chiasm came out smaller than segmented.
- In a female pelvis, the Rectum protocol no longer builds the mesorectum on a rectum that runs into the uterus.

You can still ask for the lung vessels in CUSTOM or in your own protocol, and a protocol you saved in 10.1 keeps them if they are on its list. Thoracic Anatomy and FULL keep the whole vessel tree. Without the vessels, AUTO and Chest finish sooner. The vessel step of Thoracic SBRT also takes less time, because it no longer scans the heart and the chest wall.

The size error came from the last smoothing step, which pulled the outline inward by a fraction of a pixel. On a public brain MRI, each hippocampus came out 5 to 6% smaller in area and the third ventricle 28% smaller. The same 31 structures now match the segmentation to within 0.1%. On a public head and neck CT, the cochleas and the optic chiasm came out 7 to 8% smaller, and now keep their area. The rectum network was trained on male pelves. On four public female CTs it took up to 9 mL of the uterus. The fix covers the mesorectum, in the Rectum protocol with the optional pelvic lymph node package. The rectum contour itself is unchanged: in every female pelvis, check it against the uterus. When the two overlap, the mesorectum now carries a note with the volume.

Contours you already exported do not change: run the case again if you need the corrected ones.

The credits for the optional pelvic lymph node package, the DeepMind measurements and the bundled libraries under LGPL and MPL are now complete in the NOTICE and on the Credits screen.

This update asks you to accept the updated terms.

The setup helps you assemble your own build, and whoever assembles or uses a build answers for it. It updates program files on a compatible bundle 9.0 installation. Model files are obtained separately.

This is not medical software. It is code for teaching and research in machine learning on DICOM images. Every output is a draft that requires physician review.

## Reproduce the Windows installer

Use the [public 10.1 installer](https://github.com/drhenriquebraga/local-suite/releases/tag/v10.1) as the baseline. In this directory, use Python 3.12.10 for Windows x64 with zlib 1.3.1.

```powershell
python rebuild.py RADIOTERAPIA_AI_LOCAL_SUITE_SETUP_v10.1.zip RADIOTERAPIA_AI_LOCAL_SUITE_SETUP_v10.1.1.zip
```

Expected SHA-256: `5831fa92d4504c63ea913b725794755bc393d52756dfa3d546913f4a71833c6e`.
