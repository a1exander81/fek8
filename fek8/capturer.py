from typing import Optional
import cv2
import numpy as np

from fek8.typing import Frame

current_video_path = None
current_frame_total = 0
current_capture = None

def get_image_frame(filename: str):
    try:
        return cv2.imdecode(np.fromfile(filename, dtype=np.uint8), cv2.IMREAD_COLOR)
    except:
        print(f"Exception reading {filename}")
    return None

    
def get_video_frame(video_path: str, frame_number: int = 0) -> Optional[Frame]:
    global current_video_path, current_capture, current_frame_total

    if video_path != current_video_path:
        release_video()
        current_capture = cv2.VideoCapture(video_path)
        current_video_path = video_path
        current_frame_total = current_capture.get(cv2.CAP_PROP_FRAME_COUNT)

    current_capture.set(cv2.CAP_PROP_POS_FRAMES, min(current_frame_total, frame_number - 1))
    has_frame, frame = current_capture.read()
    if has_frame:
        return frame
    return None

def release_video():
    global current_capture    

    if current_capture is not None:
        current_capture.release()
        current_capture = None
        

def find_first_visible_frame(video_path: str, max_seconds: float = 5.0, min_brightness: float = 24.0) -> int:
    """1-based number of the first frame with visible picture in the opening seconds.

    Many clips open on black (fade-ins, intros, exports from social apps), and previewing
    frame 1 then shows an empty black stage. Samples about 4 frames a second; returns 1 when
    nothing in the opening seconds is bright enough, so a genuinely dark video still previews."""
    capture = cv2.VideoCapture(video_path)
    try:
        if not capture.isOpened():
            return 1
        total = int(capture.get(cv2.CAP_PROP_FRAME_COUNT))
        fps = capture.get(cv2.CAP_PROP_FPS) or 25.0
        last = min(total, int(fps * max_seconds)) if total > 0 else int(fps * max_seconds)
        step = max(1, int(round(fps / 4)))
        for index in range(0, max(last, 1), step):
            capture.set(cv2.CAP_PROP_POS_FRAMES, index)
            has_frame, frame = capture.read()
            if not has_frame:
                break
            if frame.mean() >= min_brightness:
                return index + 1
        return 1
    finally:
        capture.release()


def get_video_frame_total(video_path: str) -> int:
    capture = cv2.VideoCapture(video_path)
    video_frame_total = int(capture.get(cv2.CAP_PROP_FRAME_COUNT))
    capture.release()
    return video_frame_total
