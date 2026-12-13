import io
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import update

def plugin(name='Test', version=1, language='tr', **extra):
    return dict(internalName=name, name=name, url='https://example.com/' + name + '.cs3', version=version, language=language, **extra)

class CatalogTests(unittest.TestCase):
    def test_directory_filters_other_platforms(self):
        entries = {'repos': [{'url': 'https://example.com/nuvio.json', 'platform': 'nuvio'}, {'url': 'https://example.com/repo.json', 'platform': 'cloudstream'}]}
        self.assertEqual(update.directory_entries(entries), ['https://example.com/repo.json'])

    def test_unicode_and_space_url_encoding_is_idempotent(self):
        url = update.request_url('https://example.com/Filmİzle A.cs3')
        self.assertEqual(url, 'https://example.com/Film%C4%B0zle%20A.cs3')
        self.assertEqual(update.request_url(url), url)

    def test_cross_repository_versions_do_not_override_priority(self):
        a, b = plugin(version=1), plugin(version=999)
        b['url'] = 'https://other.example/Test.cs3'
        result, _, duplicates = update.merge([({'priority': 0, 'url': 'a'}, [a]), ({'priority': 1, 'url': 'b'}, [b])])
        self.assertEqual(result, [a])
        self.assertEqual(len(duplicates), 1)

    def test_turkish_filter(self):
        result, _, _ = update.merge([({'priority': 0, 'url': 'a'}, [plugin(), plugin('Other', language='en')])], True)
        self.assertEqual([p['internalName'] for p in result], ['Test'])

    def test_invalid_entries(self):
        self.assertFalse(update.plugin_valid(plugin(status=0)))
        self.assertFalse(update.plugin_valid(plugin(version=True)))
        p = plugin(); p['url'] = 'http://example.com/x.cs3'
        self.assertFalse(update.plugin_valid(p))

    def test_broken_list_does_not_hide_healthy_list(self):
        responses = {'https://example.com/repo.json': {'pluginLists': ['https://example.com/bad', 'https://example.com/good']}, 'https://example.com/bad': {}, 'https://example.com/good': [plugin()]}
        row, plugins = update.collect_source({'url': 'https://example.com/repo.json', 'priority': 0}, responses.__getitem__)
        self.assertEqual(row['status'], 'metadata_ok')
        self.assertEqual(len(plugins), 1)
        self.assertEqual(len(row['listErrors']), 1)

    def test_malformed_manifest_is_unavailable(self):
        row, plugins = update.collect_source({'url': 'https://example.com/repo.json', 'priority': 0}, lambda u: {'repos': ['other']})
        self.assertEqual(row['status'], 'unavailable')
        self.assertEqual(plugins, [])

    def test_valid_package_and_bad_hash(self):
        data = io.BytesIO()
        with zipfile.ZipFile(data, 'w') as z:
            z.writestr('manifest.json', json.dumps({'pluginClassName': 'Example'}))
        class Response(io.BytesIO):
            url = 'https://example.com/Test.cs3'
        with patch('update.urllib.request.urlopen', side_effect=lambda *a, **k: Response(data.getvalue())):
            self.assertEqual(update.verify_package(plugin())['status'], 'package_ok')
            self.assertEqual(update.verify_package(plugin(fileHash='sha256-' + '0' * 64))['status'], 'package_failed')

    def test_html_is_not_a_package(self):
        class Response(io.BytesIO):
            url = 'https://example.com/Test.cs3'
        with patch('update.urllib.request.urlopen', return_value=Response(b'<html>Unavailable</html>')):
            self.assertEqual(update.verify_package(plugin())['status'], 'package_failed')

if __name__ == '__main__':
    unittest.main()
