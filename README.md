<div align="center">

<img src="docs/marble-logo.png" alt="Marble" height="80"/> &nbsp;&nbsp;✕&nbsp;&nbsp; <img src="docs/nuke-logo.png" alt="Nuke" height="80"/>

# Marble x Nuke

### Generate AI-powered 3D worlds and view them as Gaussian Splats — directly inside Nuke 17+.

[![Nuke 17+](https://img.shields.io/badge/Nuke-17%2B-FFC72C?style=flat-square&logo=foundry&logoColor=black)](https://www.foundry.com/products/nuke)
[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-22c55e?style=flat-square)](LICENSE)
[![Platform](https://img.shields.io/badge/Windows%20%7C%20macOS%20%7C%20Linux-lightgrey?style=flat-square)](#requirements)
[![World Labs API](https://img.shields.io/badge/World%20Labs-Marble%20API-7c3aed?style=flat-square)](https://platform.worldlabs.ai)

<img src="docs/hero.jpeg" alt="Marble x Nuke hero" width="820"/>

</div>

---

## Demo

<div align="center">

![Marble x Nuke demo](docs/demo.gif)

*HD demo video available in the [latest release](../../releases/latest).*

</div>

---

## What it does

**Marble x Nuke** is a native Nuke 17+ integration of the [World Labs Marble API](https://platform.worldlabs.ai). It lets compositors and VFX artists generate AI 3D worlds from text prompts or images, then immediately load the resulting Gaussian Splats as `.PLY` point clouds into Nuke's 3D viewport via `GeoImport` — no leaving the compositing app, no plugins to install, no external dependencies.

It bridges generative 3D and the most widely used compositing software on the planet — and it works on **Nuke Non-Commercial** too.

## Why it matters

Building set extensions, previs environments, or 3D backplates from scratch is slow. With Marble x Nuke, a one-line prompt becomes a navigable Gaussian Splat world inside Nuke's viewer in under a minute. The same loop works from a still image, a clean plate, or a set of reference photos — the result is a 3D world you can project, frame, and composite against.

## Nodes

<table>
<tr>
<th width="22%">Node</th>
<th>What it does</th>
</tr>
<tr><td><b>Marble T2W</b></td><td>Text-to-World — describe a scene, get a 3D world.</td></tr>
<tr><td><b>Marble I2W</b></td><td>Image-to-World — single image, multi-image, or full reconstruction from up to 4 views.</td></tr>
<tr><td><b>Marble List</b></td><td>Browse, manage, and delete your generated worlds.</td></tr>
<tr><td><b>Marble Splats</b></td><td>Download and view Gaussian Splats from any world as PLY.</td></tr>
</table>

## Features

- 🌍 **One-click world generation** from text prompts or images
- ⚡ **Automatic Gaussian Splat download** in PLY format right after generation
- 🎬 **Auto `GeoImport`** node creation — select the node, press **V**, then **Tab** to enter 3D
- 🔧 **Built-in SPZ → PLY converter** — no external Python packages required
- 🖼️ **Multi-image & Reconstruct modes** — feed up to 4 views with azimuth control
- 🎚️ **Configurable splat resolution** — full, 500k, or 100k points
- 🆓 **Works with Nuke Non-Commercial**
- 🔐 **Local API key storage** — your key never leaves your machine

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

That's it — you're ready to generate.

---

## Usage

### Text-to-World

1. C