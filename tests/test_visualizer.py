"""Tests for modules/visualizer.py: choropleth data, markers, legends, saved HTML."""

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
        {"type": "Polygon", "arcs": [[0]], "properties": {"plz": "60311"}},
        {"type": "Polygon", "arcs": [[0]], "properties": {"plz": "20095"}},
        {"type": "Polygon", "arcs": [[0]], "properties": {"plz": "10115"}},
        {"type": "Polygon", "arcs": [[0]], "properties": {}},
    ]}},
}


def _choropleth(df_customers, map_obj=None):
    with patch('builtins.open', MagicMock()), \
         patch('json.load', MagicMock(return_value=MOCK_TOPO)):
        return visualizer._add_postal_code_choropleth_layer(
            map_obj or folium.Map(tiles=None), df_customers)


def test_choropleth_injects_customer_counts_into_topojson():
    df = pd.DataFrame({'plz5': ['60311', '60313', '20095'], 'customer_count': [100, 150, 200]})

    customer_map, topo, min_val, max_val = _choropleth(df)

    assert customer_map == {'60311': 100, '60313': 150, '20095': 200}
    counts = [g['properties']['customer_count'] for g in topo['objects']['data']['geometries']]
    assert counts == [100, 200, 0, 0]
    assert (min_val, max_val) == (100, 200)


def test_choropleth_layer_has_tooltip_and_style():
    real_map = folium.Map(tiles=None)
    df = pd.DataFrame({'plz5': ['10115'], 'customer_count': [5]})

    _choropleth(df, real_map)

    group = next(c for c in real_map._children.values()
                 if isinstance(c, folium.FeatureGroup) and c.layer_name == "Customer Distribution (PLZ)")
    topo = next(c for c in group._children.values() if isinstance(c, folium.TopoJson))
    tooltip = next(c for c in topo._children.values() if isinstance(c, folium.GeoJsonTooltip))
    assert tooltip.fields == ['plz', 'customer_count']
    assert topo.style_function is not None


def test_fill_color_and_legend_use_the_same_scale():
    """The color legend used to start at the smallest value while fills started at 0."""
    colormap = visualizer._customer_colormap()
    assert colormap.vmin == 0
    assert colormap.vmax == config.MAP['color_scale_max']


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
