"""
MarbleXnuke - Common API Utilities
Shared module for World Labs Marble API communication.
Handles authentication, task creation, polling, and asset management.
"""

import os
import sys
import json
import time
import base64
import tempfile
import threading

# ── Try importing requests, fall back to urllib ─────────────
try:
    import requests
    HAS_REQUESTS = True
except ImportError:
    HAS_REQUESTS = False
    import urllib.request
    import urllib.error
    import ssl

# ── Constants ───────────────────────────────────────────────
BASE_URL = "https://api.worldlabs.ai/marble/v1"

MODELS = {
    "Marble 0.1-plus": "Marble 0.1-plus",
    "Marble 0.1-mini": "Marble 0.1-mini",
}

PROMPT_TYPES = ["text", "image"]

# ── Config persistence ──────────────────────────────────────
CONFIG_DIR = os.path.join(os.path.expanduser("~"), ".nuke", "MarbleXnuke")
CONFIG_FILE = os.path.join(CONFIG_DIR, "config.json")


def load_config():
    """Load saved configuration (API key, preferences)."""
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r") as f:
                return json.load(f)
        except Exception:
            pass
    return {}


def save_config(config):
    """Save configuration to disk."""
    if not os.path.exists(CONFIG_DIR):
        os.makedirs(CONFIG_DIR)
    with open(CONFIG_FILE, "w") as f:
        json.dump(config, f, indent=2)


def get_api_key():
    """Get API key from config or environment."""
    config = load_config()
    key = config.get("api_key", "")
    if not key:
        key = os.environ.get("WLT_API_KEY", "")
    return key


def set_api_key(key):
    """Save API key to config."""
    config = load_config()
    config["api_key"] = key
    save_config(config)


# ── SSL context helper ──────────────────────────────────────
def _get_ssl_context():
    """Get an SSL context, with fallback for macOS/Nuke missing certs."""
    try:
        ctx = ssl.create_default_context()
        paths = ssl.get_default_verify_paths()
        if paths.cafile or paths.capath:
            return ctx
    except Exception:
        pass
    ctx = ssl._create_unverified_context()
    return ctx


# ── HTTP helpers ────────────────────────────────────────────
def _make_request(method, url, headers, data=None, timeout=60):
    """Make HTTP request using requests or urllib fallback."""
    if HAS_REQUESTS:
        try:
            if method == "POST":
                resp = requests.post(url, headers=headers, json=data, timeout=timeout)
            elif method == "GET":
                resp = requests.get(url, headers=headers, timeout=timeout)
            elif method == "DELETE":
                resp = requests.delete(url, headers=headers, timeout=timeout)
            else:
                resp = requests.get(url, headers=headers, timeout=timeout)
            try:
                body = resp.json() if resp.text else {}
            except Exception:
                body = {"raw": resp.text}
            return resp.status_code, body, resp
        except requests.exceptions.SSLError:
            if method == "POST":
                resp = requests.post(url, headers=headers, json=data, timeout=timeout, verify=False)
            elif method == "DELETE":
                resp = requests.delete(url, headers=headers, timeout=timeout, verify=False)
            else:
                resp = requests.get(url, headers=headers, timeout=timeout, verify=False)
            try:
                body = resp.json() if resp.text else {}
            except Exception:
                body = {"raw": resp.text}
            return resp.status_code, body, resp
    else:
        ctx = _get_ssl_context()
        req_data = json.dumps(data).encode("utf-8") if data else None
        req = urllib.request.Request(url, data=req_data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
                body = resp.read().decode("utf-8")
                return resp.status, json.loads(body) if body else {}, resp
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8")
            return e.code, json.loads(body) if body else {}, e


def _download_file(url, output_path, timeout=120):
    """Download a file from URL to local path."""
    if HAS_REQUESTS:
        try:
            resp = requests.get(url, stream=True, timeout=timeout)
            resp.raise_for_status()
        except (requests.exceptions.SSLError, Exception):
            resp = requests.get(url, stream=True, timeout=timeout, verify=False)
            resp.raise_for_status()
        with open(output_path, "wb") as f:
            for chunk in resp.iter_content(chunk_size=8192):
                f.write(chunk)
    else:
        ctx = _get_ssl_context()
        req = urllib.request.Request(url)
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
            with open(output_path, "wb") as f:
                while True:
                    chunk = resp.read(8192)
                    if not chunk:
                        break
                    f.write(chunk)


# ── Image encoding ──────────────────────────────────────────
def _resize_image_if_needed(image_path, max_size=2048, max_bytes=3 * 1024 * 1024):
    """Resize image if too large for the API. Returns path to processed image."""
    try:
        from PIL import Image
    except ImportError:
        try:
            import Image
        except ImportError:
            return image_path

    img = Image.open(image_path)
    w, h = img.size

    if w > max_size or h > max_size:
        ratio = min(max_size / w, max_size / h)
        new_w = int(w * ratio)
        new_h = int(h * ratio)
        img = img.resize((new_w, new_h), Image.LANCZOS)

    if img.mode in ("RGBA", "P"):
        img = img.convert("RGB")

    resized_path = image_path.rsplit(".", 1)[0] + "_resized.jpg"
    for quality in [90, 80, 70, 60]:
        img.save(resized_path, "JPEG", quality=quality)
        if os.path.getsize(resized_path) <= max_bytes:
            break

    return resized_path


def image_to_base64(image_path):
    """Convert a local image file to raw base64 string, resizing if needed."""
    processed_path = _resize_image_if_needed(image_path)

    with open(processed_path, "rb") as f:
        data = f.read()
    b64 = base64.b64encode(data).decode("utf-8")

    if processed_path != image_path and os.path.exists(processed_path):
        os.remove(processed_path)

    return b64


def get_image_extension(image_path):
    """Get the file extension without dot."""
    ext = os.path.splitext(image_path)[1].lower().lstrip(".")
    if ext in ("jpeg",):
        ext = "jpg"
    return ext


# ── Nuke image export ──────────────────────────────────────
MAX_EXPORT_SIZE = 2048


def _pick_writable_tmp_dir():
    """
    Pick a temp directory that we know is writable.
    Priority:
      1. ~/.nuke/MarbleXnuke_tmp/   (known-good, no AV/policy issues)
      2. tempfile.gettempdir()      (fallback)
      3. ~/MarbleXnuke_tmp/         (last-resort)
    Returns a path using forward slashes (Nuke-friendly).
    """
    candidates = [
        os.path.join(os.path.expanduser("~"), ".nuke", "MarbleXnuke_tmp"),
        tempfile.gettempdir(),
        os.path.join(os.path.expanduser("~"), "MarbleXnuke_tmp"),
    ]
    for d in candidates:
        try:
            if not os.path.isdir(d):
                os.makedirs(d, exist_ok=True)
            # write-test
            probe = os.path.join(d, ".marble_write_probe")
            with open(probe, "w") as f:
                f.write("ok")
            os.remove(probe)
            return d.replace("\\", "/")
        except Exception:
            continue
    # If nothing worked, return the first candidate anyway and let Nuke error out
    return candidates[0].replace("\\", "/")


def export_nuke_frame_to_image(node, frame=None):
    """
    Export the current frame from a Nuke node to a temporary JPEG file.
    Auto-resizes if image is larger than MAX_EXPORT_SIZE.
    Returns the path to the exported image.
    """
    import nuke

    if frame is None:
        frame = nuke.frame()

    tmp_dir = _pick_writable_tmp_dir()
    # Use PID + counter for uniqueness (time.time() can collide on rapid calls)
    unique = "{}_{}".format(os.getpid(), int(time.time() * 1000))
    tmp_path = "{}/marble_input_{}.jpg".format(tmp_dir, unique)

    w = node.width()
    h = node.height()
    needs_resize = (w > MAX_EXPORT_SIZE or h > MAX_EXPORT_SIZE)

    last_node = node
    reformat = None

    if needs_resize:
        reformat = nuke.nodes.Reformat()
        reformat.setInput(0, node)
        reformat["type"].setValue("to box")
        reformat["box_fixed"].setValue(True)
        ratio = min(MAX_EXPORT_SIZE / float(w), MAX_EXPORT_SIZE / float(h))
        new_w = int(w * ratio)
        new_h = int(h * ratio)
        reformat["box_width"].setValue(new_w)
        reformat["box_height"].setValue(new_h)
        reformat["resize"].setValue("fit")
        reformat["filter"].setValue("Lanczos4")
        last_node = reformat

    write = nuke.nodes.Write()
    write.setInput(0, last_node)
    write["file"].setValue(tmp_path)
    write["file_type"].setValue("jpeg")
    write["_jpeg_quality"].setValue(0.9)
    write["channels"].setValue("rgb")
    # create_directories is the attribute that makes Nuke mkdir before writing
    try:
        write["create_directories"].setValue(True)
    except Exception:
        pass

    try:
        nuke.execute(write, frame, frame)
    finally:
        nuke.delete(write)
        if reformat:
            nuke.delete(reformat)

    return tmp_path


# ── Marble API calls ────────────────────────────────────────
def generate_world(world_prompt, display_name=None, model="Marble 0.1-plus",
                   seed=None, tags=None, api_key=None):
    """
    Start world generation via the Marble API.

    Args:
        world_prompt: dict with 'type' and prompt-specific fields
        display_name: Optional display name (max 64 chars)
        model: Model to use
        seed: Optional random seed (0-4294967295)
        tags: Optional list of tags
        api_key: API key (uses saved config if None)

    Returns:
        dict with operation_id and timestamps
    """
    if not api_key:
        api_key = get_api_key()

    if not api_key:
        raise ValueError("No API key configured. Please set your World Labs API key.")

    url = "{}/worlds:generate".format(BASE_URL)

    headers = {
        "Content-Type": "application/json",
        "WLT-Api-Key": api_key,
    }

    payload = {
        "world_prompt": world_prompt,
        "model": model,
    }

    if display_name:
        payload["display_name"] = display_name[:64]

    if seed is not None and seed >= 0:
        payload["seed"] = seed

    if tags:
        payload["tags"] = tags

    status_code, response, _ = _make_request("POST", url, headers, payload, timeout=300)

    if status_code not in (200, 201):
        error_msg = response.get("error", {}).get("message", str(response))
        raise Exception("API Error ({}): {}".format(status_code, error_msg))

    return response


def get_operation_status(operation_id, api_key=None):
    """
    Poll the status of a world generation operation.

    Returns:
        dict with done, operation_id, response, error, etc.
    """
    if not api_key:
        api_key = get_api_key()

    url = "{}/operations/{}".format(BASE_URL, operation_id)

    headers = {
        "WLT-Api-Key": api_key,
    }

    status_code, response, _ = _make_request("GET", url, headers, timeout=30)

    if status_code != 200:
        error_msg = response.get("error", {}).get("message", str(response))
        raise Exception("API Error ({}): {}".format(status_code, error_msg))

    return response


def poll_operation_until_complete(operation_id, api_key=None, callback=None,
                                  poll_interval=5, max_wait=600):
    """
    Poll an operation until it completes or fails.

    Args:
        operation_id: The operation ID to poll
        api_key: API key
        callback: Optional callback function(status_str, progress_pct)
        poll_interval: Seconds between polls
        max_wait: Maximum seconds to wait

    Returns:
        dict with final operation response (including world data)
    """
    start_time = time.time()
    while True:
        elapsed = time.time() - start_time
        if elapsed > max_wait:
            raise TimeoutError("Operation timed out after {} seconds".format(max_wait))

        response = get_operation_status(operation_id, api_key)

        done = response.get("done", False)
        progress = min(95, int((elapsed / max_wait) * 100))

        if callback:
            status_str = "complete" if done else "generating"
            callback(status_str, progress)

        if done:
            # Check for error
            error = response.get("error")
            if error and error.get("code"):
                raise Exception("Generation failed: {} (code {})".format(
                    error.get("message", "Unknown error"), error.get("code")))

            if callback:
                callback("complete", 100)
            return response

        time.sleep(poll_interval)


def get_world(world_id, api_key=None):
    """
    Get a world's details by ID.

    Returns:
        dict with world_id, display_name, world_marble_url, assets, etc.
    """
    if not api_key:
        api_key = get_api_key()

    url = "{}/worlds/{}".format(BASE_URL, world_id)

    headers = {
        "WLT-Api-Key": api_key,
    }

    status_code, response, _ = _make_request("GET", url, headers, timeout=30)

    if status_code != 200:
        error_msg = response.get("error", {}).get("message", str(response))
        raise Exception("API Error ({}): {}".format(status_code, error_msg))

    return response


def list_worlds(page_size=20, page_token=None, status=None, model=None,
                sort_by=None, api_key=None):
    """
    List generated worlds.

    Args:
        page_size: Number of worlds per page (max 100)
        page_token: Token for next page
        status: Filter by status (e.g., "SUCCEEDED")
        model: Filter by model
        sort_by: Sort field (e.g., "created_at")
        api_key: API key

    Returns:
        dict with worlds list and pagination info
    """
    if not api_key:
        api_key = get_api_key()

    url = "{}/worlds:list".format(BASE_URL)

    headers = {
        "Content-Type": "application/json",
        "WLT-Api-Key": api_key,
    }

    payload = {
        "page_size": page_size,
    }

    if page_token:
        payload["page_token"] = page_token
    if status:
        payload["status"] = status
    if model:
        payload["model"] = model
    if sort_by:
        payload["sort_by"] = sort_by

    status_code, response, _ = _make_request("POST", url, headers, payload, timeout=30)

    if status_code != 200:
        error_msg = response.get("error", {}).get("message", str(response))
        raise Exception("API Error ({}): {}".format(status_code, error_msg))

    return response


def delete_world(world_id, api_key=None):
    """
    Delete a world by ID.

    Returns:
        dict with deletion confirmation
    """
    if not api_key:
        api_key = get_api_key()

    url = "{}/worlds/{}".format(BASE_URL, world_id)

    headers = {
        "WLT-Api-Key": api_key,
    }

    status_code, response, _ = _make_request("DELETE", url, headers, timeout=30)

    if status_code not in (200, 204):
        error_msg = response.get("error", {}).get("message", str(response))
        raise Exception("API Error ({}): {}".format(status_code, error_msg))

    return response


# ── Build world_prompt payloads ─────────────────────────────
def build_text_prompt(text_prompt, disable_recaption=False):
    """
    Build a WorldTextPrompt payload.

    Args:
        text_prompt: Text description of the desired world
        disable_recaption: If True, use text_prompt as-is without AI recaptioning

    Returns:
        dict for world_prompt parameter
    """
    prompt = {
        "type": "text",
        "text_prompt": text_prompt,
    }

    if disable_recaption:
        prompt["disable_recaption"] = True

    return prompt


def build_image_prompt(image_path, text_prompt=None, is_pano=False,
                       disable_recaption=False):
    """
    Build an ImagePrompt payload using DataBase64Reference.

    Args:
        image_path: Local path to the image file
        text_prompt: Optional text guidance
        is_pano: Whether the image is a panorama
        disable_recaption: If True, use text_prompt as-is

    Returns:
        dict for world_prompt parameter
    """
    b64_data = image_to_base64(image_path)
    ext = get_image_extension(image_path)

    prompt = {
        "type": "image",
        "image_prompt": {
            "source": "data_base64",
            "data_base64": b64_data,
            "extension": ext,
        },
    }

    if text_prompt:
        prompt["text_prompt"] = text_prompt

    if is_pano:
        prompt["is_pano"] = True

    if disable_recaption:
        prompt["disable_recaption"] = True

    return prompt


def build_multi_image_prompt(image_entries, text_prompt=None,
                              reconstruct_images=False,
                              disable_recaption=False):
    """
    Build a MultiImagePrompt payload for multi-image-to-world generation.

    Args:
        image_entries: List of dicts, each with:
            - "path": Local path to image file (required)
            - "azimuth": Optional azimuth angle in degrees (number or None)
        text_prompt: Optional text guidance
        reconstruct_images: If True, allows up to 8 images (reconstruction mode),
                            otherwise max 4 images
        disable_recaption: If True, use text_prompt as-is

    Returns:
        dict for world_prompt parameter with type "multi-image"
    """
    max_images = 8 if reconstruct_images else 4
    entries = image_entries[:max_images]

    multi_image_prompt = []
    for entry in entries:
        path = entry.get("path", "")
        if not path or not os.path.exists(path):
            continue

        b64_data = image_to_base64(path)
        ext = get_image_extension(path)

        item = {
            "content": {
                "source": "data_base64",
                "data_base64": b64_data,
                "extension": ext,
            }
        }

        azimuth = entry.get("azimuth")
        if azimuth is not None:
            item["azimuth"] = float(azimuth)

        multi_image_prompt.append(item)

    if not multi_image_prompt:
        raise ValueError("No valid images provided for multi-image prompt")

    prompt = {
        "type": "multi-image",
        "multi_image_prompt": multi_image_prompt,
    }

    if reconstruct_images:
        prompt["reconstruct_images"] = True

    if text_prompt:
        prompt["text_prompt"] = text_prompt

    if disable_recaption:
        prompt["disable_recaption"] = True

    return prompt


# ── Asset download helpers ──────────────────────────────────
def download_world_thumbnail(world_data, output_dir, prefix="marble_thumb"):
    """
    Download the thumbnail image from a world's assets.

    Returns:
        Path to downloaded image, or None if not available.
    """
    assets = world_data.get("assets", {})
    imagery = assets.get("imagery", {})
    thumb_url = assets.get("thumbnail_url") or imagery.get("pano_url")

    if not thumb_url:
        return None

    if not os.path.exists(output_dir):
        os.makedirs(output_dir)

    timestamp = int(time.time())
    ext = "jpg" if "pano_url" in str(thumb_url) else "png"
    output_path = os.path.join(output_dir, "{}_{}.{}".format(prefix, timestamp, ext))

    _download_file(thumb_url, output_path)
    return output_path


def download_world_pano(world_data, output_dir, prefix="marble_pano"):
    """
    Download the panorama image from a world's assets.

    Returns:
        Path to downloaded panorama, or None.
    """
    assets = world_data.get("assets", {})
    imagery = assets.get("imagery", {})
    pano_url = imagery.get("pano_url")

    if not pano_url:
        return None

    if not os.path.exists(output_dir):
        os.makedirs(output_dir)

    timestamp = int(time.time())
    output_path = os.path.join(output_dir, "{}_{}.jpg".format(prefix, timestamp))

    _download_file(pano_url, output_path)
    return output_path


def extract_world_url(operation_response):
    """
    Extract the world_marble_url and world_id from an operation response.

    Returns:
        tuple (world_id, world_marble_url) or (None, None)
    """
    response_data = operation_response.get("response", {})

    if isinstance(response_data, str):
        # Sometimes response is a string reference, need to parse
        try:
            response_data = json.loads(response_data)
        except (json.JSONDecodeError, TypeError):
            pass

    if isinstance(response_data, dict):
        world_id = response_data.get("world_id")
        world_url = response_data.get("world_marble_url")
        return world_id, world_url

    return None, None


# ── Splat download helpers ─────────────────────────────────
SPLAT_RESOLUTIONS = ["100k", "500k", "full"]


def get_splat_urls(world_data):
    """
    Extract all available splat (.spz) URLs from a world's assets.

    Returns:
        dict keyed by resolution label, e.g.:
        {"100k": "https://...", "500k": "https://...", "full": "https://..."}
    """
    assets = world_data.get("assets", {})
    splats = assets.get("splats", {})
    spz_urls = splats.get("spz_urls", {})

    # The API may return a list or dict of URLs at different resolutions
    if isinstance(spz_urls, dict):
        return spz_urls
    elif isinstance(spz_urls, list):
        # If it's a list, try to map by index or just return all
        result = {}
        for i, url in enumerate(spz_urls):
            if i < len(SPLAT_RESOLUTIONS):
                result[SPLAT_RESOLUTIONS[i]] = url
            else:
                result["extra_{}".format(i)] = url
        return result

    return {}


def get_ply_urls(world_data):
    """
    Extract all available PLY URLs from a world's assets.

    Returns:
        dict keyed by resolution label, e.g.:
        {"100k": "https://...", "500k": "https://...", "full": "https://..."}
    """
    assets = world_data.get("assets", {})
    splats = assets.get("splats", {})
    ply_urls = splats.get("ply_urls", {})

    if isinstance(ply_urls, dict):
        return ply_urls
    elif isinstance(ply_urls, list):
        result = {}
        for i, url in enumerate(ply_urls):
            if i < len(SPLAT_RESOLUTIONS):
                result[SPLAT_RESOLUTIONS[i]] = url
            else:
                result["extra_{}".format(i)] = url
        return result

    return {}


def _pick_best_url(url_dict, resolution=None):
    """Pick the best URL from a resolution-keyed dict."""
    if not url_dict:
        return None, None

    if resolution and resolution in url_dict:
        return url_dict[resolution], resolution

    # Pick highest available: full > 500k > 100k
    for res in reversed(SPLAT_RESOLUTIONS):
        if res in url_dict:
            return url_dict[res], res

    # Fallback: first available
    chosen_res = list(url_dict.keys())[0]
    return url_dict[chosen_res], chosen_res


def download_world_ply(world_data, output_dir, prefix="marble_splat",
                       resolution=None):
    """
    Download a Gaussian Splat as PLY directly from the Marble API.

    Returns:
        Path to downloaded .ply file, or None if PLY not available.
    """
    ply_urls = get_ply_urls(world_data)
    url, chosen_res = _pick_best_url(ply_urls, resolution)

    if not url:
        return None

    if not os.path.exists(output_dir):
        os.makedirs(output_dir)

    timestamp = int(time.time())
    filename = "{}_{}_{}.ply".format(prefix, chosen_res, timestamp)
    output_path = os.path.join(output_dir, filename)

    _download_file(url, output_path)
    return output_path


def download_world_splats(world_data, output_dir, prefix="marble_splat",
                          resolution=None):
    """
    Download splat (.spz) files from a world's assets.

    Args:
        world_data: World data dict from get_world()
        output_dir: Directory to save files
        prefix: Filename prefix
        resolution: Specific resolution to download ("100k", "500k", "full")
                    If None, downloads the highest available resolution.

    Returns:
        Path to downloaded .spz file, or None if not available.
    """
    splat_urls = get_splat_urls(world_data)
    url, chosen_res = _pick_best_url(splat_urls, resolution)

    if not url:
        return None

    if not os.path.exists(output_dir):
        os.makedirs(output_dir)

    timestamp = int(time.time())
    filename = "{}_{}_{}.spz".format(prefix, chosen_res, timestamp)
    output_path = os.path.join(output_dir, filename)

    _download_file(url, output_path)
    return output_path


def convert_spz_to_ply(spz_path, ply_path=None):
    """
    Convert an SPZ file to PLY format for Nuke compatibility.

    Tries multiple methods in order:
    1. Niantic's spz Python library (pip install spz)
    2. 3dgsconverter CLI tool
    3. Built-in pure Python decoder (basic)

    Args:
        spz_path: Path to input .spz file
        ply_path: Path to output .ply file (auto-generated if None)

    Returns:
        Path to the PLY file, or None if conversion failed.
        Also returns a status message as second element.
    """
    if ply_path is None:
        ply_path = spz_path.rsplit(".", 1)[0] + ".ply"

    # ── Method 1: Niantic spz Python library ──────────────
    try:
        import spz
        gaussians = spz.load(spz_path)
        spz.save_ply(gaussians, ply_path)
        return ply_path, "Converted via spz library"
    except ImportError:
        pass
    except Exception as e:
        pass

    # ── Method 2: 3dgsconverter CLI ──────────────────────
    try:
        import subprocess
        result = subprocess.run(
            ["3dgsconverter", "-i", spz_path, "-o", ply_path, "-f", "3dgs"],
            capture_output=True, text=True, timeout=120
        )
        if result.returncode == 0 and os.path.exists(ply_path):
            return ply_path, "Converted via 3dgsconverter"
    except (FileNotFoundError, subprocess.TimeoutExpired, Exception):
        pass

    # ── Method 3: Built-in pure Python SPZ decoder ────────
    try:
        ply_result = _decode_spz_to_ply(spz_path, ply_path)
        if ply_result:
            return ply_path, "Converted via built-in decoder"
    except Exception as e:
        return None, "All conversion methods failed: {}".format(str(e))

    return None, "No SPZ conversion tool available. Install: pip install spz"


def _decode_spz_to_ply(spz_path, ply_path):
    """
    Pure Python SPZ to PLY converter.
    Decodes the gzipped SPZ format and writes a standard Gaussian Splat PLY.

    Based on the Niantic SPZ specification:
    - Header: 16 bytes (magic, version, numPoints, shDegree, fractionalBits, flags)
    - Data: positions (24-bit fixed), alphas (int8), colors (int8×3),
            scales (uint8×3), rotations (smallest-three), SH coefficients
    """
    import gzip
    import struct
    import math

    with open(spz_path, "rb") as f:
        raw = f.read()

    # Decompress gzip
    try:
        data = gzip.decompress(raw)
    except Exception:
        # Maybe it's not gzipped (raw SPZ?)
        data = raw

    if len(data) < 16:
        raise ValueError("SPZ file too small: {} bytes".format(len(data)))

    # ── Parse header ────────────────────────────────────
    magic = struct.unpack_from("<I", data, 0)[0]
    if magic != 0x5053474E:
        raise ValueError("Invalid SPZ magic: 0x{:08X}".format(magic))

    version = struct.unpack_from("<I", data, 4)[0]
    num_points = struct.unpack_from("<I", data, 8)[0]
    sh_degree = struct.unpack_from("<B", data, 12)[0]
    fractional_bits = struct.unpack_from("<B", data, 13)[0]
    flags = struct.unpack_from("<B", data, 14)[0]

    if num_points == 0:
        raise ValueError("SPZ contains 0 points")

    # Number of SH coefficients per point (beyond DC)
    sh_coeffs_per_point = 0
    if sh_degree >= 1:
        sh_coeffs_per_point = 9   # 3 channels × 3 coeffs
    if sh_degree >= 2:
        sh_coeffs_per_point = 24  # 3 channels × 8 coeffs
    if sh_degree >= 3:
        sh_coeffs_per_point = 45  # 3 channels × 15 coeffs

    offset = 16  # After header

    # ── Read positions (24-bit signed fixed-point × 3) ──
    positions = []
    frac_scale = float(1 << fractional_bits)

    for i in range(num_points):
        coords = []
        for _ in range(3):
            # 3 bytes little-endian signed integer
            b0 = data[offset]
            b1 = data[offset + 1]
            b2 = data[offset + 2]
            val = b0 | (b1 << 8) | (b2 << 16)
            # Sign extend from 24-bit
            if val & 0x800000:
                val -= 0x1000000
            coords.append(val / frac_scale)
            offset += 3
        positions.append(coords)

    # ── Read alphas (uint8, quantized opacity → logit) ──
    alphas = []
    for i in range(num_points):
        raw = data[offset]  # uint8: 0=transparent, 255=opaque
        # Convert quantized opacity to logit (inverse sigmoid)
        # 3DGS PLY stores opacity as logit value
        a = raw / 255.0
        a = max(0.001, min(0.999, a))  # clamp to avoid log(0)
        alphas.append(math.log(a / (1.0 - a)))
        offset += 1

    # ── Read colors DC (uint8 × 3 → SH DC coefficients) ─
    _SH_C0 = 0.28209479177387814
    colors = []
    for i in range(num_points):
        r = data[offset]      # uint8 [0-255]
        g = data[offset + 1]
        b = data[offset + 2]
        # Decode: color_byte/255 = 0.5 + SH_C0 * sh_dc
        # So:     sh_dc = (color_byte/255 - 0.5) / SH_C0
        colors.append([
            (r / 255.0 - 0.5) / _SH_C0,
            (g / 255.0 - 0.5) / _SH_C0,
            (b / 255.0 - 0.5) / _SH_C0,
        ])
        offset += 3

    # ── Read scales (uint8 × 3, log-encoded) ──────────
    scales = []
    for i in range(num_points):
        sx = data[offset]
        sy = data[offset + 1]
        sz = data[offset + 2]
        # Dequantize: map uint8 [0,255] to log-scale [-10, 5]
        scales.append([
            (sx / 255.0) * 15.0 - 10.0,
            (sy / 255.0) * 15.0 - 10.0,
            (sz / 255.0) * 15.0 - 10.0,
        ])
        offset += 3

    # ── Read rotations (smallest-three compression) ───
    # Auto-detect rotation byte size from remaining data
    remaining_bytes = len(data) - offset
    sh_total_bytes = num_points * sh_coeffs_per_point  # SH comes after rotations
    rot_total_bytes = remaining_bytes - sh_total_bytes
    bytes_per_rot = rot_total_bytes // num_points if num_points > 0 else 3

    # Clamp to known valid sizes
    if bytes_per_rot not in (3, 4):
        bytes_per_rot = 3  # Default to 3-byte (standard Niantic SPZ)

    rotations = []
    _SQRT_HALF = 0.7071067811865476  # 1/sqrt(2)

    for i in range(num_points):
        if bytes_per_rot == 3:
            # 3-byte smallest-three: 24 bits total
            # bits [1:0]   = index of largest (omitted) component
            # bits [8:2]   = component A (7-bit signed)
            # bits [15:9]  = component B (7-bit signed)
            # bits [22:16] = component C (7-bit signed)
            # bit  [23]    = unused
            b0 = data[offset]
            b1 = data[offset + 1]
            b2 = data[offset + 2]
            packed = b0 | (b1 << 8) | (b2 << 16)
            offset += 3

            idx = packed & 0x3
            v0 = (packed >> 2) & 0x7F
            v1 = (packed >> 9) & 0x7F
            v2 = (packed >> 16) & 0x7F

            # Sign-extend from 7 bits
            if v0 & 0x40:
                v0 -= 128
            if v1 & 0x40:
                v1 -= 128
            if v2 & 0x40:
                v2 -= 128

            # Normalize: 7-bit signed range [-64,63] maps to [-1/sqrt(2), 1/sqrt(2)]
            scale = _SQRT_HALF / 63.0
            raw_vals = [v0 * scale, v1 * scale, v2 * scale]

        else:
            # 4-byte smallest-three: 32 bits
            # bits [29:0]  = 3 × 10-bit signed components
            # bits [31:30] = index of largest component
            packed = struct.unpack_from("<I", data, offset)[0]
            offset += 4

            idx = (packed >> 30) & 0x3
            raw_vals = []
            for j in range(3):
                v = (packed >> (j * 10)) & 0x3FF
                if v & 0x200:
                    v -= 0x400
                raw_vals.append(v / 511.0)

        # Reconstruct full quaternion from smallest-three
        quat = [0.0, 0.0, 0.0, 0.0]
        ci = 0
        for j in range(4):
            if j == idx:
                continue
            quat[j] = raw_vals[ci]
            ci += 1

        sum_sq = quat[0]**2 + quat[1]**2 + quat[2]**2 + quat[3]**2
        remainder = max(0.0, 1.0 - sum_sq)
        quat[idx] = math.sqrt(remainder)
        rotations.append(quat)

    # ── Read SH coefficients (int8, optional) ─────────
    sh_rest = []
    if sh_coeffs_per_point > 0 and offset + num_points * sh_coeffs_per_point <= len(data):
        for i in range(num_points):
            coeffs = []
            for j in range(sh_coeffs_per_point):
                val = struct.unpack_from("<b", data, offset)[0]
                coeffs.append(val / 128.0)
                offset += 1
            sh_rest.append(coeffs)

    # ── Write PLY ──────────────────────────────────────
    # Build property list
    props = [
        "x", "y", "z",
        "f_dc_0", "f_dc_1", "f_dc_2",
        "opacity",
        "scale_0", "scale_1", "scale_2",
        "rot_0", "rot_1", "rot_2", "rot_3",
    ]

    # Add SH rest properties
    for j in range(sh_coeffs_per_point):
        props.append("f_rest_{}".format(j))

    # Write header
    header_lines = [
        "ply",
        "format binary_little_endian 1.0",
        "element vertex {}".format(num_points),
    ]
    for prop in props:
        header_lines.append("property float {}".format(prop))
    header_lines.append("end_header")
    header_str = "\n".join(header_lines) + "\n"

    with open(ply_path, "wb") as f:
        f.write(header_str.encode("ascii"))

        for i in range(num_points):
            # Position
            f.write(struct.pack("<fff",
                                positions[i][0], positions[i][1], positions[i][2]))
            # Color DC (SH coefficients)
            f.write(struct.pack("<fff",
                                colors[i][0], colors[i][1], colors[i][2]))
            # Opacity
            f.write(struct.pack("<f", alphas[i]))
            # Scales
            f.write(struct.pack("<fff",
                                scales[i][0], scales[i][1], scales[i][2]))
            # Rotation quaternion
            f.write(struct.pack("<ffff",
                                rotations[i][0], rotations[i][1],
                                rotations[i][2], rotations[i][3]))
            # SH rest
            if sh_rest and i < len(sh_rest):
                for val in sh_rest[i]:
                    f.write(struct.pack("<f", val))
            elif sh_coeffs_per_point > 0:
                for _ in range(sh_coeffs_per_point):
                    f.write(struct.pack("<f", 0.0))

    return True
