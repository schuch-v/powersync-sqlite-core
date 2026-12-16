# SwiftPM Linux artifact bundle

`PowerSyncSQLiteCore.artifactbundle.zip` packages the GNU/Linux x86-64 and AArch64
outputs of `tool/build_linux.sh` as an [SE-0482] static library. The
`PowerSyncSQLiteCore` C module exposes the loadable extension's
`sqlite3_powersync_init` entry point and `powersync_register_extension()`.
Call the helper before opening SQLite connections. The consuming target needs
SQLite development headers and should link the system `sqlite3` library.

CI packages the existing local build artifacts and release SBOM without
rebuilding. Releases attest the ZIP alongside the other binaries and attach it
to the draft release alongside `static_libs.zip` and the original `bom.json`.

To dry-run packaging from the root of the checkout that produced the inputs
(with Rust, GNU binutils, Python 3.11+, and network access to the notice sources):

```sh
python3 tool/swiftpm-linux/package.py \
  --libraries /path/to/linux-library \
  --sbom /path/to/bom.json \
  --output /tmp/PowerSyncSQLiteCore.artifactbundle.zip
swift package compute-checksum /tmp/PowerSyncSQLiteCore.artifactbundle.zip
```

`--libraries` is the directory containing `libpowersync_x64.linux.a` and
`libpowersync_aarch64.linux.a`. `bom.json` can be generated with
`cd dart && dart tool/generate_sbom.dart > ../bom.json` after `dart pub get`.
Packaging checks both archive architectures, the entry point, and the Rust
compiler embedded in the archives. Identical inputs produce identical ZIP bytes;
the copy of the SBOM in the bundle omits the generated timestamp and serial
number.

When the Linux build recipe, dependency inventory, or Rust toolchain changes,
packaging fails until the notice inventory is reviewed. Update
`notice-sources.json` against the new Linux `cargo tree --locked -p
powersync_loadable --features nightly --target <triple>` for both triples
(`--edges normal,no-proc-macro` for runtime, `--edges normal,build` for the
whole build), and review any new or changed attribution files. Changes to
`tool/build_linux.sh` require refreshing its SHA-256 after reviewing the recipe.
For a Rust update, review the new `build-std` sources and refresh the pinned
source archive, revision, checksums, and notice paths as needed.

[SE-0482]: https://github.com/swiftlang/swift-evolution/blob/main/proposals/0482-swiftpm-static-library-binary-target-non-apple-platforms.md
