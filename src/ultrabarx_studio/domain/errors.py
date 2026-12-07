"""Exception hierarchy shared by all layers."""


class StudioError(Exception):
    """Base class for every error raised deliberately by Studio."""


class TransportError(StudioError):
    """Talking to the device failed."""


class PairingRequiredError(TransportError):
    """The device has not authorised this client yet."""


class PluginError(StudioError):
    """A plugin is invalid or failed."""


class ActionError(StudioError):
    """An action could not be run."""


class UpdateError(StudioError):
    """Checking for or installing an update failed."""
