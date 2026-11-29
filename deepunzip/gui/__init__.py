"""
The graphical program (optional; see openspec/changes/archive/2026-11-29-add-gui-app/).
图形界面程序（可选）。

Layers:

- `view_model.py`, `queue_model.py`, `updates.py`, `result_view.py`,
  `threads.py` and `controller.py` (the queue and its runs),
  `password_books.py`, `rule_editor.py`, `settings_store.py`, `settings.py`,
  `links.py` and `overview.py` (the other pages and the waiting overview)
  hold every decision and import nothing from the graphical toolkit, so they
  are tested without a display.
- The toolkit layer (the bridge, the views, the theme) only renders the view
  model and forwards what the user does.

The command line never imports this package, and no module in it calls
`t()` at import time: the language is set before the first view is built.
"""
