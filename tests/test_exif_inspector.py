"""All test images are synthetic; no personal photographs are accessed."""

import hashlib
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import ExifTags, Image
from PIL.TiffImagePlugin import IFDRational

from exif_inspector import (
    INVALID, MISSING, InspectionError, camera_text, inspect_photo, number_text
)

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "exif_inspector.py"
SAMPLE = ROOT / "examples" / "synthetic-exif-sample.jpg"
Tag = ExifTags.Base


class InspectorTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name)

    def make_image(self, name="test.jpg", exif=None, image_format="JPEG"):
        path = self.folder / name
        options = {"exif": exif} if exif is not None else {}
        with Image.new("RGB", (32, 24), "gray") as image:
            image.save(path, format=image_format, **options)
        return path

    def cli(self, *args):
        return subprocess.run(
            [sys.executable, str(CLI), *map(str, args)],
            capture_output=True, text=True, check=False
        )

    def test_linkedin_sample_and_no_file_changes(self):
        before = hashlib.sha256(SAMPLE.read_bytes()).hexdigest()
        report = inspect_photo(SAMPLE)
        self.assertEqual(report["Camera manufacturer"], "Demo Manufacturer")
        self.assertEqual(report["Camera model"], "Demo Camera")
        self.assertEqual(report["Recorded capture date"], "2026-12-20")
        self.assertEqual(report["Recorded capture time"], "10:30:00")
        self.assertEqual(report["ISO"], "100")
        self.assertEqual(report["Exposure"], "1/125 sec")
        self.assertEqual(report["Aperture"], "f/4")
        self.assertEqual(report["EXIF GPS metadata"], "Not present")
        result = self.cli(SAMPLE)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stderr, "")
        self.assertNotIn(str(SAMPLE), result.stdout)
        self.assertEqual(before, hashlib.sha256(SAMPLE.read_bytes()).hexdigest())

    def test_jpeg_without_exif(self):
        report = inspect_photo(self.make_image())
        self.assertEqual(report["Camera manufacturer"], MISSING)
        self.assertEqual(report["Recorded capture time"], MISSING)
        self.assertEqual(report["ISO"], MISSING)
        self.assertEqual(report["EXIF GPS metadata"], "Not present")

    def test_png_without_exif(self):
        report = inspect_photo(self.make_image("test.png", image_format="PNG"))
        self.assertEqual(report["Format"], "PNG")
        self.assertEqual(report["Camera model"], MISSING)

    def test_png_with_exif(self):
        exif = Image.Exif()
        exif[Tag.Model] = "Synthetic PNG"
        report = inspect_photo(self.make_image("test.png", exif, "PNG"))
        self.assertEqual(report["Camera model"], "Synthetic PNG")

    def test_root_capture_fields(self):
        exif = Image.Exif()
        exif[Tag.DateTimeOriginal] = "2026:12:20 10:30:00"
        exif[Tag.ExposureTime] = IFDRational(1, 250)
        exif[Tag.FNumber] = IFDRational(28, 10)
        exif[Tag.ISOSpeedRatings] = 200
        report = inspect_photo(self.make_image(exif=exif))
        self.assertEqual(report["Exposure"], "1/250 sec")
        self.assertEqual(report["Aperture"], "f/2.8")
        self.assertEqual(report["ISO"], "200")
        self.assertEqual(report["Recorded capture date"], "2026-12-20")

    def test_nested_gps_presence_does_not_reveal_values(self):
        exif = Image.Exif()
        # Invented fixture values solely for verifying redaction.
        exif[Tag.GPSInfo] = {
            1: "N",
            2: (IFDRational(12), IFDRational(34), IFDRational(56)),
            3: "E",
            4: (IFDRational(65), IFDRational(43), IFDRational(21)),
        }
        path = self.make_image(exif=exif)
        report = inspect_photo(path)
        self.assertEqual(report["EXIF GPS metadata"], "Present (coordinates not displayed)")
        result = self.cli(path)
        self.assertEqual(result.returncode, 0)
        self.assertIn("Present (coordinates not displayed)", result.stdout)
        self.assertNotIn("12", result.stdout)
        self.assertNotIn("65", result.stdout)
        self.assertNotIn(str(path), result.stdout)

    def test_invalid_date_not_replaced_by_modification_date(self):
        exif = Image.Exif()
        exif[Tag.DateTimeOriginal] = "2026:02:30 10:30:00"
        exif[Tag.DateTime] = "2026:12:20 10:30:00"
        report = inspect_photo(self.make_image(exif=exif))
        self.assertEqual(report["Recorded capture date"], INVALID)
        self.assertEqual(report["Recorded capture time"], INVALID)

    def test_no_original_date_does_not_use_other_timestamp(self):
        exif = Image.Exif()
        exif[Tag.DateTime] = "2026:12:20 10:30:00"
        report = inspect_photo(self.make_image(exif=exif))
        self.assertEqual(report["Recorded capture date"], MISSING)

    def test_path_like_camera_value_withheld(self):
        exif = Image.Exif()
        exif[Tag.Model] = "/fictional/private/model"
        report = inspect_photo(self.make_image(exif=exif))
        self.assertEqual(report["Camera model"], "Withheld (unexpected text)")

    def test_coordinate_like_camera_model_withheld(self):
        # Reproduce the independently reported case exactly.
        suspect = "12.3456, 65.4321"
        exif = Image.Exif()
        exif[Tag.Model] = suspect
        path = self.make_image(exif=exif)
        result = self.cli(path)
        self.assertEqual(result.returncode, 0)
        self.assertIn("Camera model: Withheld (unexpected text)", result.stdout)
        self.assertIn("EXIF GPS metadata: Not present", result.stdout)
        self.assertNotIn(suspect, result.stdout + result.stderr)

    def test_coordinate_like_manufacturer_withheld(self):
        for suspect in ("-12.3456; +65.4321", "12.3456 N, 65.4321 E",
                        "12.3456 65.4321"):
            with self.subTest(kind="coordinate pair"):
                exif = Image.Exif()
                exif[Tag.Make] = suspect
                path = self.make_image(exif=exif)
                result = self.cli(path)
                self.assertEqual(result.returncode, 0)
                self.assertIn("Camera manufacturer: Withheld (unexpected text)",
                              result.stdout)
                self.assertNotIn(suspect, result.stdout + result.stderr)

    def test_email_like_metadata_withheld(self):
        suspect = "sample@example.invalid"
        exif = Image.Exif()
        exif[Tag.Make] = suspect
        exif[Tag.Model] = suspect
        path = self.make_image(exif=exif)
        result = self.cli(path)
        self.assertEqual(result.returncode, 0)
        self.assertIn("Camera manufacturer: Withheld (unexpected text)", result.stdout)
        self.assertIn("Camera model: Withheld (unexpected text)", result.stdout)
        self.assertNotIn(suspect, result.stdout + result.stderr)

    def test_control_and_multiline_metadata_withheld(self):
        for suspect in ("Demo\nCamera", "Demo\tCamera", "Demo\x1bCamera",
                        "\nDemo Camera", "Demo Camera\n"):
            with self.subTest(kind="control or multiline"):
                exif = Image.Exif()
                exif[Tag.Model] = suspect
                path = self.make_image(exif=exif)
                result = self.cli(path)
                self.assertEqual(result.returncode, 0)
                self.assertIn("Camera model: Withheld (unexpected text)", result.stdout)
                self.assertNotIn(suspect, result.stdout + result.stderr)

    def test_camera_text_filter_unicode_and_paths(self):
        for suspect in ("１２．３４５６，６５．４３２１",
                        "sample＠example.invalid", "Demo\u2028Camera",
                        "Demo\u2029Camera", "Demo\u202eCamera",
                        "C:\\fictional\\camera", "/fictional/model"):
            with self.subTest(kind="unexpected text"):
                self.assertEqual(camera_text(suspect), "Withheld (unexpected text)")

    def test_legitimate_camera_models_preserved(self):
        for manufacturer, model in (
            ("Canon", "Canon EOS R5 Mark II"),
            ("SONY", "ILCE-7M4"),
            ("NIKON CORPORATION", "NIKON D850"),
            ("Panasonic", "LUMIX DC-GH6"),
            ("Leica", "M10-R"),
        ):
            with self.subTest(model=model):
                exif = Image.Exif()
                exif[Tag.Make] = manufacturer
                exif[Tag.Model] = model
                report = inspect_photo(self.make_image(exif=exif))
                self.assertEqual(report["Camera manufacturer"], manufacturer)
                self.assertEqual(report["Camera model"], model)

    def test_pillow_format_allowlist(self):
        path = self.make_image()
        with patch("exif_inspector.Image.open", wraps=Image.open) as opening:
            inspect_photo(path)
            self.assertEqual(opening.call_args.kwargs["formats"], ("JPEG", "PNG"))
        # A misleading filename does not make an unsupported image a JPEG.
        disguised = self.make_image("disguised.jpg", image_format="GIF")
        result = self.cli(disguised)
        self.assertEqual(result.returncode, 1)
        self.assertIn("Unsupported format", result.stderr)
        self.assertNotIn(str(disguised), result.stderr)

    def test_invalid_numeric_values(self):
        for value in (0, -1, float("inf"), True, "100", (100, 200), IFDRational(0, 0)):
            with self.subTest(value=repr(value)):
                self.assertEqual(number_text(value, "iso"), INVALID)
        self.assertEqual(number_text(IFDRational(3, 2), "iso"), INVALID)

    def test_format_detected_from_bytes_not_extension(self):
        report = inspect_photo(self.make_image("image.bin"))
        self.assertEqual(report["Format"], "JPEG")

    def test_unsupported_gif(self):
        path = self.make_image("test.gif", image_format="GIF")
        result = self.cli(path)
        self.assertEqual(result.returncode, 1)
        self.assertIn("Unsupported format", result.stderr)
        self.assertNotIn(str(path), result.stderr)

    def test_invalid_and_truncated_image(self):
        invalid = self.folder / "invalid.jpg"
        invalid.write_bytes(b"Not an image")
        truncated = self.folder / "truncated.jpg"
        truncated.write_bytes(SAMPLE.read_bytes()[:200])
        for path in (invalid, truncated):
            with self.subTest(name=path.name):
                result = self.cli(path)
                self.assertEqual(result.returncode, 1)
                self.assertIn("Cannot inspect", result.stderr)
                self.assertEqual(result.stdout, "")
                self.assertNotIn(str(path), result.stderr)
                self.assertNotIn("Traceback", result.stderr)

    def test_missing_file_and_directory(self):
        for path in (self.folder / "missing.jpg", self.folder):
            with self.subTest(name=path.name):
                result = self.cli(path)
                self.assertEqual(result.returncode, 1)
                self.assertNotIn(str(path), result.stderr)

    def test_limits(self):
        path = self.make_image()
        with patch("exif_inspector.MAX_FILE_BYTES", 1):
            with self.assertRaisesRegex(InspectionError, "inspection limit"):
                inspect_photo(path)
        with patch("exif_inspector.MAX_PIXELS", 1):
            with self.assertRaisesRegex(InspectionError, "megapixel limit"):
                inspect_photo(path)

    def test_cli_runs_without_network(self):
        # Block socket-related audit events in a fresh interpreter. This is
        # a regression check, not a complete network security sandbox.
        audit_script = (
            "import sys, runpy\n"
            "def audit(event, args):\n"
            "    if event.startswith('socket.'):\n"
            "        raise RuntimeError('Network access blocked by test')\n"
            "sys.addaudithook(audit)\n"
            "sys.argv = sys.argv[1:]\n"
            "runpy.run_path(sys.argv[0], run_name='__main__')\n"
        )
        result = subprocess.run(
            [sys.executable, "-c", audit_script, str(CLI), str(SAMPLE)],
            capture_output=True, text=True, check=False
        )
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stderr, "")
        self.assertIn("Demo Camera", result.stdout)

    def test_arg_errors_do_not_echo_paths(self):
        result = self.cli("one.jpg", "/fictional/private/path")
        self.assertEqual(result.returncode, 2)
        self.assertNotIn("/fictional/private/path", result.stderr)
        self.assertEqual(self.cli("--help").returncode, 0)


if __name__ == "__main__":
    unittest.main()
