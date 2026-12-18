# -*- coding: utf-8 -*-
"""Ajustes de Arctic Fuse 2 (verificados contra el código del skin, rama omega, v2.12.x):

* Asistente: Home.xml lo lanza si !Skin.HasSetting(Wizard.FirstRun)  ->  Skin.SetBool(Wizard.FirstRun).
* Tema 'Bright White' (blanco) y layout 'Detailed' (detallado): las mismas acciones que sus botones del asistente.
* Menú: se parte de la configuración prefabricada 'tmdb-basic' (la que copia el asistente con
  route=copy_menufolder) y se sustituye por Búsqueda / Películas / Series con 4 widgets.
"""
import copy
import hashlib
import json
import time
import xbmc
import xbmcvfs
from . import config

SKIN_DIR = 'special://home/addons/%s/' % config.SKIN_ID
PREBUILT = SKIN_DIR + 'shortcuts/prebuilt/tmdb-basic/'
NODES_DIR = 'special://profile/addon_data/%s/nodes/%s/' % (config.SKINVARIABLES_ID, config.SKIN_ID)
MENU_FILES = ('skinvariables-shortcut-sidemenu.json', 'skinvariables-shortcut-homemenu.json')
BAK = '.larsanwizard.bak'
WIDGET_ICON = 'special://skin/extras/icons/shapes.png'


def _log(msg):
    try:
        from . import installer
        installer.log(msg)
    except Exception:
        xbmc.log('[AF2Wizard] %s' % msg, xbmc.LOGINFO)


def _guid(text):
    return 'guid-' + hashlib.md5(text.encode('utf-8')).hexdigest()[:8]


def _read_json(path):
    f = xbmcvfs.File(path)
    try:
        return json.loads(f.read() or 'null')
    except Exception:
        return None
    finally:
        f.close()


def _write_json(path, data):
    f = xbmcvfs.File(path, 'w')
    try:
        f.write(json.dumps(data, indent=4, ensure_ascii=False))
    finally:
        f.close()


def list_nodes():
    if not xbmcvfs.exists(NODES_DIR):
        return []
    _d, files = xbmcvfs.listdir(NODES_DIR)
    return sorted(n for n in files if n.endswith('.json'))


# ---------- menú ----------

def _find(tpls, key):
    for it in tpls:
        if key in (it.get('path') or ''):
            return it
    return None


def _item(tpl, label, widgets, core_only=False):
    it = copy.deepcopy(tpl)
    if core_only:
        it = {k: it[k] for k in ('label', 'icon', 'path', 'target') if k in it}
    it['label'] = label
    it['guid'] = _guid('af2w-' + label)
    it['widgets'] = [{
        'label': name,
        'icon': WIDGET_ICON,
        'path': path,
        'widget_style': 'Poster',
        'target': 'videos',
        'guid': _guid('af2w-%s-%s' % (label, name)),
    } for name, path in widgets]
    return it


def build_menus():
    """{nombre_fichero: lista} a partir de las plantillas prefabricadas del skin."""
    src = {n: _read_json(PREBUILT + n) for n in MENU_FILES}
    if not all(isinstance(v, list) and v for v in src.values()):
        return None
    side, home = src[MENU_FILES[0]], src[MENU_FILES[1]]
    search_tpl = side[0]
    tpl = {
        'movies': _find(side, 'dir_movie') or side[1],
        'tv': _find(side, 'dir_tv') or side[2],
    }
    htpl = {
        'movies': _find(home, 'dir_movie') or tpl['movies'],
        'tv': _find(home, 'dir_tv') or tpl['tv'],
    }
    out = {}
    for name, templates, is_home in ((MENU_FILES[0], tpl, False), (MENU_FILES[1], htpl, True)):
        items = []
        for m in config.MENU:
            if m['kind'] == 'search':
                items.append(_item(search_tpl, m['label'], [], core_only=is_home))
            else:
                items.append(_item(templates[m['kind']], m['label'], m['widgets']))
        wiz = copy.deepcopy(config.WIZARD_ENTRY)
        wiz['guid'] = _guid('af2w-wizard')
        items.append(wiz)
        out[name] = items
    return out


def apply_menu():
    """Escribe los menús en la carpeta de nodos (con copia previa). Devuelve (ok, mensaje)."""
    if not xbmcvfs.exists(PREBUILT):
        return False, 'No existe %s (¿skin sin instalar?)' % PREBUILT
    menus = build_menus()
    if not menus:
        return False, 'No se pudieron leer las plantillas del skin'
    xbmcvfs.mkdirs(NODES_DIR)
    for name, data in menus.items():
        path = NODES_DIR + name
        if xbmcvfs.exists(path) and not xbmcvfs.exists(path + BAK):
            xbmcvfs.copy(path, path + BAK)
        _write_json(path, data)
        _log('menú escrito: %s (%d elementos)' % (path, len(data)))
    return True, NODES_DIR


# ---------- ajustes del skin (el skin debe estar activo) ----------

SKIN_SETTINGS = [
    # sin asistente
    'Skin.SetBool(Wizard.FirstRun)',
    # tema Bright White (blanco): Action_Scheme_Onclick_Bright
    'Skin.Reset(focuscolor.name)',
    'Skin.Reset(gradientcolor.name)',
    'Skin.Reset(DisableMonochromeHighlight)',
    'Skin.Reset(RevertSelectedText)',
    'Skin.Reset(Background.DialogImage)',
    'Skin.SetString(Background.Image,special://skin/extras/backgrounds/blur/purple_blur.jpg)',
    # layout Detailed (botón 'Detailed' del asistente: como Basic pero con información detallada)
    'Skin.Reset(Hub.Home.ReplaceWindow)',
    'Skin.SetBool(Hub.Home.DisableSubmenu)',
    'Skin.SetBool(Hub.Home.EnableDetailedInformation)',
]


def apply_skin_settings():
    for cmd in SKIN_SETTINGS:
        xbmc.executebuiltin(cmd)
        xbmc.sleep(100)
    # avisa a skinvariables de que debe reconstruir los menús
    stamp = time.strftime('%Y-%m-%d_%H:%M:%S')
    xbmc.executebuiltin('Skin.SetString(Shortcuts.RebuildDateTime,%s)' % stamp)
    _log('ajustes de skin aplicados (sin asistente, Bright White, layout Detailed)')


def apply_all():
    """Menú + ajustes. Devuelve (ok, mensaje). El skin debe estar activo."""
    ok, info = apply_menu()
    if not ok:
        return False, info
    apply_skin_settings()
    return True, info


def restore_backup():
    done = False
    for name in MENU_FILES:
        bak = NODES_DIR + name + BAK
        if xbmcvfs.exists(bak):
            xbmcvfs.copy(bak, NODES_DIR + name)
            done = True
    return done


def describe():
    out = ['Skin activo: %s' % ('AF2' if xbmc.getCondVisibility('System.HasAddon(%s)' % config.SKIN_ID) else 'no instalado'),
           'Asistente desactivado (Wizard.FirstRun): %s' % bool(xbmc.getCondVisibility('Skin.HasSetting(Wizard.FirstRun)')),
           'Plantillas del skin (tmdb-basic): %s' % ('sí' if xbmcvfs.exists(PREBUILT) else 'NO'),
           'Carpeta de nodos: %s' % NODES_DIR]
    names = list_nodes()
    if not names:
        out.append('(sin ficheros de menú todavía)')
    for name in names:
        data = _read_json(NODES_DIR + name)
        if isinstance(data, list):
            out.append('%s: %s' % (name, [(i.get('label'), len(i.get('widgets') or [])) for i in data if isinstance(i, dict)]))
        else:
            out.append('%s: formato inesperado' % name)
    return '\n'.join(out)


def reload_skin():
    xbmc.executebuiltin('ReloadSkin()')
