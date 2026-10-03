"""Views for settuings application.

Deliberately empty of imports. This package used to re-export all thirteen
views, which meant that importing any one of them imported all of them, and
the app's deferred `import_module("settuings.ui.views.audio")` would have
loaded Bluetooth, Displays and the rest on the way past. Import a view from
its own module.
"""
