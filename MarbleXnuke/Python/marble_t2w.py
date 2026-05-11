"""
MarbleXnuke - Text-to-World Node
Creates a Nuke node that generates a 3D world from a text prompt
using the World Labs Marble API.
"""

import nuke
import os
import time
import threading
import tempfile
import webbrowser

import marble_common as mc

# ── Node Creation ───────────────────────────────────────────

def create_marble_t2w_node():
    """Create the Marble Text-to-World node in the Node Graph."""
    node = nuke.createNode("NoOp", inpanel=False)
    node.setName("MarbleT2W")
    node["label"].setValue("[value prompt]")

    # ── Tab: Marble T2W ──────────────────────────────────────
    tab = nuke.Tab_Knob("marble_tab", "Marble T2W")
    node.addKnob(tab)

    # Logo banner
    logo_path = os.environ.get("MARBLE_LOGO_PATH", "")
    if logo_path and os.path.exists(logo_path):
        logo_html = '<img src="{}">  <b>Marble</b> — Text to World'.format(logo_path)
    else:
        logo_html = '<b>Marble</b> — Text to World'
    logo_knob = nuke.Text_Knob("logo_banner", "", logo_html)
    node.addKnob(logo_knob)

    # Divider: API Settings
    div_api = nuke.Text_Knob("div_api", "", "<b>API Settings</b>")
    node.addKnob(div_api)

    # API Key
    api_key_knob = nuke.String_Knob("api_key", "API Key")
    api_key_knob.setTooltip(
        "Your World Labs API key.\n"
        "Get one at: https://platform.worldlabs.ai/apiKeys"
    )
    node.addKnob(api_key_knob)

    saved_key = mc.get_api_key()
    if saved_key:
        api_key_knob.setValue(saved_key)

    save_key_btn = nuke.PyScript_Knob("save_key_btn", "Save API Key")
    save_key_btn.setCommand("")
    node.addKnob(save_key_btn)

    # Divider: Model
    div_model = nuke.Text_Knob("div_model", "", "<b>Model</b>")
    node.addKnob(div_model)

    all_models = list(mc.MODELS.keys())
    model_knob = nuke.Enumeration_Knob("model", "Model", all_models)
    model_knob.setTooltip(
        "Select the Marble model variant.\n"
        "- Marble 0.1-plus: Higher quality, more detailed worlds\n"
        "- Marble 0.1-mini: Faster generation, good for iteration"
    )
    node.addKnob(model_knob)

    # Divider: Prompt
    div_prompt = nuke.Text_Knob("div_prompt", "", "<b>Prompt</b>")
    node.addKnob(div_prompt)

    prompt_knob = nuke.Multiline_Eval_String_Knob("prompt", "Prompt")
    prompt_knob.setTooltip(
        "Describe the 3D world you want to generate.\n"
        "Be descriptive about the environment, lighting, atmosphere, and style.\n"
        "Example: 'A mystical forest with glowing mushrooms and a winding river at dusk'"
    )
    node.addKnob(prompt_knob)

    disable_recap_knob = nuke.Boolean_Knob("disable_recaption", "Disable Recaption")
    disable_recap_knob.setTooltip(
        "If enabled, your prompt is used as-is without AI recaptioning.\n"
        "Useful for precise control over the world description."
    )
    disable_recap_knob.setFlag(nuke.STARTLINE)
    node.addKnob(disable_recap_knob)

    # Divider: Parameters
    div_params = nuke.Text_Knob("div_params", "", "<b>Parameters</b>")
    node.addKnob(div_params)

    # Display Name
    display_name_knob = nuke.String_Knob("display_name", "Display Name")
    display_name_knob.setTooltip("Optional name for the generated world (max 64 chars)")
    node.addKnob(display_name_knob)

    # Seed
    seed_knob = nuke.Int_Knob("seed", "Seed")
    seed_knob.setValue(-1)
    seed_knob.setTooltip(
        "Random seed for reproducibility.\n"
        "-1 = random seed each time.\n"
        "Range: 0 - 4294967295"
    )
    node.addKnob(seed_knob)

    # Tags
    tags_knob = nuke.String_Knob("tags", "Tags")
    tags_knob.setTooltip("Comma-separated tags for organizing worlds (e.g., 'forest, dark, fantasy')")
    node.addKnob(tags_knob)

    # Divider: Output
    div_output = nuke.Text_Knob("div_output", "", "<b>Output</b>")
    node.addKnob(div_output)

    out_dir_knob = nuke.File_Knob("output_dir", "Output Directory")
    script_dir = nuke.root().name()
    if script_dir and script_dir != "Root":
        default_out = os.path.join(os.path.dirname(script_dir), "MarbleOutput")
    else:
        default_out = os.path.join(tempfile.gettempdir(), "MarbleOutput")
    out_dir_knob.setValue(default_out)
    node.addKnob(out_dir_knob)

    prefix_knob = nuke.String_Knob("output_prefix", "Filename Prefix")
    prefix_knob.setValue("marble_t2w")
    node.addKnob(prefix_knob)

    auto_read_knob = nuke.Boolean_Knob("auto_read", "Auto-create Read Node (thumbnail)")
    auto_read_knob.setValue(True)
    auto_read_knob.setFlag(nuke.STARTLINE)
    auto_read_knob.setTooltip("Automatically create a Read node with the world's thumbnail")
    node.addKnob(auto_read_knob)

    auto_open_knob = nuke.Boolean_Knob("auto_open_browser", "Open World in Browser")
    auto_open_knob.setValue(True)
    auto_open_knob.setTooltip("Automatically open the generated world in your web browser")
    node.addKnob(auto_open_knob)

    # Divider: Generate
    div_exec = nuke.Text_Knob("div_exec", "", "<b>Generate</b>")
    node.addKnob(div_exec)

    gen_btn = nuke.PyScript_Knob("generate_btn", "Generate World")
    gen_btn.setCommand("")
    gen_btn.setTooltip("Start world generation with current settings")
    node.addKnob(gen_btn)

    status_knob = nuke.String_Knob("status", "Status")
    status_knob.setValue("Ready")
    status_knob.setEnabled(False)
    node.addKnob(status_knob)

    progress_knob = nuke.Double_Knob("progress", "Progress")
    progress_knob.setRange(0, 100)
    progress_knob.setValue(0)
    progress_knob.setEnabled(False)
    node.addKnob(progress_knob)

    operation_id_knob = nuke.String_Knob("operation_id", "Operation ID")
    operation_id_knob.setValue("")
    node.addKnob(operation_id_knob)

    world_id_knob = nuke.String_Knob("world_id", "World ID")
    world_id_knob.setValue("")
    node.addKnob(world_id_knob)

    world_url_knob = nuke.String_Knob("world_url", "World URL")
    world_url_knob.setValue("")
    node.addKnob(world_url_knob)

    open_url_btn = nuke.PyScript_Knob("open_url_btn", "Open World URL")
    open_url_btn.setCommand("")
    node.addKnob(open_url_btn)

    # Divider: Gaussian Splats
    div_splats = nuke.Text_Knob("div_splats", "", "<b>Gaussian Splats</b>")
    node.addKnob(div_splats)

    splat_res_knob = nuke.Enumeration_Knob("splat_resolution", "Splat Resolution",
                                            ["full", "500k", "100k"])
    splat_res_knob.setValue(0)  # Default full resolution
    splat_res_knob.setTooltip("Resolution of Gaussian Splats to download")
    node.addKnob(splat_res_knob)

    view_splats_btn = nuke.PyScript_Knob("view_splats_btn", "View Splats in 3D")
    view_splats_btn.setCommand("")
    view_splats_btn.setTooltip(
        "Download Gaussian Splats and create a 3D viewer in Nuke.\n"
        "Requires a completed generation (World ID must be set)."
    )
    node.addKnob(view_splats_btn)

    # No input needed for T2W
    node["hide_input"].setValue(True)

    # Gold tile color for Marble T2W
    node["tile_color"].setValue(0xC8A030FF)

    # Set node icon
    logo_path = os.environ.get("MARBLE_LOGO_PATH", "MarbleXnuke/Logo.png")
    if os.path.exists(logo_path):
        node["icon"].setValue(logo_path)
    else:
        node["icon"].setValue("MarbleXnuke/Logo.png")

    node["knobChanged"].setValue("import marble_t2w; marble_t2w._knob_changed()")

    return node


# ── Knob Changed Callback ──────────────────────────────────

def _knob_changed():
    node = nuke.thisNode()
    knob = nuke.thisKnob()

    if knob.name() == "save_key_btn":
        _save_api_key(node)
    elif knob.name() == "generate_btn":
        _start_generation(node)
    elif knob.name() == "open_url_btn":
        _open_world_url(node)
    elif knob.name() == "view_splats_btn":
        _view_splats(node)


def _save_api_key(node):
    key = node["api_key"].value()
    if key:
        mc.set_api_key(key)
        nuke.message("API key saved successfully!")
    else:
        nuke.message("Please enter an API key first.")


def _open_world_url(node):
    url = node["world_url"].value()
    if url:
        webbrowser.open(url)
    else:
        nuke.message("No world URL available. Generate a world first.")


# ── Generation Logic ────────────────────────────────────────

def _start_generation(node):
    """Start the T2W generation process."""
    # Validate
    api_key = node["api_key"].value()
    if not api_key:
        api_key = mc.get_api_key()
    if not api_key:
        nuke.message(
            "No API key set!\n\n"
            "Please enter your World Labs API key and click 'Save API Key'.\n"
            "Get one at: https://platform.worldlabs.ai/apiKeys"
        )
        return

    prompt = node["prompt"].value()
    if not prompt.strip():
        nuke.message("Please enter a prompt describing the 3D world you want to generate.")
        return

    # Get parameters
    model_name = node["model"].enumName(int(node["model"].getValue()))
    model_id = mc.MODELS.get(model_name, "Marble 0.1-plus")
    display_name = node["display_name"].value().strip()
    seed = int(node["seed"].getValue())
    disable_recaption = node["disable_recaption"].value()
    output_dir = node["output_dir"].value()
    prefix = node["output_prefix"].value()
    auto_open = node["auto_open_browser"].value()

    # Parse tags
    tags_str = node["tags"].value().strip()
    tags = [t.strip() for t in tags_str.split(",") if t.strip()] if tags_str else None

    node["status"].setValue("Preparing...")
    node["progress"].setValue(0)

    # Defer execution to escape knobChanged lock
    def _deferred_start():
        def _launch():
            node["status"].setValue("Starting generation...")
            thread = threading.Thread(
                target=_run_t2w_api,
                args=(node, api_key, model_id, prompt, disable_recaption,
                      display_name, seed, tags, output_dir, prefix, auto_open),
                daemon=True
            )
            thread.start()
        nuke.executeInMainThread(_launch)

    timer = threading.Timer(0.1, _deferred_start)
    timer.start()


def _run_t2w_api(node, api_key, model_id, prompt, disable_recaption,
                  display_name, seed, tags, output_dir, prefix, auto_open):
    """Run the T2W API calls in a background thread."""
    try:
        # 1. Build prompt payload
        nuke.executeInMainThread(
            lambda: node["status"].setValue("Building API request...")
        )

        world_prompt = mc.build_text_prompt(prompt, disable_recaption=disable_recaption)

        # Handle seed
        seed_val = seed if seed >= 0 else None

        # 2. Submit generation
        nuke.executeInMainThread(
            lambda: node["status"].setValue("Submitting to Marble API...")
        )

        response = mc.generate_world(
            world_prompt=world_prompt,
            display_name=display_name or None,
            model=model_id,
            seed=seed_val,
            tags=tags,
            api_key=api_key
        )

        operation_id = response.get("operation_id", "")

        nuke.executeInMainThread(
            lambda: node["operation_id"].setValue(str(operation_id))
        )

        # 3. Poll for completion
        def _update_progress(status, progress):
            nuke.executeInMainThread(
                lambda: (
                    node["status"].setValue("Generating... ({})".format(status)),
                    node["progress"].setValue(progress)
                )
            )

        result = mc.poll_operation_until_complete(
            operation_id, api_key=api_key, callback=_update_progress
        )

        # 4. Extract world info
        world_id, world_url = mc.extract_world_url(result)

        nuke.executeInMainThread(
            lambda: (
                node["world_id"].setValue(str(world_id or "")),
                node["world_url"].setValue(str(world_url or ""))
            )
        )

        # 5. Get full world data for assets
        world_data = None
        if world_id:
            try:
                world_data = mc.get_world(world_id, api_key=api_key)
            except Exception:
                # Fall back to operation response data
                world_data = result.get("response", {})

        # 6. Download thumbnail
        thumb_path = None
        if world_data:
            nuke.executeInMainThread(
                lambda: node["status"].setValue("Downloading thumbnail...")
            )
            thumb_path = mc.download_world_thumbnail(world_data, output_dir, prefix)

        # ── 7. Auto-download Gaussian Splat → PLY ─────────────
        ply_file = None
        splat_debug = ""
        if world_data and world_id:
            nuke.executeInMainThread(
                lambda: node["status"].setValue("Downloading Gaussian Splat...")
            )
            nuke.executeInMainThread(
                lambda: node["progress"].setValue(75)
            )

            try:
                res_idx = [0]
                def _get_res():
                    res_idx[0] = int(node["splat_resolution"].getValue())
                nuke.executeInMainThread(_get_res)
                time.sleep(0.1)
                res_map = {0: "full", 1: "500k", 2: "100k"}
                resolution = res_map.get(res_idx[0], "500k")
            except Exception:
                resolution = "500k"

            for attempt in range(4):
                try:
                    if attempt > 0:
                        wait_secs = 15 * attempt
                        nuke.executeInMainThread(
                            lambda a=attempt, w=wait_secs: node["status"].setValue(
                                "Splats not ready, retrying in {}s... ({}/4)".format(w, a + 1)
                            )
                        )
                        time.sleep(wait_secs)
                        try:
                            world_data = mc.get_world(world_id, api_key=api_key)
                        except Exception:
                            pass

                    # ── Try 1: Direct PLY download ─────────────
                    ply_urls = mc.get_ply_urls(world_data)
                    if ply_urls:
                        nuke.executeInMainThread(
                            lambda a=attempt: node["status"].setValue(
                                "Downloading PLY directly... ({}/4)".format(a + 1)
                            )
                        )
                        ply_path = mc.download_world_ply(
                            world_data, output_dir,
                            prefix="{}_splat".format(prefix),
                            resolution=resolution
                        )
                        if ply_path and os.path.isfile(ply_path) and os.path.getsize(ply_path) > 200:
                            ply_file = ply_path
                            splat_debug = "Direct PLY: {} ({} bytes)".format(
                                os.path.basename(ply_path), os.path.getsize(ply_path))
                            break

                    # ── Try 2: SPZ + convert ───────────────────
                    splat_urls = mc.get_splat_urls(world_data)
                    if not splat_urls and not ply_urls:
                        splat_debug = "No splat URLs (attempt {})".format(attempt + 1)
                        continue
                    if not splat_urls:
                        splat_debug = "PLY download failed, no SPZ fallback (attempt {})".format(attempt + 1)
                        continue

                    nuke.executeInMainThread(
                        lambda a=attempt: node["status"].setValue(
                            "Downloading SPZ... ({}/4)".format(a + 1)
                        )
                    )

                    spz_path = mc.download_world_splats(
                        world_data, output_dir,
                        prefix="{}_splat".format(prefix),
                        resolution=resolution
                    )

                    if not spz_path or not os.path.isfile(spz_path):
                        splat_debug = "No file after download (attempt {})".format(attempt + 1)
                        continue
                    fsize = os.path.getsize(spz_path)
                    if fsize < 200:
                        splat_debug = "SPZ too small: {} bytes".format(fsize)
                        try:
                            os.remove(spz_path)
                        except Exception:
                            pass
                        continue

                    nuke.executeInMainThread(
                        lambda: node["status"].setValue("Converting SPZ to PLY...")
                    )
                    nuke.executeInMainThread(
                        lambda: node["progress"].setValue(90)
                    )

                    ply_path, conv_msg = mc.convert_spz_to_ply(spz_path)
                    if ply_path and os.path.isfile(ply_path) and os.path.getsize(ply_path) > 200:
                        ply_file = ply_path
                        splat_debug = "PLY OK: {} ({})".format(os.path.basename(ply_path), conv_msg)
                        break
                    else:
                        splat_debug = "PLY conversion failed: {}".format(conv_msg)

                except Exception as e:
                    splat_debug = "Error attempt {}: {}".format(attempt + 1, str(e)[:80])

            if not ply_file:
                nuke.executeInMainThread(
                    lambda d=splat_debug: node["status"].setValue(
                        "World OK — splat: " + d[:80]
                    )
                )

        def _cleanup_old_auto_nodes():
            for n in nuke.allNodes():
                if n.name().startswith("Marble_Splat_Auto"):
                    try:
                        nuke.delete(n)
                    except Exception:
                        pass

        # 8. Create Read node, GeoImport (PLY), and finish
        def _create_output():
            node["progress"].setValue(100)

            base_x = int(node.xpos())
            base_y = int(node.ypos())

            if thumb_path and node["auto_read"].value():
                read = nuke.nodes.Read()
                read["file"].setValue(thumb_path)
                read.setName("MarbleT2W_Thumb")
                read.setXYpos(base_x + 150, base_y)

            if ply_file:
                ply_fwd = ply_file.replace("\\", "/")
                _cleanup_old_auto_nodes()

                try:
                    geo = nuke.createNode("GeoImport", inpanel=False)
                    geo["file"].setValue(ply_fwd)
                    geo.setName("Marble_Splat_Auto")
                    geo["label"].setValue(os.path.basename(ply_file))
                    geo.setXYpos(base_x + 150, base_y + 200)
                    node["status"].setValue("Complete! PLY in GeoImport — view + Tab")
                except Exception:
                    node["status"].setValue("Complete! PLY at: " + ply_fwd)
            else:
                node["status"].setValue("Complete! ({})".format(splat_debug[:60]))

            if auto_open and world_url:
                webbrowser.open(world_url)

            msg = "World generated successfully!\n\n"
            if world_id:
                msg += "World ID: {}\n".format(world_id)
            if world_url:
                msg += "URL: {}\n".format(world_url)
            if thumb_path:
                msg += "Thumbnail: {}\n".format(thumb_path)
            if ply_file:
                msg += "\nGaussian Splat (PLY): {}\n".format(ply_file.replace("\\", "/"))
                msg += "  -> GeoImport created. Select it, view + Tab for 3D.\n"
            else:
                msg += "\nSplat: {}\n".format(splat_debug)
                msg += "Click 'View Splats in 3D' to retry later.\n"

            nuke.message(msg)

        nuke.executeInMainThread(_create_output)

    except Exception as e:
        error_msg = str(e)
        nuke.executeInMainThread(
            lambda: (
                node["status"].setValue("Error: " + error_msg[:80]),
                nuke.message("Marble T2W Error:\n\n" + error_msg)
            )
        )


def _view_splats(node):
    """Download splat → convert to PLY → create GeoImport. One click."""
    world_id = node["world_id"].value().strip()
    if not world_id:
        nuke.message("No World ID. Generate a world first.")
        return

    api_key = node["api_key"].value() or mc.get_api_key()
    if not api_key:
        nuke.message("No API key set!")
        return

    output_dir = node["output_dir"].value()
    res_idx = int(node["splat_resolution"].getValue())
    res_map = {0: "full", 1: "500k", 2: "100k"}
    resolution = res_map.get(res_idx, "500k")

    node["status"].setValue("Fetching splats...")

    def _deferred():
        def _do():
            thread = threading.Thread(
                target=_view_splats_thread,
                args=(node, api_key, world_id, output_dir, resolution),
                daemon=True
            )
            thread.start()
        nuke.executeInMainThread(_do)

    timer = threading.Timer(0.1, _deferred)
    timer.start()


def _view_splats_thread(node, api_key, world_id, output_dir, resolution):
    """Background: download PLY (or SPZ→PLY) → create GeoImport."""
    try:
        nuke.executeInMainThread(
            lambda: node["status"].setValue("Fetching world data...")
        )
        world_data = mc.get_world(world_id, api_key=api_key)

        ply_path = None

        # Try direct PLY download first
        ply_urls = mc.get_ply_urls(world_data)
        if ply_urls:
            nuke.executeInMainThread(
                lambda: node["status"].setValue("Downloading PLY directly ({})...".format(resolution))
            )
            ply_path = mc.download_world_ply(
                world_data, output_dir,
                prefix="marble_splat_{}".format(world_id[:8]),
                resolution=resolution
            )
            if ply_path and os.path.isfile(ply_path) and os.path.getsize(ply_path) > 200:
                pass  # Success
            else:
                ply_path = None

        # Fallback: SPZ + convert
        if not ply_path:
            splat_urls = mc.get_splat_urls(world_data)
            if not splat_urls and not ply_urls:
                nuke.executeInMainThread(
                    lambda: (
                        node["status"].setValue("No splats available yet"),
                        nuke.message("Splats not ready.\nWait a minute and try again.")
                    )
                )
                return

            if not splat_urls:
                nuke.executeInMainThread(
                    lambda: (
                        node["status"].setValue("PLY download failed, no SPZ fallback"),
                        nuke.message("PLY download failed and no SPZ available.")
                    )
                )
                return

            nuke.executeInMainThread(
                lambda: node["status"].setValue("Downloading SPZ ({})...".format(resolution))
            )
            spz_path = mc.download_world_splats(
                world_data, output_dir,
                prefix="marble_splat_{}".format(world_id[:8]),
                resolution=resolution
            )
            if not spz_path or not os.path.isfile(spz_path) or os.path.getsize(spz_path) < 200:
                nuke.executeInMainThread(
                    lambda: (
                        node["status"].setValue("SPZ download failed"),
                        nuke.message("Failed to download SPZ.\nTry again in a moment.")
                    )
                )
                return

            nuke.executeInMainThread(
                lambda: node["status"].setValue("Converting SPZ to PLY...")
            )
            ply_path, conv_msg = mc.convert_spz_to_ply(spz_path)

            if not ply_path or not os.path.isfile(ply_path):
                nuke.executeInMainThread(
                    lambda: (
                        node["status"].setValue("PLY conversion failed: " + conv_msg[:50]),
                        nuke.message(
                            "PLY conversion failed.\n\n" + conv_msg + "\n\n"
                            "SPZ at: " + spz_path.replace("\\", "/")
                        )
                    )
                )
                return

        ply_fwd = ply_path.replace("\\", "/")

        def _create_geo():
            for n in nuke.allNodes():
                if n.name().startswith("Marble_Splat_Auto"):
                    try:
                        nuke.delete(n)
                    except Exception:
                        pass

            geo = nuke.createNode("GeoImport", inpanel=False)
            geo["file"].setValue(ply_fwd)
            geo.setName("Marble_Splat_Auto")
            geo["label"].setValue(os.path.basename(ply_path))
            bx = int(node.xpos()) + 150
            by = int(node.ypos()) + 200
            geo.setXYpos(bx, by)

            node["status"].setValue("Splat loaded! Select GeoImport, view + Tab")
            nuke.message(
                "Gaussian Splat loaded!\n\n"
                "PLY: {}\n\n"
                "Select the GeoImport node, then Tab for 3D.".format(ply_fwd)
            )

        nuke.executeInMainThread(_create_geo)

    except Exception as e:
        err = str(e)
        nuke.executeInMainThread(
            lambda: (
                node["status"].setValue("Splat error: " + err[:60]),
                nuke.message("View Splats error:\n\n" + err)
            )
        )
