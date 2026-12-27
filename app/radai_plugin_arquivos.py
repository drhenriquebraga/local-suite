from pathlib import Path, PureWindowsPath
import stat


def _inside(root, relative):
    if not isinstance(relative, str) or not relative:
        raise ValueError('Caminho inválido.')
    parts = relative.replace(chr(92), '/').split('/')
    win = PureWindowsPath(relative)
    reserved = {'CON', 'PRN', 'AUX', 'NUL'} | {p + str(i) for p in ('COM', 'LPT') for i in range(1,10)}
    if (win.drive or win.root or any(p in ('', '.', '..') or p.endswith((' ', '.')) or
            p.split('.')[0].upper() in reserved for p in parts) or
            any(ord(c) < 32 or c in '<>:"|?*' for c in relative)):
        raise ValueError('Caminho fora do pacote.')
    root = Path(root).absolute()
    path = root.joinpath(*parts)
    for parent in (path, *path.parents):
        try:
            info = parent.lstat()
        except FileNotFoundError:
            pass
        else:
            if stat.S_ISLNK(info.st_mode) or getattr(info, 'st_file_attributes', 0) & 0x400:
                raise ValueError('Links não são permitidos na instalação.')
        if parent == root:
            break
    if not path.resolve().is_relative_to(root.resolve()):
        raise ValueError('Caminho fora da instalação.')
    return path


def archive_prefix(archive):
    candidates = [row.filename[:-len('release-manifest.json')]
                  for row in archive.infolist() if not row.is_dir()
                  and row.filename.split('/')[-1] == 'release-manifest.json'
                  and row.filename.count('/') <= 2]
    if len(candidates) != 1:
        raise ValueError('Escolha um ZIP que contenha apenas um plugin.')
    return candidates[0]
