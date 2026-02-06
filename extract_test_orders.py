import json
import random
from datetime import datetime

# Input and output file paths
input_file = 'data/50k_orders.json'
output_file = 'data/test_orderset.json'

# Load the orders
print(f"Loading orders from {input_file}...")
with open(input_file, 'r') as f:
    orders = json.load(f)

print(f"Loaded {len(orders)} orders")

# Filter orders between 6pm and 9pm
filtered_orders = []
for order in orders:
    # Check if the order has a timestamp field
    if 'timestamp' in order:
        try:
            # Parse the timestamp (format: "2025-04-02 15:42:08")
            placed_at = datetime.strptime(order['timestamp'], '%Y-%m-%d %H:%M:%S')
            
            # Check if the order is between 6pm and 9pm
            if 18 <= placed_at.hour < 21:
                filtered_orders.append(order)
        except (ValueError, TypeError):
            # Skip orders with invalid timestamps
            continue

print(f"Found {len(filtered_orders)} orders between 6pm and 9pm")

# If we have more than 500 orders, sample 500 while preserving distribution
if len(filtered_orders) > 500:
    # Sample 500 orders
    sampled_orders = random.sample(filtered_orders, 500)
else:
    sampled_orders = filtered_orders

print(f"Selected {len(sampled_orders)} orders for the test set")

# Save the orders to the output file
with open(output_file, 'w') as f:
    json.dump(sampled_orders, f, indent=2)

print(f"Test orders saved to {output_file}") 