import time
import gradio as gr
import fek8.globals
import ui.globals


camera_frame = None

# the preview needs no more than the camera's own frame rate
PREVIEW_INTERVAL = 1 / 30

# The Live Cam has its own quality, separate from Photos & Video: Pro and Ultra take seconds a frame,
# which freezes a live picture. Fair costs about twice Fast per frame (M4 benchmark in swap_tab.py).
LIVE_QUALITY = {
    'Fast': dict(model='InSwapper 128', upscale=128),
    'Fair': dict(model='InSwapper 128', upscale=256),
}
LIVE_BLEND = 0.65
LIVE_NOTE = ('<div class="fs-preset-note"><p><strong>Fast</strong> keeps the picture smoothest. '
             '<strong>Fair</strong> is sharper but updates about half as often.</p>'
             '<p class="fs-preset-time">Pro and Ultra on Photos &amp; Video are too slow for a live picture, '
             'so they don\'t apply here.</p></div>')

def livecam_tab():
    # Same layout as Photos & Video: the camera picture is the stage, the controls sit in one panel beside it.
    with gr.Tab("Live Cam", elem_id="fs-tab-cam"):
        with gr.Row(elem_classes=["fs-workspace"], equal_height=False):
            with gr.Column(scale=3, elem_classes=["fs-stage"], min_width=480):
                fake_cam_image = gr.Image(label='Live preview', show_label=False, interactive=False, format="jpeg", height=620, elem_id="fs-cam-preview")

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

                with gr.Column(elem_classes=["fs-action"]):
                    bt_start = gr.Button("Start camera", variant='primary', elem_classes=["fs-start"])
                    with gr.Row(elem_classes=["fs-tools"]):
                        bt_stop = gr.Button("Stop", variant='secondary', interactive=False, size='sm', elem_classes=["fs-quiet"], min_width=80)
                gr.HTML(ui.globals.CONSENT_NOTICE, elem_classes=["fs-consent-block"])

    start_event = bt_start.click(fn=start_cam,  inputs=[cam_quality, cb_obs, cb_xseg, cb_mouthrestore, camera_num, dd_reso],outputs=[bt_start, bt_stop,fake_cam_image], show_progress='hidden')
    bt_stop.click(fn=stop_swap, cancels=[start_event], outputs=[bt_start, bt_stop], queue=False)


def start_cam(quality, stream_to_obs, use_xseg, use_mouthrestore, cam, reso):
    from fek8.virtualcam import start_virtual_cam
    from fek8.utilities import convert_to_gradio

    live = LIVE_QUALITY.get(quality, LIVE_QUALITY['Fast'])
    # no enhancer live: every one of them costs over a second a frame
    fek8.globals.selected_enhancer = 'None'
    fek8.globals.blend_ratio = LIVE_BLEND
    fek8.globals.subsample_size = live['upscale']
    start_virtual_cam(live['model'], stream_to_obs, use_xseg, use_mouthrestore, cam, reso)
    yield gr.Button(interactive=False), gr.Button(interactive=True), gr.skip()
    last = None
    last_yield = time.monotonic()
    while True:
        frame = ui.globals.ui_camera_frame
        # only send a picture when the camera has produced a new one
        if frame is not None and frame is not last:
            last = frame
            last_yield = time.monotonic()
            yield gr.skip(), gr.skip(), convert_to_gradio(frame)
        elif time.monotonic() - last_yield > 0.25:
            # no new picture: still yield now and then, so Stop can end this loop even if the camera went quiet
            last_yield = time.monotonic()
            yield gr.skip(), gr.skip(), gr.skip()
        time.sleep(PREVIEW_INTERVAL)


def stop_swap():
    from fek8.virtualcam import stop_virtual_cam
    stop_virtual_cam()
    return gr.Button(interactive=True), gr.Button(interactive=False)
