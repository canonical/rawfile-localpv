#
# Copyright 2024 Canonical, Ltd.
#
import subprocess
from pathlib import Path

import pytest
import yaml
from k8s_test_harness.util import docker_util, env_util

TEST_PATH = Path(__file__)
REPO_PATH = TEST_PATH.parent.parent.parent

REQUIRED_STARTUP_ENV = {
    "NAMESPACE": "kube-system",
    "NODE_DS": "ck-storage-rawfile-csi-node",
    "INTERNAL_PORT": "50051",
    "INTERNAL_SIGNATURE": "sanity-test-signature",
    "CSI_DRIVER__ENDPOINT": "unix:///tmp/csi.sock",
    "CSI_DRIVER__NODEID": "sanity-test-node",
    "CSI_DRIVER__PLUGIN_TYPE": "controller",
}


def _image_versions():
    all_rockcrafts = REPO_PATH.glob("**/rockcraft.yaml")
    yamls = [yaml.safe_load(rock.read_bytes()) for rock in all_rockcrafts]
    return [rock["version"] for rock in yamls]


def _run_entrypoint(image: str, args=None, env=None):
    cmd = ["docker", "run", "--rm"]
    for key, value in (env or {}).items():
        cmd.extend(["-e", f"{key}={value}"])
    cmd.append(image)
    if args:
        cmd.extend(args)
    return subprocess.run(cmd, check=False, capture_output=True, text=True)


@pytest.mark.parametrize("image_version", _image_versions())
@pytest.mark.parametrize(
    "container_args",
    [
        [],
        ["csi-driver", "--enable-metrics=false"],
    ],
)
def test_entrypoint_starts_driver_with_required_env(image_version, container_args):
    rock = env_util.get_build_meta_info_for_rock_version(
        "rawfile-localpv", image_version, "amd64"
    )
    process = _run_entrypoint(
        rock.image,
        args=container_args,
        env=REQUIRED_STARTUP_ENV,
    )
    output = f"{process.stdout}\n{process.stderr}"
    # Pebble exits 10 on post-startup failure, or 1 if failure aborts startup.
    assert process.returncode in (1, 10), output
    assert "lightkube.core.exceptions.ConfigError" in output
    assert "Configuration file" in output
    assert "not found" in output


@pytest.mark.parametrize("image_version", _image_versions())
def test_entrypoint_validates_required_env_vars(image_version):
    rock = env_util.get_build_meta_info_for_rock_version(
        "rawfile-localpv", image_version, "amd64"
    )
    process = _run_entrypoint(rock.image)
    output = f"{process.stdout}\n{process.stderr}"
    assert process.returncode in (1, 10), output
    assert "ValidationError" in output
    assert "namespace" in output


@pytest.mark.parametrize("image_version", _image_versions())
def test_runtime_dependencies_and_extensions(image_version):
    rock = env_util.get_build_meta_info_for_rock_version(
        "rawfile-localpv", image_version, "amd64"
    )
    # Check precompiled CFFI extension, regenerated protos, FIPS MD5 hash, and OpenSSL 3.
    py_check = (
        "import _fallocate, ssl; "
        "from csi import csi_pb2; "
        "from internal import internal_pb2; "
        "from utils.task_manager import TaskManager, TaskName; "
        "h = TaskManager.hash_task_info(None, TaskName.CREATE_VOLUME, 'v1'); "
        "assert len(h) == 32; "
        "print(ssl.OPENSSL_VERSION)"
    )
    py_proc = docker_util.run_in_docker(
        rock.image,
        ["python3", "-c", py_check],
        docker_args=["-w", "/rawfile", "-e", "NAMESPACE=sanity-test"],
    )
    assert "OpenSSL 3." in py_proc.stdout

    # Check usrmerge shell paths and storage CLIs used by rawfile.
    cli_check = (
        "for bin in /bin/sh bash mkfs.ext4 resize2fs mkfs.xfs xfs_growfs "
        "mkfs.btrfs btrfs losetup findmnt blkid mount umount truncate; do "
        'command -v "$bin" >/dev/null || exit 1; '
        "done; echo ok"
    )
    cli_proc = docker_util.run_in_docker(rock.image, ["bash", "-c", cli_check])
    assert "ok" in cli_proc.stdout
