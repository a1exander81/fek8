import base64
import os
import time
import threading
import cv2
import gradio as gr
from gradio.components.image import Base64ImageData
import fek8.globals
import ui.globals
from fek8.hair_strands import HAIRSTYLES, LENGTHS, STYLES


camera_frame = None

# the preview needs no more than the camera's own frame rate
PREVIEW_INTERVAL = 1 / 30

# pages currently showing the camera; when the last one goes away (tab closed, reloaded) the camera
# turns off, unless it is feeding the OBS virtual camera for a call
_viewers = 0
_viewers_lock = threading.Lock()

# The Live Cam has its own quality, separate from Photos & Video: Pro and Ultra take seconds a frame,
# which freezes a live picture. Fair costs about twice Fast per frame (M4 benchmark in swap_tab.py).
LIVE_QUALITY = {
    'Fast': dict(model='InSwapper 128', upscale=128),
    'Fair': dict(model='InSwapper 128', upscale=256),
}
LIVE_BLEND = 0.65
OWN_HAIR = 'My own'
LIVE_NOTE = ('<div class="fs-preset-note"><p><strong>Fast</strong> keeps the picture smoothest. '
             '<strong>Fair</strong> is sharper but updates about half as often.</p>'
             '<p class="fs-preset-time">Pro and Ultra on Photos &amp; Video are too slow for a live picture, '
             'so they don\'t apply here.</p></div>')

class PreviewImage(gr.Image):
    """The live picture, sent to the page as JPEG data held in memory.

    A plain gr.Image saves every picture it shows as a file in the Gradio cache (fek8/temp): for the
    Live Cam that left about 20 webcam pictures a second on disk, kept for a day.
    (Gradio writes a livecam_tab.pyi type stub beside this file for any gr.Image subclass; it is
    in .gitignore. Patching one instance instead doesn't work: Gradio keeps per-page copies.)"""

    def get_block_name(self):
        # drawn by Gradio's own image component on the page
        return "image"

    def postprocess(self, value):
        if isinstance(value, str) and value.startswith("data:image/"):
            return Base64ImageData(url=value)
        return super().postprocess(value)


def preview_data(frame):
    """An OpenCV (BGR) frame as an in-memory JPEG data URL, or None if it can't be encoded."""
    if frame is None:
        return None
    ok, jpeg = cv2.imencode('.jpg', frame, [cv2.IMWRITE_JPEG_QUALITY, 85])
    if not ok:
        return None
    return 'data:image/jpeg;base64,' + base64.b64encode(jpeg).decode('ascii')


def livecam_tab():
    # Same layout as Photos & Video: the camera picture is the stage, the controls sit in one panel beside it.
    with gr.Tab("Live Cam", elem_id="fs-tab-cam"):
        with gr.Row(elem_classes=["fs-workspace"], equal_height=False):
            with gr.Column(scale=3, elem_classes=["fs-stage"], min_width=480):
                fake_cam_image = PreviewImage(label='Live preview', show_label=False, interactive=False, format="jpeg", height=620, elem_id="fs-cam-preview")

            with gr.Column(scale=2, elem_classes=["fs-panel"], min_width=380):
                with gr.Group(elem_classes=["fs-section"]):
                    gr.Markdown("## Live Cam", elem_classes=["fs-heading"])
                    gr.HTML('<p class="fs-note">Swaps the face from <strong>Your face</strong> (on Photos &amp; Video) into your webcam picture as it happens. '
                            'To use it in a video call, turn on the virtual camera below and pick <strong>OBS Virtual Camera</strong> in the call app. '
                            'Stop and start again after changing the face or a setting.</p>')

                with gr.Group(elem_classes=["fs-section"]):
                    gr.Markdown("## Camera", elem_classes=["fs-heading"])
                    cam_quality = gr.Radio(list(LIVE_QUALITY), value='Fast', label="Quality", elem_id="fs-cam-preset")
                    gr.HTML(LIVE_NOTE)
                    camera_num = gr.Slider(0, 8, value=0, label="Camera", info="0 is usually the built-in camera", step=1.0, interactive=True)
                    dd_reso = gr.Dropdown(choices=["640x480","1280x720", "1920x1080"], value="1280x720", label="Virtual camera size", interactive=True)
                    cb_obs = gr.Checkbox(label="Send to OBS Virtual Camera", interactive=True)
                    cb_xseg = gr.Checkbox(label="Keep hair and hands in front of the face", info="Uses the XSeg mask, a little slower", interactive=True, value=True)
                    cb_mouthrestore = gr.Checkbox(label="Keep the original mouth", interactive=True, value=False)

                with gr.Group(elem_classes=["fs-section"]):
                    gr.Markdown("## Hair", elem_classes=["fs-heading"])
                    cb_hair = gr.Checkbox(label="Match the photo's hair colour and texture", info="The first use of a hair setting downloads a 16 MB model", interactive=True, value=False)
                    hair_length = gr.Radio([OWN_HAIR, *LENGTHS], value=OWN_HAIR, label="Length", elem_id="fs-hair-length", info="Longer hair is drawn over your own, so it works best when yours is shorter", interactive=True)
                    with gr.Column(visible=False) as hair_more:
                        hairstyle = gr.Dropdown(choices=list(HAIRSTYLES), value=HAIRSTYLES[0], label="Hairstyle", info="Your own hair stays on top. A fringe is drawn over your forehead", interactive=True)
                        hair_style = gr.Radio(list(STYLES), value='Wavy', label="Curl", elem_id="fs-hair-style", interactive=True)
                        hair_volume = gr.Slider(0, 100, value=50, step=5, label="Volume", interactive=True)

                with gr.Column(elem_classes=["fs-action"]):
                    bt_start = gr.Button("Start camera", variant='primary', elem_classes=["fs-start"])
                    with gr.Row(elem_classes=["fs-tools"]):
                        bt_stop = gr.Button("Stop", variant='secondary', interactive=False, size='sm', elem_classes=["fs-quiet"], min_width=80)
                gr.HTML(ui.globals.CONSENT_NOTICE, elem_classes=["fs-consent-block"])

    hair_length.change(fn=lambda length: gr.Column(visible=length != OWN_HAIR), inputs=[hair_length], outputs=[hair_more], show_progress='hidden', queue=False)

    # concurrency_limit=None: each page's preview is its own loop, so a new Start never waits behind
    # an old one (with Gradio's default of one at a time, a leftover preview blocked every later click)
    start_event = bt_start.click(fn=start_cam,  inputs=[cam_quality, cb_obs, cb_xseg, cb_mouthrestore, cb_hair, hair_length, hair_style, hair_volume, hairstyle, camera_num, dd_reso],outputs=[bt_start, bt_stop,fake_cam_image], show_progress='hidden', concurrency_limit=None)
    bt_stop.click(fn=stop_swap, cancels=[start_event], outputs=[bt_start, bt_stop], queue=False)


def start_cam(quality, stream_to_obs, use_xseg, use_mouthrestore, match_hair, length, style, volume, hairstyle, cam, reso):
    from fek8 import hair, virtualcam
    global _viewers

    if not virtualcam.is_running():
        long_hair = None if length == OWN_HAIR else (length, style, volume / 100, hairstyle)
        if (match_hair or long_hair) and not os.path.exists(hair.model_path()):
            gr.Info("Downloading the hair model (16 MB). This happens only once. The camera starts when it's done.")
        live = LIVE_QUALITY.get(quality, LIVE_QUALITY['Fast'])
        # no enhancer live: every one of them costs over a second a frame
        fek8.globals.selected_enhancer = 'None'
        fek8.globals.blend_ratio = LIVE_BLEND
        fek8.globals.subsample_size = live['upscale']
        virtualcam.start_virtual_cam(live['model'], stream_to_obs, use_xseg, use_mouthrestore, match_hair, long_hair, cam, reso)
    with _viewers_lock:
        _viewers += 1
    try:
        yield gr.Button(interactive=False), gr.Button(interactive=True), gr.skip()
        last = None
        note = None
        last_yield = time.monotonic()
        # show pictures for as long as the camera runs; it can stop from Stop on any page or on its own
        while virtualcam.is_running():
            if virtualcam.cam_note != note:
                note = virtualcam.cam_note
                if note:
                    gr.Warning(note)
            frame = ui.globals.ui_camera_frame
            # only send a picture when the camera has produced a new one
            if frame is not None and frame is not last:
                last = frame
                last_yield = time.monotonic()
                picture = preview_data(frame)
                yield gr.skip(), gr.skip(), picture if picture else gr.skip()
            elif time.monotonic() - last_yield > 0.25:
                # no new picture: still yield now and then, so a closed page is noticed and Stop can end this loop
                last_yield = time.monotonic()
                yield gr.skip(), gr.skip(), gr.skip()
            time.sleep(PREVIEW_INTERVAL)
        if virtualcam.cam_error:
            gr.Warning(virtualcam.cam_error)
        yield gr.Button(interactive=True), gr.Button(interactive=False), gr.skip()
    finally:
        # runs when the camera stops and when the page goes away mid-preview
        with _viewers_lock:
            _viewers -= 1
            last_viewer = _viewers == 0
        if last_viewer and not virtualcam.cam_to_obs:
            virtualcam.stop_virtual_cam()


def stop_swap():
    from fek8.virtualcam import stop_virtual_cam
    stop_virtual_cam()
    return gr.Button(interactive=True), gr.Button(interactive=False)
