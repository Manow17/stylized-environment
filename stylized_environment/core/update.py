"""Fetch newer versions of the addon from its GitHub repository."""

import tomllib
import zipfile
from http.client import HTTPException
from pathlib import Path
from urllib.request import urlopen

import bpy

SOURCE = "https://raw.githubusercontent.com/Manow17/stylized-environment/main"
MANIFEST = "blender_manifest.toml"
TIMEOUT = 15
FAILURES = (OSError, HTTPException, ValueError, KeyError, zipfile.BadZipFile)


def installed():
    return _manifest((Path(__file__).resolve().parent.parent / MANIFEST).read_text(encoding="utf-8"))["version"]


def latest():
    return _manifest(_fetch(f"stylized_environment/{MANIFEST}").decode())["version"]


def is_newer(version, than):
    return _numbers(version) > _numbers(than)


def repository():
    """Name of the extension repository this addon runs from, or None when it is not an extension."""
    parts = __package__.split(".")
    return parts[1] if parts[0] == "bl_ext" else None


def download(version):
    """Save the packaged addon to a temporary file, after checking it is what it claims to be."""
    path = Path(bpy.app.tempdir) / f"stylized_environment-{version}.zip"
    path.write_bytes(_fetch(f"dist/{path.name}"))
    with zipfile.ZipFile(path) as package:
        found = _manifest(package.read(MANIFEST).decode())
    if (found["id"], found["version"]) != ("stylized_environment", version):
        raise ValueError("the download is not the expected version")
    return path


def install(path):
    bpy.ops.extensions.package_install_files(
        filepath=str(path), repo=repository(), enable_on_install=True, overwrite=True
    )


def _numbers(version):
    return tuple(map(int, version.split(".")))


def _manifest(text):
    return tomllib.loads(text)


def _fetch(name):
    with urlopen(f"{SOURCE}/{name}", timeout=TIMEOUT) as response:
        return response.read()
