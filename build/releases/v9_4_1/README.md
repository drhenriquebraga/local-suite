# Local Suite 9.4.1

Local Suite 9.4.1 replaces the "study material" label on the screen footers, the contour editor and Nidus with "Not a medical device", in every language of the app. The author assigns no medical purpose to Local Suite, and every output is a draft subject to medical review.

Neuro RT with Nidus moves to 1.3.22. Its code ships inside the Local Suite installer, and only its model weights are downloaded separately. This version also keeps the Nidus warning and privacy notice on one line and removes the loose "Prepare models" link above the Neuro tools, since a tool without models already links to its setup.

The home page now shows DicomBridge, ContourLab and Neuro RT in the first row, and Lung RT, 3D Printed Bolus and The Forge in the second. 3D reconstructions open from ContourLab. The Forge extracts only the six LCTSC cases of the open cardiac atlas, under CC BY 3.0; the fourteen cases under a non-commercial licence are no longer extracted.

This release contains the lightweight Windows installer. It uses offline bundle 9.0 and includes Neuro RT with Nidus 1.3.22 and Lung RT 1.1.17. Workstations that already accepted the Terms of Use 3.7 in 9.4 are not asked again.

## Reproduce the Windows installer

Use the [public 9.4 installer](https://github.com/drhenriquebraga/local-suite/releases/tag/v9.4) as the baseline. In this directory, use Python 3.12.10 for Windows x64 with zlib 1.3.1.

```powershell
python rebuild.py RADIOTERAPIA_AI_LOCAL_SUITE_SETUP_v9.4.zip RADIOTERAPIA_AI_LOCAL_SUITE_SETUP_v9.4.1.zip
```

Expected SHA-256: `779e8489ab4438ec1be73100947e3f254abefd05671216b3a8e13474d4ecced3`.
