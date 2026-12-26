# EXIF Inspector

Development version: 0.2.0 (unreleased; latest tagged release v0.1.0)

A small, offline Python utility for examining selected metadata in your own
photographs. It is an educational companion to FortyByte's OSINT series on
EXIF metadata and photo privacy.

A photograph can contain more information than its visible pixels. This tool
helps you understand that information without uploading a file or changing the
original. It reports GPS-directory presence without retrieving its contents and screens camera text for obvious
sensitive values. The screening does not guarantee anonymity.

## Features

- Displays camera manufacturer and model when available.
- Extracts the recorded capture date and time from `DateTimeOriginal`.
- Displays ISO, exposure duration and aperture.
- Reports whether the EXIF GPS directory tag is present, without retrieving
  or displaying its coordinate values.
- Screens camera manufacturer/model text for obvious decimal coordinate pairs,
  email-like values, paths, control characters and multiline text.
- Handles missing fields, common malformed values and unsupported files.
- Uses read-only local file access, with no network or upload code.
- Does not display the input file path in normal output or handled errors.
- Optionally reports a complete, lowercase SHA-256 digest of the original
  file bytes using `--sha256` (standard library only).

This utility supports **JPEG and PNG** images, identified by file content.
Pillow is restricted to JPEG and PNG decoders.
Other formats, including HEIC, RAW, TIFF and GIF, remain unsupported. For safety, files over 50 MiB and images over 40 million pixels
are rejected. PNG inspection concerns the initial image, not every frame
of an animation.

## Installation

Use Python 3.12 and the pinned Pillow dependency. This version was tested
with Python 3.12.16 and Pillow 13.0.0 on Linux. Other operating systems
and Python versions have not been tested for this project.

After downloading and extracting the project folder, open a terminal in it.

**Windows (PowerShell):**

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe exif_inspector.py examples/synthetic-exif-sample.jpg
```

**macOS or Linux:**

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python exif_inspector.py examples/synthetic-exif-sample.jpg
```

Installing Pillow from PyPI normally requires internet access; image
inspection itself does not. If Pillow has already been installed, use that
Python environment. For an entirely offline installation with a matching,
trusted Pillow wheel already downloaded:

```bash
python -m pip install --no-index --find-links ./wheelhouse -r requirements.txt
```

Use the Python executable from the environment you prepared in the commands
below. On Windows this can be `.\.venv\Scripts\python.exe`; on macOS/Linux
it can be `.venv/bin/python`.

## Usage

```bash
python exif_inspector.py "my photo.jpg"
python exif_inspector.py --sha256 "my photo.jpg"
python exif_inspector.py --help
```

Quote paths containing spaces. Only inspect files you own or have permission
to examine. Keep personal images outside the project folder.

Without `--sha256`, the original v0.1.0 metadata-only report is unchanged.
With the flag, the report additionally contains `SHA-256: ` followed by 64
lowercase hexadecimal characters, only after a successful JPEG/PNG inspection.
The digest is calculated incrementally over every original file byte, not
just EXIF metadata, decoded pixels or a re-encoded image. The existing 50 MiB
and 40 megapixel limits, privacy filtering and exit codes still apply.

A file digest can help compare exact byte sequences, but cannot establish
whether an image is authentic, who created it, when it was taken or how it was
edited. Matching hashes are strong evidence of byte identity, not a proof of
provenance; changing metadata alone may change a file hash while decoded
pixels are unchanged. A digest can also identify/link a known file; do not
share personal digests without considering privacy.

In hash mode the file is opened read-only once, checked as a regular file,
read in chunks of at most 256 KiB, and captured in a bounded in-memory byte
snapshot (up to 50 MiB of file content plus buffer/parser overhead). Pillow
inspects those exact captured bytes, rather than rereading the file separately.
Size, identity, mode, modification and change timestamps are checked against
the opened descriptor and the pathname before and after acquisition and after
inspection (access time is ignored). Detectable changes are rejected without
partial metadata/hash output. This is not an atomic forensic snapshot: a
concurrent modification may escape observation depending on filesystem and
platform semantics, or occur after the final check. Use stable local files.
The extra RAM is used only when the flag is selected; there is no temporary
image file or network upload.

### Reproduce the educational demonstration

```bash
python exif_inspector.py examples/synthetic-exif-sample.jpg
```

The included JPEG is the same purpose-created sample used for LinkedIn
Post #002. Its camera labels, timestamp and exposure settings are synthetic.
It was not captured using a real camera, and it is not the AI-generated
coffee image from the post.

The three bundled synthetic PNG files are original fixtures from FortyByte's
image-integrity demonstration. Compare them locally:

```bash
python exif_inspector.py --sha256 examples/original.png
python exif_inspector.py --sha256 examples/identical_copy.png
python exif_inspector.py --sha256 examples/metadata_modified.png
```

The copy matches the original bytes and digest. The modified PNG contains an
added `Comment=Demo` textual metadata chunk; the RGB pixels are unchanged,
but the file bytes and SHA-256 differ. None of these is a personal photo.

See [executed sample output and test results](TEST_RESULTS.md).

## How the code works

1. `main()` uses Python's `argparse` module to accept one local filename
   and an optional `--sha256` flag.
2. `inspect_photo()` checks the path and size, then opens the file in binary
   read-only mode (`rb`). Pillow identifies its format and decodes the image
   to detect common forms of damage. With the flag, `_inspect_with_sha256()`
   hashes the original binary stream in bounded chunks via `hashlib.sha256()`,
   and the in-memory snapshot is parsed by `_inspect_stream()`. File status
   checks reject observable changes, before and after acquisition/validation.
3. `getexif()` reads the EXIF mapping. Camera labels normally reside in the
   root image file directory (IFD); capture settings are usually in a nested
   EXIF directory. The program prefers the nested capture fields and falls
   back to root tags when necessary.
4. `capture_time()` validates the recorded date and time rather than substituting
   a file modification timestamp. `number_text()` validates numeric values
   and preserves exposure fractions, such as `1/125 sec`.
5. GPS reporting checks only whether the EXIF GPS IFD tag is present in
   the root EXIF mapping. The program never calls `get_ifd()` on the GPS
   directory to retrieve its coordinates.
6. `camera_text()` screens free-text camera labels. It rejects control and
   multiline characters, obvious path and email punctuation, and common
   decimal coordinate-pair patterns. Unicode normalization is used only for
   screening; accepted camera names retain their original text.
7. The CLI prints a fixed set of fields and safe error messages. It has no
   code to save, modify or upload the source.

Exit codes: 0 = inspection completed; 1 = inspection failed; 2 = invalid
command-line usage.

## Run the automated tests

From the project folder, with Pillow installed:

```bash
python -m unittest discover -s tests -v
```

The tests create temporary synthetic JPEG/PNG/GIF fixtures, including a GPS
tag with invented values. They cover successful inspection, missing EXIF,
invalid images, unsupported formats, privacy-oriented output, and size
limits. Regression tests check coordinate-like values in camera model and
manufacturer fields, email-like metadata, control characters, paths, and
legitimate camera names. The included demonstration image is hashed before and after
inspection to detect content changes. A separate regression test blocks Python
socket audit events during sample inspection. Added regressions cover optional
SHA-256, exact fixture digests, identical copies, metadata and pixel changes,
complete-file reads including trailing bytes, bounded multi-chunk reads,
file mutation, privacy-safe failures, unchanged input, and CLI compatibility;
the original 24 tests are retained unchanged. For the optimization check:

```bash
python -O -m unittest discover -s tests -v
```

The verification report also ran the subprocess CLI tests with
`PYTHONOPTIMIZE=1`.

## Privacy, ethics and limitations

- Always inspect your own or explicitly authorized images.
- EXIF is only one type of metadata. This utility does not inspect XMP, IPTC,
  maker notes, thumbnail metadata, image content or external records.
- GPS tag presence does not establish that coordinates exist, are valid or
  reflect the actual capture location. Absence does not mean location cannot
  be inferred from other metadata or visible content.
- A camera clock may be wrong; this tool does not infer timezone or convert
  timestamps to UTC. Metadata may be edited, removed or fabricated.
- The tool is not a forensic authenticator, metadata remover, location
  finder, or replacement for a comprehensive privacy review. SHA-256 is an
  opt-in byte fingerprint, not a verification of provenance or authenticity.
  A file hash may remain identifying information. Keep it private when needed.
- The selected camera text tags themselves can contain arbitrary text.
  Common decimal coordinate pairs, email-like strings, obvious paths and
  control/multiline text are withheld. Unusual formats of coordinates,
  identifiers, names and other sensitive text may still pass. Filtering can
  also withhold unusual but legitimate labels; it cannot guarantee anonymity.
  Review all output before sharing it. The
  shell history or operating-system process list may retain the filename
  supplied as an argument.
- Read-only access protects file contents; some file systems may update access
  timestamps. Malformed files that trigger parsing warnings are rejected;
  successful decoding does not establish file authenticity or detect every
  kind of corruption. Keep Pillow updated and avoid processing untrusted
  files in sensitive environments.
- Do not rely on `.gitignore` as a complete privacy safeguard; inspect
  staged changes and never commit personal photographs.

## Project layout

```text
exif-inspector/
├── exif_inspector.py
├── README.md
├── requirements.txt
├── LICENSE
├── .gitignore
├── TEST_RESULTS.md
├── CHANGELOG.md
├── examples/
│   ├── synthetic-exif-sample.jpg
│   ├── original.png
│   ├── identical_copy.png
│   └── metadata_modified.png
└── tests/
    ├── test_exif_inspector.py
    └── test_sha256.py
```

## References

- [NIST FIPS 180-4 Secure Hash Standard](https://csrc.nist.gov/pubs/fips/180-4/upd1/final)
- [Python 3.12 unittest](https://docs.python.org/3.12/library/unittest.html)
- [Python 3.12 hashlib](https://docs.python.org/3.12/library/hashlib.html)
- [Python 3.12 argparse](https://docs.python.org/3.12/library/argparse.html)
- [Python 3.12 os.fstat](https://docs.python.org/3.12/library/os.html#os.fstat)
- [Pillow Image and Exif reference](https://pillow.readthedocs.io/en/stable/reference/Image.html)
- [Pillow EXIF tag names](https://pillow.readthedocs.io/en/stable/reference/ExifTags.html)
- [Pillow Python support](https://pillow.readthedocs.io/en/stable/installation/python-support.html)
- [MIT licence](https://opensource.org/license/mit)

## Development and transparency

This educational project was developed with AI assistance. Documented
demonstration results and automated tests come from actual local execution
against synthetic image fixtures. Readers can reproduce them using the
included sample, pinned dependency and test commands.

## Licence

[MIT](LICENSE) covers the project's original code, documentation and owned
synthetic examples. It permits reuse and modification, including commercial
use, provided copyright and licence notices are retained; it disclaims
warranties. Pillow and other third-party materials retain their own licences.

**FortyByte | Intelligence. Precision. Security.**
