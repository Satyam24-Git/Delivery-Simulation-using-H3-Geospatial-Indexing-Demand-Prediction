# Backend Configuration Parameters

## Simulation Parameters

### Time and Speed
- `PICKUP_TIME`: 60 seconds - Time taken for order pickup
- `DROPOFF_TIME`: Time taken for order dropoff
- `BASE_SPEED`: Base speed for rider movement
- `RIDER_SPEED_VARIATION`: Variation in rider speed
- `RIDER_SPEED_UPDATE_INTERVAL`: Interval for updating rider speed
- `OSRM_SPEED_CORRECTION`: Speed correction factor for OSRM routing

### Darkstore Parameters
- `MAX_QUEUE_LENGTH`: Maximum length of rider queue at darkstores
- Initial queue length is dynamically calculated based on:
  - Peak hourly demand
  - Conservative calculation: 120% of peak demand
  - Minimum: 2 riders
  - Maximum: 10 riders

### Hotspot Parameters
- `MAX_HOTSPOT_DISTANCE`: Maximum distance for hotspot consideration

### Distance Thresholds
- Darkstore proximity threshold: 0.1 km (100m) for rider-darkstore association
- Hotspot proximity threshold: Defined by `MAX_HOTSPOT_DISTANCE`

## Predefined Darkstores

### Zepto Darkstores
1. Koregaon Park (18.5329568, 73.8846082)
2. Vimannagar (18.5667556, 73.9048356)
3. Keshavnagar (18.5339122, 73.9424575)
4. Dhanori (18.5890741, 73.8880417)
5. Lohgaon (18.6003751, 73.9093084)
6. Wagholi (18.5839312, 73.9994580)
7. Wagholi Gagan Adira (18.550436, 73.9171615)

### Blinkit Darkstores
8. Bundgarden (18.5322809, 73.8759195)
9. Vimannagar (18.5653894, 73.9139111)
10. Kharadi (18.5623787, 73.9492079)
11. Dhanori (18.589032, 73.8880427)
12. Wagholi (18.5839312, 73.9994580)
13. Vadgaon Sheri (18.5512070, 73.9309760)
14. Wagholi Gagan Adira (18.5504360, 73.9171615)
15. Phursungi IT Park (18.4876490, 73.9526750)

### Instamart Darkstores
16. Kharadi (18.5623787, 73.9492079)
17. Good Will Lohgaon (18.5960357, 73.9078585)
18. Manjari (18.5258372, 73.9585905)
19. Amanora (18.520752, 73.935806)
20. Vadgaon Sheri (18.551207, 73.930976)
21. Airport Road (18.5756584, 73.9129368)
22. Kalyaninagar (18.5507651, 73.9045824)
23. Wagholi (18.583931, 73.999458)
24. Alfa Homes (18.5845591, 73.9700024)

## Simulation Modes
- `fleet`: Platform-specific rider assignments
- `network`: Platform-agnostic rider assignments

## Rider Parameters
- H3 Resolution: 8 (for hex grid-based location tracking)
- Initial rider stats:
  - trips: 0
  - total_distance: 0.0
  - total_time: 0.0
  - first_mile_total: 0.0
  - last_mile_total: 0.0
  - empty_mile_total: 0.0
  - avg_speed: 0.0
  - orders_completed: 0

## Earnings Configuration
- Base rate: 15 units per kilometer of total distance

## Geographic Constraints
- Latitude range: -90 to 90
- Longitude range: -180 to 180

## Metrics and Statistics
- Queue statistics tracked per darkstore:
  - queue_length
  - max_queue_length
  - utilization
  - current_demand

## Distance Types Tracked
- First mile distance (pickup)
- Last mile distance (dropoff)
- Empty mile distance (repositioning)
- Total distance

Note: All distances are tracked in kilometers and times in seconds unless otherwise specified. 