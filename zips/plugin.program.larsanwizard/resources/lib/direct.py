# -*- coding: utf-8 -*-
"""Instalación DIRECTA de addons (sin diálogos de Kodi).

Lee los índices (addons.xml) de los repositorios, resuelve las dependencias, descarga los zip y los
descomprime en addons/. Así no hay ningún "¿Instalar este addon?" que responder.
"""
import gzip
import re
import xml.etree.ElementTree as ET

import xbmc
import xbmcvfs
from . import config, installer

CODENAMES = {19: 'matrix', 20: 'nexus', 21: 'omega', 22: 'piers', 23: 'quark'}


def kodi_major():
    m = re.match(r'(\d+)', xbmc.getInfoLabel('System.BuildVersion') or '')
    return int(m.group(1)) if m else 21


def codename():
    return CODENAMES.get(kodi_major(), 'omega')


def _vkey(version):
    return [int(x) for x in re.findall(r'\d+', version or '0')]


def _platform_ok(text):
    plat = (text or 'all').strip().lower()
    if plat in ('', 'all'):
        return True
    if xbmc.getCondVisibility('System.Platform.Android'):
        return 'android' in plat
    if xbmc.getCondVisibility('System.Platform.Windows'):
        return 'windows' in plat or 'win' in plat
    if xbmc.getCondVisibility('System.Platform.Linux'):
        return 'linux' in plat
    return False


def official_sources():
    c = codename()
    return [
        {'info': 'https://mirrors.kodi.tv/addons/%s/addons.xml.gz' % c,
         'datadir': 'https://mirrors.kodi.tv/addons/%s/' % c},
        {'info': 'https://mirrors.mit.edu/kodi/addons/%s/addons.xml.gz' % c,
         'datadir': 'https://mirrors.mit.edu/kodi/addons/%s/' % c},
    ]


def repo_sources(repo_id):
    """Índices que declara un addon-repositorio ya instalado (lee su addon.xml)."""
    path = xbmcvfs.translatePath('special://home/addons/%s/addon.xml' % repo_id)
    out = []
    try:
        root = ET.parse(path).getroot()
    except Exception as exc:
        installer.log('direct: no se pudo leer %s: %s' % (path, exc))
        return out
    for d in root.iter('dir'):
        info, datadir = d.find('info'), d.find('datadir')
        if info is None or datadir is None or not (info.text or '').strip():
            continue
        out.append({'info': info.text.strip(), 'datadir': datadir.text.strip()})
    # si hay varias carpetas (nexus/omega/piers...), preferir la de nuestra versión de Kodi
    pref = [s for s in out if codename() in s['info'] or codename() in s['datadir']]
    return pref or out


CATALOG = {}


def _load(src, cat):
    """Añade al catálogo los addons de un índice. Devuelve cuántos añadió/actualizó (0 si falló)."""
    try:
        raw = installer._get(src['info'])
        if src['info'].endswith('.gz') or raw[:2] == b'\x1f\x8b':
            raw = gzip.decompress(raw)
        root = ET.fromstring(raw)
    except Exception as exc:
        installer.log('direct: índice %s falló: %s' % (src['info'], exc))
        return 0
    n = 0
    for a in root.iter('addon'):
        aid = a.get('id')
        if not aid:
            continue
        plat = None
        for ext in a.findall('extension'):
            if ext.get('point') == 'xbmc.addon.metadata':
                p = ext.find('platform')
                plat = p.text if p is not None else None
        if not _platform_ok(plat):
            continue
        ver = a.get('version')
        req = []
        r = a.find('requires')
        if r is not None:
            for imp in r.findall('import'):
                if imp.get('optional') != 'true' and imp.get('addon'):
                    req.append(imp.get('addon'))
        cur = cat.get(aid)
        if not cur or _vkey(ver) > _vkey(cur['version']):
            cat[aid] = {'version': ver, 'datadir': src['datadir'], 'requires': req}
            n += 1
    installer.log('direct: %d addons leídos de %s' % (n, src['info']))
    return n


def fetch_catalog(official, others):
    """{id: {'version', 'datadir', 'requires'}}: versión más alta de cada addon entre todos los índices.
    De los espejos oficiales se usa el primero que responda."""
    global CATALOG
    cat = {}
    for src in official:
        if _load(src, cat):
            break
    for src in others:
        _load(src, cat)
    CATALOG = cat
    return cat


def plan(targets, catalog):
    """Lista ordenada (dependencias primero) de ids a instalar y lista de ids no encontrados."""
    order, seen, missing = [], set(), []

    def visit(aid):
        if aid in seen:
            return
        seen.add(aid)
        if aid.startswith(('xbmc.', 'kodi.')) or installer.has_addon(aid):
            return
        entry = catalog.get(aid)
        if not entry:
            missing.append(aid)
            return
        for dep in entry['requires']:
            visit(dep)
        order.append(aid)

    for t in targets:
        visit(t)
    return order, missing


def install(targets, catalog, progress=None):
    """Descarga e instala. Devuelve (instalados, fallidos, no_encontrados)."""
    order, missing = plan(targets, catalog)
    installer.log('direct: plan %s; no encontrados %s' % (order, missing))
    done, failed = [], []
    for n, aid in enumerate(order):
        e = catalog[aid]
        url = '%s%s/%s-%s.zip' % (e['datadir'], aid, aid, e['version'])
        pct = 30 + int(15 * n / float(max(len(order), 1)))

        def cb(read, total, aid=aid, pct=pct):
            return progress(pct, '%s (%d/%d): %.1f MB' % (aid, n + 1, len(order), read / 1048576.0)) \
                if progress else True
        try:
            installer._extract(installer._download(url, cb))
            done.append(aid)
        except installer.Cancelled:
            raise
        except Exception as exc:
            installer.log('direct: %s falló (%s): %s' % (aid, url, exc))
            failed.append(aid)
    if done:
        xbmc.executebuiltin('UpdateLocalAddons', True)
        installer._sleep(2500)
        for aid in done:
            installer.enable(aid)
    installer.log('direct: instalados %s; fallidos %s' % (done, failed))
    return done, failed, missing
