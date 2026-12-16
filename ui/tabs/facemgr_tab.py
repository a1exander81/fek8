import os
import shutil
import cv2
import gradio as gr
import fek8.utilities as util
import fek8.globals
import ui.globals
from fek8.face_util import extract_face_images
from fek8.capturer import get_video_frame, get_video_frame_total
from typing import List, Tuple, Optional
from fek8.typing import Frame, Face, FaceSet

selected_face_index = -1
thumbs = []
images = []


def facemgr_tab() -> None:
    # Same layout as Photos & Video: the video frame is the stage, the steps sit in one panel beside it.
    with gr.Tab("Face Sets", elem_id="fs-tab-sets"):
        with gr.Row(elem_classes=["fs-workspace"], equal_height=False):
            with gr.Column(scale=3, elem_classes=["fs-stage"], min_width=480):
                videoimagefst = gr.Image(label="Video frame", show_label=False, height=520, interactive=False, visible=True, format="jpeg", elem_id="fs-sets-preview")
                frame_num_fst = gr.Slider(1, 2, value=1, label="Frame", info='0:00:00', step=1.0, interactive=False)
                with gr.Row(elem_classes=["fs-tools"]):
                    fb_cutfromframe = gr.Button("Use faces from this frame", variant='secondary', size='sm', elem_classes=["fs-quiet"], interactive=False)

            with gr.Column(scale=2, elem_classes=["fs-panel"], min_width=380):
                with gr.Group(elem_classes=["fs-section"]):
                    gr.Markdown("## Make a face set", elem_classes=["fs-heading"])
                    gr.HTML('<p class="fs-note">Combine several photos of one person into a single <strong>.fsz</strong> file. '
                            'Add it under <strong>Your face</strong> for a steadier likeness than one photo gives.</p>')
                with gr.Group(elem_classes=["fs-section"]):
                    gr.Markdown("## Photos or videos", elem_classes=["fs-heading"])
                    fb_files = gr.Files(label='Photos or videos of the person', show_label=False, file_count="multiple", file_types=["image", "video"], interactive=True, elem_classes=["fs-drop", "fs-drop-set-src"], height=110)
                with gr.Group(elem_classes=["fs-section", "fs-set-faces"]):
                    gr.Markdown("## Faces in this set", elem_classes=["fs-heading"])
                    faces = gr.Gallery(label="Faces in this set", show_label=False, allow_preview=True, preview=False, height=148, object_fit="cover", columns=5, elem_classes=["fs-faces"])
                    with gr.Row(elem_classes=["fs-tools"]):
                        fb_remove = gr.Button("Remove", size='sm', elem_classes=["fs-quiet"], min_width=60)
                        fb_clear = gr.Button("Clear all", size='sm', elem_classes=["fs-quiet", "fs-danger"], min_width=60)
                with gr.Group(elem_classes=["fs-section"]):
                    gr.Markdown("## Face set file", elem_classes=["fs-heading"])
                    fb_facesetfile = gr.Files(label='Face set file (.fsz)', show_label=False, file_count='single', file_types=['.fsz'], interactive=True, elem_classes=["fs-drop", "fs-drop-set"], height=110)
                with gr.Column(elem_classes=["fs-action"]):
                    fb_update = gr.Button("Save face set", variant='primary', elem_classes=["fs-start"])
                    with gr.Row(elem_classes=["fs-tools"]):
                        gr.Button("Open output folder", size='sm', elem_classes=["fs-quiet"], min_width=140).click(fn=lambda: util.open_folder(fek8.globals.output_path))

    ui.globals.ui_load_hooks.append((restore_session, [faces]))
    fb_facesetfile.change(fn=on_faceset_changed, inputs=[fb_facesetfile], outputs=[faces])
    fb_files.change(fn=on_fb_files_changed, inputs=[fb_files], outputs=[faces, videoimagefst, frame_num_fst, fb_cutfromframe])
    fb_update.click(fn=on_update_clicked, outputs=[fb_facesetfile])
    fb_remove.click(fn=on_remove_clicked, outputs=[faces])
    fb_clear.click(fn=on_clear_clicked, outputs=[faces, fb_files, fb_facesetfile])
    fb_cutfromframe.click(fn=on_cutfromframe_clicked, inputs=[fb_files, frame_num_fst], outputs=[faces])
    frame_num_fst.release(fn=on_frame_num_fst_changed, inputs=[fb_files, frame_num_fst], outputs=[videoimagefst])
    faces.select(fn=on_face_selected)


def restore_session():
    """A newly opened page shows the face set being built, so a second tab doesn't lose it."""
    return thumbs


def on_faceset_changed(faceset, progress=gr.Progress()) -> List[Frame]:
    global thumbs, images

    if faceset is None:
        return thumbs

    thumbs.clear()
    filename = faceset.name
        
    if filename.lower().endswith('fsz'):
        progress(0, desc="Reading the face set", )      
        unzipfolder = os.path.join(os.environ["TEMP"], 'faceset')
        if os.path.isdir(unzipfolder):
            shutil.rmtree(unzipfolder)
        util.mkdir_with_umask(unzipfolder)
        util.unzip(filename, unzipfolder)
        for file in os.listdir(unzipfolder):
            if file.endswith(".png"):
                SELECTION_FACES_DATA = extract_face_images(os.path.join(unzipfolder,file),  (False, 0), 0.5)
                if len(SELECTION_FACES_DATA) < 1:
                    gr.Warning(f"No face found in {file}.")
                for f in SELECTION_FACES_DATA:
                    image = f[1]
                    images.append(image)
                    thumbs.append(util.convert_to_gradio(image))
        
        return thumbs


def on_fb_files_changed(inputfiles, progress=gr.Progress()) -> Tuple[List[Frame], Optional[gr.Image], Optional[gr.Slider], Optional[gr.Button]]:
    global thumbs, images, total_frames, current_video_fps

    if inputfiles is None or len(inputfiles) < 1:
        # files cleared: empty the frame and switch the frame tools off. A bare None here would
        # become the button's label ("None") and the slider's value.
        return thumbs, None, gr.Slider(value=1, maximum=2, info='0:00:00', interactive=False), gr.Button(interactive=False)
    
    progress(0, desc="Finding faces", )
    slider = None
    video_image = None
    cut_button = None
    for f in inputfiles:
        source_path = f.name
        if util.has_image_extension(source_path):
            slider = gr.Slider(interactive=False)
            video_image = gr.Image(interactive=False)
            cut_button = gr.Button(interactive=False)
            fek8.globals.source_path = source_path
            SELECTION_FACES_DATA = extract_face_images(fek8.globals.source_path,  (False, 0), 0.5)
            for f in SELECTION_FACES_DATA:
                image = f[1]
                images.append(image)
                thumbs.append(util.convert_to_gradio(image))
        elif util.is_video(source_path) or source_path.lower().endswith('gif'):
            total_frames = get_video_frame_total(source_path)
            current_video_fps = util.detect_fps(source_path)
            cut_button = gr.Button(interactive=True)
            video_image, slider = display_video_frame(source_path, 1, total_frames)

    return thumbs, video_image, slider, cut_button
    

def display_video_frame(filename: str, frame_num: int, total: int=0) -> Tuple[gr.Image, gr.Slider]:
    global current_video_fps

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
    # a range needs two frames or more (Gradio 6 refuses a slider from 1 to 1)
    if total > 1:
        return gr.Image(value=util.convert_to_gradio(current_frame), interactive=True), gr.Slider(info=timeinfo, minimum=1, maximum=total, interactive=True)  
    return gr.Image(value=util.convert_to_gradio(current_frame), interactive=True), gr.Slider(info=timeinfo, interactive=True)  


def on_face_selected(evt: gr.SelectData) -> None:
    global selected_face_index

    if evt is not None:
        selected_face_index = evt.index

def on_frame_num_fst_changed(inputfiles: List[gr.Files], frame_num: int) -> Frame:
    filename = inputfiles[0].name
    video_image, _ = display_video_frame(filename, frame_num, 0)
    return video_image


def on_cutfromframe_clicked(inputfiles: List[gr.Files], frame_num: int) -> List[Frame]:
    global thumbs

    filename = inputfiles[0].name
    SELECTION_FACES_DATA = extract_face_images(filename,  (True, frame_num), 0.5)
    for f in SELECTION_FACES_DATA:
        image = f[1]
        images.append(image)
        thumbs.append(util.convert_to_gradio(image))
    return thumbs


def on_remove_clicked() -> List[Frame]:
    global thumbs, images, selected_face_index

    if len(thumbs) > selected_face_index:
        f = thumbs.pop(selected_face_index)
        del f
        f = images.pop(selected_face_index)
        del f
    return thumbs

def on_clear_clicked() -> Tuple[List[Frame], None, None]:
    global thumbs, images

    thumbs.clear()
    images.clear()
    return thumbs, None, None


def on_update_clicked() -> Optional[str]:
    if len(images) < 1:
        gr.Warning("Add photos with a face first, then save the set.")
        return None

    imgnames = []
    for index,img in enumerate(images):
        filename = os.path.join(fek8.globals.output_path, f'{index}.png')
        cv2.imwrite(filename, img)
        imgnames.append(filename)

    finalzip = os.path.join(fek8.globals.output_path, 'faceset.fsz')        
    util.zip(imgnames, finalzip)
    return finalzip
