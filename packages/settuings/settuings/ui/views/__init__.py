"""Views for settuings application."""

from settuings.ui.views.appearance import AppearanceView
from settuings.ui.views.audio import AudioView
from settuings.ui.views.bluetooth import BluetoothView
from settuings.ui.views.displays import DisplaysView
from settuings.ui.views.inputs import InputsView
from settuings.ui.views.network import NetworkView
from settuings.ui.views.power import PowerView
from settuings.ui.views.services_view import ServicesView
from settuings.ui.views.system import SystemView
from settuings.ui.views.wm_view import WMView

__all__ = [
    "AppearanceView",
    "AudioView",
    "BluetoothView",
    "DisplaysView",
    "InputsView",
    "NetworkView",
    "PowerView",
    "ServicesView",
    "SystemView",
    "WMView",
]
