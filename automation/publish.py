"""Build and promote an admin-created prerelease without exposing incomplete updates."""
import argparse
import base64
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path, PurePosixPath

from build_release import excluded, GAME_EXE, sha_file

HERE = Path(__file__).resolve().parent
REPO = "Terres-Perdues/Client-Terres-Perdues"
OUTPUT_NAMES = {"01-Installer-Terres-Perdues.exe", "client-full.zip", "client-patch.zip", "manifest.json"}
RESERVED = {x.casefold() for x in OUTPUT_NAMES} | {"client-version.txt", "terres perdues - lanceur.exe"}
MAX_UNPACKED = 6 * 1024**3
MAX_ENTRIES = 30000


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def version(tag):
    require(isinstance(tag, str) and re.fullmatch(r"v\d+\.\d+\.\d+", tag), "Tag attendu : vX.Y.Z")
    values = tuple(int(x) for x in tag[1:].split('.'))
    require(all(0 <= x <= 65534 for x in values), "Composante de version invalide")
    return values


def gh(*args):
    # No shell expansion, and no credentials on command lines.
    result = subprocess.run(["gh", *args], capture_output=True, encoding="utf-8", errors="replace")
    if result.returncode:
        raise RuntimeError(f"GitHub CLI a echoue ({result.returncode}): {result.stderr.strip()[:2000]}")
    return result.stdout


def api(path):
    return json.loads(gh("api", "--method", "GET", f"repos/{REPO}/{path}"))


def release(tag):
    return api(f"releases/tags/{tag}")


def asset_map(r):
    result = {a["name"]: a for a in r["assets"]}
    require(len(result) == len(r["assets"]) and len(result) < 100, "Liste d'assets inattendue")
    return result


def verify_digest(path, info):
    digest = info.get("digest", "")
    require(digest and re.fullmatch(r"sha256:[a-fA-F0-9]{64}", digest), f"Empreinte GitHub absente: {path.name}")
    require(path.is_file() and path.stat().st_size == info["size"] and "sha256:" + sha_file(path) == digest.lower(), f"Asset incoherent: {path.name}")


def safe_relative(name):
    require(isinstance(name, str) and name and '\\' not in name and ':' not in name and not name.startswith('/'), f"Chemin non autorise: {name!r}")
    parts = name.rstrip('/').split('/')
    for part in parts:
        require(part not in ('', '.', '..') and part == part.rstrip(' .') and not any(ord(c) < 32 or c in '<>"|?*' for c in part), f"Chemin Windows non autorise: {name!r}")
        require(not re.fullmatch(r"(?i)(con|prn|aux|nul|com[1-9]|lpt[1-9])(?:\..*)?", part), f"Nom Windows reserve: {name!r}")
    return Path(*PurePosixPath('/'.join(parts)).parts)


def validate_change(rel):
    require(not excluded(rel), f"Fichier local ou prive non distribuable: {rel}")
    require(rel.name.casefold() not in RESERVED | {"settings.json", "uo.cfg", "uomax.cfg", "uoreg.cfg", "uoupg.cfg"}, f"Fichier technique ou personnel non modifiable ici: {rel}")


def copy_input(source, root, rel, seen):
    validate_change(rel)
    key = rel.as_posix().casefold()
    require(key not in seen, f"Fichier en double: {rel}")
    seen.add(key)
    dest = root / rel
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, dest)


def unzip(source, dest, changes=False, seen=None):
    seen = set() if seen is None else seen
    names = set()
    with zipfile.ZipFile(source) as z:
        records = z.infolist()
        require(len(records) <= MAX_ENTRIES and sum(i.file_size for i in records) <= MAX_UNPACKED, "Archive trop volumineuse")
        for i in records:
            rel = safe_relative(i.filename)
            require(not stat.S_ISLNK(i.external_attr >> 16), "Lien symbolique interdit")
            if i.is_dir():
                continue
            key = rel.as_posix().casefold()
            require(key not in names, f"Entree ZIP en double: {rel}")
            names.add(key)
            if changes:
                validate_change(rel)
                require(key not in seen, f"Fichier en double: {rel}")
                seen.add(key)
            target = dest / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            with z.open(i) as src, target.open('wb') as out:
                shutil.copyfileobj(src, out, 1024 * 1024)


def download(tag, info, directory):
    name = info['name']
    rel = safe_relative(name)
    require(len(rel.parts) == 1 and '[' not in name and ']' not in name, "Nom d'asset non pris en charge")
    directory.mkdir(parents=True, exist_ok=True)
    gh("release", "download", tag, "--repo", REPO, "--pattern", name, "--dir", str(directory))
    path = directory / name
    verify_digest(path, info)
    return path


def iscc_path():
    for env in ('ProgramFiles(x86)', 'ProgramFiles'):
        p = os.environ.get(env)
        if p:
            for number in (6, 7):
                exe = Path(p) / f'Inno Setup {number}' / 'ISCC.exe'
                if exe.is_file():
                    return exe
    command = shutil.which('ISCC.exe')
    require(command, 'Inno Setup introuvable sur le runner Windows')
    return Path(command)


def build(root, previous, source, tag, iscc):
    icon = HERE / 'TerresPerdues.ico'
    icon.write_bytes(base64.b64decode((HERE / 'TerresPerdues.ico.b64').read_text('ascii').strip(), validate=True))
    output = root / 'output'
    subprocess.run([sys.executable, str(HERE / 'build_release.py'), '--source', str(source), '--version', tag[1:], '--output', str(output), '--work', str(root / 'build'), '--iscc', str(iscc), '--previous-zip', str(previous)], check=True)
    result = output / ('Release-' + tag)
    require({p.name for p in result.iterdir() if p.is_file()} == OUTPUT_NAMES, 'Quatre assets attendus')
    require(all(0 < (result/name).stat().st_size < 2*1024**3 for name in OUTPUT_NAMES), 'Un fichier depasse la limite des assets GitHub')
    manifest = json.loads((result / 'manifest.json').read_text('utf-8'))
    require(manifest['version'] == tag[1:] and manifest['full']['name'] == 'client-full.zip' and manifest['patch']['name'] == 'client-patch.zip', 'Manifeste invalide')
    for package in (manifest['full'], manifest['patch']):
        require(sha_file(result / package['name']) == package['sha256'], 'Empreinte de paquet invalide')
    with zipfile.ZipFile(result / 'client-patch.zip') as z:
        require(z.testzip() is None, 'Patch corrompu')
        print('Fichiers du patch:', ', '.join(z.namelist()), flush=True)
        require(len(z.namelist()) > 1 or manifest['patch'].get('delete'), 'Aucun changement de jeu: ne rien publier')
    return result, manifest


def publish(tag, actor, trigger_actor, iscc):
    require(os.environ.get('GITHUB_REPOSITORY') == REPO, 'Depot incorrect')
    version(tag)
    for login in {actor, trigger_actor}:
        require(re.fullmatch(r'[A-Za-z0-9-]{1,39}', login or ''), 'Compte GitHub invalide')
        permission = api(f'collaborators/{login}/permission')
        require(permission.get('role_name') == 'admin' or permission.get('permission') == 'admin', f'Publication reservee aux administrateurs: {login}')
    pending = release(tag)
    previous = api('releases/latest')
    require(pending['prerelease'] and not pending['draft'], 'Publier une preversion, jamais une release stable')
    require(version(tag) > version(previous['tag_name']), 'Le tag doit etre superieur a la derniere version stable')
    inputs = {n: a for n, a in asset_map(pending).items() if n not in OUTPUT_NAMES}
    require(inputs, 'Ajouter les fichiers modifies ou modifications.zip dans la preversion')
    print(f'Preparation {tag} a partir de {previous["tag_name"]}: {len(inputs)} asset(s) de modification', flush=True)
    with tempfile.TemporaryDirectory(prefix='tp-release-') as td:
        root = Path(td)
        base = asset_map(previous)
        require('client-full.zip' in base and 'manifest.json' in base, 'Derniere version incomplete')
        mfile = download(previous['tag_name'], base['manifest.json'], root / 'previous')
        prior_manifest = json.loads(mfile.read_text('utf-8-sig'))
        old_zip = download(previous['tag_name'], base['client-full.zip'], root / 'previous')
        require(prior_manifest['version'] == previous['tag_name'][1:] and prior_manifest['full']['name'] == old_zip.name and prior_manifest['full']['sha256'] == sha_file(old_zip), 'Archive de base incoherente')
        source = root / 'source'
        source.mkdir()
        unzip(old_zip, source)
        require((source / 'client-version.txt').read_text('utf-8-sig').strip() == prior_manifest['version'] and (source / GAME_EXE).is_file(), 'Client de base invalide')
        seen = set()
        for name, asset in inputs.items():
            item = download(tag, asset, root / 'incoming')
            if name == 'modifications.zip':
                unzip(item, source, changes=True, seen=seen)
            else:
                copy_input(item, source, safe_relative(name), seen)
        require(seen, 'Aucun fichier de modification')
        result, manifest = build(root, old_zip, source, tag, iscc)
        require(manifest['patch']['from'] == previous['tag_name'][1:], 'Patch genere depuis une mauvaise version')
        # Never modify a stable release, or proceed if an admin edited the inputs mid-build.
        def check_current():
            current = release(tag)
            require(current['id'] == pending['id'] and current['prerelease'] and not current['draft'], 'Preversion modifiee pendant la compilation')
            require(api('releases/latest')['id'] == previous['id'], 'La version stable a change; reconstruire')
            now = {n: a for n, a in asset_map(current).items() if n not in OUTPUT_NAMES}
            require({n: (a['id'], a['digest']) for n, a in now.items()} == {n: (a['id'], a['digest']) for n, a in inputs.items()}, 'Les fichiers entrants ont change; reconstruire')
        check_current()
        files = [str(result / name) for name in sorted(OUTPUT_NAMES)]
        gh('release', 'upload', tag, *files, '--repo', REPO, '--clobber')
        check_current()
        uploaded = asset_map(release(tag))
        for name in OUTPUT_NAMES:
            verify_digest(result / name, uploaded[name])
        # Preserve the original inputs until all output hashes have been checked.
        # If a deletion fails, leave the prerelease unpublished as stable.
        for asset in inputs.values():
            gh('api', '--method', 'DELETE', f'repos/{REPO}/releases/assets/{asset["id"]}')
        current = release(tag)
        require(current['prerelease'] and current['id'] == pending['id'] and api('releases/latest')['id'] == previous['id'], 'Publication concurrente detectee')
        require(set(asset_map(current)) == OUTPUT_NAMES, 'Assets inattendus avant publication')
        for name, asset in asset_map(current).items():
            verify_digest(result / name, asset)
        notes = root / 'release-notes.md'
        notes.write_text(f'''## Télécharger le jeu — version {tag[1:]}

**[Télécharger et installer Terres Perdues — Windows](https://github.com/{REPO}/releases/latest/download/01-Installer-Terres-Perdues.exe)**

**Seul fichier à télécharger : `01-Installer-Terres-Perdues.exe`.**

Le lanceur applique automatiquement les mises à jour et ouvre [la page de statut](https://statut.terres-perdues.com/). Les fichiers `client-full.zip`, `client-patch.zip` et `manifest.json` sont réservés au lanceur.

Mise à jour automatique depuis {prior_manifest['version']} : {len(seen)} fichier(s) fourni(s) par un administrateur.
''', encoding='utf-8')
        gh('release', 'edit', tag, '--repo', REPO, '--title', f'Terres Perdues — Client {tag[1:]}', '--notes-file', str(notes), '--prerelease=false', '--latest')
        require(api('releases/latest')['id'] == pending['id'], 'La nouvelle version ne figure pas comme derniere version')
        print('Publication reussie:', tag, flush=True)


def self_test(iscc):
    """Exercise a real build with a tiny synthetic client; no network or production changes."""
    with tempfile.TemporaryDirectory(prefix='tp-test-') as td:
        root = Path(td)
        base = root / 'base'
        base.mkdir()
        (base / GAME_EXE).write_bytes(b'fixture; never executed')
        (base / 'settings.json').write_text('{"ip":"jeu.terres-perdues.com","username":"","password":"","saveaccount":false,"autologin":false,"ultimaonlinedirectory":"","profilespath":"","plugins":[]}', encoding='utf-8')
        (base / 'map0.mul').write_bytes(b'before')
        (base / 'client-version.txt').write_text('9.98.0\n', encoding='utf-8')
        old = root / 'previous.zip'
        with zipfile.ZipFile(old, 'w') as z:
            for p in base.iterdir():
                z.write(p, p.name)
        src = root / 'source'
        src.mkdir()
        unzip(old, src)
        (root / 'map0.mul').write_bytes(b'after')
        seen = set()
        copy_input(root / 'map0.mul', src, Path('map0.mul'), seen)
        with zipfile.ZipFile(root / 'modifications.zip', 'w') as z:
            z.writestr('Data/example.mul', b'example')
        unzip(root / 'modifications.zip', src, changes=True, seen=seen)
        try:
            safe_relative('../escape')
            raise AssertionError('Traversal accepte')
        except RuntimeError:
            pass
        result, manifest = build(root, old, src, 'v9.98.1', iscc)
        with zipfile.ZipFile(result / 'client-patch.zip') as z:
            require({'map0.mul', 'Data/example.mul', 'client-version.txt'} <= set(z.namelist()), 'Patch incomplet')
            require(z.read('map0.mul') == b'after', 'Contenu du patch incorrect')
        require(manifest['patch']['from'] == '9.98.0', 'Version de depart du patch incorrecte')
        print('TEST REUSSI — quatre assets, patch et empreintes valides; aucune publication', flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--test', action='store_true')
    parser.add_argument('--tag')
    parser.add_argument('--iscc', type=Path)
    args = parser.parse_args()
    setup = args.iscc or iscc_path()
    if args.test:
        self_test(setup)
    else:
        publish(args.tag, os.environ.get('GITHUB_ACTOR', ''), os.environ.get('TRIGGER_ACTOR', ''), setup)
