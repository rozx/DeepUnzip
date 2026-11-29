"""
The views of the graphical program (PySide6).
图形界面的视图（PySide6）。

A view renders the view model (`deepunzip.gui.view_model`) and forwards what
the user does to the controller. It decides nothing: which buttons work,
what a click does and how an engine event changes the screen are the
controller's. What a view keeps for itself is only what is on screen and
nowhere else: which entry is selected, and what was typed.
"""
