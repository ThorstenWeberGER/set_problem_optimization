"""
Shared fixtures for the test suite.

Every fixture builds small, hand-checkable data. No test touches the network,
writes into results/ or opens a browser: output paths point to a temp folder.
"""

import numpy as np
import pandas as pd
import pytest

import config


def _with_radians(df: pd.DataFrame) -> pd.DataFrame:
    df[['lat_rad', 'lon_rad']] = np.radians(df[['lat', 'lon']])
    return df


@pytest.fixture
def sample_cities_df():
    """Five big German cities, more than 150 km apart from each other."""
    return _with_radians(pd.DataFrame({
        'city_name': ['Berlin', 'Munich', 'Hamburg', 'Cologne', 'Frankfurt'],
        'plz': ['10115', '80331', '20095', '50667', '60311'],
        'population_total': [3645000, 1471508, 1852650, 1080278, 746878],
        'lat': [52.52, 48.14, 53.55, 50.94, 50.11],
        'lon': [13.40, 11.58, 10.00, 6.96, 8.68],
        'is_top_200': [True, True, True, True, False],
    }))


@pytest.fixture
def sample_customers_df():
    """One customer row per city, at the city's own coordinates. 1,600 customers."""
    return _with_radians(pd.DataFrame({
        'plz5': ['10115', '80331', '20095', '50667', '60311'],
        'city_name': ['Berlin', 'Munich', 'Hamburg', 'Cologne', 'Frankfurt'],
        'customer_count': [500, 400, 300, 250, 150],
        'lat': [52.52, 48.14, 53.55, 50.94, 50.11],
        'lon': [13.40, 11.58, 10.00, 6.96, 8.68],
    }))


@pytest.fixture
def constraint_set():
    """Constraint set in the same units as config.CONSTRAINT_SETS."""
    return {
        'name': 'Test',
        'max_distance_km': 50.0,
        'decay_start_km': 20.0,
        'cost_top_city': 0.8,
        'cost_standard': 1.0,
    }


@pytest.fixture
def tmp_outputs(tmp_path, monkeypatch):
    """Redirect every file the pipeline writes into a temp folder."""
    outputs = {
        'cities_cleaned': tmp_path / 'german_cities_cleaned.csv',
        'customers': tmp_path / 'customers.csv',
        'log_file': tmp_path / 'optimization_process.log',
        'optimized_locations': tmp_path / 'optimized_locations_{}.csv',
        'map_output': tmp_path / 'optimization_map_{}.html',
    }
    for key, path in outputs.items():
        monkeypatch.setitem(config.PATHS, key, str(path))
    return tmp_path


class FakeVariable:
    """Stands in for a solved PuLP variable."""

    def __init__(self, value):
        self._value = value

    def value(self):
        return self._value


@pytest.fixture
def make_vars():
    """Build {index: FakeVariable} from {index: value}."""
    def _make(values: dict) -> dict:
        return {idx: FakeVariable(v) for idx, v in values.items()}
    return _make


class FakeNominatim:
    """Offline stand-in for pgeocode.Nominatim('de') with a few real PLZ."""

    POSTAL_DATA = pd.DataFrame({
        'postal_code': ['01067', '10115', '10117', '20095', '50667', '60311', '80331', '99999'],
        'latitude': [51.0547, 52.5323, 52.5170, 53.5507, 50.9381, 50.1120, 48.1372, np.nan],
        'longitude': [13.7269, 13.3846, 13.3889, 10.0010, 6.9573, 8.6831, 11.5755, np.nan],
    })

    def __init__(self, country='de'):
        self._data = self.POSTAL_DATA.copy()

    def query_postal_code(self, codes):
        lookup = self._data.drop_duplicates('postal_code').set_index('postal_code')
        result = lookup.reindex(list(codes))
        return result.reset_index().rename(columns={'index': 'postal_code'})


@pytest.fixture
def fake_pgeocode(monkeypatch):
    """Replace pgeocode.Nominatim everywhere with the offline fake."""
    import pgeocode
    monkeypatch.setattr(pgeocode, 'Nominatim', FakeNominatim)
    return FakeNominatim
