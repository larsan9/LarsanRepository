# -*- coding: utf-8 -*-
import sys
import time
import xbmc
import xbmcaddon
import xbmcgui
import xbmcplugin
from resources.lib import backup, config, installer, players, skin

ADDON = xbmcaddon.Addon()
DIALOG = xbmcgui.Dialog()
NAME = 'LarsanWizard'


def reload_and_go_home():
    """Recarga el skin y vuelve a Inicio (la marca evita que el relanzamiento por la recarga muestre el menú)."""
    xbmcgui.Window(10000).setProperty('larsanwizard.reloaded', str(time.time()))
    skin.reload_skin()
    xbmc.sleep(1500)
    xbmc.executebuiltin('ActivateWindow(home)')


def skin_is_active():
    return installer.active_skin() == config.SKIN_ID


def full_setup():
    if not DIALOG.yesno(NAME, 'Se instalará (o completará) todo: repos, TMDb Helper, Balandro, Elementum, '
                              'Arctic Fuse 2, jugador Balandro y ajustes del skin. ¿Continuar?'):
        return
    prog = xbmcgui.DialogProgress()
    prog.create(NAME, 'Instalando dependencias...')

    def progress(pct, text):
        prog.update(min(pct, 49), text)
        return not prog.iscanceled()

    missing = installer.install_dependencies(ADDON, progress)
    if missing == ['cancelado']:
        prog.close()
        return
    report = list(installer.status_lines())
    need_reload = False

    prog.update(50, 'Creando jugador Balandro para TMDb Helper...')
    players.install_player(ADDON.getSetting('balandro_search_url'))
    if installer.has_addon(config.TMDB_ID):
        lang_ok = players.set_tmdb_language()
        if players.set_default():
            report.append('Jugador Balandro: creado y por defecto')
        report.append('Idioma TMDb Helper: Español (España)' if lang_ok else 'Idioma TMDb Helper: no se pudo confirmar')
    else:
        report.append('Jugador Balandro: creado (elígelo en TMDb Helper la primera vez)')

    if installer.has_addon(config.SKIN_ID):
        prog.update(60, 'Activando Arctic Fuse 2...')
        if installer.switch_skin():
            prog.update(80, 'Aplicando menú, widgets y ajustes del skin...')
            ok, info = skin.apply_all()
            installer.log('skin: %s' % info)
            need_reload = bool(ok)
            report.append('Skin: menú y ajustes aplicados' if ok else 'Skin: no se pudo aplicar (%s)' % info)
        else:
            report.append('Skin instalado pero NO activo (Kodi lo revirtió).')
            report.append('Actívalo en Ajustes > Interfaz > Skin y elige "Aplicar ajustes del skin".')
    else:
        report.append('Skin: NO instalado, ajustes sin aplicar')
    prog.close()

    if missing:
        report.append('Vuelve a ejecutar esta opción: salta lo ya instalado.')
    DIALOG.ok(NAME, '\n'.join(report))
    installer.log('wizard terminado (el script acaba aquí)')
    if need_reload:
        DIALOG.notification(NAME, 'Recargando el skin: puede tardar 1-2 minutos', xbmcgui.NOTIFICATION_INFO, 8000)
        reload_and_go_home()


def apply_skin():
    if not installer.has_addon(config.SKIN_ID):
        DIALOG.ok(NAME, 'Arctic Fuse 2 no está instalado. Usa "Instalar todo".')
        return
    if not skin_is_active():
        if not DIALOG.yesno(NAME, 'Arctic Fuse 2 no es el skin activo. ¿Activarlo ahora?'):
            return
        if not installer.switch_skin():
            DIALOG.ok(NAME, 'Kodi no mantuvo el cambio de skin. Actívalo en Ajustes > Interfaz > Skin.')
            return
    ok, info = skin.apply_all()
    if ok:
        DIALOG.ok(NAME, 'Menú, widgets y ajustes aplicados (sin asistente, blanco, detallado, TMDb).\nSe va a recargar el skin.')
        reload_and_go_home()
    else:
        DIALOG.ok(NAME, 'No se pudo aplicar:\n%s' % info)


def make_player():
    path = players.install_player(ADDON.getSetting('balandro_search_url'))
    installed = installer.has_addon(config.TMDB_ID)
    default = players.set_default() if installed else False
    lang_ok = players.set_tmdb_language() if installed else False
    DIALOG.ok(NAME, 'Jugador creado en:\n%s\n\nPor defecto en TMDb Helper: %s\nIdioma propio de TMDb Helper: %s' % (path, 'sí' if default else 'no (TMDb Helper no instalado)', 'Español (España)' if lang_ok else 'no aplicado'))


def test_player():
    sel = DIALOG.select('Probar jugador Balandro', [
        '1) Buscar "Matrix" directamente en Balandro (comprueba Balandro)',
        '2) Abrir películas populares en TMDb Helper (comprueba la unión)',
    ])
    if sel == 0:
        if not installer.has_addon(config.BALANDRO_ID):
            DIALOG.ok(NAME, 'Balandro no está instalado.')
            return
        xbmc.executebuiltin('ActivateWindow(videos,%s,return)' % players.balandro_test_url())
    elif sel == 1:
        if not installer.has_addon(config.TMDB_ID):
            DIALOG.ok(NAME, 'TMDb Helper no está instalado.')
            return
        DIALOG.notification(NAME, 'Elige una película: debe abrir la búsqueda de Balandro', xbmcgui.NOTIFICATION_INFO, 6000)
        xbmc.executebuiltin('ActivateWindow(videos,%s?info=popular&tmdb_type=movie,return)' % config.TMDB)


def player_diag():
    DIALOG.textviewer(NAME + ' - jugador Balandro', players.describe())


def show_status():
    DIALOG.textviewer(NAME + ' - estado', '\n'.join(installer.status_lines()))


def make_backup():
    try:
        path, copies, count = backup.create()
    except Exception as exc:
        DIALOG.ok(NAME, 'No se pudo crear la copia:\n%s' % exc)
        return
    extra = ('\nTambién en: %s' % copies[0]) if copies else '\n(No se pudo copiar a Download; está en la carpeta del wizard.)'
    DIALOG.ok(NAME, 'Copia creada (%d ficheros):\n%s%s' % (count, path, extra))


def restore_from_backup():
    items = backup.list_backups()
    if not items:
        DIALOG.ok(NAME, 'No hay copias de seguridad.')
        return
    sel = DIALOG.select('Elige la copia a restaurar', [i.rsplit('/', 1)[-1] for i in items])
    if sel < 0:
        return
    try:
        n = backup.restore(items[sel])
    except Exception as exc:
        DIALOG.ok(NAME, 'No se pudo restaurar:\n%s' % exc)
        return
    DIALOG.ok(NAME, 'Restaurados %d ficheros.\nReinicia Kodi para que el skin los cargue.' % n)


def show_log():
    paths = installer.export_log()
    if paths:
        DIALOG.notification(NAME, 'Log copiado en: %s' % paths[0], xbmcgui.NOTIFICATION_INFO, 6000)
    else:
        DIALOG.notification(NAME, 'No se pudo copiar a Download', xbmcgui.NOTIFICATION_WARNING, 6000)
    DIALOG.textviewer(NAME + ' - log', installer.read_log())


def skin_diag():
    DIALOG.textviewer(NAME + ' - skin', skin.describe())


def restore_menu():
    if skin.restore_backup():
        DIALOG.ok(NAME, 'Menú anterior restaurado. Se va a recargar el skin.')
        reload_and_go_home()
    else:
        DIALOG.ok(NAME, 'No hay copia del menú anterior.')


ACTIONS = [
    ('Instalar todo / completar lo que falte', full_setup),
    ('Aplicar ajustes del skin (menú, blanco, detallado, sin asistente)', apply_skin),
    ('Crear jugador Balandro y ponerlo por defecto', make_player),
    ('Probar jugador Balandro', test_player),
    ('Diagnóstico del jugador Balandro', player_diag),
    ('Estado de lo instalado', show_status),
    ('Copia de seguridad', make_backup),
    ('Restaurar copia de seguridad', restore_from_backup),
    ('Restaurar menú anterior', restore_menu),
    ('Ver y exportar log', show_log),
    ('Diagnóstico del skin', skin_diag),
    ('Ajustes del wizard', ADDON.openSettings),
]


ACTION_MAP = {
    'install': full_setup, 'skin': apply_skin, 'player': make_player, 'test': test_player,
    'playerdiag': player_diag, 'status': show_status, 'backup': make_backup,
    'restore': restore_from_backup, 'restore_menu': restore_menu, 'log': show_log, 'diag': skin_diag,
}


def requested_action():
    """Acción pedida por URL (botones de Ajustes): plugin://plugin.program.larsanwizard/?action=backup"""
    if len(sys.argv) > 2 and sys.argv[2]:
        from urllib.parse import parse_qs
        return (parse_qs(sys.argv[2].lstrip('?')).get('action') or [None])[0]
    return None


def release_directory():
    """Evita que Kodi abra la lista vacía de 'Programas / LarsanWizard' (el wizard solo usa diálogos)."""
    if len(sys.argv) > 1 and sys.argv[1].isdigit():
        xbmcplugin.endOfDirectory(int(sys.argv[1]), succeeded=False, cacheToDisc=False)


if __name__ == '__main__':
    release_directory()
    home = xbmcgui.Window(10000)
    stamp = home.getProperty('larsanwizard.reloaded')
    action = requested_action()
    if action in ACTION_MAP:
        ACTION_MAP[action]()
    elif stamp and time.time() - float(stamp) < 900:
        home.clearProperty('larsanwizard.reloaded')
        xbmc.executebuiltin('ActivateWindow(home)')
    elif home.getProperty('larsanwizard.autorun') == '1':
        home.clearProperty('larsanwizard.autorun')
        full_setup()
        xbmc.executebuiltin('ActivateWindow(home)')
    else:
        while True:
            sel = DIALOG.select('%s v%s' % (NAME, ADDON.getAddonInfo('version')), [a[0] for a in ACTIONS])
            if sel < 0:
                break
            ACTIONS[sel][1]()
            if sel == 0 or ACTIONS[sel][1] in (apply_skin, restore_menu):
                break
        xbmc.sleep(500)
        xbmc.executebuiltin('ActivateWindow(home)')
