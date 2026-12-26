# Changelog

## Unreleased (proposed v0.2.0)

### Added

- Optional `--sha256` flag for the full original-file SHA-256 digest of successfully inspected JPEG/PNG files. The Python standard library computes the digest incrementally; no dependency change.
- Bounded in-memory snapshot so the reported metadata and digest use the same captured bytes. The original 50 MiB/40 megapixel limits are retained; file identity and status checks reject detectable concurrent changes.
- Three synthetic PNG examples from FortyByte's image-integrity demonstration and new regressions for hash correctness, compatibility, privacy, limits, file changes and failures.

### Preserved

- The original v0.1.0 report when no flag is used, privacy-oriented metadata selection/filtering, supported formats, read-only/offline inspection, exit codes, existing 24 tests, pinned Pillow dependency and MIT licensing.

### Limitations

- The SHA-256 is a file-byte identifier, not proof of provenance, authorship or authenticity. Digesting a file does not redact its metadata.
- Hash mode captures up to 50 MiB of file content in memory (plus overhead), and is not an atomic forensic acquisition. Concurrent changes may evade observation or occur after the final check.
- Actual local verification is Linux, CPython 3.12.16, Pillow 13.0.0. Windows/macOS and hosted CI remain unverified for this proposal. The v0.2.0 changes have not been tagged or released.

## v0.1.0 — existing public release

See [the original release](https://github.com/fortybytesec/exif-inspector/releases/tag/v0.1.0). The release and its original test evidence were not altered.
