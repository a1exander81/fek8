"""The trim bar under the preview: a strip of the video's own frames with a handle at each end.

Two layers, so the strip can arrive late without disturbing a drag: strip_html() is the pictures,
bar_html() the handles. ui/theme/fek8.js moves the handles and reports where they were let go.

Positions are cuts between frames, as ProcessEntry has them: start 0, end 240 is all of a 240-frame clip;
start 24 leaves out the first 24 frames, so frame 25 is the first one swapped."""
import base64
import hashlib

import cv2

TILE_HEIGHT = 112      # twice the height on the page, for sharp screens
STRIP_WIDTH = 1800     # about twice the widest the bar gets


def file_key(filename: str) -> str:
    """Names the file a bar belongs to, so a bar on an old page can't trim another file."""
    return hashlib.sha1(filename.encode('utf-8', 'surrogatepass')).hexdigest()[:16]


def clock(seconds: float) -> str:
    tenths = round(max(0.0, seconds) * 10)
    return f'{tenths // 600}:{tenths // 10 % 60:02d}.{tenths % 10}'


def bar_html(filename: str, start: int, end: int, total: int, fps: float, frame: int) -> str:
    if total < 2:
        return ''
    fps = fps if fps and fps > 0 else 25.0

    def handle(side, label, value, low, high):
        return (f'<span class="fs-tb-handle {side}" data-side="{side}" role="slider" tabindex="0" aria-label="{label}" '
                f'aria-valuemin="{low}" aria-valuemax="{high}" aria-valuenow="{value}" aria-valuetext="{clock(value / fps)}">'
                f'<span class="fs-tb-time" aria-hidden="true">{clock(value / fps)}</span></span>')

    return (f'<div class="fs-tb" data-key="{file_key(filename)}" data-total="{total}" data-fps="{fps:.5f}" '
            f'data-start="{start}" data-end="{end}" '
            f'style="--s: {start / total:.6f}; --e: {end / total:.6f}; --f: {(frame - 0.5) / total:.6f}">'
            '<span class="fs-tb-off before"></span><span class="fs-tb-off after"></span><span class="fs-tb-keep"></span>'
            '<span class="fs-tb-now"></span>'
            + handle('start', 'Start of the part to swap', start, 0, end - 1)
            + handle('end', 'End of the part to swap', end, start + 1, total)
            + '</div>')


def strip_html(filename: str) -> str:
    """Frames spread evenly over the clip, as small pictures inside the page. '' if it can't be read."""
    capture = cv2.VideoCapture(filename)
    try:
        total = int(capture.get(cv2.CAP_PROP_FRAME_COUNT))
        if total < 2:
            return ''
        # OpenCV gives the shape after turning a phone clip upright, as it does the frames
        width, height = capture.get(cv2.CAP_PROP_FRAME_WIDTH), capture.get(cv2.CAP_PROP_FRAME_HEIGHT)
        tile_width = max(1, round(TILE_HEIGHT * width / height)) if height > 0 else TILE_HEIGHT
        count = min(24, max(6, round(STRIP_WIDTH / tile_width)))
        tiles = []
        for index in range(count):
            capture.set(cv2.CAP_PROP_POS_FRAMES, int((index + 0.5) * total / count))
            has_frame, frame = capture.read()
            if has_frame:
                small = cv2.resize(frame, (tile_width, TILE_HEIGHT), interpolation=cv2.INTER_AREA)
                encoded = cv2.imencode('.jpg', small, [cv2.IMWRITE_JPEG_QUALITY, 72])[1].tobytes()
                tiles.append(base64.b64encode(encoded).decode('ascii'))
            elif tiles:
                tiles.append(tiles[-1])   # a frame that can't be read repeats the one before
        if not tiles:
            return ''
    finally:
        capture.release()
    return '<div class="fs-tb-strip">' + ''.join(f'<img src="data:image/jpeg;base64,{t}" alt="">' for t in tiles) + '</div>'
