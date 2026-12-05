"""
One-off helper: render the public, read-only pages of the Travel Booking app
with Django's test Client (using the already-seeded demo data) and freeze
them into docs/ as a static snapshot suitable for GitHub Pages.

NOT meant to run against the committed settings.py (which points at MySQL).
Run this only with a local, uncommitted DATABASES override pointing at
db.sqlite3 (see the session notes). Not committed to the repo.
"""
import os
import re
import shutil
import sys
from pathlib import Path

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'travel_booking.settings')

import django
django.setup()

from django.test import Client

from bookings.models import Travel

BASE_DIR = Path(__file__).resolve().parent
DOCS_DIR = BASE_DIR / 'docs'
SITE_PREFIX = '/Gestion-de-voyage/'

BANNER_FR = (
    "Démo statique figée — formulaires désactivés "
    "(connexion, réservation). Données de démonstration "
    "(voir populate_db.py). L'application réelle est un site Django complet."
)

BANNER_HTML = f'''<div class="alert alert-warning text-center mb-0 rounded-0" role="alert" style="font-weight:600; letter-spacing:.01em;">
<i class="fas fa-triangle-exclamation me-2"></i>{BANNER_FR}
</div>
'''


def rewrite_internal_paths(html: str) -> str:
    """Rewrite Django-generated absolute hrefs/srcs into paths relative to
    the <base href="/Gestion-de-voyage/"> tag we inject, and point static
    file references at the frozen docs/static/ copy."""

    def rewrite_one(path: str) -> str:
        if path.startswith('/static/'):
            return path[1:]  # "/static/x" -> "static/x"
        elif path == '/':
            return ''
        elif path.startswith('/bookings/'):
            return path[len('/bookings/'):]
        elif path.startswith('/accounts/'):
            return path[len('/accounts/'):]
        else:
            return path  # leave admin/, etc. untouched (not frozen)

    def repl(match):
        attr, path = match.group(1), match.group(2)
        base_path, sep, query = path.partition('?')
        new_path = rewrite_one(base_path)
        if query:
            # Rewrite absolute app paths embedded in query values too
            # (e.g. ?next=/bookings/travels/3/), cosmetic but tidy.
            query = re.sub(
                r'(next=)(/bookings/|/accounts/)',
                lambda m: m.group(1),
                query,
            )
            query = query.replace('/bookings/', '').replace('/accounts/', '')
            new_path = f'{new_path}{sep}{query}'
        return f'{attr}="{new_path}"'

    return re.sub(r'(href|src)="(/[^"#]*)"', repl, html)


def inject_base_and_banner(html: str) -> str:
    # <base> must be the first element in <head> for reliable resolution.
    html = html.replace(
        '<head>',
        f'<head>\n    <base href="{SITE_PREFIX}">',
        1,
    )
    html = html.replace(
        '<body>',
        f'<body>\n{BANNER_HTML}',
        1,
    )
    return html


def disable_forms(html: str) -> str:
    """Grey out submit buttons on frozen forms since there is no backend."""
    def button_repl(m):
        tag = m.group(0)
        if 'disabled' in tag:
            return tag
        tag = tag[:-1] + ' disabled title="Démo statique : formulaire désactivé" style="opacity:.6; cursor:not-allowed;">'
        return tag

    return re.sub(r'<button[^>]*type=["\']submit["\'][^>]*>', button_repl, html)


def postprocess(html: str) -> str:
    html = rewrite_internal_paths(html)
    html = inject_base_and_banner(html)
    html = disable_forms(html)
    return html


def save(html: str, rel_dir: str):
    out_dir = DOCS_DIR / rel_dir if rel_dir else DOCS_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / 'index.html').write_text(html, encoding='utf-8')
    print('wrote', out_dir / 'index.html')


def main():
    if DOCS_DIR.exists():
        shutil.rmtree(DOCS_DIR)
    DOCS_DIR.mkdir(parents=True)

    client = Client()

    pages = [
        ('/', ''),
        ('/bookings/travels/', 'travels'),
        ('/accounts/login/', 'login'),
        ('/accounts/register/', 'register'),
    ]

    for url, rel_dir in pages:
        resp = client.get(url)
        if resp.status_code != 200:
            print(f'WARNING: {url} returned {resp.status_code}', file=sys.stderr)
            continue
        html = postprocess(resp.content.decode('utf-8'))
        save(html, rel_dir)

    for travel in Travel.objects.all().order_by('id'):
        url = f'/bookings/travels/{travel.id}/'
        resp = client.get(url)
        if resp.status_code != 200:
            print(f'WARNING: {url} returned {resp.status_code}', file=sys.stderr)
            continue
        html = postprocess(resp.content.decode('utf-8'))
        save(html, f'travels/{travel.id}')

    # Copy static assets (source static/ dir is enough here, no build step).
    static_src = BASE_DIR / 'static'
    static_dst = DOCS_DIR / 'static'
    if static_dst.exists():
        shutil.rmtree(static_dst)
    shutil.copytree(static_src, static_dst)
    print('copied static assets to', static_dst)

    # Simple 404 page, also banner-ed and pointing back home.
    not_found = f'''<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="UTF-8">
<base href="{SITE_PREFIX}">
<title>Page non trouvée | Travel Booking Platform (démo statique)</title>
<link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0-alpha1/dist/css/bootstrap.min.css" rel="stylesheet">
</head>
<body>
{BANNER_HTML}
<main class="container py-5 text-center">
<h1>404</h1>
<p>Cette page n'existe pas dans cette démo statique figée.</p>
<p><a href="">Retour à l'accueil</a></p>
</main>
</body>
</html>
'''
    (DOCS_DIR / '404.html').write_text(not_found, encoding='utf-8')
    print('wrote', DOCS_DIR / '404.html')

    # .nojekyll so GitHub Pages serves files/folders starting with _ etc. as-is.
    (DOCS_DIR / '.nojekyll').write_text('', encoding='utf-8')


if __name__ == '__main__':
    main()
