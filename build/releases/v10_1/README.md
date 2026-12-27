# Local Suite 10.1

- Optic pathways on head CT come out connected: nerves, chiasm, the start of each optic tract, pituitary gland and stalk.
- Lung nodules are drafted on chest CT in AUTO, in the Watcher and in the chest protocols, with the arteries and veins in a 10 cm box around each one. You can remove them in CUSTOM.
- Pelvic nodal regions reach the RTSTRUCT when the case comes from the queue. In 10.0 they were left out without a warning.

The pelvic nodal regions come separated by chain and side. Two new protocols, Rectum and Prostate Bed, draft the mesorectum and the bed with their nodal regions. They need the pelvic package of the add-on patch.

In neck, chest and iliac vessels, empty slices and segments narrowed by the muscle beside them are completed from the CT. The Spine protocol writes each vertebra as its own structure, and the vertebrae you mark as targets come out in red. Ribs and lungs in the 3D views are smooth. In ContourLab, Ctrl and the mouse wheel zoom at the pointer, and dragging with the right button changes the brush size.

Each lung nodule keeps its own volume in the contour. In 10.0 they were smoothed together, so the larger ones grew a little and the smallest could disappear.

A viewer, a preview or a 3D scene could wait forever for an image that never arrived. That is fixed. A workstation without a supported GPU no longer refuses a series forever after one memory failure.

In DicomBridge, the geometry you confirm counts only for that series and those values. If you change the thickness, the slice distance, the orientation or the scale afterwards, it asks you to check again.

The lung screening screens and the Lung RT plugin left the suite. Nodule contours and 4D CT stay. The setup does not touch the data folder of the old plugin.

CT rarely shows the optic tracts or the pituitary stalk, so their position is an estimate to check on MRI. A result without nodules does not rule out a nodule in the image. This update asks you to accept the updated terms.

The setup helps you assemble your own build, and whoever assembles or uses a build answers for it. It updates program files on a compatible bundle 9.0 installation. Model files are obtained separately.

This is not medical software. It is code for teaching and research in machine learning on DICOM images. Every output is a draft that requires physician review.

## Reproduce the Windows installer

Use the [public 10.0 installer](https://github.com/drhenriquebraga/local-suite/releases/tag/v10.0) as the baseline. In this directory, use Python 3.12.10 for Windows x64 with zlib 1.3.1.

```powershell
python rebuild.py RADIOTERAPIA_AI_LOCAL_SUITE_SETUP_v10.0.zip RADIOTERAPIA_AI_LOCAL_SUITE_SETUP_v10.1.zip
```

Expected SHA-256: `274e0f58fd00b6c8279953e169caf98e6c6cd78da2278e80478dc6981e5703b9`.
