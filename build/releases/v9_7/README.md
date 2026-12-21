# Local Suite 9.7

- Segment pelvic lymph node regions for prostate and gynecological cases.
- To enable this feature, build the Pelve C19 patch in the installer and import it in Settings.
- Get offline instructions for each workspace.

The installer can prepare a private archive of pelvic model files using the authors' repositories or local originals. Settings verifies the expected SHA-256 digests on import. The new controls require compatible local components. Existing protocols remain available. Third-party checkpoints are not distributed with the installer. Review each source's terms before downloading. These are experimental drafts for professional review. Reproduction of reference outputs does not establish clinical validity.

You can also build a portable program update for an existing full bundle 9.0 installation without rebuilding the complete bundle.

Install the versioned SETUP or the identical LATEST file. Existing installations can also update from Settings. If GitHub is unavailable, the official distribution mirror can supply the installer.

## Reproduce the Windows installer

Use the [public 9.6.1 installer](https://github.com/drhenriquebraga/local-suite/releases/tag/v9.6.1) as the baseline. In this directory, use Python 3.12.10 for Windows x64 with zlib 1.3.1.

```powershell
python rebuild.py RADIOTERAPIA_AI_LOCAL_SUITE_SETUP_v9.6.1.zip RADIOTERAPIA_AI_LOCAL_SUITE_SETUP_v9.7.zip
```

Expected SHA-256: `1b6c409e2f7e2dbd85b5bf5e09216888d82719c96ecaaabefd03e038dac50641`.
