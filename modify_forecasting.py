import re

def replace_forecast_station(content):
    # Pattern to find the function definition and capture until the next function definition or end of file.
    # We'll use a simple approach: splitlines and find the line with 'def forecast_station'
    lines = content.splitlines(keepends=True)
    start = None
    for i, line in enumerate(lines):
        if line.strip().startswith('def forecast_station(station: Station, departure: datetime, arrival_minutes: float) -> dict[str, Any]:'):
            start = i
            break
    if start is None:
        return content
    # Find end: next line that starts with 'def ' (after start) or end of file.
    end = None
    for i in range(start + 1, len(lines)):
        if lines[i].strip().startswith('def '):
            end = i
            break
    if end is None:
        end = len(lines)
    # Build new function lines
    new_func = [
        'def forecast_station(station: Station, departure: datetime, arrival_minutes: float) -> dict[str, Any]:\n',
        '    arrival = departure + timedelta(minutes=arrival_minutes)\n',
        '    hour = arrival.hour\n',
        '    weekday = arrival.weekday()\n',
        '    profile = DEMAND_PROFILES[station.demandProfile]\n',
        '    profile_demand = profile["hourlyDemand"][hour]\n',
        '    weekend_multiplier = profile["weekendDemand"] if weekday >= 5 else 1\n',
        '    traffic = traffic_multiplier(hour)\n',
        '    demand_index = clamp(profile_demand * weekend_multiplier * (0.86 + station.busyFactor * 0.42), 0.14, 1.35)\n',
        '    area_pressure = 0.06 if station.areaType == "urban" else 0.04 if station.areaType == "highway" else 0.02\n',
        '    reliability_bonus = (station.reliabilityScore - 0.75) * 0.22\n',
        '    amenity_pull = 0.04 if station.amenityScore > 0.84 else 0\n',
        '    availability_ratio = clamp(1 - demand_index * 0.72 - area_pressure + reliability_bonus - amenity_pull, 0.06, 0.97)\n',
        '    available_ports = int(clamp(round(station.totalPorts * availability_ratio), 0, station.totalPorts))\n',
        '    wait_minutes = round(\n',
        '        clamp(\n',
        '            (1 - availability_ratio) * 46\n',
        '            + demand_index * 18\n',
        '            + (traffic - 1) * 24\n',
        '            + (1 - station.reliabilityScore) * 14,\n',
        '            4,\n',
        '            70,\n',
        '        )\n',
        '    )\n',
        '    # Determine base price per kWh with priority: sourcePricePerKwh > basePricePerKwh > fallback 20.0\n',
        '    if station.sourcePricePerKwh is not None:\n',
        '        base_price = station.sourcePricePerKwh\n',
        '        price_source_used = \"source\"\n',
        '    elif station.basePricePerKwh is not None:\n',
        '        base_price = station.basePricePerKwh\n',
        '        price_source_used = station.priceSource  # will be \"source\" or \"estimated\"\n',
        '    else:\n',
        '        base_price = 20.0\n',
        '        price_source_used = \"fallback\"\n',
        '    surge_multiplier = 1 + max(0, traffic - 1) * 0.65 + (demand_index - 0.4) * 0.35 + (profile[\"priceElasticity\"] - 1)\n',
        '    predicted_price = round(base_price * station.priceSensitivity * surge_multiplier, 2)\n',
        '    confidence = clamp(0.58 + station.reliabilityScore * 0.28 + (station.totalPorts / 12) * 0.12, 0.55, 0.95)\n',
        '    # Normalize congestion index to [0,1] using training set min/max from metadata (if available)\n',
        '    # For simplicity, we will compute congestion index from traffic multiplier later? Actually we need to output congestion index? Not required.\n',
        '    # We will add metadata fields.\n',
        '    return {\n',
        '        \"stationId\": station.id,\n',
        '        \"availablePorts\": available_ports,\n',
        '        \"availabilityRatio\": round(availability_ratio, 2),\n',
        '        \"predictedWaitMinutes\": wait_minutes,\n',
        '        \"currentPricePerKwh\": base_price,\n',
        '        \"predictedPricePerKwh\": predicted_price,\n',
        '        \"trafficMultiplier\": traffic,\n',
        '        \"timestamp\": arrival.isoformat(),\n',
        '        \"confidence\": round(confidence, 2),\n',
        '        \"demandIndex\": round(demand_index, 2),\n',
        '        \"isSimulated\": True,\n',
        '        \"forecastSource\": \"model_forecast\",\n',
        '        \"priceSource\": price_source_used,\n',
        '        \"dataFreshness\": \"static_source_plus_simulation\",\n',
        '    }\n',
        '\n'
    ]
    # Replace
    lines[start:end] = new_func
    return ''.join(lines)

def main():
    with open('services/platform/forecasting.py', 'r') as f:
        content = f.read()
    new_content = replace_forecast_station(content)
    with open('services/platform/forecasting.py', 'w') as f:
        f.write(new_content)
    print('Updated forecasting.py')

if __name__ == '__main__':
    main()
