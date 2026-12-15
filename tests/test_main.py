"""Tests for main.py: input parsing and logging setup."""

import logging

import pytest

import config
import main


@pytest.mark.parametrize("user_input, expected", [
    ('all', [0, 1, 2]),
    ('ALL ', [0, 1, 2]),
    ('1', [0]),
    ('1,3', [0, 2]),
    (' 3 , 1 ', [2, 0]),
    ('2,2', [1]),                     # duplicates run once
])
def test_parse_constraint_selection(user_input, expected):
    assert main.parse_constraint_selection(user_input, 3) == expected


@pytest.mark.parametrize("user_input, message", [
    ('', 'empty'),
    ('0', '0'),
    ('4', '4'),
    ('1, abc', 'abc'),
    ('1,,2', "''"),
])
def test_parse_constraint_selection_rejects_bad_input(user_input, message):
    with pytest.raises(ValueError, match=message):
        main.parse_constraint_selection(user_input, 3)


@pytest.fixture
def restore_root_logger():
    root = logging.getLogger()
    handlers, level = root.handlers[:], root.level
    yield root
    for handler in root.handlers:
        if handler not in handlers:
            handler.close()
    root.handlers[:] = handlers
    root.setLevel(level)


def test_setup_logging_honours_level_and_console_flag(tmp_outputs, monkeypatch, restore_root_logger):
    monkeypatch.setitem(config.LOGGING, 'level', 'WARNING')
    monkeypatch.setitem(config.LOGGING, 'console', False)

    main.setup_logging()

    root = restore_root_logger
    assert root.level == logging.WARNING
    kinds = [type(h) for h in root.handlers]
    assert logging.FileHandler in kinds
    assert logging.StreamHandler not in kinds


def test_setup_logging_adds_console_when_enabled(tmp_outputs, monkeypatch, restore_root_logger):
    monkeypatch.setitem(config.LOGGING, 'console', True)

    main.setup_logging()

    assert logging.StreamHandler in [type(h) for h in restore_root_logger.handlers]
