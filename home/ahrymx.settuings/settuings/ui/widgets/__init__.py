"""Custom widgets for the settuings UI.

Deliberately empty of imports, for the reason given in
`settuings/services/__init__.py`: the display canvas and the value stepper
belong to two views each, and re-exporting them here imported both before the
first frame of every other view.

Import a widget from its own module.
"""
