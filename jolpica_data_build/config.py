import logging
from pathlib import Path


# Constants
BASE_URL = "https://api.jolpi.ca/ergast/f1/"
SEASONS = [2022, 2023, 2024, 2025, 2026]

def configure_logging(file_path: Path | str) -> logging:
    """Configure logging to both console and file"""

    log_filename = Path(file_path)

    logger = logging.getLogger()
    logger.setLevel(logging.INFO)

    # Formatter
    formatter = logging.Formatter(
        "{asctime} - {levelname} - {message}",
        style="{",
        datefmt="%Y-%m-%d %H:%M"
    )

    # Console handler
    console_handler = logging.StreamHandler()
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)

    # File handler
    file_handler = logging.FileHandler(log_filename)
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)

    return logger
