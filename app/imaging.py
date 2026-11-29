# -*- coding: utf-8 -*-
"""Images Pinterest : téléchargement en pleine résolution, agrandissement IA x2 / x4 (Real-ESRGAN,
sur la carte graphique) et suppression du fond (modèle IS-Net, sur le PC). Tout est local."""
from __future__ import annotations

import re
import subprocess
import sys
import zipfile
from pathlib import Path

from core import ROOT, _UA, _no_window_flags, log_error

TOOLS = ROOT / "tools"
IS_WIN = sys.platform.startswith("win")
ESRGAN_URL = ("https://github.com/xinntao/Real-ESRGAN/releases/download/v0.2.5.0/"
              "realesrgan-ncnn-vulkan-20220424-" + ("windows" if IS_WIN else "ubuntu") + ".zip")
ESRGAN_DIR = TOOLS / "realesrgan"
ESRGAN_MODEL = "realesrgan-x4plus"              # polyvalent : photos, dessins, anime
CUTOUT_URL = "https://github.com/danielgatis/rembg/releases/download/v0.0.0/isnet-general-use.onnx"
CUTOUT_MODEL = TOOLS / "isnet-general-use.onnx"
MAX_SIDE = 8192                                 # limite de taille de sortie (Resolve, mémoire)


# --------------------------------------------------------------------------- #
#  Téléchargement des moteurs à la première utilisation                         #
# --------------------------------------------------------------------------- #
def _fetch(url: str, dest: Path, label: str, progress_cb=None):
    import requests
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    with requests.get(url, stream=True, timeout=30, headers={"User-Agent": _UA}) as r:
        r.raise_for_status()
        total = int(r.headers.get("Content-Length") or 0)
        done = 0
        with open(tmp, "wb") as f:
            for chunk in r.iter_content(1 << 20):
                f.write(chunk)
                done += len(chunk)
                if progress_cb and total:
                    progress_cb(int(done * 100 / total), f"1re utilisation : {label}…")
    tmp.replace(dest)


def esrgan_exe(progress_cb=None) -> Path:
    exe = ESRGAN_DIR / ("realesrgan-ncnn-vulkan.exe" if IS_WIN else "realesrgan-ncnn-vulkan")
    if exe.exists():
        return exe
    z = TOOLS / "realesrgan.zip"
    _fetch(ESRGAN_URL, z, "moteur d'agrandissement (45 Mo)", progress_cb)
    with zipfile.ZipFile(z) as zf:
        for m in zf.namelist():            # on ne garde que le programme et les modèles
            name = Path(m).name
            if name.startswith("realesrgan-ncnn-vulkan") or (m.startswith("models/") and ESRGAN_MODEL in name) \
                    or name.lower().endswith(".dll"):
                target = ESRGAN_DIR / m
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(zf.read(m))
    z.unlink(missing_ok=True)
    if not IS_WIN:
        exe.chmod(0o755)
    return exe


def cutout_model(progress_cb=None) -> Path:
    if not CUTOUT_MODEL.exists():
        _fetch(CUTOUT_URL, CUTOUT_MODEL, "modèle de détourage (180 Mo)", progress_cb)
    return CUTOUT_MODEL


# --------------------------------------------------------------------------- #
#  Pinterest                                                                   #
# --------------------------------------------------------------------------- #
def pinterest_candidates(src: str) -> list[str]:
    """Du plus grand au plus petit : originals, 736x, puis l'URL vue dans la page."""
    out = []
    m = re.match(r"(https?://i\.pinimg\.com)/[^/]+/(.+?)(\.\w+)?$", src)
    if m:
        base, rest, ext = m.group(1), m.group(2), (m.group(3) or ".jpg")
        for e in dict.fromkeys([ext, ".jpg", ".png", ".webp", ".gif"]):
            out.append(f"{base}/originals/{rest}{e}")
        out.append(f"{base}/736x/{rest}{ext}")
    out.append(src)
    return list(dict.fromkeys(out))


def _out_dir(settings) -> Path:
    d = Path(settings.download_dir)          # même dossier que le reste : visible dans "Téléchargements"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _safe(name: str) -> str:
    name = re.sub(r'[\\/:*?"<>|\r\n\t]+', " ", name or "").strip(" .")
    return name.encode("utf-8")[:90].decode("utf-8", "ignore").strip() or "image"


def download_pin(src: str, title: str, settings, progress_cb=None) -> Path:
    import io
    import requests
    from PIL import Image
    if progress_cb:
        progress_cb(-1, "Téléchargement de l'image…")
    data = None
    for url in pinterest_candidates(src):
        try:
            r = requests.get(url, timeout=25, headers={"User-Agent": _UA, "Referer": "https://www.pinterest.com/"})
            if r.status_code == 200 and r.content and r.headers.get("Content-Type", "").startswith("image"):
                data = r.content
                break
        except Exception:
            continue
    if not data:
        raise RuntimeError("Impossible de récupérer l'image sur Pinterest.")
    img = Image.open(io.BytesIO(data))
    key = re.search(r"/([0-9a-f]{8,})\.\w+$", src)
    stem = f"{_safe(title)} [{key.group(1)[:10] if key else 'pin'}]"
    out_dir = _out_dir(settings)
    if (img.format or "").upper() in ("JPEG", "PNG"):           # formats lus directement par Resolve
        out = out_dir / f"{stem}.{'jpg' if img.format.upper() == 'JPEG' else 'png'}"
        out.write_bytes(data)
    else:                                                         # WebP / GIF -> PNG (1re image)
        out = out_dir / f"{stem}.png"
        img.seek(0)
        img.convert("RGBA").save(out)
    return out


# --------------------------------------------------------------------------- #
#  Agrandissement x2 / x4                                                      #
# --------------------------------------------------------------------------- #
def upscale(path: Path, factor: int, progress_cb=None) -> Path:
    """Agrandit la résolution (x2 ou x4) en gardant exactement les proportions de l'image."""
    from PIL import Image
    path = Path(path)
    src = Image.open(path)
    w, h = src.size
    has_alpha = src.mode in ("RGBA", "LA") or "transparency" in src.info
    target = (w * factor, h * factor)
    if max(target) > MAX_SIDE:                     # trop grand : on plafonne, proportions gardées
        k = MAX_SIDE / max(target)
        target = (max(1, round(target[0] * k)), max(1, round(target[1] * k)))
    out = path.with_name(f"{path.stem} x{factor}.png")
    tmp_in = path.with_name(f".{path.stem}.esr-in.png")
    tmp_out = path.with_name(f".{path.stem}.esr-out.png")
    src.convert("RGBA" if has_alpha else "RGB").save(tmp_in)
    result = None
    try:
        exe = esrgan_exe(progress_cb)
        if progress_cb:
            progress_cb(-1, f"Agrandissement IA x{factor}…")
        r = subprocess.run([str(exe), "-i", str(tmp_in), "-o", str(tmp_out), "-n", ESRGAN_MODEL,
                            "-s", "4", "-f", "png", "-m", str(exe.parent / "models")],
                           capture_output=True, text=True, encoding="utf-8", errors="replace",
                           cwd=str(exe.parent), timeout=900, **_no_window_flags())
        if r.returncode == 0 and tmp_out.exists():
            result = Image.open(tmp_out)
            result.load()
        else:
            log_error(f"Real-ESRGAN a échoué ({r.returncode}) :\n{r.stderr[-2000:]}")
    except Exception as e:  # noqa: BLE001
        log_error(f"Real-ESRGAN indisponible : {e}")
    finally:
        tmp_in.unlink(missing_ok=True)
    if result is None:
        # pas de carte graphique compatible Vulkan : agrandissement classique de bonne qualité
        if progress_cb:
            progress_cb(-1, f"Agrandissement x{factor} (sans IA : pas de carte graphique compatible)…")
        result = src.convert("RGBA" if has_alpha else "RGB")
    if has_alpha and result.mode != "RGBA":
        # Real-ESRGAN garde l'alpha, mais au cas où : on agrandit la couche alpha à part
        alpha = src.convert("RGBA").getchannel("A").resize(result.size, Image.LANCZOS)
        result = result.convert("RGBA")
        result.putalpha(alpha)
    if result.size != target:
        result = result.resize(target, Image.LANCZOS)
    result.save(out)
    tmp_out.unlink(missing_ok=True)
    return out


# --------------------------------------------------------------------------- #
#  Suppression du fond                                                         #
# --------------------------------------------------------------------------- #
_SESSION = None


def _session():
    global _SESSION
    if _SESSION is None:
        import onnxruntime as ort
        prov = [p for p in ("DmlExecutionProvider", "CUDAExecutionProvider") if p in ort.get_available_providers()]
        opts = ort.SessionOptions()
        opts.log_severity_level = 3
        _SESSION = ort.InferenceSession(str(CUTOUT_MODEL), opts, providers=prov + ["CPUExecutionProvider"])
    return _SESSION


def remove_background(path: Path, progress_cb=None) -> Path:
    """Détoure le sujet principal et enregistre un PNG transparent."""
    import numpy as np
    from PIL import Image
    path = Path(path)
    cutout_model(progress_cb)
    if progress_cb:
        progress_cb(-1, "Suppression du fond…")
    img = Image.open(path).convert("RGB")
    x = np.asarray(img.resize((1024, 1024), Image.BILINEAR), dtype=np.float32)
    x = x / max(float(x.max()), 1e-6) - 0.5
    x = x.transpose(2, 0, 1)[None]
    sess = _session()
    pred = sess.run(None, {sess.get_inputs()[0].name: x})[0][0, 0]
    pred = (pred - pred.min()) / max(float(pred.max() - pred.min()), 1e-6)
    mask = Image.fromarray((pred * 255).astype(np.uint8)).resize(img.size, Image.LANCZOS)
    src = Image.open(path)
    if src.mode == "RGBA":                     # garde la transparence déjà présente
        mask = Image.fromarray(np.minimum(np.asarray(mask), np.asarray(src.getchannel("A"))))
    out_img = img.convert("RGBA")
    out_img.putalpha(mask)
    out = path.with_name(f"{path.stem} cutout.png")
    out_img.save(out)
    return out


# --------------------------------------------------------------------------- #
#  Chaîne d'actions depuis la barre Pinterest                                  #
# --------------------------------------------------------------------------- #
def process_pin(src: str, title: str, ops: list[str], settings, progress_cb=None) -> str:
    """ops : [] = import simple ; "cutout", "x2", "x4" appliqués dans l'ordre."""
    original = path = download_pin(src, title, settings, progress_cb)
    for op in ops:
        prev = path
        if op == "cutout":
            path = remove_background(path, progress_cb)
        elif op in ("x2", "x4"):
            path = upscale(path, int(op[1]), progress_cb)
        if prev != original and prev != path:
            prev.unlink(missing_ok=True)          # étape intermédiaire : on ne garde que le résultat final
    return str(path)
