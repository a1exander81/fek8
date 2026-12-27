import cv2
import fek8.globals
import ui.globals
import pyvirtualcam
import threading
import platform
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor

# Pictures worked on at the same time. On an M4 (Fast, long hair): 1 gives a picture every 379 ms, 2 every 237 ms and
# only 80 ms older when shown; 3 is hardly faster (225 ms) and 290 ms older.
PICTURES_AT_ONCE = 2

# One camera session at a time. Each session has its own stop flag, so a Stop followed quickly by a
# Start can never revive the old loop (a single shared on/off flag could, leaving two loops running).
_lock = threading.Lock()
cam_thread = None
cam_stop = None
cam_error = None        # why the last session ended early, in words for the page; None if it didn't
cam_note = None         # something the page should tell the user while the camera goes on; None if nothing
cam_to_obs = False      # the session also feeds the OBS virtual camera, so it may run with no page open


def is_running():
    """True while a camera session is capturing and hasn't been asked to stop."""
    return cam_thread is not None and cam_thread.is_alive() and not cam_stop.is_set()


def hair_failed(error):
    """Hair matching is an extra: when it breaks, the camera (and the call it feeds) goes on without it."""
    print(f'Hair matching stopped: {error}')
    return "Hair matching stopped working, so it's off for now. Stop and start the camera to try again."


def virtualcamera(swap_model, streamobs, use_xseg, use_mouthrestore, match_hair, hair_style, cam_num, width, height, stop):
    from fek8.ProcessOptions import ProcessOptions
    from fek8.core import live_swap, get_processing_plugins
    from fek8.hair import HairMatcher, prepare_model, recolour
    from fek8.hair_strands import LongHair, PLAIN_LOOK

    global cam_error, cam_note

    # part of the session, before the camera opens: Stop works during the download, and a stopped session never
    # goes on to open the camera. Without the hair model the camera runs all the same
    matcher = long_hair = None
    if match_hair or hair_style:
        try:
            prepare_model(cancelled=stop.is_set)
            if not stop.is_set():
                matcher = HairMatcher()
                if hair_style:
                    long_hair = LongHair(*hair_style)
        except ImportError as e:
            matcher = None
            print(f'Long hair is off: {e}')
            cam_note = "Long hair needs a new add-on. Quit fek8, run 'bash fek8.sh setup' in Terminal, then start it again."
        except Exception as e:
            matcher = None
            print(f'Hair matching is off: {e}')
            if not stop.is_set():
                cam_note = ("Couldn't get the hair model ready, so your hair stays as it is. Check your internet connection, "
                            "then stop and start the camera to try again.")
    if stop.is_set():
        if long_hair:
            long_hair.close()
        return

    print('Starting capture')
    cap = cv2.VideoCapture(cam_num, cv2.CAP_DSHOW if platform.system() != 'Darwin' else cv2.CAP_AVFOUNDATION)
    cam = None
    workers = hair_worker = None
    try:
        if not cap.isOpened():
            cam_error = (f"Couldn't open camera {cam_num}. Try 0 for the built-in camera, and check that the app you "
                         "started fek8 from (such as Terminal) is allowed under System Settings › Privacy & Security › Camera.")
            print(f'Cannot open camera {cam_num}')
            return

        pref_fps_in = 30
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
        cap.set(cv2.CAP_PROP_FPS, pref_fps_in)

        if streamobs:
            print('Detecting virtual cam devices')
            try:
                cam = pyvirtualcam.Camera(width=width, height=height, fps=pref_fps_in, fmt=pyvirtualcam.PixelFormat.BGR, print_fps=False)
            except Exception as e:
                cam_error = ("Couldn't find the OBS Virtual Camera. Install OBS Studio, click Start Virtual Camera "
                             "in it once, then try again.")
                print(f'No virtual camera: {e}')
                return
            print(f'Using virtual camera: {cam.device}')
            print(f'Using {cam.native_fmt}')
        else:
            print('Not streaming to virtual camera!')

        options = ProcessOptions(swap_model, get_processing_plugins("mask_xseg" if use_xseg else None), fek8.globals.distance_threshold, fek8.globals.blend_ratio,
                                  "all", 0, None, None, 1, fek8.globals.subsample_size, False, use_mouthrestore)
        look = look_of = None
        if matcher:
            hair_worker = ThreadPoolExecutor(PICTURES_AT_ONCE, thread_name_prefix='hair')
        workers = ThreadPoolExecutor(PICTURES_AT_ONCE, thread_name_prefix='livecam')

        def swap(frame, faces, matcher, look, taken):
            """Everything that can be done to one picture while others are being worked on. matcher and look are passed
            in because show() may turn them off meanwhile."""
            needs_hair = matcher and (look or long_hair)
            camera = frame.copy() if needs_hair else None
            # find the hair while the face is being swapped: together they take little longer than the face alone
            hair = hair_worker.submit(matcher.find, camera) if needs_hair else None
            options.found_faces.pop(threading.get_ident(), None)
            frame = live_swap(frame, options, faces)
            if not hair:
                return frame, None
            try:
                found, classes = hair.result()
                if found and look:
                    frame = recolour(frame, camera, found, look)
                # on the nearest person, in the photo's hair colour, or their own when that isn't asked for
                nearest = max(options.found_faces.get(threading.get_ident(), ()), key=lambda f: f.bbox[3] - f.bbox[1], default=None)
                return frame, (camera, nearest, look or found or PLAIN_LOOK, classes, taken)
            except Exception as e:
                return frame, e

        def show(done):
            """Finish the picture and send it out. Always from this thread, in the order the camera took them:
            the long hair moves on from one picture to the next."""
            global cam_note
            nonlocal matcher, look
            frame, hair = done
            if hair and matcher:
                try:
                    if isinstance(hair, Exception):
                        raise hair
                    if long_hair:
                        frame = long_hair.draw(frame, *hair)
                except Exception as e:
                    matcher = look = None
                    cam_note = hair_failed(e)
            if cam:
                cam.send(frame)
                cam.sleep_until_next_frame()
            ui.globals.ui_camera_frame = frame

        pending = deque()
        at_once = 1             # the first picture loads the models, so it goes alone
        chosen = None
        while not stop.is_set():
            ret, frame = cap.read()
            taken = time.monotonic()
            if not ret:
                cam_error = f"Camera {cam_num} stopped sending pictures. Check it's connected and not in use by another app."
                while pending:
                    show(pending.popleft().result())
                break

            # this frame's own copy of the face list: faces can be added or removed while the camera runs
            faces = list(fek8.globals.INPUT_FACESETS)
            # use the face picked under Your face, as photo and video swaps do; fall back to the first
            # when the pick is gone (removed or cleared)
            picked = ui.globals.ui_SELECTED_INPUT_FACE_INDEX
            picked = picked if 0 <= picked < len(faces) else 0
            if chosen is None or picked != chosen[0] or len(faces) != len(chosen[1]) or any(a is not b for a, b in zip(faces, chosen[1])):
                # the pictures being worked on share the settings, so finish them before those change
                while pending:
                    show(pending.popleft().result())
                chosen = picked, faces
                options.selected_index = picked
            if not faces:
                show((frame, None))
                continue
            try:
                face = faces[picked].faces[0] if matcher else None
                if match_hair and matcher and face is not look_of:
                    look, look_of = matcher.photo_look(face), face
                    cam_note = None if look else ("There isn't enough hair showing in this face's photo to copy, so your "
                                                  "hair keeps its own colour. Try a photo that shows the whole head.")
            except Exception as e:
                matcher = look = None
                cam_note = hair_failed(e)
            pending.append(workers.submit(swap, frame, faces, matcher, look, taken))
            if len(pending) >= at_once:
                show(pending.popleft().result())
                at_once = PICTURES_AT_ONCE
    except Exception as e:
        cam_error = f"The camera stopped because of an error: {e}"
        raise
    finally:
        stop.set()
        # the cameras first: a picture still being worked on must not keep them from the next session
        if cam:
            cam.close()
        cap.release()
        if workers:
            workers.shutdown(cancel_futures=True)
        if hair_worker:
            hair_worker.shutdown()
        if long_hair:
            long_hair.close()
        print('Camera stopped')


def start_virtual_cam(swap_model, streamobs, use_xseg, use_mouthrestore, match_hair, hair_style, cam_number, resolution):
    """Start a camera session, or join the one already running (another page may have started it).
    hair_style: None for your own hair, or what LongHair takes: length, style, volume (0-1), hairstyle."""
    global cam_thread, cam_stop, cam_error, cam_note, cam_to_obs

    with _lock:
        if is_running():
            return
        if cam_thread is not None:
            cam_thread.join(10)     # a session that is stopping finishes its last frame first
            if cam_thread.is_alive():
                cam_error = "The camera is still shutting down. Wait a few seconds, then start it again."
                return
        width, height = map(int, resolution.split('x'))
        cam_error = None
        cam_note = None
        cam_to_obs = bool(streamobs)
        ui.globals.ui_camera_frame = None
        cam_stop = threading.Event()
        cam_thread = threading.Thread(target=virtualcamera, daemon=True,
                                      args=[swap_model, streamobs, use_xseg, use_mouthrestore, match_hair, hair_style, int(cam_number), width, height, cam_stop])
        cam_thread.start()


def stop_virtual_cam():
    with _lock:
        thread, stop = cam_thread, cam_stop
    if stop is not None:
        stop.set()
    if thread is not None:
        thread.join(10)
