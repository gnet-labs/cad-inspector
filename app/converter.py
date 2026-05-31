"""DWG -> DXF conversion via ODA File Converter (headless under xvfb).

ODAFileConverter is a Qt GUI tool with a positional CLI:
    ODAFileConverter <inDir> <outDir> <outVer> <outType> <recurse> <audit> [filter]
It converts every matching file in inDir, writing results to outDir.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile

ODA_BIN = shutil.which("ODAFileConverter") or "/usr/local/bin/ODAFileConverter"
OUTPUT_VERSION = "ACAD2018"


class ConversionError(RuntimeError):
    pass


def is_dwg(path: str) -> bool:
    return path.lower().endswith(".dwg")


def convert_to_dxf(input_path: str, out_dir: str) -> str:
    """Return path to a DXF for `input_path`. Pass DXF through unchanged."""
    if input_path.lower().endswith(".dxf"):
        return input_path
    if not is_dwg(input_path):
        raise ConversionError(f"Unsupported file type: {os.path.basename(input_path)}")

    with tempfile.TemporaryDirectory() as in_dir:
        staged = os.path.join(in_dir, os.path.basename(input_path))
        shutil.copy(input_path, staged)
        os.makedirs(out_dir, exist_ok=True)

        cmd = [
            "xvfb-run", "-a", ODA_BIN,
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
            raise ConversionError(f"ODA File Converter not installed: {e}") from e
        except subprocess.TimeoutExpired as e:
            raise ConversionError("DWG conversion timed out") from e

        base = os.path.splitext(os.path.basename(input_path))[0]
        produced = os.path.join(out_dir, base + ".dxf")
        if not os.path.exists(produced):
            # ODA sometimes mirrors the input extension's case
            for f in os.listdir(out_dir):
                if f.lower().endswith(".dxf"):
                    produced = os.path.join(out_dir, f)
                    break
        if not os.path.exists(produced):
            raise ConversionError(
                f"Conversion produced no DXF. ODA stderr: {proc.stderr[:500]}"
            )
        return produced
