import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import MagicMock, patch


class PackagesTest(unittest.TestCase):
    def setUp(self):
        self.boto3 = MagicMock()
        spec = importlib.util.spec_from_file_location(
            'packages_handler', Path(__file__).parents[1] / 'packages' / 'packages.py'
        )
        self.module = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, {'boto3': self.boto3}):
            spec.loader.exec_module(self.module)

    def test_builds_separate_runtime_archives(self):
        uploads = []
        commands = []
        resolutions = []

        def run(command, **kwargs):
            if command[1:3] == ['python', 'find']:
                return subprocess.CompletedProcess(command, 0, stdout='/tmp/python'+command[-1], stderr='')
            if command[1:4] == ['-m', 'pip', 'install']:
                resolutions.append(command)
                name = command[-1].split('[')[0]
                Path(command[command.index('--report') + 1]).write_text(json.dumps({
                    'install': [
                        {'metadata': {'name': name, 'version': '1.0'}},
                        {'metadata': {'name': 'dependency', 'version': '2.0'}},
                    ]
                }))
            if command[1:3] == ['pip', 'install']:
                commands.append(command)
                target = Path(command[command.index('--target') + 1])
                target.mkdir()
                (target / 'marker').write_text(command[-2] if '--no-deps' in command else command[-1])
            return subprocess.CompletedProcess(command, 0, stdout='uv version', stderr='')

        def upload(path, bucket, key, ExtraArgs):
            with zipfile.ZipFile(path) as archive:
                uploads.append((bucket, key, archive.namelist(), archive.read('python/marker').decode()))
            self.assertEqual(ExtraArgs, {'ContentType': 'application/zip'})

        self.boto3.resource.return_value.meta.client.upload_file.side_effect = upload
        with (
            patch.dict(os.environ, {'USE1': 'use1', 'USE2': 'use2', 'USW2': 'usw2'}),
            patch.object(self.module.shutil, 'which', return_value='/opt/python/bin/uv'),
            patch.object(self.module.subprocess, 'run', side_effect=run),
        ):
            self.module.handler({}, None)

        packages = {
            'dnspython': 'dnspython[doh]', 'duckdb': 'duckdb', 'fastmcp': 'fastmcp',
            'mangum': 'mangum', 'maxminddb': 'maxminddb', 'PyJWT': 'PyJWT[crypto]',
            'uv': 'uv', 'whoisit': 'whoisit',
        }
        self.assertEqual(len(commands), 24)
        self.assertEqual(len(resolutions), 24)
        for command in resolutions:
            self.assertIn(command[0], (
                '/tmp/stacksets-python3.13/bin/python',
                '/tmp/stacksets-python3.14/bin/python',
                '/tmp/stacksets-python3.15/bin/python',
            ))
            self.assertIn('--ignore-installed', command)
            self.assertEqual(command[command.index('--only-binary') + 1], ':all:')
        for version, version_commands in zip(('3.13', '3.14', '3.15'), (commands[:8], commands[8:16], commands[16:])):
            for command in version_commands:
                self.assertEqual(command[command.index('--python') + 1], '/tmp/stacksets-python'+version+'/bin/python')
                self.assertEqual(command[command.index('--only-binary') + 1], ':all:')
                self.assertIn('--no-deps', command)
                self.assertIn('dependency==2.0', command)
        expected = set()
        for version in ('3.13', '3.14', '3.15'):
            for package in packages:
                key = 'python'+version+'/'+package+'.zip'
                for bucket in ('use1', 'use2', 'usw2'):
                    expected.add((bucket, key, package+'==1.0'))
        self.assertEqual(len(uploads), len(expected))
        self.assertEqual({(bucket, key, requirement) for bucket, key, _, requirement in uploads}, expected)
        self.assertTrue(all(names == ['python/marker'] for _, _, names, _ in uploads))

    def test_failed_install_is_not_uploaded(self):
        def run(command, **kwargs):
            if command[1:3] == ['python', 'find']:
                return subprocess.CompletedProcess(command, 0, stdout='/tmp/python'+command[-1], stderr='')
            if command[1:4] == ['-m', 'pip', 'install']:
                if command[0] == '/tmp/stacksets-python3.14/bin/python':
                    raise subprocess.CalledProcessError(1, command, stderr='missing wheel')
                Path(command[command.index('--report') + 1]).write_text(json.dumps({
                    'install': [{'metadata': {'name': command[-1].split('[')[0], 'version': '1.0'}}]
                }))
            return subprocess.CompletedProcess(command, 0, stdout='uv version', stderr='')

        with (
            patch.dict(os.environ, {'USE1': 'use1', 'USE2': 'use2', 'USW2': 'usw2'}),
            patch.object(self.module.shutil, 'which', return_value='/opt/python/bin/uv'),
            patch.object(self.module.subprocess, 'run', side_effect=run),
        ):
            with self.assertRaises(subprocess.CalledProcessError):
                self.module.handler({}, None)

        uploads = self.boto3.resource.return_value.meta.client.upload_file.call_args_list
        self.assertEqual(len(uploads), 24)
        self.assertTrue(all(call.args[2].startswith('python3.13/') for call in uploads))

    def test_selects_older_release_when_newest_excludes_runtime(self):
        original_run = subprocess.run
        archives = []
        with tempfile.TemporaryDirectory() as directory:
            wheels = Path(directory)
            for version, requires in (
                ('1.0', '>=3.0'),
                ('2.0', f'<{sys.version_info.major}.{sys.version_info.minor}'),
            ):
                name = f'fallback_example-{version}'
                with zipfile.ZipFile(wheels / f'{name}-py3-none-any.whl', 'w') as wheel:
                    wheel.writestr(
                        f'{name}.dist-info/METADATA',
                        f'Metadata-Version: 2.1\nName: fallback-example\nVersion: {version}\n'
                        f'Requires-Python: {requires}\n'
                    )
                    wheel.writestr(
                        f'{name}.dist-info/WHEEL',
                        'Wheel-Version: 1.0\nRoot-Is-Purelib: true\nTag: py3-none-any\n'
                    )
                    wheel.writestr(f'{name}.dist-info/RECORD', '')

            def run(command, **kwargs):
                if command[1:3] == ['python', 'find']:
                    return subprocess.CompletedProcess(command, 0, stdout=sys.executable, stderr='')
                if command[1:4] == ['-m', 'pip', 'install'] and command[-1] == 'dnspython[doh]':
                    return original_run(
                        [sys.executable] + command[1:-1] + [
                            '--no-index', '--no-cache-dir', '--find-links', str(wheels),
                            'fallback-example',
                        ],
                        **kwargs,
                    )
                if command[1:4] == ['-m', 'pip', 'install']:
                    Path(command[command.index('--report') + 1]).write_text(json.dumps({
                        'install': [{'metadata': {'name': command[-1].split('[')[0], 'version': '1.0'}}]
                    }))
                if command[1:3] == ['pip', 'install'] and 'fallback-example==1.0' in command:
                    target = Path(command[command.index('--target') + 1])
                    target.mkdir()
                    (target / 'selected').write_text(command[-1])
                return subprocess.CompletedProcess(command, 0, stdout='ok', stderr='')

            def upload(path, bucket, key, ExtraArgs):
                if bucket == 'use1' and key == 'python3.14/dnspython.zip':
                    with zipfile.ZipFile(path) as archive:
                        archives.extend(archive.namelist())

            self.boto3.resource.return_value.meta.client.upload_file.side_effect = upload
            with (
                patch.dict(os.environ, {'USE1': 'use1', 'USE2': 'use2', 'USW2': 'usw2'}),
                patch.object(self.module.shutil, 'which', return_value='/opt/python/bin/uv'),
                patch.object(self.module.subprocess, 'run', side_effect=run),
            ):
                self.module.handler({}, None)

        self.assertEqual(archives, ['python/selected'])


if __name__ == '__main__':
    unittest.main()
