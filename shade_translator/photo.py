"""Estimate a skin color from a photo, in memory only (no Streamlit).

If a face is found (Google MediaPipe Face Landmarker, run locally), we sample both cheeks.
If not (e.g. a close-up of skin), we fall back to the middle of the photo.
"""
import io
import logging
import threading
from collections import defaultdict
from functools import lru_cache
from pathlib import Path
from typing import NamedTuple

import numpy as np
import pandas as pd
from PIL import Image, ImageDraw, ImageOps
from skimage.color import deltaE_ciede2000, lab2rgb, rgb2lab

from .matcher import CLOSE, GOOD
from .paths import MODELS_DIR

CENTER = 0.40          # fallback: use the middle 40% of the width and of the height
L_MIN, L_MAX = 10, 95  # drop pixels that are too dark (hair, shadow) or too bright (glare)
PHOTO_TIP = "Face the camera in daylight: no filter, bare cheeks, hair off your face."
UNREADABLE = "We couldn't read that file. Please upload a JPG or PNG photo."
NO_SKIN = "We couldn't find a usable skin color in that photo. " + PHOTO_TIP
NOT_SKIN = ("That photo doesn't look like skin, so we can't match it. " + PHOTO_TIP)
# A photo color further than this (color difference) from every real foundation shade is not skin.
# Real photos in feedback.csv land within 1.6 of a shade; blue, green, purple, gray, black, yellow,
# pink and red land 9.6 or more away. Color alone can't catch beige, wood or orange surfaces.
SKIN_MAX_DIFF = 8
PREVIEW_MAX = 640      # longest side of the on-screen preview, in pixels

MODEL_PATH = MODELS_DIR / "face_landmarker.task"
DETECT_MAX = 1024      # photos are shrunk to this longest side before face detection
# MediaPipe face-mesh landmarks: the middle of each cheek, and the two sides of the face.
CHEEK_LANDMARKS = (50, 280)
FACE_SIDES = (234, 454)
CHEEK_RADIUS = 0.11    # mesh cells centered within this share of face width of a cheek center are sampled
MESH_COLOR = (236, 206, 160)   # warm gold wireframe, like a face-scan overlay
CHEEK_COLOR = (255, 255, 255)
FACE_PAD = 0.35        # the preview zooms to the face plus this share of its size on each side

log = logging.getLogger(__name__)


class PhotoError(ValueError):
    """An upload we can't use. The message is safe to show to the user."""


def _open_rgb(image_bytes):
    """Decode image bytes in memory as upright RGB, or raise a friendly PhotoError."""
    try:
        with Image.open(io.BytesIO(image_bytes)) as img:
            img.load()  # full decode, so a corrupt file fails here
            return ImageOps.exif_transpose(img).convert("RGB")  # phone photos upright
    except Exception as err:  # Pillow raises many different errors for bad files
        raise PhotoError(UNREADABLE) from err


def center_box(width, height):
    """(left, top, right, bottom) of the middle 40% of each side (at least 1 pixel).
    Used both for sampling and for the box drawn on the preview, so they always agree."""
    left, top = int(width * (1 - CENTER) / 2), int(height * (1 - CENTER) / 2)
    return left, top, max(left + 1, width - left), max(top + 1, height - top)


# ---------- Face detection ----------

_landmarker = None
_landmarker_lock = threading.Lock()


def _get_landmarker():
    """Load the face model once. Returns None if it can't load (we then use the center box)."""
    global _landmarker
    with _landmarker_lock:
        if _landmarker is None:
            try:
                from mediapipe.tasks.python import BaseOptions, vision
                options = vision.FaceLandmarkerOptions(
                    base_options=BaseOptions(model_asset_path=str(MODEL_PATH)), num_faces=1,
                )
                _landmarker = vision.FaceLandmarker.create_from_options(options)
            except Exception:  # missing model file or package: degrade, don't crash
                log.warning("Face model unavailable; using the center box.", exc_info=True)
                _landmarker = False
        return _landmarker or None


class Face(NamedTuple):
    """A detected face in pixels of the image it was found in."""
    points: list   # [(x, y)] for every face-mesh landmark
    cheeks: list   # [[triangle, ...], [triangle, ...]]: mesh cells sampled on each cheek

    def moved(self, dx, dy, k):
        """Shift by (dx, dy), then scale by k (to follow a crop and a resize)."""
        def f(p):
            return (p[0] + dx) * k, (p[1] + dy) * k
        return Face([f(p) for p in self.points], [[tuple(f(p) for p in tri) for tri in side] for side in self.cheeks])

    def frame(self, width, height, pad=FACE_PAD):
        """(left, top, right, bottom): the face plus a margin, kept inside the image."""
        xs, ys = [x for x, _ in self.points], [y for _, y in self.points]
        mx, my = (max(xs) - min(xs)) * pad, (max(ys) - min(ys)) * pad
        return (max(0, int(min(xs) - mx)), max(0, int(min(ys) - my)),
                min(width, int(max(xs) + mx) + 1), min(height, int(max(ys) + my) + 1))


@lru_cache(maxsize=1)
def mesh():
    """(edges, triangles) of MediaPipe's face mesh, as landmark-index pairs and triples."""
    from mediapipe.tasks.python.vision import FaceLandmarksConnections
    edges = [(c.start, c.end) for c in FaceLandmarksConnections.FACE_LANDMARKS_TESSELATION]
    near = defaultdict(set)
    for a, b in edges:
        near[a].add(b)
        near[b].add(a)
    triangles = sorted({tuple(sorted((a, b, c))) for a in near for b in near[a] for c in near[b] if c in near[a]})
    return edges, triangles


def find_face(img):
    """The face in img (landmarks and cheek mesh cells, in pixels), or None if there's no face."""
    landmarker = _get_landmarker()
    if landmarker is None:
        return None
    import mediapipe as mp

    small = img.copy()
    small.thumbnail((DETECT_MAX, DETECT_MAX))  # faster; landmarks are relative (0-1) anyway
    frame = mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(np.asarray(small)))
    with _landmarker_lock:  # one detection at a time (several browser tabs share the model)
        faces = landmarker.detect(frame).face_landmarks
    if not faces:
        return None
    width, height = img.size
    points = [(p.x * width, p.y * height) for p in faces[0]]

    (lx, ly), (rx, ry) = points[FACE_SIDES[0]], points[FACE_SIDES[1]]
    reach = CHEEK_RADIUS * float(np.hypot(rx - lx, ry - ly))
    cheeks = []
    for center in CHEEK_LANDMARKS:
        cx, cy = points[center]
        cells = [tri for tri in mesh()[1]  # cells whose middle is near the cheek center
                 if np.hypot(*np.mean([points[i] for i in tri], axis=0) - (cx, cy)) <= reach]
        cheeks.append([tuple(points[i] for i in tri) for tri in cells])
    if not all(cheeks):  # face too small to have whole cells on the cheeks
        return None
    return Face(points, cheeks)


def _cheek_mask(size, face):
    mask = Image.new("L", size, 0)
    draw = ImageDraw.Draw(mask)
    for side in face.cheeks:
        for tri in side:
            draw.polygon(tri, fill=255)
    return np.asarray(mask) > 0


def _draw_face(img, face, line):
    """Face-scan look: thin gold mesh over the face, cheek cells lit up and outlined."""
    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    edges, _ = mesh()
    for a, b in edges:
        draw.line((face.points[a], face.points[b]), fill=(*MESH_COLOR, 150), width=1)
    for side in face.cheeks:
        for tri in side:
            draw.polygon(tri, fill=(*CHEEK_COLOR, 70))
        for tri in side:
            draw.polygon(tri, outline=(*CHEEK_COLOR, 235), width=max(1, line // 2))
    return Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")


# ---------- Skin color ----------

@lru_cache(maxsize=1)
def _real_shades():
    """L*a*b* of every foundation shade in the dataset: the range of real skin colors."""
    from .data import load_shades
    return load_shades()[["L", "a", "b"]].to_numpy(dtype=float)


def looks_like_skin(lab):
    """True if this color is within SKIN_MAX_DIFF of at least one real foundation shade."""
    shades = _real_shades()
    diffs = deltaE_ciede2000(shades, np.broadcast_to(np.asarray(lab, dtype=float), shades.shape))
    return float(diffs.min()) <= SKIN_MAX_DIFF


def read_skin(image_bytes):
    """(median L*a*b* of the usable skin pixels, Face or None).
    The Face is from find_face() when a face was found; None means the center box was used.
    Raises PhotoError if the file can't be read, has no usable pixels, or its color isn't skin."""
    img = _open_rgb(image_bytes)
    face = find_face(img)
    if face:
        pixels = np.asarray(img)[_cheek_mask(img.size, face)]
    else:
        pixels = np.asarray(img.crop(center_box(*img.size)))

    lab = rgb2lab(np.asarray(pixels, dtype=float).reshape(1, -1, 3) / 255).reshape(-1, 3)
    usable = lab[(lab[:, 0] >= L_MIN) & (lab[:, 0] <= L_MAX)]
    if len(usable) == 0:
        raise PhotoError(NO_SKIN)
    lab = np.median(usable, axis=0)
    if not looks_like_skin(lab):
        raise PhotoError(NOT_SKIN)
    return lab, face


def skin_lab(image_bytes):
    """Median L*a*b* of the usable skin pixels (cheeks if a face is found, else the center)."""
    return read_skin(image_bytes)[0]


def preview_with_box(image_bytes, face=None):
    """A small copy of the photo with the sampled area outlined (in memory only).
    Pass the Face from read_skin() to draw the face mesh and cheek cells; without it, the center box."""
    img = _open_rgb(image_bytes)
    if face:  # zoom in on the face, like a face scan
        left, top, right, bottom = face.frame(*img.size)
        img = img.crop((left, top, right, bottom))
        crop_width = img.width
        k = PREVIEW_MAX / max(img.size)  # small faces are enlarged so the mesh stays crisp
        img = img.resize((max(1, round(img.width * k)), max(1, round(img.height * k))), Image.LANCZOS)
        line = max(2, round(min(img.size) / 120))
        return _draw_face(img, face.moved(-left, -top, img.width / crop_width), line)
    img.thumbnail((PREVIEW_MAX, PREVIEW_MAX))
    line = max(2, round(min(img.size) / 120))
    # White line just inside the box with a black line just outside: visible on any skin tone.
    left, top, right, bottom = center_box(*img.size)
    draw = ImageDraw.Draw(img)
    draw.rectangle((left - line, top - line, right + line - 1, bottom + line - 1), outline="black", width=line)
    draw.rectangle((left, top, right - 1, bottom - 1), outline="white", width=line)
    return img


def lab_to_hex(lab):
    """L*a*b* -> '#RRGGBB' (for the swatch and the feedback log)."""
    rgb = np.clip(lab2rgb(np.asarray(lab, dtype=float).reshape(1, 1, 3)), 0, 1).reshape(3)
    return "#" + "".join(f"{int(round(c * 255)):02X}" for c in rgb)


def shade_from_lab(lab):
    """A skin color as a shade row that matcher.match() accepts."""
    L, a, b = lab
    hex_code = lab_to_hex((L, a, b))
    return pd.Series({"label": hex_code, "hex": hex_code, "L": L, "a": a, "b": b}, name="photo")


def photo_shade(image_bytes):
    """The photo's skin color as a shade row that matcher.match() accepts."""
    return shade_from_lab(skin_lab(image_bytes))


def cap_for_photo(confidence):
    """R-PHOTO-01: a photo result is never rated 'Close match'."""
    return GOOD if confidence == CLOSE else confidence
