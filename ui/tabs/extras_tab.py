import os
import gradio as gr
import shutil
import fek8.utilities as util
import fek8.util_ffmpeg as ffmpeg
import fek8.globals
from fek8.utilities import clean_dir

frame_filters_map = {
    "Colorize black and white (DeOldify artistic)" : {"colorizer" : {"subtype": "deoldify_artistic"}},
    "Colorize black and white (DeOldify stable)" : {"colorizer" : {"subtype": "deoldify_stable"}},
    "Remove background" : {"removebg" : {"subtype": ""}},
    "Stylize" : {"filter_generic" : {"subtype" : "stylize" }},
    "Detail enhance" : {"filter_generic" : {"subtype" : "detailenhance" }},
    "Pencil sketch" : {"filter_generic" : {"subtype" : "pencil" }},
    "Cartoon" : {"filter_generic" : {"subtype" : "cartoon" }},
    "C64 look" : {"filter_generic" : {"subtype" : "C64" }}
    }

frame_upscalers_map = {
    "ESRGAN 2x" : {"upscale" : {"subtype": "esrganx2"}},
    "ESRGAN 4x" : {"upscale" : {"subtype": "esrganx4"}},
    "LSDIR 4x" : {"upscale" : {"subtype": "lsdirx4"}}
}

def extras_tab():
    filternames = ["None"]
    for f in frame_filters_map.keys():
        filternames.append(f)
    upscalernames = ["None"]
    for f in frame_upscalers_map.keys():
        upscalernames.append(f)

    # Same layout as Photos & Video: the files are the stage, the tools sit in one panel beside it.
    with gr.Tab("Extras", elem_id="fs-tab-extras"):
        with gr.Row(elem_classes=["fs-workspace"], equal_height=False):
            with gr.Column(scale=3, elem_classes=["fs-stage"], min_width=480):
                files_to_process = gr.Files(label='Files to process', show_label=False, file_count="multiple", file_types=["image", "video"], elem_classes=["fs-drop", "fs-drop-extras"], height=110)
                extra_files_output = gr.Files(label='Finished files', file_count="multiple", elem_id="fs-extras-results")
                with gr.Row(elem_classes=["fs-tools"]):
                    gr.Button("Open output folder", size='sm', elem_classes=["fs-quiet"], min_width=140).click(fn=lambda: util.open_folder(fek8.globals.output_path))

            with gr.Column(scale=2, elem_classes=["fs-panel"], min_width=380):
                with gr.Group(elem_classes=["fs-section"]):
                    gr.Markdown("## Whole-frame effects", elem_classes=["fs-heading"])
                    filterselection = gr.Dropdown(filternames, value="None", label="Color or filter", interactive=True)
                    upscalerselection = gr.Dropdown(upscalernames, value="None", label="Upscaler", interactive=True)
                with gr.Column(elem_classes=["fs-action"]):
                    start_frame_process = gr.Button("Apply to files", variant='primary', elem_classes=["fs-start"])

                with gr.Accordion(label="Trim, join or extract video", open=False, elem_classes=["fs-more"]):
                    gr.HTML('<p class="fs-note">Re-encoding uses the video settings in Settings.</p>')
                    cut_start_time = gr.Slider(0, 1000000, value=0, label="Start frame", step=1.0, interactive=True)
                    cut_end_time = gr.Slider(1, 1000000, value=1, label="End frame", step=1.0, interactive=True)
                    extras_chk_encode = gr.Checkbox(label='Re-encode', info="Needed when joining videos with different codecs", value=False)
                    with gr.Row(elem_classes=["fs-tools"]):
                        start_cut_video = gr.Button("Trim", size='sm', elem_classes=["fs-quiet"], min_width=70)
                        start_join_videos = gr.Button("Join", size='sm', elem_classes=["fs-quiet"], min_width=70)
                        start_extract_frames = gr.Button("Extract frames", size='sm', elem_classes=["fs-quiet"], min_width=120)

                with gr.Accordion(label="Make a video or GIF", open=False, elem_classes=["fs-more"]):
                    extras_images_folder = gr.Textbox(label="Folder of images", placeholder="/path/to/folder", interactive=True)
                    extras_fps = gr.Slider(minimum=0, maximum=120, value=30, label="Frames per second", step=1.0, interactive=True)
                    extras_chk_creategif = gr.Checkbox(label='Make a GIF instead of a video', value=False)
                    with gr.Row(elem_classes=["fs-tools"]):
                        extras_create_video = gr.Button("Make from images", size='sm', elem_classes=["fs-quiet"], min_width=150)
                    extras_video_fps = gr.Slider(minimum=0, maximum=120, value=0, label="Frames per second for a GIF", info="0 keeps the GIF's own speed", step=1.0, interactive=True)
                    with gr.Row(elem_classes=["fs-tools"]):
                        extras_create_video_from_gif = gr.Button("Turn GIF into video", size='sm', elem_classes=["fs-quiet"], min_width=150)

                with gr.Accordion(label="Repair a video", open=False, elem_classes=["fs-more"]):
                    gr.HTML('<p class="fs-note">Rewrites a damaged video file with FFmpeg so it plays again.</p>')
                    with gr.Row(elem_classes=["fs-tools"]):
                        extras_repair_video = gr.Button("Repair", size='sm', elem_classes=["fs-quiet"], min_width=80)

    start_cut_video.click(fn=on_cut_video, inputs=[files_to_process, cut_start_time, cut_end_time, extras_chk_encode], outputs=[extra_files_output])
    start_extract_frames.click(fn=on_extras_extract_frames, inputs=[files_to_process], outputs=[extra_files_output])
    start_join_videos.click(fn=on_join_videos, inputs=[files_to_process, extras_chk_encode], outputs=[extra_files_output])
    extras_create_video.click(fn=on_extras_create_video, inputs=[files_to_process, extras_images_folder, extras_fps, extras_chk_creategif], outputs=[extra_files_output])
    extras_create_video_from_gif.click(fn=on_extras_create_video_from_gif, inputs=[files_to_process, extras_video_fps], outputs=[extra_files_output])
    extras_repair_video.click(fn=on_extras_repair_video, inputs=[files_to_process], outputs=[extra_files_output])
    start_frame_process.click(fn=on_frame_process, inputs=[files_to_process, filterselection, upscalerselection], outputs=[extra_files_output])


def on_cut_video(files, cut_start_frame, cut_end_frame, reencode):
    if files is None:
        return None
    
    resultfiles = []
    for tf in files:
        f = tf.name
        destfile = util.get_destfilename_from_path(f, fek8.globals.output_path, '_cut')
        ffmpeg.cut_video(f, destfile, cut_start_frame, cut_end_frame, reencode)
        if os.path.isfile(destfile):
            resultfiles.append(destfile)
        else:
            gr.Warning('Trimming failed. Try again with Re-encode on.')
    return resultfiles


def on_join_videos(files, chk_encode):
    if files is None:
        return None
    
    filenames = []
    for f in files:
        filenames.append(f.name)
    # a re-encoded clip uses the video format in Settings; a plain join keeps the clips' own
    ending = f'_join.{fek8.globals.CFG.output_video_format}' if chk_encode else '_join'
    destfile = util.get_destfilename_from_path(filenames[0], fek8.globals.output_path, ending)
    sorted_filenames = util.sort_filenames_ignore_path(filenames)        
    resultfiles = []
    if ffmpeg.join_videos(sorted_filenames, destfile, not chk_encode):
        resultfiles.append(destfile)
    elif chk_encode:
        gr.Warning('These videos could not be joined.')
    else:
        gr.Warning('Joining failed. Try again with Re-encode on.')
    return resultfiles

def on_extras_create_video_from_gif(files,fps):
    if files is None:
        return None
    
    resultfiles = []
    gifs = [f.name for f in files if util.has_extension(f.name, ['gif'])]
    if not gifs:
        gr.Warning('Add a GIF first.')
    used = set()
    for f in gifs:
        # GIFs from different folders can share a name; the Mac also treats a.gif and A.gif as the same file
        number, destfile = 1, None
        while destfile is None or destfile.lower() in used:
            ending = '_gif' if number == 1 else f'_gif_{number}'
            destfile = util.get_destfilename_from_path(f, fek8.globals.output_path, f'{ending}.{fek8.globals.CFG.output_video_format}')
            number += 1
        used.add(destfile.lower())
        if ffmpeg.create_video_from_gif(f, destfile, fps):
            resultfiles.append(destfile)
        else:
            gr.Warning(f'{os.path.basename(f)} could not be turned into a video.')
    return resultfiles


def on_extras_repair_video(files):
    if files is None:
        return None
    
    resultfiles = []
    for tf in files:
        f = tf.name
        destfile = util.get_destfilename_from_path(f, fek8.globals.output_path, '_repair')
        ffmpeg.repair_video(f, destfile)
        if os.path.isfile(destfile):
            resultfiles.append(destfile)
        else:
            gr.Warning('This video could not be repaired.')
    return resultfiles





def on_extras_create_video(files, images_path,fps, create_gif):
    if images_path is None:
        return None
    resultfiles = []
    if len(files) > 0 and util.is_video(files[0]) and create_gif:
        destfilename = files[0]
    else:                     
        util.sort_rename_frames(os.path.dirname(images_path))
        destfilename = os.path.join(fek8.globals.output_path, "img2video." + fek8.globals.CFG.output_video_format)
        ffmpeg.create_video('', destfilename, fps, images_path)
        if os.path.isfile(destfilename):
            resultfiles.append(destfilename)
        else:
            return None
    if create_gif:
        gifname = util.get_destfilename_from_path(destfilename, './output', '.gif')
        ffmpeg.create_gif_from_video(destfilename, gifname)
        if os.path.isfile(destfilename):
            resultfiles.append(gifname)
    return resultfiles
    

def on_extras_extract_frames(files):
    if files is None:
        return None
    
    # every frame of each video becomes a picture in output/<video name>_frames
    resultfiles = []
    for tf in files:
        f = tf.name
        if not util.is_video(f):
            continue
        if not ffmpeg.extract_frames(f, None, None, util.detect_fps(f)):
            gr.Warning(f'Frames could not be extracted from {os.path.basename(f)}.')
            continue
        name, _ = os.path.splitext(os.path.basename(f))
        resfolder = os.path.join(fek8.globals.output_path, name + '_frames')
        shutil.rmtree(resfolder, ignore_errors=True)
        shutil.move(util.get_temp_directory_path(f), resfolder)
        for file in sorted(os.listdir(resfolder)):
            outfile = os.path.join(resfolder, file)
            if os.path.isfile(outfile):
                resultfiles.append(outfile)
    return resultfiles


def on_frame_process(files, filterselection, upscaleselection):
    import pathlib
    from fek8.core import batch_process_with_options
    from fek8.ProcessEntry import ProcessEntry
    from fek8.ProcessOptions import ProcessOptions
    from ui.main import prepare_environment


    if files is None:
        return None

    if fek8.globals.CFG.clear_output:
        clean_dir(fek8.globals.output_path)
    prepare_environment()
    list_files_process : list[ProcessEntry] = []

    for tf in files:
        list_files_process.append(ProcessEntry(tf.name, 0,0, 0))

    processoroptions = {}
    filter = next((x for x in frame_filters_map.keys() if x == filterselection), None)
    if filter is not None:
        processoroptions.update(frame_filters_map[filter])
    filter = next((x for x in frame_upscalers_map.keys() if x == upscaleselection), None)
    if filter is not None:
        processoroptions.update(frame_upscalers_map[filter])
    options = ProcessOptions(None, processoroptions, 0,  0, "all", 0, None, None, 0, 128, False, False)
    batch_process_with_options(list_files_process, options, None)
    outdir = pathlib.Path(fek8.globals.output_path)
    outfiles = [str(item) for item in outdir.rglob("*") if item.is_file()]
    return outfiles


