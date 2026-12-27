"""Live Cam: give the hair in the webcam picture the colour and texture of the hair in the photo.

The hair keeps its own shape and movement. Only its brightness, its colour and the contrast of its strands
change, so straight hair stays straight and short hair stays short.

The hair is found by Google's MediaPipe "selfie multiclass" model (Apache 2.0). The ONNX copy fek8 downloads was
converted by someone else; its weights were compared with Google's original file and are the same.
"""
import os

import cv2
import numpy as np
import onnxruntime

import fek8.globals
from fek8 import model_check
from fek8.utilities import conditional_download, resolve_relative_path

MODEL_NAME = 'selfie_multiclass_256x256.onnx'
# pinned to one commit; fek8/model_check.py holds the checksum
MODEL_URL = 'https://huggingface.co/senty-au/selfie_multiclass_256x256-ONNX/resolve/6db8421a7150ac20558f2c24675078eb3a1a04d0/onnx/model.onnx'

HAIR, FACE = 1, 3               # the model's classes used here
MODEL_SIZE = 256
WORK_SIZE = 360                 # longest side of the small copy everything is measured on
MIN_HAIR_PIXELS = 100           # on that small copy; with less there is no hair to work with
MAX_GAIN = 2.5                  # more than this turns webcam grain in dark hair into visible noise

LEVELS = np.linspace(2, 98, 33)         # the percentiles that describe the spread of brightness
_RISING = np.arange(len(LEVELS)) * 1e-3  # np.interp needs rising values; flat hair can have equal ones


def model_path() -> str:
    return resolve_relative_path(f'../models/{MODEL_NAME}')


def prepare_model(cancelled=None) -> None:
    """Make sure the right model file is there. It is only downloaded when first used, so fek8 still starts if it
    can't be reached, and checked on every use: a damaged copy is downloaded again."""
    path = model_path()
    if os.path.exists(path):
        try:
            model_check.verify(path, MODEL_NAME)
            return
        except model_check.ModelCheckError:
            os.remove(path)
    conditional_download(os.path.dirname(path), [MODEL_URL], name=MODEL_NAME, cancelled=cancelled)


def photo_around_face(image, bbox):
    """A small copy of the photo with room for the hair, and where the face is in it."""
    x1, y1, x2, y2 = (float(v) for v in bbox)
    w, h = x2 - x1, y2 - y1
    left, top = max(0, int(x1 - w)), max(0, int(y1 - h))
    right, bottom = min(image.shape[1], int(x2 + w)), min(image.shape[0], int(y2 + 1.5 * h))
    crop = image[top:bottom, left:right]
    if crop.size == 0:
        return None
    scale = min(1.0, 512 / max(crop.shape[:2]))
    size = (max(1, round(crop.shape[1] * scale)), max(1, round(crop.shape[0] * scale)))
    # resize gives a copy, so the full photo isn't kept in memory
    small = cv2.resize(crop, size, interpolation=cv2.INTER_AREA) if scale < 1 else crop.copy()
    return small, tuple((v - o) * scale for v, o in ((x1, left), (y1, top), (x2, left), (y2, top)))


class HairMatcher:
    """Holds the hair model for one camera session."""

    def __init__(self):
        onnxruntime.set_default_logger_severity(3)
        self.session = onnxruntime.InferenceSession(model_path(), None, providers=fek8.globals.execution_providers)
        self.input_name = self.session.get_inputs()[0].name

    def classes(self, image):
        """How likely each spot is background, hair, body skin, face, clothes or something else, on a 256x256 grid."""
        small = cv2.resize(image, (MODEL_SIZE, MODEL_SIZE), interpolation=cv2.INTER_AREA)
        rgb = cv2.cvtColor(small, cv2.COLOR_BGR2RGB).astype(np.float32) / 255
        scores = self.session.run(None, {self.input_name: rgb[None]})[0][0]
        scores = np.exp(scores - scores.max(-1, keepdims=True))
        return scores / scores.sum(-1, keepdims=True)

    def segment(self, image):
        scores = self.classes(image)
        return scores[..., HAIR], scores[..., FACE]

    def photo_look(self, face):
        """The look of the hair in a source face's photo; None if too little hair can be seen in it."""
        if face.hair_photo is None:
            return None
        image, box = face.hair_photo
        hair, skin = self.segment(image)
        return measure(image, _hair_of(hair, box, image.shape), skin)

    def find(self, frame):
        """The hair in a webcam picture, ready for recolour() (None if there is none), and the picture's classes."""
        scores = self.classes(frame)
        return measure(frame, scores[..., HAIR], scores[..., FACE]), scores


def _hair_of(hair, box, shape):
    """Leave out the hair of other people in the photo: keep only the patches that touch this face."""
    sx, sy = MODEL_SIZE / shape[1], MODEL_SIZE / shape[0]
    x1, y1, x2, y2 = box
    pad_x, pad_y = (x2 - x1) * 0.15, (y2 - y1) * 0.3
    left, right = max(0, int((x1 - pad_x) * sx)), int((x2 + pad_x) * sx) + 1
    top, bottom = max(0, int((y1 - pad_y) * sy)), int(y2 * sy) + 1
    _, patches = cv2.connectedComponents((hair > 0.5).astype(np.uint8))
    touching = np.unique(patches[top:bottom, left:right])
    return hair * np.isin(patches, touching[touching > 0])


def measure(image, hair, skin):
    h, w = image.shape[:2]
    scale = min(1.0, WORK_SIZE / max(h, w))
    size = (max(1, round(w * scale)), max(1, round(h * scale)))
    small = cv2.resize(image, size, interpolation=cv2.INTER_AREA)
    lab = cv2.cvtColor(small.astype(np.float32) / 255, cv2.COLOR_BGR2LAB)
    hair, skin = cv2.resize(hair, size), cv2.resize(skin, size)
    sure = hair > 0.8
    if sure.sum() < MIN_HAIR_PIXELS:
        return None

    # guided filter: lets the coarse hair outline follow the edges in the picture itself
    def mean(a):
        return cv2.blur(a, (9, 9))
    grey = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY).astype(np.float32) / 255
    mean_grey, mean_hair = mean(grey), mean(hair)
    slope = (mean(grey * hair) - mean_grey * mean_hair) / (mean(grey * grey) - mean_grey ** 2 + 4e-4)
    edge = (mean(slope), mean(mean_hair - slope * mean_grey))

    # split brightness into soft light and shade, and strands; relative to the face, so distance doesn't matter
    light = lab[..., 0]
    is_face = skin > 0.5
    face_size = max(8.0, float(np.sqrt(is_face.sum()))) if is_face.any() else size[0] / 4
    # smoothed within the hair only: a bright wall mixed in at the outline would leave a dark rim there
    def smooth(a):
        return cv2.GaussianBlur(a, (0, 0), face_size * 0.03)
    inside = np.clip(hair * 2 - 0.6, 0, 1).astype(np.float32)
    soft = (smooth(light * inside) + 0.02 * smooth(light)) / (smooth(inside) + 0.02)

    levels = np.percentile(light[sure], LEVELS)
    level_of = np.clip(np.searchsorted(levels, light[sure]), 0, len(LEVELS) - 1)
    colours = lab[sure][:, 1:]
    average = colours.mean(0)
    colour = np.array([colours[near].mean(0) if near.any() else average
                       for near in (abs(level_of - i) <= 3 for i in range(len(LEVELS)))])

    return dict(levels=levels, colour=colour, strands=float((light - soft)[sure].std()),
                edge=edge, soft=soft, forehead=_forehead(lab, sure, skin))


def _forehead(lab, sure, skin):
    """What tells this person's skin from their hair, so skin showing through a fringe isn't coloured."""
    face = skin > 0.8
    if face.sum() <= 50:
        return None
    hair_colour = np.median(lab[sure], 0)
    to_skin = np.median(lab[face], 0) - hair_colour
    distance = float(to_skin @ to_skin)
    if distance < 400:      # too alike to tell apart
        return None
    near_face = np.clip(cv2.dilate(skin, np.ones((11, 11))) * 1.5, 0, 1)
    return hair_colour, to_skin / distance, near_face


def recolour(frame, camera, found, look):
    """The frame with the hair in found (from HairMatcher.find) looking like look (from photo_look).

    camera is the same picture before the face was swapped: the swap softens hair near the face."""
    h, w = frame.shape[:2]

    def full(a):
        return cv2.resize(a, (w, h), interpolation=cv2.INTER_LINEAR)

    # where every brightness goes: the hair's own spread mapped onto the photo's
    own, wanted = found['levels'] + _RISING, look['levels'] + _RISING
    slope = np.clip(np.diff(wanted) / np.maximum(np.diff(own), 0.05), 0.3, MAX_GAIN)
    tone = np.concatenate([[0], np.cumsum(slope * np.diff(own))])
    tone += np.median(look['levels']) - np.median(tone)
    strands = float(np.clip(look['strands'] / max(found['strands'], 0.3), 0.5, 1.4))      # more would bring out the camera's grain

    lab = cv2.cvtColor(camera, cv2.COLOR_BGR2LAB)
    light = cv2.extractChannel(lab, 0).astype(np.float32) * (100 / 255)
    soft = found['soft']
    new_soft = np.interp(soft, own, tone).astype(np.float32)
    new_light = full(new_soft - strands * soft) + strands * light

    # the photo's hair colour at each brightness, as a lookup table
    scale = np.arange(256) * 100 / 255
    table = np.stack([scale] + [np.interp(scale, wanted, look['colour'][:, c]) for c in (0, 1)], -1)
    table = cv2.cvtColor(table.astype(np.float32)[None], cv2.COLOR_LAB2BGR)
    table = np.clip(table * 255, 0, 255).astype(np.uint8).reshape(256, 1, 3)
    index = np.clip(new_light * 2.55, 0, 255).astype(np.uint8)
    coloured = cv2.LUT(cv2.merge([index, index, index]), table)

    slope, offset = found['edge']
    grey = cv2.cvtColor(camera, cv2.COLOR_BGR2GRAY).astype(np.float32) / 255
    mask = np.clip((full(slope) * grey + full(offset) - 0.1) * 1.25, 0, 1)
    if found['forehead'] is not None:
        hair_colour, to_skin, near_face = found['forehead']
        # 0 = this person's hair colour, 1 = their skin colour (8-bit Lab to real Lab in the same step)
        weights = to_skin * np.array([100 / 255, 1, 1])
        shift = float((np.array([0, -128, -128]) - hair_colour) @ to_skin)
        skin = cv2.transform(lab.astype(np.float32), np.array([[*weights, shift]], np.float32))
        mask *= 1 - np.clip((skin - 0.35) * 2.5, 0, 1) * full(near_face)
    mask = mask.astype(np.float32)
    return cv2.blendLinear(coloured, frame, mask, 1 - mask)
