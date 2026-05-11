"""
MarbleXnuke - Image-to-World Node
Creates a Nuke node that takes one or more input images and generates a 3D world
using the World Labs Marble API.

Supports:
- Single image mode (ImagePrompt): 1 image from node graph input
- Multi-image mode (MultiImagePrompt): up to 4 images via node graph inputs
  with optional azimuth positioning per image
- Multi-image reconstruct mode: up to 4 from node graph + 4 via file browser (8 total)
"""

import nuke
import os
import time
import threading
import tempfile
import webbrowser

import marble_common as mc

# ── Azimuth presets ────────────────────────────────────────
AZIMUTH_PRESETS = ["Auto", "Front (0\xb0)", "Right (90\xb0)", "Back (180\xb0)", "Left (270\xb0)", "Custom"]

def _azimuth_from_preset(preset_idx, custom_val=0.0):
    """Convert azimuth preset index to degrees value or None."""
    if preset_idx == 0:  # Auto
        return None
    elif preset_idx == 1:  # Front
        return 0.0
    elif preset_idx == 2:  # Right
        return 90.0
    elif preset_idx == 3:  # Back
        return 180.0
    elif preset_idx == 4:  # Left
        return 270.0
    elif preset_idx == 5:  # Custom
        return float(custom_val)
    return None


# ── Node Creation ───────────────────────────────────────────

def create_marble_i2w_node():
    """Create the Marble Image-to-World node in the Node Graph.
    Uses a Group node with internal Input nodes to support multiple
    visible input arrows in the node graph.
    """
    node = nuke.createNode("Group", inpanel=False)
    node.setName("MarbleI2W")
    node["label"].setValue("[value prompt]")

    # ── Create internal Input/Output nodes for multi-input support ──
    node.begin()
    inp0 = nuke.createNode("Input", inpanel=False)
    inp0.setName("img1")
    inp1 = nuke.createNode("Input", inpanel=False)
    inp1.setName("img2")
    inp2 = nuke.createNode("Input", inpanel=False)
    inp2.setName("img3")
    inp3 = nuke.createNode("Input", inpanel=False)
    inp3.setName("img4")
    out_node = nuke.createNode("Output", inpanel=False)
    out_node.setInput(0, inp0)  # Pass through first input
    node.end()

    # ── Tab: Marble I2W ──────────────────────────────────────
    tab = nuke.Tab_Knob("marble_tab", "Marble I2W")
    node.addKnob(tab)

    # Logo banner
    logo_path = os.environ.get("MARBLE_LOGO_PATH", "")
    if logo_path and os.path.exists(logo_path):
        logo_html = '<img src="{}">  <b>Marble</b> \u2014 Image to World'.format(logo_path)
    else:
        logo_html = '<b>Marble</b> \u2014 Image to World'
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
    # knobChanged handles button clicks — no setCommand to avoid double-fire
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

    # Divider: Mode
    div_mode = nuke.Text_Knob("div_mode", "", "<b>Image Mode</b>")
    node.addKnob(div_mode)

    mode_knob = nuke.Enumeration_Knob("image_mode", "Mode",
                                       ["Single Image", "Multi-Image (up to 4)",
                                        "Multi-Image Reconstruct (up to 8)"])
    mode_knob.setTooltip(
        "Single Image: Generate from one connected image (ImagePrompt).\n"
        "Multi-Image: Generate from up to 4 images connected to the node inputs.\n"
        "Multi-Image Reconstruct: Reconstruction mode, up to 4 node inputs + 4 file paths (8 total)."
    )
    node.addKnob(mode_knob)

    # ── Image 1: from node graph input 0 ─────────────────────
    div_img1 = nuke.Text_Knob("div_img1", "", "<b>Image 1</b> (Input 0)")
    node.addKnob(div_img1)

    img1_status = nuke.Text_Knob("img1_status", "",
                                  '<span style="color:#888">\u25cb Not connected</span>')
    node.addKnob(img1_status)

    az1_knob = nuke.Enumeration_Knob("azimuth_1", "Azimuth 1", AZIMUTH_PRESETS)
    az1_knob.setTooltip("Spherical position for image 1 (Multi-Image mode only)")
    node.addKnob(az1_knob)

    az1_custom = nuke.Double_Knob("azimuth_1_custom", "Custom Angle 1")
    az1_custom.setRange(0, 360)
    az1_custom.setValue(0)
    az1_custom.setVisible(False)
    node.addKnob(az1_custom)

    # ── Image 2: from node graph input 1 ─────────────────────
    div_img2 = nuke.Text_Knob("div_img2", "", "<b>Image 2</b> (Input 1)")
    node.addKnob(div_img2)

    img2_status = nuke.Text_Knob("img2_status", "",
                                  '<span style="color:#888">\u25cb Not connected</span>')
    node.addKnob(img2_status)

    az2_knob = nuke.Enumeration_Knob("azimuth_2", "Azimuth 2", AZIMUTH_PRESETS)
    az2_knob.setTooltip("Spherical position for image 2")
    node.addKnob(az2_knob)

    az2_custom = nuke.Double_Knob("azimuth_2_custom", "Custom Angle 2")
    az2_custom.setRange(0, 360)
    az2_custom.setValue(90)
    az2_custom.setVisible(False)
    node.addKnob(az2_custom)

    # ── Image 3: from node graph input 2 ─────────────────────
    div_img3 = nuke.Text_Knob("div_img3", "", "<b>Image 3</b> (Input 2)")
    node.addKnob(div_img3)

    img3_status = nuke.Text_Knob("img3_status", "",
                                  '<span style="color:#888">\u25cb Not connected</span>')
    node.addKnob(img3_status)

    az3_knob = nuke.Enumeration_Knob("azimuth_3", "Azimuth 3", AZIMUTH_PRESETS)
    az3_knob.setTooltip("Spherical position for image 3")
    node.addKnob(az3_knob)

    az3_custom = nuke.Double_Knob("azimuth_3_custom", "Custom Angle 3")
    az3_custom.setRange(0, 360)
    az3_custom.setValue(180)
    az3_custom.setVisible(False)
    node.addKnob(az3_custom)

    # ── Image 4: from node graph input 3 ─────────────────────
    div_img4 = nuke.Text_Knob("div_img4", "", "<b>Image 4</b> (Input 3)")
    node.addKnob(div_img4)

    img4_status = nuke.Text_Knob("img4_status", "",
                                  '<span style="color:#888">\u25cb Not connected</span>')
    node.addKnob(img4_status)

    az4_knob = nuke.Enumeration_Knob("azimuth_4", "Azimuth 4", AZIMUTH_PRESETS)
    az4_knob.setTooltip("Spherical position for image 4")
    node.addKnob(az4_knob)

    az4_custom = nuke.Double_Knob("azimuth_4_custom", "Custom Angle 4")
    az4_custom.setRange(0, 360)
    az4_custom.setValue(270)
    az4_custom.setVisible(False)
    node.addKnob(az4_custom)

    # ── Extra Images 5-8: file paths (Reconstruct mode only) ─
    div_extra = nuke.Text_Knob("div_extra", "",
                                "<b>Extra Images 5\u20138</b> (Reconstruct only)")
    node.addKnob(div_extra)

    extra_info = nuke.Text_Knob("extra_info", "",
                                 "<i>File paths for additional images beyond the 4 node inputs</i>")
    node.addKnob(extra_info)

    for idx in range(5, 9):
        fk = nuke.File_Knob("image_{}".format(idx), "Image {}".format(idx))
        fk.setTooltip("Path to image {} (jpg, jpeg, png, webp)".format(idx))
        node.addKnob(fk)

        az_k = nuke.Enumeration_Knob("azimuth_{}".format(idx),
                                      "Azimuth {}".format(idx), AZIMUTH_PRESETS)
        az_k.setTooltip("Spherical position for image {}".format(idx))
        node.addKnob(az_k)

        az_c = nuke.Double_Knob("azimuth_{}_custom".format(idx),
                                 "Custom Angle {}".format(idx))
        az_c.setRange(0, 360)
        az_c.setValue(0)
        az_c.setVisible(False)
        node.addKnob(az_c)

    # ── Prompt ──────────────────────────────────────────────
    div_prompt = nuke.Text_Knob("div_prompt", "", "<b>Prompt</b>")
    node.addKnob(div_prompt)

    prompt_knob = nuke.Multiline_Eval_String_Knob("prompt", "Text Prompt (optional)")
    prompt_knob.setTooltip(
        "Optional text guidance for the world generation.\n"
        "Describes aspects of the 3D world beyond what's in the image(s).\n"
        "Example: 'Extend the environment into a vast mountain range with fog'"
    )
    node.addKnob(prompt_knob)

    disable_recap_knob = nuke.Boolean_Knob("disable_recaption", "Disable Recaption")
    disable_recap_knob.setTooltip(
        "If enabled, your prompt is used as-is without AI recaptioning."
    )
    disable_recap_knob.setFlag(nuke.STARTLINE)
    node.addKnob(disable_recap_knob)

    is_pano_knob = nuke.Boolean_Knob("is_pano", "Input is Panorama")
    is_pano_knob.setTooltip(
        "Enable if the input image is a panoramic/360 image.\n"
        "(Single Image mode only)"
    )
    node.addKnob(is_pano_knob)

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
    tags_knob.setTooltip("Comma-separated tags for organizing worlds")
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
    prefix_knob.setValue("marble_i2w")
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
    gen_btn.setTooltip("Start world generation from the connected input image(s)")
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

    # Teal tile color for I2W
    node["tile_color"].setValue(0x2D8E7BFF)

    # Set node icon
    logo_path = os.environ.get("MARBLE_LOGO_PATH", "MarbleXnuke/Logo.png")
    if os.path.exists(logo_path):
        node["icon"].setValue(logo_path)
    else:
        node["icon"].setValue("MarbleXnuke/Logo.png")

    node["knobChanged"].setValue("import marble_i2w; marble_i2w._knob_changed()")

    # Initial visibility update
    _update_mode_visibility(node)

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
    elif knob.name() == "image_mode":
        _update_mode_visibility(node)
    elif knob.name() == "inputChange":
        _update_input_status(node)
    elif knob.name() in ("azimuth_1", "azimuth_2", "azimuth_3", "azimuth_4",
                          "azimuth_5", "azimuth_6", "azimuth_7", "azimuth_8"):
        _update_azimuth_custom_visibility(node, knob)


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


def _update_mode_visibility(node):
    """Show/hide knobs and adjust input count based on selected image mode."""
    mode_idx = int(node["image_mode"].getValue())
    is_multi = mode_idx >= 1   # Multi-Image or Reconstruct
    is_reconstruct = mode_idx == 2

    # ── Show/hide image 2-4 sections (node graph inputs) ────
    for suffix in ("2", "3", "4"):
        node["div_img{}".format(suffix)].setVisible(is_multi)
        node["img{}_status".format(suffix)].setVisible(is_multi)
        node["azimuth_{}".format(suffix)].setVisible(is_multi)
        node["azimuth_{}_custom".format(suffix)].setVisible(False)

    # Azimuth for image 1 only visible in multi mode
    node["azimuth_1"].setVisible(is_multi)
    node["azimuth_1_custom"].setVisible(False)

    # ── Show/hide extra images 5-8 (file paths, reconstruct only) ──
    node["div_extra"].setVisible(is_reconstruct)
    node["extra_info"].setVisible(is_reconstruct)
    for idx in range(5, 9):
        node["image_{}".format(idx)].setVisible(is_reconstruct)
        node["azimuth_{}".format(idx)].setVisible(is_reconstruct)
        node["azimuth_{}_custom".format(idx)].setVisible(False)

    # is_pano only for single image mode
    node["is_pano"].setVisible(not is_multi)

    # Update connection status display
    _update_input_status(node)


def _update_input_status(node):
    """Update the connection status text for each node graph input."""
    for input_idx in range(4):
        suffix = str(input_idx + 1)
        status_knob_name = "img{}_status".format(suffix)

        try:
            connected_node = node.input(input_idx)
        except Exception:
            connected_node = None

        if connected_node:
            name = connected_node.name()
            html = '<span style="color:#4a4">\u25cf Connected: <b>{}</b></span>'.format(name)
        else:
            html = '<span style="color:#888">\u25cb Not connected</span>'

        try:
            node[status_knob_name].setValue(html)
        except Exception:
            pass


def _update_azimuth_custom_visibility(node, knob):
    """Show/hide custom angle field based on azimuth preset."""
    name = knob.name()  # e.g. "azimuth_1"
    idx = name.split("_")[-1]  # "1", "2", ..., "8"
    custom_name = "azimuth_{}_custom".format(idx)

    preset_idx = int(knob.getValue())
    is_custom = (preset_idx == 5)  # "Custom" is index 5

    try:
        node[custom_name].setVisible(is_custom)
    except Exception:
        pass


# ── Generation Logic ────────────────────────────────────────

def _start_generation(node):
    """Start the I2W generation process."""
    # Validate API key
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

    # Check for input connection (Image 1 — input 0)
    input_node_0 = node.input(0)
    if input_node_0 is None:
        nuke.message(
            "No input connected!\n\n"
            "Connect an image source to Input 0 (bottom-left arrow) to provide\n"
            "the primary input for world generation."
        )
        return

    # Get common parameters
    model_name = node["model"].enumName(int(node["model"].getValue()))
    model_id = mc.MODELS.get(model_name, "Marble 0.1-plus")
    prompt = node["prompt"].value().strip()
    disable_recaption = node["disable_recaption"].value()
    display_name = node["display_name"].value().strip()
    seed = int(node["seed"].getValue())
    output_dir = node["output_dir"].value()
    prefix = node["output_prefix"].value()
    auto_open = node["auto_open_browser"].value()
    mode_idx = int(node["image_mode"].getValue())

    tags_str = node["tags"].value().strip()
    tags = [t.strip() for t in tags_str.split(",") if t.strip()] if tags_str else None

    # Single image specific
    is_pano = node["is_pano"].value()

    # ── Gather connected input nodes (for multi-image) ──────
    connected_inputs = []  # list of (input_index, nuke_node)
    if mode_idx >= 1:
        for inp_idx in range(4):
            try:
                inp_node = node.input(inp_idx)
            except Exception:
                inp_node = None
            if inp_node is not None:
                connected_inputs.append((inp_idx, inp_node))

    # Multi-image azimuths (inputs 1-4)
    azimuths = {}
    if mode_idx >= 1:
        for suffix in ("1", "2", "3", "4"):
            az_idx = int(node["azimuth_{}".format(suffix)].getValue())
            custom_val = node["azimuth_{}_custom".format(suffix)].value()
            azimuths[suffix] = _azimuth_from_preset(az_idx, custom_val)

    # Extra images 5-8 for reconstruct mode (from File_Knob)
    extra_file_entries = []
    if mode_idx == 2:
        for idx in range(5, 9):
            path = node["image_{}".format(idx)].value().strip()
            if path and os.path.exists(path):
                az_idx = int(node["azimuth_{}".format(idx)].getValue())
                custom_val = node["azimuth_{}_custom".format(idx)].value()
                azimuth = _azimuth_from_preset(az_idx, custom_val)
                extra_file_entries.append({"path": path, "azimuth": azimuth})

    reconstruct = (mode_idx == 2)

    node["status"].setValue("Preparing... (deferred)")
    node["progress"].setValue(0)

    # ── Defer execution to escape the knobChanged lock ──────
    def _deferred_start():
        def _export_and_run():
            try:
                frame = nuke.frame()

                if mode_idx == 0:
                    # ── Single Image mode ──────────────────
                    image_path_1 = mc.export_nuke_frame_to_image(input_node_0, frame)
                    node["status"].setValue("Frame exported. Sending to API...")

                    def _api_thread():
                        _run_single_image_api(
                            node, api_key, model_id, prompt, disable_recaption,
                            is_pano, image_path_1, display_name, seed, tags,
                            output_dir, prefix, auto_open
                        )
                    thread = threading.Thread(target=_api_thread, daemon=True)
                    thread.start()
                else:
                    # ── Multi-Image mode ──────────────────
                    count = len(connected_inputs) + len(extra_file_entries)
                    node["status"].setValue(
                        "Exporting {} images from node graph...".format(
                            len(connected_inputs))
                    )

                    # Export each connected input to a temp image
                    image_entries = []
                    temp_paths = []

                    for inp_idx, inp_node in connected_inputs:
                        suffix = str(inp_idx + 1)  # 1-based
                        tmp_path = mc.export_nuke_frame_to_image(inp_node, frame)
                        temp_paths.append(tmp_path)
                        image_entries.append({
                            "path": tmp_path,
                            "azimuth": azimuths.get(suffix),
                        })

                    # Add extra file entries (reconstruct 5-8)
                    image_entries.extend(extra_file_entries)

                    node["status"].setValue(
                        "{} images ready. Building multi-image request...".format(
                            len(image_entries))
                    )

                    def _api_thread():
                        _run_multi_image_api(
                            node, api_key, model_id, prompt, disable_recaption,
                            reconstruct, image_entries, display_name, seed, tags,
                            output_dir, prefix, auto_open, temp_paths
                        )
                    thread = threading.Thread(target=_api_thread, daemon=True)
                    thread.start()

            except Exception as e:
                node["status"].setValue("Error: " + str(e)[:60])
                nuke.message("Failed to export input frame:\n\n" + str(e))

        nuke.executeInMainThread(_export_and_run)

    timer = threading.Timer(0.1, _deferred_start)
    timer.start()


def _run_single_image_api(node, api_key, model_id, prompt, disable_recaption,
                           is_pano, image_path, display_name, seed, tags,
                           output_dir, prefix, auto_open):
    """Run the single-image I2W API call in a background thread."""
    try:
        nuke.executeInMainThread(
            lambda: node["status"].setValue("Encoding image and building request...")
        )

        world_prompt = mc.build_image_prompt(
            image_path=image_path,
            text_prompt=prompt or None,
            is_pano=is_pano,
            disable_recaption=disable_recaption
        )

        _submit_and_poll(node, api_key, model_id, world_prompt, display_name,
                         seed, tags, output_dir, prefix, auto_open)

        # Clean up temp file
        if os.path.exists(image_path):
            os.remove(image_path)

    except Exception as e:
        error_msg = str(e)
        nuke.executeInMainThread(
            lambda: (
                node["status"].setValue("Error: " + error_msg[:80]),
                nuke.message("Marble I2W Error:\n\n" + error_msg)
            )
        )


def _run_multi_image_api(node, api_key, model_id, prompt, disable_recaption,
                          reconstruct, image_entries, display_name, seed, tags,
                          output_dir, prefix, auto_open, temp_paths):
    """Run the multi-image I2W API call in a background thread."""
    try:
        count = len(image_entries)
        nuke.executeInMainThread(
            lambda: node["status"].setValue(
                "Encoding {} images and building request...".format(count)
            )
        )

        world_prompt = mc.build_multi_image_prompt(
            image_entries=image_entries,
            text_prompt=prompt or None,
            reconstruct_images=reconstruct,
            disable_recaption=disable_recaption
        )

        _submit_and_poll(node, api_key, model_id, world_prompt, display_name,
                         seed, tags, output_dir, prefix, auto_open)

        # Clean up temp exported files from node graph inputs
        for tmp_path in temp_paths:
            if tmp_path and os.path.exists(tmp_path):
                os.remove(tmp_path)

    except Exception as e:
        error_msg = str(e)
        nuke.executeInMainThread(
            lambda: (
                node["status"].setValue("Error: " + error_msg[:80]),
                nuke.message("Marble I2W Error:\n\n" + error_msg)
            )
        )


def _submit_and_poll(node, api_key, model_id, world_prompt, display_name,
                     seed, tags, output_dir, prefix, auto_open):
    """Common logic: submit generation, poll, download thumbnail, create output."""
    seed_val = seed if seed >= 0 else None

    # Submit generation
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

    # Poll for completion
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

    # Extract world info
    world_id, world_url = mc.extract_world_url(result)

    nuke.executeInMainThread(
        lambda: (
            node["world_id"].setValue(str(world_id or "")),
            node["world_url"].setValue(str(world_url or ""))
        )
    )

    # Get full world data
    world_data = None
    if world_id:
        try:
            world_data = mc.get_world(world_id, api_key=api_key)
        except Exception:
            world_data = result.get("response", {})

    # Download thumbnail
    thumb_path = None
    if world_data:
        nuke.executeInMainThread(
            lambda: node["status"].setValue("Downloading thumbnail...")
        )
        thumb_path = mc.download_world_thumbnail(world_data, output_dir, prefix)

    # ── Auto-download Gaussian Splat → convert to PLY ───────────
    ply_file = None
    splat_debug = ""
    if world_data and world_id:
        nuke.executeInMainThread(
            lambda: node["status"].setValue("Downloading Gaussian Splat...")
        )
        nuke.executeInMainThread(
            lambda: node["progress"].setValue(75)
        )

        # Get user's preferred resolution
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

        # Retry up to 4 times (splats may take a while after generation)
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
                    # Re-fetch world data — splats may now be available
                    try:
                        world_data = mc.get_world(world_id, api_key=api_key)
                    except Exception:
                        pass

                # ── Try 1: Direct PLY download from API ─────
                ply_urls = mc.get_ply_urls(world_data)
                if ply_urls:
                    nuke.executeInMainThread(
                        lambda a=attempt: node["status"].setValue(
                            "Downloading PLY directly... (attempt {}/4)".format(a + 1)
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

                # ── Try 2: SPZ download + convert to PLY ──────
                splat_urls = mc.get_splat_urls(world_data)
                if not splat_urls and not ply_urls:
                    splat_debug = "No splat URLs in world data (attempt {})".format(attempt + 1)
                    continue

                if not splat_urls:
                    splat_debug = "PLY download failed, no SPZ fallback (attempt {})".format(attempt + 1)
                    continue

                nuke.executeInMainThread(
                    lambda a=attempt: node["status"].setValue(
                        "Downloading SPZ file... (attempt {}/4)".format(a + 1)
                    )
                )

                spz_path = mc.download_world_splats(
                    world_data, output_dir,
                    prefix="{}_splat".format(prefix),
                    resolution=resolution
                )

                # Verify the SPZ file
                if not spz_path or not os.path.isfile(spz_path):
                    splat_debug = "download_world_splats returned no path (attempt {})".format(attempt + 1)
                    continue
                fsize = os.path.getsize(spz_path)
                if fsize < 200:
                    splat_debug = "SPZ too small: {} bytes (attempt {})".format(fsize, attempt + 1)
                    try:
                        os.remove(spz_path)
                    except Exception:
                        pass
                    continue

                splat_debug = "SPZ OK: {} bytes".format(fsize)

                # ── Convert SPZ → PLY ─────────────────────────
                nuke.executeInMainThread(
                    lambda: node["status"].setValue("Converting SPZ to PLY...")
                )
                nuke.executeInMainThread(
                    lambda: node["progress"].setValue(90)
                )

                ply_path, conv_msg = mc.convert_spz_to_ply(spz_path)
                if ply_path and os.path.isfile(ply_path) and os.path.getsize(ply_path) > 200:
                    ply_file = ply_path
                    splat_debug += " | PLY OK: {} ({})".format(
                        os.path.basename(ply_path), conv_msg)
                    break
                else:
                    splat_debug += " | PLY conversion failed: {}".format(conv_msg)
                    # Don't break — will retry

            except Exception as e:
                splat_debug = "Exception attempt {}: {}".format(attempt + 1, str(e)[:80])

        if not ply_file:
            nuke.executeInMainThread(
                lambda d=splat_debug: node["status"].setValue(
                    "World OK — splat not ready. Debug: " + d[:80]
                )
            )

    # ── Helper: remove previously auto-created GeoImport ──────
    def _cleanup_old_auto_nodes():
        for n in nuke.allNodes():
            if n.name().startswith("Marble_Splat_Auto"):
                try:
                    nuke.delete(n)
                except Exception:
                    pass

    # Create Read node, GeoImport (PLY only), and finish
    def _create_output():
        node["progress"].setValue(100)

        base_x = int(node.xpos())
        base_y = int(node.ypos())

        # Thumbnail Read node disabled — was always erroring out
        # if thumb_path and node["auto_read"].value():
        #     read = nuke.nodes.Read()
        #     read["file"].setValue(thumb_path)
        #     read.setName("MarbleI2W_Thumb")
        #     read.setXYpos(base_x + 150, base_y)

        # ── GeoImport with PLY file ───────────────────────────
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
            except Exception as geo_err:
                node["status"].setValue("Complete! PLY at: " + ply_fwd)
        else:
            node["status"].setValue("Complete! (splat: {})".format(splat_debug[:60]))

        if auto_open and world_url:
            webbrowser.open(world_url)

        msg = "World generated!\n\n"
        if world_id:
            msg += "World ID: {}\n".format(world_id)
        if world_url:
            msg += "URL: {}\n".format(world_url)
        if thumb_path:
            msg += "Thumbnail: {}\n".format(thumb_path)
        if ply_file:
            msg += "\nGaussian Splat (PLY): {}\n".format(ply_file.replace("\\", "/"))
            msg += "  -> GeoImport created. Select it, then view + Tab for 3D.\n"
        else:
            msg += "\nSplat: {}\n".format(splat_debug)
            msg += "Click 'View Splats in 3D' to retry later.\n"

        nuke.message(msg)

    nuke.executeInMainThread(_create_output)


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
        # 1. Fetch world data
        nuke.executeInMainThread(
            lambda: node["status"].setValue("Fetching world data...")
        )
        world_data = mc.get_world(world_id, api_key=api_key)

        ply_path = None

        # 2. Try direct PLY download first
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
                pass  # Success — skip SPZ fallback
            else:
                ply_path = None  # Reset, fall through to SPZ

        # 3. Fallback: SPZ download + convert
        if not ply_path:
            splat_urls = mc.get_splat_urls(world_data)
            if not splat_urls and not ply_urls:
                nuke.executeInMainThread(
                    lambda: (
                        node["status"].setValue("No splats available yet"),
                        nuke.message(
                            "Splats not ready for this world.\n\n"
                            "Wait a minute and try again."
                        )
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
                        nuke.message("Failed to download SPZ file.\nTry again in a moment.")
                    )
                )
                return

            # Convert SPZ → PLY
            nuke.executeInMainThread(
                lambda: node["status"].setValue("Converting SPZ to PLY...")
            )
            ply_path, conv_msg = mc.convert_spz_to_ply(spz_path)

            if not ply_path or not os.path.isfile(ply_path):
                nuke.executeInMainThread(
                    lambda: (
                        node["status"].setValue("PLY conversion failed: " + conv_msg[:50]),
                        nuke.message(
                            "SPZ downloaded but PLY conversion failed.\n\n"
                            + conv_msg + "\n\n"
                            "SPZ file at: " + spz_path.replace("\\", "/")
                        )
                    )
                )
                return

        # 5. Create GeoImport in main thread
        ply_fwd = ply_path.replace("\\", "/")

        def _create_geo():
            # Cleanup old auto-nodes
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
                "Select the GeoImport node, then press Tab\n"
                "in the Viewer to switch to 3D.".format(ply_fwd)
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
