"""
VISUALIZER MODULE
-----------------
Generates interactive, multi-layered geospatial visualizations of optimization results.

Key Capabilities:
* Interactive Mapping: Renders candidate locations, catchment zones, and state borders.
* PLZ Shading: Radio buttons switch the PLZ colors between off, citizens and customers.
* Integrated Dashboarding: Overlays floating KPI legends and constraint parameters.
* Integrity Auditing: Validates visual data consistency against source demand data.

Produces a standalone HTML map output used for strategic evaluation and reporting.
"""

import html
import logging
import json
import folium
import numpy as np
import pandas as pd
import branca.colormap as cm
from branca.element import MacroElement
from folium.template import Template
import config
from modules import validator
from modules.data_loader import normalize_plz
from modules.optimizer import opened_location_ids

# This modules logging messages will use the modules name
# 2026-01-17 10:00:00 - modules.visualizer - INFO - Creating base map...
# 2026-01-17 10:00:01 - modules.optimizer - INFO - Calculating coverage...
logger = logging.getLogger(__name__)

# PLZ shading options: (config value, radio button label, TopoJSON property, legend caption)
SHADINGS = [
    ('off', 'PLZ shading: off', None, None),
    ('citizens', 'PLZ shading: citizens', 'einwohner', 'Citizens per PLZ'),
    ('customers', 'PLZ shading: customers', 'customer_count', 'Customers per PLZ'),
]
SCALE_MAX_KEYS = {'einwohner': 'citizens_scale_max', 'customer_count': 'customers_scale_max'}


def create_comprehensive_map(df_candidates: pd.DataFrame, df_demand: pd.DataFrame,
                             is_opened: dict, location_stats: dict,
                             constraint_set: dict) -> folium.Map:
    """
    Create unified map with:
    - PLZ shading, switchable in the map: off, citizens or customers
    - Optimized location markers with catchment areas
    - State borders
    - Multiple legends
    
    Args:
        df_candidates: Candidate locations
        df_demand: Customer demand data
        is_opened: Opened location decision variables
        location_stats: Statistics for each location (after resolve_customer_overlap)
        constraint_set: Constraint parameters used
        
    Returns:
        Folium Map object
    """
    logger.info("="*60)
    logger.info(f"CREATING COMPREHENSIVE MAP: {constraint_set['name']}")
    logger.info("="*60)
    
    # Initialize base map
    logger.info("Creating base map...")
    m = folium.Map(
        location=config.MAP['center'],
        zoom_start=config.MAP['zoom_start'],
        tiles=None,
        control_scale=True              # show scale bar on top
    )
    # Base map is always on; the radio buttons only switch the PLZ shading
    folium.TileLayer(config.MAP['tiles'], control=False).add_to(m)
    
    # Add layers in order (bottom to top)
    opened = opened_location_ids(is_opened)
    _add_state_borders_layer(m)
    _add_optimized_locations_layer(m, df_candidates, opened, location_stats, constraint_set)
    _, topojson_data, _, _ = _add_postal_code_choropleth_layer(m, df_demand)
    
    # Validate visualization integrity
    if topojson_data:
        validator.check_visualization_data_integrity(df_demand, topojson_data)
    
    # Add legends
    _add_constraint_legend(m, constraint_set)
    _add_performance_legend(m, df_demand, opened, location_stats)
    
    # Add layer control
    folium.LayerControl(collapsed=False, autoZIndex=True).add_to(m)
    
    # Save map as file to results 
    map_path = config.PATHS['map_output'].format(constraint_set['name'])
    m.save(map_path)
    logger.info(f"✓ Map saved to: {map_path}")
    
    return m


def _add_postal_code_choropleth_layer(map_obj: folium.Map, df_customers: pd.DataFrame) -> tuple:
    """
    Add the PLZ shading layers: off, citizens and customers.

    The three are radio buttons in the layer control. config.MAP['plz_shading']
    decides which one shows when the map opens. Each colored layer has its own
    color legend, visible only while that layer is on.
    
    Returns:
        A tuple containing:
        - customer_map (dict): Mapping of PLZ to customer count.
        - topojson_data (dict): The TopoJSON data with customer counts added to properties.
        - min_val (float): Minimum customer count displayed.
        - max_val (float): Maximum customer count displayed.
        Returns ({}, {}, 0, 0) on failure.
    """
    logger.info("Adding postal code shading layers...")
    
    try:
        # Load TopoJSON and check format
        with open(config.PATHS['plz_topojson'], 'r', encoding='utf-8') as f:
            topojson_data = json.load(f)
        
        if 'objects' not in topojson_data:
            logger.error("Invalid TopoJSON format")
            return {}, {}, 0, 0
        
        logger.info(f"  TopoJSON loaded: {list(topojson_data['objects'].keys())}")
        
        # Convert customer data to PLZ-to-customer_count mapping
        customer_map = {
            normalize_plz(plz): count
            for plz, count in zip(df_customers['plz5'], df_customers['customer_count'])
        }
        
        # Track which PLZs from the customer data are actually found in the map
        matched_plzs = set()
        
        # Add customer counts to TopoJSON geometries (citizens are already there as 'einwohner')
        if 'data' in topojson_data['objects']:
            geometries = topojson_data['objects']['data'].get('geometries', [])
            logger.info(f"  Processing {len(geometries)} PLZ geometries...")
            
            for geometry in geometries:
                if isinstance(geometry, dict) and 'properties' in geometry:
                    props = geometry['properties']
                    plz_val = props.get('plz') or props.get('postal_code') or props.get('plz5')
                    
                    if plz_val:
                        key = normalize_plz(plz_val)
                        count = customer_map.get(key, 0)
                        props['customer_count'] = count
                        
                        if count > 0:
                            matched_plzs.add(key)
                    else:
                        props['customer_count'] = 0
        
        # Analyze and log the mismatch
        all_customer_plzs = set(customer_map.keys())
        missing_plzs = all_customer_plzs - matched_plzs
        
        if missing_plzs:
            missing_customers = sum(customer_map[plz] for plz in missing_plzs)
            logger.warning(f"  ⚠ MAP MISMATCH: {len(missing_plzs)} PLZ codes from customer data not found in TopoJSON.")
            logger.warning(f"  ⚠ {missing_customers:,} customers are missing from the map visualization.")
            logger.debug(f"  Sample missing PLZs: {sorted(list(missing_plzs))[:10]}")
        
        # Range of the displayed values (the color scales themselves are fixed, see _shading_colormap)
        if matched_plzs:
            displayed_values = [customer_map[plz] for plz in matched_plzs]
            min_val = min(displayed_values)
            max_val = max(displayed_values)
        else:
            min_val = 0
            max_val = 1
        logger.info(f"  Customers per PLZ on the map: {min_val} to {max_val} "
                    f"(colors top out at {config.MAP['customers_scale_max']})")
        
        # One radio button per shading option; only the configured one shows on opening
        for mode, label, prop, caption in SHADINGS:
            group = folium.FeatureGroup(name=label, overlay=False,
                                        show=(mode == config.MAP['plz_shading']))
            if prop:
                _plz_topojson_layer(topojson_data, prop).add_to(group)
            group.add_to(map_obj)
            if prop:
                _ShadingLegend(group, _shading_colormap(prop), caption).add_to(map_obj)
        
        logger.info(f"  ✓ PLZ shading added (shown on opening: {config.MAP['plz_shading']})")
        return customer_map, topojson_data, min_val, max_val
        
    except FileNotFoundError:
        logger.error(f"TopoJSON file not found: {config.PATHS['plz_topojson']}")
        logger.warning("  ⚠ The map is saved WITHOUT the PLZ shading.")
        return {}, {}, 0, 0
    except Exception as e:
        logger.error(f"Error adding PLZ shading: {e}")
        logger.warning("  ⚠ The map is saved WITHOUT the PLZ shading.")
        return {}, {}, 0, 0


def _shading_colormap(prop: str) -> cm.LinearColormap:
    """
    Viridis scale from 0 to the configured maximum for one TopoJSON property.
    Fills and legend both use it. Values above the maximum get the top color.
    """
    return cm.linear.viridis.scale(0, config.MAP[SCALE_MAX_KEYS[prop]])


def _plz_topojson_layer(topojson_data: dict, prop: str) -> folium.TopoJson:
    """PLZ polygons colored by one property, with a tooltip showing citizens and customers."""
    colormap = _shading_colormap(prop)
    
    def style(feature):
        value = (feature or {}).get('properties', {}).get(prop) or 0
        return {
            'fillColor': colormap(value),
            'color': '#999999',
            'weight': 0.5,
            'opacity': 0.3,
            'fillOpacity': 0.55,
        }
    
    topo = folium.TopoJson(topojson_data, 'objects.data', style_function=style)
    folium.GeoJsonTooltip(
        fields=['plz', 'einwohner', 'customer_count'],
        aliases=['PLZ:', 'Citizens:', 'Customers:'],
        localize=True,
        style=("background-color: white; color: #333; font-family: sans-serif; "
               "font-size: 12px; padding: 10px;")
    ).add_to(topo)
    return topo


class _ShadingLegend(MacroElement):
    """Color legend of one shading layer. It shows only while that layer is on the map."""
    
    _template = Template("""
        {% macro script(this, kwargs) %}
        var {{ this.get_name() }} = L.control({position: 'bottomleft'});
        {{ this.get_name() }}.onAdd = function () {
            var div = L.DomUtil.create('div', 'plz-shading-legend');
            div.innerHTML = {{ this.html|tojson }};
            return div;
        };
        {{ this.layer.get_name() }}.on('add', function () {
            {{ this.get_name() }}.addTo({{ this._parent.get_name() }});
        });
        {{ this.layer.get_name() }}.on('remove', function () {
            {{ this.get_name() }}.remove();
        });
        if ({{ this._parent.get_name() }}.hasLayer({{ this.layer.get_name() }})) {
            {{ this.get_name() }}.addTo({{ this._parent.get_name() }});
        }
        {% endmacro %}
    """)
    
    def __init__(self, layer: folium.FeatureGroup, colormap: cm.LinearColormap, caption: str):
        super().__init__()
        self._name = 'ShadingLegend'
        self.layer = layer
        stops = ', '.join(colormap.rgb_hex_str(v) for v in np.linspace(colormap.vmin, colormap.vmax, 9))
        top = colormap.vmax
        self.html = f"""
        <div style="background-color: white; border: 2px solid grey; border-radius: 10px;
                    padding: 8px 12px; box-shadow: 2px 2px 5px rgba(0,0,0,0.3);
                    font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; font-size: 12px; color: #333;">
            <b style="font-size: 13px;">{html.escape(caption)}</b>
            <div style="width: 220px; height: 12px; margin: 6px 0 3px; border-radius: 2px;
                        background: linear-gradient(to right, {stops});"></div>
            <div style="display: flex; justify-content: space-between; width: 220px;">
                <span>0</span><span>{top / 2:,.0f}</span><span>{top:,.0f}+</span>
            </div>
        </div>
        """


def _add_state_borders_layer(map_obj: folium.Map) -> None:
    """
    Add German federal state borders.
    """
    logger.info("Adding state borders...")
    
    try:
        with open(config.PATHS['states_geojson'], 'r', encoding='utf-8') as f:
            geojson_data = json.load(f)
        
        fg_states = folium.FeatureGroup(name="Federal State Borders", show=True)
        
        folium.GeoJson(
            geojson_data,
            style_function=lambda feature: {
                'fillColor': 'transparent',
                'color': '#555555',
                'weight': 0.6,
                'opacity': 0.6,
                'dashArray': '5, 5'
            }
        ).add_to(fg_states)
        
        fg_states.add_to(map_obj)
        logger.info("  ✓ State borders added")
        
    except FileNotFoundError:
        logger.warning(f"State borders file not found: {config.PATHS['states_geojson']}")
    except Exception as e:
        logger.error(f"Error adding state borders: {e}")


def _add_optimized_locations_layer(map_obj: folium.Map, df_candidates: pd.DataFrame,
                                   opened_indices: list, location_stats: dict,
                                   constraint_set: dict) -> None:
    """
    Add optimized location markers with catchment areas.
    """
    logger.info("Adding optimized locations and catchment areas...")
    
    fg_locations = folium.FeatureGroup(name="Optimized Locations", show=True)
    
    for idx in opened_indices:
        row = df_candidates.loc[idx]
        city_name = html.escape(str(row['city_name']))
        
        # Create detailed popup
        popup_html = f"""
        <div style="font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; padding: 10px;">
            <strong style="color: #2c3e50; font-size: 14px;">{city_name}</strong><br>
            <span style="color: #7f8c8d; font-size: 11px;">PLZ: {html.escape(str(row['plz']))}</span>
            <hr style="border: 0; border-top: 1px solid #eee; margin: 8px 0;">
            <table style="width: 100%; font-size: 12px;">
                <tr><td><strong>Status:</strong></td><td style="text-align: right;">Opened</td></tr>
                <tr><td><strong>City Type:</strong></td><td style="text-align: right;">{'Top 200' if row['is_top_200'] else 'Standard'}</td></tr>
                <tr><td><strong>Customers (Total):</strong></td><td style="text-align: right;">{location_stats[idx]['customers_total']:.0f}</td></tr>
                <tr><td><strong>Customers (Weighted):</strong></td><td style="text-align: right;">{location_stats[idx]['customers_weighted']:.1f}</td></tr>
            </table>
        </div>
        """
        
        # Add marker
        folium.Marker(
            location=[row['lat'], row['lon']],
            popup=folium.Popup(popup_html, max_width=250),
            tooltip=f"Location: {city_name}",
            icon=folium.Icon(color='blue', icon='map-marker', prefix='fa')
        ).add_to(fg_locations)
        
        # Add catchment radius circle
        folium.Circle(
            location=[row['lat'], row['lon']],
            radius=constraint_set['max_distance_km'] * 1000,  # Convert to meters
            color='blue',
            fill=True,
            fill_opacity=0.1,
            weight=1
        ).add_to(fg_locations)
    
    fg_locations.add_to(map_obj)
    logger.info(f"  ✓ Added {len(opened_indices)} optimized locations")


def _add_constraint_legend(map_obj: folium.Map, constraint_set: dict) -> None:
    """
    Add legend showing constraint parameters used.
    """
    name = html.escape(str(constraint_set['name']))
    constraints_html = f'''
    <div style="
        position: fixed; 
        bottom: 250px; right: 50px; width: 300px; height: 160px; 
        background-color: white; border:2px solid grey; z-index:9999; font-size:14px;
        padding: 15px; border-radius: 10px; box-shadow: 2px 2px 5px rgba(0,0,0,0.3);
        font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
        ">
        <b style="font-size: 16px;">Constraint Set</b><br>
        <b style="font-size: 13px; color: #0066cc;">{name}</b><br>
        <hr style="margin: 8px 0;">
        <i class="fa fa-road" style="color:#d9534f"></i> Max Distance: <b>{constraint_set['max_distance_km']}km</b><br>
        <i class="fa fa-line-chart" style="color:#5cb85c"></i> Decay Start: <b>{constraint_set['decay_start_km']}km</b><br>
        <i class="fa fa-money" style="color:#f0ad4e"></i> Top City Cost: <b>{constraint_set['cost_top_city']}</b><br>
        <i class="fa fa-money" style="color:#f0ad4e"></i> Standard Cost: <b>{constraint_set['cost_standard']}</b>
    </div>
    '''
    map_obj.get_root().html.add_child(folium.Element(constraints_html))


def _add_performance_legend(map_obj: folium.Map, df_demand: pd.DataFrame,
                            opened_indices: list, location_stats: dict) -> None:
    """
    Add legend showing optimization results and KPIs.
    Covered customers is the sum of the location totals, so legend, popups and CSV agree.
    """
    total_customers = df_demand['customer_count'].sum()
    num_opened = len(opened_indices)
    covered_customers = sum(location_stats[idx]['customers_total'] for idx in opened_indices)
    
    legend_html = f'''
    <div style="
        position: fixed; 
        bottom: 50px; right: 50px; width: 300px; height: 160px; 
        background-color: white; border:2px solid grey; z-index:9999; font-size:14px;
        padding: 15px; border-radius: 10px; box-shadow: 2px 2px 5px rgba(0,0,0,0.3);
        font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
        ">
        <b style="font-size: 16px;">Results & Performance</b><br>
        <hr style="margin: 8px 0;">
        <i class="fa fa-users" style="color:navy"></i> Total Customers: <b>{int(total_customers):,}</b><br>
        <i class="fa fa-map-marker" style="color:blue"></i> Opened Locations: <b>{num_opened}</b><br>
        <i class="fa fa-check-circle" style="color:green"></i> Covered Customers: <b>{int(covered_customers):,}</b><br>
        <i class="fa fa-pie-chart" style="color:orange"></i> Actual Service Level: <b>{(covered_customers/total_customers)*100:.1f}%</b>
    </div>
    '''
    map_obj.get_root().html.add_child(folium.Element(legend_html))
