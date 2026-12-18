# -*- coding: utf-8 -*-
"""Toda la configuración editable del wizard vive aquí."""

SKIN_ID = 'skin.arctic.fuse.2'
TMDB_ID = 'plugin.video.themoviedb.helper'
BALANDRO_ID = 'plugin.video.balandro'
SKINVARIABLES_ID = 'script.skinvariables'
ELEMENTUM_ID = 'plugin.video.elementum'

# Repositorios de terceros.
#  - 'zip': zip directo conocido (último recurso)
#  - 'github': "usuario/repo" para pedir a GitHub el último release
#  - 'synthetic': el wizard crea el addon-repositorio apuntando al índice oficial (no hace falta zip)
#  - 'setting': ajuste opcional del wizard para forzar otra URL zip
REPOS = {
    'jurial': {
        'id': 'repository.jurialmunkey',
        # el repo publica varias versiones del zip en la raíz (3.4, 3.6...): se elige la más nueva
        'github_contents': 'jurialmunkey/repository.jurialmunkey',
        'pattern': r'^repository\.jurialmunkey-[\d.]+\.zip$',
        'zip': 'https://raw.githubusercontent.com/jurialmunkey/repository.jurialmunkey/master/repository.jurialmunkey-3.6.zip',
        'setting': 'repo_jurial_zip',
    },
    'balandro': {
        'id': 'repository.balandro',
        'name': 'Repositorio Balandro',
        'zip': 'https://repobal.github.io/base/repository.balandro-4.0.1.zip',
        'setting': 'repo_balandro_zip',
    },
    'elementum': {
        'id': 'repository.elementumorg',
        'github': 'ElementumOrg/repository.elementumorg',
        'pattern': r'^repository\.elementumorg-[\d.]+\.zip$',
        'zip': 'https://github.com/ElementumOrg/repository.elementumorg/releases/download/v0.0.9/repository.elementumorg-0.0.9.zip',
        'setting': 'repo_elementum_zip',
    },
}

# TMDb Helper: si no se instala desde los repos, se baja la rama 'nexus' de GitHub.
TMDB_FALLBACK_ZIP = 'https://github.com/jurialmunkey/plugin.video.themoviedb.helper/archive/refs/heads/nexus.zip'

# Si el skin ya no está en el repositorio (Arctic Fuse 2 está archivado desde enero de 2026),
# se baja del último release de GitHub.
SKIN_GITHUB = 'jurialmunkey/skin.arctic.fuse.2'

# Addons a instalar, en orden. El skin trae sus propias dependencias (script.skinvariables, etc.).
DEPENDENCIES = [
    TMDB_ID,
    BALANDRO_ID,
    ELEMENTUM_ID,
]

TMDB = 'plugin://plugin.video.themoviedb.helper/'


def tmdb_widget(info, tmdb_type):
    # mismo formato que las configuraciones prefabricadas del skin (reload refresca el widget)
    return ('%s?info=%s&tmdb_type=%s&widget=true'
            '&reload=$INFO[Window(Home).Property(TMDbHelper.Widgets.Reload)]' % (TMDB, info, tmdb_type))


# Widgets por sección: (nombre, info de TMDb Helper). Cámbialos aquí si quieres otros.
MOVIE_WIDGETS = [
    ('Estrenos',         'now_playing'),
    ('Mejor valoradas',  'top_rated'),
    ('Tendencias',       'trending_week'),
    ('Populares',        'popular'),
]
TV_WIDGETS = [
    ('Estrenos',         'airing_today'),
    ('Mejor valoradas',  'top_rated'),
    ('Tendencias',       'trending_week'),
    ('Populares',        'popular'),
]

# Menú principal de Arctic Fuse 2. 'kind' elige la plantilla del menú prefabricado tmdb-basic del skin.
MENU = [
    {'id': 'busqueda', 'kind': 'search', 'label': 'Búsqueda', 'widgets': []},
    {'id': 'peliculas', 'kind': 'movies', 'label': 'Películas',
     'widgets': [('%s Películas' % n, tmdb_widget(i, 'movie')) for n, i in MOVIE_WIDGETS]},
    {'id': 'series', 'kind': 'tv', 'label': 'Series',
     'widgets': [('%s Series' % n, tmdb_widget(i, 'tv')) for n, i in TV_WIDGETS]},
]

# Entrada extra del menú para abrir el wizard más tarde
WIZARD_ENTRY = {
    'label': 'LarsanWizard',
    'icon': 'special://skin/extras/icons/addons.png',
    'path': 'RunAddon(plugin.program.larsanwizard)',
    'target': '',
    'widgets': [],
}
