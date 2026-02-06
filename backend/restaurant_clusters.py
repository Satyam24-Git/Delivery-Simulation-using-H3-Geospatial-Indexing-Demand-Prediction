"""
Restaurant Clustering Module

This module handles restaurant data loading and clustering using H3 indexes
to identify areas with high restaurant density for rider repositioning.
"""

import logging
import csv
import h3
import os
from collections import defaultdict, Counter
from typing import Dict, List, Tuple

logger = logging.getLogger(__name__)

# Constants
H3_RESOLUTION = 8  # H3 resolution for restaurant clustering

class RestaurantClusterManager:
    def __init__(self):
        self.restaurants = []  # List of restaurant data
        self.restaurant_clusters = defaultdict(int)  # hex -> restaurant count
        self.loaded = False

    def load_restaurant_data(self, file_path: str = "data/locations/locationdataset.csv"):
        """Load restaurant data from CSV file."""
        try:
            if not os.path.exists(file_path):
                logger.error(f"Restaurant data file not found: {file_path}")
                return False

            self.restaurants = []
            with open(file_path, 'r', encoding='utf-8') as f:
                reader = csv.DictReader(f)
                for row in reader:
                    # Check if this is a restaurant
                    if 'restaurant' in row.get('types', '').lower() or row.get('type', '').lower() == 'restaurant':
                        try:
                            lat = float(row.get('lat', 0))
                            lng = float(row.get('lng', 0))
                            
                            if lat != 0 and lng != 0:
                                self.restaurants.append({
                                    'place_id': row.get('place_id', ''),
                                    'name': row.get('name', ''),
                                    'lat': lat,
                                    'lng': lng,
                                    'rating': row.get('rating', 0),
                                    'address': row.get('address', '')
                                })
                        except (ValueError, TypeError) as e:
                            logger.warning(f"Error parsing restaurant data: {e}, Row: {row}")
                            continue
            
            logger.info(f"Loaded {len(self.restaurants)} restaurants from {file_path}")
            self._build_restaurant_clusters()
            self.loaded = True
            return True
        except Exception as e:
            logger.error(f"Error loading restaurant data: {e}")
            return False

    def _build_restaurant_clusters(self):
        """Build H3 hex clusters of restaurants."""
        self.restaurant_clusters = defaultdict(int)
        
        for restaurant in self.restaurants:
            try:
                # Convert restaurant location to H3 hex
                hex_id = h3.latlng_to_cell(restaurant['lat'], restaurant['lng'], H3_RESOLUTION)
                self.restaurant_clusters[hex_id] += 1
            except Exception as e:
                logger.error(f"Error adding restaurant to cluster: {e}")
        
        logger.info(f"Built {len(self.restaurant_clusters)} restaurant clusters")

    def get_restaurant_hotspot(self, lat: float, lng: float, k_ring: int = 5) -> Tuple[float, float]:
        """
        Find the best restaurant hotspot near a location.
        
        Args:
            lat: Current latitude
            lng: Current longitude
            k_ring: Size of grid disk to search
            
        Returns:
            Tuple of (latitude, longitude) for best hotspot
        """
        if not self.loaded:
            success = self.load_restaurant_data()
            if not success:
                logger.error("Failed to load restaurant data")
                return lat, lng  # Return current location if data loading fails
                
        if not self.restaurant_clusters:
            logger.warning("No restaurant clusters available")
            return lat, lng  # Return current location if no clusters
        
        try:
            # Convert current location to H3 hex
            current_hex = h3.latlng_to_cell(lat, lng, H3_RESOLUTION)
            
            # Get neighboring hexes
            neighbor_hexes = h3.grid_disk(current_hex, k_ring)
            
            # Find hex with most restaurants
            best_hex = current_hex
            max_restaurants = self.restaurant_clusters.get(current_hex, 0)
            
            for hex_id in neighbor_hexes:
                restaurant_count = self.restaurant_clusters.get(hex_id, 0)
                if restaurant_count > max_restaurants:
                    max_restaurants = restaurant_count
                    best_hex = hex_id
            
            # If the best hex has restaurants, return its center coordinates
            if max_restaurants > 0:
                best_lat, best_lng = h3.cell_to_latlng(best_hex)
                logger.info(f"Found restaurant hotspot with {max_restaurants} restaurants at ({best_lat}, {best_lng})")
                return best_lat, best_lng
            
            return lat, lng  # Return current location if no restaurants found
            
        except Exception as e:
            logger.error(f"Error finding restaurant hotspot: {e}")
            return lat, lng  # Return current location on error

# Global instance
restaurant_cluster_manager = RestaurantClusterManager() 