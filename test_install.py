import importlib.util
import json
import os
from pathlib import Path
import socket
import stat
import subprocess
import sys
import tempfile
import unittest


class InstallTests(unittest.TestCase):
    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory(prefix="bridge-install-test-")
        self.addCleanup(self.scratch.cleanup)
        self.root = Path(self.scratch.name)
        self.runtime = self.root / "runtime"
        self.runtime.mkdir(mode=0o700)
        self.target = self.root / "installed"
        self.installer = Path(__file__).with_name("install.py")

    def install(self, runtime=None):
        return subprocess.run(
            [sys.executable, "-I", str(self.installer), "--destination", str(self.target),
             "--runtime", str(runtime or self.runtime)],
            capture_output=True, timeout=3,
        )

    def test_install_binds_current_uid_and_transfers_binary_stream(self):
        result = self.install()
        self.assertEqual(result.returncode, 0, result.stderr)
        receipt = json.loads(result.stdout)
        self.assertEqual(receipt["uid"], os.getuid())
        self.assertEqual(receipt["runtime"], str(self.runtime))
        source = self.target / "vm_bridge.py"
        spec = importlib.util.spec_from_file_location("installed_bridge", source)
        bridge = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(bridge)
        self.assertEqual(bridge.UID, os.getuid())
        self.assertEqual(bridge.ROOT, str(self.runtime))
        self.assertEqual(stat.S_IMODE(source.stat().st_mode), 0o500)
        process = subprocess.Popen([sys.executable, "-I", str(source), "publish"],
                                   stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            self.assertEqual(process.stderr.readline(), b"BRIDGE_READY\n")
            with socket.socket(socket.AF_UNIX) as peer:
                peer.connect(str(self.runtime / bridge.NAME / bridge.SOCKET))
                self.assertEqual(process.stderr.readline(), b"BRIDGE_CONNECTED\n")
                peer.sendall(b"request\x00\xff")
                self.assertEqual(process.stdout.read(9), b"request\x00\xff")
                process.stdin.write(b"response\x00\xfe")
                process.stdin.flush()
                self.assertEqual(peer.recv(10), b"response\x00\xfe")
                peer.shutdown(socket.SHUT_WR)
                process.stdin.close()
            self.assertEqual(process.wait(timeout=5), 0)
            self.assertFalse((self.runtime / bridge.NAME / bridge.SOCKET).exists())
        finally:
            if process.poll() is None:
                process.kill()
                process.wait()
            process.stdout.close()
            process.stderr.close()

    def test_refuses_existing_destination_without_changes(self):
        self.target.mkdir(mode=0o700)
        marker = self.target / "existing"
        marker.write_bytes(b"preserve")
        result = self.install()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(b"INSTALL_DESTINATION_EXISTS", result.stderr)
        self.assertIn(b"install.destination.create", result.stderr)
        self.assertEqual(list(self.target.iterdir()), [marker])
        self.assertEqual(marker.read_bytes(), b"preserve")

    def test_refuses_runtime_symlink(self):
        alias = self.root / "alias"
        alias.symlink_to(self.runtime, target_is_directory=True)
        result = self.install(alias)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(b"INSTALL_RUNTIME_UNSAFE", result.stderr)
        self.assertEqual(json.loads(result.stderr)["error"]["check"], "symlink_components")
        self.assertFalse(self.target.exists())

    def test_refuses_public_runtime(self):
        self.runtime.chmod(0o755)
        result = self.install()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(b"INSTALL_RUNTIME_UNSAFE", result.stderr)
        self.assertEqual(json.loads(result.stderr)["error"]["check"], "private_mode")
        self.assertFalse(self.target.exists())

    def test_installed_bridge_keeps_exact_command_allowlist(self):
        result = self.install()
        self.assertEqual(result.returncode, 0, result.stderr)
        rejected = subprocess.run([sys.executable, "-I", str(self.target / "vm_bridge.py"),
                                   "via", "hostname"], capture_output=True, timeout=3)
        self.assertNotEqual(rejected.returncode, 0)
        self.assertFalse((self.runtime / "herdr-windows-bridge" / "bridge.sock").exists())

    def test_runtime_names_remain_data_in_installed_python(self):
        for name in ["space name", "single'quote", 'double"quote', "line\nbreak", "unicode-é"]:
            with self.subTest(name=name):
                runtime = self.root / name
                runtime.mkdir(mode=0o700)
                self.target = self.root / ("installed-" + str(len(list(self.root.iterdir()))))
                result = self.install(runtime)
                self.assertEqual(result.returncode, 0, result.stderr)
                source = self.target / "vm_bridge.py"
                spec = importlib.util.spec_from_file_location("quoted_bridge", source)
                bridge = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(bridge)
                self.assertEqual(bridge.ROOT, str(runtime))


if __name__ == "__main__":
    unittest.main()
