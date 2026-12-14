# CreaPrompt for SpaghUI

Native SpaghUI port of [ComfyUI_CreaPrompt](https://github.com/tritant/ComfyUI_CreaPrompt), with two nodes:

- **CreaPrompt Dynamic node**: builds random prompts from the CreaPrompt categories (one CSV file per category) or from a collection, with an optional Qwen3-VL Enhancer. The Enhancer can also use up to three images, a video and a connected text.
- **CreaPrompt Multi Prompts**: takes one prompt per line, adds a prefix and a suffix, and outputs a sequence of prompts with one seed per prompt. Nodes connected after it run once per prompt.

## Installation

Install the pack from the SpaghUI Manager, or copy this folder to `data/custom_nodes/spaghui_creaprompt` and restart SpaghUI.

## Usage

- Use **➕ Add Category**, **➖ Remove Category** and **🧹 Remove All** to choose the categories. Set each one to a fixed value, to `🎲random` or to `disabled`.
- Categories presets are saved to the `presets` folder of the pack. `default_combos.txt` holds the categories that a new node starts with.
- Collections are the `.txt` files in the `collections` folder, one prompt per line.
- Connect **prompt** and **seed** of the Dynamic node to **Multi prompts** and **seed base** of Multi Prompts to generate several prompts in one run.

## Enhancer

When the Enhancer is enabled, the model is downloaded on first use to `models/LLM` in the SpaghUI folder (default `hfmaster/Qwen3-VL-4B`). The `int4` and `int8` precisions appear when `bitsandbytes` is installed.

## License

MIT
