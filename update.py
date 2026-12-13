#!/usr/bin/env python3
"""Build CloudStream catalogs; check metadata, never execute third-party plugins."""
import argparse
import concurrent.futures as futures
import hashlib
import io
import json
import os
from pathlib import Path
import time
import urllib.parse
import urllib.request
import zipfile
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parent
MAX_BYTES = 20_000_000

def valid_url(value):
    if not isinstance(value, str):
        return False
    u = urllib.parse.urlsplit(value)
    return u.scheme == 'https' and bool(u.hostname) and not u.username and not u.password

def request_url(value):
    # urllib requires ASCII paths; upstream filenames can contain Turkish letters/spaces.
    u = urllib.parse.urlsplit(value)
    return urllib.parse.urlunsplit((u.scheme, u.netloc,
        urllib.parse.quote(u.path, safe="/%:@!$&'()*+,;=-._~"),
        urllib.parse.quote(u.query, safe="%=&+/:?@!$'()*,-._~"), ''))

def fetch_json(url):
    if not valid_url(url):
        raise ValueError('HTTPS URL required')
    request = urllib.request.Request(request_url(url), headers={'User-Agent': 'BlackSnake-CloudStream-Catalog/1.0'})
    last = None
    for attempt in range(3):
        try:
            with urllib.request.urlopen(request, timeout=25) as response:
                if not valid_url(response.url):
                    raise ValueError('Unsafe redirect')
                data = response.read(MAX_BYTES + 1)
                if len(data) > MAX_BYTES:
                    raise ValueError('JSON size limit exceeded')
                return json.loads(data.decode('utf-8-sig'))
        except Exception as error:
            last = error
            if attempt < 2:
                time.sleep(attempt + 1)
    raise last

def write_json(path, value):
    path = ROOT / path
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + '.tmp')
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    tmp.replace(path)

def plugin_valid(p):
    return (isinstance(p, dict) and isinstance(p.get('internalName'), str)
            and bool(p['internalName'].strip()) and isinstance(p.get('name'), str)
            and valid_url(p.get('url')) and isinstance(p.get('version'), int)
            and not isinstance(p.get('version'), bool) and p.get('status') != 0)

def verify_package(p):
    """Download and inspect package bytes without loading any plugin code."""
    row = {'url': p['url'], 'internalName': p['internalName']}
    try:
        req = urllib.request.Request(request_url(p['url']), headers={'User-Agent': 'BlackSnake-CloudStream-Catalog/1.0'})
        with urllib.request.urlopen(req, timeout=30) as response:
            if not valid_url(response.url):
                raise ValueError('Unsafe redirect')
            data = response.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            raise ValueError('Package exceeds size limit')
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            if sum(i.file_size for i in archive.infolist()) > 100_000_000:
                raise ValueError('Expanded package exceeds size limit')
            if archive.testzip() is not None:
                raise ValueError('Corrupt ZIP member')
            if 'manifest.json' not in archive.namelist():
                raise ValueError('Missing CloudStream manifest.json')
            manifest = json.loads(archive.read('manifest.json'))
            if not manifest.get('pluginClassName'):
                raise ValueError('Missing plugin class')
        digest = hashlib.sha256(data).hexdigest()
        expected = p.get('fileHash', '')
        if isinstance(expected, str) and expected.startswith('sha256-') and len(expected) == 71:
            if digest.lower() != expected[7:].lower():
                raise ValueError('Upstream SHA-256 mismatch')
        row.update(status='package_ok', bytes=len(data), sha256=digest)
    except Exception as error:
        row.update(status='package_failed', error=str(error)[:250])
    return row

def collect_source(source, fetch):
    row = {'url': source['url'], 'priority': source['priority'], 'checkedAt': datetime.now(timezone.utc).isoformat()}
    plugins, lists = [], []
    try:
        manifest = fetch(source['url'])
        urls = manifest.get('pluginLists') if isinstance(manifest, dict) else None
        if not isinstance(urls, list) or not urls or not all(valid_url(u) for u in urls):
            raise ValueError('Missing or invalid pluginLists')
        row['name'] = manifest.get('name', source['url'])
        for url in dict.fromkeys(urls):
            try:
                items = fetch(url)
                if not isinstance(items, list):
                    raise ValueError('Plugin catalog must be an array')
                good = [p for p in items if plugin_valid(p)]
                if not good:
                    raise ValueError('No valid active plugins')
                plugins.extend(good)
                lists.append(url)
            except Exception as error:
                row.setdefault('listErrors', []).append({'url': url, 'error': str(error)[:250]})
        if not plugins:
            raise ValueError('No usable plugin list')
        row.update(status='metadata_ok', count=len(plugins), pluginLists=lists)
    except Exception as error:
        row.update(status='unavailable', error=str(error)[:250])
    return row, plugins

def directory_entries(data):
    entries = data.get('repos') if isinstance(data, dict) else data
    if not isinstance(entries, list):
        raise ValueError('Invalid repository directory')
    urls = []
    for entry in entries:
        if isinstance(entry, dict):
            platform = str(entry.get('platform', entry.get('type', 'cloudstream'))).lower()
            if platform != 'cloudstream':
                continue
            url = entry.get('url')
        else:
            url = entry
        if valid_url(url):
            urls.append(url)
    return list(dict.fromkeys(urls))

def merge(results, turkish_only=False):
    chosen, provenance, duplicates = {}, [], []
    # Versions from different projects cannot be compared. Source priority wins.
    for row, plugins in sorted(results, key=lambda pair: pair[0]['priority']):
        for p in plugins:
            if turkish_only and str(p.get('language', '')).lower() != 'tr':
                continue
            key = p['internalName'].strip().casefold()
            if key in chosen:
                duplicates.append({'internalName': p['internalName'], 'skippedUrl': p['url'], 'selectedUrl': chosen[key]['url']})
                continue
            chosen[key] = p
            provenance.append({'internalName': p['internalName'], 'source': row['url'], 'url': p['url'], 'version': p['version'], 'cached': row.get('cached', False)})
    return sorted(chosen.values(), key=lambda p: p['name'].casefold()), provenance, duplicates

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--offline', action='store_true', help='Use captured upstream JSON; does not perform live checks')
    parser.add_argument('--verify-packages', action='store_true', help='Check package download, ZIP structure and supplied SHA-256; does not test playback')
    parser.add_argument('--repository', default=os.getenv('GITHUB_REPOSITORY', 'BLaCKSNaKe-ops/blacksnake-cloudstream'))
    args = parser.parse_args()
    if args.offline and args.verify_packages:
        parser.error('--verify-packages requires live network access')
    config = json.loads((ROOT / 'sources.json').read_text())
    sources = config['sources']
    if args.offline:
        snapshots = json.loads((ROOT / 'bootstrap/snapshots.json').read_text())
        def fetch(url):
            if url not in snapshots:
                raise ValueError('No captured upstream JSON available')
            return snapshots[url]
    else:
        fetch = fetch_json
        # Discover new repository URLs from the upstream directory every run.
        known = {s['url'] for s in sources}
        directories = config.get('discoveryUrls', [config.get('discoveryUrl')])
        for directory in directories:
            try:
                for url in directory_entries(fetch(directory)):
                    if url not in known:
                        sources.append({'url': url, 'priority': len(sources), 'enabled': True, 'note': 'Discovered from ' + directory})
                        known.add(url)
            except Exception as error:
                print('Discovery unavailable; retaining configured sources:', directory, str(error)[:200])
        write_json('sources.json', config)
    active = [s for s in sources if s.get('enabled', True)]
    with futures.ThreadPoolExecutor(max_workers=10) as pool:
        results = list(pool.map(lambda s: collect_source(s, fetch), active))
    # A temporary network failure does not erase a previously usable catalog.
    # Cached entries expire in seven days and are explicitly marked in status.json.
    cache_path = ROOT / 'cache.json'
    cache = json.loads(cache_path.read_text()) if cache_path.exists() else {}
    now = time.time()
    for row, plugins in results:
        if plugins:
            cache[row['url']] = {'at': now, 'plugins': plugins, 'pluginLists': row['pluginLists']}
        elif not args.offline:
            old = cache.get(row['url'], {})
            if now - old.get('at', 0) < 7 * 86400:
                plugins.extend(p for p in old.get('plugins', []) if plugin_valid(p))
                if plugins:
                    row.update(cached=True, count=len(plugins), lastSuccess=old['at'])
    package_checks = []
    if args.verify_packages:
        candidates = {p['url']: p for _, plugins in results for p in plugins}
        with futures.ThreadPoolExecutor(max_workers=12) as pool:
            package_checks = list(pool.map(verify_package, candidates.values()))
        usable = {r['url'] for r in package_checks if r['status'] == 'package_ok'}
        results = [(row, [p for p in plugins if p['url'] in usable]) for row, plugins in results]
    all_plugins, provenance, duplicates = merge(results)
    tr_plugins, _, tr_duplicates = merge(results, True)
    if not all_plugins or not tr_plugins:
        raise SystemExit('Refusing to replace catalogs with an empty result')
    base = f'https://raw.githubusercontent.com/{args.repository}/main'
    for name, filename, description in [
        ('repo.json', 'plugins-tr.json', 'Türkçe dizi, film, anime, belgesel ve canlı yayın eklenti kataloğu'),
        ('repo-global.json', 'plugins.json', 'Çok dilli CloudStream eklenti kataloğu')]:
        write_json(name, {'name': 'BLaCKSNaKe ' + ('Türkçe' if name == 'repo.json' else 'Global'), 'description': description, 'manifestVersion': 1, 'pluginLists': [f'{base}/{filename}']})
    live_lists = list(dict.fromkeys(url for row, _ in results if row['status'] == 'metadata_ok' for url in row['pluginLists']))
    write_json('repo-live.json', {'name': 'BLaCKSNaKe Kaynak Listeleri', 'description': 'Doğrudan kaynak katalogları; tekrar eden eklentiler içerebilir', 'manifestVersion': 1, 'pluginLists': live_lists})
    write_json('plugins.json', all_plugins)
    write_json('plugins-tr.json', tr_plugins)
    write_json('cache.json', cache)
    write_json('provenance.json', provenance)
    report = {'checkedAt': datetime.now(timezone.utc).isoformat(), 'mode': 'captured_metadata' if args.offline else 'live_metadata', 'playbackTested': False, 'binariesTested': bool(args.verify_packages), 'packageChecks': package_checks, 'repository': args.repository, 'sourceCount': len(sources), 'checkedSources': len(active), 'healthySources': sum(row['status'] == 'metadata_ok' for row, _ in results), 'turkishPlugins': len(tr_plugins), 'globalPlugins': len(all_plugins), 'duplicatesRemoved': len(duplicates), 'turkishDuplicatesRemoved': len(tr_duplicates), 'sources': [row for row, _ in results], 'limitations': ['JSON availability and metadata validation do not verify video playback or plugin safety.', 'Some providers require accounts, subscriptions or regional access.', 'Provider parser fixes depend on upstream developers.']}
    write_json('status.json', report)
    print(json.dumps({k: report[k] for k in ('mode', 'sourceCount', 'checkedSources', 'healthySources', 'turkishPlugins', 'globalPlugins', 'duplicatesRemoved')}, ensure_ascii=False))

if __name__ == '__main__':
    main()
