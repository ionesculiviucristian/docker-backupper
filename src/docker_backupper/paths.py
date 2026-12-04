from pathlib import Path

PROJECT_PATH = Path(__file__).resolve().parent.parent.parent

CONFIG_FILE_NAME = "config.yml"

local_config_path = Path(CONFIG_FILE_NAME)

YAML_FILE_PATH = local_config_path if local_config_path.is_file() else PROJECT_PATH / CONFIG_FILE_NAME
