"""Tests for modules/validator.py: fail-fast checks and config validation."""

import copy

import pandas as pd
import pytest

import config
from modules import validator


def test_check_input_files_passes_with_shipped_sources():
    validator.check_input_files()


def test_check_input_files_raises_on_missing_file(monkeypatch, tmp_path):
    monkeypatch.setitem(config.PATHS, 'cities_excel', str(tmp_path / 'missing.xlsx'))
    with pytest.raises(validator.ValidationError, match='missing.xlsx'):
        validator.check_input_files()


def test_check_file_structure_raises_on_missing_column():
    df = pd.DataFrame({'plz5': ['10115']})
    with pytest.raises(validator.ValidationError, match='customer_count'):
        validator.check_file_structure(df, ['plz5', 'customer_count'], 'Customer data')


def test_check_file_structure_raises_on_empty_data():
    df = pd.DataFrame(columns=['plz5', 'customer_count'])
    with pytest.raises(validator.ValidationError, match='no rows'):
        validator.check_file_structure(df, ['plz5', 'customer_count'], 'Customer data')


def test_check_constraint_logic_accepts_shipped_sets():
    for constraint_set in config.CONSTRAINT_SETS:
        validator.check_constraint_logic(constraint_set)


def test_check_constraint_logic_rejects_decay_beyond_max(constraint_set):
    constraint_set['decay_start_km'] = constraint_set['max_distance_km']
    with pytest.raises(validator.ValidationError, match='decay_start_km'):
        validator.check_constraint_logic(constraint_set)


def test_check_constraint_logic_names_missing_keys(constraint_set):
    del constraint_set['cost_standard']
    with pytest.raises(validator.ValidationError, match='cost_standard'):
        validator.check_constraint_logic(constraint_set)


def test_check_constraint_logic_rejects_costs_that_bonuses_wipe_out(constraint_set):
    """Cost minus the maximum bonus must stay positive, or opening a store is free."""
    max_bonus = config.OPTIMIZATION['customer_bonus'] + config.OPTIMIZATION['prestige_bonus']
    constraint_set['cost_top_city'] = max_bonus
    with pytest.raises(validator.ValidationError, match='bonus'):
        validator.check_constraint_logic(constraint_set)


def test_check_config_passes_with_shipped_config():
    validator.check_config()


@pytest.mark.parametrize("section, key, value, message", [
    ('MAP', 'plz_shading', 'rainbow', 'plz_shading'),
    ('MAP', 'citizens_scale_max', 0, 'citizens_scale_max'),
    ('OPTIMIZATION', 'service_level', 1.5, 'service_level'),
    ('OPTIMIZATION', 'min_weight_at_max', -0.1, 'min_weight_at_max'),
    ('CUSTOMER_GENERATION', 'total_customers', 0, 'total_customers'),
])
def test_check_config_rejects_out_of_range_values(monkeypatch, section, key, value, message):
    monkeypatch.setitem(getattr(config, section), key, value)
    with pytest.raises(validator.ValidationError, match=message):
        validator.check_config()


def test_check_config_rejects_distribution_not_summing_to_one(monkeypatch):
    distribution = copy.deepcopy(config.CUSTOMER_GENERATION['distribution'])
    distribution['rural'] = 0.5
    monkeypatch.setitem(config.CUSTOMER_GENERATION, 'distribution', distribution)
    with pytest.raises(validator.ValidationError, match='distribution'):
        validator.check_config()


def test_check_coverage_feasibility_raises_when_impossible(constraint_set):
    df = pd.DataFrame({'customer_count': [10, 90]})
    coverage = {0: [0], 1: []}
    with pytest.raises(validator.ValidationError, match='IMPOSSIBLE'):
        validator.check_coverage_feasibility(coverage, df, constraint_set)


def test_check_customer_uniqueness_raises_on_duplicates():
    df = pd.DataFrame({'plz5': ['10115', '10115'], 'customer_count': [1, 2]})
    with pytest.raises(validator.ValidationError):
        validator.check_customer_uniqueness(df)
