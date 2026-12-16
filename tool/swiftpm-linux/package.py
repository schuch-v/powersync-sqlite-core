#!/usr/bin/env python3
"""Package the GNU/Linux core archives and redistribution notices for SwiftPM."""

import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import re
import subprocess
import tarfile
import tempfile
import tomllib
from urllib.request import urlopen
from zipfile import ZipFile, ZipInfo

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
NAME = "PowerSyncSQLiteCore"
BUNDLE = f"{NAME}.artifactbundle"
ARCHIVES = {
    "x86_64-unknown-linux-gnu": ("libpowersync_x64.linux.a", "Advanced Micro Devices X86-64"),
    "aarch64-unknown-linux-gnu": ("libpowersync_aarch64.linux.a", "AArch64"),
}
LEADING_COMMENTS = re.compile(rb"(?:\s+|//[^\r\n]*|/\*.*?\*/)+", re.DOTALL)
NOTICE_MARKER = re.compile(rb"copyright|spdx-license|/\* origin:", re.IGNORECASE)


def command(*args):
    return subprocess.check_output(args, cwd=ROOT, text=True, env={**os.environ, "LC_ALL": "C"})


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def json_bytes(value):
    return (json.dumps(value, indent=2, sort_keys=True) + "\n").encode()


def verify_digest(data, expected, description):
    actual = sha256(data)
    if actual != expected:
        raise ValueError(f"{description}: expected SHA-256 {expected}, got {actual}")
    return data


def download(url, expected):
    with urlopen(url, timeout=60) as response:
        return verify_digest(response.read(), expected, url)


def source_notices(archive, root, source_trees):
    """Keep verbatim leading attribution comments with their source paths."""
    notices = {}
    for member in archive:
        relative = member.name.removeprefix(root)
        if not member.isfile() or not relative.endswith(".rs") or not relative.startswith(source_trees):
            continue
        header = LEADING_COMMENTS.match(archive.extractfile(member).read())
        if header and NOTICE_MARKER.search(header[0]):
            notices[relative] = header[0]
    return b"".join(
        f"--- {path} ---\n".encode() + header + b"\n\n"
        for path, header in sorted(notices.items())
    )


def cargo_tree(triple, edges):
    tree = command(
        "cargo", "tree", "--locked", "-p", "powersync_loadable", "--features", "nightly",
        "--target", triple, "--edges", edges, "--prefix", "none", "--format", "{p}",
    )
    return set(re.findall(r"^(\S+) v(\S+)", tree, re.MULTILINE))


def verify_inventory(actual, expected, label):
    if actual != expected:
        missing = ", ".join(sorted(expected - actual)) or "none"
        added = ", ".join(sorted(actual - expected)) or "none"
        raise ValueError(f"{label} changed (removed: {missing}; added: {added}); review notice-sources.json")


def verify_build_inputs(sources, version):
    recipe = ROOT / "tool" / "build_linux.sh"
    verify_digest(recipe.read_bytes(), sources["buildScriptSha256"], "Linux build recipe; review notice-sources.json")
    rust = sources["rustSource"]
    channel = tomllib.loads((ROOT / "rust-toolchain.toml").read_text())["toolchain"]["channel"]
    compiler_commit = re.search(r"^commit-hash: (\w+)$", command("rustc", "-vV"), re.MULTILINE)[1]
    if (channel, compiler_commit) != (rust["channel"], rust["commit"]):
        raise ValueError(f"Rust toolchain changed ({channel}, {compiler_commit}); review notice-sources.json")

    workspace = {f"{name}@{version}" for name in ("powersync_loadable", "powersync_core", "powersync_sqlite_nostd")}
    runtime = set(sources["runtimeCrates"])
    build = runtime | set(sources["codeGenerators"]) | set(sources["hostOnlyCrates"])
    for triple in ARCHIVES:
        for edges, expected in (("normal,no-proc-macro", runtime), ("normal,build", build)):
            packages = {f"{name}@{version}" for name, version in cargo_tree(triple, edges)}
            verify_inventory(packages - workspace, expected, f"{triple} Cargo tree ({edges})")


def crate_notices(crates):
    registry = "registry+https://github.com/rust-lang/crates.io-index"
    lock = tomllib.loads((ROOT / "Cargo.lock").read_text())
    checksums = {
        f"{package['name']}@{package['version']}": package["checksum"]
        for package in lock["package"]
        if package.get("source") == registry
    }
    files = {}
    for package, notice_paths in crates.items():
        if package not in checksums:
            raise ValueError(f"{package} is missing from the crates.io entries in Cargo.lock")
        name, version = package.split("@")
        root = f"{name}-{version}/"
        data = download(f"https://static.crates.io/crates/{name}/{name}-{version}.crate", checksums[package])
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as archive:
            for path in notice_paths:
                files[f"licenses/crates/{root}{path}"] = archive.extractfile(root + path).read()
            notices = source_notices(archive, root, ("src/",))
            if notices:
                files[f"licenses/crates/{root}source-notices.txt"] = notices
    return files


def rust_notices(source):
    data = download(source["url"], source["sha256"])
    prefix = "rust-src-nightly/"
    library_root = prefix + "rust-src/lib/rustlib/src/rust/"
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:xz") as archive:
        commit = archive.extractfile(prefix + "git-commit-hash").read().decode().strip()
        if commit != source["commit"]:
            raise ValueError(f"Unexpected rust-src commit: {commit}")
        files = {}
        for path in source["noticeFiles"]:
            root = library_root if path.startswith("library/") else prefix
            files[f"licenses/rust/{path}"] = archive.extractfile(root + path).read()
        files["licenses/rust/source-notices.txt"] = source_notices(
            archive, library_root, tuple(source["noticeSourceTrees"])
        )
    return files


def stable_sbom(path, version, runtime):
    sbom = json.loads(path.read_bytes())
    core = sbom["metadata"]["component"]
    if (core["name"], core["version"]) != ("powersync_core", version):
        raise ValueError(f"{path}: expected powersync_core version {version}")
    packages = {
        f"{component['name']}@{component['version']}"
        for component in sbom["components"]
        if component["purl"].startswith("pkg:cargo/") and component["name"] != "powersync_sqlite_nostd"
    }
    verify_inventory(packages, set(runtime), "SBOM runtime inventory")
    # Keep the separately published SBOM intact; omit only its run-specific fields here.
    sbom.pop("serialNumber", None)
    sbom["metadata"].pop("timestamp", None)
    return json_bytes(sbom)


def validate_archive(path, data, machine, rust_commit):
    if not data.startswith(b"!<arch>\n"):
        raise ValueError(f"{path}: expected a self-contained static archive")
    headers = command("readelf", "--file-header", path)
    for field, expected in (("Class", "ELF64"), ("Machine", machine), ("Type", "REL (Relocatable file)")):
        values = set(re.findall(rf"^\s*{field}:\s*(.+)$", headers, re.MULTILINE))
        if values != {expected}:
            raise ValueError(f"{path}: expected ELF {field} {expected}, got {values}")
    if "sqlite3_powersync_init" not in command("nm", "-gj", "--defined-only", path).splitlines():
        raise ValueError(f"{path}: missing sqlite3_powersync_init")
    comments = command("readelf", "--string-dump=.comment", path)
    commits = set(re.findall(r"rustc version [^\n(]+ \(([0-9a-f]+) ", comments))
    if not commits or any(not rust_commit.startswith(commit) for commit in commits):
        raise ValueError(f"{path}: Rust compiler does not match the reviewed Rust source ({rust_commit})")


def package_files(libraries, sbom_path):
    version = tomllib.loads((ROOT / "Cargo.toml").read_text())["workspace"]["package"]["version"]
    sources_path = HERE / "notice-sources.json"
    sources = json.loads(sources_path.read_bytes())
    verify_build_inputs(sources, version)

    files = {
        "LICENSE": (ROOT / "LICENSE").read_bytes(),
        "NOTICE": (ROOT / "NOTICE").read_bytes(),
        "bom.json": stable_sbom(sbom_path, version, sources["runtimeCrates"]),
        "include/module.modulemap": (HERE / "include/module.modulemap").read_bytes(),
        "include/powersync_sqlite_core.h": (HERE / "include/powersync_sqlite_core.h").read_bytes(),
        "THIRD-PARTY-NOTICES.md": (HERE / "THIRD-PARTY-NOTICES.md").read_bytes(),
        "licenses/sources.json": sources_path.read_bytes(),
        "licenses/Cargo.lock": (ROOT / "Cargo.lock").read_bytes(),
    }
    rust = sources["rustSource"]
    variants = []
    archive_digests = {}
    for triple, (name, machine) in ARCHIVES.items():
        archive = libraries / name
        data = archive.read_bytes()
        validate_archive(archive, data, machine, rust["commit"])
        path = f"{triple}/{name}"
        files[path] = data
        archive_digests[path] = sha256(data)
        variants.append({
            "path": path,
            "supportedTriples": [triple],
            "staticLibraryMetadata": {
                "headerPaths": ["include"],
                "moduleMapPath": "include/module.modulemap",
            },
        })

    files["info.json"] = json_bytes({
        "schemaVersion": "1.0",
        "artifacts": {NAME: {"version": version, "type": "staticLibrary", "variants": variants}},
    })
    files["provenance.json"] = json_bytes({
        "sourceCommit": command("git", "rev-parse", "HEAD").strip(),
        "rustCommit": rust["commit"],
        "archiveSha256": archive_digests,
    })
    files.update(crate_notices(sources["runtimeCrates"] | sources["codeGenerators"]))
    files.update(rust_notices(rust))
    for path, (url, digest) in sources["individualFiles"].items():
        files[f"licenses/{path}"] = download(url, digest)
    return files


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--libraries", type=Path, required=True, help="directory with the native Linux build outputs")
    parser.add_argument("--sbom", type=Path, required=True, help="core build SBOM (bom.json)")
    parser.add_argument("--output", type=Path, required=True, help=f"destination {BUNDLE}.zip")
    args = parser.parse_args()

    try:
        files = package_files(args.libraries.resolve(), args.sbom)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=args.output.parent) as temp:
            staged = Path(temp) / args.output.name
            # Sorted entries, fixed ZipInfo timestamps and permissions, no compressor variability.
            with ZipFile(staged, "w") as archive:
                for name, data in sorted(files.items()):
                    entry = ZipInfo(f"{BUNDLE}/{name}")
                    entry.create_system = 3  # Unix file mode
                    entry.external_attr = 0o100644 << 16
                    archive.writestr(entry, data)
            os.replace(staged, args.output)
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"SwiftPM Linux packaging: {error}\n")

    print(f"{sha256(args.output.read_bytes())}  {args.output}")


if __name__ == "__main__":
    main()
