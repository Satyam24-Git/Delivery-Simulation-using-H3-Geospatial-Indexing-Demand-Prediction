#!/usr/bin/env python3
import json
import os
import random
from collections import defaultdict
import pandas as pd
import numpy as np
from datetime import datetime, timedelta

def load_orders(file_path):
    """Load orders from a JSON file."""
    with open(file_path, 'r') as f:
        return json.load(f)

def save_orders(orders, file_path):
    """Save orders to a JSON file."""
    with open(file_path, 'w') as f:
        json.dump(orders, f, indent=4)

def filter_orders_by_time_window(orders, start_hour=6, duration_hours=24):
    """
    Filter orders to only include those within a time window starting at
    the specified hour and lasting for the specified duration.
    
    Args:
        orders: List of order dictionaries
        start_hour: Hour to start the window (0-23)
        duration_hours: Duration of the window in hours
        
    Returns:
        List of filtered orders
    """
    df = pd.DataFrame(orders)
    df['datetime'] = pd.to_datetime(df['timestamp'])
    
    # Get the earliest and latest dates in the dataset
    min_date = df['datetime'].min().date()
    max_date = df['datetime'].max().date()
    
    # Create a list to store filtered orders
    filtered_orders = []
    
    # Process each day in the dataset
    current_date = min_date
    while current_date <= max_date:
        # Define the time window for this day (6am to 6am next day)
        window_start = datetime.combine(current_date, datetime.min.time()) + timedelta(hours=start_hour)
        window_end = window_start + timedelta(hours=duration_hours)
        
        # Filter orders within this window
        day_orders = df[(df['datetime'] >= window_start) & (df['datetime'] < window_end)]
        
        # If we have orders in this window, add them to our result
        if not day_orders.empty:
            filtered_orders.extend(day_orders.to_dict('records'))
        
        # Move to the next day
        current_date += timedelta(days=1)
    
    return filtered_orders

def sample_dataset_preserving_distributions(orders, sample_percentage):
    """
    Sample the dataset while preserving time and platform distributions.
    
    Args:
        orders: List of order dictionaries
        sample_percentage: Percentage of orders to keep (0-100)
        
    Returns:
        List of sampled orders
    """
    # Convert to pandas DataFrame for easier manipulation
    df = pd.DataFrame(orders)
    
    # Extract time features
    df['datetime'] = pd.to_datetime(df['timestamp'])
    df['hour'] = df['datetime'].dt.hour
    df['day_of_week'] = df['datetime'].dt.dayofweek
    
    # Create stratification groups based on hour, day_of_week and platform
    df['strata'] = df['hour'].astype(str) + '_' + df['day_of_week'].astype(str) + '_' + df['platform']
    
    # Calculate number of samples to select
    n_samples = int(len(df) * sample_percentage / 100)
    
    # Group by strata
    groups = df.groupby('strata')
    
    # Sample from each group, preserving the relative proportions
    sampled_indices = []
    
    for group_name, group_indices in groups.indices.items():
        # Calculate how many samples to take from this group
        group_size = len(group_indices)
        group_proportion = group_size / len(df)
        group_samples = int(n_samples * group_proportion)
        
        # Ensure we take at least one sample if the group is not empty
        # and we haven't yet reached our total sample size
        if group_size > 0 and group_samples == 0 and len(sampled_indices) < n_samples:
            group_samples = 1
            
        # Randomly sample from this group
        if group_samples > 0:
            sampled_from_group = random.sample(list(group_indices), min(group_samples, group_size))
            sampled_indices.extend(sampled_from_group)
    
    # Adjust sample size if we're slightly off due to rounding
    if len(sampled_indices) > n_samples:
        sampled_indices = random.sample(sampled_indices, n_samples)
    elif len(sampled_indices) < n_samples and len(sampled_indices) < len(df):
        # Add more samples if we're under
        remaining_indices = list(set(range(len(df))) - set(sampled_indices))
        additional_indices = random.sample(remaining_indices, min(n_samples - len(sampled_indices), len(remaining_indices)))
        sampled_indices.extend(additional_indices)
    
    # Get the sampled orders
    sampled_df = df.iloc[sampled_indices].drop(['datetime', 'hour', 'day_of_week', 'strata'], axis=1)
    return sampled_df.to_dict('records')

def analyze_distribution(orders, title):
    """Print distribution statistics for a set of orders."""
    df = pd.DataFrame(orders)
    df['datetime'] = pd.to_datetime(df['timestamp'])
    df['hour'] = df['datetime'].dt.hour
    df['day_of_week'] = df['datetime'].dt.dayofweek
    
    print(f"\n{title} (Total: {len(orders)} orders)")
    print("Platform distribution:")
    platform_dist = df['platform'].value_counts(normalize=True) * 100
    for platform, percentage in platform_dist.items():
        print(f"  {platform}: {percentage:.2f}%")
    
    print("\nHourly distribution:")
    hour_dist = df['hour'].value_counts(normalize=True) * 100
    for hour in sorted(hour_dist.index):
        print(f"  Hour {hour}: {hour_dist[hour]:.2f}%")
    
    print("\nDay of week distribution:")
    dow_dist = df['day_of_week'].value_counts(normalize=True) * 100
    dow_names = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
    for dow in sorted(dow_dist.index):
        print(f"  {dow_names[dow]}: {dow_dist[dow]:.2f}%")

def main():
    # Get list of JSON files in the data directory
    data_dir = os.path.dirname(os.path.abspath(__file__))
    json_files = [f for f in os.listdir(data_dir) if f.endswith('.json')]
    
    # Filter to only include order files
    order_files = [f for f in json_files if f.startswith('orders')]
    
    print("Available order files:")
    for i, file_name in enumerate(order_files, 1):
        print(f"{i}. {file_name}")
    
    # Get file selection from user
    file_index = int(input("\nSelect file number to sample from: ")) - 1
    file_path = os.path.join(data_dir, order_files[file_index])
    
    # Load the orders
    print(f"\nLoading orders from {order_files[file_index]}...")
    orders = load_orders(file_path)
    print(f"Loaded {len(orders)} orders.")
    
    # Filter orders to 6am-6am time window
    print("\nFiltering orders to 6am-6am time window...")
    filtered_orders = filter_orders_by_time_window(orders, start_hour=6, duration_hours=24)
    print(f"Filtered to {len(filtered_orders)} orders within the time window.")
    
    # Get sampling percentage from user
    percentage = float(input("\nEnter percentage of orders to keep (0-100): "))
    if percentage <= 0 or percentage >= 100:
        print("Percentage must be between 0 and 100.")
        return
    
    # Sample the dataset
    print(f"\nSampling {percentage}% of orders while preserving distributions...")
    sampled_orders = sample_dataset_preserving_distributions(filtered_orders, percentage)
    
    # Sort the sampled orders by timestamp
    print("Sorting orders by timestamp...")
    sampled_orders = sorted(sampled_orders, key=lambda x: x['timestamp'])
    
    # Generate output filename
    base_name = os.path.splitext(order_files[file_index])[0]
    output_file = f"{base_name}_6to6_{int(percentage)}percent.json"
    output_path = os.path.join(data_dir, output_file)
    
    # Save the sampled orders
    save_orders(sampled_orders, output_path)
    print(f"\nSaved {len(sampled_orders)} orders to {output_file}.")
    
    # Analyze the original, filtered, and sampled distributions
    analyze_distribution(orders, "Original Distribution")
    analyze_distribution(filtered_orders, "Filtered Distribution (6am-6am)")
    analyze_distribution(sampled_orders, "Sampled Distribution")

if __name__ == "__main__":
    main() 