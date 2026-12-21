"""MiniMax H3 image backend for the pipeline's diagram figures.

The upstream diagram path calls Gemini directly (utils.gemini_utils.generate_image_with_gemini).
This module provides the same return contract - a base64 JPEG string, optionally
written to save_path - using the connected image tool instead, so no Gemini quota
is used.

Enable it with IMAGE_BACKEND=h3. H3_TMPDIR controls where request and download
scratch files go (defaults to the system temp directory).
"""
import base64
import json
import os
import subprocess
import urllib.request

TOOL = "connector__matrix__generate_image"


def _clamp_ratio(aspect_ratio):
    """H3 accepts X:Y between 1:3 and 3:1; anything else falls back to auto."""
    if not aspect_ratio or aspect_ratio == "auto":
        return "auto"
    try:
        left, right = aspect_ratio.split(":")
        x, y = float(left), float(right)
    except (ValueError, AttributeError):
        return "auto"
    if x <= 0 or y <= 0:
        return "auto"
    ratio = x / y
    if ratio > 3.0:
        return "3:1"
    if ratio < 1.0 / 3.0:
        return "1:3"
    return "%d:%d" % (int(x), int(y))


def _run(cmd):
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=900)
    if proc.returncode != 0:
        raise RuntimeError("%s failed (%s): %s" % (cmd[0], proc.returncode, (proc.stderr or proc.stdout)[:400]))
    return proc.stdout


def _parse_receipt(stdout):
    """Return (node_id, file_name) from a generation receipt, or raise."""
    text = stdout.strip()
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        data = None
    if isinstance(data, list):
        joined = "".join(b.get("text", "") for b in data if isinstance(b, dict))
        try:
            data = json.loads(joined)
        except json.JSONDecodeError:
            data = {"raw": joined}
    if not isinstance(data, dict):
        raise RuntimeError("unrecognised receipt: %s" % text[:400])
    if data.get("code") not in (0, None):
        raise RuntimeError("generation rejected: %s" % json.dumps(data)[:400])
    items = data.get("success_items") or data.get("images") or []
    if not items:
        failed = data.get("failed_items") or []
        raise RuntimeError("no image returned; failed_items=%s" % json.dumps(failed)[:400])
    first = items[0]
    node_id = first.get("node_id") or first.get("nodeId")
    file_name = first.get("file_name") or first.get("fileName") or "image.jpg"
    if not node_id:
        raise RuntimeError("receipt has no node_id: %s" % json.dumps(first)[:300])
    return str(node_id), file_name


def generate_image_with_h3(prompt, aspect_ratio="16:9", save_path=None, area=None, n=1):
    """Generate one image and return it as base64, optionally writing it to save_path."""
    tmpdir = os.environ.get("H3_TMPDIR") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".h3tmp")
    os.makedirs(tmpdir, exist_ok=True)

    request = {
        "requests": [
            {
                "prompt": prompt,
                "aspect_ratio": _clamp_ratio(aspect_ratio),
                "output_format": "jpeg",
            }
        ]
    }
    if area:
        request["requests"][0]["area"] = area
    if n and int(n) > 1:
        request["requests"][0]["n"] = int(n)

    args_path = os.path.join(tmpdir, "h3-request.json")
    with open(args_path, "w", encoding="utf-8") as handle:
        json.dump(request, handle)

    stdout = _run(["mcode-tools", "connector", "call", TOOL, "--args-file", args_path])
    node_id, file_name = _parse_receipt(stdout)

    url_out = _run(["mcode-tools", "get_asset_url", node_id])
    try:
        url_data = json.loads(url_out.strip())
    except json.JSONDecodeError:
        url_data = json.loads("".join(b.get("text", "") for b in json.loads(url_out) if isinstance(b, dict)))
    download_url = url_data.get("download_url") or url_data.get("url")
    if not download_url:
        raise RuntimeError("no download url for node %s: %s" % (node_id, url_out[:300]))

    with urllib.request.urlopen(download_url, timeout=300) as response:
        data = response.read()

    if save_path:
        os.makedirs(os.path.dirname(os.path.abspath(save_path)), exist_ok=True)
        with open(save_path, "wb") as handle:
            handle.write(data)

    return base64.b64encode(data).decode("ascii")
