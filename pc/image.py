"""The game's picture: stored as tiles in memory (32 x 32 pixels, big-endian B G R A words), here as PNG or JPEG."""
import array, functools, io, operator
from PIL import Image, ImageChops, ImageStat

WIDTH, HEIGHT, BYTES = 1280, 720, 1280 * 736 * 4


@functools.cache
def _picker(width, height):
    """where each pixel is; computed once, about 1 s"""
    aligned, at = width + 31 & ~31, []
    for y in range(height):
        for x in range(width):
            o = ((x >> 5) + (y >> 5) * (aligned >> 5)) << 9
            m = ((x & 7) + ((y & 6) << 2)) << 2
            o += ((m & ~15) << 1) + (m & 15) + ((y & 8) << 5) + ((y & 1) << 4)
            at.append((((o & ~0x1FF) << 3) + ((o & 0x1C0) << 2) + (o & 0x3F) + ((y & 16) << 7)
                       + ((((y & 8) >> 2) + (x >> 3) & 3) << 6)) >> 2)
    return operator.itemgetter(*at)


def untile(data, width=WIDTH, height=HEIGHT):
    words = array.array("I")                    # four bytes, never interpreted: the machine's byte order does not matter
    words.frombytes(data)
    return Image.frombytes("RGB", (width, height), array.array("I", _picker(width, height)(words)).tobytes(), "raw", "BGRX")


def jpeg(image, quality=90):
    out = io.BytesIO()
    image.save(out, "JPEG", quality=quality)
    return out.getvalue()


def distance(image, reference, box):
    """mean difference (0 to 255) of an area that never changes on this screen, and the picture's brightness"""
    a, b = (i.convert("RGB").crop(box).resize((64, 32), Image.BOX) for i in (image, Image.open(reference)))
    light = ImageStat.Stat(image.convert("RGB").resize((64, 36))).mean
    return sum(ImageStat.Stat(ImageChops.difference(a, b)).mean) / 3, sum(light) / 3
