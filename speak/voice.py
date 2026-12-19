"""Kokoro (local neural TTS). Optional: install with `agent-speak[kokoro]`.

Models are pulled on first use (never committed) and sha256-checked.
"""
import hashlib
import os
import tarfile
import tempfile
import urllib.request
import wave

from . import config

BASE = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
FILES = {
    "kokoro-v1.0.fp16.onnx": "f3a290d384fbb27966d462905c71a46cef9e5fd00516b40df32a0b4afe77ac96",
    "voices-v1.0.bin": "bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d",
}


def model_dir():
    return config.CACHE_DIR() / "kokoro"


def models_present() -> bool:
    return all((model_dir() / f).exists() for f in FILES)


def lib_present() -> bool:
    try:
        import kokoro_onnx  # noqa: F401
        import numpy  # noqa: F401
        return True
    except Exception:
        return False


def kokoro_ready() -> bool:
    return lib_present() and models_present()


def _sha(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _install(src_path, name):
    if _sha(src_path) != FILES[name]:
        os.unlink(src_path)
        raise ValueError(f"{name}: checksum mismatch, discarded")
    os.replace(src_path, model_dir() / name)


def fetch(from_tar: str | None = None, log=print) -> bool:
    """Pull the two model files into the cache. --from reuses a tarball that already has them."""
    model_dir().mkdir(parents=True, exist_ok=True)
    for name in FILES:
        dest = model_dir() / name
        if dest.exists() and _sha(dest) == FILES[name]:
            log(f"ok    {name} (cached)")
            continue
        tmp = str(dest) + ".part"
        if from_tar:
            with tarfile.open(from_tar) as t:
                member = next((m for m in t.getmembers() if m.name.endswith("/" + name) or m.name == name), None)
                if not member:
                    raise FileNotFoundError(f"{name} not in {from_tar}")
                with t.extractfile(member) as src, open(tmp, "wb") as out:
                    while chunk := src.read(1 << 20):
                        out.write(chunk)
        else:
            log(f"pull  {name} ...")
            urllib.request.urlretrieve(BASE + name, tmp)
        _install(tmp, name)
        log(f"ok    {name}")
    return True


_K = None


def synth(text: str, voice: str, speed: float) -> str:
    """Render text to a temp WAV; returns its path."""
    global _K
    import numpy as np
    from kokoro_onnx import Kokoro
    if _K is None:
        try:
            import onnxruntime
            onnxruntime.set_default_logger_severity(3)   # errors only; hide constant-folding noise
            if hasattr(onnxruntime, "disable_telemetry_events"):
                onnxruntime.disable_telemetry_events()   # no usage telemetry from ONNX Runtime
            if "CUDAExecutionProvider" in onnxruntime.get_available_providers() and hasattr(onnxruntime, "preload_dlls"):
                onnxruntime.preload_dlls()               # pip-installed CUDA/cuDNN (GPU container)
        except Exception:
            pass
        d = model_dir()
        _K = Kokoro(str(d / "kokoro-v1.0.fp16.onnx"), str(d / "voices-v1.0.bin"))
    samples, rate = _K.create(text, voice=voice, speed=speed, lang="en-us")
    pcm = (np.clip(samples, -1, 1) * 32767).astype("<i2").tobytes()
    fd, path = tempfile.mkstemp(suffix=".wav", prefix="speak-")
    os.close(fd)
    with wave.open(path, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate); w.writeframes(pcm)
    return path
