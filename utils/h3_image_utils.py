"""Image backend for the pipeline's diagram figures.

The upstream diagram path calls Gemini directly
(utils.gemini_utils.generate_image_with_gemini). This module provides the same
contract - a base64 JPEG string, optionally written to save_path - without using
Gemini quota.

Two transports, chosen with H3_TRANSPORT:

  cli   mcode-tools connector (MiniMax H3). Only available inside the MiniMax Code
        runtime, where the mcode-tools binary and the connector exist.
  http  MiniMax's public image API over plain HTTP. Works anywhere with an API key.

Environment:
  IMAGE_BACKEND=h3        route diagram generation here (set by tools/run_items.py)
  H3_TRANSPORT            cli | http | auto (default auto: cli when mcode-tools exists)
  MINIMAX_API_KEY         required for the http transport
  MINIMAX_IMAGE_URL       default https://api.minimax.io/v1/image_generation
  MINIMAX_IMAGE_MODEL     default image-01
  H3_TMPDIR               scratch directory for cli request files
"""
import base64
import json
import os
import shutil
import subprocess
import urllib.error
import urllib.request

TOOL = "connector__matrix__generate_image"
DEFAULT_URL = "https://api.minimax.io/v1/image_generation"
DEFAULT_MODEL = "image-01"
HTTP_RATIOS = ["1:1", "16:9", "4:3", "3:2", "2:3", "3:4", "9:16", "21:9"]


def _transport():
    choice = (os.getenv("H3_TRANSPORT") or "auto").lower()
    if choice in ("cli", "http"):
        return choice
    return "cli" if shutil.which("mcode-tools") else "http"


def _cli_ratio(aspect_ratio):
    """The connector accepts X:Y between 1:3 and 3:1."""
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


def _http_ratio(aspect_ratio):
    """The public API accepts a fixed set; pick the closest by log-ratio."""
    if not aspect_ratio or aspect_ratio == "auto":
        return "1:1"
    try:
        left, right = aspect_ratio.split(":")
        x, y = float(left), float(right)
    except (ValueError, AttributeError):
        return "1:1"
    if x <= 0 or y <= 0:
        return "1:1"
    import math

    target = math.log(x / y)
    best, best_delta = "1:1", None
    for candidate in HTTP_RATIOS:
        cl, cr = candidate.split(":")
        delta = abs(math.log(float(cl) / float(cr)) - target)
        if best_delta is None or delta < best_delta:
            best, best_delta = candidate, delta
    return best


def _run(cmd):
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=900)
    if proc.returncode != 0:
        raise RuntimeError("%s failed (%s): %s" % (cmd[0], proc.returncode, (proc.stderr or proc.stdout)[:400]))
    return proc.stdout


def _parse_receipt(stdout):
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
        raise RuntimeError("no image returned; failed_items=%s" % json.dumps(data.get("failed_items") or [])[:400])
    first = items[0]
    node_id = first.get("node_id") or first.get("nodeId")
    if not node_id:
        raise RuntimeError("receipt has no node_id: %s" % json.dumps(first)[:300])
    return str(node_id)


def _generate_cli(prompt, aspect_ratio, save_path, area, n):
    tmpdir = os.environ.get("H3_TMPDIR") or os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "..", ".h3tmp")
    os.makedirs(tmpdir, exist_ok=True)
    request = {"requests": [{"prompt": prompt,
                             "aspect_ratio": _cli_ratio(aspect_ratio),
                             "output_format": "jpeg"}]}
    if area:
        request["requests"][0]["area"] = area
    if n and int(n) > 1:
        request["requests"][0]["n"] = int(n)
    args_path = os.path.join(tmpdir, "h3-request.json")
    with open(args_path, "w", encoding="utf-8") as handle:
        json.dump(request, handle)

    node_id = _parse_receipt(_run(["mcode-tools", "connector", "call", TOOL, "--args-file", args_path]))
    url_out = _run(["mcode-tools", "get_asset_url", node_id])
    try:
        url_data = json.loads(url_out.strip())
    except json.JSONDecodeError:
        url_data = json.loads("".join(b.get("text", "") for b in json.loads(url_out) if isinstance(b, dict)))
    download_url = url_data.get("download_url") or url_data.get("url")
    if not download_url:
        raise RuntimeError("no download url for node %s" % node_id)
    with urllib.request.urlopen(download_url, timeout=300) as response:
        data = response.read()
    if save_path:
        os.makedirs(os.path.dirname(os.path.abspath(save_path)), exist_ok=True)
        with open(save_path, "wb") as handle:
            handle.write(data)
    return base64.b64encode(data).decode("ascii")


def _generate_http(prompt, aspect_ratio, save_path):
    key = os.getenv("MINIMAX_API_KEY")
    if not key:
        raise RuntimeError(
            "MINIMAX_API_KEY is not set. Diagram figures need either the MiniMax Code "
            "runtime (H3_TRANSPORT=cli) or a MiniMax API key for the http transport.")
    url = os.getenv("MINIMAX_IMAGE_URL", DEFAULT_URL)
    model = os.getenv("MINIMAX_IMAGE_MODEL", DEFAULT_MODEL)
    body = {
        "model": model,
        "prompt": prompt[:1500],
        "aspect_ratio": _http_ratio(aspect_ratio),
        "response_format": "base64",
        "n": 1,
    }
    request = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=600) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:400]
        raise RuntimeError("image API returned %s: %s" % (exc.code, detail))

    base_resp = payload.get("base_resp") or {}
    if base_resp.get("status_code") not in (0, None):
        raise RuntimeError("image API error: %s" % json.dumps(base_resp)[:300])
    data_block = payload.get("data") or {}
    images = data_block.get("image_base64") or data_block.get("images") or []
    if not images:
        urls = data_block.get("image_urls") or []
        if not urls:
            raise RuntimeError("image API returned no image: %s" % json.dumps(payload)[:300])
        with urllib.request.urlopen(urls[0], timeout=300) as response:
            raw = response.read()
    else:
        first = images[0]
        raw = base64.b64decode(first if isinstance(first, str) else first.get("base64", ""))
    if save_path:
        os.makedirs(os.path.dirname(os.path.abspath(save_path)), exist_ok=True)
        with open(save_path, "wb") as handle:
            handle.write(raw)
    return base64.b64encode(raw).decode("ascii")


def generate_image_with_h3(prompt, aspect_ratio="16:9", save_path=None, area=None, n=1):
    """Generate one image and return it as base64, optionally writing it to save_path."""
    if _transport() == "cli":
        return _generate_cli(prompt, aspect_ratio, save_path, area, n)
    return _generate_http(prompt, aspect_ratio, save_path)
