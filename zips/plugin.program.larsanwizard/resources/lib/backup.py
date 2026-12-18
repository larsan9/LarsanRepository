# -*- coding: utf-8 -*-
"""Copia de seguridad / restauración de la configuración (zip)."""
import os
import time
import zipfile
import xbmc
import xbmcvfs
from . import config

BACKUP_DIR = 'special://profile/addon_data/plugin.program.larsanwizard/backups/'
EXPORT_DIRS = ['/storage/emulated/0/Download/', '/sdcard/Download/']

# rutas relativas a userdata/addon_data/
ITEMS = [
    'script.skinvariables/nodes/%s' % config.SKIN_ID,   # menús y widgets
    '%s/settings.xml' % config.SKIN_ID,                  # ajustes del skin
    '%s/players' % config.TMDB_ID,                       # jugadores (Balandro)
    '%s/settings.xml' % config.TMDB_ID,                  # ajustes de TMDb Helper (jugador por defecto)
    'plugin.program.larsanwizard/settings.xml',
]


def _root():
    return xbmcvfs.translatePath('special://profile/addon_data/')


def create():
    """Crea el zip. Devuelve (ruta_zip, [copias_en_Download])."""
    xbmcvfs.mkdirs(BACKUP_DIR)
    name = 'larsanwizard_backup_%s.zip' % time.strftime('%Y%m%d_%H%M%S')
    real = xbmcvfs.translatePath(BACKUP_DIR + name)
    root = _root()
    count = 0
    with zipfile.ZipFile(real, 'w', zipfile.ZIP_DEFLATED) as z:
        for rel in ITEMS:
            full = os.path.join(root, rel)
            if os.path.isdir(full):
                for dp, _dn, fn in os.walk(full):
                    for f in fn:
                        fp = os.path.join(dp, f)
                        z.write(fp, os.path.relpath(fp, root))
                        count += 1
            elif os.path.isfile(full):
                z.write(full, rel)
                count += 1
    copies = []
    for d in EXPORT_DIRS:
        try:
            if xbmcvfs.copy(BACKUP_DIR + name, d + name):
                copies.append(d + name)
        except Exception:
            pass
    xbmc.log('[AF2Wizard] copia de seguridad: %d ficheros en %s' % (count, real), xbmc.LOGINFO)
    return BACKUP_DIR + name, copies, count


def list_backups():
    """Zips disponibles (carpeta del wizard + Download), más nuevos primero."""
    found = []
    for base in [BACKUP_DIR] + EXPORT_DIRS:
        try:
            if not xbmcvfs.exists(base):
                continue
            _d, files = xbmcvfs.listdir(base)
            found += [base + f for f in files if f.startswith('larsanwizard_backup_') and f.endswith('.zip')]
        except Exception:
            pass
    return sorted(found, key=lambda p: os.path.basename(p), reverse=True)


def restore(path):
    """Restaura un zip en userdata/addon_data. Devuelve nº de ficheros."""
    real = xbmcvfs.translatePath(path) if path.startswith('special://') else path
    root = _root()
    n = 0
    with zipfile.ZipFile(real) as z:
        for m in z.namelist():
            target = os.path.normpath(os.path.join(root, m))
            if not target.startswith(os.path.normpath(root)):  # protección contra rutas raras
                continue
            if m.endswith('/'):
                continue
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with open(target, 'wb') as out:
                out.write(z.read(m))
            n += 1
    return n
