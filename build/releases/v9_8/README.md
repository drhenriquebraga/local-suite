# Local Suite 9.8

- Run Right Breast, Left Breast and Craniospinal examples from the first column.
- Choose individual neck levels and filter the list when customizing protocols.
- Open NIDUS RT without downloading the Neuro segmentation models.

The Breast protocol now includes both ventricles, PRV_DA, liver and spleen. The examples can be run directly or copied in Settings. Saved cervical union selections migrate to the individual levels, with the original configuration backed up. Review the migrated protocols before use.

The Forge shows the anvil while loading from the sidebar. The help button is larger and gives guidance for the current workspace. The setup updates program files on a compatible bundle 9.0 installation. Optional model files are obtained separately.

Outputs are experimental drafts requiring professional review. This release does not establish clinical validity.

## Reproduce the Windows installer

Use the [public 9.7 installer](https://github.com/drhenriquebraga/local-suite/releases/tag/v9.7) as the baseline. In this directory, use Python 3.12.10 for Windows x64 with zlib 1.3.1.

```powershell
python rebuild.py RADIOTERAPIA_AI_LOCAL_SUITE_SETUP_v9.7.zip RADIOTERAPIA_AI_LOCAL_SUITE_SETUP_v9.8.zip
```

Expected SHA-256: `e719c878ea9364fa55231398d82c36d573d3c3f86878d94c18913228bd1beb12`.
