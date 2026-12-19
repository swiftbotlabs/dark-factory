#!/bin/bash
# Forward every `docker ...` call from the official harness to rootless podman.
# --cgroup-manager=cgroupfs: no systemd user session in this VM (global flag precedes subcommand).
exec podman --cgroup-manager=cgroupfs "$@"
