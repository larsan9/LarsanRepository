# -*- coding: utf-8 -*-
"""Jugador Balandro para TMDb Helper."""
import json
import xml.etree.ElementTree as ET
import xbmc
import xbmcaddon
import xbmcvfs
from . import config

PLAYERS_DIR = 'special://profile/addon_data/%s/players/' % config.TMDB_ID
PLAYER_FILE = 'balandro_search.json'
DEFAULT_SEARCH_URL = ('plugin://plugin.video.balandro/?search_text={title_url+}'
                      '&channel=search&action=new_search&mode=all')


def _normalise(search_url):
    if not search_url:
        return DEFAULT_SEARCH_URL
    return search_url


def build_player(search_url):
    movie_url = _normalise(search_url)
    episode_url = movie_url.replace('{title_url+}', '{showname_url+}').replace(
        '{title_url}', '{showname_url}')
    return {
        'name': 'Balandro (búsqueda)',
        'plugin': config.BALANDRO_ID,
        'priority': 1,
        'is_resolvable': 'false',
        'search_movie': movie_url,
        'search_episode': episode_url,
    }


def install_player(search_url):
    xbmcvfs.mkdirs(PLAYERS_DIR)
    path = PLAYERS_DIR + PLAYER_FILE
    f = xbmcvfs.File(path, 'w')
    try:
        f.write(json.dumps(build_player(search_url), indent=2, ensure_ascii=False))
    finally:
        f.close()
    xbmc.log('[LarsanWizard] jugador Balandro escrito en %s' % path, xbmc.LOGINFO)
    return path


def set_tmdb_language():
    """Fija el ajuste propio de TMDb Helper: Spanish (Spain)."""
    try:
        addon = xbmcaddon.Addon(config.TMDB_ID)
        # En TMDb Helper, el ajuste 'language' usa 20 para Spanish (Spain).
        addon.setSetting('language', '20')
        return addon.getSetting('language') == '20'
    except Exception as exc:
        xbmc.log('[LarsanWizard] no se pudo fijar el idioma de TMDb Helper: %s' % exc, xbmc.LOGWARNING)
        return False


def set_default():
    try:
        addon = xbmcaddon.Addon(config.TMDB_ID)
        addon.setSetting('default_player_movies', '%s search_movie' % PLAYER_FILE)
        addon.setSetting('default_player_episodes', '%s search_episode' % PLAYER_FILE)
        return True
    except Exception as exc:
        xbmc.log('[LarsanWizard] no se pudo fijar el jugador por defecto: %s' % exc, xbmc.LOGINFO)
        return False


def balandro_test_url(title='Matrix'):
    return _normalise('').replace('{title_url+}', title.replace(' ', '+'))


def describe():
    def active(addon_id):
        return bool(xbmc.getCondVisibility('System.AddonIsEnabled(%s)' % addon_id))

    out = ['Balandro instalado y activo: %s' % active(config.BALANDRO_ID),
           'TMDb Helper instalado y activo: %s' % active(config.TMDB_ID)]
    path = PLAYERS_DIR + PLAYER_FILE
    out.append('Fichero del jugador: %s' % ('existe' if xbmcvfs.exists(path) else 'NO EXISTE (%s)' % path))
    try:
        addon = xbmcaddon.Addon(config.TMDB_ID)
        out.append('Jugador por defecto (películas): %r' % addon.getSetting('default_player_movies'))
        out.append('Jugador por defecto (episodios): %r' % addon.getSetting('default_player_episodes'))
        out.append('Idioma propio de TMDb Helper: %s (20 = Español - España)' % addon.getSetting('language'))
    except Exception:
        out.append('Jugador por defecto: no se pudo leer (¿TMDb Helper sin instalar?)')
    out.append('URL de prueba: %s' % balandro_test_url())
    try:
        root = ET.parse(xbmcvfs.translatePath(
            'special://home/addons/%s/addon.xml' % config.BALANDRO_ID)).getroot()
        missing, total = [], 0
        for imp in root.iter('import'):
            dep = imp.get('addon', '')
            if dep and not dep.startswith(('xbmc.', 'kodi.')) and imp.get('optional') != 'true':
                total += 1
                if not xbmc.getCondVisibility('System.HasAddon(%s)' % dep):
                    missing.append(dep)
        out.append('Dependencias de Balandro: %d, faltan: %s' %
                   (total, ', '.join(missing) or 'ninguna'))
    except Exception:
        out.append('Dependencias de Balandro: no se pudo leer addon.xml (Balandro sin instalar)')
    return '\\n'.join(out)
