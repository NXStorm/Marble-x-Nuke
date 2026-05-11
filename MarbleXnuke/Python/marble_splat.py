"""
MarbleXnuke - Gaussian Splat Viewer Node
Creates a Nuke node that downloads and displays Gaussian Splats
from generated Marble worlds in Nuke's 3D viewport.

Supports:
- Nuke 17+ native .spz/.ply import via GeoImport + SplatRender
- Pre-Nuke 17 fallback: SPZ→PLY conversion + ReadGeo2
- Multiple resolution levels (100k, 500k, full)
"""

import nuke
import os
import time
import threading
import tempfile
import webbrowser

import marble_common as mc

# ── Node Creation ───────────────────────────────────────────

def create_marble_splat_node():
    """Create the Marble Gaussian Splat Viewer node in the Node Graph."""
    node = nuke.createNode("NoOp", inpanel=False)
    node.setName("MarbleSplat")
    node["label"].setValue("Gaussian Splat Viewer")

    # ── Tab: Marble Splat ──────────────────────────────────
    tab = nuke.Tab_Knob("marble_tab", "Marble Splats")
    node.addKnob(tab)

    # Logo banner
    logo_path = os.environ.get("MARBLE_LOGO_PATH", "")
    if logo_path and os.path.exists(logo_path):
        logo_html = '<img src="{}">  <b>Marble</b> — Gaussian Splat Viewer'.format(logo_path)
    else:
        logo_html = '<b>Marble</b> — Gaussian Splat Viewer'
    logo_knob = nuke.Text_Knob("logo_banner", "", logo_html)
    node.addKnob(logo_knob)

    # Divider: API Settings
    div_api = nuke.Text_Knob("div_api", "", "<b>API Settings</b>")
    node.addKnob(div_api)

    # API Key
    api_key_knob = nuke.String_Knob("api_key", "API Key")
    api_key_knob.setTooltip("Your World Labs API key.")
    node.addKnob(api_key_knob)

    saved_key = mc.get_api_key()
    if saved_key:
        api_key_knob.setValue(saved_key)

    save_key_btn = nuke.PyScript_Knob("save_key_btn", "Save API Key")
    save_key_btn.setCommand("")
    node.addKnob(save_key_btn)

    # Divider: World Selection
    div_world = nuke.Text_Knob("div_world", "", "<b>World Selection</b>")
    node.addKnob(div_world)

    world_id_knob = nuke.String_Knob("world_id", "World ID")
    world_id_knob.setTooltip(
        "Enter the World ID to load Gaussian Splats from.\n"
        "Get this from the T2W, I2W, or List nodes after generation."
    )
    node.addKnob(world_id_knob)

    # Resolution selector
    res_knob = nuke.Enumeration_Knob("splat_resolution", "Resolution",
                                      ["full (max quality)", "500k (balanced)", "100k (fast preview)"])
    res_knob.setTooltip(
        "Splat resolution to download:\n"
        "- full: Maximum quality (~2M splats)\n"
        "- 500k: Balanced quality/performance\n"
        "- 100k: Fast preview, lightweight"
    )
    node.addKnob(res_knob)

    # Divider: Output
    div_output = nuke.Text_Knob("div_output", "", "<b>Output Settings</b>")
    node.addKnob(div_output)

    out_dir_knob = nuke.File_Knob("output_dir", "Output Directory")
    script_dir = nuke.root().name()
    if script_dir and script_dir != "Root":
        default_out = os.path.join(os.path.dirname(script_dir), "MarbleSplats")
    else:
        default_out = os.path.join(tempfile.gettempdir(), "MarbleSplats")
    out_dir_knob.setValue(default_out)
    node.addKnob(out_dir_knob)

    # Auto-convert to PLY (for pre-Nuke 17)
    convert_ply_knob = nuke.Boolean_Knob("convert_to_ply", "Convert SPZ to PLY")
    convert_ply_knob.setTooltip(
        "Convert SPZ to PLY format after download.\n"
        "Required for Nuke versions before 17.0.\n"
        "Nuke 17+ can import .spz directly."
    )
    convert_ply_knob.setFlag(nuke.STARTLINE)
    # Auto-detect: if Nuke < 17, default to True
    try:
        nuke_major = int(nuke.NUKE_VERSION_MAJOR)
        convert_ply_knob.setValue(nuke_major < 17)
    except Exception:
        convert_ply_knob.setValue(True)
    node.addKnob(convert_ply_knob)

    # Divider: Actions
    div_actions = nuke.Text_Knob("div_actions", "", "<b>Actions</b>")
    node.addKnob(div_actions)

    # Check available splats
    check_btn = nuke.PyScript_Knob("check_btn", "Check Available Splats")
    check_btn.setCommand("")
    check_btn.setTooltip("Query the Marble API to see available splat resolutions for this world")
    node.addKnob(check_btn)

    # Download & View
    download_btn = nuke.PyScript_Knob("download_view_btn", "Download & View in 3D")
    download_btn.setCommand("")
    download_btn.setTooltip(
        "Download the Gaussian Splats and create a 3D viewer setup in Nuke.\n"
        "Creates: GeoImport/ReadGeo → SplatRender → Camera → Scene"
    )
    node.addKnob(download_btn)

    # Load from file
    div_local = nuke.Text_Knob("div_local", "", "<b>Load Local File</b>")
    node.addKnob(div_local)

    local_file_knob = nuke.File_Knob("local_spz_file", "SPZ/PLY File")
    local_file_knob.setTooltip("Load a local .spz or .ply file directly")
    node.addKnob(local_file_knob)

    load_local_btn = nuke.PyScript_Knob("load_local_btn", "Load & View in 3D")
    load_local_btn.setCommand("")
    load_local_btn.setTooltip("Create a 3D viewer from a local .spz or .ply file")
    node.addKnob(load_local_btn)

    # Divider: Status
    div_status = nuke.Text_Knob("div_status", "", "<b>Status</b>")
    node.addKnob(div_status)

    status_knob = nuke.String_Knob("status", "Status")
    status_knob.setValue("Ready")
    status_knob.setEnabled(False)
    node.addKnob(status_knob)

    progress_knob = nuke.Double_Knob("progress", "Progress")
    progress_knob.setRange(0, 100)
    progress_knob.setValue(0)
    progress_knob.setEnabled(False)
    node.addKnob(progress_knob)

    info_knob = nuke.Multiline_Eval_String_Knob("splat_info", "Info")
    info_knob.setEnabled(False)
    node.addKnob(info_knob)

    # No input needed
    node["hide_input"].setValue(True)

    # Purple-ish tile color for Splat viewer
    node["tile_color"].setValue(0x8E4A8AFF)

    # Set node icon
    logo_path = os.environ.get("MARBLE_LOGO_PATH", "MarbleXnuke/Logo.png")
    if os.path.exists(logo_path):
        node["icon"].setValue(logo_path)
    else:
        node["icon"].setValue("MarbleXnuke/Logo.png")

    node["knobChanged"].setValue("import marble_splat; marble_splat._knob_changed()")

    return node


# ── Knob Changed Callback ──────────────────────────────────

def _knob_changed():
    node = nuke.thisNode()
    knob = nuke.thisKnob()

    if knob.name() == "save_key_btn":
        _save_api_key(node)
    elif knob.name() == "check_btn":
        _check_splats(node)
    elif knob.name() == "download_view_btn":
        _download_and_view(node)
    elif knob.name() == "load_local_btn":
        _load_local_file(node)


def _save_api_key(node):
    key = node["api_key"].value()
    if key:
        mc.set_api_key(key)
        nuke.message("API key saved successfully!")
    else:
        nuke.message("Please enter an API key first.")


# ── Check Available Splats ─────────────────────────────────

def _check_splats(node):
    """Check what splat resolutions are available for a world."""
    world_id = node["world_id"].value().strip()
    if not world_id:
        nuke.message("Please enter a World ID.")
        return

    api_key = node["api_key"].value() or mc.get_api_key()
    if not api_key:
        nuke.message("No API key set!")
        return

    node["status"].setValue("Checking available splats...")

    def _deferred():
        def _do_check():
            thread = threading.Thread(
                target=_fetch_splat_info,
                args=(node, api_key, world_id),
                daemon=True
            )
            thread.start()
        nuke.executeInMainThread(_do_check)

    timer = threading.Timer(0.1, _deferred)
    timer.start()


def _fetch_splat_info(node, api_key, world_id):
    """Fetch splat info in background thread."""
    try:
        world = mc.get_world(world_id, api_key=api_key)
        splat_urls = mc.get_splat_urls(world)

        info_lines = []
        info_lines.append("World: {} ({})".format(
            world.get("display_name", "Untitled"),
            world_id[:16]
        ))
        info_lines.append("")

        if splat_urls:
            info_lines.append("Available Gaussian Splat resolutions:")
            for res, url in splat_urls.items():
                info_lines.append("  - {}: Ready".format(res))
        else:
            info_lines.append("No Gaussian Splats available for this world.")
            info_lines.append("The world may still be processing.")

        # Check other assets too
        assets = world.get("assets", {})
        mesh = assets.get("mesh", {})
        if mesh.get("collider_mesh_url"):
            info_lines.append("")
            info_lines.append("Mesh: Available (collider)")

        info_text = "\n".join(info_lines)

        def _update():
            node["splat_info"].setValue(info_text)
            node["status"].setValue("Splat info loaded")

        nuke.executeInMainThread(_update)

    except Exception as e:
        error_msg = str(e)
        nuke.executeInMainThread(
            lambda: (
                node["status"].setValue("Error: " + error_msg[:80]),
                nuke.message("Failed to check splats:\n\n" + error_msg)
            )
        )


# ── Download & View ────────────────────────────────────────

def _download_and_view(node):
    """Download splats and create 3D viewer setup."""
    world_id = node["world_id"].value().strip()
    if not world_id:
        nuke.message("Please enter a World ID.")
        return

    api_key = node["api_key"].value() or mc.get_api_key()
    if not api_key:
        nuke.message("No API key set!")
        return

    output_dir = node["output_dir"].value()
    convert_to_ply = node["convert_to_ply"].value()

    # Parse resolution selection
    res_idx = int(node["splat_resolution"].getValue())
    resolution_map = {0: "full", 1: "500k", 2: "100k"}
    resolution = resolution_map.get(res_idx, "full")

    node["status"].setValue("Starting download...")
    node["progress"].setValue(0)

    def _deferred():
        def _do_download():
            thread = threading.Thread(
                target=_download_splats_thread,
                args=(node, api_key, world_id, output_dir, resolution,
                      convert_to_ply),
                daemon=True
            )
            thread.start()
        nuke.executeInMainThread(_do_download)

    timer = threading.Timer(0.1, _deferred)
    timer.start()


def _download_splats_thread(node, api_key, world_id, output_dir,
                             resolution, convert_to_ply):
    """Download and setup splats in background thread."""
    try:
        # 1. Get world data
        nuke.executeInMainThread(
            lambda: node["status"].setValue("Fetching world data...")
        )
        world = mc.get_world(world_id, api_key=api_key)

        nuke.executeInMainThread(
            lambda: node["progress"].setValue(10)
        )

        # 2. Download SPZ
        nuke.executeInMainThread(
            lambda: node["status"].setValue("Downloading splats ({})...".format(resolution))
        )

        spz_path = mc.download_world_splats(
            world, output_dir,
            prefix="marble_{}".format(world_id[:8]),
            resolution=resolution
        )

        if not spz_path:
            nuke.executeInMainThread(
                lambda: (
                    node["status"].setValue("No splats available"),
                    nuke.message(
                        "No Gaussian Splats available for this world.\n\n"
                        "The world may still be processing, or splats "
                        "are not available at the selected resolution."
                    )
                )
            )
            return

        nuke.executeInMainThread(
            lambda: node["progress"].setValue(60)
        )

        # 3. Convert to PLY if requested
        geo_file = spz_path
        if convert_to_ply:
            nuke.executeInMainThread(
                lambda: node["status"].setValue("Converting SPZ to PLY...")
            )

            ply_path, msg = mc.convert_spz_to_ply(spz_path)
            if ply_path:
                geo_file = ply_path
                nuke.executeInMainThread(
                    lambda: node["splat_info"].setValue(
                        "SPZ: {}\nPLY: {}\n{}".format(
                            os.path.basename(spz_path),
                            os.path.basename(ply_path),
                            msg
                        )
                    )
                )
            else:
                # Conversion failed, try using SPZ directly
                nuke.executeInMainThread(
                    lambda: node["splat_info"].setValue(
                        "PLY conversion failed: {}\n"
                        "Attempting to load SPZ directly...".format(msg)
                    )
                )

        nuke.executeInMainThread(
            lambda: node["progress"].setValue(80)
        )

        # 4. Create 3D viewer setup in Nuke
        nuke.executeInMainThread(
            lambda: node["status"].setValue("Building 3D scene...")
        )

        def _create_3d_scene():
            _build_splat_viewer(node, geo_file, world)

        nuke.executeInMainThread(_create_3d_scene)

    except Exception as e:
        error_msg = str(e)
        nuke.executeInMainThread(
            lambda: (
                node["status"].setValue("Error: " + error_msg[:80]),
                nuke.message("Splat download error:\n\n" + error_msg)
            )
        )


# ── Load Local File ────────────────────────────────────────

def _load_local_file(node):
    """Load a local .spz or .ply file and create 3D viewer."""
    file_path = node["local_spz_file"].value().strip()
    if not file_path or not os.path.exists(file_path):
        nuke.message("Please select a valid .spz or .ply file.")
        return

    convert_to_ply = node["convert_to_ply"].value()
    ext = os.path.splitext(file_path)[1].lower()

    geo_file = file_path

    # Convert SPZ if needed
    if ext == ".spz" and convert_to_ply:
        node["status"].setValue("Converting SPZ to PLY...")

        def _deferred():
            def _do_convert():
                thread = threading.Thread(
                    target=_convert_and_load,
                    args=(node, file_path),
                    daemon=True
                )
                thread.start()
            nuke.executeInMainThread(_do_convert)

        timer = threading.Timer(0.1, _deferred)
        timer.start()
    else:
        # Load directly
        _build_splat_viewer(node, geo_file)


def _convert_and_load(node, spz_path):
    """Convert and load in background thread."""
    try:
        ply_path, msg = mc.convert_spz_to_ply(spz_path)
        geo_file = ply_path if ply_path else spz_path

        def _create():
            _build_splat_viewer(node, geo_file)

        nuke.executeInMainThread(_create)

    except Exception as e:
        error_msg = str(e)
        nuke.executeInMainThread(
            lambda: nuke.message("Conversion error:\n\n" + error_msg)
        )


# ── 3D Scene Builder ──────────────────────────────────────

def _build_splat_viewer(node, geo_file, world_data=None):
    """
    Build a complete 3D Gaussian Splat viewer setup in Nuke.

    Nuke 17+: GeoImport → SplatRender + Camera → Merge
    Pre-17:   ReadGeo2 → Scene + Camera → ScanlineRender
    """
    nuke_major = 0
    try:
        nuke_major = int(nuke.NUKE_VERSION_MAJOR)
    except Exception:
        pass

    base_x = int(node.xpos()) + 250
    base_y = int(node.ypos())

    world_name = ""
    if world_data:
        world_name = world_data.get("display_name", "")

    file_ext = os.path.splitext(geo_file)[1].lower()

    if nuke_major >= 17:
        # ── Nuke 17+ : Native Gaussian Splat pipeline ──────
        _build_nuke17_pipeline(node, geo_file, base_x, base_y, world_name)
    else:
        # ── Pre-Nuke 17 : ReadGeo2 + ScanlineRender ────────
        _build_legacy_pipeline(node, geo_file, base_x, base_y, world_name)

    node["status"].setValue("Complete! 3D scene created.")
    node["progress"].setValue(100)

    msg = "Gaussian Splat viewer created!\n\n"
    msg += "File: {}\n".format(os.path.basename(geo_file))
    if world_name:
        msg += "World: {}\n".format(world_name)
    if nuke_major >= 17:
        msg += "\nUsing Nuke 17 native splat pipeline.\n"
        msg += "Open the 3D viewer to see the Gaussian Splats."
    else:
        msg += "\nUsing legacy ReadGeo2 pipeline.\n"
        msg += "Navigate in the 3D viewport to explore."

    nuke.message(msg)


def _build_nuke17_pipeline(node, geo_file, base_x, base_y, world_name=""):
    """
    Build native Nuke 17 Gaussian Splat pipeline:
    GeoImport → SplatRender ← Camera
    """
    label = world_name or os.path.basename(geo_file)

    # GeoImport node - loads .spz or .ply natively
    try:
        geo_import = nuke.createNode("GeoImport", inpanel=False)
        geo_import["file"].setValue(geo_file)
        geo_import.setName("Marble_GeoImport")
        geo_import["label"].setValue(label)
        geo_import.setXYpos(base_x, base_y)
    except Exception:
        # Fallback if GeoImport doesn't exist in this build
        geo_import = nuke.createNode("ReadGeo2", inpanel=False)
        geo_import["file"].setValue(geo_file)
        geo_import.setName("Marble_ReadGeo")
        geo_import["label"].setValue(label)
        geo_import.setXYpos(base_x, base_y)

    # Camera node
    cam = nuke.createNode("Camera3", inpanel=False)
    cam.setName("Marble_Camera")
    cam["label"].setValue("Splat Cam")
    cam.setXYpos(base_x + 200, base_y)
    # Position camera a bit back to see the splats
    cam["translate"].setValue([0, 0, 5])

    # SplatRender node (Nuke 17 specific)
    try:
        splat_render = nuke.createNode("SplatRender", inpanel=False)
        splat_render.setName("Marble_SplatRender")
        splat_render["label"].setValue("Splat Render")
        splat_render.setXYpos(base_x, base_y + 150)
        # Connect inputs: geo from GeoImport, camera
        splat_render.setInput(0, geo_import)
        splat_render.setInput(1, cam)
    except Exception:
        # Fallback: use ScanlineRender if SplatRender not available
        scene = nuke.createNode("Scene", inpanel=False)
        scene.setName("Marble_Scene")
        scene.setXYpos(base_x, base_y + 100)
        scene.setInput(0, geo_import)

        scanline = nuke.createNode("ScanlineRender", inpanel=False)
        scanline.setName("Marble_Render")
        scanline["label"].setValue("Splat Render (fallback)")
        scanline.setXYpos(base_x, base_y + 200)
        scanline.setInput(0, None)
        scanline.setInput(1, scene)
        scanline.setInput(2, cam)

    # Auto-connect viewer if possible
    try:
        viewer = nuke.activeViewer()
        if viewer:
            viewer_node = viewer.node()
    except Exception:
        pass


def _build_legacy_pipeline(node, geo_file, base_x, base_y, world_name=""):
    """
    Build pre-Nuke 17 pipeline for point cloud viewing:
    ReadGeo2 → Scene ← Camera → ScanlineRender
    """
    label = world_name or os.path.basename(geo_file)

    # ReadGeo2 node - loads .ply (or .spz if supported)
    read_geo = nuke.createNode("ReadGeo2", inpanel=False)
    read_geo["file"].setValue(geo_file)
    read_geo.setName("Marble_ReadGeo")
    read_geo["label"].setValue(label)
    read_geo.setXYpos(base_x, base_y)

    # Camera
    cam = nuke.createNode("Camera3", inpanel=False)
    cam.setName("Marble_Camera")
    cam["label"].setValue("Splat Cam")
    cam.setXYpos(base_x + 200, base_y)
    cam["translate"].setValue([0, 0, 5])

    # Scene node
    scene = nuke.createNode("Scene", inpanel=False)
    scene.setName("Marble_Scene")
    scene.setXYpos(base_x, base_y + 100)
    scene.setInput(0, read_geo)

    # ScanlineRender
    scanline = nuke.createNode("ScanlineRender", inpanel=False)
    scanline.setName("Marble_Render")
    scanline["label"].setValue("Gaussian Splat Render")
    scanline.setXYpos(base_x, base_y + 200)
    scanline.setInput(1, scene)
    scanline.setInput(2, cam)


# ── Utility: Quick splat from World ID ─────────────────────

def quick_load_splats(world_id, resolution="500k", api_key=None):
    """
    Convenience function to quickly download and view splats.
    Can be called from any other Marble node or the Script Editor.

    Usage in Nuke Script Editor:
        import marble_splat
        marble_splat.quick_load_splats("world_abc123", "500k")
    """
    if not api_key:
        api_key = mc.get_api_key()

    if not api_key:
        nuke.message("No API key configured.")
        return

    # Create the splat node
    node = create_marble_splat_node()
    node["world_id"].setValue(world_id)
    node["api_key"].setValue(api_key)

    # Set resolution
    res_map = {"full": 0, "500k": 1, "100k": 2}
    node["splat_resolution"].setValue(res_map.get(resolution, 1))

    # Trigger download
    _download_and_view(node)
