import yaml
import os
from dataclasses import dataclass, field
from typing import List


@dataclass
class SmppConfig:
    host: str = "0.0.0.0"
    port: int = 2775


@dataclass
class WebConfig:
    host: str = "0.0.0.0"
    port: int = 8080


@dataclass
class UserConfig:
    system_id: str = ""
    password: str = ""


@dataclass
class LoggingConfig:
    level: str = "INFO"


@dataclass
class AppConfig:
    smpp: SmppConfig = field(default_factory=SmppConfig)
    web: WebConfig = field(default_factory=WebConfig)
    users: List[UserConfig] = field(default_factory=list)
    logging: LoggingConfig = field(default_factory=LoggingConfig)


def load_config(path: str = None) -> AppConfig:
    if path is None:
        path = os.path.join(os.path.dirname(__file__), "config.yaml")

    with open(path, "r") as f:
        raw = yaml.safe_load(f)

    cfg = AppConfig()

    if "smpp" in raw:
        cfg.smpp = SmppConfig(**raw["smpp"])

    if "web" in raw:
        cfg.web = WebConfig(**raw["web"])

    if "users" in raw:
        cfg.users = [UserConfig(**u) for u in raw["users"]]

    if "logging" in raw:
        cfg.logging = LoggingConfig(**raw["logging"])

    return cfg
