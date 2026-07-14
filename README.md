<div align="center">

<img src="docs/marble-logo.png" alt="Marble" height="80"/> &nbsp;&nbsp;✕&nbsp;&nbsp; <img src="docs/nuke-logo.png" alt="Nuke" height="80"/>

# Marble x Nuke

### Generate AI-powered 3D worlds and view them as Gaussian Splats, directly inside Nuke 17+.

[![Nuke 17+](https://img.shields.io/badge/Nuke-17%2B-FFC72C?style=flat-square&logo=foundry&logoColor=black)](https://www.foundry.com/products/nuke)
[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-22c55e?style=flat-square)](LICENSE)
[![Platform](https://img.shields.io/badge/Windows%20%7C%20macOS%20%7C%20Linux-lightgrey?style=flat-square)](#requirements)
[![World Labs API](https://img.shields.io/badge/World%20Labs-Marble%20API-7c3aed?style=flat-square)](https://platform.worldlabs.ai)

<img src="docs/hero.jpeg" alt="Marble x Nuke hero" width="820"/>

> 📬 **Building AI × VFX pipeline tools.** Follow along and get new tools + breakdowns first → [Patrick Crucke on LinkedIn](https://www.linkedin.com/in/patrick-crucke/)
> 
</div>

---

## Demo

<div align="center">

![Marble x Nuke demo](docs/demo.gif)

*Full HD walkthrough on the [launch post](https://www.linkedin.com/in/patrick-crucke/).*

</div>

---

## What it does

**Marble x Nuke** is a native Nuke 17+ integration of the [World Labs Marble API](https://platform.worldlabs.ai). It lets compositors and VFX artists generate AI 3D worlds from text prompts or images, then immediately load the resulting Gaussian Splats as `.PLY` point clouds into Nuke's 3D viewport via `GeoImport`. No leaving the compositing app, no plugins to install, no external dependencies.

It bridges generative 3D and the most widely used compositing software on the planet, and it works on **Nuke Non-Commercial** too.

## Why it matters

Building set extensions, previs environments, or 3D backplates from scratch is slow. With Marble x Nuke, a one-line prompt becomes a navigable Gaussian Splat world inside Nuke's viewer in under a minute. The same loop works from a still image, a clean plate, or a set of reference photos. The result is a 3D world you can project, frame, and composite against.

## Nodes

<table>
<tr>
<th width="22%">Node</th>
<th>What it does</th>
</tr>
<tr><td><b>Marble T2W</b></td><td>Text-to-World. Describe a scene, get a 3D world.</td></tr>
<tr><td><b>Marble I2W</b></td><td>Image-to-World: single image, multi-image, or full reconstruction from up to 4 views.</td></tr>
<tr><td><b>Marble List</b></td><td>Browse, manage, and delete your generated worlds.</td></tr>
<tr><td><b>Marble Splats</b></td><td>Download and view Gaussian Splats from any world as PLY.</td></tr>
</table>

## Features

- 🌍 **One-click world generation** from text prompts or images
- ⚡ **Automatic Gaussian Splat download** in PLY format right after generation
- 🎬 **Auto `GeoImport`** node creation: select the node, press **V**, then **Tab** to enter 3D
- 🔧 **Built-in SPZ to PLY converter**, no external Python packages required
- 🖼️ **Multi-image & Reconstruct modes**: feed up to 4 views with azimuth control
- 🎚️ **Configurable splat resolution**: full, 500k, or 100k points
- 🆓 **Works with Nuke Non-Commercial**
- 🔐 **Local API key storage**: your key never leaves your machine

---

## Installation

### 1. Copy the plugin

Copy the `MarbleXnuke/` folder into your `.nuke` directory:

| OS | Path |
|----|------|
| **Windows** | `C:\Users\<YourName>\.nuke\MarbleXnuke\` |
| **macOS** | `/Users/<YourName>/.nuke/MarbleXnuke/` |
| **Linux** | `/home/<YourName>/.nuke/MarbleXnuke/` |

### 2. Register the plugin

Open (or create) `init.py` inside your `.nuke` directory and add:

```python
import nuke, os
nuke.pluginAddPath(os.path.join(os.path.expanduser("~/.nuke"), "MarbleXnuke"))
```

### 3. Set your API key

1. Get a key at [platform.worldlabs.ai/apiKeys](https://platform.worldlabs.ai/apiKeys)
2. In Nuke, create any **Marble** node from the **MarbleXnuke** toolbar menu
3. Paste your key and click **Save API Key**

That's it, you're ready to generate.

---

## Usage

### Text-to-World

1. Create a **Marble T2W** node from the MarbleXnuke menu
2. Type a prompt describing the world you want (`"a foggy cyberpunk alley at dawn"`)
3. Click **Generate World**
4. The Gaussian Splat loads automatically into a `GeoImport` node
5. Select the `GeoImport`, press **V** to view, then **Tab** to enter 3D

### Image-to-World

1. Connect an image to the **Marble I2W** node input
2. Optionally add a guidance prompt
3. Click **Generate World**
4. View the same way: select `GeoImport`, **V**, **Tab**

### Multi-Image / Reconstruct

1. Set **Image Mode** to `Multi-Image` or `Reconstruct`
2. Connect up to 4 images to the node inputs
3. Set azimuth angles per view
4. Generate and explore

---

## File structure

```
Marble-x-Nuke/
├── MarbleXnuke/
│   ├── init.py              # Plugin path registration
│   ├── menu.py              # Nuke menu entries
│   └── Python/
│       ├── marble_common.py # API client, SPZ decoder, shared utilities
│       ├── marble_t2w.py    # Text-to-World node
│       ├── marble_i2w.py    # Image-to-World node
│       ├── marble_list.py   # World browser node
│       ├── marble_splat.py  # Splat viewer node
│       └── MarbleXnuke/
│           ├── Logo.png     # Menu icons (multiple sizes)
│           └── __init__.py
├── docs/                    # Banner, logos, demo GIF
├── LICENSE                  # MIT
└── README.md
```

---

## Requirements

- **Nuke 17+** (Commercial, Indie, or Non-Commercial)
- **World Labs API key** ([get one here](https://platform.worldlabs.ai/apiKeys))
- **No external Python packages**: falls back to `urllib` if `requests` isn't available

---

## Troubleshooting

| Problem | Solution |
|---------|----------|
| Buttons don't respond | Delete the node and recreate it from the menu |
| No splat after generation | Click **View Splats in 3D** to retry the download |
| Write permission error | Change the **Output Directory** to a writable path |
| API key not working | Verify it at [platform.worldlabs.ai](https://platform.worldlabs.ai) |
| Splat too heavy | Switch resolution to `500k` or `100k` in the node |

---

## Roadmap

- [ ] Batch generation from a CSV of prompts
- [ ] Direct projection setup on `GeoImport` (camera-aligned)
- [ ] Snapshot-to-USD export
- [ ] OCIO color management for image inputs

Have an idea? [Open an issue](../../issues) or ping me on LinkedIn.

---

## Contributing

PRs and issues welcome. If you ship a plate built with Marble x Nuke, I'd love to see it. Tag me on LinkedIn.

---

## License

Released under the [MIT License](LICENSE). Free to use, modify, and ship in commercial work.

The MIT license covers **this plugin's source code only**. The 3D worlds you generate are **Output of the World Labs Marble API**, governed by [World Labs' Terms of Service](https://www.worldlabs.ai/terms-of-service) and your account tier. Commercial use of generated worlds requires an eligible (paid) World Labs plan.

---

## Disclaimer

Marble x Nuke is an independent, community-built integration. It is **not affiliated with, endorsed by, or sponsored by World Labs or Foundry**. "Marble", "World Labs", and "Nuke" are trademarks of their respective owners, used here for identification purposes only. You bring your own API key; the plugin runs locally and never uploads, stores, or redistributes your generated worlds.

---

## Credits

- **[World Labs](https://worldlabs.ai)**: the Marble API that makes this possible
- **[Foundry](https://www.foundry.com/products/nuke)**: for Nuke, the compositing standard
- Built and maintained by **SINAI R&D**

---

## About the author

**Patrick Crucke** explores the intersection of AI, 3D, and audiovisual production, building tools that bring generative pipelines into the hands of working VFX artists.

<a href="https://www.linkedin.com/in/patrick-crucke/"><img src="https://img.shields.io/badge/LinkedIn-Patrick%20Crucke-0A66C2?style=for-the-badge&logo=linkedin&logoColor=white" alt="LinkedIn"/></a>

If this project saved you time, a ⭐ on the repo and a like on the [launch post](https://www.linkedin.com/in/patrick-crucke/) go a long way.

---

<div align="center">

*Marble x Nuke. Open source VFX tooling, made with care.*

</div>
