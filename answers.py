"""How the model writes an action: its name, then the values in this order, as in window_action|move_workspace|3."""

VALUES = {
  "open_app": ("name",), "open_panel": ("panel",), "open_url": ("url", "private"), "web_search": ("engine", "query"),
  "set_theme": ("theme",), "adjust_audio": ("action", "value"), "adjust_display": ("action", "value"), "media_control": ("action",),
  "window_action": ("action", "workspace"), "switch_workspace": ("target",), "desktop_action": ("action", "minutes", "label"),
  "dictate_text": ("text",), "see_screen": (), "quick_reply": ("text",), "escalate": ("target",),
}

def written(tool, args):
  return "|".join([tool, *("private" if key == "private" else str(args[key]) for key in VALUES[tool] if args.get(key) not in (None, "", False))])
