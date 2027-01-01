# Local Suite 10.2

- **Watcher & Automatic Rounds** segment a folder ahead of time, in five rounds, one series per patient at a time. The drafts stay next to each series, and Run now and Click AI Studio reuse them. A run you start by hand goes first. Automatic Rounds also write the RTSTRUCT drafts.
- **Brain MRI in Run now**, with the optional NEURO RT patch: brain anatomy, plus metastases, gliomas and meningiomas when you ask for them.
- **Breast with nodal volumes**: axillary levels I to IV and the internal mammary nodes, on one side or both, on CT only. Shoulder muscles limit the levels and are not delivered.
- **Anatomy Study** takes the place of the Lung module on the home screen. It segments the anatomy of a CT or MRI series and opens it in 3D and in three planes. The RTSTRUCT of the series does not change, and you can export the structures you choose to a new one.
- **Click AI Studio** has a new bar with the current step, a timer and a queue. You can pull an edge, copy a contour to the next slice and compare two segmentations. The nodule Copilot shows size, volume, lobe and the distance to the nearest artery, vein and airway.
- **4D CT & ITV** in ContourLab orders the phases, plays the motion, drafts the nodule in each phase and builds the ITV on the reference series.
- **Pelvic nodal volumes** are smooth, with 7 mm around the vessels. The rectal target runs from the promontory to the obturator foramen and continues into the anal canal without a step when you include the canal.
- **Brain metastases** on contrast-enhanced T1 have a finer edge, and the vessels around them are a separate structure.
- **Vessels** that come with nodal volumes are merged in `GreatArteries_ai`, in red, and `GreatVeins_ai`, in blue.
- **Spine**: choose the target vertebrae, whole or body only, along with other tasks or in your own protocol.
- **Heart and esophagus**: one switch delivers the full cardiac set, and the esophagus runs unbroken into the stomach.
- **DicomBridge** proposes the scale and the slice distance of an image from the simulation CT. You check the fusion before using it.
- **Squire**, the on-screen helper, explains each screen in all twelve languages.
- **The full package** for workstations without internet drops from about 18 to about 14 GB, with the same segmentation networks.

**Fixed: nodule search on the Lung page.** From 9.0 to 10.1.2, a nodule-only search started there came back empty, and the ITV could be smaller than the nodule's motion. Run those cases again. Run now, AUTO and STUDY were not affected.

Contours you already exported do not change. Run the case again if you want the new drafts.

The absence of a contour does not rule out a lesion. Findings on brain MRI are searched for in the MRI only, not in the planning CT.

One network is new in this version: MuscleMap 1.4, under the MIT licence, used to limit the axillary levels. THIRD_PARTY.md lists every model with its authors and licence.

**Updating.** Any installation from version 9.0 on updates with this setup alone. It adds one component of about 105 MB, the MuscleMap network, downloaded from Zenodo. Without internet, the program files are updated anyway, and Breast with nodal volumes stays off until you run the setup again with internet or with the full package.

This update asks you to accept the updated terms. Setup also asks for the name, email and institution of whoever installs or builds a package. They stay on that computer, and nothing is sent.

The setup helps you assemble your own build, and whoever assembles or uses a build answers for it. Model files are obtained separately.

This is not medical software. It is code for teaching and research in machine learning on DICOM images. Every output is a draft that requires physician review.

## Reproduce the Windows installer

Use the [public 10.1.2 installer](https://github.com/drhenriquebraga/local-suite/releases/tag/v10.1.2) as the baseline. In this directory, use Python 3.12.10 for Windows x64 with zlib 1.3.1.

```powershell
python rebuild.py RADIOTERAPIA_AI_LOCAL_SUITE_SETUP_v10.1.2.zip RADIOTERAPIA_AI_LOCAL_SUITE_SETUP_v10.2.zip
```

Expected SHA-256: `cd19944758a5da30bccde7adbbaab194e9ba7a7cc3ec6c20b308bd8a1ff2a19f`.
