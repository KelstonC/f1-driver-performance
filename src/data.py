from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from config import COLUMNS, DIMS, LAPPED_REGEX, NAME_MAP, ProjectPaths

PATHS = ProjectPaths()


class RaceResults:
    def __init__(self, config: ProjectPaths):
        self.config = config
        self.raw_data: pd.DataFrame | None = None
        self.data: pd.DataFrame | None = None
    
    def load_data(self, endpoint: str) -> RaceResults:
        endpoint = endpoint.replace(".csv", "") + ".csv"
        df = pd.read_csv(self.config.results / endpoint)
        self.raw_data = df
        return self

    def collect(self) -> pd.DataFrame:
        if self.data is None:
            return self.raw_data
        return self.data

    def _drop_non_finishers(
        self,
    ) -> RaceResults:
        if self.raw_data is None:
            raise RuntimeError("Load data first: ``RaceResults.load_data()``")

        df = self.raw_data.copy()
        df = (
            df.loc[
            (df["status"] == "Finished") 
            | (df["status"] == "Lapped")
            | (df["status"].str.match(LAPPED_REGEX))
            ]
        )
        # Re-rank drivers
        df["position_finish"] = (
            df.sort_values(
                ["season", "round", "position", "laps"],
                ascending=[True, True, True, False],
                na_position="last"
            )
            .groupby(["season", "round"])
            .cumcount() + 1
        )

        self.data = df
        return self
    
    def clean(
        self, 
        columns: list[str] | None = COLUMNS, 
        rename_map: dict[str] | None = NAME_MAP
    ) -> RaceResults:
        """Clean data."""
        if self.raw_data is None:
            raise RuntimeError("Load data first: ``RaceResults.load_data()``")
        
        df = self.raw_data.copy()
        df = self._drop_non_finishers().collect()

        if columns is not None:
            df = df[columns]
        if rename_map is not None:
            df = df.rename(columns=rename_map)

        # Create index variables
        df["driver_season"] = df["driver_id"] + "-" + df["season"].astype(str)
        df["constructor_season"] = df["constructor_id"] + "-" + df["season"].astype(str)
        df["competitor"] = df["driver_id"] + "-" + df["constructor_id"] + "-" + df["season"].astype(str)

        self.data = df
        return self

    @staticmethod
    def index_dataframe(
        df: pd.DataFrame, 
        column: str, 
        rename: str
    ) -> pd.DataFrame:
        _, labels = pd.factorize(df[column], sort=True)
        return pd.DataFrame({rename: np.arange(len(labels)), column: labels})

    def factorize(self) -> RaceResults:

        if self.data is None:
            raise RuntimeError("Load and clean data first!")

        df = self.data.copy()

        driver_idx = self.index_dataframe(df, "driver_id", "driver_idx",)
        constructor_idx = self.index_dataframe(df, "constructor_id", "constructor_idx")
        season_idx = self.index_dataframe(df, "season", "season_idx")

        driver_season_idx = self.index_dataframe(df, "driver_season", "driver_season_idx")
        constructor_season_idx = self.index_dataframe(df, "constructor_season", "constructor_season_idx")
        competitor_idx = self.index_dataframe(df, "competitor", "competitor_idx")

        df = (
            df.merge(driver_idx, on="driver_id", how="left")
            .merge(constructor_idx, on="constructor_id", how="left")
            .merge(season_idx, on="season", how="left")
            .merge(driver_season_idx, on="driver_season", how="left")
            .merge(constructor_season_idx, on="constructor_season", how="left")
            .merge(competitor_idx, on="competitor", how="left")
            )
        
        self.data = df
        return self

    def coordinates(self) -> dict[str, pd.Index]:
        """
        Build PyMC coordinate labels for each model dimension.

        Labels are ordered by their integer index, so ``coords[dim][k]``
        is the label of the group whose index equals ``k``.

        Returns
        -------
        dict[str, pandas.Index]
            Mapping of dimension name to an Index of labels, ready to pass
            as ``pm.Model(coords=...)``.

        Raises
        ------
        RuntimeError
            If ``factorize()`` has not been run yet.

        Examples
        --------
        >>> rr = RaceResults(PATHS).load_data("results").clean().factorize()
        >>> coords = rr.coordinates()
        >>> coords["driver"][:3]
        Index(['albon', 'alonso', 'bottas'], dtype='object', name='driver')
        """
        df = self.data
        if df is None or not {idx for _, idx in DIMS.values()} <= set(df.columns):
            raise RuntimeError("Run load_data(), clean() and factorize() first.")

        coords = []
        for dim, (label_col, idx_col) in DIMS.items():
            lookup = (
                df[[label_col, idx_col]]
                .drop_duplicates()
                .astype({idx_col: int})
                .sort_values(idx_col)
            )
            # Sanity check: indices must be exactly 0..n-1 with one label each
            if not np.array_equal(lookup[idx_col].to_numpy(), np.arange(len(lookup))):
                raise ValueError(f"{idx_col} is not a clean 0..n-1 index.")
            coords.append(
                MappingEntry(
                    name=dim, 
                    key=lookup[label_col].values, 
                    value=lookup[idx_col].values
                    )
                )
        
        return Dimensions(entries=coords)


@dataclass
class MappingEntry:
    name: str
    key: str
    value: str


@dataclass
class Dimensions:
    entries: list[MappingEntry]
    dimensions: dict[str, dict[str, int]] = field(init=False)

    def __post_init__(self):
        self.dimensions = {
            entry.name: {"id": entry.key, "idx": entry.value}
            for entry in self.entries
        }
