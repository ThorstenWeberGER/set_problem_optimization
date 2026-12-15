"""Tests for modules/visualizer.py: PLZ shading, markers, legends, saved HTML."""

import copy
import re
from unittest.mock import MagicMock, patch

import folium
import pandas as pd
import pytest

import config
from modules import visualizer


MOCK_TOPO = {
    "type": "Topology",
    "arcs": [[[13.3, 52.4], [13.3, 52.6], [13.5, 52.6], [13.5, 52.4], [13.3, 52.4]]],
    "objects": {"data": {"type": "GeometryCollection", "geometries": [
        {"type": "Polygon", "arcs": [[0]], "properties": {"plz": "60311", "einwohner": 4000}},
        {"type": "Polygon", "arcs": [[0]], "properties": {"plz": "20095", "einwohner": 30000}},
        {"type": "Polygon", "arcs": [[0]], "properties": {"plz": "10115", "einwohner": 12500}},
        {"type": "Polygon", "arcs": [[0]], "properties": {}},
    ]}},
}

SHADING_LABELS = ['PLZ shading: off', 'PLZ shading: citizens', 'PLZ shading: customers']


def _choropleth(df_customers, map_obj=None):
    with patch('builtins.open', MagicMock()), \
         patch('json.load', MagicMock(return_value=copy.deepcopy(MOCK_TOPO))):
        return visualizer._add_postal_code_choropleth_layer(
            map_obj or folium.Map(tiles=None), df_customers)


def _shading_groups(map_obj) -> dict:
    """Base layers (radio buttons) of the map, by label."""
    return {c.layer_name: c for c in map_obj._children.values()
            if isinstance(c, folium.FeatureGroup) and not c.overlay}


def _topo_layer(group) -> folium.TopoJson:
    return next(c for c in group._children.values() if isinstance(c, folium.TopoJson))


def test_choropleth_injects_customer_counts_into_topojson():
    df = pd.DataFrame({'plz5': ['60311', '60313', '20095'], 'customer_count': [100, 150, 200]})

    customer_map, topo, min_val, max_val = _choropleth(df)

    assert customer_map == {'60311': 100, '60313': 150, '20095': 200}
    counts = [g['properties']['customer_count'] for g in topo['objects']['data']['geometries']]
    assert counts == [100, 200, 0, 0]
    assert (min_val, max_val) == (100, 200)


def test_shading_offers_off_citizens_and_customers_as_radio_buttons():
    real_map = folium.Map(tiles=None)
    _choropleth(pd.DataFrame({'plz5': ['10115'], 'customer_count': [5]}), real_map)

    groups = _shading_groups(real_map)

    assert list(groups) == SHADING_LABELS
    assert not list(groups['PLZ shading: off']._children.values())   # off = empty layer
    for label in SHADING_LABELS[1:]:
        tooltip = next(c for c in _topo_layer(groups[label])._children.values()
                       if isinstance(c, folium.GeoJsonTooltip))
        assert tooltip.fields == ['plz', 'einwohner', 'customer_count']


@pytest.mark.parametrize("mode, label", zip(['off', 'citizens', 'customers'], SHADING_LABELS))
def test_only_the_configured_shading_shows_when_the_map_opens(monkeypatch, mode, label):
    monkeypatch.setitem(config.MAP, 'plz_shading', mode)
    real_map = folium.Map(tiles=None)
    _choropleth(pd.DataFrame({'plz5': ['10115'], 'customer_count': [5]}), real_map)

    shown = [name for name, group in _shading_groups(real_map).items() if group.show]

    assert shown == [label]


@pytest.mark.parametrize("label, prop, scale_key, value", [
    ('PLZ shading: citizens', 'einwohner', 'citizens_scale_max', 12500),
    ('PLZ shading: customers', 'customer_count', 'customers_scale_max', 20),
])
def test_each_shading_colors_by_its_own_value_and_scale(label, prop, scale_key, value):
    real_map = folium.Map(tiles=None)
    _choropleth(pd.DataFrame({'plz5': ['10115'], 'customer_count': [5]}), real_map)
    style = _topo_layer(_shading_groups(real_map)[label]).style_function

    feature = {'properties': {prop: value}}
    colormap = visualizer._shading_colormap(prop)

    assert colormap.vmin == 0 and colormap.vmax == config.MAP[scale_key]
    assert style(feature)['fillColor'] == colormap(value)
    assert style({'properties': {}})['fillColor'] == colormap(0)


def test_values_above_the_scale_get_the_top_color():
    colormap = visualizer._shading_colormap('einwohner')
    assert colormap(10 * config.MAP['citizens_scale_max']) == colormap(config.MAP['citizens_scale_max'])


def test_each_shading_has_its_own_legend_tied_to_its_layer():
    real_map = folium.Map(tiles=None)
    _choropleth(pd.DataFrame({'plz5': ['10115'], 'customer_count': [5]}), real_map)
    html = real_map.get_root().render()
    groups = _shading_groups(real_map)

    for label, caption, top in [('PLZ shading: citizens', 'Citizens per PLZ', '25,000+'),
                                ('PLZ shading: customers', 'Customers per PLZ', '50+')]:
        layer = groups[label].get_name()
        assert caption in html and top in html
        assert f"{layer}.on('add'" in html and f"{layer}.on('remove'" in html
    assert 'd3.select(".legend.leaflet-control")' not in html   # branca's legend clashes when there are two


@pytest.fixture
def solved_map(tmp_outputs, sample_cities_df, sample_customers_df, constraint_set, make_vars):
    """Map for a solution that opens Berlin, Munich, Hamburg and Cologne."""
    sample_cities_df.loc[0, 'city_name'] = 'Berlin <script>alert(1)</script>'
    is_opened = make_vars({0: 1.0, 1: 1.0, 2: 1.0, 3: 1.0, 4: 0.0})
    stats = {i: {'customers_total': t, 'customers_weighted': t}
             for i, t in zip(sample_cities_df.index, [500, 400, 300, 250, 0])}
    visualizer.create_comprehensive_map(
        sample_cities_df, sample_customers_df, is_opened, stats, constraint_set)
    return (tmp_outputs / 'optimization_map_Test.html').read_text(encoding='utf-8')


def test_map_is_saved_with_one_marker_per_opened_location(solved_map):
    assert solved_map.count('L.marker(') == 4
    assert solved_map.count('L.circle(') == 4


def test_map_legend_matches_the_location_totals(solved_map):
    covered = re.search(r'Covered Customers: <b>([\d,]+)</b>', solved_map).group(1)
    level = re.search(r'Actual Service Level: <b>([\d.]+)%</b>', solved_map).group(1)
    assert covered == '1,450'           # 500 + 400 + 300 + 250
    assert level == '90.6'              # 1,450 / 1,600


def test_map_escapes_city_names(solved_map):
    assert '<script>alert(1)</script>' not in solved_map
    assert 'Berlin &lt;script&gt;' in solved_map


def test_map_uses_configured_tiles(solved_map):
    assert 'cartocdn' not in solved_map
    assert 'tile.openstreetmap.org' in solved_map


def test_map_shading_switch_and_base_map(solved_map):
    # The base map is always on and not one of the radio buttons
    base_layers = re.search(r'base_layers : \{(.*?)\}', solved_map, re.S).group(1)
    assert [label in base_layers for label in SHADING_LABELS] == [True, True, True]
    assert 'openstreetmap' not in base_layers.lower()
