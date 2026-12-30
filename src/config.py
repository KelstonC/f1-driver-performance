from pathlib import Path

COLUMNS = [
    "position",
    "Driver.driverId",
    "Constructor.constructorId", 
    "season", 
    "round", 
    "circuit"
    ]
NAME_MAP = {
    "position": "position",
    "Driver.driverId": "driver_id",
    "Constructor.constructorId": "constructor_id",
    "season": "season",
    "round": "round",
}

LAPPED_REGEX = r"\+\d Lap(s|)"

# # Maps each PyMC dim name -> (label column, index column) in self.data
# DIMS: dict[str, tuple[str, str]] = {
#     "driver": ("driver_id", "driver_idx"),
#     "driver_season": ("driver_season", "driver_season_idx"),
#     "constructor": ("constructor_id", "constructor_idx"),
#     "constructor_season": ("constructor_season", "constructor_season_idx"),
#     "competitor": ("competitor", "competitor_idx"),
# }


class ProjectPaths:
    base_dir: Path = Path(__file__).resolve().parents[1]
    data_dir: Path = base_dir / "data"
    raw_data_dir: Path = data_dir / "raw"
    intermediate_data: Path = data_dir / "intermediate"
    qualifying: Path = intermediate_data / "qualifying"
    results: Path = intermediate_data / "results"
    logs: Path = data_dir / "logs"

    @classmethod
    def print_info(cls):
        attributes = [
            value for key, value in cls.__dict__.items()
            if not key.startswith('__')
            and not isinstance(value, classmethod)
        ]
        return attributes
