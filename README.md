# Herdr Windows bridge

This repository contains the Linux-side stdio bridge currently installed at `~/.local/lib/herdr-windows-bridge/`.

## Install for a Linux account

The imported relay pins UID 1000 and `/run/user/1000`. For another account, run:

```sh
python3 -I install.py
```

The installer writes a private `~/.local/lib/herdr-windows-bridge/` directory. It binds the relay to the installing account's numeric UID and `/run/user/<uid>`, and records source and installed SHA-256 hashes in `installation.json`. The installed relay keeps those values fixed. The installer refuses root, a changed effective UID, unsafe runtime directories, and existing destinations. It does not replace an earlier installation or change a remote machine.

Use `--destination /absolute/new/directory` for a separate installation and `--runtime /absolute/private/runtime` when the host uses another runtime directory. The runtime must already exist, belong to the current account, have mode 0700, and contain no symlink components.

Herdr's `hc` CLI is a separate dependency. Install it through [Herdr's supported installer](https://github.com/herdrdev/herdr-core#install). Installing the CLI and relay does not establish a Windows connection. A Windows publisher must connect its stdio to this host's installed relay in `publish` mode. The matching Herdr machine transport invokes that same relay in `via` mode with an approved peer command. Each connection needs a fresh publisher.

On Docker01 the installed relay pins UID 1001 and `/run/user/1001`. Its commands are:

```sh
python3 -I ~/.local/lib/herdr-windows-bridge/vm_bridge.py publish
python3 -I ~/.local/lib/herdr-windows-bridge/vm_bridge.py via '<exact approved peer command>'
```

`publish` is a protocol endpoint. Run it through the existing authenticated stdio transport. It must retain the Windows peer's input and output streams. Starting it with closed stdin exits immediately. This installation does not reconfigure the Windows publisher's destination or start Windows services.

## Validation

```sh
python3 -m unittest -v test_install
python3 -I test_vm_bridge.py
python3 -I test_edges.py
python3 -I test_regressions.py
```

The installer tests exercise an installed relay with the current UID, binary traffic, refusal to overwrite existing files, unsafe runtime rejection, the command allowlist, and path names containing quotes, whitespace and Unicode. The transport suites use the current test account for their UID fixtures. They cover peer credentials, filesystem permissions, symlinks, reconnects, full-duplex traffic, EOF, deadlines and backpressure. The path-name cases check that runtime names remain data in the generated Python source. Browser testing does not apply to this stdio transport.

## Current transport

`vm_bridge.py publish` creates a private Unix-domain socket under the runtime directory and relays one byte stream. The configured HerdR machine target runs `vm_bridge.py via <approved peer command>`; `via` waits up to ten seconds for the publisher socket and then relays the stream. The publisher is single-use and removes its socket on exit.

The relay enforces a fixed UID, private directory/socket permissions, same-UID peer credentials, an exact command allowlist, and bounded buffers. Preserve those controls when changing the lifecycle.

## Known operational gap

The transport has no supervisor or health/restart integration in this repository yet. If the publisher process is absent, `via` times out. The initial source import includes the installed implementation and its existing regression tests; the next change should make publisher startup, single-instance ownership, reconnect behavior, and health status explicit.

## Files

- `vm_bridge.py` — current installed transport implementation.
- `test_vm_bridge.py`, `test_edges.py`, `test_regressions.py` — existing local regression scripts.
