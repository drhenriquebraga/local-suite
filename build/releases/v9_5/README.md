# Local Suite 9.5

### Local Suite 9.5 for Windows x64

- Create a multi-structure project in THE FORGE. Select the anatomy and review the task, model, license and optional post-processing before creating labels.
- Import a public collection from an offline package, filter the available cases and keep private collections separate.
- Saving a cropped review preserves voxels outside the viewport. When labels overlap, choose which label takes priority in the single-label training copy. The original masks remain unchanged.
- The home screen now shows Rastreio Pulmonar. This release includes Lung RT code 1.1.18 and Neuro RT code 1.3.22. No model weights, patient images or training datasets are included.
- Read-only folders return an error promptly. Folder timestamps alone no longer defer the study queue. The updated terms are version 3.9.

Download **one** SETUP ZIP below, extract it and run **START_HERE_TO_INSTALL_LOCAL_SUITE.cmd**. The versioned ZIP and LATEST contain the same installer. The diagnostic ZIP is optional.

For research and education. Review generated contours and drafts independently. This release does not establish clinical performance.

## Reproduce the Windows installer

Use the [public 9.4.1 installer](https://github.com/drhenriquebraga/local-suite/releases/tag/v9.4.1) as the baseline. In this directory, use Python 3.12.10 for Windows x64 with zlib 1.3.1.

```powershell
python rebuild.py RADIOTERAPIA_AI_LOCAL_SUITE_SETUP_v9.4.1.zip RADIOTERAPIA_AI_LOCAL_SUITE_SETUP_v9.5.zip
```

Expected SHA-256: `058ec23a9490c9864551720e330db3975dfc0572e2830f0219d7ef3665587be4`.
