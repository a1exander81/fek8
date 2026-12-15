ui_restart_server = False

# Shown under the Start buttons. The full text is in the README, under "Use it responsibly".
CONSENT_NOTICE = ('<p class="fs-consent"><strong>Only use faces of people who have said yes.</strong> '
                  'Don\'t use results to deceive, impersonate, harass or embarrass anyone. '
                  'You are responsible for what you make and share.</p>')

SELECTION_FACES_DATA = None
ui_SELECTED_INPUT_FACE_INDEX = 0

ui_selected_enhancer = None
ui_upscale = None
ui_blend_ratio = None
ui_input_thumbs = []
ui_target_thumbs = []
ui_camera_frame = None
ui_selected_swap_model = None






# (function, outputs) pairs each tab registers; ui/main.py runs them when a page opens
ui_load_hooks = []
