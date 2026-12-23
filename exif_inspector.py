#!/usr/bin/env python3
"""Inspect selected EXIF fields locally without changing the image."""

import argparse
from datetime import datetime
from fractions import Fraction
from pathlib import Path
import re
from numbers import Rational
import stat
import struct
import sys
import unicodedata
import warnings

from PIL import ExifTags, Image, UnidentifiedImageError

SUPPORTED_FORMATS = ("JPEG", "PNG")
MAX_FILE_BYTES = 50 * 1024 * 1024
MAX_PIXELS = 40_000_000
MISSING = "Not recorded"
INVALID = "Unavailable (invalid metadata)"
Tag = ExifTags.Base

# Detect common decimal coordinate pairs, including signs and hemisphere letters.
# This is a heuristic, not a complete location or personal-data detector.
COORDINATE_PAIR = re.compile(
    r"(?<![\d.])[+-]?\d{1,3}\.\d+\s*°?\s*(?:[NS]\s*)?"
    r"(?:[,;]\s*|\s+)[+-]?\d{1,3}\.\d+\s*°?\s*(?:[EW])?(?![\d.])",
    re.IGNORECASE,
)


class InspectionError(Exception):
    """A safe, user-facing error that does not include a file path."""


def camera_text(value):
    """Withhold obvious sensitive-looking text while retaining camera names."""
    if value is None:
        return MISSING
    if not isinstance(value, str):
        return INVALID

    # Check the original string before trimming so multiline/control text
    # cannot pass simply because the unwanted character is at the edge.
    if any(unicodedata.category(c).startswith("C")
           or unicodedata.category(c) in {"Zl", "Zp"} for c in value):
        return "Withheld (unexpected text)"

    value = value.strip()
    if not value:
        return MISSING

    # Normalize only for checking, not display. This also catches common
    # full-width variants of digits and punctuation.
    checked = unicodedata.normalize("NFKC", value)
    if (len(value) > 100 or len(checked) > 100
            or any(c in checked for c in "/\\:@")
            or COORDINATE_PAIR.search(checked)):
        return "Withheld (unexpected text)"
    return value


def capture_time(value):
    """Interpret DateTimeOriginal only, without guessing the timezone."""
    if value is None:
        return MISSING, MISSING
    if not isinstance(value, str) or not re.fullmatch(
        r"[0-9]{4}:[0-9]{2}:[0-9]{2} [0-9]{2}:[0-9]{2}:[0-9]{2}", value
    ):
        return INVALID, INVALID
    try:
        recorded = datetime.strptime(value, "%Y:%m:%d %H:%M:%S")
    except ValueError:
        return INVALID, INVALID
    return recorded.date().isoformat(), recorded.strftime("%H:%M:%S")


def positive_number(value):
    """Handle integers and EXIF rational numbers without rounding fractions."""
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (Rational, float)):
        raise ValueError("Invalid numeric tag")
    if hasattr(value, "numerator") and hasattr(value, "denominator"):
        number = Fraction(value.numerator, value.denominator)
    else:
        number = Fraction(value).limit_denominator(1_000_000)
    if number <= 0 or number > 1_000_000_000:
        raise ValueError("Invalid numeric tag")
    return number


def number_text(value, kind):
    try:
        number = positive_number(value)
        if number is None:
            return MISSING
        if kind == "exposure":
            return f"{number} sec"
        if kind == "aperture":
            return f"f/{float(number):g}"
        if number.denominator != 1:
            return INVALID
        return str(number.numerator)
    except (ValueError, TypeError, ZeroDivisionError, OverflowError):
        return INVALID


def inspect_photo(path):
    """Return selected EXIF fields for a local JPEG or PNG."""
    try:
        # Do not accept special files like pipes or devices.
        path = Path(path)
        details = path.stat()
        if not stat.S_ISREG(details.st_mode):
            raise InspectionError("Choose a regular local image file.")
        if details.st_size > MAX_FILE_BYTES:
            raise InspectionError("File exceeds the 50 MiB inspection limit.")

        # Pillow can issue warnings for malformed metadata or oversized images.
        # Treat them as inspection failures rather than printing raw details.
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            with path.open("rb") as stream, Image.open(
                stream, formats=SUPPORTED_FORMATS
            ) as image:
                if image.format not in SUPPORTED_FORMATS:
                    raise InspectionError("Unsupported format. Choose JPEG or PNG.")
                if image.width * image.height > MAX_PIXELS:
                    raise InspectionError("Image exceeds the 40 megapixel limit.")

                # Loading detects common truncated/corrupt images. It does not
                # save, re-encode, strip metadata or write to the source.
                image.load()
                exif = image.getexif()
                nested = exif.get_ifd(ExifTags.IFD.Exif) if Tag.ExifOffset in exif else {}

                def field(tag):
                    # Most capture tags live in the nested EXIF IFD. Some
                    # educational files and exporters put them in the root.
                    return nested.get(tag, exif.get(tag))

                date, time = capture_time(field(Tag.DateTimeOriginal))
                iso = field(Tag.ISOSpeedRatings)
                if iso is None:
                    iso = field(Tag.ISOSpeed)

                return {
                    "Format": image.format,
                    "Camera manufacturer": camera_text(exif.get(Tag.Make)),
                    "Camera model": camera_text(exif.get(Tag.Model)),
                    "Recorded capture date": date,
                    "Recorded capture time": time,
                    "ISO": number_text(iso, "iso"),
                    "Exposure": number_text(field(Tag.ExposureTime), "exposure"),
                    "Aperture": number_text(field(Tag.FNumber), "aperture"),
                    # Check for the GPS IFD tag only. Never read or display
                    # latitude, longitude, altitude or other GPS contents.
                    "EXIF GPS metadata": (
                        "Present (coordinates not displayed)"
                        if Tag.GPSInfo in exif else "Not present"
                    ),
                }
    except InspectionError:
        raise
    except FileNotFoundError:
        raise InspectionError("Image file not found.") from None
    except PermissionError:
        raise InspectionError("Image file cannot be accessed.") from None
    except UnidentifiedImageError:
        raise InspectionError(
            "Cannot inspect this image. Unsupported format or invalid file; choose JPEG or PNG."
        ) from None
    except (OSError, ValueError, TypeError,
            KeyError, SyntaxError, OverflowError, ZeroDivisionError,
            struct.error, Warning, Image.DecompressionBombError):
        raise InspectionError(
            "Cannot inspect this image; it may be invalid, damaged or unsupported."
        ) from None


class SafeParser(argparse.ArgumentParser):
    """Keep bad command-line arguments out of the error output."""

    def error(self, message):
        self.exit(2, "Error: provide one local image path. Use --help for usage.\n")


def main(argv=None):
    parser = SafeParser(
        prog="exif_inspector.py",
        description=(
            "Read selected EXIF fields locally without retrieving GPS directory contents. "
            "Camera text is screened for obvious sensitive values, but review output before sharing."
        ),
    )
    parser.add_argument("image", metavar="IMAGE", help="local JPEG or PNG file")
    args = parser.parse_args(argv)
    try:
        result = inspect_photo(args.image)
    except InspectionError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    print("EXIF Inspector | Read-only report")
    for label, value in result.items():
        print(f"{label}: {value}")
    print("Recorded timestamps may be inaccurate; timezone is not inferred.")
    print("GPS status is limited to the EXIF GPS tag, not all location metadata.")
    print("Review camera text before sharing; filtering cannot guarantee anonymity.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
