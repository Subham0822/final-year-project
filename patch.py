import sys
filename = 'services/platform/routing.py'
with open(filename, 'r') as f:
    lines = f.readlines()

# 1. Add feasible True after totalChargingCost in primary candidate feasible block
for i, line in enumerate(lines):
    if 'candidate["totalChargingCost"] = round(sum(stop["chargingCost"] for stop in candidate["stops"]), 2)' in line:
        # Insert after this line
        lines.insert(i+1, '            candidate["feasible"] = True\n')
        break

# 2. Add feasible False after score = -inf in primary candidate else block
for i, line in enumerate(lines):
    if line.strip() == 'candidate["score"] = -float(\'inf\')':
        # Insert after this line
        lines.insert(i+1, '            candidate["feasible"] = False\n')
        break

# 3. In fallback route generation, after the if-else block (before route["fallback"] = True), add route["feasible"] = feasible
# Find the line with route["fallback"] = True
for i, line in enumerate(lines):
    if line.strip() == 'route["fallback"] = True':
        # Insert before this line
        lines.insert(i, '            route["feasible"] = feasible\n')
        break

# 4. In build_success_response, change "feasible": True, to "feasible": final_candidates[0].get("feasible", True),
for i, line in enumerate(lines):
    if '"feasible": True,' in line:
        lines[i] = line.replace('"feasible": True,', '"feasible": final_candidates[0].get("feasible", True),')
        break

with open(filename, 'w') as f:
    f.writelines(lines)
