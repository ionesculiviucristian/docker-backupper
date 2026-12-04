from yaml import load

try:
    from yaml import CSafeLoader as Loader
except ImportError:
    from yaml import SafeLoader as Loader

from docker_backupper.models import Config
from docker_backupper.paths import YAML_FILE_PATH

REQUEST_TIMEOUT_SECONDS = 30


def load_config() -> Config:
    if not YAML_FILE_PATH.exists():
        print(f"{YAML_FILE_PATH} not found, using default config!")

        return Config()

    with YAML_FILE_PATH.open() as stream:
        return Config.model_validate(load(stream, Loader=Loader) or {})


config = load_config()
