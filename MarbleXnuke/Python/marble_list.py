"""
MarbleXnuke - List Worlds Node
Creates a Nuke node for browsing, managing, and downloading assets
from generated Marble worlds.
"""

import nuke
import os
import time
import threading
import tempfile
import webbrowser

import marble_common as mc

# ── Node Creation ───────────────────────────────────────────

def create_marble_list_node():
    """Create the Marble List Worlds node in the Node Graph."""
    node = nuke.createNode("NoOp", inpanel=False)
    node.setName("MarbleList")
    node["label"].setValue("World Browser")

    # ── Tab: Marble List ──────────────────────────────────────
    tab = nuke.Tab_Knob("marble_tab", "Marble Worlds")
    node.addKnob(tab)

    # Logo banner
    logo_path = os.environ.get("MARBLE_LOGO_PATH", "")
    if logo_path and os.path.exists(logo_path):
        logo_html = '<img src="{}">  <b>Marble</b> — World Browser'.format(logo_path)
    else:
        logo_html = '<b>Marble</b> — World Browser'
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

    # Divider: Browse
    div_browse = nuke.Text_Knob("div_browse", "", "<b>Browse Worlds</b>")
    node.addKnob(div_browse)

    # Page size
    page_size_knob = nuke.Int_Knob("page_size", "Results per page")
    page_size_knob.setValue(10)
    page_size_knob.setTooltip("Number of worlds to fetch per page (max 100)")
    node.addKnob(page_size_knob)

    # Filter by model
    filter_model_knob = nuke.Enumeration_Knob(
        "filter_model", "Filter by Model",
        ["All"] + list(mc.MODELS.keys())
    )
    node.addKnob(filter_model_knob)

    # Refresh / List button
    list_btn = nuke.PyScript_Knob("list_btn", "Refresh World List")
    list_btn.setCommand("")
    list_btn.setTooltip("Fetch the list of your generated worlds")
    node.addKnob(list_btn)

    next_page_btn = nuke.PyScript_Knob("next_page_btn", "Next Page")
    next_page_btn.setCommand("")
    node.addKnob(next_page_btn)

    # World list display (multi-line text)
    world_list_knob = nuke.Multiline_Eval_String_Knob("world_list", "Worlds")
    world_list_knob.setEnabled(False)
    node.addKnob(world_list_knob)

    # Hidden: page token for pagination
    page_token_knob = nuke.String_Knob("page_token", "Page Token")
    page_token_knob.setValue("")
    node.addKnob(page_token_knob)

    # Divider: World Actions
    div_actions = nuke.Text_Knob("div_actions", "", "<b>World Actions</b>")
    node.addKnob(div_actions)

    # World ID input for actions
    world_id_knob = nuke.String_Knob("world_id", "World ID")
    world_id_knob.setTooltip("Enter a World ID to perform actions on it")
    node.addKnob(world_id_knob)

    # Action buttons
    view_btn = nuke.PyScript_Knob("view_btn", "View Details")
    view_btn.setCommand("")
    view_btn.setTooltip("Show detailed info about the selected world")
    node.addKnob(view_btn)

    open_btn = nuke.PyScript_Knob("open_btn", "Open in Browser")
    open_btn.setCommand("")
    open_btn.setTooltip("Open the selected world in your web browser")
    node.addKnob(open_btn)

    download_thumb_btn = nuke.PyScript_Knob("download_thumb_btn", "Download Thumbnail")
    download_thumb_btn.setCommand("")
    download_thumb_btn.setTooltip("Download the world's thumbnail and create a Read node")
    node.addKnob(download_thumb_btn)

    download_pano_btn = nuke.PyScript_Knob("download_pano_btn", "Download Panorama")
    download_pano_btn.setCommand("")
    download_pano_btn.setTooltip("Download the world's panorama image and create a Read node")
    node.addKnob(download_pano_btn)

    delete_btn = nuke.PyScript_Knob("delete_btn", "Delete World")
    delete_btn.setCommand("")
    delete_btn.setTooltip("Permanently delete the selected world")
    node.addKnob(delete_btn)

    # Divider: Gaussian Splats
    div_splats = nuke.Text_Knob("div_splats", "", "<b>Gaussian Splats</b>")
    node.addKnob(div_splats)

    splat_res_knob = nuke.Enumeration_Knob("splat_resolution", "Splat Resolution",
                                            ["full", "500k", "100k"])
    splat_res_knob.setValue(1)  # Default 500k
    splat_res_knob.setTooltip("Resolution of Gaussian Splats to download")
    node.addKnob(splat_res_knob)

    view_splats_btn = nuke.PyScript_Knob("view_splats_btn", "View Splats in 3D")
    view_splats_btn.setCommand("")
    view_splats_btn.setTooltip(
        "Download Gaussian Splats and create a 3D viewer in Nuke.\n"
        "Requires a World ID to be set above."
    )
    node.addKnob(view_splats_btn)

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

    # Status
    status_knob = nuke.String_Knob("status", "Status")
    status_knob.setValue("Ready")
    status_knob.setEnabled(False)
    node.addKnob(status_knob)

    # World details display
    details_knob = nuke.Multiline_Eval_String_Knob("world_details", "Details")
    details_knob.setEnabled(False)
    node.addKnob(details_knob)

    # No input needed
    node["hide_input"].setValue(True)

    # Blue-grey tile color for List node
    node["tile_color"].setValue(0x4A6B8AFF)

    # Set node icon
    logo_path = os.environ.get("MARBLE_LOGO_PATH", "MarbleXnuke/Logo.png")
    if os.path.exists(logo_path):
        node["icon"].setValue(logo_path)
    else:
        node["icon"].setValue("MarbleXnuke/Logo.png")

    node["knobChanged"].setValue("import marble_list; marble_list._knob_changed()")

    return node


# ── Knob Changed Callback ──────────────────────────────────

def _knob_changed():
    node = nuke.thisNode()
    knob = nuke.thisKnob()

    if knob.name() == "save_key_btn":
        _save_api_key(node)
    elif knob.name() == "list_btn":
        _refresh_list(node, reset_page=True)
    elif knob.name() == "next_page_btn":
        _refresh_list(node, reset_page=False)
    elif knob.name() == "view_btn":
        _view_world(node)
    elif knob.name() == "open_btn":
        _open_world(node)
    elif knob.name() == "download_thumb_btn":
        _download_thumbnail(node)
    elif knob.name() == "download_pano_btn":
        _download_panorama(node)
    elif knob.name() == "delete_btn":
        _delete_world(node)
    elif knob.name() == "view_splats_btn":
        _view_splats(node)


def _save_api_key(node):
    key = node["api_key"].value()
    if key:
        mc.set_api_key(key)
        nuke.message("API key saved successfully!")
    else:
        nuke.message("Please enter an API key first.")


# ── List Logic ──────────────────────────────────────────────

def _refresh_list(node, reset_page=True):
    """Fetch the world list from the API."""
    api_key = node["api_key"].value()
    if not api_key:
        api_key = mc.get_api_key()
    if not api_key:
        nuke.message("No API key set! Please enter your API key and click 'Save API Key'.")
        return

    page_size = int(node["page_size"].getValue())
    page_size = max(1, min(100, page_size))

    if reset_page:
        page_token = None
    else:
        page_token = node["page_token"].value() or None

    # Get model filter
    filter_idx = int(node["filter_model"].getValue())
    model_filter = None
    if filter_idx > 0:
        model_keys = list(mc.MODELS.keys())
        model_filter = mc.MODELS.get(model_keys[filter_idx - 1])

    node["status"].setValue("Fetching worlds...")

    def _deferred_fetch():
        def _do_fetch():
            thread = threading.Thread(
                target=_fetch_worlds,
                args=(node, api_key, page_size, page_token, model_filter),
                daemon=True
            )
            thread.start()
        nuke.executeInMainThread(_do_fetch)

    timer = threading.Timer(0.1, _deferred_fetch)
    timer.start()


def _fetch_worlds(node, api_key, page_size, page_token, model_filter):
    """Fetch worlds in a background thread."""
    try:
        result = mc.list_worlds(
            page_size=page_size,
            page_token=page_token,
            model=model_filter,
            api_key=api_key
        )

        worlds = result.get("worlds", [])
        next_token = result.get("next_page_token", "")

        # Format the list
        lines = []
        for i, w in enumerate(worlds):
            wid = w.get("world_id", "???")
            name = w.get("display_name", "Untitled")
            model = w.get("model", "")
            status = w.get("status", "")
            created = w.get("created_at", "")[:19]
            lines.append("{:2d}. [{}] {} ({}) - {} - {}".format(
                i + 1, wid[:12], name, model, status, created
            ))

        if not lines:
            list_text = "(No worlds found)"
        else:
            list_text = "\n".join(lines)

        total = result.get("total_size", len(worlds))
        header = "Showing {} worlds (total: {})\n{}\n".format(len(worlds), total, "-" * 50)
        list_text = header + list_text

        def _update_ui():
            node["world_list"].setValue(list_text)
            node["page_token"].setValue(next_token or "")
            node["status"].setValue("Loaded {} worlds".format(len(worlds)))

            # Auto-select first world ID if available
            if worlds and not node["world_id"].value():
                node["world_id"].setValue(worlds[0].get("world_id", ""))

        nuke.executeInMainThread(_update_ui)

    except Exception as e:
        error_msg = str(e)
        nuke.executeInMainThread(
            lambda: (
                node["status"].setValue("Error: " + error_msg[:80]),
                nuke.message("Failed to list worlds:\n\n" + error_msg)
            )
        )


# ── World Actions ──────────────────────────────────────────

def _get_world_id(node):
    """Get and validate the world ID from the node."""
    world_id = node["world_id"].value().strip()
    if not world_id:
        nuke.message("Please enter a World ID.")
        return None
    return world_id


def _view_world(node):
    """View details of a specific world."""
    world_id = _get_world_id(node)
    if not world_id:
        return

    api_key = node["api_key"].value() or mc.get_api_key()
    if not api_key:
        nuke.message("No API key set!")
        return

    node["status"].setValue("Fetching world details...")

    def _deferred():
        def _do_fetch():
            thread = threading.Thread(
                target=_fetch_world_details,
                args=(node, api_key, world_id),
                daemon=True
            )
            thread.start()
        nuke.executeInMainThread(_do_fetch)

    timer = threading.Timer(0.1, _deferred)
    timer.start()


def _fetch_world_details(node, api_key, world_id):
    """Fetch world details in background thread."""
    try:
        world = mc.get_world(world_id, api_key=api_key)

        # Format details
        details = []
        details.append("World ID: {}".format(world.get("world_id", "")))
        details.append("Name: {}".format(world.get("display_name", "Untitled")))
        details.append("Model: {}".format(world.get("model", "")))
        details.append("Status: {}".format(world.get("status", "")))
        details.append("Created: {}".format(world.get("created_at", "")))
        details.append("URL: {}".format(world.get("world_marble_url", "")))

        assets = world.get("assets", {})
        if assets:
            details.append("")
            details.append("--- Assets ---")
            if assets.get("thumbnail_url"):
                details.append("Thumbnail: Available")
            if assets.get("caption"):
                details.append("Caption: {}".format(assets["caption"][:100]))
            imagery = assets.get("imagery", {})
            if imagery.get("pano_url"):
                details.append("Panorama: Available")
            mesh = assets.get("mesh", {})
            if mesh.get("collider_mesh_url"):
                details.append("Mesh: Available")
            splats = assets.get("splats", {})
            if splats.get("spz_urls"):
                details.append("Splats: {} file(s)".format(len(splats["spz_urls"])))

        tags = world.get("tags", [])
        if tags:
            details.append("Tags: {}".format(", ".join(tags)))

        details_text = "\n".join(details)

        def _update_ui():
            node["world_details"].setValue(details_text)
            node["status"].setValue("World details loaded")

        nuke.executeInMainThread(_update_ui)

    except Exception as e:
        error_msg = str(e)
        nuke.executeInMainThread(
            lambda: (
                node["status"].setValue("Error: " + error_msg[:80]),
                nuke.message("Failed to get world details:\n\n" + error_msg)
            )
        )


def _open_world(node):
    """Open the world in a browser."""
    world_id = _get_world_id(node)
    if not world_id:
        return

    api_key = node["api_key"].value() or mc.get_api_key()
    if not api_key:
        nuke.message("No API key set!")
        return

    try:
        world = mc.get_world(world_id, api_key=api_key)
        url = world.get("world_marble_url", "")
        if url:
            webbrowser.open(url)
        else:
            nuke.message("No URL available for this world.")
    except Exception as e:
        nuke.message("Error: " + str(e))


def _download_thumbnail(node):
    """Download a world's thumbnail."""
    world_id = _get_world_id(node)
    if not world_id:
        return

    api_key = node["api_key"].value() or mc.get_api_key()
    output_dir = node["output_dir"].value()

    node["status"].setValue("Downloading thumbnail...")

    def _deferred():
        def _do_download():
            thread = threading.Thread(
                target=_do_download_thumb,
                args=(node, api_key, world_id, output_dir),
                daemon=True
            )
            thread.start()
        nuke.executeInMainThread(_do_download)

    timer = threading.Timer(0.1, _deferred)
    timer.start()


def _do_download_thumb(node, api_key, world_id, output_dir):
    """Download thumbnail in background thread."""
    try:
        world = mc.get_world(world_id, api_key=api_key)
        thumb_path = mc.download_world_thumbnail(world, output_dir, "marble_thumb_" + world_id[:8])

        if thumb_path:
            def _create_read():
                read = nuke.nodes.Read()
                read["file"].setValue(thumb_path)
                read.setName("Marble_Thumb_" + world_id[:8])

                x = int(node.xpos()) + 200
                y = int(node.ypos())
                read.setXYpos(x, y)

                node["status"].setValue("Thumbnail downloaded: " + os.path.basename(thumb_path))

            nuke.executeInMainThread(_create_read)
        else:
            nuke.executeInMainThread(
                lambda: node["status"].setValue("No thumbnail available for this world")
            )

    except Exception as e:
        error_msg = str(e)
        nuke.executeInMainThread(
            lambda: (
                node["status"].setValue("Error: " + error_msg[:80]),
                nuke.message("Download failed:\n\n" + error_msg)
            )
        )


def _download_panorama(node):
    """Download a world's panorama."""
    world_id = _get_world_id(node)
    if not world_id:
        return

    api_key = node["api_key"].value() or mc.get_api_key()
    output_dir = node["output_dir"].value()

    node["status"].setValue("Downloading panorama...")

    def _deferred():
        def _do_download():
            thread = threading.Thread(
                target=_do_download_pano,
                args=(node, api_key, world_id, output_dir),
                daemon=True
            )
            thread.start()
        nuke.executeInMainThread(_do_download)

    timer = threading.Timer(0.1, _deferred)
    timer.start()


def _do_download_pano(node, api_key, world_id, output_dir):
    """Download panorama in background thread."""
    try:
        world = mc.get_world(world_id, api_key=api_key)
        pano_path = mc.download_world_pano(world, output_dir, "marble_pano_" + world_id[:8])

        if pano_path:
            def _create_read():
                read = nuke.nodes.Read()
                read["file"].setValue(pano_path)
                read.setName("Marble_Pano_" + world_id[:8])

                x = int(node.xpos()) + 200
                y = int(node.ypos()) + 100
                read.setXYpos(x, y)

                node["status"].setValue("Panorama downloaded: " + os.path.basename(pano_path))

            nuke.executeInMainThread(_create_read)
        else:
            nuke.executeInMainThread(
                lambda: node["status"].setValue("No panorama available for this world")
            )

    except Exception as e:
        error_msg = str(e)
        nuke.executeInMainThread(
            lambda: (
                node["status"].setValue("Error: " + error_msg[:80]),
                nuke.message("Download failed:\n\n" + error_msg)
            )
        )


def _delete_world(node):
    """Delete a world after confirmation."""
    world_id = _get_world_id(node)
    if not world_id:
        return

    if not nuke.ask("Are you sure you want to permanently delete world '{}'?\n\n"
                     "This action cannot be undone.".format(world_id)):
        return

    api_key = node["api_key"].value() or mc.get_api_key()

    try:
        mc.delete_world(world_id, api_key=api_key)
        node["status"].setValue("World '{}' deleted".format(world_id[:12]))
        node["world_id"].setValue("")
        nuke.message("World deleted successfully.")
    except Exception as e:
        nuke.message("Failed to delete world:\n\n" + str(e))


def _view_splats(node):
    """Launch the Gaussian Splat viewer for a world."""
    world_id = _get_world_id(node)
    if not world_id:
        return

    api_key = node["api_key"].value() or mc.get_api_key()

    # Get resolution
    res_idx = int(node["splat_resolution"].getValue())
    res_map = {0: "full", 1: "500k", 2: "100k"}
    resolution = res_map.get(res_idx, "500k")

    import marble_splat
    marble_splat.quick_load_splats(world_id, resolution=resolution, api_key=api_key)
