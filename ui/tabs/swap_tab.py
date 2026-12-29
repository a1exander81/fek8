import os
import sys
import shutil
import subprocess
import pathlib
import html
import hashlib
import time
import threading
import contextvars
import traceback
import urllib.parse
import cv2
import psutil
from PIL import Image
from gradio.utils import get_upload_folder
import gradio as gr
import fek8.utilities as util
import fek8.globals
import ui.globals
import ui.trim_bar as trim_bar
from fek8.face_util import extract_face_images, create_blank_image, get_all_faces, clamp_cut_values
from fek8.ProcessMgr import match_picked_faces
from fek8.capturer import get_video_frame, get_video_frame_total, get_image_frame, find_first_visible_frame
from fek8.ProcessEntry import ProcessEntry
from fek8.ProcessOptions import ProcessOptions
from fek8.FaceSet import FaceSet
from fek8.utilities import clean_dir

last_image = None


IS_INPUT = True
SELECTED_FACE_INDEX = 0

SELECTED_INPUT_FACE_INDEX = 0
SELECTED_TARGET_FACE_INDEX = 0

input_faces = None
target_faces = None
face_selection = None
previewimage = None

selected_preview_index = 0

is_processing = False            

list_files_process : list[ProcessEntry] = []
model_swap_choices = ["InSwapper 128", "ReSwapper 128", "ReSwapper 256"]

no_face_choices = ["Use untouched original frame","Retry rotated", "Skip Frame", "Skip Frame if no similar face", "Use last swapped"]
# Quality presets. Measured on an Apple M4 (16 GB), one face, 1080p frames:
# seconds a frame at the frames-at-a-time shown, and the face close-ups compared side by side. Timed on
# 30 to 300 frames with a cool Mac and the models loaded; after long heavy use it took up to 1.8x as long.
#   Fast  0.09 s  InSwapper 128, 128px, no enhancer (soft, loses fine detail)
#   Fair  0.21 s  InSwapper 128, 256px, no enhancer (clearly sharper, about 2x Fast)
#   Pro   0.35 s  adds GFPGAN, which sharpens eyes, teeth and skin
#   Ultra 1.8 s   512px, 2 swap passes, GPEN: most detail, closest to the face photo
# ReSwapper looked airbrushed next to InSwapper at every size, and a third swap pass added grain,
# so no preset uses them. More than 2 frames at a time gained nothing once an enhancer runs.
SWAP_PRESETS = {
    'Fast': dict(model='InSwapper 128', upscale='128px', steps=1, enhancer='None', blend=0.65, threads=4,
                 gain='The quickest. Good for a first look, or a long video when speed matters most.',
                 cost='The face comes out softer, with less fine detail.',
                 time='a photo takes under half a second; a minute of video about 3 min'),
    'Fair': dict(model='InSwapper 128', upscale='256px', steps=1, enhancer='None', blend=0.65, threads=4,
                 gain='A clearly sharper face for about twice the time of Fast. The everyday choice.',
                 cost='No face enhancer, so eyes and teeth stay a little soft.',
                 time='a photo takes about half a second; a minute of video about 7 min'),
    'Pro': dict(model='InSwapper 128', upscale='256px', steps=1, enhancer='GFPGAN', blend=0.65, threads=2,
                gain='Adds the GFPGAN enhancer: crisp eyes, teeth and skin.',
                cost='Nearly twice as slow as Fair, and it uses a little more memory.',
                time='a photo takes under a second; a minute of video about 11 min'),
    'Ultra': dict(model='InSwapper 128', upscale='512px', steps=2, enhancer='GPEN', blend=0.65, threads=2,
                  gain='The most detail and the closest likeness: 512px, two swap passes and the GPEN enhancer.',
                  cost='The slowest by far. Best for photos and short clips.',
                  time='a photo takes about 4 s; a minute of video about an hour'),
}


def start_preset():
    name = fek8.globals.CFG.swap_preset
    return name if name in SWAP_PRESETS else 'Fair'


def preset_threads(name):
    """Frames at a time for a preset, or None for Custom, which uses Settings. Macs under 16 GB stay at 2."""
    preset = SWAP_PRESETS.get(name)
    if not preset:
        return None
    if psutil.virtual_memory().total < 15 * 2**30:
        return min(preset['threads'], 2)
    return preset['threads']


def preset_note(name):
    preset = SWAP_PRESETS.get(name)
    if not preset:
        return ('<div class="fs-preset-note"><p>Custom: you changed the options yourself. '
                'Frames at a time comes from Settings.</p></div>')
    return ('<div class="fs-preset-note">'
            f'<p><strong>Good:</strong> {preset["gain"]}</p>'
            f'<p><strong>Trade-off:</strong> {preset["cost"]}</p>'
            f'<p class="fs-preset-time">On an M4 Mac, one face: {preset["time"]}. '
            'The first photo takes up to 10 s more while the models load, and long videos can take up to '
            'twice as long once the Mac gets hot.</p></div>')


def on_preset(name):
    fek8.globals.CFG.swap_preset = name
    fek8.globals.CFG.save()
    return on_preset_values(name)


def load_preset():
    name = start_preset()
    return (name, *on_preset_values(name))


def on_preset_values(name):
    preset = SWAP_PRESETS[name]
    return (preset['enhancer'], preset['model'], preset['upscale'], preset['steps'], preset['blend'], preset_note(name))


def on_custom_option():
    return gr.Radio(value=None), preset_note(None)


swap_choices = ["First found", "All input faces", "All input faces (random)", "All female", "All male", "All faces", "Selected face"]

current_video_fps = 50

manual_masking = False


def swap_tab():
    global no_face_choices, previewimage

    # Layout: the preview is the stage on the left; everything you set lives in one panel on the right,
    # in the order you use it (your face, the target, how to swap, Start). Rarely used options sit in
    # "More options" and "Masking". Same components and wiring as upstream, rearranged.
    with gr.Tab("Photos & Video", elem_id="fs-tab-swap"):
        with gr.Row(elem_id="fs-workspace", equal_height=False):
            with gr.Column(scale=3, elem_id="fs-stage", min_width=480):
                previewimage = gr.Image(label="Preview", show_label=False, height=620, interactive=False, visible=True, format=get_gradio_output_format(), elem_id="fs-preview")
                maskimage = gr.ImageEditor(label="Manual mask", sources=["clipboard"], transforms="", type="numpy",
                                             brush=gr.Brush(color_mode="fixed", colors=["rgba(255, 255, 255, 1"]), interactive=True, visible=False)
                with gr.Row(elem_id="fs-preview-tools", equal_height=True):
                    fake_preview = gr.Checkbox(label="Show swap in preview", value=False, elem_id="fs-fake-preview", min_width=160)
                    bt_refresh_preview = gr.Button("Refresh", variant='secondary', size='sm', elem_classes=["fs-quiet"], min_width=90)
                    bt_use_face_from_preview = gr.Button("Use face from this frame", variant='secondary', size='sm', elem_classes=["fs-quiet"], min_width=180)
                gr.Markdown("Click a face in the preview to swap only that person. Click it again to let go.", elem_id="fs-pick-hint")
                preview_frame_num = gr.Slider(1, 2, value=1, label="Frame", info='0:00:00', step=1.0, interactive=True, elem_id="fs-frame")
                with gr.Group(elem_id="fs-trimbar"):
                    trim_strip = gr.HTML(elem_id="fs-trim-strip")
                    # fek8.js sends "fs-trim" when a handle is let go or the strip is clicked
                    trim_range = gr.HTML(elem_id="fs-trim-range", js_on_load="element.addEventListener('fs-trim', (e) => trigger('release', e.detail));")
                with gr.Row(elem_id="fs-trim", equal_height=True):
                    text_frame_clip = gr.Markdown(gen_processing_text(0, 0), elem_id="fs-trim-text")
                    set_frame_start = gr.Button("Set as start", size='sm', elem_classes=["fs-quiet"], min_width=100)
                    set_frame_end = gr.Button("Set as end", size='sm', elem_classes=["fs-quiet"], min_width=100)
                with gr.Row(visible=False, elem_id="fs-face-pick") as dynamic_face_selection:
                    with gr.Column(scale=3):
                        face_selection = gr.Gallery(label="Faces found: pick one", allow_preview=False, preview=False, height=120, object_fit="cover", columns=32)
                    with gr.Column(scale=1, min_width=150):
                        bt_faceselect = gr.Button("Use selected face", variant='secondary', size='sm', elem_classes=["fs-quiet"])
                        bt_cancelfaceselect = gr.Button("Done", size='sm', elem_classes=["fs-quiet"])

            with gr.Column(scale=2, elem_id="fs-panel", min_width=380):
                with gr.Group(elem_classes=["fs-section"]):
                    gr.Markdown("## Your face", elem_classes=["fs-heading"])
                    bt_srcfiles = gr.Files(label="Face photos or face sets (.fsz)", show_label=False, file_count="multiple", file_types=["image", ".fsz", ".webp"], elem_classes=["fs-drop", "fs-drop-src"], height=110)
                    input_faces = gr.Gallery(label="Faces to use", show_label=False, allow_preview=False, preview=False, height=84, columns=6, object_fit="cover", interactive=False, elem_classes=["fs-faces"])
                    with gr.Row(elem_classes=["fs-tools"]):
                        bt_move_left_input = gr.Button("Move left", size='sm', elem_classes=["fs-quiet"], min_width=60)
                        bt_move_right_input = gr.Button("Move right", size='sm', elem_classes=["fs-quiet"], min_width=60)
                        bt_remove_selected_input_face = gr.Button("Remove", size='sm', elem_classes=["fs-quiet"], min_width=60)
                        bt_clear_input_faces = gr.Button("Clear all", size='sm', elem_classes=["fs-quiet", "fs-danger"], min_width=60)

                with gr.Group(elem_classes=["fs-section"]):
                    gr.Markdown("## Target", elem_classes=["fs-heading"])
                    bt_destfiles = gr.Files(label="Photos or videos to swap into", show_label=False, file_count="multiple", file_types=["image", "video", ".webp"], elem_classes=["fs-drop", "fs-drop-dst"], height=110)
                    target_faces = gr.Gallery(label="Faces to replace", show_label=False, allow_preview=False, preview=False, height=84, columns=6, object_fit="cover", interactive=False, elem_classes=["fs-faces"])
                    with gr.Row(elem_classes=["fs-tools"]):
                        bt_move_left_target = gr.Button("Move left", size='sm', elem_classes=["fs-quiet"], min_width=60)
                        bt_move_right_target = gr.Button("Move right", size='sm', elem_classes=["fs-quiet"], min_width=60)
                        bt_remove_selected_target_face = gr.Button("Remove", size='sm', elem_classes=["fs-quiet"], min_width=60)

                with gr.Group(elem_classes=["fs-section"]):
                    gr.Markdown("## Swap", elem_classes=["fs-heading"])
                    preset = SWAP_PRESETS[start_preset()]
                    swap_preset = gr.Radio(list(SWAP_PRESETS), value=start_preset(), label="Quality", elem_id="fs-preset")
                    preset_info = gr.HTML(preset_note(start_preset()))
                    selected_face_detection = gr.Dropdown(swap_choices, value="First found", label="Which faces to swap")

                with gr.Column(elem_id="fs-action"):
                    bt_start = gr.Button("Start swap", variant='primary', elem_id="fs-start")
                    with gr.Row(elem_classes=["fs-tools"]):
                        bt_stop = gr.Button("Stop", variant='secondary', interactive=False, size='sm', elem_classes=["fs-quiet"], min_width=80)
                        gr.Button("Open output folder", size='sm', elem_classes=["fs-quiet"], min_width=140).click(fn=lambda: util.open_folder(fek8.globals.output_path))
                    fs_progress = gr.HTML("", elem_id="fs-progress")
                    progress_timer = gr.Timer(2.0)
                    seen_run = gr.State("")
                gr.HTML(ui.globals.CONSENT_NOTICE, elem_classes=["fs-consent-block"])

                with gr.Accordion(label="More options", open=False, elem_classes=["fs-more"]):
                    ui.globals.ui_selected_enhancer = gr.Dropdown(["None", "Codeformer", "DMDNet", "GFPGAN", "GPEN", "Restoreformer++"], value=preset["enhancer"], label="Face enhancer", info="Sharpens the swapped face, slower")
                    ui.globals.ui_selected_swap_model = gr.Dropdown(model_swap_choices, value=preset["model"], label="Swap model")
                    num_swap_steps = gr.Slider(1, 5, value=preset["steps"], step=1.0, label="Swapping steps", info="More steps can increase likeness")
                    max_face_distance = gr.Slider(0.01, 1.0, value=0.65, label="Face similarity threshold", info="For 'Selected face': 0 = identical, 1 = any face")
                    ui.globals.ui_upscale = gr.Dropdown(["128px", "256px", "512px"], value=preset["upscale"], label="Subsample upscale", interactive=True)
                    ui.globals.ui_blend_ratio = gr.Slider(0.0, 1.0, value=preset["blend"], label="Original / enhanced blend", info="Only used with a face enhancer")
                    no_face_action = gr.Dropdown(choices=no_face_choices, value=no_face_choices[0], label="When no face is found", interactive=True)
                    video_swapping_method = gr.Dropdown(["Extract Frames to media","In-Memory processing"], value="In-Memory processing", label="Video processing", interactive=True)
                    output_method = gr.Dropdown(["File","Virtual Camera", "Both"], value="File", label="Output", interactive=True)
                    forced_fps = gr.Slider(minimum=0, maximum=120, value=0, label="Video FPS", info='0 keeps the detected fps', step=1.0, interactive=True, container=True)
                    with gr.Group():
                        autorotate = gr.Checkbox(label="Auto-rotate sideways faces", value=True)
                        fek8.globals.skip_audio = gr.Checkbox(label="Skip audio", value=False)
                        vr_mode = gr.Checkbox(label="VR mode", value=False)
                        fek8.globals.keep_frames = gr.Checkbox(label="Keep frames (only when extracting frames)", value=False)
                        fek8.globals.wait_after_extraction = gr.Checkbox(label="Wait for a key press before creating the video", value=False)
                    with gr.Row(equal_height=True):
                        local_folder = gr.Textbox(label="Add target files from a folder", placeholder="/path/to/folder", interactive=True, scale=3)
                        bt_add_local = gr.Button('Add', size='sm', elem_classes=["fs-quiet"], scale=1, min_width=70)

                with gr.Accordion(label="Masking", open=False, elem_classes=["fs-more"]):
                    chk_restoreoriginalmouth = gr.Checkbox(label="Restore original mouth", value=False, interactive=True)
                    chk_showmaskoffsets = gr.Checkbox(label="Show mask overlay in preview", value=False, interactive=True)
                    selected_mask_engine = gr.Dropdown(["None", "Clip2Seg", "DFL XSeg"], value="None", label="Masking engine")
                    clip_text = gr.Textbox(label="Objects to keep in front of the face (Clip2Seg)", value="cup,hands,hair,banana", interactive=False)
                    bt_preview_mask = gr.Button("Show mask preview", variant="secondary", size='sm', elem_classes=["fs-quiet"])
                    mask_top = gr.Slider(0, 1.0, value=0, label="Offset top", step=0.01, interactive=True)
                    mask_bottom = gr.Slider(0, 1.0, value=0, label="Offset bottom", step=0.01, interactive=True)
                    mask_left = gr.Slider(0, 1.0, value=0, label="Offset left", step=0.01, interactive=True)
                    mask_right = gr.Slider(0, 1.0, value=0, label="Offset right", step=0.01, interactive=True)
                    mask_erosion = gr.Slider(1.0, 3.0, value=1.0, label="Erosion iterations", step=1.00, interactive=True)
                    mask_blur = gr.Slider(10.0, 50.0, value=20.0, label="Blur size", step=1.00, interactive=True)
                    bt_toggle_masking = gr.Button("Draw mask by hand", variant="secondary", size="sm", elem_classes=["fs-quiet"])

        with gr.Row(elem_id="fs-results", equal_height=False):
            with gr.Column(scale=2, elem_id="fs-result-files-col"):
                resultfiles = gr.Files(label='Finished files', interactive=False, elem_id="fs-result-files")
            with gr.Column(scale=3, elem_id="fs-result-view"):
                fs_compare = gr.HTML(elem_id="fs-compare")
                resultimage = gr.Image(type='filepath', label='Result', interactive=False)
                resultvideo = gr.Video(label='Result', interactive=False, visible=False)

    ui.globals.ui_load_hooks.append((restore_session, [input_faces, target_faces, bt_destfiles]))

    previewinputs = [ui.globals.ui_selected_swap_model, preview_frame_num, bt_destfiles, fake_preview, ui.globals.ui_selected_enhancer, selected_face_detection,
                        max_face_distance, ui.globals.ui_blend_ratio, selected_mask_engine, clip_text, no_face_action, vr_mode, autorotate, maskimage, chk_showmaskoffsets, chk_restoreoriginalmouth, num_swap_steps, ui.globals.ui_upscale]
    previewoutputs = [previewimage, maskimage, preview_frame_num] 
    input_faces.select(on_select_input_face, None, None).success(fn=on_preview_frame_changed, inputs=previewinputs, outputs=previewoutputs)
    
    bt_move_left_input.click(fn=move_selected_input, inputs=[bt_move_left_input], outputs=[input_faces])
    bt_move_right_input.click(fn=move_selected_input, inputs=[bt_move_right_input], outputs=[input_faces])
    bt_move_left_target.click(fn=move_selected_target, inputs=[bt_move_left_target], outputs=[target_faces])
    bt_move_right_target.click(fn=move_selected_target, inputs=[bt_move_right_target], outputs=[target_faces])

    bt_remove_selected_input_face.click(fn=remove_selected_input_face, outputs=[input_faces])
    bt_srcfiles.change(fn=on_srcfile_changed, show_progress='full', inputs=bt_srcfiles, outputs=[dynamic_face_selection, face_selection, input_faces, bt_srcfiles])

    mask_top.release(fn=on_mask_top_changed, inputs=[mask_top], show_progress='hidden')
    mask_bottom.release(fn=on_mask_bottom_changed, inputs=[mask_bottom], show_progress='hidden')
    mask_left.release(fn=on_mask_left_changed, inputs=[mask_left], show_progress='hidden')
    mask_right.release(fn=on_mask_right_changed, inputs=[mask_right], show_progress='hidden')
    mask_erosion.release(fn=on_mask_erosion_changed, inputs=[mask_erosion], show_progress='hidden')
    mask_blur.release(fn=on_mask_blur_changed, inputs=[mask_blur], show_progress='hidden')
    selected_mask_engine.change(fn=on_mask_engine_changed, inputs=[selected_mask_engine], outputs=[clip_text], show_progress='hidden')

    target_faces.select(on_select_target_face, None, None)
    bt_remove_selected_target_face.click(fn=remove_selected_target_face, outputs=[target_faces]).then(fn=on_preview_frame_changed, inputs=previewinputs, outputs=previewoutputs, show_progress='hidden')
    previewimage.select(fn=on_preview_face_click, inputs=[bt_destfiles, preview_frame_num, selected_face_detection, max_face_distance],
                        outputs=[target_faces, selected_face_detection], show_progress='minimal').then(fn=on_preview_frame_changed, inputs=previewinputs, outputs=previewoutputs, show_progress='hidden')
    # show or hide the rings round the picked faces
    selected_face_detection.input(fn=on_preview_frame_changed, inputs=previewinputs, outputs=previewoutputs, show_progress='hidden')
    max_face_distance.release(fn=on_preview_frame_changed, inputs=previewinputs, outputs=previewoutputs, show_progress='hidden')

    forced_fps.change(fn=on_fps_changed, inputs=[forced_fps], show_progress='hidden')
    bt_destfiles.change(fn=on_destfiles_changed, inputs=[bt_destfiles], outputs=[preview_frame_num, text_frame_clip, trim_range, trim_strip], show_progress='hidden').success(fn=on_preview_frame_changed, inputs=previewinputs, outputs=previewoutputs, show_progress='hidden').then(fn=show_trim_strip, outputs=[trim_strip], show_progress='hidden')
    bt_destfiles.select(fn=on_destfiles_selected, outputs=[preview_frame_num, text_frame_clip, forced_fps, trim_range, trim_strip], show_progress='hidden').success(fn=on_preview_frame_changed, inputs=previewinputs, outputs=previewoutputs, show_progress='hidden').then(fn=show_trim_strip, outputs=[trim_strip], show_progress='hidden')
    bt_destfiles.clear(fn=on_clear_destfiles, outputs=[target_faces, selected_face_detection])
    resultfiles.select(fn=on_resultfiles_selected, inputs=[resultfiles], outputs=[resultimage, resultvideo, fs_compare])

    face_selection.select(on_select_face, None, None)
    bt_faceselect.click(fn=on_selected_face, outputs=[input_faces, target_faces, selected_face_detection]).then(fn=on_preview_frame_changed, inputs=previewinputs, outputs=previewoutputs, show_progress='hidden')
    bt_cancelfaceselect.click(fn=on_end_face_selection, outputs=[dynamic_face_selection, face_selection])

    bt_clear_input_faces.click(fn=on_clear_input_faces, outputs=[input_faces])

    bt_add_local.click(fn=on_add_local_folder, inputs=[local_folder], outputs=[bt_destfiles])
    bt_preview_mask.click(fn=on_preview_mask, inputs=[ui.globals.ui_selected_swap_model, preview_frame_num, bt_destfiles, clip_text, selected_mask_engine], outputs=[previewimage]) 

    start_event = bt_start.click(fn=start_swap, 
        inputs=[ui.globals.ui_selected_swap_model, output_method, ui.globals.ui_selected_enhancer, selected_face_detection, fek8.globals.keep_frames, fek8.globals.wait_after_extraction,
                    fek8.globals.skip_audio, max_face_distance, ui.globals.ui_blend_ratio, selected_mask_engine, clip_text,video_swapping_method, no_face_action, vr_mode, autorotate, chk_restoreoriginalmouth, num_swap_steps, ui.globals.ui_upscale, maskimage, swap_preset],
        outputs=[bt_start, bt_stop, resultfiles, fs_progress, seen_run], show_progress='hidden')
    after_swap_event = start_event.success(fn=on_resultfiles_finished, inputs=[resultfiles], outputs=[resultimage, resultvideo, fs_compare])

    bt_stop.click(fn=stop_swap, outputs=[bt_start, bt_stop, fs_progress], queue=False)
    preset_controls = [ui.globals.ui_selected_enhancer, ui.globals.ui_selected_swap_model, ui.globals.ui_upscale, num_swap_steps, ui.globals.ui_blend_ratio]
    swap_preset.input(fn=on_preset, inputs=[swap_preset], outputs=preset_controls + [preset_info], queue=False, show_progress='hidden')
    # .input, not .change: only a change made by hand turns the preset into Custom
    for control in preset_controls:
        control.input(fn=on_custom_option, outputs=[swap_preset, preset_info], queue=False, show_progress='hidden')
    # the page is built once at start-up, so a newly opened page asks for the preset chosen since
    ui.globals.ui_load_hooks.append((load_preset, [swap_preset] + preset_controls + [preset_info]))
    progress_timer.tick(fn=sync_progress, inputs=[seen_run], outputs=[bt_start, bt_stop, resultfiles, fs_progress, seen_run, resultimage, resultvideo, fs_compare], queue=False, show_progress='hidden')

    bt_refresh_preview.click(fn=on_preview_frame_changed, inputs=previewinputs, outputs=previewoutputs)            
    bt_toggle_masking.click(fn=on_toggle_masking, inputs=[previewimage, maskimage], outputs=[previewimage, maskimage])            
    fake_preview.change(fn=on_preview_frame_changed, inputs=previewinputs, outputs=previewoutputs)
    preview_frame_num.release(fn=on_preview_frame_changed, inputs=previewinputs, outputs=previewoutputs, show_progress='hidden', )
    bt_use_face_from_preview.click(fn=on_use_face_from_selected, show_progress='full', inputs=[bt_destfiles, preview_frame_num], outputs=[dynamic_face_selection, face_selection, target_faces, selected_face_detection])
    set_frame_start.click(fn=on_set_frame, inputs=[set_frame_start, preview_frame_num], outputs=[text_frame_clip, trim_range])
    set_frame_end.click(fn=on_set_frame, inputs=[set_frame_end, preview_frame_num], outputs=[text_frame_clip, trim_range])
    # always_last: letting go again while the preview is still catching up must not be lost
    trim_range.release(fn=on_trim_bar, outputs=[text_frame_clip, preview_frame_num], show_progress='hidden', trigger_mode='always_last').success(fn=on_preview_frame_changed, inputs=previewinputs, outputs=previewoutputs, show_progress='hidden')


def on_mask_top_changed(mask_offset):
    set_mask_offset(0, mask_offset)

def on_mask_bottom_changed(mask_offset):
    set_mask_offset(1, mask_offset)

def on_mask_left_changed(mask_offset):
    set_mask_offset(2, mask_offset)

def on_mask_right_changed(mask_offset):
    set_mask_offset(3, mask_offset)

def on_mask_erosion_changed(mask_offset):
    set_mask_offset(4, mask_offset)
def on_mask_blur_changed(mask_offset):
    set_mask_offset(5, mask_offset)


def set_mask_offset(index, mask_offset):
    global SELECTED_INPUT_FACE_INDEX

    if len(fek8.globals.INPUT_FACESETS) > SELECTED_INPUT_FACE_INDEX:
        offs = fek8.globals.INPUT_FACESETS[SELECTED_INPUT_FACE_INDEX].faces[0].mask_offsets
        offs[index] = mask_offset
        if offs[0] + offs[1] > 0.99:
            offs[0] = 0.99
            offs[1] = 0.0
        if offs[2] + offs[3] > 0.99:
            offs[2] = 0.99
            offs[3] = 0.0
        fek8.globals.INPUT_FACESETS[SELECTED_INPUT_FACE_INDEX].faces[0].mask_offsets = offs

def on_mask_engine_changed(mask_engine):
    if mask_engine == "Clip2Seg":
        return gr.Textbox(interactive=True)
    return gr.Textbox(interactive=False)


def on_add_local_folder(folder):
    files = util.get_local_files_from_folder(folder)
    if files is None:
        gr.Warning("Empty folder or folder not found!")
    return files


def on_srcfile_changed(srcfiles, progress=gr.Progress()):
    global SELECTION_FACES_DATA, IS_INPUT, input_faces, face_selection, last_image
    
    IS_INPUT = True

    if srcfiles is None or len(srcfiles) < 1:
        return gr.Column(visible=False), None, ui.globals.ui_input_thumbs, None

    for f in srcfiles:    
        source_path = f.name
        if source_path.lower().endswith('fsz'):
            progress(0, desc="Retrieving faces from Faceset File")      
            unzipfolder = os.path.join(os.environ["TEMP"], 'faceset')
            if os.path.isdir(unzipfolder):
                files = os.listdir(unzipfolder)
                for file in files:
                    os.remove(os.path.join(unzipfolder, file))
            else:
                os.makedirs(unzipfolder)
            util.mkdir_with_umask(unzipfolder)
            util.unzip(source_path, unzipfolder)
            is_first = True
            face_set = FaceSet()
            for file in os.listdir(unzipfolder):
                if file.endswith(".png"):
                    filename = os.path.join(unzipfolder,file)
                    progress(0, desc="Extracting faceset")      
                    SELECTION_FACES_DATA = extract_face_images(filename,  (False, 0))
                    for f in SELECTION_FACES_DATA:
                        face = f[0]
                        face.mask_offsets = (0,0,0,0,1,20)
                        face_set.faces.append(face)
                        if is_first: 
                            image = util.convert_to_gradio(f[1])
                            ui.globals.ui_input_thumbs.append(image)
                            is_first = False
                        face_set.ref_images.append(get_image_frame(filename))
            if len(face_set.faces) > 0:
                if len(face_set.faces) > 1:
                    face_set.AverageEmbeddings()
                fek8.globals.INPUT_FACESETS.append(face_set)
                                        
        elif util.has_image_extension(source_path):
            progress(0, desc="Retrieving faces from image")      
            fek8.globals.source_path = source_path
            SELECTION_FACES_DATA = extract_face_images(fek8.globals.source_path,  (False, 0))
            progress(0.5, desc="Retrieving faces from image")
            for f in SELECTION_FACES_DATA:
                face_set = FaceSet()
                face = f[0]
                face.mask_offsets = (0,0,0,0,1,20)
                face_set.faces.append(face)
                image = util.convert_to_gradio(f[1])
                ui.globals.ui_input_thumbs.append(image)
                fek8.globals.INPUT_FACESETS.append(face_set)
                
    progress(1.0)
    return gr.Column(visible=False), None, ui.globals.ui_input_thumbs,None


def on_select_input_face(evt: gr.SelectData):
    global SELECTED_INPUT_FACE_INDEX

    SELECTED_INPUT_FACE_INDEX = evt.index
    # the Live Cam reads this on every frame, so a click changes the live face straight away
    ui.globals.ui_SELECTED_INPUT_FACE_INDEX = evt.index


def remove_selected_input_face():
    global SELECTED_INPUT_FACE_INDEX

    if len(fek8.globals.INPUT_FACESETS) > SELECTED_INPUT_FACE_INDEX:
        f = fek8.globals.INPUT_FACESETS.pop(SELECTED_INPUT_FACE_INDEX)
        del f
    if len(ui.globals.ui_input_thumbs) > SELECTED_INPUT_FACE_INDEX:
        f = ui.globals.ui_input_thumbs.pop(SELECTED_INPUT_FACE_INDEX)
        del f

    return ui.globals.ui_input_thumbs

def move_selected_input(button_text):
    global SELECTED_INPUT_FACE_INDEX

    if "left" in button_text.lower():
        if SELECTED_INPUT_FACE_INDEX <= 0:
            return ui.globals.ui_input_thumbs
        offset = -1
    else:
        if len(ui.globals.ui_input_thumbs) <= SELECTED_INPUT_FACE_INDEX:
            return ui.globals.ui_input_thumbs
        offset = 1
    
    f = fek8.globals.INPUT_FACESETS.pop(SELECTED_INPUT_FACE_INDEX)
    fek8.globals.INPUT_FACESETS.insert(SELECTED_INPUT_FACE_INDEX + offset, f)
    f = ui.globals.ui_input_thumbs.pop(SELECTED_INPUT_FACE_INDEX)
    ui.globals.ui_input_thumbs.insert(SELECTED_INPUT_FACE_INDEX + offset, f)
    return ui.globals.ui_input_thumbs
        

def move_selected_target(button_text):
    global SELECTED_TARGET_FACE_INDEX

    if "left" in button_text.lower():
        if SELECTED_TARGET_FACE_INDEX <= 0:
            return ui.globals.ui_target_thumbs
        offset = -1
    else:
        if len(ui.globals.ui_target_thumbs) <= SELECTED_TARGET_FACE_INDEX:
            return ui.globals.ui_target_thumbs
        offset = 1
    
    f = fek8.globals.TARGET_FACES.pop(SELECTED_TARGET_FACE_INDEX)
    fek8.globals.TARGET_FACES.insert(SELECTED_TARGET_FACE_INDEX + offset, f)
    f = ui.globals.ui_target_thumbs.pop(SELECTED_TARGET_FACE_INDEX)
    ui.globals.ui_target_thumbs.insert(SELECTED_TARGET_FACE_INDEX + offset, f)
    return ui.globals.ui_target_thumbs




def on_select_target_face(evt: gr.SelectData):
    global SELECTED_TARGET_FACE_INDEX

    SELECTED_TARGET_FACE_INDEX = evt.index

def remove_selected_target_face():
    if len(ui.globals.ui_target_thumbs) > SELECTED_TARGET_FACE_INDEX:
        f = fek8.globals.TARGET_FACES.pop(SELECTED_TARGET_FACE_INDEX)
        del f
    if len(ui.globals.ui_target_thumbs) > SELECTED_TARGET_FACE_INDEX:
        f = ui.globals.ui_target_thumbs.pop(SELECTED_TARGET_FACE_INDEX)
        del f
    return ui.globals.ui_target_thumbs


def on_use_face_from_selected(files, frame_num):
    global IS_INPUT, SELECTION_FACES_DATA

    IS_INPUT = False
    thumbs = []
    
    fek8.globals.target_path = files[selected_preview_index].name
    if util.is_image(fek8.globals.target_path) and not fek8.globals.target_path.lower().endswith(('gif')):
        SELECTION_FACES_DATA = extract_face_images(fek8.globals.target_path,  (False, 0))
        if len(SELECTION_FACES_DATA) > 0:
            for f in SELECTION_FACES_DATA:
                image = util.convert_to_gradio(f[1])
                thumbs.append(image)
        else:
            gr.Info('No faces detected!')
            fek8.globals.target_path = None
                
    elif util.is_video(fek8.globals.target_path) or fek8.globals.target_path.lower().endswith(('gif')):
        selected_frame = frame_num
        SELECTION_FACES_DATA = extract_face_images(fek8.globals.target_path, (True, selected_frame))
        if len(SELECTION_FACES_DATA) > 0:
            for f in SELECTION_FACES_DATA:
                image = util.convert_to_gradio(f[1])
                thumbs.append(image)
        else:
            gr.Info('No faces detected!')
            fek8.globals.target_path = None
    else:
        gr.Info('Unknown image/video type!')
        fek8.globals.target_path = None

    if len(thumbs) == 1:
        fek8.globals.TARGET_FACES.append(SELECTION_FACES_DATA[0][0])
        ui.globals.ui_target_thumbs.append(thumbs[0])
        return gr.Row(visible=False), None, ui.globals.ui_target_thumbs, gr.Dropdown(value='Selected face')

    return gr.Row(visible=True), thumbs, gr.Gallery(visible=True), gr.Dropdown(visible=True)


PICKED_RING = (39, 216, 250)   # BGR of the flash yellow: the faces "Selected face" will swap


def current_target_frame(files, frame_num):
    """The untouched frame under the preview: the photo, or the video's frame at frame_num."""
    if files is None or selected_preview_index >= len(files) or frame_num is None:
        return None
    filename = files[selected_preview_index].name
    if util.is_video(filename) or filename.lower().endswith('gif'):
        return get_video_frame(filename, frame_num)
    return get_image_frame(filename)


def face_at(faces, x, y):
    """The face whose box holds the point (with a little room round it); the smallest if boxes overlap."""
    hits = []
    for face in faces:
        x1, y1, x2, y2 = face.bbox
        pad_x, pad_y = (x2 - x1) * 0.1, (y2 - y1) * 0.1
        if x1 - pad_x <= x <= x2 + pad_x and y1 - pad_y <= y <= y2 + pad_y:
            hits.append(((x2 - x1) * (y2 - y1), face))
    return min(hits, key=lambda h: h[0])[1] if hits else None


def outline_picked_faces(frame, detection, face_distance):
    """Ring each face that 'Selected face' will swap in this frame, so you can check it stays on
    the person you picked as you move through the video."""
    if detection != 'Selected face' or len(fek8.globals.TARGET_FACES) < 1:
        return frame
    faces = get_all_faces(frame)
    if not faces:
        return frame
    matches = match_picked_faces(fek8.globals.TARGET_FACES, faces, face_distance)
    if not matches:
        return frame
    frame = frame.copy()
    thickness = max(2, round(max(frame.shape[:2]) / 300))
    for _, face in matches:
        x1, y1, x2, y2 = face.bbox.astype(int)
        cv2.rectangle(frame, (x1, y1), (x2, y2), PICKED_RING, thickness, cv2.LINE_AA)
    return frame


def on_preview_face_click(files, frame_num, detection, face_distance, evt: gr.SelectData):
    """Clicking a face in the preview picks it as the only face to swap; clicking a picked face lets it go."""
    if is_processing:
        gr.Info('Wait for the swap to finish, then pick faces.')
        return gr.skip(), gr.skip()
    frame = current_target_frame(files, frame_num)
    if frame is None or evt.index is None:
        return gr.skip(), gr.skip()
    x, y = evt.index[0], evt.index[1]
    faces = get_all_faces(frame) or []
    clicked = face_at(faces, x, y)
    if clicked is None:
        gr.Info('No face there. Click on a face in the preview.')
        return gr.skip(), gr.skip()

    already = next((i for i, face in match_picked_faces(fek8.globals.TARGET_FACES, faces, face_distance) if face is clicked), None)
    if already is not None:
        if detection != 'Selected face':
            # picked before, but another mode was chosen since: go back to swapping only the picked faces
            return gr.skip(), gr.Dropdown(value='Selected face')
        fek8.globals.TARGET_FACES.pop(already)
        if already < len(ui.globals.ui_target_thumbs):
            ui.globals.ui_target_thumbs.pop(already)
        return ui.globals.ui_target_thumbs, gr.skip()

    x1, y1, x2, y2 = clicked.bbox.astype(int)
    x1, x2, y1, y2 = clamp_cut_values(x1, x2, y1, y2, frame)
    fek8.globals.TARGET_FACES.append(clicked)
    ui.globals.ui_target_thumbs.append(util.convert_to_gradio(frame[y1:y2, x1:x2]))
    return ui.globals.ui_target_thumbs, gr.Dropdown(value='Selected face')


def on_select_face(evt: gr.SelectData):  # SelectData is a subclass of EventData
    global SELECTED_FACE_INDEX
    SELECTED_FACE_INDEX = evt.index


def on_selected_face():
    global IS_INPUT, SELECTED_FACE_INDEX, SELECTION_FACES_DATA
    
    fd = SELECTION_FACES_DATA[SELECTED_FACE_INDEX]
    image = util.convert_to_gradio(fd[1])
    if IS_INPUT:
        face_set = FaceSet()
        fd[0].mask_offsets = (0,0,0,0,1,20)
        face_set.faces.append(fd[0])
        fek8.globals.INPUT_FACESETS.append(face_set)
        ui.globals.ui_input_thumbs.append(image)
        return ui.globals.ui_input_thumbs, gr.Gallery(visible=True), gr.Dropdown(visible=True)
    else:
        fek8.globals.TARGET_FACES.append(fd[0])
        ui.globals.ui_target_thumbs.append(image)
        return gr.Gallery(visible=True), ui.globals.ui_target_thumbs, gr.Dropdown(value='Selected face')

#        bt_faceselect.click(fn=on_selected_face, outputs=[dynamic_face_selection, face_selection, input_faces, target_faces])

def on_end_face_selection():
    return gr.Column(visible=False), None


def on_preview_frame_changed(swap_model, frame_num, files, fake_preview, enhancer, detection, face_distance, blend_ratio,
                              selected_mask_engine, clip_text, no_face_action, vr_mode, auto_rotate, maskimage, show_face_area, restore_original_mouth, num_steps, upsample):
    global SELECTED_INPUT_FACE_INDEX, manual_masking, current_video_fps

    from fek8.core import live_swap, get_processing_plugins

    manual_masking = False
    mask_offsets = (0,0,0,0)
    if len(fek8.globals.INPUT_FACESETS) > SELECTED_INPUT_FACE_INDEX:
        if not hasattr(fek8.globals.INPUT_FACESETS[SELECTED_INPUT_FACE_INDEX].faces[0], 'mask_offsets'):
            fek8.globals.INPUT_FACESETS[SELECTED_INPUT_FACE_INDEX].faces[0].mask_offsets = mask_offsets
        mask_offsets = fek8.globals.INPUT_FACESETS[SELECTED_INPUT_FACE_INDEX].faces[0].mask_offsets

    timeinfo = '0:00:00'
    if files is None or selected_preview_index >= len(files) or frame_num is None:
        return None,None, gr.Slider(info=timeinfo)

    filename = files[selected_preview_index].name
    if util.is_video(filename) or filename.lower().endswith('gif'):
        current_frame = get_video_frame(filename, frame_num)
        if current_video_fps == 0:
            current_video_fps = 1
        secs = (frame_num - 1) / current_video_fps
        minutes = secs / 60
        secs = secs % 60
        hours = minutes / 60
        minutes = minutes % 60
        milliseconds = (secs - int(secs)) * 1000
        timeinfo = f"{int(hours):0>2}:{int(minutes):0>2}:{int(secs):0>2}.{int(milliseconds):0>3}"  
    else:
        current_frame = get_image_frame(filename)
    if current_frame is None:
        return None, None, gr.Slider(info=timeinfo)
    
    layers = None
    if maskimage is not None:
        layers = maskimage["layers"]

    if not fake_preview or len(fek8.globals.INPUT_FACESETS) < 1:
        current_frame = outline_picked_faces(current_frame, detection, face_distance)
        return gr.Image(value=util.convert_to_gradio(current_frame), visible=True), gr.ImageEditor(visible=False), gr.Slider(info=timeinfo)

    fek8.globals.swap_mode = translate_swap_mode(detection)
    fek8.globals.selected_enhancer = enhancer
    fek8.globals.distance_threshold = face_distance
    fek8.globals.blend_ratio = blend_ratio
    fek8.globals.no_face_action = index_of_no_face_action(no_face_action)
    fek8.globals.vr_mode = vr_mode
    fek8.globals.autorotate_faces = auto_rotate
    fek8.globals.subsample_size = int(upsample[:3])


    mask_engine = map_mask_engine(selected_mask_engine, clip_text)

    fek8.globals.execution_threads = fek8.globals.CFG.max_threads
    mask = layers[0] if layers is not None else None
    face_index = SELECTED_INPUT_FACE_INDEX
    if len(fek8.globals.INPUT_FACESETS) <= face_index:
        face_index = 0
   
    options = ProcessOptions(swap_model, get_processing_plugins(mask_engine), fek8.globals.distance_threshold, fek8.globals.blend_ratio,
                              fek8.globals.swap_mode, face_index, clip_text, maskimage, num_steps, fek8.globals.subsample_size, show_face_area, restore_original_mouth)

    current_frame = live_swap(current_frame, options)
    if current_frame is None:
        return gr.Image(visible=True), None, gr.Slider(info=timeinfo)
    return gr.Image(value=util.convert_to_gradio(current_frame), visible=True), gr.ImageEditor(visible=False), gr.Slider(info=timeinfo)

def map_mask_engine(selected_mask_engine, clip_text):
    if selected_mask_engine == "Clip2Seg":
        mask_engine = "mask_clip2seg"
        if clip_text is None or len(clip_text) < 1:
          mask_engine = None
    elif selected_mask_engine == "DFL XSeg":
        mask_engine = "mask_xseg"
    else:
        mask_engine = None
    return mask_engine


def on_toggle_masking(previewimage, mask):
    global manual_masking

    manual_masking = not manual_masking
    if manual_masking:
        layers = mask["layers"]
        if len(layers) == 1:
            layers = [create_blank_image(previewimage.shape[1],previewimage.shape[0])]
        return gr.Image(visible=False), gr.ImageEditor(value={"background": previewimage, "layers": layers, "composite": None}, visible=True)
    return gr.Image(visible=True), gr.ImageEditor(visible=False)

def gen_processing_text(start, end, total=0):
    if end == 0 or (start == 0 and end == total):
        return 'Swaps the whole file'
    if end - start == 1:
        return f'Swaps frame {end}'
    return f'Swaps frames {start + 1}–{end}'


def trim_text(entry):
    return gen_processing_text(entry.startframe, entry.endframe, entry.frames)


def trim_range_html(entry, frame_num):
    return trim_bar.bar_html(entry.filename, entry.startframe, entry.endframe, entry.frames, util.detect_fps(entry.filename), frame_num)


def set_trim(entry, start=None, end=None):
    """Change the part to swap, keeping at least one frame. An end that isn't given stays where it is."""
    total = entry.frames or entry.endframe
    if start is None:
        end = max(entry.startframe + 1, min(int(end), total))
        start = entry.startframe
    else:
        # with both given, only each other limits them: the old end may be out of date
        limit = entry.endframe if end is None else max(1, min(int(end), total))
        start, end = max(0, min(int(start), limit - 1)), limit
    entry.startframe, entry.endframe = start, end


def on_set_frame(sender:str, frame_num):
    idx = selected_preview_index
    if idx >= len(list_files_process) or list_files_process[idx].endframe == 0:
        return gen_processing_text(0,0), ''
    
    # both ends include the frame in the preview
    entry = list_files_process[idx]
    if sender.lower().endswith('start'):
        set_trim(entry, start=frame_num - 1)
    else:
        set_trim(entry, end=frame_num)
    return trim_text(entry), trim_range_html(entry, frame_num)


def on_trim_bar(evt: gr.EventData):
    """A handle was let go, or the strip clicked: keep the new part and show that frame."""
    data = evt._data or {}
    idx = selected_preview_index
    if idx >= len(list_files_process) or data.get('key') != trim_bar.file_key(list_files_process[idx].filename):
        gr.Warning('This page is out of date. Reload it to trim.')
        return gr.skip(), gr.skip()
    entry = list_files_process[idx]
    set_trim(entry, data.get('start'), data.get('end'))
    return trim_text(entry), gr.Slider(value=max(1, min(int(data['frame']), entry.frames)))


def show_trim_strip():
    """The pictures behind the trim bar. They take a second on a long video, so they come after the preview."""
    idx = selected_preview_index
    if idx >= len(list_files_process) or list_files_process[idx].frames < 2:
        return ''
    filename = list_files_process[idx].filename
    strip = trim_bar.strip_html(filename)
    # another file may have been picked meanwhile; its own strip is on the way
    if selected_preview_index >= len(list_files_process) or list_files_process[selected_preview_index].filename != filename:
        return gr.skip()
    return strip


def on_preview_mask(swap_model, frame_num, files, clip_text, mask_engine):
    from fek8.core import live_swap, get_processing_plugins
    global is_processing

    if is_processing or files is None or selected_preview_index >= len(files) or clip_text is None or frame_num is None:
        return None
        
    filename = files[selected_preview_index].name
    if util.is_video(filename) or filename.lower().endswith('gif'):
        current_frame = get_video_frame(filename, frame_num
                                        )
    else:
        current_frame = get_image_frame(filename)
    if current_frame is None or mask_engine is None:
        return None
    if mask_engine == "Clip2Seg":
        mask_engine = "mask_clip2seg"
        if clip_text is None or len(clip_text) < 1:
          mask_engine = None
    elif mask_engine == "DFL XSeg":
        mask_engine = "mask_xseg"
    options = ProcessOptions(swap_model, get_processing_plugins(mask_engine), fek8.globals.distance_threshold, fek8.globals.blend_ratio,
                              "all", 0, clip_text, None, 0, 128, False, False, True)

    current_frame = live_swap(current_frame, options)
    return util.convert_to_gradio(current_frame)


def on_clear_input_faces():
    ui.globals.ui_input_thumbs.clear()
    fek8.globals.INPUT_FACESETS.clear()
    return ui.globals.ui_input_thumbs

def on_clear_destfiles():
    fek8.globals.TARGET_FACES.clear()
    ui.globals.ui_target_thumbs.clear()
    return ui.globals.ui_target_thumbs, gr.Dropdown(value="First found")    


def index_of_no_face_action(dropdown_text):
    global no_face_choices

    return no_face_choices.index(dropdown_text) 

def translate_swap_mode(dropdown_text):
    if dropdown_text == "Selected face":
        return "selected"
    elif dropdown_text == "First found":
        return "first"
    elif dropdown_text == "All input faces":
        return "all_input"
    elif dropdown_text == "All input faces (random)":
        return "all_random"
    elif dropdown_text == "All female":
        return "all_female"
    elif dropdown_text == "All male":
        return "all_male"
    
    return "all"


def start_swap( swap_model, output_method, enhancer, detection, keep_frames, wait_after_extraction, skip_audio, face_distance, blend_ratio,
                selected_mask_engine, clip_text, processing_method, no_face_action, vr_mode, autorotate, restore_original_mouth, num_swap_steps, upsample, imagemask, quality=None):
    from ui.main import prepare_environment
    from fek8.core import batch_process_regular
    global is_processing, list_files_process

    if list_files_process is None or len(list_files_process) <= 0:
        gr.Warning('Add a photo or video under Target first.')
        yield gr.Button(variant="primary"), gr.skip(), gr.skip(), "", gr.skip()
        return
    if len(fek8.globals.INPUT_FACESETS) < 1:
        gr.Warning('Add a face photo under Your face first.')
        yield gr.Button(variant="primary"), gr.skip(), gr.skip(), "", gr.skip()
        return
    
    if fek8.globals.CFG.clear_output:
        clean_dir(fek8.globals.output_path)

    if not util.is_installed("ffmpeg"):
        msg = "ffmpeg is not installed! No video processing possible."
        gr.Warning(msg)

    prepare_environment()

    fek8.globals.selected_enhancer = enhancer
    fek8.globals.target_path = None
    fek8.globals.distance_threshold = face_distance
    fek8.globals.blend_ratio = blend_ratio
    fek8.globals.keep_frames = keep_frames
    fek8.globals.wait_after_extraction = wait_after_extraction
    fek8.globals.skip_audio = skip_audio
    fek8.globals.swap_mode = translate_swap_mode(detection)
    fek8.globals.no_face_action = index_of_no_face_action(no_face_action)
    fek8.globals.vr_mode = vr_mode
    fek8.globals.autorotate_faces = autorotate
    fek8.globals.subsample_size = int(upsample[:3])
    mask_engine = map_mask_engine(selected_mask_engine, clip_text)

    if fek8.globals.swap_mode == 'selected':
        if len(fek8.globals.TARGET_FACES) < 1:
            gr.Warning('Pick the face to replace first: select a target, then "Use face from this frame".')
            yield gr.Button(variant="primary"), gr.skip(), gr.skip(), "", gr.skip()
            return

    is_processing = True
    state = fek8.globals.progress_state
    state.clear()
    state.update(stage='Loading the swap model', done=0, total=0, started=time.time(), stage_started=time.time(), failed=[])
    # set before the worker starts, so a Stop from the last run can't read as a Stop of this one
    fek8.globals.processing = True
    yield gr.Button(variant="secondary", interactive=False), gr.Button(variant="primary", interactive=True), None, progress_html(state), gr.skip()
    fek8.globals.execution_threads = preset_threads(quality) or fek8.globals.CFG.max_threads
    fek8.globals.video_encoder = fek8.globals.CFG.output_video_codec
    fek8.globals.video_quality = fek8.globals.CFG.video_quality
    fek8.globals.max_memory = fek8.globals.CFG.memory_limit if fek8.globals.CFG.memory_limit > 0 else None

    fs_before = fs_output_snapshot()
    run_id = fek8.globals.swap_run.get('id', 0) + 1
    fek8.globals.swap_run = {'id': run_id, 'phase': 'running'}
    def work():
        global is_processing
        awake = keep_mac_awake()
        failure = []
        try:
            batch_process_regular(swap_model, output_method, list_files_process, mask_engine, clip_text, processing_method == "In-Memory processing", imagemask, restore_original_mouth, num_swap_steps, None, SELECTED_INPUT_FACE_INDEX)
        except Exception as e:
            traceback.print_exc()
            failure.append(e)
        finally:
            try:
                fek8.globals.swap_run = finish_run(run_id, failure, state, fs_before)
            except Exception as e:
                # never leave pages showing a swap that's over as still running
                traceback.print_exc()
                fek8.globals.swap_run = {'id': run_id, 'phase': 'done', 'html': progress_html({'stage': 'error', 'message': str(e)}), 'files': None, 'stopped': False, 'warning': None}
            finally:
                is_processing = False
                if awake:
                    awake.terminate()
    # copy the event's context so messages from the swap still reach this browser tab
    worker = threading.Thread(target=contextvars.copy_context().run, args=(work,), daemon=True)
    worker.start()
    while worker.is_alive():
        worker.join(0.5)
        if worker.is_alive():
            # Stop only asks the worker to finish; it keeps running until the frames in hand are done
            yield gr.skip(), gr.skip(), gr.skip(), progress_html(state if fek8.globals.processing else {'stage': 'stopping'}), gr.skip()

    run = fek8.globals.swap_run
    if run.get('warning'):
        gr.Warning(run['warning'])
    # tell this page it has the result, so the status check doesn't deliver it a second time
    yield gr.Button(variant="primary", interactive=True), gr.Button(variant="secondary", interactive=False), (gr.skip() if run.get('stopped') else run.get('files')), run.get('html', ''), f"{run['id']}:done"


def keep_mac_awake():
    """A sleeping Mac stops swapping, so stop idle sleep for as long as a swap runs.
    Closing the lid still sleeps it. caffeinate also ends by itself if fek8 quits."""
    if sys.platform != 'darwin' or not shutil.which('caffeinate'):
        return None
    try:
        return subprocess.Popen(['caffeinate', '-i', '-w', str(os.getpid())], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        return None


def finish_run(run_id, failure, state, fs_before):
    """The finished swap as every open page should show it: its final bar, its files, and any warning."""
    stopped = not fek8.globals.processing
    problems = state.get('failed') or []
    warning = None
    if failure:
        warning = f'The swap stopped with an error: {failure[0]}. The Terminal window has the details.'
        final = progress_html({'stage': 'error', 'message': str(failure[0])})
    elif stopped:
        final = progress_html({'stage': 'stopped'})
    elif problems and sum(1 for _, why in problems if not why.startswith('saved ')) >= len(list_files_process):
        warning = 'Nothing was saved. The Terminal window has the details.'
        final = progress_html({'stage': 'error', 'message': '; '.join(f'{name}: {why}' for name, why in problems)})
    else:
        final = progress_html({'stage': 'finished', 'started': state.get('started', time.time()), 'problems': problems})
    fs_remember_sources(fs_before, list_files_process)
    previewed = list_files_process[selected_preview_index].filename if 0 <= selected_preview_index < len(list_files_process) else None
    outfiles = finished_files(fs_before, previewed)
    return {'id': run_id, 'phase': 'done', 'html': final, 'files': outfiles or None, 'stopped': stopped, 'warning': warning}


def finished_files(before, previewed=None):
    """The output folder for Finished files, and the page shows the first one, so it must be this run's
    result: the result of the target in the preview, then this run's other results in the order they
    were made, then older files, newest first. The folder keeps earlier results when "Empty the output
    folder" is off, and listed in disk order an older video came first."""
    now = fs_output_snapshot()
    made = sorted((p for p, mtime in now.items() if before.get(p) != mtime), key=now.get)
    if previewed:
        made.sort(key=lambda p: (FS_SOURCES.get(os.path.basename(p)) or {}).get("src") != previewed)
    older = sorted((p for p in now if p not in made), key=now.get, reverse=True)
    return made + older


def sync_progress(seen):
    """Every couple of seconds each open page asks how the swap is going. A page whose live link broke,
    say while the Mac slept, catches up here instead of showing a stale bar forever."""
    skip = gr.skip()
    run = fek8.globals.swap_run
    if not run:
        return (skip,) * 8
    key = f"{run['id']}:{run['phase']}"
    if run['phase'] == 'running':
        bar = progress_html(fek8.globals.progress_state if fek8.globals.processing else {'stage': 'stopping'})
        if key == seen:
            return skip, skip, skip, bar, skip, skip, skip, skip
        return gr.Button(variant="secondary", interactive=False), gr.Button(variant="primary", interactive=fek8.globals.processing), skip, bar, key, skip, skip, skip
    if key == seen:
        return (skip,) * 8
    files = None if run.get('stopped') else run.get('files')
    preview = (*display_output(files[0]), fs_compare_html(files[0])) if files else (skip, skip, skip)
    return gr.Button(variant="primary", interactive=True), gr.Button(variant="secondary", interactive=False), (files if files else skip), run.get('html', ''), key, *preview


def stop_swap():
    # Start swap's own loop reports "Stopped" and re-enables Start once the worker has really finished
    fek8.globals.processing = False
    return gr.skip(), gr.Button(variant="secondary", interactive=False), progress_html({'stage': 'stopping'})


def _duration(seconds):
    seconds = max(0, int(round(seconds)))
    h, rest = divmod(seconds, 3600)
    m, s = divmod(rest, 60)
    if h:
        return f"{h} h {m} min"
    if m:
        return f"{m} min {s:02d} s" if m < 10 else f"{m} min"
    return f"{s} s"


def _time_left(seconds):
    if seconds < 60:
        return "under a minute left"
    if seconds < 3600:
        return f"about {round(seconds / 60)} min left"
    h, m = divmod(round(seconds / 60), 60)
    return f"about {h} h {m} min left"


def progress_html(state: dict) -> str:
    """The bar under Start swap. Plain HTML; fek8.js mirrors its percentage into the tab title."""
    stage = state.get('stage', '')
    if not stage:
        return ""
    if stage == 'finished':
        took = _duration(time.time() - state.get('started', time.time()))
        problems = state.get('problems') or []
        note = 'Your result is below and in the output folder.'
        if problems:
            listed = ', '.join(f'{html.escape(name)} ({html.escape(why)})' for name, why in problems[:4])
            note = f'Check these: {listed}. The rest is below and in the output folder.'
        return (f'<div class="fs-prog is-done{" has-problems" if problems else ""}" role="status"><div class="fs-prog-top">'
                f'<span class="fs-prog-stage">Done in {took}</span></div>'
                f'<div class="fs-prog-meta">{note}</div></div>')
    if stage == 'stopping':
        return ('<div class="fs-prog is-busy" role="status"><div class="fs-prog-top">'
                '<span class="fs-prog-stage">Stopping…</span></div>'
                '<div class="fs-prog-track"><div class="fs-prog-fill"></div></div>'
                '<div class="fs-prog-meta">Finishing the frames already in progress.</div></div>')
    if stage == 'stopped':
        return ('<div class="fs-prog is-stopped" role="status"><div class="fs-prog-top">'
                '<span class="fs-prog-stage">Stopped</span></div>'
                '<div class="fs-prog-meta">Nothing more is being swapped. Start again any time.</div></div>')
    if stage == 'error':
        msg = html.escape(state.get('message', ''))[:200]
        return ('<div class="fs-prog is-error" role="alert"><div class="fs-prog-top">'
                '<span class="fs-prog-stage">The swap stopped with an error</span></div>'
                f'<div class="fs-prog-meta">{msg}</div></div>')

    done, total = int(state.get('done') or 0), int(state.get('total') or 0)
    unit = state.get('unit', 'frames')
    name = html.escape(state.get('file') or '')
    title = html.escape(stage) + (f' <span class="fs-prog-file">{name}</span>' if name else '')
    count = state.get('file_count') or 0
    if count > 1:
        title += f' <span class="fs-prog-of">(video {state.get("file_index", 1)} of {count})</span>'

    if total <= 0:
        return (f'<div class="fs-prog is-busy" role="progressbar" aria-label="Swap progress" aria-valuetext="{html.escape(stage)}">'
                f'<div class="fs-prog-top"><span class="fs-prog-stage">{title}</span></div>'
                f'<div class="fs-prog-track"><div class="fs-prog-fill"></div></div>'
                f'<div class="fs-prog-meta">{_duration(time.time() - state.get("stage_started", time.time()))} so far</div></div>')

    pct = min(100, int(done * 100 / total))
    rate = state.get('rate')
    if not rate:
        elapsed = time.time() - state.get('stage_started', time.time())
        rate = done / elapsed if elapsed > 0 and done > 0 else 0
    # the first frames include warm-up, so wait for a steady rate before promising a time
    settled = done >= min(10, total)
    left = ("almost done" if done >= total else _time_left((total - done) / rate)) if rate and settled else "working out the time left"
    last = state.get('last_frame_at')
    if rate and last and done < total:
        quiet = time.time() - last
        # far longer than a frame takes: say so, rather than count down a time that isn't passing
        if quiet > max(30, 8 / rate):
            left = f"waiting, no new frame for {_duration(quiet)}"
    noun = unit if total != 1 else unit.rstrip('s')
    meta = f'{done:,} of {total:,} {noun}'
    if rate and settled:
        meta += f' · {rate:.1f} a second' if rate >= 1 else f' · {1 / rate:.1f} s each'
    meta += f' · {left}'
    return (f'<div class="fs-prog" role="progressbar" aria-label="Swap progress" aria-valuemin="0" aria-valuemax="100" '
            f'aria-valuenow="{pct}" aria-valuetext="{pct}%, {left}" data-pct="{pct}">'
            f'<div class="fs-prog-top"><span class="fs-prog-stage">{title}</span><span class="fs-prog-pct">{pct}%</span></div>'
            f'<div class="fs-prog-track"><div class="fs-prog-fill" style="width:{pct}%"></div></div>'
            f'<div class="fs-prog-meta">{meta}</div></div>')


def restore_session():
    """fek8 keeps one workspace on this Mac, shared by every browser tab. A newly opened or reloaded page
    shows that workspace (faces, faces to replace, target files) instead of empty boxes, so what you see
    is what Start swap uses. Nothing is cleared, so other open tabs and a running Live Cam are unaffected."""
    files = [entry.filename for entry in list_files_process if os.path.isfile(entry.filename)]
    return ui.globals.ui_input_thumbs, ui.globals.ui_target_thumbs, (files or None)


def on_fps_changed(fps):
    global selected_preview_index, list_files_process

    if len(list_files_process) < 1 or list_files_process[selected_preview_index].endframe < 1:
        return
    list_files_process[selected_preview_index].fps = fps


def frame_slider(total_frames, value=1):
    """The Frame slider for the selected target: a video's frames, hidden for a still picture.

    A still picture has one frame, and Gradio 6 refuses a slider whose minimum equals its maximum;
    the slider had nothing to do there anyway."""
    if total_frames > 1:
        return gr.Slider(value=value, maximum=total_frames, info='0:00:00', visible=True)
    return gr.Slider(value=1, maximum=2, info='0:00:00', visible=False)


def on_destfiles_changed(destfiles):
    global selected_preview_index, list_files_process, current_video_fps

    if destfiles is None or len(destfiles) < 1:
        list_files_process.clear()
        selected_preview_index = 0
        return frame_slider(1), '', '', ''

    # The list to process must mirror the Target box exactly: same files, same order. Appending
    # here kept files from earlier uploads, so the wrong frame counts showed and stale files were swapped.
    # Files still in the box keep their trim and fps settings.
    previous = {entry.filename: entry for entry in list_files_process}
    list_files_process[:] = [previous.get(f.name) or ProcessEntry(f.name, 0, 0, 0) for f in destfiles]

    selected_preview_index = 0
    idx = selected_preview_index

    filename = list_files_process[idx].filename

    if util.is_video(filename) or filename.lower().endswith('gif'):
        total_frames = get_video_frame_total(filename)
        if total_frames is None or total_frames < 1:
            total_frames = 1
            gr.Warning(f"Corrupted video {filename}, can't detect number of frames!")
        else:
            current_video_fps = util.detect_fps(filename)
    else:
        total_frames = 1
    entry = list_files_process[idx]
    entry.frames = total_frames
    if entry.endframe == 0:
        entry.endframe = total_frames
    if total_frames > 1:
        # open on the first frame with picture, not frame 1: many clips start on black
        first_frame = entry.startframe + 1 if entry.startframe > 0 else find_first_visible_frame(filename)
        return frame_slider(total_frames, first_frame), trim_text(entry), trim_range_html(entry, first_frame), ''
    return frame_slider(1), '', '', ''


def on_destfiles_selected(evt: gr.SelectData):
    global selected_preview_index, list_files_process, current_video_fps

    if evt is not None:
        selected_preview_index = evt.index
    idx = selected_preview_index    
    filename = list_files_process[idx].filename
    fps = list_files_process[idx].fps
    if util.is_video(filename) or filename.lower().endswith('gif'):
        total_frames = get_video_frame_total(filename)
        current_video_fps = util.detect_fps(filename)
        if list_files_process[idx].endframe == 0:
            list_files_process[idx].endframe = total_frames 
    else:
        total_frames = 1
    entry = list_files_process[idx]
    entry.frames = total_frames
    
    if total_frames > 1:
        first_frame = entry.startframe + 1 if entry.startframe > 0 else find_first_visible_frame(filename)
        return frame_slider(total_frames, first_frame), trim_text(entry), fps, trim_range_html(entry, first_frame), ''
    return frame_slider(1), gen_processing_text(0,0), fps, '', ''


def on_resultfiles_selected(evt: gr.SelectData, files):
    selected_index = evt.index
    filename = files[selected_index].name
    return *display_output(filename), fs_compare_html(filename)

def on_resultfiles_finished(files):
    selected_index = 0
    if files is None or len(files) < 1:
        return None, None, ""
    
    filename = files[selected_index].name
    return *display_output(filename), fs_compare_html(filename)


# Before/after compare for finished files. ui/theme/fek8.js drives the divider and keeps videos in step.
FS_SOURCES = {}  # output file name -> {"src": original target, "start": first swapped frame, "fps": its fps}


def fs_output_snapshot():
    out = pathlib.Path(fek8.globals.output_path)
    if not out.is_dir():
        return {}
    return {os.path.abspath(p): p.stat().st_mtime for p in out.rglob("*") if p.is_file()}


def fs_remember_sources(before, entries):
    new_files = {p for p, mtime in fs_output_snapshot().items() if before.get(p) != mtime}

    def keep(path, entry):
        fps = entry.fps if entry.fps > 0 else (util.detect_fps(entry.filename) if util.is_video(entry.filename) else 0)
        FS_SOURCES[os.path.basename(path)] = {"src": entry.filename, "start": entry.startframe, "fps": fps}
        new_files.discard(path)

    # photos: the output name is known exactly
    for entry in entries:
        if entry.finalname and os.path.abspath(entry.finalname) in new_files:
            keep(os.path.abspath(entry.finalname), entry)
    # videos and gifs get their final name later, so match them by the original file name
    clips = [e for e in entries if util.is_video(e.filename) or util.has_extension(e.filename, ['gif'])]
    for entry in sorted(clips, key=lambda e: -len(pathlib.Path(e.filename).stem)):
        stem = pathlib.Path(entry.filename).stem
        hits = sorted(p for p in new_files if stem in os.path.basename(p))
        if not hits and len(clips) == 1 and len(new_files) == 1:
            hits = list(new_files)
        if hits:
            keep(hits[0], entry)


def fs_file_url(path):
    return "gradio_api/file=" + urllib.parse.quote(os.path.abspath(path))


FS_ICON_SPLIT = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M9 6.5 3.5 12 9 17.5M15 6.5l5.5 5.5-5.5 5.5"/></svg>'
FS_ICON_PLAY = '<svg class="i-play" viewBox="0 0 24 24" aria-hidden="true"><path d="M8 5.5v13l10.5-6.5z"/></svg>'
FS_ICON_PAUSE = '<svg class="i-pause" viewBox="0 0 24 24" aria-hidden="true"><path d="M8 5.5v13M16 5.5v13"/></svg>'
FS_ICON_SOUND = '<svg class="i-sound" viewBox="0 0 24 24" aria-hidden="true"><path d="M4 9.5v5h3.5L12 18.5v-13L7.5 9.5zM15.5 9a4 4 0 0 1 0 6M18 6.5a7.5 7.5 0 0 1 0 11"/></svg>'
FS_ICON_MUTED = '<svg class="i-muted" viewBox="0 0 24 24" aria-hidden="true"><path d="M4 9.5v5h3.5L12 18.5v-13L7.5 9.5zM16 9.5l5 5M21 9.5l-5 5"/></svg>'


def fs_compare_markup(kind, before_url, after_url, width, height, offset):
    b, a = html.escape(before_url, quote=True), html.escape(after_url, quote=True)
    if kind == "video":
        media_b = f'<video src="{b}" data-role="before" muted playsinline preload="auto"></video>'
        media_a = f'<video src="{a}" data-role="after" playsinline preload="auto"></video>'
        bar = ('<div class="fs-cmp-bar">'
               f'<button type="button" class="fs-cmp-play" aria-label="Play">{FS_ICON_PLAY}{FS_ICON_PAUSE}</button>'
               '<input type="range" class="fs-cmp-seek" min="0" max="1000" step="1" value="0" aria-label="Position in the clip">'
               '<span class="fs-cmp-time">0:00</span>'
               f'<button type="button" class="fs-cmp-mute" aria-label="Mute">{FS_ICON_SOUND}{FS_ICON_MUTED}</button>'
               '</div>')
    else:
        media_b = f'<img src="{b}" alt="Before" draggable="false">'
        media_a = f'<img src="{a}" alt="After" draggable="false">'
        bar = ""
    w, h = max(1, int(width)), max(1, int(height))
    return (f'<div class="fs-cmp" data-kind="{kind}" data-offset="{offset:.4f}">'
            f'<div class="fs-cmp-frame" style="aspect-ratio: {w} / {h}; --ar: {w / h:.5f}">'
            f'<div class="fs-cmp-layer before">{media_b}</div>'
            f'<div class="fs-cmp-layer after">{media_a}</div>'
            '<span class="fs-cmp-tag before">Before</span><span class="fs-cmp-tag after">After</span>'
            '<div class="fs-cmp-divider"><div class="fs-cmp-line"></div>'
            '<div class="fs-cmp-knob" role="slider" tabindex="0" aria-label="Before and after split" '
            f'aria-valuemin="0" aria-valuemax="100" aria-valuenow="50">{FS_ICON_SPLIT}</div></div>'
            f'</div>{bar}</div>')


def fs_compare_html(path):
    info = FS_SOURCES.get(os.path.basename(path)) if path else None
    if not info or not os.path.isfile(info["src"]) or not os.path.isfile(path):
        return ""
    src, start, fps = info["src"], info["start"], info["fps"]
    try:
        if util.is_video(path) and util.is_video(src) and fek8.globals.CFG.output_show_video:
            cap = cv2.VideoCapture(path)
            width, height = cap.get(cv2.CAP_PROP_FRAME_WIDTH), cap.get(cv2.CAP_PROP_FRAME_HEIGHT)
            cap.release()
            return fs_compare_markup("video", fs_file_url(src), fs_file_url(path), width, height, start / fps if fps else 0)
        if util.has_image_extension(path) and util.has_image_extension(src):
            with Image.open(path) as im:
                width, height = im.size
            return fs_compare_markup("image", fs_file_url(src), fs_file_url(path), width, height, 0)
        # clips shown as a still: compare the first swapped frame with the same frame of the original
        after, before = get_video_frame(path, 1), get_video_frame(src, start + 1)
        if after is None or before is None:
            return ""
        folder = os.path.join(get_upload_folder(), "fs-compare")
        os.makedirs(folder, exist_ok=True)
        key = hashlib.sha1(f"{path}|{os.path.getmtime(path)}".encode()).hexdigest()[:16]
        after_file, before_file = os.path.join(folder, f"{key}-after.jpg"), os.path.join(folder, f"{key}-before.jpg")
        cv2.imwrite(after_file, after, [cv2.IMWRITE_JPEG_QUALITY, 92])
        cv2.imwrite(before_file, before, [cv2.IMWRITE_JPEG_QUALITY, 92])
        height, width = after.shape[:2]
        return fs_compare_markup("image", fs_file_url(before_file), fs_file_url(after_file), width, height, 0)
    except Exception as e:
        print(f"fek8 compare: {e}")
        return ""


def get_gradio_output_format():
    if fek8.globals.CFG.output_image_format == "jpg":
        return "jpeg"
    return fek8.globals.CFG.output_image_format


def display_output(filename):
    if util.is_video(filename) and fek8.globals.CFG.output_show_video:
        return gr.Image(visible=False), gr.Video(visible=True, value=filename)
    else:
        if util.is_video(filename) or filename.lower().endswith('gif'):
            current_frame = get_video_frame(filename)
        else:
            current_frame = get_image_frame(filename)
        return gr.Image(visible=True, value=util.convert_to_gradio(current_frame)), gr.Video(visible=False)
