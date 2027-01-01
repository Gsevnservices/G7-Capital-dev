"""LOAD: open a phone photo, turn it the right way up, and fix its colours once."""
import io

import numpy as np
from PIL import Image, ImageCms, ImageOps

MAX_SIDE = 2400                      # longest side we work with, in pixels
PHOTO_TYPES = {".jpg", ".jpeg", ".png", ".webp"}


def load_photo(path, max_side=MAX_SIDE):
    """Return the photo as an upright sRGB array (height, width, 3), 0-255."""
    with Image.open(path) as im:
        icc = im.info.get("icc_profile")
        im = ImageOps.exif_transpose(im)         # phones store "which way is up" as a note

        # Photos with see-through areas are laid on white.
        if im.mode in ("RGBA", "LA", "PA") or "transparency" in im.info:
            rgba = im.convert("RGBA")
            white = Image.new("RGBA", rgba.size, "white")
            im = Image.alpha_composite(white, rgba).convert("RGB")

        # iPhones save in a wider colour range. Convert to sRGB here, and nowhere else.
        if icc and im.mode in ("RGB", "L", "CMYK"):
            try:
                im = ImageCms.profileToProfile(
                    im, ImageCms.ImageCmsProfile(io.BytesIO(icc)),
                    ImageCms.createProfile("sRGB"), outputMode="RGB")
            except ImageCms.PyCMSError:
                print(f"  note: could not read the colour profile of {path.name}; using it as is")
        im = im.convert("RGB")

        im.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)  # only ever shrinks
        return np.array(im)
