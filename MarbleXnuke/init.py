"""
MarbleXnuke - Nuke Plugin Initialization
Adds Marble AI world generation nodes to Nuke.
"""

import nuke
import os

# Get the directory where this init.py lives
plugin_dir = os.path.dirname(os.path.abspath(__file__))
python_dir = os.path.join(plugin_dir, "Python")

# Add to Nuke's plugin and Python paths
nuke.pluginAddPath(plugin_dir)
nuke.pluginAddPath(python_dir)

# Add MarbleXnuke subfolder for icons
marble_dir = os.path.join(python_dir, "MarbleXnuke")
nuke.pluginAddPath(marble_dir)

# Store the logo path globally so nodes can find it
os.environ["MARBLE_LOGO_PATH"] = os.path.join(marble_dir, "Logo.png")
