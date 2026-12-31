"""Check both ZIPs: the bundled body goes only where asked, and a user's models, projects and gallery go nowhere."""
from hashlib import sha256
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]


class ReleaseTest(unittest.TestCase):
    def test_licenses_and_file_selection(self):
        with TemporaryDirectory() as work:
            dest = Path(work)

            def build(project, name, *args):
                folder = dest / name
                subprocess.run([sys.executable, 'tools/make-release.py', '--out-dir',
                                str(folder), *args], cwd=project, check=True)
                archive = folder / 'Outfit-Atelier.zip'
                digest = sha256(archive.read_bytes()).hexdigest()
                self.assertEqual((folder / 'Outfit-Atelier.zip.sha256').read_text().split()[0], digest)
                with ZipFile(archive) as z:
                    self.assertIsNone(z.testzip())
                    self.assertEqual(len(z.namelist()), len(set(z.namelist())))
                    self.assertTrue(all(f.startswith('Outfit-Atelier/') for f in z.namelist()))
                    return {f.split('/', 1)[1]: z.read(f) for f in z.namelist()}

            base = build(ROOT, 'clean', '--extract')
            license_text = (ROOT / 'LICENSE').read_text(encoding='utf-8-sig')
            self.assertTrue(license_text.startswith('MIT License\n\nCopyright (c) '))
            self.assertIn('Permission is hereby granted, free of charge', license_text)
            self.assertIn('THE SOFTWARE IS PROVIDED "AS IS"', license_text)
            self.assertEqual(base['LICENSE'], license_text.encode())
            for readme in ('README.md', 'README.en.md'):
                self.assertIn(b'](LICENSE)', base[readme])
            allowed = {line[2:] for line in base['.gitignore'].decode().splitlines()
                       if line.startswith('!/') and not line.endswith('/')}
            body = {f'bodies/{s}/'+f for s in ('female', 'male') for f in (f'BaseBody_{s}.blend', 'metadata.json', 'LICENSE.txt')}
            self.assertEqual(allowed, set(base) | body)
            self.assertFalse(any(f.startswith(('atelier-data/', 'showcase/private/')) for f in base))
            self.assertEqual({f for f in base if f.startswith('bodies/')},
                             {'bodies/README.md', 'bodies/female/README.md', 'bodies/male/README.md'})

            # The tracked body goes into the other ZIP unchanged, together with its version and terms.
            full = build(ROOT, 'with-body', '--with-body')
            self.assertEqual(set(full), allowed)
            for path in body:
                self.assertEqual(full[path], (ROOT / path).read_bytes())

            # Only change the test checkout. Both builds must ignore local and private files.
            copy = dest / 'clean' / 'Outfit-Atelier'
            (copy / 'atelier-data').mkdir()
            (copy / 'atelier-data/library.json').write_bytes(b'{}')
            (copy / 'showcase/private').mkdir()
            (copy / 'showcase/private/photo.webp').write_bytes(b'private')
            extras = {'bodies/female/BaseBody_female.gltf': b'{"asset":{"version":"2.0"},"nodes":[]}',
                      'bodies/LICENSE.txt': b'Common model terms',
                      'bodies/female/LICENSE.txt': b'Slot-specific terms'}  # the clean ZIP holds no body, so the male slot stays empty
            for path, data in extras.items():
                (copy / path).write_bytes(data)
            self.assertEqual(build(copy, 'standard'), base)
            self.assertEqual(build(copy, 'bundled', '--with-body'), {**base, **extras})


if __name__ == '__main__':
    unittest.main()
