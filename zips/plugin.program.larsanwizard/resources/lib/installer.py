# -*- coding: utf-8 -*-
"""Instalación de repositorios, addons y cambio de skin."""
import io
import json
import re
import threading
import time
import urllib.request
import xml.etree.ElementTree as ET
import zipfile

import xbmc
import xbmcvfs
from . import config

UA = {'User-Agent': 'Kodi AF2Wizard'}
LOG_FILE = 'special://profile/addon_data/plugin.program.larsanwizard/last_run.log'
_LINES = []


def log(msg):
    _LINES.append('%s %s' % (time.strftime('%H:%M:%S'), msg))
    xbmc.log('[AF2Wizard] %s' % msg, xbmc.LOGINFO)
    try:
        save_log()  # log siempre al día, por si Kodi se queda colgado
    except Exception:
        pass


def save_log():
    xbmcvfs.mkdirs('special://profile/addon_data/plugin.program.larsanwizard/')
    f = xbmcvfs.File(LOG_FILE, 'w')
    try:
        f.write('\n'.join(_LINES))
    finally:
        f.close()
    return LOG_FILE


EXPORT_DIRS = [
    '/storage/emulated/0/Download/',
    '/sdcard/Download/',
    '/storage/emulated/0/Downloads/',
    'special://home/',
]


def read_log():
    """Log del wizard + líneas relevantes de kodi.log (errores y [AF2Wizard])."""
    out = []
    f = xbmcvfs.File(LOG_FILE)
    try:
        out.append(f.read() or '(sin log del wizard)')
    finally:
        f.close()
    try:
        k = xbmcvfs.File('special://logpath/kodi.log')
        try:
            lines = (k.read() or '').splitlines()
        finally:
            k.close()
        rel = [l for l in lines if 'AF2Wizard' in l or 'ERROR' in l or 'plugin.program.larsanwizard' in l]
        out.append('\n--- kodi.log (filtrado) ---\n' + '\n'.join(rel[-80:]))
    except Exception as exc:
        out.append('\n(no se pudo leer kodi.log: %s)' % exc)
    return '\n'.join(out)


def export_log():
    """Copia el log a la carpeta Download. Devuelve las rutas donde se pudo escribir."""
    text = read_log()
    done = []
    for base in EXPORT_DIRS:
        try:
            path = base + 'larsanwizard_log.txt'
            f = xbmcvfs.File(path, 'w')
            try:
                ok = f.write(text)
            finally:
                f.close()
            if ok and xbmcvfs.exists(path):
                done.append(path)
        except Exception as exc:
            xbmc.log('[AF2Wizard] export %s: %s' % (base, exc), xbmc.LOGINFO)
    return done


def has_addon(addon_id):
    return xbmc.getCondVisibility('System.HasAddon(%s)' % addon_id)


def _rpc(method, params):
    req = {'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params}
    return json.loads(xbmc.executeJSONRPC(json.dumps(req)))


def set_setting(setting, value, timeout=20):
    """SetSettingValue en un hilo: Kodi puede abrir un diálogo Sí/No que bloquearía la llamada."""
    result = {}

    def run():
        result['r'] = _rpc('Settings.SetSettingValue', {'setting': setting, 'value': value})

    t = threading.Thread(target=run)
    t.start()
    end = time.time() + timeout
    while t.is_alive() and time.time() < end:
        if xbmc.getCondVisibility('Window.IsActive(yesnodialog)'):
            xbmc.executebuiltin('SendClick(11)')
        _sleep(300)
    ok = not t.is_alive() and 'error' not in (result.get('r') or {'error': 1})
    log('ajuste %s -> %s' % (setting, 'ok' if ok else 'sin confirmar'))
    return ok


def enable(addon_id):
    _rpc('Addons.SetAddonEnabled', {'addonid': addon_id, 'enabled': True})


def _get(url):
    return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30).read()


class Cancelled(Exception):
    pass


_MON = None


def _sleep(ms):
    """Pausa que se interrumpe si Kodi pide cerrar el script (evita el 'script didn't stop in 5 seconds')."""
    global _MON
    if _MON is None:
        _MON = xbmc.Monitor()
    if _MON.waitForAbort(ms / 1000.0):
        raise Cancelled()


def _packages_sig():
    """Firma de las descargas en curso: cambia mientras Kodi baja/instala algo."""
    base = 'special://home/addons/packages/'
    sig = []
    try:
        _dirs, files = xbmcvfs.listdir(base)
        for name in files:
            try:
                sig.append((name, xbmcvfs.Stat(base + name).st_size()))
            except Exception:
                sig.append((name, 0))
    except Exception:
        pass
    return tuple(sorted(sig))


def wait_installs(ids, progress=None, cap=1500, idle=120):
    """Espera a que Kodi instale todos los ids. Sigue esperando mientras haya actividad
    (instalaciones nuevas o descargas creciendo); se rinde tras `idle` s sin cambios o `cap` s en total."""
    ids = list(ids)
    start = last_change = last_refire = time.time()
    last_sig = None
    while True:
        left = [i for i in ids if not has_addon(i)]
        if not left:
            return []
        sig = (len(left), _packages_sig())
        if sig != last_sig:
            last_sig, last_change = sig, time.time()
        if time.time() - start > cap or time.time() - last_change > idle:
            log('espera agotada; faltan: %s' % left)
            return left
        if time.time() - last_refire > 25:
            last_refire = time.time()
            xbmc.executebuiltin('UpdateAddonRepos')
            for addon_id in left:
                if _is_available(addon_id):
                    log('reintentando InstallAddon(%s)' % addon_id)
                    xbmc.executebuiltin('InstallAddon(%s)' % addon_id)
        done = len(ids) - len(left)
        if progress and progress(30 + int(60 * done / float(len(ids))),
                                 'Instalando (%d/%d): %s' % (done, len(ids), ', '.join(left))) is False:
            raise Cancelled()
        if xbmc.getCondVisibility('Window.IsActive(yesnodialog)'):
            xbmc.executebuiltin('SendClick(11)')
        _sleep(1000)


def _download(url, cb=None):
    """Descarga por trozos. cb(bytes_leidos, total) -> False para cancelar."""
    resp = urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30)
    total = int(resp.headers.get('Content-Length') or 0)
    buf = io.BytesIO()
    read = 0
    last = 0
    while True:
        chunk = resp.read(65536)
        if not chunk:
            break
        buf.write(chunk)
        read += len(chunk)
        if cb and time.time() - last > 1:
            last = time.time()
            if cb(read, total) is False:
                raise Cancelled()
    log('descargados %.1f MB de %s' % (read / 1048576.0, url))
    return buf.getvalue()


class AutoConfirm(threading.Thread):
    """Acepta los diálogos Sí/No de Kodi (p. ej. '¿Instalar este addon?') comprobando cada 150 ms,
    para que no desaparezcan antes de que el usuario pueda responder."""

    def __init__(self):
        threading.Thread.__init__(self)
        self.daemon = True
        self._stop_flag = False

    def stop(self):
        self._stop_flag = True

    def run(self):
        while not self._stop_flag:
            try:
                if xbmc.getCondVisibility('Window.IsActive(yesnodialog)'):
                    head = xbmc.getInfoLabel('Control.GetLabel(1)')
                    body = xbmc.getInfoLabel('Control.GetLabel(9)')
                    xbmc.executebuiltin('SendClick(10100,11)')  # ventana Sí/No explícita
                    xbmc.sleep(400)
                    if xbmc.getCondVisibility('Window.IsActive(yesnodialog)'):
                        xbmc.executebuiltin('Action(Select)')  # el botón enfocado suele ser "Sí"
                    log('diálogo aceptado: %s | %s' % (head, body[:80]))
                    xbmc.sleep(600)
                elif xbmc.getCondVisibility('Window.IsActive(addoninformation)'):
                    xbmc.executebuiltin('SendClick(10146,6)')  # botón "Instalar" de la ficha del addon
                    log('ficha de addon: pulsado Instalar')
                    xbmc.sleep(1000)
            except Exception:
                pass
            xbmc.sleep(150)


def prepare_kodi():
    """Ajustes de Kodi necesarios.

    - addons.updatemode=1: "Actualizar add-ons oficiales desde: cualquier repositorio". Sin esto Kodi
      no instala TMDb Helper/recursos desde el repo de jurialmunkey cuando también existen en el oficial.
    - addons.unknownsources: orígenes desconocidos.
    - services.esenabled: control remoto desde aplicaciones (Elementum).
    """
    set_setting('addons.unknownsources', True, 15)
    set_setting('addons.updatemode', 1, 15)
    set_setting('services.esenabled', True, 10)


def _wait_installed(addon_id, timeout):
    end = time.time() + timeout
    while time.time() < end:
        if has_addon(addon_id):
            return True
        _sleep(500)
    return False


def _is_available(addon_id):
    """True si algún repositorio instalado ofrece este addon."""
    r = _rpc('Addons.GetAddonDetails', {'addonid': addon_id, 'properties': ['version']})
    return 'error' not in r and 'result' in r


def wait_available(addon_id, timeout=90):
    end = time.time() + timeout
    last_refresh = 0
    while time.time() < end:
        if _is_available(addon_id):
            return True
        if time.time() - last_refresh > 20:
            xbmc.executebuiltin('UpdateAddonRepos')
            last_refresh = time.time()
        _sleep(2000)
    return False


# ---------- repositorios ----------

def _github_assets(slug):
    return json.loads(_get('https://api.github.com/repos/%s/releases/latest' % slug))


def _github_zip(repo):
    try:
        data = _github_assets(repo['github'])
        for asset in data.get('assets', []):
            if re.match(repo['pattern'], asset['name']):
                return asset['browser_download_url']
    except Exception as exc:
        log('API GitHub falló (%s): %s' % (repo['github'], exc))
    return None


def _github_contents_zip(repo):
    """Zip de versión más alta en la raíz de un repo de GitHub."""
    try:
        items = json.loads(_get('https://api.github.com/repos/%s/contents/' % repo['github_contents']))
        best = None
        for it in items:
            name = it.get('name', '')
            if re.match(repo['pattern'], name) and it.get('download_url'):
                ver = [int(x) for x in re.findall(r'\d+', name.split('-')[-1])]
                if not best or ver > best[0]:
                    best = (ver, it['download_url'])
        if best:
            return best[1]
    except Exception as exc:
        log('API GitHub contents falló (%s): %s' % (repo['github_contents'], exc))
    return None


def _zip_url(repo, override):
    if override:
        return override
    if repo.get('github_contents'):
        return _github_contents_zip(repo) or repo.get('zip')
    if repo.get('github'):
        return _github_zip(repo) or repo.get('zip')
    return repo.get('zip')


def _extract(data, addon_id=None):
    """Extrae un zip en addons/. Si addon_id, fuerza ese nombre de carpeta raíz (zipball de GitHub)."""
    dest = xbmcvfs.translatePath('special://home/addons/')
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        if not addon_id:
            z.extractall(dest)
            return
        import os
        for name in z.namelist():
            parts = name.split('/', 1)
            if len(parts) < 2 or not parts[1]:
                continue
            target = os.path.join(dest, addon_id, parts[1])
            if name.endswith('/'):
                os.makedirs(target, exist_ok=True)
            else:
                os.makedirs(os.path.dirname(target), exist_ok=True)
                with open(target, 'wb') as out:
                    out.write(z.read(name))


def _write_synthetic_repo(repo):
    s = repo['synthetic']
    xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        '<addon id="{id}" name="{name}" version="1.0.0" provider-name="LarsanWizard">\n'
        '  <extension point="xbmc.addon.repository" name="{name}">\n'
        '    <dir>\n'
        '      <info compressed="false">{info}</info>\n'
        '      <checksum>{checksum}</checksum>\n'
        '      <datadir zip="true">{datadir}</datadir>\n'
        '    </dir>\n'
        '  </extension>\n'
        '  <extension point="xbmc.addon.metadata">\n'
        '    <summary>{name}</summary>\n'
        '    <description>Repositorio creado por LarsanWizard.</description>\n'
        '    <platform>all</platform>\n'
        '  </extension>\n'
        '</addon>\n'
    ).format(id=repo['id'], name=repo['name'], **s)
    folder = 'special://home/addons/%s/' % repo['id']
    xbmcvfs.mkdirs(folder)
    f = xbmcvfs.File(folder + 'addon.xml', 'w')
    try:
        f.write(xml)
    finally:
        f.close()


def ensure_repo(key, settings):
    repo = config.REPOS[key]
    if has_addon(repo['id']):
        enable(repo['id'])
        log('repo %s ya instalado' % key)
        return True
    try:
        override = settings.getSetting(repo['setting']).strip()
        if repo.get('synthetic') and not override:
            _write_synthetic_repo(repo)
            log('repo %s creado (sintético)' % key)
        else:
            url = _zip_url(repo, override)
            if not url:
                log('repo %s: sin URL' % key)
                return False
            log('repo %s: descargando %s' % (key, url))
            _extract(_get(url))
        xbmc.executebuiltin('UpdateLocalAddons', True)
        if not _wait_installed(repo['id'], 30):
            log('repo %s: Kodi no lo detecta tras copiarlo' % key)
            return False
        enable(repo['id'])
        xbmc.executebuiltin('UpdateAddonRepos')
        log('repo %s OK' % key)
        return True
    except Exception as exc:
        log('repo %s: error %s' % (key, exc))
        return False


# ---------- addons ----------

def install_addon(addon_id, timeout=300):
    """Espera a que el repo lo ofrezca, lanza InstallAddon y confirma los diálogos Sí/No."""
    if has_addon(addon_id):
        enable(addon_id)
        return True
    if not wait_available(addon_id, 90):
        log('%s: ningún repositorio lo ofrece' % addon_id)
        return False
    xbmc.executebuiltin('InstallAddon(%s)' % addon_id)
    end = time.time() + timeout
    while time.time() < end:
        if has_addon(addon_id):
            enable(addon_id)
            log('%s instalado' % addon_id)
            return True
        if xbmc.getCondVisibility('Window.IsActive(yesnodialog)'):
            xbmc.executebuiltin('SendClick(11)')
        _sleep(500)
    log('%s: InstallAddon no terminó en %ss' % (addon_id, timeout))
    return False


def _dependencies_of(addon_id):
    path = xbmcvfs.translatePath('special://home/addons/%s/addon.xml' % addon_id)
    try:
        root = ET.parse(path).getroot()
    except Exception as exc:
        log('no se pudo leer addon.xml de %s: %s' % (addon_id, exc))
        return []
    deps = []
    for imp in root.iter('import'):
        dep = imp.get('addon', '')
        if dep and not dep.startswith(('xbmc.', 'kodi.')) and imp.get('optional') != 'true':
            deps.append(dep)
    return deps


def install_skin_from_github(progress=None):
    """Skin desde el último release de GitHub (AF2 está archivado y ya no está en los repos)."""
    log('probando GitHub %s' % config.SKIN_GITHUB)

    def cb(read, total):
        mb = read / 1048576.0
        text = 'Descargando skin: %.1f MB' % mb + (' de %.1f MB' % (total / 1048576.0) if total else '')
        return progress(48, text) if progress else True

    try:
        data = _github_assets(config.SKIN_GITHUB)
        asset = next((a for a in data.get('assets', [])
                      if a['name'].startswith(config.SKIN_ID) and a['name'].endswith('.zip')), None)
        t0 = time.time()
        if asset:
            log('skin: asset %s' % asset['name'])
            blob = _download(asset['browser_download_url'], cb)
        else:
            log('skin: sin asset zip, usando zipball')
            blob = _download(data['zipball_url'], cb)
        log('skin: descarga en %.0f s; extrayendo' % (time.time() - t0))
        if progress:
            progress(48, 'Extrayendo el skin (puede tardar)...')
        t0 = time.time()
        _extract(blob, addon_id=None if asset else config.SKIN_ID)
        log('skin: extraído en %.0f s' % (time.time() - t0))
        if progress:
            progress(49, 'Registrando el skin en Kodi...')
        xbmc.executebuiltin('UpdateLocalAddons', True)
        _sleep(2000)
        deps = [d for d in _dependencies_of(config.SKIN_ID) if not has_addon(d)]
        log('skin: dependencias por instalar: %s' % deps)
        install_deps(deps, progress)
        log('skin: dependencias que faltan: %s' % [d for d in deps if not has_addon(d)])
        enable(config.SKIN_ID)
        return has_addon(config.SKIN_ID)
    except Cancelled:
        log('skin: cancelado por el usuario')
        return False
    except Exception as exc:
        log('skin GitHub: error %s' % exc)
        return False


def install_deps(deps, progress=None):
    """Dependencias de un addon: primero instalación directa (sin diálogos), luego método de Kodi."""
    from . import direct
    deps = [d for d in deps if not has_addon(d)]
    if deps and direct.CATALOG:
        direct.install(deps, direct.CATALOG, progress)
        deps = [d for d in deps if not has_addon(d)]
    for dep in deps:
        xbmc.executebuiltin('InstallAddon(%s)' % dep)
        _sleep(800)
    if deps:
        wait_installs(deps, progress)


def install_from_branch_zip(addon_id, url, progress=None, rename=True):
    """Instala un addon desde un zip de rama de GitHub (carpeta raíz renombrada) y sus dependencias."""
    log('%s: instalando desde %s' % (addon_id, url))
    try:
        def cb(read, total):
            return progress(48, '%s desde GitHub: %.1f MB' % (addon_id, read / 1048576.0)) if progress else True
        _extract(_download(url, cb), addon_id=addon_id if rename else None)
        xbmc.executebuiltin('UpdateLocalAddons', True)
        _sleep(2000)
        deps = [d for d in _dependencies_of(addon_id) if not has_addon(d)]
        log('%s: dependencias por instalar: %s' % (addon_id, deps))
        install_deps(deps, progress)
        enable(addon_id)
        return has_addon(addon_id)
    except Cancelled:
        raise
    except Exception as exc:
        log('%s: error %s' % (addon_id, exc))
        return False


def _pending(ids):
    return [i for i in ids if not has_addon(i)]


def install_dependencies(settings, progress=None):
    """Instala repos y addons. Devuelve lista de textos con lo que falló.

    progress(pct, texto) -> False si el usuario cancela. Se puede volver a ejecutar:
    lo ya instalado se salta.
    """
    def step(pct, text):
        log(text)
        return progress(pct, text) if progress else True

    problems = []
    auto = AutoConfirm()
    auto.start()
    try:
        step(2, 'Preparando Kodi...')
        prepare_kodi()

        # 1) repositorios
        for n, key in enumerate(('jurial', 'balandro', 'elementum')):
            if not step(5 + n * 8, 'Repositorio %s...' % key):
                return ['cancelado']
            if not ensure_repo(key, settings):
                problems.append('repositorio %s' % key)

        # 2) instalación DIRECTA (sin diálogos): índices -> dependencias -> zip -> addons/
        from . import direct
        step(25, 'Leyendo índices de los repositorios...')
        others = []
        for repo_id in ('repository.jurialmunkey', 'repository.balandro', 'repository.elementumorg'):
            if has_addon(repo_id):
                others += direct.repo_sources(repo_id)
        catalog = direct.fetch_catalog(direct.official_sources(), others)
        targets = [config.TMDB_ID, config.BALANDRO_ID, config.ELEMENTUM_ID, config.SKIN_ID]
        direct.install(targets, catalog, progress)

        # 2b) lo que no se pudo por la vía directa: método de Kodi (InstallAddon), con aceptación automática
        todo = _pending(list(config.DEPENDENCIES))
        step(25, 'Leyendo índices de los repositorios...')
        xbmc.executebuiltin('UpdateAddonRepos')
        end = time.time() + 30
        available = set()
        while time.time() < end and len(available) < len(todo):
            available = set(i for i in todo if _is_available(i))
            _sleep(1500)
        log('visibles en repos: %s; no visibles: %s' % (sorted(available), sorted(set(todo) - available)))

        # 3) lanzar TODO lo pendiente y esperar mientras Kodi siga trabajando
        for addon_id in todo:
            xbmc.executebuiltin('InstallAddon(%s)' % addon_id)
            _sleep(800)
        wait_installs(todo, progress)
        for addon_id in todo:
            if has_addon(addon_id):
                enable(addon_id)

        # 3b) TMDb Helper: si Kodi no lo instaló desde los repos, rama nexus de GitHub
        if not has_addon(config.TMDB_ID):
            step(46, 'TMDb Helper no se instaló desde los repos; probando GitHub...')
            install_from_branch_zip(config.TMDB_ID, config.TMDB_FALLBACK_ZIP, progress)

        # 4) el skin: desde el repo si estuviera; si no, desde GitHub
        if not has_addon(config.SKIN_ID):
            step(45, 'Descargando skin desde GitHub...')
            install_skin_from_github(progress)
    except Cancelled:
        log('cancelado (o Kodi cerró el script)')
        return ['cancelado']
    finally:
        auto.stop()

    for addon_id in list(config.DEPENDENCIES) + [config.SKIN_ID]:
        if not has_addon(addon_id):
            problems.append(addon_id)
    log('resultado: %s' % (problems or 'todo instalado'))
    log('estado: ' + ' | '.join(status_lines()))
    return problems


def active_skin():
    r = _rpc('Settings.GetSettingValue', {'setting': 'lookandfeel.skin'})
    return (r.get('result') or {}).get('value')


def status_lines():
    names = [
        ('repository.jurialmunkey', 'Repo jurialmunkey'),
        ('repository.balandro', 'Repo Balandro'),
        ('repository.elementumorg', 'Repo Elementum'),
        (config.TMDB_ID, 'TMDb Helper'),
        (config.BALANDRO_ID, 'Balandro'),
        (config.ELEMENTUM_ID, 'Elementum'),
        (config.SKIN_ID, 'Arctic Fuse 2'),
    ]
    return ['%s: %s' % (label, 'OK' if has_addon(aid) else 'FALTA') for aid, label in names]


def switch_skin():
    """Activa el skin y devuelve True si queda activo (acepta solo el aviso '¿mantener este skin?')."""
    if active_skin() == config.SKIN_ID:
        log('skin ya activo')
        return True
    auto = AutoConfirm()
    auto.start()
    try:
        set_setting('lookandfeel.skin', config.SKIN_ID, 25)
        for _ in range(40):  # ~12 s: deja pasar el aviso de confirmación y su cuenta atrás
            _sleep(300)
        current = active_skin()
    finally:
        auto.stop()
    log('skin activo tras el cambio: %s' % current)
    return current == config.SKIN_ID
