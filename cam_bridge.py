#!/usr/bin/env python3
"""Webcam + mic bridge for Iceman Live — two independent switches.

/tmp/iceman-cam-on == '1' -> MacBook Pro Camera -> 405x720 RGBA frames written
                              atomically to /tmp/iceman-camera.rgba (picture only).
/tmp/iceman-mic-on == '1' -> MacBook Pro Microphone -> 3200-byte s16le mono 48kHz
                              chunks written to /tmp/iceman-mic-chunk.pcm (sound only).

Each flag is watched separately, so the picture can be on with the mic off (the
default), the mic can be on alone, or both together — no stream restart needed.
Exact device names only: NEVER indices (they could hit an iPhone camera/mic).
"""
import os, time, subprocess, threading

CAM_FLAG = '/tmp/iceman-cam-on'
MIC_FLAG = '/tmp/iceman-mic-on'
CAM = '/tmp/iceman-camera.rgba'
MIC = '/tmp/iceman-mic-chunk.pcm'
MIC_STREAM = '/tmp/iceman-mic-stream.raw'
LOG = '/tmp/blood-live-capture/cam_bridge.log'
W, H = 405, 720
FRAME = W * H * 4
MIC_CHUNK = 3200


def log(msg):
    with open(LOG, 'a') as f:
        f.write(f"{time.strftime('%H:%M:%S')} {msg}\n")


def flag_on(path):
    try:
        return open(path).read().strip() == '1'
    except FileNotFoundError:
        return False


def unlink_quiet(path):
    try:
        os.unlink(path)
    except FileNotFoundError:
        pass


class Capture:
    """One ffmpeg child feeding one output file; started and stopped on its own."""

    def __init__(self, name, cmd, out_path, chunk, stream_path=None):
        self.name = name
        self.cmd = cmd
        self.out = out_path
        self.chunk = chunk
        self.stream_path = stream_path
        self.stop = threading.Event()
        self.proc = None
        self.thread = None

    def start(self):
        unlink_quiet(self.out)
        if self.stream_path:
            try:
                open(self.stream_path, 'wb').close()
            except Exception:
                pass
        self.stop.clear()
        try:
            self.proc = subprocess.Popen(self.cmd, stdout=subprocess.PIPE,
                                         stderr=subprocess.DEVNULL, bufsize=0)
        except Exception as e:
            self.proc = None
            log(f"{self.name} spawn err {e}")
            return
        self.thread = threading.Thread(target=self.read_loop, daemon=True)
        self.thread.start()
        log(f"{self.name} started")

    def read_loop(self):
        p = self.proc
        buf = bytearray()
        try:
            while not self.stop.is_set():
                data = p.stdout.read(self.chunk - len(buf))
                if not data:
                    break
                buf += data
                if len(buf) >= self.chunk:
                    chunk = bytes(buf[:self.chunk])
                    tmp = self.out + '.tmp'
                    with open(tmp, 'wb') as f:
                        f.write(chunk)
                    os.replace(tmp, self.out)
                    if self.stream_path:
                        try:
                            with open(self.stream_path, 'ab') as f:
                                f.write(chunk)
                        except Exception as ex:
                            log(f"{self.name} stream err {ex}")
                    del buf[:self.chunk]
        except Exception as e:
            log(f"{self.name} read err {e}")
        try:
            p.terminate()
        except Exception:
            pass

    def stop_capture(self):
        self.stop.set()
        if self.proc is not None:
            try:
                self.proc.kill()
            except Exception:
                pass
            try:
                self.proc.wait(timeout=1)
            except Exception:
                pass
            self.proc = None
        if self.thread is not None:
            self.thread.join(timeout=1)
            self.thread = None
        unlink_quiet(self.out)
        log(f"{self.name} stopped")


def main():
    open(LOG, 'a').write(f"\n=== {time.strftime('%H:%M:%S')} cam bridge start ===\n")
    # Request the same 1080x1920@30 format TikTok LIVE Studio uses when it goes live.
    # If we ask for 640x480, Studio changes the device's activeFormat at Go LIVE and
    # our capture turns to garbage (beige slats). Matching Studio's format keeps both
    # sessions on the same native format.
    vcmd = ['ffmpeg', '-hide_banner', '-loglevel', 'error', '-nostdin',
            '-f', 'avfoundation', '-framerate', '30', '-video_size', '1080x1920',
            '-pixel_format', 'uyvy422', '-i', 'MacBook Pro Camera:none',
            '-vf', f'scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}',
            '-r', '30', '-pix_fmt', 'rgba', '-f', 'rawvideo', 'pipe:1']
    acmd = ['ffmpeg', '-hide_banner', '-loglevel', 'error', '-nostdin',
            '-f', 'avfoundation', '-i', ':MacBook Pro Microphone',
            '-f', 's16le', '-ac', '1', '-ar', '48000', 'pipe:1']
    video = Capture('camera', vcmd, CAM, FRAME)
    audio = Capture('microphone', acmd, MIC, MIC_CHUNK, MIC_STREAM)
    last_cam = False
    last_mic = False
    while True:
        try:
            cam = flag_on(CAM_FLAG)
            mic = flag_on(MIC_FLAG)
            if cam != last_cam:
                last_cam = cam
                if cam:
                    video.start()
                else:
                    video.stop_capture()
            if mic != last_mic:
                last_mic = mic
                if mic:
                    audio.start()
                else:
                    audio.stop_capture()
        except Exception as e:
            log(f"loop err {e}")
        time.sleep(0.15)


if __name__ == '__main__':
    main()
