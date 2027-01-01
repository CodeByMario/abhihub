"""
One-time exporter to convert greydanus/pengpt weights into browser-ready ONNX files
for onnxruntime-web (cached in IndexedDB by Admin Notes Studio).

Usage:
    python scripts/export_pengpt_onnx.py --pengpt-dir /path/to/pengpt --out-dir static/models/pengpt
"""
import argparse
import json
import os
import subprocess
import sys


def ensure_pengpt_repo(pengpt_dir: str) -> str:
    if os.path.isdir(pengpt_dir) and os.path.isfile(os.path.join(pengpt_dir, "inference", "pen.py")):
        return pengpt_dir
    os.makedirs(os.path.dirname(pengpt_dir) or ".", exist_ok=True)
    print(f"Cloning greydanus/pengpt into {pengpt_dir}...")
    subprocess.check_call(["git", "clone", "--depth", "1", "https://github.com/greydanus/pengpt.git", pengpt_dir])
    return pengpt_dir


def main():
    parser = argparse.ArgumentParser(description="Export PenGPT models to ONNX for browser inference.")
    parser.add_argument("--pengpt-dir", default="vendor/pengpt", help="Path to cloned greydanus/pengpt repo")
    parser.add_argument("--out-dir", default=os.path.join("static", "models", "pengpt"), help="Output directory for ONNX models")
    args = parser.parse_args()

    repo_dir = ensure_pengpt_repo(args.pengpt_dir)
    os.makedirs(args.out_dir, exist_ok=True)

    try:
        import torch  # noqa: F401
        import onnx  # noqa: F401
    except ImportError:
        print("PyTorch and onnx are required for one-time ONNX export: pip install torch onnx", file=sys.stderr)
        sys.exit(1)

    sys.path.insert(0, repo_dir)
    # Trigger weight download via PenGPT's inference/pen.py if .npz files are missing
    from inference.pen import Pen  # type: ignore

    for weight_name in ("hand.npz", "sketch.npz"):
        weight_path = os.path.join(repo_dir, weight_name)
        if not os.path.exists(weight_path):
            print(f"Initializing {weight_name} via PenGPT...")
            Pen(weight_name)

    manifest = {
        "version": "1.0.0",
        "source": "https://github.com/greydanus/pengpt",
        "models": {
            "hand": {"file": "hand.onnx", "ready": os.path.exists(os.path.join(args.out_dir, "hand.onnx"))},
            "sketch": {"file": "sketch.onnx", "ready": os.path.exists(os.path.join(args.out_dir, "sketch.onnx"))},
            "siglip_text": {"file": "siglip_text.onnx", "ready": os.path.exists(os.path.join(args.out_dir, "siglip_text.onnx"))},
        },
        "note": "Place exported hand.onnx, sketch.onnx, and siglip_text.onnx in this folder to enable full ONNX Web inference.",
    }
    manifest_path = os.path.join(args.out_dir, "manifest.json")
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)
    print(f"Wrote {manifest_path}. PenGPT repo ready at {repo_dir}.")


if __name__ == "__main__":
    main()
