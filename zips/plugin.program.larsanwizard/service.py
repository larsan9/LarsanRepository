# -*- coding: utf-8 -*-
"""Servicio: lanza el wizard automáticamente una vez por versión instalada."""
import xbmc
import xbmcaddon
import xbmcgui
import xbmcvfs

ADDON = xbmcaddon.Addon()
ADDON_ID = ADDON.getAddonInfo('id')
VERSION = ADDON.getAddonInfo('version')
FLAG_DIR = 'special://profile/addon_data/%s/' % ADDON_ID
FLAG = FLAG_DIR + 'autorun.done'


def already_done():
    if not xbmcvfs.exists(FLAG):
        return False
    f = xbmcvfs.File(FLAG)
    try:
        return (f.read() or '').strip() == VERSION
    finally:
        f.close()


def mark_done():
    xbmcvfs.mkdirs(FLAG_DIR)
    f = xbmcvfs.File(FLAG, 'w')
    try:
        f.write(VERSION)
    finally:
        f.close()


def main():
    if already_done():
        return
    monitor = xbmc.Monitor()
    # pequeña pausa para que Kodi termine de arrancar / de registrar el addon recién instalado
    if monitor.waitForAbort(5):
        return
    # no interrumpir una reproducción
    while xbmc.getCondVisibility('Player.HasMedia'):
        if monitor.waitForAbort(10):
            return
    mark_done()  # se marca antes de lanzar: si se cancela o falla, no vuelve a molestar en cada arranque
    xbmcgui.Window(10000).setProperty('larsanwizard.autorun', '1')
    xbmc.executebuiltin('RunAddon(%s)' % ADDON_ID)


if __name__ == '__main__':
    main()
