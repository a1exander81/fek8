
import os
import subprocess
import cv2
import fek8.globals
import fek8.utilities as util

from typing import List, Any

def run_ffmpeg(args: List[str]) -> bool:
    commands = ['ffmpeg', '-hide_banner', '-hwaccel', 'auto', '-y', '-loglevel', fek8.globals.log_level]
    commands.extend(args)
    print ("Running ffmpeg")
    try:
        subprocess.check_output(commands, stderr=subprocess.STDOUT)
        return True
    except Exception as e:
        print("Running ffmpeg failed! Commandline:")
        print (" ".join(commands))
    return False



def cut_video(original_video: str, cut_video: str, start_frame: int, end_frame: int, reencode: bool):
    fps = util.detect_fps(original_video)
    start_time = start_frame / fps
    num_frames = end_frame - start_frame

    if reencode:
        run_ffmpeg(['-ss',  format(start_time, ".2f"), '-i', original_video] + video_settings() + ['-c:a', 'aac', '-frames:v', str(num_frames), cut_video])
    else:
        run_ffmpeg(['-ss',  format(start_time, ".2f"), '-i', original_video,  '-frames:v', str(num_frames), '-c:v' ,'copy','-c:a' ,'copy', cut_video])

def video_settings() -> List[str]:
    """The codec and quality chosen in Settings, as they are now: the copies in fek8.globals are only
    refreshed when a swap starts."""
    return ['-c:v', fek8.globals.CFG.output_video_codec, '-crf', str(fek8.globals.CFG.video_quality)]


def has_sound(video: str) -> bool:
    """Raises if the file can't be checked, so a clip never loses its sound without a word."""
    out = subprocess.check_output(['ffprobe', '-v', 'error', '-select_streams', 'a', '-show_entries', 'stream=index', '-of', 'csv=p=0', video])
    return len(out.strip()) > 0


def shown_size(video: str) -> tuple:
    """Width and height as a player shows them: some cameras store pixels that aren't square."""
    cap = cv2.VideoCapture(video)
    width, height = cap.get(cv2.CAP_PROP_FRAME_WIDTH), cap.get(cv2.CAP_PROP_FRAME_HEIGHT)
    num, den = cap.get(cv2.CAP_PROP_SAR_NUM), cap.get(cv2.CAP_PROP_SAR_DEN)
    sideways = int(cap.get(cv2.CAP_PROP_ORIENTATION_META)) % 180 != 0
    cap.release()
    if num > 0 and den > 0:
        # OpenCV turns the frame upright but not the pixel shape
        width *= den / num if sideways else num / den
    return max(2, round(width / 2) * 2), max(2, int(height) // 2 * 2)


def join_videos(videos: List[str], dest_filename: str, simple: bool) -> bool:
    if simple:
        txtfilename = util.resolve_relative_path('../temp')
        os.makedirs(txtfilename, exist_ok=True)
        txtfilename = os.path.join(txtfilename, 'joinvids.txt')
        with open(txtfilename, "w", encoding="utf-8") as f:
            for v in videos:
                # quoted, so names with spaces work; a quote inside the name is closed, escaped and reopened
                v = v.replace('\\', '/').replace("'", "'\\''")
                f.write(f"file '{v}'\n")
        return run_ffmpeg(['-f', 'concat', '-safe', '0', '-i', txtfilename, '-c', 'copy', dest_filename])

    # Re-encode: ffmpeg only joins clips of the same shape, so every clip is fitted into the first one's
    # size (black bars, never stretched) and frame rate. A clip without sound gets silence.
    width, height = shown_size(videos[0])
    fps = util.detect_fps(videos[0]) or 25.0
    try:
        sound = [has_sound(v) for v in videos]
    except (OSError, subprocess.CalledProcessError) as e:
        print(f'Could not check the clips for sound: {e}')
        return False
    inputs, chains, pads = [], [], ''
    for i, v in enumerate(videos):
        inputs.extend(['-i', v])
        chains.append(f'[{i}:v:0]scale=iw*sar:ih,setsar=1,scale={width}:{height}:force_original_aspect_ratio=decrease,'
                      f'pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps={fps},format=yuv420p[v{i}]')
        pads += f'[v{i}]'
        if any(sound):
            if sound[i]:
                chains.append(f'[{i}:a:0]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo[a{i}]')
            else:
                # concat fills the rest of the clip with silence itself, except for the last one, which may end early
                chains.append(f'anullsrc=r=48000:cl=stereo,atrim=duration=0.1,aformat=sample_fmts=fltp[a{i}]')
            pads += f'[a{i}]'
    maps = ['-map', '[outv]']
    if any(sound):
        chains.append(f'{pads}concat=n={len(videos)}:v=1:a=1[outv][outa]')
        maps += ['-map', '[outa]']
    else:
        chains.append(f'{pads}concat=n={len(videos)}:v=1:a=0[outv]')
    return run_ffmpeg(inputs + ['-filter_complex', ';'.join(chains)] + maps + video_settings() + [dest_filename])


def extract_frames(target_path : str, trim_frame_start, trim_frame_end, fps : float) -> bool:
    util.create_temp(target_path)
    temp_directory_path = util.get_temp_directory_path(target_path)
    commands = ['-i', target_path, '-q:v', '1', '-pix_fmt', 'rgb24', ]
    if trim_frame_start is not None and trim_frame_end is not None:
        commands.extend([ '-vf', 'trim=start_frame=' + str(trim_frame_start) + ':end_frame=' + str(trim_frame_end) + ',fps=' + str(fps) ])
    commands.extend(['-fps_mode', 'passthrough', os.path.join(temp_directory_path, '%06d.' + fek8.globals.CFG.output_image_format)])
    return run_ffmpeg(commands)


def create_video(target_path: str, dest_filename: str, fps: float = 24.0, temp_directory_path: str = None) -> bool:
    if temp_directory_path is None:
        temp_directory_path = util.get_temp_directory_path(target_path)
    return run_ffmpeg(['-r', str(fps), '-i', os.path.join(temp_directory_path, f'%06d.{fek8.globals.CFG.output_image_format}'), *video_settings(), '-pix_fmt', 'yuv420p', '-vf', 'colorspace=bt709:iall=bt601-6-625:fast=1', '-y', dest_filename])


def create_gif_from_video(video_path: str, gif_path):
    from fek8.capturer import get_video_frame, release_video

    fps = util.detect_fps(video_path)
    frame = get_video_frame(video_path)
    release_video()

    scalex = frame.shape[0]
    scaley = frame.shape[1]

    if scalex >= scaley:
        scaley = -1
    else:
        scalex = -1

    run_ffmpeg(['-i', video_path, '-vf', f'fps={fps},scale={int(scalex)}:{int(scaley)}:flags=lanczos,split[s0][s1];[s0]palettegen[p];[s1][p]paletteuse', '-loop', '0', gif_path])



def create_video_from_gif(gif_path: str, output_path: str, fps: float = 0) -> bool:
    """fps 0 keeps the GIF's own speed; anything else plays its frames at that rate."""
    speed = ['-r', str(fps)] if fps > 0 else []
    return run_ffmpeg(speed + ['-i', gif_path, '-vf', 'scale=trunc(iw/2)*2:trunc(ih/2)*2,format=yuv420p']
                      + video_settings() + ['-movflags', '+faststart', output_path])


def repair_video(original_video: str, final_video : str):
    run_ffmpeg(['-i', original_video, '-movflags', 'faststart', '-acodec', 'copy', '-vcodec', 'copy', final_video])


def restore_audio(intermediate_video: str, original_video: str, trim_frame_start, trim_frame_end, final_video : str) -> bool:
	fps = util.detect_fps(original_video)
	commands = [ '-i', intermediate_video ]
	if trim_frame_start is None and trim_frame_end is None:
		commands.extend([ '-c:a', 'copy' ])
	else:
		# if trim_frame_start is not None:
		# 	start_time = trim_frame_start / fps
		# 	commands.extend([ '-ss', format(start_time, ".2f")])
		# else:
		# 	commands.extend([ '-ss', '0' ])
		# if trim_frame_end is not None:
		# 	end_time = trim_frame_end / fps
		# 	commands.extend([ '-to', format(end_time, ".2f")])
		# commands.extend([ '-c:a', 'aac' ])
		if trim_frame_start is not None:
			start_time = trim_frame_start / fps
			commands.extend([ '-ss', format(start_time, ".2f")])
		else:
			commands.extend([ '-ss', '0' ])
		if trim_frame_end is not None:
			end_time = trim_frame_end / fps
			commands.extend([ '-to', format(end_time, ".2f")])
		commands.extend([ '-i', original_video, "-c",  "copy" ])

	commands.extend([ '-map', '0:v:0', '-map', '1:a:0?', '-shortest', final_video ])
	return run_ffmpeg(commands)
