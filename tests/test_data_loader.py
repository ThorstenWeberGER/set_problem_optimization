"""Tests for modules/data_loader.py: city cleaning, PLZ handling, geocoding."""

import numpy as np
import pandas as pd
import pytest

import config
from modules import data_loader


@pytest.mark.parametrize("raw, expected", [
    ('10115', '10115'),
    ('1067', '01067'),
    (1067, '01067'),
    (1067.0, '01067'),
    ('1067.0', '01067'),
    (10100.0, '10100'),
    (' 80331 ', '80331'),
])
def test_normalize_plz(raw, expected):
    assert data_loader.normalize_plz(raw) == expected


@pytest.mark.parametrize("raw, target, expected", [
    ('1.234,56', float, 1234.56),
    ('3.685.265', int, 3685265),
    (891.12, float, 891.12),
    (3685265.0, int, 3685265),
    (np.nan, int, 0),
    ('', float, 0.0),
])
def test_convert_numeric_ger_to_eng(raw, target, expected):
    result = data_loader._convert_numeric_ger_to_eng(raw, target)
    assert result == pytest.approx(expected)
    assert isinstance(result, target)


def test_convert_numeric_returns_target_type_on_garbage():
    """A value that cannot be parsed becomes 0 of the requested type."""
    assert isinstance(data_loader._convert_numeric_ger_to_eng('abc', float), float)
    assert isinstance(data_loader._convert_numeric_ger_to_eng('abc', int), int)


def _write_cities_excel(path, rows):
    pd.DataFrame(rows).to_excel(path, index=False, engine='openpyxl')


def test_load_and_clean_cities(tmp_outputs, monkeypatch):
    excel = tmp_outputs / 'cities.xlsx'
    _write_cities_excel(excel, {
        'city_name': ['Berlin, Stadt', 'Dresden, Landeshauptstadt', 'Kleinstadt'],
        'plz': [10178.0, 1067.0, 99999.0],
        'population_total': [3685265.0, 556227.0, 1000.0],
    })
    monkeypatch.setitem(config.PATHS, 'cities_excel', str(excel))

    df = data_loader.load_and_clean_cities()

    assert list(df['city_name']) == ['Berlin', 'Dresden', 'Kleinstadt']
    assert df.loc[0, 'city_type'] == 'Stadt'
    assert list(df['plz']) == ['10178', '01067', '99999']
    assert df['population_total'].dtype.kind == 'i'
    assert (tmp_outputs / 'german_cities_cleaned.csv').exists()


def test_top_200_flag_marks_exactly_200_cities_even_with_ties(tmp_outputs, monkeypatch):
    """Ties at rank 200 used to flag more than 200 cities."""
    excel = tmp_outputs / 'cities.xlsx'
    populations = list(range(1_000_000, 1_000_000 - 199 * 10, -10))  # ranks 1-199
    populations += [5000, 5000, 5000]                                  # tie at rank 200
    _write_cities_excel(excel, {
        'city_name': [f'City {i}' for i in range(len(populations))],
        'plz': [10000 + i for i in range(len(populations))],
        'population_total': populations,
    })
    monkeypatch.setitem(config.PATHS, 'cities_excel', str(excel))

    df = data_loader.load_and_clean_cities()

    assert df['is_top_200'].sum() == 200


def test_add_coordinates_filters_invalid_plz_and_adds_radians(fake_pgeocode):
    df_in = pd.DataFrame({'plz5': ['10115', '1067.0', '00000', '99999'],
                          'customer_count': [5, 3, 2, 1]})

    df = data_loader.add_coordinates(df_in, 'plz5')

    # '00000' is unknown, '99999' has no coordinates: both are dropped
    assert list(df['plz5']) == ['10115', '01067']
    assert list(df.index) == [0, 1]
    assert df.loc[0, 'lat'] == pytest.approx(52.5323)
    assert df.loc[0, 'lat_rad'] == pytest.approx(np.radians(52.5323))
    assert df[['lat', 'lon', 'lat_rad', 'lon_rad']].notna().all().all()


def test_add_coordinates_does_not_change_the_callers_dataframe(fake_pgeocode):
    df_in = pd.DataFrame({'plz5': ['1067.0', '10115'], 'customer_count': [3, 5]})

    data_loader.add_coordinates(df_in, 'plz5')

    assert list(df_in['plz5']) == ['1067.0', '10115']
    assert 'lat' not in df_in.columns
