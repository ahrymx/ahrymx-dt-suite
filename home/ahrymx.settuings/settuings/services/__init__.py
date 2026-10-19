"""System services: audio, network, power, appearance, system diagnostics.

Deliberately empty of imports. Re-exporting the services here made
`import settuings.services.audio` import all seven of them, and with them the
pydantic models behind them -- about 120ms, before the app had drawn anything,
on the way to one service. That is the opposite of what the app wants: a
service is built the first time a view asks for it, so opening Displays should
cost nothing for Bluetooth.

Import a service from its own module.
"""
