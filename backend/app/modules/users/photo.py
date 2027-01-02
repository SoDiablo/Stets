"""Member photo (#189): checks an uploaded picture and makes the small JPEG that is stored."""

from io import BytesIO

from PIL import Image, ImageOps

from app.core.errors import ValidationFailedError

MAX_BYTES = 2 * 1024 * 1024
MAX_SIDE = 320
MAX_PIXELS = 50_000_000  # a small file can unpack to a huge picture
CONTENT_TYPE = "image/jpeg"

TOO_LARGE = "Fotoğraf en fazla 2 MB olabilir."
NO_CONSENT = "Fotoğraf yüklemek için üyenin onayı gereklidir."
NOT_A_PHOTO = "Yalnızca JPEG, PNG veya WebP fotoğraf yüklenebilir."


def refused(message: str, field: str = "photo") -> ValidationFailedError:
    return ValidationFailedError({field: message}, message)


def to_jpeg(content: bytes) -> bytes:
    """The type is read from the content, never from a name or header. Pixels are copied to a new
    picture, so nothing else of the file (EXIF, GPS, comments) survives."""
    if len(content) > MAX_BYTES:
        raise refused(TOO_LARGE)
    try:
        with Image.open(BytesIO(content), formats=("JPEG", "PNG", "WEBP")) as source:
            if source.width * source.height > MAX_PIXELS:
                raise refused(NOT_A_PHOTO)
            upright = ImageOps.exif_transpose(source).convert("RGBA")
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as error:
        raise refused(NOT_A_PHOTO) from error
    upright.thumbnail((MAX_SIDE, MAX_SIDE))
    clean = Image.new("RGB", upright.size, "white")
    clean.paste(upright, mask=upright)
    out = BytesIO()
    clean.save(out, "JPEG", quality=85)
    return out.getvalue()
