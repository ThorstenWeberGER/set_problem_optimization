"""Tests for modules/customer_generator.py: synthetic customers and PLZ handling."""

import numpy as np
import pandas as pd
import pytest

import config
from modules import customer_generator, validator


VALID_PLZS = ['01067', '10115', '10117', '10119', '20095', '20097', '50667', '60311', '80331']


@pytest.fixture
def small_generation(monkeypatch):
    """Generate 1,000 customers from a fixed list of valid PLZ."""
    monkeypatch.setitem(config.CUSTOMER_GENERATION, 'total_customers', 1000)
    monkeypatch.setattr(customer_generator, '_get_valid_german_plzs', lambda: list(VALID_PLZS))
    np.random.seed(7)


def test_pick_nearby_plzs_stays_in_range_and_spreads_evenly():
    valid = customer_generator._to_plz_numbers(['10115', '10117', '10119', '10178', '80331'])
    np.random.seed(0)

    picks = customer_generator._pick_nearby_plzs('10178', 80, valid, size=4000)

    assert set(picks) == {'10115', '10117', '10119', '10178'}
    # Each of the 4 PLZ in range gets about a quarter, the base PLZ is not favoured
    assert pd.Series(picks).value_counts(normalize=True).max() < 0.3


def test_pick_nearby_plzs_never_scatters_customers_across_germany():
    """Hamburg's base PLZ 20038 has no map shape. Customers must still land in Hamburg."""
    valid = customer_generator._to_plz_numbers(['01067', '20095', '20097', '80331'])
    np.random.seed(0)

    picks = customer_generator._pick_nearby_plzs('20038', 20, valid, size=500)

    # Nothing in 20018-20058, so every customer goes to the numerically closest PLZ
    assert set(picks) == {'20095'}


def test_generate_customer_data_hits_total_and_uses_valid_plz(small_generation, sample_cities_df):
    df = customer_generator.generate_customer_data(sample_cities_df)

    assert df['customer_count'].sum() == 1000
    assert set(df['plz5']) <= set(VALID_PLZS)
    assert (df['customer_count'] > 0).all()
    assert 'Rural Area' in set(df['city_name'])


def test_handle_duplicate_plz_sums_counts():
    df = pd.DataFrame({
        'plz5': ['10115', '10115', '20095'],
        'customer_count': [100, 150, 200],
        'city_name': ['Berlin', 'Potsdam', 'Hamburg'],
    })

    result = customer_generator._handle_duplicate_plz(df)

    assert len(result) == 2
    assert result.set_index('plz5').loc['10115', 'customer_count'] == 250
    assert result['customer_count'].sum() == 450
    validator.check_customer_uniqueness(result)


def test_load_or_generate_reads_existing_file(tmp_outputs, sample_cities_df, monkeypatch):
    pd.DataFrame({'plz5': ['01067', '10115', '10115'],
                  'customer_count': [4, 5, 6],
                  'city_name': ['Dresden', 'Berlin', 'Berlin']}
                 ).to_csv(tmp_outputs / 'customers.csv', index=False)
    monkeypatch.setattr(customer_generator, 'generate_customer_data',
                        lambda _: pytest.fail('must not regenerate'))

    df = customer_generator.load_or_generate_customers(sample_cities_df, force_regenerate=False)

    assert list(df['plz5']) == ['01067', '10115']   # leading zero kept, duplicates merged
    assert df['customer_count'].sum() == 15


def test_load_or_generate_regenerates_and_saves(tmp_outputs, small_generation, sample_cities_df):
    df = customer_generator.load_or_generate_customers(sample_cities_df, force_regenerate=True)

    saved = pd.read_csv(tmp_outputs / 'customers.csv', dtype={'plz5': str})
    assert df['customer_count'].sum() == 1000
    assert saved['customer_count'].sum() == 1000
    assert not df['plz5'].duplicated().any()
