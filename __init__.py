"""CreaPrompt — native SpaghUI pack (Dynamic node and Multi Prompts).

The original CreaPrompt sources run unchanged except where they called ComfyUI;
those calls now use SpaghUI services (see ``native/``).
"""
__version__ = "1.0.4"

from .native.nodes import declare
from .native.services import ROUTES
from .creaprompt import CreaPrompt_0, CreaPrompt_list

NODES = {
    "creaprompt_dynamic": declare(
        "creaprompt_dynamic", CreaPrompt_0, "CreaPrompt_0", "CreaPrompt Dynamic node", icon="✦",
        description="Random prompts from the CreaPrompt categories and collections, with the optional Qwen3-VL Enhancer.",
        # The original takes a video as IMAGE frames; a SpaghUI video works too.
        accepted={"video": ("image", "video")},
        # IS_CHANGED returns NaN: a new prompt on every run.
        volatile=True,
        # SpaghUI's text layout: the text boxes fill the node and follow its size.
        editor="text",
    ),
    "creaprompt_multi_prompts": declare(
        "creaprompt_multi_prompts", CreaPrompt_list, "CreaPrompt List", "CreaPrompt Multi Prompts", icon="☰",
        description="One prompt per line, with prefix and suffix, and one seed per prompt; downstream nodes run once per prompt.",
        # SpaghUI's text layout: the text boxes fill the node and follow its size.
        editor="text",
    ),
}

WEB_MODULES = {}
