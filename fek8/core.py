#!/usr/bin/env python3

import os
import sys
import shutil
# single thread doubles cuda performance - needs to be set before torch import
if any(arg.startswith('--execution-provider') for arg in sys.argv):
    os.environ['OMP_NUM_THREADS'] = '1'

import warnings
from typing import List
import platform
import signal
import torch
import onnxruntime
import pathlib
import argparse
import threading

from contextlib import contextmanager
from time import monotonic, time

import psutil

import fek8.globals
import fek8.metadata
import fek8.utilities as util
import fek8.util_ffmpeg as ffmpeg
import ui.main as main
from settings import Settings
from fek8.face_util import extract_face_images
from fek8.ProcessEntry import ProcessEntry
from fek8.ProcessMgr import ProcessMgr
from fek8.ProcessOptions import ProcessOptions
from fek8.capturer import get_video_frame_total, release_video
from fek8.model_check import ModelCheckError


clip_text = None

call_display_ui = None

process_mgr = None

# Loading the models takes most of the time of a single photo, so they stay loaded between runs and are
# freed once nothing has used them for this many seconds.
MODELS_IDLE_SECONDS = 300
_models_lock = threading.RLock()
_models_users = 0
_models_last_used = 0.0
_models_timer = None


if 'ROCMExecutionProvider' in fek8.globals.execution_providers:
    del torch

warnings.filterwarnings('ignore', category=FutureWarning, module='insightface')
warnings.filterwarnings('ignore', category=UserWarning, module='torchvision')



# where missing models are downloaded from (only used when a model file is not in ./models yet)
# pinned to one commit, so the files can't change under fek8; fek8/model_check.py holds their checksums
MODEL_SOURCE = 'https://huggingface.co/CountFloyd/deepfake/resolve/ee7d0fe0c284700192ff11e14ecdab5b40185204/'

def parse_args() -> None:
    signal.signal(signal.SIGINT, lambda signal_number, frame: destroy())
    fek8.globals.headless = False

    program = argparse.ArgumentParser(formatter_class=lambda prog: argparse.HelpFormatter(prog, max_help_position=100))
    program.add_argument('--server_share', help='Public server', dest='server_share', action='store_true', default=False)
    program.add_argument('--cuda_device_id', help='Index of the cuda gpu to use', dest='cuda_device_id', type=int, default=0)
    fek8.globals.startup_args = program.parse_args()
    # Always enable all processors when using GUI
    fek8.globals.frame_processors = ['swapper', 'enhancer']


def encode_execution_providers(execution_providers: List[str]) -> List[str]:
    return [execution_provider.replace('ExecutionProvider', '').lower() for execution_provider in execution_providers]


def decode_execution_providers(execution_providers: List[str]) -> List[str]:
    list_providers = [provider for provider, encoded_execution_provider in zip(onnxruntime.get_available_providers(), encode_execution_providers(onnxruntime.get_available_providers()))
            if any(execution_provider in encoded_execution_provider for execution_provider in execution_providers)]
    
    try:
        for i in range(len(list_providers)):
            if list_providers[i] == 'CUDAExecutionProvider':
                list_providers[i] = ('CUDAExecutionProvider', {'device_id': fek8.globals.cuda_device_id})
                torch.cuda.set_device(fek8.globals.cuda_device_id)
                break
    except:
        pass

    return list_providers
    


def suggest_max_memory() -> int:
    if platform.system().lower() == 'darwin':
        return 4
    return 16


def suggest_execution_providers() -> List[str]:
    return encode_execution_providers(onnxruntime.get_available_providers())


def suggest_execution_threads() -> int:
    if 'DmlExecutionProvider' in fek8.globals.execution_providers:
        return 1
    if 'ROCMExecutionProvider' in fek8.globals.execution_providers:
        return 1
    return 8


def limit_resources() -> None:
    # limit memory usage
    if fek8.globals.max_memory:
        memory = fek8.globals.max_memory * 1024 ** 3
        if platform.system().lower() == 'darwin':
            memory = fek8.globals.max_memory * 1024 ** 6
        if platform.system().lower() == 'windows':
            import ctypes
            kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
            kernel32.SetProcessWorkingSetSize(-1, ctypes.c_size_t(memory), ctypes.c_size_t(memory))
        else:
            import resource
            resource.setrlimit(resource.RLIMIT_DATA, (memory, memory))



@contextmanager
def models_in_use():
    """Hold this while running models, so the idle timer can't free them halfway."""
    global _models_users, _models_last_used

    with _models_lock:
        _models_users += 1
    try:
        yield
    finally:
        with _models_lock:
            _models_users -= 1
            _models_last_used = monotonic()
            if _models_timer is None:
                _start_models_timer(MODELS_IDLE_SECONDS)


def _start_models_timer(seconds) -> None:
    global _models_timer

    _models_timer = threading.Timer(seconds, _free_idle_models)
    _models_timer.daemon = True
    _models_timer.start()


def _free_idle_models() -> None:
    global _models_timer

    with _models_lock:
        _models_timer = None
        if process_mgr is None:
            return
        left = MODELS_IDLE_SECONDS - (monotonic() - _models_last_used)
        if _models_users > 0:
            _start_models_timer(MODELS_IDLE_SECONDS)
        elif left > 0:
            _start_models_timer(left)
        else:
            release_resources()


def start_new_run(progress) -> None:
    """A fresh ProcessMgr, so nothing of the last run leaks into this one, that takes over its loaded
    models. initialize() then frees the ones this run doesn't need."""
    global process_mgr

    with _models_lock:
        new_mgr = ProcessMgr(progress)
        if process_mgr is not None:
            process_mgr.close_writers()
            new_mgr.processors = process_mgr.processors
        process_mgr = new_mgr


def release_resources() -> None:
    import gc
    global process_mgr

    with _models_lock:
        if process_mgr is not None:
            process_mgr.release_resources()
            process_mgr = None

    gc.collect()
    # if 'CUDAExecutionProvider' in fek8.globals.execution_providers and torch.cuda.is_available():
    #     with torch.cuda.device('cuda'):
    #         torch.cuda.empty_cache()
    #         torch.cuda.ipc_collect()


def pre_check() -> bool:
    if sys.version_info < (3, 9):
        update_status('Python version is not supported - please upgrade to 3.9 or higher.')
        return False
    
    util.remove_coreml_copies_on_exit()
    freed = util.remove_left_over_coreml_copies()
    if freed >= 1048576:
        print(f'Removed {freed / 1073741824:.1f} GB of compiled model copies left in the temp folder by earlier runs', flush=True)

    try:
        download_directory_path = util.resolve_relative_path('../models')
        util.conditional_download(download_directory_path, [MODEL_SOURCE + 'inswapper_128.onnx'])
        util.conditional_download(download_directory_path, [MODEL_SOURCE + 'reswapper_128.onnx'])
        util.conditional_download(download_directory_path, [MODEL_SOURCE + 'reswapper_256.onnx'])
        util.conditional_download(download_directory_path, [MODEL_SOURCE + 'GFPGANv1.4.onnx'])
        util.conditional_download(download_directory_path, ['https://github.com/csxmli2016/DMDNet/releases/download/v1/DMDNet.pth'])
        util.conditional_download(download_directory_path, [MODEL_SOURCE + 'GPEN-BFR-512.onnx'])
        util.conditional_download(download_directory_path, [MODEL_SOURCE + 'restoreformer_plus_plus.onnx'])
        util.conditional_download(download_directory_path, [MODEL_SOURCE + 'xseg.onnx'])
        download_directory_path = util.resolve_relative_path('../models/CLIP')
        util.conditional_download(download_directory_path, [MODEL_SOURCE + 'rd64-uni-refined.pth'])
        download_directory_path = util.resolve_relative_path('../models/CodeFormer')
        util.conditional_download(download_directory_path, [MODEL_SOURCE + 'CodeFormerv0.1.onnx'])
        download_directory_path = util.resolve_relative_path('../models/Frame')
        util.conditional_download(download_directory_path, [MODEL_SOURCE + 'deoldify_artistic.onnx'])
        util.conditional_download(download_directory_path, [MODEL_SOURCE + 'deoldify_stable.onnx'])
        util.conditional_download(download_directory_path, [MODEL_SOURCE + 'isnet-general-use.onnx'])
        util.conditional_download(download_directory_path, [MODEL_SOURCE + 'real_esrgan_x4.onnx'])
        util.conditional_download(download_directory_path, [MODEL_SOURCE + 'real_esrgan_x2.onnx'])
        util.conditional_download(download_directory_path, [MODEL_SOURCE + 'lsdir_x4.onnx'])
    except ModelCheckError as e:
        update_status(str(e))
        return False

    if not shutil.which('ffmpeg'):
       update_status('ffmpeg is not installed.')
    return True

def set_display_ui(function):
    global call_display_ui

    call_display_ui = function


def set_progress(stage: str, **values) -> None:
    """Tell the app's progress bar what is happening now. A new stage restarts the frame count."""
    import time as _time
    fek8.globals.progress_state.update(stage=stage, done=0, total=0, rate=None, window=None, last_frame_at=None, stage_started=_time.time())
    fek8.globals.progress_state.update(values)


def record_failure(filename: str, problem: str) -> None:
    """Remember a file that did not come out right, so the app doesn't report it as done."""
    fek8.globals.progress_state.setdefault('failed', []).append((os.path.basename(filename), problem))


def has_output(path: str) -> bool:
    return os.path.isfile(path) and os.path.getsize(path) > 0


def update_status(message: str) -> None:
    global call_display_ui

    print(message)
    if call_display_ui is not None:
        call_display_ui(message)




def start() -> None:
    if fek8.globals.headless:
        print('Headless mode currently unsupported - starting UI!')
        # faces = extract_face_images(fek8.globals.source_path,  (False, 0))
        # fek8.globals.INPUT_FACES.append(faces[fek8.globals.source_face_index])
        # faces = extract_face_images(fek8.globals.target_path,  (False, util.has_image_extension(fek8.globals.target_path)))
        # fek8.globals.TARGET_FACES.append(faces[fek8.globals.target_face_index])
        # if 'face_enhancer' in fek8.globals.frame_processors:
        #     fek8.globals.selected_enhancer = 'GFPGAN'
       
    batch_process_regular(None, False, None)


def get_processing_plugins(masking_engine):
    processors = {  "swapper": {}}
    if masking_engine is not None:
        processors.update({masking_engine: {}})
    
    if fek8.globals.selected_enhancer == 'GFPGAN':
        processors.update({"gfpgan": {}})
    elif fek8.globals.selected_enhancer == 'Codeformer':
        processors.update({"codeformer": {}})
    elif fek8.globals.selected_enhancer == 'DMDNet':
        processors.update({"dmdnet": {}})
    elif fek8.globals.selected_enhancer == 'GPEN':
        processors.update({"gpen": {}})
    elif fek8.globals.selected_enhancer == 'Restoreformer++':
        processors.update({"restoreformer++": {}})
    return processors


def live_swap(frame, options, input_faces=None):
    """Swap one frame. input_faces defaults to the current face list; the Live Cam passes its own
    snapshot, so a face removed mid-frame can't shift the list under it."""
    global process_mgr

    if frame is None:
        return frame

    with models_in_use():
        with _models_lock:
            if process_mgr is None:
                process_mgr = ProcessMgr(None)
            mgr = process_mgr

        faces = fek8.globals.INPUT_FACESETS if input_faces is None else input_faces
        mgr.initialize(faces, fek8.globals.TARGET_FACES, options)
        newframe = mgr.process_frame(frame, alone=True)
    if newframe is None:
        return frame
    return newframe


def batch_process_regular(swap_model, output_method, files:list[ProcessEntry], masking_engine:str, new_clip_text:str, use_new_method, imagemask, restore_original_mouth, num_swap_steps, progress, selected_index = 0) -> None:
    global clip_text

    limit_resources()
    mask = imagemask["layers"][0] if imagemask is not None else None
    if len(fek8.globals.INPUT_FACESETS) <= selected_index:
        selected_index = 0
    options = ProcessOptions(swap_model, get_processing_plugins(masking_engine), fek8.globals.distance_threshold, fek8.globals.blend_ratio,
                              fek8.globals.swap_mode, selected_index, new_clip_text, mask, num_swap_steps,
                              fek8.globals.subsample_size, False, restore_original_mouth)
    run_with_models(options, progress, output_method, files, use_new_method)

def batch_process_with_options(files:list[ProcessEntry], options, progress):
    global clip_text

    limit_resources()
    fek8.globals.keep_frames = False
    fek8.globals.wait_after_extraction = False
    fek8.globals.skip_audio = False
    run_with_models(options, progress, "Files", files, True)


def run_with_models(options, progress, output_method, files, use_new_method) -> None:
    with models_in_use():
        try:
            start_new_run(progress)
            process_mgr.initialize(fek8.globals.INPUT_FACESETS, fek8.globals.TARGET_FACES, options)
            batch_process(output_method, files, use_new_method)
        except BaseException:
            # don't build the next run on models that may have caused this
            release_resources()
            raise



def batch_process(output_method, files:list[ProcessEntry], use_new_method) -> None:
    global clip_text, process_mgr

    fek8.globals.processing = True

    # limit threads for some providers
    max_threads = suggest_execution_threads()
    if max_threads == 1:
        fek8.globals.execution_threads = 1

    imagefiles:list[ProcessEntry] = []
    videofiles:list[ProcessEntry] = []
           
    update_status('Sorting videos/images')


    for index, f in enumerate(files):
        fullname = f.filename
        if util.has_image_extension(fullname):
            destination = util.get_destfilename_from_path(fullname, fek8.globals.output_path, f'.{fek8.globals.CFG.output_image_format}')
            destination = util.replace_template(destination, index=index)
            pathlib.Path(os.path.dirname(destination)).mkdir(parents=True, exist_ok=True)
            f.finalname = destination
            imagefiles.append(f)

        elif util.is_video(fullname) or util.has_extension(fullname, ['gif']):
            destination = util.get_destfilename_from_path(fullname, fek8.globals.output_path, f'__temp.{fek8.globals.CFG.output_video_format}')
            f.finalname = destination
            videofiles.append(f)



    if(len(imagefiles) > 0):
        update_status('Processing image(s)')
        origimages = []
        fakeimages = []
        set_progress('Swapping photos', unit='photos', file='', file_index=0, file_count=0)
        for f in imagefiles:
            origimages.append(f.filename)
            fakeimages.append(f.finalname)

        process_mgr.run_batch(origimages, fakeimages, fek8.globals.execution_threads)
        if fek8.globals.processing:
            for f in imagefiles:
                if not has_output(f.finalname):
                    record_failure(f.filename, 'not saved')
        origimages.clear()
        fakeimages.clear()

    if(len(videofiles) > 0):
        for index,v in enumerate(videofiles):
            if not fek8.globals.processing:
                end_processing('Processing stopped!')
                return
            fps = v.fps if v.fps > 0 else util.detect_fps(v.filename)
            if v.endframe == 0:
                v.endframe = get_video_frame_total(v.filename)

            is_streaming_only = output_method == "Virtual Camera"
            set_progress('Swapping', unit='frames', file=os.path.basename(v.filename), file_index=index + 1, file_count=len(videofiles))
            if is_streaming_only == False:
                update_status(f'Creating {os.path.basename(v.finalname)} with {fps} FPS...')

            start_processing = time()
            if is_streaming_only == False and fek8.globals.keep_frames or not use_new_method:
                util.create_temp(v.filename)
                update_status('Extracting frames...')
                set_progress('Extracting frames from', unit='frames', file=os.path.basename(v.filename), file_index=index + 1, file_count=len(videofiles))
                extracted = ffmpeg.extract_frames(v.filename,v.startframe,v.endframe, fps)
                if not fek8.globals.processing:
                    end_processing('Processing stopped!')
                    return

                temp_frame_paths = util.get_temp_frame_paths(v.filename)
                if not extracted or not temp_frame_paths:
                    record_failure(v.filename, 'the frames could not be read')
                    if temp_frame_paths and not fek8.globals.keep_frames:
                        util.delete_temp_frames(temp_frame_paths[0])
                    continue
                set_progress('Swapping', unit='frames', file=os.path.basename(v.filename), file_index=index + 1, file_count=len(videofiles))
                process_mgr.run_batch(temp_frame_paths, temp_frame_paths, fek8.globals.execution_threads, follow=True)
                if not fek8.globals.processing:
                    end_processing('Processing stopped!')
                    return
                if fek8.globals.wait_after_extraction:
                    extract_path = os.path.dirname(temp_frame_paths[0])
                    util.open_folder(extract_path)
                    input("Press any key to continue...")
                    print("Resorting frames to create video")
                    util.sort_rename_frames(extract_path)                                    
                
                set_progress('Making the video from', unit='frames', file=os.path.basename(v.filename), file_index=index + 1, file_count=len(videofiles))
                made = ffmpeg.create_video(v.filename, v.finalname, fps)
                if not fek8.globals.keep_frames:
                    util.delete_temp_frames(temp_frame_paths[0])
                if not made:
                    # FFmpeg failed: whatever it left behind is unusable, so drop it and move on to the next file
                    record_failure(v.filename, 'the video could not be made')
                    if os.path.isfile(v.finalname):
                        os.remove(v.finalname)
                    continue
            else:
                if util.has_extension(v.filename, ['gif']):
                    skip_audio = True
                else:
                    skip_audio = fek8.globals.skip_audio
                process_mgr.run_batch_inmem(output_method, v.filename, v.finalname, v.startframe, v.endframe, fps,fek8.globals.execution_threads)
                if process_mgr.write_error is not None:
                    # the encoder failed: what was written is unusable, so drop it and move on to the next file
                    record_failure(v.filename, 'the video could not be written')
                    if os.path.isfile(v.finalname):
                        os.remove(v.finalname)
                    continue
                
            if not fek8.globals.processing:
                # a stopped swap leaves a half-written video; don't leave it in the output folder
                if os.path.isfile(v.finalname):
                    os.remove(v.finalname)
                end_processing('Processing stopped!')
                return
            
            video_file_name = v.finalname
            if os.path.isfile(video_file_name):
                destination = ''
                if util.has_extension(v.filename, ['gif']):
                    gifname = util.get_destfilename_from_path(v.filename, fek8.globals.output_path, '.gif')
                    destination = util.replace_template(gifname, index=index)
                    pathlib.Path(os.path.dirname(destination)).mkdir(parents=True, exist_ok=True)

                    update_status('Creating final GIF')
                    set_progress('Making the GIF for', unit='frames', file=os.path.basename(v.filename), file_index=index + 1, file_count=len(videofiles))
                    ffmpeg.create_gif_from_video(video_file_name, destination)
                    if has_output(destination):
                        os.remove(video_file_name)
                    else:
                        # keep the swapped clip rather than lose it: saved, but as a video
                        if os.path.isfile(destination):
                            os.remove(destination)
                        destination = util.replace_template(video_file_name, index=index)
                        shutil.move(video_file_name, destination)
                        record_failure(v.filename, 'saved as a video, not a GIF')
                else:
                    skip_audio = fek8.globals.skip_audio
                    destination = util.replace_template(video_file_name, index=index)
                    pathlib.Path(os.path.dirname(destination)).mkdir(parents=True, exist_ok=True)

                    if not skip_audio:
                        set_progress('Adding the sound back to', unit='frames', file=os.path.basename(v.filename), file_index=index + 1, file_count=len(videofiles))
                        if ffmpeg.restore_audio(video_file_name, v.filename, v.startframe, v.endframe, destination) and has_output(destination):
                            os.remove(video_file_name)
                        else:
                            # keep the swapped video rather than lose it: saved, but silent
                            if os.path.isfile(destination):
                                os.remove(destination)
                            shutil.move(video_file_name, destination)
                            record_failure(v.filename, 'saved without sound')
                    else:
                        shutil.move(video_file_name, destination)

            elif is_streaming_only == False:
                update_status(f'Failed processing {os.path.basename(v.finalname)}!')
                if not any(name == os.path.basename(v.filename) for name, _ in fek8.globals.progress_state.get('failed', [])):
                    record_failure(v.filename, 'not saved')
            elapsed_time = time() - start_processing
            average_fps = (v.endframe - v.startframe) / elapsed_time
            update_status(f'\nProcessing {os.path.basename(destination)} took {elapsed_time:.2f} secs, {average_fps:.2f} frames/s')
    end_processing('Finished')


def end_processing(msg:str):
    update_status(msg)
    fek8.globals.target_folder_path = None
    if psutil.virtual_memory().total < 15 * 2**30:
        # Macs under 16 GB need the memory back at once
        release_resources()
    elif process_mgr is not None:
        process_mgr.close_writers()


def destroy() -> None:
    if fek8.globals.target_path:
        util.clean_temp(fek8.globals.target_path)
    release_resources()        
    sys.exit()


def run() -> None:
    parse_args()
    if not pre_check():
        return
    fek8.globals.CFG = Settings('config.yaml')
    fek8.globals.cuda_device_id = fek8.globals.startup_args.cuda_device_id
    fek8.globals.execution_threads = fek8.globals.CFG.max_threads
    fek8.globals.video_encoder = fek8.globals.CFG.output_video_codec
    fek8.globals.video_quality = fek8.globals.CFG.video_quality
    fek8.globals.max_memory = fek8.globals.CFG.memory_limit if fek8.globals.CFG.memory_limit > 0 else None
    if fek8.globals.startup_args.server_share:
        fek8.globals.CFG.server_share = True
    main.run()
