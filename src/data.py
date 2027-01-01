from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from config import COLUMNS, LAPPED_REGEX, NAME_MAP, ProjectPaths

PATHS = ProjectPaths()


class RaceResults:
    def __init__(self, config: ProjectPaths):
        self.config = config
        self.raw_data: pd.DataFrame | None = None
        self.data: pd.DataFrame | None = None
        self.coordinates: dict | None = None
    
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
        reordered_positions = (
            df.sort_values(
                ["season", "round", "position", "laps"],
                ascending=[True, True, True, False],
                na_position="last"
            )
            .groupby(["season", "round"])
            .cumcount() + 1
        )
        df["position"] = reordered_positions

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
        """Create sequential index from 0 to N for column."""
        _, labels = pd.factorize(df[column], sort=True)
        return pd.DataFrame({rename: np.arange(len(labels)), column: labels})
    
    @staticmethod
    def check_sequence(df: pd.DataFrame, column: str):
        """Check whether column/index is sequential. Gaps will cause issues with the model."""
        if df[column].sort_values().diff().dropna().abs().max() > 1:
            raise ValueError(f"Column: {column} has a gap in order sequence.")

    def factorize(self) -> RaceResults:

        if self.data is None:
            raise RuntimeError("Load and clean data first!")

        df = self.data.copy()

        driver_idx = self.index_dataframe(df, "driver_id", "driver_idx")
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

        # Validate
        self.check_sequence(df, "competitor_idx")
        
        self.data = df
        self.coordinates = {
            "driver": driver_idx["driver_id"],
            "constructor": constructor_idx["constructor_id"],
            "season": season_idx["season"],
            "driver_season": driver_season_idx["driver_season"],
            "constructor_season": constructor_season_idx["constructor_season"],
            "competitor": competitor_idx["competitor"],
            "obs": np.arange(len(df)),
        }
        return self

    def to_rank_arrays(self) -> RankArrays:
        if self.data is None:
            raise RuntimeError("Load and clean data first!")
        if self.coordinates is None:
            raise RuntimeError("Factorize data first!")
        
        competitors = self.data.drop_duplicates("competitor_idx").sort_values("competitor_idx")
        
        order = self.data.sort_values(["season", "round", "position"])[["season", "position", "round", "competitor_idx"]]
        order["race_idx"] = order.groupby(["season", "round"]).ngroup() # 1 to N count, no repeats.
        order["slot"] =  order.groupby("race_idx").cumcount()

        race_labels = (order["season"].astype(str) + "_R" + order["round"].astype(str).str.zfill(2)).unique()
        slot_labels = order["position"].astype(str).str.zfill(2).unique() # This must be the position after ``factorize`` since drivers can be re-ordered.

        self.coordinates["race"] = race_labels
        self.coordinates["slot"] = slot_labels

        # Validate
        self.check_sequence(order, "slot")
        self.check_sequence(order, "race_idx")

        order_matrix = order.pivot(index="race_idx", columns="slot", values="competitor_idx")
        mask = order_matrix.notna().to_numpy()
        order_idx = order_matrix.fillna(0).astype(int).to_numpy()

        return RankArrays(
            competitors=competitors,
            order_matrix=order_matrix,
            mask=mask,
            order_idx=order_idx,
        )

@dataclass
class RankArrays:
    competitors: pd.DataFrame
    order_matrix: pd.DataFrame
    mask: np.array
    order_idx: np.array

