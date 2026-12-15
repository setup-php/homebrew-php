"""Run one pre-authorized job on an OS-checked disposable VM."""
import os
from pathlib import Path
import platform
import re
import signal
import subprocess
import sys
import tempfile

import hosted_profiles
import managed_profiles
from managed_runner import check_bottle_sandbox, serve_job, verify_host
from runner_pool import child_environment, download_runner, validate_host


def profile(image, hosted):
    if bool(image) == bool(hosted):
        raise ValueError('Select exactly one image or hosted profile')
    # Earlier controllers can still request the previous size for the same OS and architecture.
    if image and image.startswith('nscloud-ubuntu-') and image.endswith('-16x32'):
        image = image.removesuffix('-16x32') + '-8x16'
    if image in ('blacksmith-4vcpu-ubuntu-2404-arm', 'nscloud-ubuntu-24.04-arm64-8x16') or hosted == 'linux24-arm64':
        return 'ubuntu-24.04', 'arm64'
    if hosted:
        spec = hosted_profiles.PROFILES[hosted]
    else:
        key, provider = next((key, provider) for key, spec in managed_profiles.PROFILES.items()
                             for provider, candidate in spec['images'].items() if candidate == image)
        spec = managed_profiles.PROFILES[key]
        if spec['system'] == 'macOS':
            verify_host(key, provider, image)
    return spec['platform'], spec['arch']


def serve_native(host_platform, arch):
    os.umask(0o077)
    jit = os.environ.pop('RUNNER_JIT_CONFIG')
    if not re.fullmatch(r'runner-pool-native-\d+-\d+-[a-f0-9]{12}', os.environ.pop('POOL')):
        raise ValueError('Invalid environment name')
    if not re.fullmatch(r'[A-Za-z0-9+/=]+', jit):
        raise ValueError('Missing single-use credential')
    env = child_environment(os.environ)
    directory = Path(tempfile.mkdtemp(prefix='native-runner-', dir=os.environ['RUNNER_TEMP']))

    def interrupt(*_):
        raise InterruptedError('Host interrupted')

    signal.signal(signal.SIGTERM, interrupt)
    signal.signal(signal.SIGINT, interrupt)
    try:
        download_runner(directory, arch, host_platform)
        with (directory / 'host.log').open('wb') as log:
            serve_job(directory, env, log, jit=jit)
    finally:
        subprocess.run(['sudo', 'rm', '-rf', '--', str(directory)], check=True)


def main():
    host_platform, arch = profile(os.environ.pop('POOL_IMAGE', ''), os.environ.pop('HOSTED_PROFILE', ''))
    system = platform.system()
    version = platform.freedesktop_os_release()['VERSION_ID'] if system == 'Linux' else platform.mac_ver()[0]
    validate_host(host_platform, arch, system, platform.machine(), version)
    if system == 'Linux':
        check_bottle_sandbox()
    if host_platform == 'xcode-27' and not re.match(r'Xcode 27(?:\.|\s)', subprocess.check_output(['xcodebuild', '-version'], text=True)):
        raise ValueError('Expected Xcode 27')
    print(f'Host verified: {system} {version}, {platform.machine()}.', flush=True)
    serve_native(host_platform, arch)


if __name__ == '__main__':
    try:
        main()
    except BaseException as error:
        print(f'::error::Native runner failed ({type(error).__name__}).', file=sys.stderr)
        sys.exit(1)
