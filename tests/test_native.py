from pathlib import Path
import os
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'Scripts'))
import native_runner as native


class NativeHost(unittest.TestCase):
    def test_arm64_requires_native_image(self):
        for image in ('blacksmith-4vcpu-ubuntu-2404-arm', 'nscloud-ubuntu-24.04-arm64-8x16', 'nscloud-ubuntu-24.04-arm64-16x32'):
            self.assertEqual(native.profile(image, ''), ('ubuntu-24.04', 'arm64'))
        self.assertEqual(native.profile('blacksmith-4vcpu-ubuntu-2404', ''), ('ubuntu-latest', 'x64'))
        self.assertEqual(native.profile('', 'linux24-arm64'), ('ubuntu-24.04', 'arm64'))
        with self.assertRaises(ValueError):
            native.profile('blacksmith-4vcpu-ubuntu-2404-arm', 'linux-x64')

    def test_only_jit_is_passed_to_listener(self):
        with tempfile.TemporaryDirectory() as temp, patch.dict(os.environ, {
            'RUNNER_TEMP': temp, 'POOL': 'runner-pool-native-123-1-aabbccddeeff',
            'RUNNER_JIT_CONFIG': 'fixture', 'GH_TOKEN': 'parent-only',
        }), patch.object(native, 'download_runner'), patch.object(native, 'serve_job') as serve, \
                patch.object(native.subprocess, 'run'):
            native.serve_native('ubuntu-24.04', 'arm64')
            self.assertEqual(serve.call_args.kwargs, {'jit': 'fixture'})
            self.assertNotIn('RUNNER_JIT_CONFIG', serve.call_args.args[1])
            self.assertNotIn('GH_TOKEN', serve.call_args.args[1])
            self.assertNotIn('RUNNER_JIT_CONFIG', os.environ)
