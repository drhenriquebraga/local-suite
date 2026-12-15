# Local Suite 9.5.1

This update fixes THE FORGE on workstations upgraded from an earlier release. The updater now installs the portal page, styles, scripts, offline helper and GPU guide together, and checks each installed file against the package using SHA-256.

The review reminder and author credit are centered together again on the Local Suite home screen.

If you see oversized icons or a missing layout in THE FORGE, use **Update now** in Local Suite. There is no need to download model weights again for this fix.

## Reproduce the Windows installer

Use the [public 9.5 installer](https://github.com/drhenriquebraga/local-suite/releases/tag/v9.5) as the baseline. In this directory, use Python 3.12.10 for Windows x64 with zlib 1.3.1.

```powershell
python rebuild.py RADIOTERAPIA_AI_LOCAL_SUITE_SETUP_v9.5.zip RADIOTERAPIA_AI_LOCAL_SUITE_SETUP_v9.5.1.zip
```

Expected SHA-256: `5b67e757dc00d6d507dde65d692514f3bccb6ebfcf9154094b9fa0ffce7c9f6f`.
