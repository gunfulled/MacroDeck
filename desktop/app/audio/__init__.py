"""Audio helpers for MacroDeck."""

from .volume import (
    VOLUME_INPUT,
    VOLUME_MASTER,
    VOLUME_OUTPUT,
    VolumeController,
    VolumeTarget,
    available,
    per_app_supported,
)

__all__ = [
    "VolumeController",
    "VolumeTarget",
    "VOLUME_MASTER",
    "VOLUME_OUTPUT",
    "VOLUME_INPUT",
    "available",
    "per_app_supported",
]
