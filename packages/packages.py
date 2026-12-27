import boto3
import json
import os
import shutil
import subprocess
import tempfile
import zipfile


def handler(event, context):

    # Include common Lambda layer binary locations so layer-provided CLIs are discoverable.
    os.environ['PATH'] = '/opt/bin:/opt/python/bin:' + os.environ.get('PATH', '')
    os.environ['UV_CACHE_DIR'] = '/tmp/uv-cache'
    os.environ['UV_PYTHON_DOWNLOADS'] = 'manual'
    os.environ['UV_PYTHON_INSTALL_DIR'] = '/tmp/uv-python'

    packages = [
        'dnspython', 'duckdb', 'fastmcp', 'mangum',
        'maxminddb', 'PyJWT', 'uv', 'whoisit'
    ]

    uv_executable = shutil.which('uv')
    if not uv_executable:
        raise RuntimeError('uv binary not found in Lambda layer. Expected in /opt/bin or /opt/python/bin.')

    print('uv executable: '+uv_executable)
    def run(command):
        try:
            return subprocess.run(command, check=True, capture_output=True, text=True)
        except subprocess.CalledProcessError as err:
            print('command failed: '+' '.join(command))
            if err.stdout:
                print('stdout:\n'+err.stdout)
            if err.stderr:
                print('stderr:\n'+err.stderr)
            raise

    uv_version = run([uv_executable, '--version'])
    print('uv version: '+uv_version.stdout.strip())

    for version in ('3.13', '3.14', '3.15'):
        run([uv_executable, 'python', 'install', '--no-bin', version])
        python = run([uv_executable, 'python', 'find', '--managed-python', version]).stdout.strip()
        if not python:
            raise RuntimeError('No managed Python interpreter found for '+version)
        venv = '/tmp/stacksets-python'+version
        run([python, '-m', 'venv', venv])
        python = os.path.join(venv, 'bin', 'python')

        for package in packages:
            print('package: '+package+' Python '+version)

            if package == 'dnspython':
                install_package = 'dnspython[doh]'
            elif package == 'PyJWT':
                install_package = 'PyJWT[crypto]'
            else:
                install_package = package

            with tempfile.TemporaryDirectory(dir='/tmp') as build_dir:
                install_target = os.path.join(build_dir, 'python')
                report_path = os.path.join(build_dir, 'resolution.json')
                run([
                    python, '-m', 'pip', 'install', '--dry-run', '--ignore-installed',
                    '--only-binary', ':all:', '--report', report_path, install_package,
                ])
                with open(report_path) as report:
                    resolution = json.load(report)
                requirements = [
                    entry['metadata']['name']+'=='+entry['metadata']['version']
                    for entry in resolution['install']
                ]
                if not requirements:
                    raise RuntimeError('No packages resolved for '+install_package+' on Python '+version)
                command = [
                    uv_executable, 'pip', 'install', '--python', python,
                    '--only-binary', ':all:', '--no-deps', '--target', install_target,
                ]
                command.extend(requirements)

                result = run(command)
                print(result.stderr)

                zip_path = os.path.join(build_dir, package+'.zip')
                with zipfile.ZipFile(zip_path, 'w') as zipf:
                    for root, dirs, files in os.walk(install_target):
                        for file in files:
                            path = os.path.join(root, file)
                            zipf.write(path, os.path.relpath(path, build_dir))

                key = 'python'+version+'/'+package+'.zip'
                for region, bucket in (
                    ('us-east-1', 'USE1'),
                    ('us-east-2', 'USE2'),
                    ('us-west-2', 'USW2'),
                ):
                    s3 = boto3.resource('s3', region_name=region)
                    s3.meta.client.upload_file(
                        zip_path,
                        os.environ[bucket],
                        key,
                        ExtraArgs={'ContentType': 'application/zip'}
                    )

    return {
        'statusCode': 200,
        'body': json.dumps('Completed!')
    }
