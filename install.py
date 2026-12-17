#!/usr/bin/env python3
"""Install the relay with a fixed UID and runtime for this Linux account."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import stat
import sys


class InstallError(Exception):
    def __init__(self, code, stage, cause=None, check=None):
        self.code, self.stage, self.cause, self.check = code, stage, cause, check


def install(destination, runtime):
    uid = os.getuid()
    if not uid or os.geteuid() != uid:
        raise InstallError("INSTALL_IDENTITY_REJECTED", "install.identity")
    try:
        info = runtime.lstat()
        checks = {"absolute_path": runtime.is_absolute(),
                  "symlink_components": runtime.resolve() == runtime,
                  "directory_type": stat.S_ISDIR(info.st_mode),
                  "owner_uid": info.st_uid == uid,
                  "private_mode": stat.S_IMODE(info.st_mode) == 0o700}
    except OSError as exc:
        raise InstallError("INSTALL_RUNTIME_READ_FAILED", "install.runtime.inspect", exc) from exc
    for check, passed in checks.items():
        if not passed:
            raise InstallError("INSTALL_RUNTIME_UNSAFE", "install.runtime.validate", check=check)
    try:
        source = Path(__file__).with_name("vm_bridge.py").read_bytes()
    except OSError as exc:
        raise InstallError("INSTALL_SOURCE_READ_FAILED", "install.source.read", exc) from exc
    original = b"UID=1000\nROOT='/run/user/1000'\n"
    if source.count(original) != 1:
        raise InstallError("INSTALL_SOURCE_LAYOUT_UNSUPPORTED", "install.source.bind")
    bound = source.replace(original, f"UID={uid}\nROOT={str(runtime)!r}\n".encode())
    receipt = {"uid": uid, "runtime": str(runtime),
               "source_sha256": hashlib.sha256(source).hexdigest(),
               "installed_sha256": hashlib.sha256(bound).hexdigest()}
    try:
        destination.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    except OSError as exc:
        raise InstallError("INSTALL_PARENT_CREATE_FAILED", "install.parent.create", exc) from exc
    try:
        destination.mkdir(mode=0o700)
    except FileExistsError as exc:
        raise InstallError("INSTALL_DESTINATION_EXISTS", "install.destination.create", exc) from exc
    except OSError as exc:
        raise InstallError("INSTALL_DESTINATION_CREATE_FAILED", "install.destination.create", exc) from exc
    stage = "install.relay.write"
    try:
        with (destination / "vm_bridge.py").open("xb") as output:
            output.write(bound)
        stage = "install.relay.permissions"
        (destination / "vm_bridge.py").chmod(0o500)
        stage = "install.receipt.write"
        with (destination / "installation.json").open("x") as output:
            json.dump(receipt, output, indent=2)
            output.write("\n")
    except OSError as exc:
        code = {"install.relay.write": "INSTALL_RELAY_WRITE_FAILED",
                "install.relay.permissions": "INSTALL_RELAY_PERMISSIONS_FAILED",
                "install.receipt.write": "INSTALL_RECEIPT_WRITE_FAILED"}[stage]
        raise InstallError(code, stage, exc) from exc
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--destination", type=Path,
                        default=Path.home() / ".local/lib/herdr-windows-bridge")
    parser.add_argument("--runtime", type=Path, default=Path(f"/run/user/{os.getuid()}"))
    args = parser.parse_args()
    os.umask(0o077)
    try:
        print(json.dumps(install(args.destination, args.runtime)))
    except InstallError as exc:
        error = {"code": exc.code, "stage": exc.stage}
        if exc.cause is not None:
            error.update(cause=type(exc.cause).__name__, errno=exc.cause.errno)
        if exc.check is not None:
            error["check"] = exc.check
        print(json.dumps({"error": error}), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
