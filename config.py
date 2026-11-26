"""Reads the settings from config.toml."""

import tomllib  # Reads .toml files (our config.toml), like parse_ini_file() in PHP.
from pathlib import Path  # File paths as objects: Path("a") / "b" gives "a/b".

# __file__ is the path of this file (like __FILE__ in PHP).
# .resolve() makes it absolute, .parent is its folder (like __DIR__ in PHP).
# All app files are in the same folder, so this is the project folder.
PROJECT_DIR = Path(__file__).resolve().parent


def load_config():
    """Read config.toml and return it as a dictionary (like an associative array in PHP)."""
    # "with open(...) as f:" opens the file and closes it automatically at the end
    # of the block, even if there is an error. "rb" = read binary (tomllib wants that).
    with open(PROJECT_DIR / "config.toml", "rb") as config_file:
        return tomllib.load(config_file)
