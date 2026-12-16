# Local Suite 9.6.1

For research and education only. Local Suite is not a medical device. Generated drafts require qualified review.

## Windows installation and updates

- Fix a failure at step 1/4 when a valid acceptance record was stored in a previous profile directory. The installer preserves the original and checks the current user, workstation, selected components and terms.
- Provide guidance for file locks, write restrictions and invalid records. Review terms again when needed.
- After you confirm the source of a newer official SETUP ZIP in Settings, the app checks local requirements. Compatible updates use the same PowerShell updater as online updates and reopen the app. If new resources are required, the offline installer requests the full bundle.
- The minimum transfer bundle remains 9.0.

## Updating an older installation

If dropping a ZIP into Settings does nothing on your existing version, use the built-in online update or open START_HERE_TO_INSTALL_LOCAL_SUITE.cmd from the new SETUP ZIP and choose Install / Update app on this machine. Some older clients cannot start their ZIP reader and need this first update through one of these routes. Keep your existing installation and configuration. A full offline bundle is a separate file.

## Reproduce the Windows installer

Use the [public 9.6 installer](https://github.com/drhenriquebraga/local-suite/releases/tag/v9.6) as the baseline. In this directory, use Python 3.12.10 for Windows x64 with zlib 1.3.1.

```powershell
python rebuild.py RADIOTERAPIA_AI_LOCAL_SUITE_SETUP_v9.6.zip RADIOTERAPIA_AI_LOCAL_SUITE_SETUP_v9.6.1.zip
```

Expected SHA-256: `8303773892126c4517afff1e33e02deaf9ebcc3ea3cecb72d3016b2e4b3d8676`.
