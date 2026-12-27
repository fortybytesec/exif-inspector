"""Optional SHA-256 regressions. All files and values are synthetic."""

from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from PIL import ExifTags, Image
import exif_inspector as inspector

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "exif_inspector.py"
EXAMPLES = ROOT / "examples"
JPEG = EXAMPLES / "synthetic-exif-sample.jpg"
ORIGINAL = EXAMPLES / "original.png"
COPY = EXAMPLES / "identical_copy.png"
METADATA = EXAMPLES / "metadata_modified.png"
BASELINE_JPEG_STDOUT = """EXIF Inspector | Read-only report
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
"""


class StreamProbe:
    """Observe reads on the real binary stream, optionally mutate a fixture."""

    def __init__(self, stream, sizes, after_read=None):
        self.stream, self.sizes, self.after_read = stream, sizes, after_read

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.stream.close()

    def fileno(self):
        return self.stream.fileno()

    def read(self, size):
        self.sizes.append(size)
        data = self.stream.read(size)
        if self.after_read is not None:
            fn, self.after_read = self.after_read, None
            fn()
        return data


class SHA256Tests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)

    def cli(self, *args):
        return subprocess.run([sys.executable, str(CLI), *map(str, args)],
                              capture_output=True, text=True, check=False)

    def digest(self, filename):
        # Independent one-shot calculation, not the inspector's chunk function.
        return hashlib.sha256(Path(filename).read_bytes()).hexdigest()

    def check_digest(self, filename):
        result = self.cli('--sha256', filename)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, '')
        lines = [x for x in result.stdout.splitlines() if x.startswith('SHA-256: ')]
        self.assertEqual(len(lines), 1)
        actual = lines[0].split(': ', 1)[1]
        self.assertRegex(actual, r'^[a-f0-9]{64}$')
        self.assertEqual(actual, self.digest(filename))
        self.assertNotIn(str(filename), result.stdout + result.stderr)
        return actual, result.stdout

    def check_error(self, result, filename):
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout, '')
        self.assertTrue(result.stderr.startswith('Error: '))
        self.assertNotIn(str(filename), result.stderr)
        self.assertNotIn('Traceback', result.stderr)
        self.assertNotIn('SHA-256:', result.stderr)

    def test_no_flag_matches_original_jpeg_output(self):
        result = self.cli(JPEG)
        self.assertEqual((result.returncode, result.stdout, result.stderr),
                         (0, BASELINE_JPEG_STDOUT, ''))
        for fixture in (ORIGINAL, COPY, METADATA):
            plain = self.cli(fixture)
            _, hashed = self.check_digest(fixture)
            self.assertEqual(plain.returncode, 0)
            self.assertEqual(plain.stdout, ''.join(line for line in hashed.splitlines(True)
                                                    if not line.startswith('SHA-256: ')))

    def test_no_flag_does_not_execute_hash(self):
        with patch('exif_inspector.hashlib.sha256', side_effect=RuntimeError('unexpected hash')):
            report = inspector.inspect_photo(JPEG)
        self.assertNotIn('SHA-256', report)
        self.assertEqual(report['Camera model'], 'Demo Camera')

    def test_entire_original_file_including_trailing_bytes(self):
        appended = self.folder / 'trailing-bytes.jpg'
        appended.write_bytes(JPEG.read_bytes() + b'synthetic trailing bytes')
        self.assertNotEqual(self.check_digest(JPEG)[0], self.check_digest(appended)[0])

    def test_jpeg_complete_digest_and_flag_order(self):
        actual, output = self.check_digest(JPEG)
        self.assertEqual(actual, 'eb71d5e805fd64fd9ed1aa89956a8aeffcfb895d47e2ba43e508132e5b25bd7f')
        after_arg = self.cli(JPEG, '--sha256')
        self.assertEqual((after_arg.returncode, after_arg.stdout, after_arg.stderr), (0, output, ''))

    def test_exact_same_copy_same_digest(self):
        self.assertEqual(ORIGINAL.read_bytes(), COPY.read_bytes())
        actual, _ = self.check_digest(ORIGINAL)
        self.assertEqual(actual, '6d1a0a3d5e825f31909739540230310b77558d5eac8ce434c9eaa215ec88fdf4')
        self.assertEqual(actual, self.check_digest(COPY)[0])

    def test_metadata_only_changes_digest_same_pixels(self):
        with Image.open(ORIGINAL) as left, Image.open(METADATA) as right:
            self.assertEqual(left.size, right.size)
            self.assertEqual(left.mode, right.mode)
            self.assertEqual(left.tobytes(), right.tobytes())
            self.assertNotIn('Comment', left.info)
            self.assertEqual(right.info['Comment'], 'Demo')
        orig, _ = self.check_digest(ORIGINAL)
        modified, _ = self.check_digest(METADATA)
        self.assertEqual(modified, 'e83389f835784b0f34591bd3c204277b41759024e9f38cd25e6c9a9f2c786a43')
        self.assertNotEqual(orig, modified)

    def test_changed_pixel_changes_file_digest(self):
        changed = self.folder / 'changed.png'
        with Image.open(ORIGINAL) as image:
            previous = image.getpixel((0, 0))
            image.putpixel((0, 0), (previous[0] ^ 1, previous[1], previous[2]))
            image.save(changed)
        with Image.open(ORIGINAL) as left, Image.open(changed) as right:
            self.assertNotEqual(left.tobytes(), right.tobytes())
        self.assertNotEqual(self.check_digest(ORIGINAL)[0], self.check_digest(changed)[0])

    def test_multichunk_original_bytes_and_read_sizes(self):
        image_path = self.folder / 'big.png'
        with Image.new('RGB', (512, 512), 'gray') as image:
            image.save(image_path, compress_level=0)
        self.assertGreater(image_path.stat().st_size, inspector.HASH_CHUNK_BYTES * 2)
        sizes = []
        original_fdopen = os.fdopen
        def probe(fd, mode):
            return StreamProbe(original_fdopen(fd, mode), sizes)
        with patch('exif_inspector.os.fdopen', side_effect=probe):
            report = inspector.inspect_photo(image_path, include_sha256=True)
        self.assertEqual(report['SHA-256'], self.digest(image_path))
        self.assertGreaterEqual(len(sizes), 4)  # includes bounded EOF probe
        self.assertTrue(all(0 < length <= inspector.HASH_CHUNK_BYTES for length in sizes))

    def test_windows_path_and_handle_ctime_can_differ(self):
        # CPython 3.12 exposes different ctime semantics on Windows.
        # A synthetic pair makes this regression deterministic on every OS.
        named = SimpleNamespace(st_dev=1, st_ino=2, st_mode=0o100666,
                                st_size=177, st_mtime_ns=400,
                                st_birthtime_ns=100, st_ctime_ns=100)
        opened = SimpleNamespace(**{**vars(named), 'st_ctime_ns': 400})
        stream = SimpleNamespace(fileno=lambda: 7)
        path = SimpleNamespace(stat=lambda: named)
        with patch.object(inspector.sys, 'platform', 'win32'), \
             patch.object(inspector.os, 'fstat', return_value=opened):
            inspector._require_unchanged(stream, path, named, opened)

    def test_windows_still_rejects_detectable_changes(self):
        named = SimpleNamespace(st_dev=1, st_ino=2, st_mode=0o100666,
                                st_size=177, st_mtime_ns=400,
                                st_birthtime_ns=100, st_ctime_ns=100)
        opened = SimpleNamespace(**{**vars(named), 'st_ctime_ns': 400})
        stream = SimpleNamespace(fileno=lambda: 7)
        with patch.object(inspector.sys, 'platform', 'win32'):
            # Both path and descriptor signatures must remain unchanged.
            for source, baseline in [('path', named), ('handle', opened)]:
                for field in ('st_dev', 'st_ino', 'st_mode', 'st_size',
                              'st_mtime_ns', 'st_birthtime_ns', 'st_ctime_ns'):
                    with self.subTest(source=source, field=field):
                        changed = SimpleNamespace(**vars(baseline))
                        setattr(changed, field, getattr(changed, field) + 1)
                        current_named = changed if source == 'path' else named
                        current_opened = changed if source == 'handle' else opened
                        path = SimpleNamespace(stat=lambda: current_named)
                        with patch.object(inspector.os, 'fstat', return_value=current_opened):
                            with self.assertRaisesRegex(inspector.InspectionError, 'Image changed'):
                                inspector._require_unchanged(stream, path, named, opened)
            # Different identities are rejected even when both baselines
            # individually stay stable; applies at the initial open too.
            for field in ('st_dev', 'st_ino', 'st_mode', 'st_size',
                          'st_mtime_ns', 'st_birthtime_ns'):
                with self.subTest(cross_source=field):
                    different = SimpleNamespace(**vars(opened))
                    setattr(different, field, getattr(different, field) + 1)
                    path = SimpleNamespace(stat=lambda: named)
                    with patch.object(inspector.os, 'fstat', return_value=different):
                        with self.assertRaisesRegex(inspector.InspectionError, 'Image changed'):
                            inspector._require_unchanged(stream, path, named, different)

    def test_posix_cross_source_ctime_mismatch_still_rejected(self):
        named = SimpleNamespace(st_dev=1, st_ino=2, st_mode=0o100666,
                                st_size=177, st_mtime_ns=400, st_ctime_ns=100)
        opened = SimpleNamespace(**{**vars(named), 'st_ctime_ns': 400})
        stream = SimpleNamespace(fileno=lambda: 7)
        path = SimpleNamespace(stat=lambda: named)
        with patch.object(inspector.sys, 'platform', 'linux'), \
             patch.object(inspector.os, 'fstat', return_value=opened):
            with self.assertRaisesRegex(inspector.InspectionError, 'Image changed'):
                inspector._require_unchanged(stream, path, named, opened)

    def test_inputs_unchanged(self):
        for fixture in (JPEG, ORIGINAL, COPY, METADATA):
            before = fixture.read_bytes()
            self.check_digest(fixture)
            self.assertEqual(fixture.read_bytes(), before)

    def test_missing_and_directory_errors(self):
        for path in (self.folder / 'private missing.png', self.folder):
            with self.subTest(path=path.name):
                self.check_error(self.cli('--sha256', path), path)

    def test_unreadable_permission_mock_safe(self):
        out, err = io.StringIO(), io.StringIO()
        with patch('exif_inspector.os.open', side_effect=PermissionError(str(JPEG))), \
             redirect_stdout(out), redirect_stderr(err):
            rc = inspector.main(['--sha256', str(JPEG)])
        self.assertEqual(rc, 1)
        self.assertEqual(out.getvalue(), '')
        self.assertEqual(err.getvalue(), 'Error: Image file cannot be accessed.\n')

    def test_read_failure_mock_safe_no_partial_report(self):
        class BrokenStream(StreamProbe):
            def read(self, size):
                raise OSError(str(JPEG) + ' private raw exception')
        original_fdopen = os.fdopen
        def probe(fd, mode):
            return BrokenStream(original_fdopen(fd, mode), [])
        out, err = io.StringIO(), io.StringIO()
        with patch('exif_inspector.os.fdopen', side_effect=probe), \
             redirect_stdout(out), redirect_stderr(err):
            rc = inspector.main(['--sha256', str(JPEG)])
        self.assertEqual(rc, 1)
        self.assertEqual(out.getvalue(), '')
        self.assertNotIn(str(JPEG), err.getvalue())
        self.assertNotIn('private raw exception', err.getvalue())
        self.assertTrue(err.getvalue().startswith('Error: Cannot inspect'))

    def test_invalid_file_truncated_and_unsupported_formats(self):
        invalid = self.folder / 'invalid.png'; invalid.write_bytes(b'not an image')
        truncated = self.folder / 'truncated.jpg'; truncated.write_bytes(JPEG.read_bytes()[:200])
        gif = self.folder / 'disguised.png'
        with Image.new('RGB', (4, 4), 'gray') as image:
            image.save(gif, format='GIF')
        for fixture in (invalid, truncated, gif):
            with self.subTest(fixture=fixture.name):
                self.check_error(self.cli('--sha256', fixture), fixture)

    def test_file_and_pixel_limits_retained(self):
        with patch('exif_inspector.MAX_FILE_BYTES', 1):
            with self.assertRaisesRegex(inspector.InspectionError, 'inspection limit'):
                inspector.inspect_photo(JPEG, include_sha256=True)
        with patch('exif_inspector.MAX_PIXELS', 1):
            with self.assertRaisesRegex(inspector.InspectionError, 'megapixel limit'):
                inspector.inspect_photo(JPEG, include_sha256=True)

    def test_growing_file_detected_and_read_cap_enforced(self):
        img = self.folder / 'growing.png'; img.write_bytes(ORIGINAL.read_bytes())
        sizes = []
        original_fdopen = os.fdopen
        def grow():
            with img.open('ab') as appended:
                appended.write(b'X' * 100)
        def probe(fd, mode):
            return StreamProbe(original_fdopen(fd, mode), sizes, grow)
        limit = img.stat().st_size + 1
        with patch('exif_inspector.HASH_CHUNK_BYTES', 16), \
             patch('exif_inspector.MAX_FILE_BYTES', limit), \
             patch('exif_inspector.os.fdopen', side_effect=probe):
            with self.assertRaisesRegex(inspector.InspectionError, 'limit|changed'):
                inspector.inspect_photo(img, include_sha256=True)
        self.assertTrue(all(0 < size <= 16 for size in sizes))

    def test_mutation_during_pillow_validation_detected(self):
        img = self.folder / 'changed during decode.png'; img.write_bytes(ORIGINAL.read_bytes())
        original_inspect = inspector._inspect_stream
        def change_after_capture(snapshot):
            report = original_inspect(snapshot)
            with img.open('ab') as appended:
                appended.write(b'X')
            return report
        with patch('exif_inspector._inspect_stream', side_effect=change_after_capture):
            with self.assertRaisesRegex(inspector.InspectionError, 'Image changed'):
                inspector.inspect_photo(img, include_sha256=True)

    def test_same_size_timestamp_change_detected(self):
        img = self.folder / 'timestamp-change.png'; img.write_bytes(ORIGINAL.read_bytes())
        original_inspect = inspector._inspect_stream
        def change_timestamp(snapshot):
            report = original_inspect(snapshot)
            before = img.stat()
            os.utime(img, ns=(before.st_atime_ns, before.st_mtime_ns + 2_000_000_000))
            return report
        with patch('exif_inspector._inspect_stream', side_effect=change_timestamp):
            with self.assertRaisesRegex(inspector.InspectionError, 'Image changed'):
                inspector.inspect_photo(img, include_sha256=True)

    def test_path_removed_during_validation_detected(self):
        # POSIX allows unlinking an open file; Windows may prohibit it. Mock the
        # path stat failure to exercise portable safe handling without relying on either.
        original_inspect = inspector._inspect_stream
        real_stat = Path.stat
        def inspect_and_mark(snapshot):
            rep = original_inspect(snapshot)
            inspect_and_mark.finished = True
            return rep
        inspect_and_mark.finished = False
        def disappearing(path, *args, **kw):
            if path == JPEG and inspect_and_mark.finished:
                raise FileNotFoundError(str(path))
            return real_stat(path, *args, **kw)
        with patch('exif_inspector._inspect_stream', side_effect=inspect_and_mark), \
             patch('pathlib.Path.stat', new=disappearing):
            with self.assertRaisesRegex(inspector.InspectionError, 'Image changed'):
                inspector.inspect_photo(JPEG, include_sha256=True)

    def test_private_camera_fields_and_path_still_withheld(self):
        path = self.folder / 'fictional-private-name.png'
        exif = Image.Exif()
        exif[ExifTags.Base.Make] = 'private@example.invalid'
        exif[ExifTags.Base.Model] = '12.3456, 65.4321'
        with Image.new('RGB', (10, 10), 'gray') as image:
            image.save(path, exif=exif)
        _, report = self.check_digest(path)
        self.assertIn('Camera manufacturer: Withheld (unexpected text)', report)
        self.assertIn('Camera model: Withheld (unexpected text)', report)
        self.assertNotIn('private@example.invalid', report)
        self.assertNotIn('12.3456, 65.4321', report)

    def test_sha256_cli_runs_without_socket_audit_events(self):
        script = (
            "import sys, runpy\n"
            "def audit(event, args):\n"
            "    if event.startswith('socket.'):\n"
            "        raise RuntimeError('Network access blocked by test')\n"
            "sys.addaudithook(audit)\n"
            "sys.argv = sys.argv[1:]\n"
            "runpy.run_path(sys.argv[0], run_name='__main__')\n"
        )
        result = subprocess.run([sys.executable, '-c', script, str(CLI), '--sha256', str(ORIGINAL)],
                                capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stderr, '')
        self.assertIn('SHA-256: ' + self.digest(ORIGINAL), result.stdout)

    def test_help_and_argument_error(self):
        help_result = self.cli('--help')
        self.assertEqual(help_result.returncode, 0)
        self.assertIn('--sha256', help_result.stdout)
        invalid = self.cli('--sha256', '--fictional-private-argument')
        self.assertEqual(invalid.returncode, 2)
        self.assertEqual(invalid.stdout, '')
        self.assertNotIn('fictional-private-argument', invalid.stderr)
        self.assertNotIn('Traceback', invalid.stderr)


if __name__ == '__main__':
    unittest.main()
