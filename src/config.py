"""Application configuration primitives."""

from __future__ import annotations

import os
from dataclasses import asdict, dataclass
from pathlib import Path


@dataclass(slots=True)
class AppConfig:
    app_name: str = "EasyDataset"
    env: str = "development"
    debug: bool = False
    host: str = "127.0.0.1"
    port: int = 5000
    data_root: Path = Path.cwd()

    def to_mapping(self) -> dict[str, object]:
        mapping = asdict(self)
        mapping["data_root"] = str(self.data_root)
        return mapping


def _read_bool(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default

    return value.strip().lower() in {"1", "true", "yes", "on"}


def get_config() -> AppConfig:
    return AppConfig(
        app_name=os.getenv("EASYDATASET_APP_NAME", "EasyDataset"),
        env=os.getenv("EASYDATASET_ENV", "development"),
        debug=_read_bool("EASYDATASET_DEBUG", False),
        host=os.getenv("EASYDATASET_HOST", "127.0.0.1"),
        port=int(os.getenv("EASYDATASET_PORT", "5000")),
        data_root=Path(os.getenv("EASYDATASET_DATA_ROOT", Path.cwd())).expanduser().resolve(),
    )
