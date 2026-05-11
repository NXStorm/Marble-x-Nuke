"""
MarbleXnuke - Nuke Menu Registration
Registers Marble AI nodes in Nuke's menu.
"""

import nuke

# ── Menu Setup ──────────────────────────────────────────────
toolbar = nuke.menu("Nodes")
marble_menu = toolbar.addMenu("MarbleXnuke", icon="MarbleXnuke/Logo.png")

# Text-to-World node
marble_menu.addCommand(
    "Marble T2W (Text to World)",
    "import marble_t2w; marble_t2w.create_marble_t2w_node()",
    icon="MarbleXnuke/Logo.png"
)

# Image-to-World node
marble_menu.addCommand(
    "Marble I2W (Image to World)",
    "import marble_i2w; marble_i2w.create_marble_i2w_node()",
    icon="MarbleXnuke/Logo.png"
)

# List Worlds node
marble_menu.addCommand(
    "Marble Worlds (Browse/Manage)",
    "import marble_list; marble_list.create_marble_list_node()",
    icon="MarbleXnuke/Logo.png"
)

# Gaussian Splat Viewer node
marble_menu.addCommand(
    "Marble Splats (3D Viewer)",
    "import marble_splat; marble_splat.create_marble_splat_node()",
    icon="MarbleXnuke/Logo.png"
)
