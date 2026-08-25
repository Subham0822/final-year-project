import sys

filename = 'services/platform/routing.py'
with open(filename, 'r') as f:
    lines = f.readlines()

# 1. In primary candidate validation feasible block, after setting totalChargingCost, set feasible True
# Find the line with candidate["totalChargingCost"] = round(sum(stop["chargingCost"] for stop in candidate["stops"]), 2)
for i, line in enumerate(lines):
    if 'candidate["totalChargingCost"] = round(sum(stop["chargingCost"] for stop in candidate["stops"]), 2)' in line:
        # Insert after this line
        lines.insert(i+1, '            candidate["feasible"] = True\\n')
        break

# 2. In primary candidate validation else block, after setting score to -inf, set feasible False
for i, line in enumerate(lines):
    if line.strip() == 'candidate["score"] = -float(\'inf\')':
        # Insert after this line
        lines.insert(i+1, '            candidate["feasible"] = False\\n')
        break

# 3. In fallback route generation, after the if-else block (before setting fallback), set route["feasible"] = feasible
# Find the line with route["fallback"] = True
for i, line in enumerate(lines):
    if line.strip() == 'route["fallback"] = True':
        # Insert before this line
        lines.insert(i, '            route["feasible"] = feasible\\n')
        break

# 4. In build_success_response, set feasible based on best route's feasible flag
for i, line in enumerate(lines):
    if '"feasible": True,' in line:
        # Replace with '"feasible": final_candidates[0].get("feasible", True),'
        lines[i] = '        "feasible": final_candidates[0].get("feasible", True),\\n'
        break

with open(filename, 'w') as f:
    f.writelines(lines)
