# Executed verification — proposed v0.2.0 (unreleased)

26 December 2026, IST. Actual local execution: Linux x86-64, CPython 3.12.16,
Pillow 13.0.0. Synthetic files only. No new dependency, no public release,
no hosted CI run, and no actual tests on Windows/macOS.

## Observed test outcomes

| Suite | Tests | Time | Result |
| --- | ---: | ---: | --- |
| Original v0.1.0 recovered commit | 24 | 8.455 s | PASS |
| Proposed v0.2.0, normal interpreter | 45 (24 unchanged + 21 new) | 13.922 s | PASS |
| Proposed v0.2.0, `-O` with `PYTHONOPTIMIZE=1` inherited by subprocesses | 45 | 42.739 s | PASS |
| Deliberately wrong digest in disposable source copy | 1 selected regression | exit 1 | EXPECTED FAIL |
| Exact original implementation restored in that disposable copy | 1 selected regression | 0.509 s | PASS |

The wrong-digest negative control deliberately altered one digest character;
the actual digest test rejected it. The original candidate source was not
modified, and byte equality was verified after restoring the disposable copy.
Actual console logs were recorded during local verification. The original test file,
Pillow pin, JPEG fixture, licence and `.gitignore` remain byte-for-byte equal
to commit `0e7a3dc40a97b0ac3d234c7bb5198cb95520a341` (v0.1.0).

## Actual CLI sample output

```text
$ python exif_inspector.py --sha256 examples/original.png
EXIF Inspector | Read-only report
Format: PNG
Camera manufacturer: Not recorded
Camera model: Not recorded
Recorded capture date: Not recorded
Recorded capture time: Not recorded
ISO: Not recorded
Exposure: Not recorded
Aperture: Not recorded
EXIF GPS metadata: Not present
SHA-256: 6d1a0a3d5e825f31909739540230310b77558d5eac8ce434c9eaa215ec88fdf4
Recorded timestamps may be inaccurate; timezone is not inferred.
GPS status is limited to the EXIF GPS tag, not all location metadata.
Review camera text before sharing; filtering cannot guarantee anonymity.
```

The independent Linux `sha256sum` output before and after CLI inspection
matched the CLI report and confirmed the fixtures were unchanged:

| File | File bytes | Actual SHA-256 |
| --- | ---: | --- |
| synthetic-exif-sample.jpg | 11399 | `eb71d5e805fd64fd9ed1aa89956a8aeffcfb895d47e2ba43e508132e5b25bd7f` |
| original.png | 177 | `6d1a0a3d5e825f31909739540230310b77558d5eac8ce434c9eaa215ec88fdf4` |
| identical_copy.png | 177 | `6d1a0a3d5e825f31909739540230310b77558d5eac8ce434c9eaa215ec88fdf4` |
| metadata_modified.png | 201 | `e83389f835784b0f34591bd3c204277b41759024e9f38cd25e6c9a9f2c786a43` |

Every fixture's metadata-only stdout matched the baseline executable exactly;
`cmp` confirmed the original PNG and copy are identical bytes. Unit tests
confirmed that the metadata-only PNG has the same decoded RGB pixels and an
added Comment text field, while the file digest differs. A temporary
pixel-modified image was also verified to differ. Full-file digest checks
included trailing bytes and a multi-chunk image; all reads were bounded.

## Error handling and integrity regressions

Tests cover missing/non-regular input, unsupported GIF, malformed/truncated
JPEG, retained file/pixel caps, mocked permission denial and simulated read
failure, change/size detection, simulated disappearing pathname during
inspection, same-size timestamp changes, camera-text privacy, CLI help and
argument errors, input equality after inspection, and absence of socket audit
events for the hash inspection. Mocked failures are intentional, not claimed
as an actual OS-level denial. No personal images or third-party services were
used in testing. The digest and EXIF report refer to the same captured byte
sequence; the snapshot is bounded but not an atomic forensic acquisition.
An adversarial or otherwise undetectable concurrent modification may escape
status checks. File digests cannot establish authenticity or provenance.

## Original release record (preserved below)

# Executed verification — v0.1.0

Tested locally on 22 December 2026 (IST), using only synthetic images.

## Runtime

```text
OS: Linux
Python: 3.12.16
Pillow: 13.0.0
```

## Actual sample execution

```text
$ python3 exif_inspector.py examples/synthetic-exif-sample.jpg
EXIF Inspector | Read-only report
Format: JPEG
Camera manufacturer: Demo Manufacturer
Camera model: Demo Camera
Recorded capture date: 2026-12-20
Recorded capture time: 10:30:00
ISO: 100
Exposure: 1/125 sec
Aperture: f/4
EXIF GPS metadata: Not present
Recorded timestamps may be inaccurate; timezone is not inferred.
GPS status is limited to the EXIF GPS tag, not all location metadata.
Review camera text before sharing; filtering cannot guarantee anonymity.
```

## Original sample integrity

SHA-256 immediately before and after running the CLI:

```text
Before: eb71d5e805fd64fd9ed1aa89956a8aeffcfb895d47e2ba43e508132e5b25bd7f
After:  eb71d5e805fd64fd9ed1aa89956a8aeffcfb895d47e2ba43e508132e5b25bd7f
```

The original LinkedIn Post #002 fixture also matches the bundled JPEG
byte for byte.

## Additional privacy regression: actual CLI output

A separate synthetic JPEG was created containing the independently reported
coordinate-like camera model string and a fictional example email address
in the manufacturer tag. The EXIF GPS directory was absent. Running the
updated CLI gave the output below. The actual strings were withheld, the
temporary filename was not displayed, and the fixture SHA-256 was unchanged.

```text
EXIF Inspector | Read-only report
Format: JPEG
Camera manufacturer: Withheld (unexpected text)
Camera model: Withheld (unexpected text)
Recorded capture date: Not recorded
Recorded capture time: Not recorded
ISO: Not recorded
Exposure: Not recorded
Aperture: Not recorded
EXIF GPS metadata: Not present
Recorded timestamps may be inaccurate; timezone is not inferred.
GPS status is limited to the EXIF GPS tag, not all location metadata.
Review camera text before sharing; filtering cannot guarantee anonymity.
```

This confirms the specific reported issue is fixed; it does not establish
that every possible sensitive free-text value can be detected.

## Complete automated test run

```text
$ python3 -m unittest discover -s tests -v
test_arg_errors_do_not_echo_paths (test_exif_inspector.InspectorTests.test_arg_errors_do_not_echo_paths) ... ok
test_camera_text_filter_unicode_and_paths (test_exif_inspector.InspectorTests.test_camera_text_filter_unicode_and_paths) ... ok
test_cli_runs_without_network (test_exif_inspector.InspectorTests.test_cli_runs_without_network) ... ok
test_control_and_multiline_metadata_withheld (test_exif_inspector.InspectorTests.test_control_and_multiline_metadata_withheld) ... ok
test_coordinate_like_camera_model_withheld (test_exif_inspector.InspectorTests.test_coordinate_like_camera_model_withheld) ... ok
test_coordinate_like_manufacturer_withheld (test_exif_inspector.InspectorTests.test_coordinate_like_manufacturer_withheld) ... ok
test_email_like_metadata_withheld (test_exif_inspector.InspectorTests.test_email_like_metadata_withheld) ... ok
test_format_detected_from_bytes_not_extension (test_exif_inspector.InspectorTests.test_format_detected_from_bytes_not_extension) ... ok
test_invalid_and_truncated_image (test_exif_inspector.InspectorTests.test_invalid_and_truncated_image) ... ok
test_invalid_date_not_replaced_by_modification_date (test_exif_inspector.InspectorTests.test_invalid_date_not_replaced_by_modification_date) ... ok
test_invalid_numeric_values (test_exif_inspector.InspectorTests.test_invalid_numeric_values) ... ok
test_jpeg_without_exif (test_exif_inspector.InspectorTests.test_jpeg_without_exif) ... ok
test_legitimate_camera_models_preserved (test_exif_inspector.InspectorTests.test_legitimate_camera_models_preserved) ... ok
test_limits (test_exif_inspector.InspectorTests.test_limits) ... ok
test_linkedin_sample_and_no_file_changes (test_exif_inspector.InspectorTests.test_linkedin_sample_and_no_file_changes) ... ok
test_missing_file_and_directory (test_exif_inspector.InspectorTests.test_missing_file_and_directory) ... ok
test_nested_gps_presence_does_not_reveal_values (test_exif_inspector.InspectorTests.test_nested_gps_presence_does_not_reveal_values) ... ok
test_no_original_date_does_not_use_other_timestamp (test_exif_inspector.InspectorTests.test_no_original_date_does_not_use_other_timestamp) ... ok
test_path_like_camera_value_withheld (test_exif_inspector.InspectorTests.test_path_like_camera_value_withheld) ... ok
test_pillow_format_allowlist (test_exif_inspector.InspectorTests.test_pillow_format_allowlist) ... ok
test_png_with_exif (test_exif_inspector.InspectorTests.test_png_with_exif) ... ok
test_png_without_exif (test_exif_inspector.InspectorTests.test_png_without_exif) ... ok
test_root_capture_fields (test_exif_inspector.InspectorTests.test_root_capture_fields) ... ok
test_unsupported_gif (test_exif_inspector.InspectorTests.test_unsupported_gif) ... ok

----------------------------------------------------------------------
Ran 24 tests in 3.238s

OK
```

The original 17 tests were retained. Seven additional regression tests cover
coordinate-like model/manufacturer fields, email-like metadata, control and
multiline text, Unicode/path variants, ordinary camera names, and explicit
Pillow decoder restriction. Existing tests cover GPS privacy, invalid and
unsupported images, missing fields, size limits, file integrity, and CLI
inspection while Python socket audit events are blocked.

No personal photographs were examined. No network dependency was needed
for these executions. Only Linux was tested.

## Clean archive verification

The eight-file ZIP was extracted into a new temporary directory, and the
entire suite was run there:

```text
----------------------------------------------------------------------
Ran 24 tests in 2.768s

OK
```

The ZIP entries matched the source files byte for byte and passed the ZIP
integrity check.
