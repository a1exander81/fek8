import os
import secrets
import time
import gradio as gr
from starlette.middleware import Middleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
import fek8.globals
import fek8.metadata
import fek8.utilities as util
import ui.globals as uii

from ui.tabs.swap_tab import swap_tab
from ui.tabs.livecam_tab import livecam_tab
from ui.tabs.facemgr_tab import facemgr_tab
from ui.tabs.extras_tab import extras_tab
from ui.tabs.settings_tab import settings_tab

fek8.globals.keep_fps = None
fek8.globals.keep_frames = None
fek8.globals.skip_audio = None
fek8.globals.use_batch = None


def prepare_environment():
    fek8.globals.output_path = os.path.abspath(os.path.join(os.getcwd(), "output"))
    os.makedirs(fek8.globals.output_path, exist_ok=True)
    if not fek8.globals.CFG.use_os_temp_folder:
        os.environ["TEMP"] = os.environ["TMP"] = os.path.abspath(os.path.join(os.getcwd(), "temp"))
    os.makedirs(os.environ["TEMP"], exist_ok=True)
    os.environ["GRADIO_TEMP_DIR"] = os.environ["TEMP"]
    os.environ['GRADIO_ANALYTICS_ENABLED'] = '0'

# server names that keep fek8 on this Mac
LOCAL_SERVER_NAMES = ('127.0.0.1', 'localhost')


def network_guard(server_name):
    """launch() arguments that stop other websites and other devices from using fek8.

    On this Mac only: answer only requests addressed to 127.0.0.1 or localhost, so a website can't
    reach fek8 by pointing a name of its own at 127.0.0.1 (DNS rebinding).
    Open to the network: ask for a password, or anyone on the same Wi-Fi could use fek8 and see
    what it makes. The password is server_password in config.yaml, or a new one each start."""
    if (server_name or os.environ.get('GRADIO_SERVER_NAME') or '127.0.0.1') in LOCAL_SERVER_NAMES:
        return dict(app_kwargs={'middleware': [Middleware(TrustedHostMiddleware, allowed_hosts=list(LOCAL_SERVER_NAMES))]})
    password = fek8.globals.CFG.server_password or secrets.token_urlsafe(9)
    print(f'\nfek8 is open to other devices on your network (Server name {server_name}).\n'
          f'Sign in with  user: fek8   password: {password}\n', flush=True)
    return dict(auth=('fek8', password), auth_message='fek8 is open to your network, so it asks for a password. It is shown in Terminal where fek8 runs.')


# fek8's look: ui/theme/fek8.css and ui/theme/fek8.js (dark mode plus the before/after divider)
THEME_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "theme")
FORCE_DARK = "() => { document.body.classList.add('dark'); }"
# the disguise: glasses, false nose and moustache — "fake it"
BRAND_MARK = ('<svg viewBox="170 169 860 860" aria-hidden="true">'
              '<path class="m1" d="M600 248C672 248 708 284 708 326C708 362 682 378 668 404C650 440 640 482 632 522L600 566L568 522C560 482 550 440 532 404C518 378 492 362 492 326C492 284 528 248 600 248Z"/>'
              '<circle class="m2" cx="396" cy="582" r="155"/><circle class="m2" cx="804" cy="582" r="155"/>'
              '<path class="m1" d="M600 796C566 774 522 768 482 784C432 804 398 852 346 852C326 852 314 836 310 814C300 852 308 888 344 916C392 954 500 960 600 902C700 960 808 954 856 916C892 888 900 852 890 814C886 836 874 852 854 852C802 852 768 804 718 784C678 768 634 774 600 796Z"/></svg>')


def theme_file(name, fallback=""):
    try:
        with open(os.path.join(THEME_DIR, name), encoding="utf-8") as f:
            return f.read()
    except OSError:
        return fallback


def run():
    from fek8.core import decode_execution_providers, set_display_ui

    prepare_environment()

    set_display_ui(show_msg)
    if fek8.globals.CFG.provider == "cuda" and util.has_cuda_device() == False:
       fek8.globals.CFG.provider = "cpu"

    fek8.globals.execution_providers = decode_execution_providers([fek8.globals.CFG.provider])
    gputype = util.get_device()
    if gputype == 'cuda':
        util.print_cuda_info()
        
    print(f'Using provider {fek8.globals.execution_providers} - Device:{gputype}')
    
    run_server = True
    uii.ui_restart_server = False
    mycss = """
        span {color: var(--block-info-text-color)}
        #fixedheight {
            max-height: 238.4px;
            overflow-y: auto !important;
        }
        .image-container.svelte-1l6wqyv {height: 100%}

    """

    while run_server:
        server_name = fek8.globals.CFG.server_name
        if server_name is None or len(server_name) < 1:
            server_name = None
        server_port = fek8.globals.CFG.server_port
        if server_port <= 0:
            server_port = None
        uii.ui_load_hooks.clear()
        # Gradio 6 takes the theme, css and js in launch() (below)
        theme = gr.themes.Base(font=[gr.themes.Font('-apple-system'), gr.themes.Font('BlinkMacSystemFont'), 'sans-serif'], font_mono=[gr.themes.Font('ui-monospace'), gr.themes.Font('Menlo'), 'monospace'])
        with gr.Blocks(title='fek8', delete_cache=(60, 86400), fill_width=True) as ui:
            with gr.Row(elem_id="fs-topbar"):
                    gr.HTML(f'<h1 class="fs-brand">{BRAND_MARK}<span>fek8</span></h1>')
                    gr.HTML('<span class="fs-local"><svg viewBox="0 0 24 24" aria-hidden="true"><rect x="5" y="10.5" width="14" height="9.5" rx="2.5"/><path d="M8.5 10.5V8a3.5 3.5 0 0 1 7 0v2.5"/></svg>Runs on this Mac</span>', elem_id="versions")
            swap_tab()
            livecam_tab()
            facemgr_tab()
            extras_tab()
            settings_tab()
            # a newly opened page shows the shared workspace (faces, targets, face-set draft)
            for fn, outputs in uii.ui_load_hooks:
                ui.load(fn=fn, outputs=outputs, show_progress='hidden')
        launch_browser = fek8.globals.CFG.launch_browser

        uii.ui_restart_server = False
        try:
            # fek8 stays on this Mac: never a public share link
            ui.queue().launch(inbrowser=launch_browser, server_name=server_name, server_port=server_port, share=False, favicon_path=os.path.join(THEME_DIR, 'favicon.svg'), prevent_thread_lock=True, show_error=True,
                               theme=theme, css=mycss + theme_file('fek8.css'), js=theme_file('fek8.js', FORCE_DARK), **network_guard(server_name))
        except Exception as e:
            print(f'Exception {e} when launching Gradio Server!')
            uii.ui_restart_server = True
            run_server = False
        try:
            while uii.ui_restart_server == False:
                time.sleep(1.0)

        except (KeyboardInterrupt, OSError):
            print("Keyboard interruption in main thread... closing server.")
            run_server = False
        ui.close()

def show_msg(msg: str):
    from ui.tabs import swap_tab
    # during a swap the progress bar already says what is happening; only failures pop up
    if swap_tab.is_processing:
        if msg.strip().lower().startswith('failed'):
            gr.Warning(msg.strip())
        return
    gr.Info(msg)

