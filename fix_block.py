import sys
filename = 'services/platform/routing.py'
with open(filename, 'r') as f:
    lines = f.readlines()

# Find start and end indices
start = None
end = None
for i, line in enumerate(lines):
    if line.strip() == '# Update the route with the validated SOCs and times if feasible, otherwise keep the original SOCs from build_stop':
        start = i
        break
if start is not None:
    # Find the line after start that is 'route["fallback"] = True'
    for i in range(start+1, len(lines)):
        if lines[i].strip() == 'route["fallback"] = True':
            end = i
            break
if start is not None and end is not None:
    # Replace lines[start:end] with new block
    new_block = [
        '    # Update the route with the validated SOCs and times if feasible, otherwise keep the original SOCs from build_stop\n',
        '    if feasible:\n',
        '        route["finalSoc"] = final_soc\n',
        '        route["minimumArrivalSoc"] = min_arrival_soc\n',
        '        route["totalChargingMinutes"] = total_charging_minutes\n',
        '        route["totalWaitMinutes"] = total_wait_minutes\n',
        '        route["totalTravelMinutes"] = total_travel_minutes\n',
        '        route["totalChargingCost"] = total_charging_cost\n',
        '        route["feasible"] = True\n',
        '        # Also update the stops in the route (they are already updated in the stops list above)\n',
        '    else:\n',
        '        # Keep the original SOCs from build_stop (they are already in the stops list)\n',
        '        route["finalSoc"] = round(stops[-1]["departureSoc"] if stops else request.startingSoc, 2)\n',
        '        route["minimumArrivalSoc"] = min_arrival_soc\n',
        '        route["totalChargingMinutes"] = total_charging_minutes\n',
        '        route["totalWaitMinutes"] = total_wait_minutes\n',
        '        route["totalTravelMinutes"] = total_travel_minutes\n',
        '        route["totalChargingCost"] = total_charging_cost\n',
        '        route["feasible"] = False\n'
    ]
    lines[start:end] = new_block
    with open(filename, 'w') as f:
        f.writelines(lines)
    print('Block replaced')
else:
    print('Could not find markers')
