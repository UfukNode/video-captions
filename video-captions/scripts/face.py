"""Where the speaker's chin is over time, so captions can sit just under it and never on the face.

MediaPipe FaceLandmarker (bundled model) gives the jaw line: its lowest point sits a little under the visible chin,
which is the safe side. When MediaPipe can't run, OpenCV's YuNet face box (bundled model) stands in. The largest
face in the frame is the speaker. Samples are taken RATE times a second on a small copy of the picture."""
import os
import subprocess
import time

import numpy as np

from common import MODELS, Video, ffmpeg, quiet_stderr, say, write_json

os.environ.setdefault("GLOG_minloglevel", "2")
os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "3")

RATE = 10
JAW = [152, 148, 176, 149, 150, 136, 172, 377, 400, 378, 379, 365, 397]
ANALYSIS_MAX = 960


class MediaPipeFinder:
    name = "mediapipe"

    def __init__(self):
        import mediapipe as mp
        from mediapipe.tasks.python import BaseOptions
        from mediapipe.tasks.python.vision import FaceLandmarker, FaceLandmarkerOptions, RunningMode
        self.mp = mp
        opts = FaceLandmarkerOptions(
            base_options=BaseOptions(model_asset_buffer=(MODELS / "face_landmarker.task").read_bytes()),
            running_mode=RunningMode.VIDEO, num_faces=3,
            min_face_detection_confidence=0.5, min_face_presence_confidence=0.5, min_tracking_confidence=0.5)
        self.lm = FaceLandmarker.create_from_options(opts)
        self.version = getattr(mp, "__version__", "?")

    def find(self, rgb, ms):
        res = self.lm.detect_for_video(self.mp.Image(image_format=self.mp.ImageFormat.SRGB, data=rgb), ms)
        faces = []
        for pts in res.face_landmarks or []:
            xs = [p.x for p in pts]
            ys = [p.y for p in pts]
            faces.append((max(pts[i].y for i in JAW), min(ys), min(xs), max(xs)))
        return faces

    def close(self):
        self.lm.close()


class YuNetFinder:
    name = "yunet"

    def __init__(self, size):
        import cv2
        self.cv2 = cv2
        self.w, self.h = size
        model = MODELS / "face_detection_yunet_2023mar.onnx"
        try:  # from memory: OpenCV can't open paths with non-ASCII letters on Windows
            self.det = cv2.FaceDetectorYN.create("onnx", np.fromfile(str(model), np.uint8), np.array([], np.uint8),
                                                 size, 0.6, 0.3, 20)
        except (cv2.error, TypeError):
            self.det = cv2.FaceDetectorYN.create(str(model), "", size, 0.6, 0.3, 20)
        self.version = cv2.__version__

    def find(self, rgb, ms):
        _, found = self.det.detect(np.ascontiguousarray(rgb[:, :, ::-1]))
        faces = []
        for f in found if found is not None else []:
            x, y, w, h = (float(v) for v in f[:4])
            # the box ends about at the chin; push a little lower to be on the safe side
            faces.append(((y + 1.06 * h) / self.h, y / self.h, x / self.w, (x + w) / self.w))
        return faces

    def close(self):
        pass


def make_finder(size, prefer="auto"):
    errors = []
    if prefer in ("auto", "mediapipe"):
        try:
            with quiet_stderr():
                finder = MediaPipeFinder()
                finder.find(np.zeros((size[1], size[0], 3), np.uint8), 0)
                finder.close()
                fresh = MediaPipeFinder()  # VIDEO mode timestamps start again
                fresh.find(np.zeros((size[1], size[0], 3), np.uint8), 0)
            fresh.first_ms = 1
            return fresh, errors
        except Exception as exc:  # not installed, numpy ABI mismatch, missing libs
            errors.append(f"mediapipe: {type(exc).__name__}: {str(exc)[:160]}")
    try:
        with quiet_stderr():  # OpenCV 5 warns about DNN targets on stderr
            finder = YuNetFinder(size)
            finder.find(np.zeros((size[1], size[0], 3), np.uint8), 0)
        return finder, errors
    except Exception as exc:
        errors.append(f"yunet: {type(exc).__name__}: {str(exc)[:160]}")
    return None, errors


def check_finder():
    finder, errors = make_finder((320, 568))
    if finder:
        finder.close()
        return finder.name, finder.version, errors
    return None, None, errors


def _fill_gaps(values, max_gap):
    """Interpolate runs of NaN no longer than max_gap samples that have a value on both sides."""
    v = values.copy()
    n = len(v)
    i = 0
    while i < n:
        if not np.isnan(v[i]):
            i += 1
            continue
        k = i
        while k < n and np.isnan(v[k]):
            k += 1
        if 0 < i and k < n and k - i <= max_gap:
            v[i:k] = np.linspace(v[i - 1], v[k], k - i + 2)[1:-1]
        i = k
    return v


def measure(video_path, work, prefer="auto"):
    v = Video(video_path)
    s = min(1.0, ANALYSIS_MAX / max(v.w, v.h))
    aw, ah = max(2, int(v.w * s) // 2 * 2), max(2, int(v.h * s) // 2 * 2)
    finder, errors = make_finder((aw, ah), prefer)
    if finder is None:
        raise SystemExit("ERROR: no face finder works here:\n  " + "\n  ".join(errors))
    for e in errors:
        say(f"note: {e} -> using {finder.name}")
    cmd = [ffmpeg(), "-v", "error", "-nostdin", "-i", str(v.path), "-an", "-sn", "-dn",
           "-vf", f"fps=fps={RATE}:start_time=0,scale={aw}:{ah}:flags=area,setsar=1",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    size = aw * ah * 3
    chin, top, x0, x1, count = [], [], [], [], []
    started, last_report = time.time(), 0.0
    n = 0
    while True:
        buf = proc.stdout.read(size)
        if len(buf) < size:
            break
        rgb = np.frombuffer(buf, np.uint8).reshape(ah, aw, 3)
        faces = finder.find(rgb, getattr(finder, "first_ms", 0) + int(n * 1000 / RATE))
        count.append(len(faces))
        if faces:
            f = max(faces, key=lambda q: q[3] - q[2])  # the widest face is the speaker
            chin.append(f[0] * v.h)
            top.append(f[1] * v.h)
            x0.append(f[2] * v.w)
            x1.append(f[3] * v.w)
        else:
            chin.append(np.nan), top.append(np.nan), x0.append(np.nan), x1.append(np.nan)
        n += 1
        if n / RATE - last_report >= 15:
            last_report = n / RATE
            say(f"  measured {n / RATE:.0f}/{v.duration:.0f} s")
    err = proc.stderr.read().decode("utf-8", "replace")
    proc.wait()
    finder.close()
    if n == 0:
        raise SystemExit(f"ERROR: could not decode {v.path.name}: {err.strip()[:300]}")
    arrays = {k: _fill_gaps(np.array(val, float), RATE // 2) for k, val in
              (("chin", chin), ("top", top), ("x0", x0), ("x1", x1))}
    found = np.isfinite(arrays["chin"])
    multi = float(np.mean(np.array(count) >= 2))
    data = {"rate": RATE, "w": v.w, "h": v.h, "method": finder.name, "duration": v.duration,
            "multi": round(multi, 3),
            **{k: [None if np.isnan(x) else round(float(x), 1) for x in val] for k, val in arrays.items()}}
    write_json(work / "chin.json", data)
    took = time.time() - started
    if found.any():
        c = arrays["chin"][found]
        say(f"chin track: {n} samples in {took:.0f} s with {finder.name}; face in {found.mean():.0%} of them; "
            f"jaw y min {c.min():.0f}, median {np.median(c):.0f}, max {c.max():.0f} of {v.h}"
            + (f"; two or more faces in {multi:.0%}" if multi > 0.1 else ""))
    else:
        say(f"chin track: {n} samples in {took:.0f} s, NO FACE found: captions will use the bottom placement")
    return data
