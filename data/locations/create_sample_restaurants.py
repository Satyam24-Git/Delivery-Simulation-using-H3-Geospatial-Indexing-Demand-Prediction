#!/usr/bin/env python3
"""
Create Sample Restaurant Dataset

This script creates a sample restaurant dataset in CSV format for use in the
simulation. The dataset will be saved to data/locations/locationdataset.csv.
"""

import csv
import os
import random
from pathlib import Path

# Ensure the locations directory exists
LOCATIONS_DIR = Path(__file__).parent
LOCATIONS_DIR.mkdir(exist_ok=True)

# Define the output file path
OUTPUT_FILE = LOCATIONS_DIR / "locationdataset.csv"

# Base coordinates for Pune, India (can be adjusted)
BASE_LAT = 18.5204
BASE_LNG = 73.8567

# Restaurant data
RESTAURANT_NAMES = [
    "Spice Garden", "Curry House", "Tandoor Express", "Biryani Palace", "Royal Kitchen",
    "Maharaja Dining", "Street Food Junction", "Veggie Delight", "Seafood Paradise", "BBQ Nation",
    "Noodle Bar", "Pizza Plaza", "Burger Joint", "Sweet Tooth", "Coffee Corner",
    "Tea House", "Juice Bar", "Ice Cream Parlor", "Bakery Delights", "Cake Shop",
    "Chocolate Factory", "Dessert Station", "Snack Corner", "Fast Food Express", "Healthy Bites",
    "Salad Bar", "Wrap House", "Sandwich Studio", "Pasta Place", "Sushi Corner",
    "Oriental Express", "Continental Kitchen", "Italian Villa", "French Bistro", "Mexican Grill",
    "American Diner", "Greek Taverna", "Mediterranean Cuisine", "Spanish Tapas", "Lebanese Delights",
    "Persian Palace", "Thai Spice", "Vietnamese Kitchen", "Korean BBQ", "Japanese Ramen",
    "Chinese Wok", "Fusion Kitchen", "World Cuisine", "Authentic Flavors", "Local Tastes"
]

# Restaurant types
RESTAURANT_TYPES = [
    "restaurant,food,point_of_interest,establishment",
    "restaurant,food,point_of_interest,establishment",
    "meal_takeaway,restaurant,food,point_of_interest,establishment",
    "restaurant,food,point_of_interest,establishment",
    "cafe,restaurant,food,point_of_interest,establishment"
]

def create_random_restaurant():
    """Create a random restaurant record."""
    # Generate a random location near the base coordinates
    lat = BASE_LAT + (random.random() - 0.5) * 0.1
    lng = BASE_LNG + (random.random() - 0.5) * 0.1
    
    # Random place_id (simulate Google Maps place_id)
    place_id = f"ChIJ{''.join(random.choices('abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789', k=16))}"
    
    # Random name
    name = random.choice(RESTAURANT_NAMES) + " " + random.choice(["Restaurant", "Eatery", "Dining", "Food Court", "Cafe"])
    
    # Random rating
    rating = round(3.0 + random.random() * 2.0, 1)  # Between 3.0 and 5.0
    
    # Random user_ratings_total
    user_ratings_total = random.randint(50, 5000)
    
    # Is pickup (always True for restaurants)
    is_pickup = "True"
    
    # Random address
    address_parts = [
        f"{random.randint(1, 999)}", 
        random.choice(["Main Road", "Avenue", "Street", "Lane", "Boulevard", "Highway", "Plaza"]),
        random.choice(["Koregaon Park", "Camp", "Baner", "Viman Nagar", "Aundh", "Kothrud", "Hadapsar", "Shivaji Nagar", "Swargate", "Kharadi"])
    ]
    address = ", ".join(address_parts) + f", Pune {random.randint(411001, 411099)}"
    
    # Types
    types = random.choice(RESTAURANT_TYPES)
    
    return {
        "place_id": place_id,
        "name": name,
        "lat": lat,
        "lng": lng,
        "type": "restaurant",
        "rating": rating,
        "user_ratings_total": user_ratings_total,
        "is_pickup": is_pickup,
        "address": address,
        "types": types
    }

def create_restaurant_clusters(num_clusters=10, restaurants_per_cluster=5):
    """Create clusters of restaurants."""
    restaurants = []
    
    for _ in range(num_clusters):
        # Create a cluster center
        cluster_lat = BASE_LAT + (random.random() - 0.5) * 0.1
        cluster_lng = BASE_LNG + (random.random() - 0.5) * 0.1
        
        # Create restaurants around this cluster
        for _ in range(restaurants_per_cluster):
            # Smaller variance for restaurants in a cluster
            lat = cluster_lat + (random.random() - 0.5) * 0.01
            lng = cluster_lng + (random.random() - 0.5) * 0.01
            
            restaurant = create_random_restaurant()
            restaurant["lat"] = lat
            restaurant["lng"] = lng
            restaurants.append(restaurant)
    
    return restaurants

def create_dataset(num_restaurants=200):
    """Create a dataset of restaurants."""
    restaurants = []
    
    # Create 75% of restaurants in clusters for more realistic distribution
    clustered_count = int(num_restaurants * 0.75)
    cluster_size = 5
    num_clusters = clustered_count // cluster_size
    
    # Create clustered restaurants
    restaurants.extend(create_restaurant_clusters(num_clusters, cluster_size))
    
    # Create remaining random restaurants
    remaining = num_restaurants - len(restaurants)
    for _ in range(remaining):
        restaurants.append(create_random_restaurant())
    
    return restaurants

def save_dataset(restaurants, output_file):
    """Save the dataset to a CSV file."""
    fieldnames = ["place_id", "name", "lat", "lng", "type", "rating", "user_ratings_total", "is_pickup", "address", "types"]
    
    with open(output_file, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(restaurants)

def main():
    """Main function to create the dataset."""
    print(f"Creating sample restaurant dataset at {OUTPUT_FILE}")
    restaurants = create_dataset(300)  # Create 300 restaurants
    save_dataset(restaurants, OUTPUT_FILE)
    print(f"Created {len(restaurants)} sample restaurants")

if __name__ == "__main__":
    main() 