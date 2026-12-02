# Local Suite 9.1

Local Suite 9.1 runs on the **9.0 main resource bundle**. A workstation with 9.0 installed updates the code only, with no model download. The Terms of Use and Privacy Policy move to version 3.5 and ask for a new acceptance in the application. Existing custom protocols and structure names carry forward through the update.

### Processing and installation

- A CPU-only workstation with 8 GB of RAM can now process a series. Task admission uses the commit limit that the system-managed page file can reach, instead of the free commit at that moment. A task running alone pages and finishes slowly, which suits overnight runs. Physical memory pressure only holds back a second concurrent task.
- Run Now: loading a new folder in step 1 discards the previous selection draft. A draft returns only for the same folder. A series already sent to the queue no longer comes back to the selection, even after the page reloads, so the queue button no longer offers the previous patient again.
- When the network reaches the update mirror but blocks GitHub, where the runtime and the models come from, the installer installs nothing. It says that the package was not found and points to "Offline machine: install from a package I brought". That option now asks for the complete package (bundle) first and checks it, runtime included, before showing the terms and installing. Package preparation has a network timeout and recognizes a blocked origin (HTTP 403, 407 or 451).
- External connections are a choice made at first use. Declining or closing the question turns off the version check, the mirror, plugins and downloads. Settings > General changes the choice.

### Chest, pelvis and protocols

- `ChestWall_L_ai` and `ChestWall_R_ai` use a 14 mm margin, a cut at the spinal canal plus 2 mm, the whole ribs of each side including the posterior arches, and the clavicle outside the cuts. Smoothing is 10 mm, and 12 mm at Extra effort and above.
- The lungs receive the vessel smoothing at Extra, Maximum and Ultra effort.
- The thoracic SBRT STUDY includes the liver.
- `Anus_ai`: in the anal canal slices, rectum and colon voxels become anus.
- The cervical esophagus is separated only when the neck is detected or a neck protocol is chosen. Chest, breast and thoracic SBRT deliver one whole `Esophagus_ai`.
- In Custom, the STUDY is always written and the FULL is an optional second RTSTRUCT.
- Custom protocols can include empty structures, with a name and a color, no contour and the MANUAL type. Target names such as GTV, CTV, ITV and PTV are accepted; the external contour is not. They can also include expansions and rings from a structure or a union in the protocol, from −50 to +50 mm in 0.5 mm steps, limited to the patient contour.

### Contour review

- The contour editor has a radial cursor menu (brush, eraser, contour selector, pan, zoom in, zoom out, interpolate). L centers the three planes on the cursor, the middle button pans, and zoom follows the cursor.
- Segment with AI is a bottom bar: choose the structure and the smoothing, then "Accept and insert into the list". The accepted suggestion becomes a new structure, and a repeated name gets a number.
- Smoothing up to 10 mm, in 0.5 mm steps, can be undone.
- View Segmentation shows one wide viewer with one RTSTRUCT, next to the cards for importing an RTSTRUCT and opening the contour editor.

Every automatic contour is an unapproved suggestion for clinician review.

## Reproduce the installer

Use the public SETUP for version 9.0 and Python 3.12.10 for Windows x64 with zlib 1.3.1. Run this command in the recipe directory.

```powershell
python rebuild.py RADIOTERAPIA_AI_LOCAL_SUITE_SETUP_v9.0.zip RADIOTERAPIA_AI_LOCAL_SUITE_SETUP_v9.1.zip
```
