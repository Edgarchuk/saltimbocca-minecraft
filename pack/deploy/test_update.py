import json
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import update


class UpdateTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def put(self, name, data):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(data)
        return path

    def test_versions(self):
        self.assertLess(update.version('v0.1.7-pilot'), update.version('v0.1.8-pilot'))
        self.assertLess(update.version('v1.0.0-pilot.2'), update.version('v1.0.0-pilot.11'))
        self.assertLess(update.version('v1.0.0-pilot'), update.version('v1.0.0'))
        for tag in ('v01.0.0', 'v1/0/0', 'v1.0.0-'):
            with self.assertRaises(ValueError):
                update.version(tag)

    def test_untrusted_zip_entries(self):
        for name in ('../escape', 'config/../bad', 'config/voicechat/secrets', 'server.properties', 'world/level.dat',
                     'local-mods/nested/mod.jar', 'local-mods/script.py', 'local-mods/saltimbocca-player-pregen-dev.jar'):
            with self.subTest(name=name):
                archive = self.root / 'server.zip'
                with zipfile.ZipFile(archive, 'w') as package:
                    package.writestr('lock.json', json.dumps({'version': '0.1.8-pilot'}))
                    package.writestr('local-mods/saltimbocca-player-pregen-0.3.0.jar', b'jar')
                    package.writestr(name, 'must not be installed')
                with self.assertRaises(ValueError):
                    update.unpack(archive, self.root / 'out', 'v0.1.8-pilot')

    def test_version_and_mod_required_at_unpack(self):
        archive = self.root / 'server.zip'
        dest = self.root / 'output'
        with zipfile.ZipFile(archive, 'w') as package:
            package.writestr('lock.json', json.dumps({'version': '0.1.8-pilot'}))
            package.writestr('local-mods/saltimbocca-player-pregen-0.3.0.jar', b'jar')
            package.writestr('local-mods/saltimbocca-corn-recipe-fix.jar', b'recipe fix')
            package.writestr('local-mods/saltimbocca-chipped-brick-wool.jar', b'chipped materials')
            package.writestr('local-mods/saltimbocca-guide.jar', b'field guide')
            package.writestr('config/test.json', '{}')
        self.assertEqual(update.unpack(archive, dest, 'v0.1.8-pilot'), ['config/test.json'])
        self.assertEqual((dest / 'local-mods/saltimbocca-corn-recipe-fix.jar').read_bytes(), b'recipe fix')
        self.assertEqual((dest / 'local-mods/saltimbocca-chipped-brick-wool.jar').read_bytes(), b'chipped materials')
        self.assertEqual((dest / 'local-mods/saltimbocca-guide.jar').read_bytes(), b'field guide')
        with self.assertRaises(ValueError):
            update.unpack(archive, dest, 'v0.1.9-pilot')
        with zipfile.ZipFile(archive, 'a') as package:
            package.writestr('local-mods/saltimbocca-player-pregen-0.4.0.jar', b'second pregen jar')
        with self.assertRaisesRegex(ValueError, 'exactly one Idle Pregen JAR'):
            update.unpack(archive, dest, 'v0.1.8-pilot')

    def test_new_local_jar_installs_without_host_code_changes(self):
        archive = self.root / 'server.zip'
        dest = self.root / 'package'
        payload = self.root / 'payload'
        with zipfile.ZipFile(archive, 'w') as package:
            package.writestr('lock.json', json.dumps({'version': '0.1.8-pilot', 'files': [],
                                                     'minecraft': '1.21.1', 'fabric-loader': '0.16.14'}))
            package.writestr('local-mods/saltimbocca-player-pregen-0.3.0.jar', b'pregen')
            package.writestr('local-mods/future-addon-2.0+fabric.jar', b'new mod')
            package.writestr('server.properties.example', '')
            package.writestr('start.sh', '')
            package.writestr('install.py', 'raise AssertionError("archive installer must not run")')
        update.unpack(archive, dest, 'v0.1.8-pilot')
        host_installer = Path(__file__).resolve().parents[1] / 'server/install.py'
        (dest / 'install.py').write_bytes(host_installer.read_bytes())
        with patch('sys.argv', [str(dest / 'install.py'), str(payload)]), patch('subprocess.run'):
            runpy.run_path(str(dest / 'install.py'), run_name='__main__')
        self.assertEqual((payload / 'mods/future-addon-2.0+fabric.jar').read_bytes(), b'new mod')
        self.assertEqual((payload / 'mods/saltimbocca-player-pregen-0.3.0.jar').read_bytes(), b'pregen')

    def test_apply_and_recover_with_previous_world(self):
        updater = update.Updater(self.root)
        update.write_state(updater.installed, 'v0.1.7-pilot')
        update.write_state(updater.pending, 'v0.1.8-pilot')
        self.put('run/world/level.dat', 'previous world')
        self.put('run/config/test.json', 'old config')
        self.put('run/config/removed.json', 'previously managed config')
        self.put('run/.saltimbocca-managed-configs', 'config/removed.json\n')
        self.put('run/config/saltimbocca-idle-pregen.pause', 'state')
        self.put('run/mods/old.jar', 'old')
        self.put('run/fabric-server.jar', 'old loader')
        self.put('run/server.properties', 'server config')
        self.put('deploy-staging/package/config/test.json', 'tracked config')
        self.put('deploy-staging/payload/mods/new.jar', 'new')
        self.put('deploy-staging/payload/fabric-server.jar', 'new loader')
        import shutil
        shutil.copytree(updater.live, updater.candidate)
        update.apply_payload(updater.candidate, updater.stage / 'payload', updater.stage / 'package', ['config/test.json'])
        self.assertEqual((updater.candidate / 'config/test.json').read_text(), 'tracked config')
        self.assertEqual((updater.candidate / 'server.properties').read_text(), 'server config')
        self.assertEqual((updater.candidate / 'config/saltimbocca-idle-pregen.pause').read_text(), 'state')
        self.assertFalse((updater.candidate / 'config/removed.json').exists())
        self.assertFalse((updater.candidate / 'mods/old.jar').exists())
        updater.live.rename(updater.previous)
        updater.candidate.rename(updater.live)
        self.put('run/world/level.dat', 'modified by failed candidate')
        with patch.object(update, 'gate'):
            updater.recover_at_boot()
        self.assertEqual((updater.live / 'world/level.dat').read_text(), 'previous world')
        self.assertEqual((updater.live / 'config/test.json').read_text(), 'old config')
        self.assertTrue((updater.state / 'failed-v0.1.8-pilot').exists())
        self.assertFalse(updater.pending.exists())


if __name__ == '__main__':
    unittest.main()
