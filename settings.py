"""Shared application identity, bundled resources and immutable job options."""
from dataclasses import dataclass
from pathlib import Path
import sys

APP_NAME = 'Thumbnail Studio'
APP_VERSION = '3.2.1'
USER_AGENT = f'ThumbnailStudio/{APP_VERSION}'


def resource_path(name):
    return Path(getattr(sys, '_MEIPASS', Path(__file__).parent)) / name


@dataclass(frozen=True)
class BatchOptions:
    mode: str = 'Auto'
    ocr_only: bool = False
    cache_path: str | None = None
