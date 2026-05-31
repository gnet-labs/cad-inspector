"""DWG -> DXF conversion via ODA File Converter (headless under xvfb).

ODAFileConverter is a Qt GUI tool with a positional CLI:
    ODAFileConverter <inDir> <outDir> <outVer> <outType> <recurse> <audit> [filter]
It converts every matching file in inDir, writing results to outDir.

ODA is proprietary and is not bundled in the published image. The first time a
DWG actually needs converting, we download it from the Open Design Alliance into
the data volume and install it — the host machine fetches it directly, so nothing
is redistributed. DXF-only use never triggers this.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import threading

OUTPUT_VERSION = "ACAD2018"
ODA_DEB = os.environ.get("ODA_DEB", "ODAFileConverter_QT6_lnxX64_8.3dll_27.1.deb")
ODA_URL = f"https://www.opendesign.com/guestfiles/get?filename={ODA_DEB}"
_ODA_LOCK = threading.Lock()


class ConversionError(RuntimeError):
    pass


def is_dwg(path: str) -> bool:
    return path.lower().endswith(".dwg")


def _ensure_oda() -> str:
    """Return the path to ODAFileConverter, downloading+installing it on first
    use if it isn't already present. Serialized so concurrent uploads don't race.
    """
    found = shutil.which("ODAFileConverter")
    if found:
        return found

    with _ODA_LOCK:
        found = shutil.which("ODAFileConverter")
        if found:
            return found

        cache_dir = os.path.join(os.environ.get("CAD_DATA_DIR", "/data"), "cache")
        os.makedirs(cache_dir, exist_ok=True)
        deb = os.path.join(cache_dir, ODA_DEB)

        if not os.path.exists(deb):
            print("[cad-inspector] First DWG: downloading ODA File Converter (~56 MB)...", flush=True)
            try:
                subprocess.run(["curl", "-fSL", ODA_URL, "-o", deb], check=True, timeout=600)
            except Exception as e:
                raise ConversionError(
                    "Could not download the ODA File Converter needed for DWG files. "
                    "Check the container's internet access, or upload DXF instead."
                ) from e

        print("[cad-inspector] Installing ODA File Converter...", flush=True)
        subprocess.run(["dpkg", "-i", deb], capture_output=True, text=True)
        bin_path = None
        for root in ("/usr/bin", "/opt"):
            for dirpath, _dirs, files in os.walk(root):
                for f in files:
                    if f == "ODAFileConverter":
                        bin_path = os.path.join(dirpath, f)
                        break
                if bin_path:
                    break
            if bin_path:
                break
        if not bin_path:
            raise ConversionError("ODA File Converter installation failed.")
        link = "/usr/local/bin/ODAFileConverter"
        try:
            os.symlink(bin_path, link)
        except FileExistsError:
            pass
        print("[cad-inspector] ODA File Converter ready.", flush=True)
        return link


def convert_to_dxf(input_path: str, out_dir: str) -> str:
    """Return path to a DXF for `input_path`. Pass DXF through unchanged."""
    if input_path.lower().endswith(".dxf"):
        return input_path
    if not is_dwg(input_path):
        raise ConversionError(f"Unsupported file type: {os.path.basename(input_path)}")

    oda_bin = _ensure_oda()

    with tempfile.TemporaryDirectory() as in_dir:
        staged = os.path.join(in_dir, os.path.basename(input_path))
        shutil.copy(input_path, staged)
        os.makedirs(out_dir, exist_ok=True)

        cmd = [
            "xvfb-run", "-a", oda_bin,
            in_dir, out_dir, OUTPUT_VERSION, "DXF", "0", "1", "*.DWG",
        ]
        try:
            # Run under the xvfb X server (xcb plugin); do NOT force offscreen —
            # ODA's Qt build only ships the xcb platform plugin.
            env = {k: v for k, v in os.environ.items() if k != "QT_QPA_PLATFORM"}
            proc = subprocess.run(
                cmd, capture_output=True, text=True, timeout=180, env=env,
            )
        except FileNotFoundError as e:
            raise ConversionError(f"ODA File Converter not available: {e}") from e
        except subprocess.TimeoutExpired as e:
            raise ConversionError("DWG conversion timed out") from e

        base = os.path.splitext(os.path.basename(input_path))[0]
        produced = os.path.join(out_dir, base + ".dxf")
        if not os.path.exists(produced):
            for f in os.listdir(out_dir):
                if f.lower().endswith(".dxf"):
                    produced = os.path.join(out_dir, f)
                    break
        if not os.path.exists(produced):
            raise ConversionError(
                f"Conversion produced no DXF. ODA stderr: {proc.stderr[:500]}"
            )
        return produced
