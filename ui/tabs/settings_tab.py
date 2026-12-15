import shutil
import os
import gradio as gr
import fek8.globals
import ui.globals
import fek8.utilities as fek8_util
from fek8.utilities import clean_dir

available_themes = ["Default", "gradio/glass", "gradio/monochrome", "gradio/seafoam", "gradio/soft", "gstaff/xkcd", "freddyaboulton/dracula_revamped", "ysharma/steampunk"]
image_formats = ['jpg','png', 'webp']
video_formats = ['avi','mkv', 'mp4', 'webm']
video_codecs = ['libx264', 'libx265', 'libvpx-vp9']
providerlist = None

settings_controls = []

def settings_tab():
    from fek8.core import suggest_execution_providers
    global providerlist

    providerlist = suggest_execution_providers()
    codec_choices = video_codecs if fek8.globals.CFG.output_video_codec in video_codecs else video_codecs + [fek8.globals.CFG.output_video_codec]
    with gr.Tab("Settings", elem_id="fs-tab-settings"):
        with gr.Column(elem_classes=["fs-panel", "fs-settings"]):
            with gr.Group(elem_classes=["fs-section"]):
                gr.Markdown("## Output", elem_classes=["fs-heading"])
                output_template = gr.Textbox(label="File name", info="{file} is the original name, {time} the time. The extension is added for you.", lines=1, placeholder='{file}_{time}', value=fek8.globals.CFG.output_template)
                settings_controls.append(gr.Dropdown(image_formats, label="Photo format", value=fek8.globals.CFG.output_image_format, elem_id='output_image_format', interactive=True))
                settings_controls.append(gr.Dropdown(video_formats, label="Video format", value=fek8.globals.CFG.output_video_format, elem_id='output_video_format', interactive=True))
                settings_controls.append(gr.Dropdown(codec_choices, label="Video codec", info="libx264 plays everywhere", value=fek8.globals.CFG.output_video_codec, elem_id='output_video_codec', interactive=True))
                video_quality = gr.Slider(0, 100, value=fek8.globals.CFG.video_quality, label="Video quality (CRF)", info='Lower means better quality and bigger files. 14 is the default.', step=1.0, interactive=True)
                settings_controls.append(gr.Checkbox(label='Play finished videos in the browser', info="Re-encodes the result so the browser can play it", value=fek8.globals.CFG.output_show_video, elem_id='output_show_video', interactive=True))
                settings_controls.append(gr.Checkbox(label='Empty the output folder before each swap', value=fek8.globals.CFG.clear_output, elem_id='clear_output', interactive=True))

            with gr.Group(elem_classes=["fs-section"]):
                gr.Markdown("## Speed", elem_classes=["fs-heading"])
                settings_controls.append(gr.Dropdown(providerlist, label="Engine", info="coreml uses the Mac's Neural Engine and is the fastest here", value=fek8.globals.CFG.provider, elem_id='provider', interactive=True))
                max_threads = gr.Slider(1, 32, value=fek8.globals.CFG.max_threads, label="Frames at a time", info='Used when Quality is Custom; the presets choose their own. More is faster until the Mac runs out of memory', step=1.0, interactive=True)
                memory_limit = gr.Slider(0, 128, value=fek8.globals.CFG.memory_limit, label="Memory limit (GB)", info='0 means no limit', step=1.0, interactive=True)
                chk_det_size = gr.Checkbox(label="Find faces at full size", info="Off is faster but can miss small faces", value=True, elem_id='default_det_size', interactive=True)
                settings_controls.append(gr.Checkbox(label="Find faces on the CPU", info="Only if faces aren't found with the Neural Engine", value=fek8.globals.CFG.force_cpu, elem_id='force_cpu', interactive=True))

            with gr.Group(elem_classes=["fs-section"]):
                gr.Markdown("## Storage", elem_classes=["fs-heading"])
                settings_controls.append(gr.Checkbox(label="Keep temporary files in the Mac's temp folder", info="Off keeps them in fek8's temp folder", value=fek8.globals.CFG.use_os_temp_folder, elem_id='use_os_temp_folder', interactive=True))
                with gr.Row(elem_classes=["fs-tools"]):
                    button_clean_temp = gr.Button("Empty temp folder", size='sm', elem_classes=["fs-quiet"], min_width=140)

            with gr.Group(elem_classes=["fs-section"]):
                gr.Markdown("## Server", elem_classes=["fs-heading"])
                gr.HTML('<p class="fs-note">fek8 only opens on this Mac. Change these only if you know you need to. They apply after Restart fek8.</p>')
                input_server_name = gr.Textbox(label="Server name", lines=1, info="127.0.0.1 or empty keeps fek8 on this Mac. 0.0.0.0 lets other devices on your network open it, with a password that Terminal shows.", value=fek8.globals.CFG.server_name)
                input_server_port = gr.Number(label="Server port", precision=0, info="fek8 uses 7880. 0 lets the app pick a free port.", value=fek8.globals.CFG.server_port)

            with gr.Column(elem_classes=["fs-action"]):
                button_apply_settings = gr.Button("Save settings", variant='primary', elem_classes=["fs-start"])
                with gr.Row(elem_classes=["fs-tools"]):
                    button_apply_restart = gr.Button("Restart fek8", size='sm', elem_classes=["fs-quiet"], min_width=120)
            gr.HTML(fek8_util.create_version_html(), elem_id="fs-versions")

    chk_det_size.select(fn=on_option_changed)

    # Settings
    for s in settings_controls:
        s.select(fn=on_settings_changed)
    max_threads.input(fn=lambda a,b='max_threads':on_settings_changed_misc(a,b), inputs=[max_threads])
    memory_limit.input(fn=lambda a,b='memory_limit':on_settings_changed_misc(a,b), inputs=[memory_limit])
    video_quality.input(fn=lambda a,b='video_quality':on_settings_changed_misc(a,b), inputs=[video_quality])

    # button_clean_temp.click(fn=clean_temp, outputs=[bt_srcfiles, input_faces, target_faces, bt_destfiles])
    button_clean_temp.click(fn=clean_temp)

    button_apply_settings.click(apply_settings, inputs=[input_server_name, input_server_port, output_template])
    button_apply_restart.click(restart)


def on_option_changed(evt: gr.SelectData):
    attribname = evt.target.elem_id
    if isinstance(evt.target, gr.Checkbox):
        if hasattr(fek8.globals, attribname):
            setattr(fek8.globals, attribname, evt.selected)
            return
    elif isinstance(evt.target, gr.Dropdown):
        if hasattr(fek8.globals, attribname):
            setattr(fek8.globals, attribname, evt.value)
            return
    raise gr.Error(f'Unhandled Setting for {evt.target}')


def on_settings_changed_misc(new_val, attribname):
    if hasattr(fek8.globals.CFG, attribname):
        setattr(fek8.globals.CFG, attribname, new_val)
    else:
        print("Didn't find attrib!")
        


def on_settings_changed(evt: gr.SelectData):
    attribname = evt.target.elem_id
    if isinstance(evt.target, gr.Checkbox):
        if hasattr(fek8.globals.CFG, attribname):
            setattr(fek8.globals.CFG, attribname, evt.selected)
            return
    elif isinstance(evt.target, gr.Dropdown):
        if hasattr(fek8.globals.CFG, attribname):
            setattr(fek8.globals.CFG, attribname, evt.value)
            return
            
    raise gr.Error(f'Unhandled Setting for {evt.target}')

def clean_temp():
    from ui.main import prepare_environment
    
    ui.globals.ui_input_thumbs.clear()
    fek8.globals.INPUT_FACESETS.clear()
    fek8.globals.TARGET_FACES.clear()
    ui.globals.ui_target_thumbs = []
    if not fek8.globals.CFG.use_os_temp_folder:
        clean_dir(os.environ["TEMP"])
    prepare_environment()
    gr.Info('Temp folder emptied')
    return None,None,None,None


def apply_settings(input_server_name, input_server_port, output_template):
    from ui.main import show_msg

    fek8.globals.CFG.server_name = input_server_name
    fek8.globals.CFG.server_port = input_server_port
    fek8.globals.CFG.output_template = output_template
    fek8.globals.CFG.save()
    show_msg('Settings saved')


def restart():
    ui.globals.ui_restart_server = True
