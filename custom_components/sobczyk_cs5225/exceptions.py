"""Exceptions for the Sobczyk CS5225 integration."""


class SobczykError(Exception):
    """Base class for errors raised by this integration."""


class FrameError(SobczykError):
    """A notification is not a well-formed frame."""


class UnsupportedDeviceError(SobczykError):
    """The device lacks the expected notification characteristic."""


class NoDataError(SobczykError):
    """The device is connected but sends no valid data."""
