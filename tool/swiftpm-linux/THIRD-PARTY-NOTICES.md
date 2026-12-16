# PowerSync SQLite core — GNU/Linux notices

The accompanying `LICENSE` and `NOTICE` cover PowerSync SQLite core, including
the `powersync_loadable`, `powersync_core`, and `powersync_sqlite_nostd` crates.
`provenance.json` identifies the source commit, Rust compiler commit, and
SHA-256 of each input archive. `bom.json` records the runtime crate inventory;
only its per-run serial number and timestamp are omitted.

## Application crates

`licenses/crates/` contains the original license files from the versioned
crates.io packages, verified against `licenses/Cargo.lock`. The selection in
`licenses/sources.json` uses MIT where there is a choice between MIT and
Apache-2.0 or between MIT and the Unlicense. It also retains `memchr`'s
`COPYING` statement. `const_format`, `konst`, and `konst_macro_rules` use the
Zlib license. Source-notice files retain marked leading comments and their
original file paths, including notices for code that may be disabled or
optimized away on these targets. The inventory includes license texts from
direct code generators as a precaution for generated source; host-side build
tools are not linked into the archives.

The workspace generates bindings from SQLite's public-domain headers. SQLite
and GNU/Linux system libraries are external to these archives. The upstream
SQLite headers give this blessing:

```text
May you do good and not evil.
May you find forgiveness for yourself and forgive others.
May you share freely, never taking more than you give.
```

## Rust runtime

The Linux builds use `-Z build-std=panic_abort,core,alloc`. The original Rust
`COPYRIGHT`, `LICENSE-MIT`, and `LICENSE-APACHE` in `licenses/rust/` come from
the pinned `rust-src` distribution in `licenses/sources.json`. The MIT option
applies to the generally dual-licensed Rust code; files with separate terms
retain their applicable notices. The Unicode 3.0 terms for `core`'s Unicode data
and notices for in-tree SIMD and architecture modules are included.

The combined `library/compiler-builtins/LICENSE.txt` retains MIT,
Apache-2.0 with the LLVM exception, and compiler-rt derivation notices. The
LLVM exception and the upstream compiler-rt credits accompany it.
`library/compiler-builtins/libm/LICENSE.txt` retains MIT and third-party
derivation notices for the Rust libm code included by `compiler_builtins`.
`licenses/rust/source-notices.txt` preserves leading attribution comments,
including the CORE-MATH `cbrt` attribution, the Sun permission notice in
`cbrtf`, and source origins for the musl-derived generic math routines.
