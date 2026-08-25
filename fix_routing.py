import sys

filename = 'services/platform/routing.py'
with open(filename, 'r') as f:
    lines = f.readlines()

# Change 1: Add feasible True in primary candidate feasible block
for i, line in enumerate(lines):
    if 'candidate["totalChargingCost"] = round(sum(stop["chargingCost"] for stop in candidate["stops"]), 2)' in line:
        # Insert after this line
        lines.insert(i+1, '            candidate["feasible"] = True\\n')
        break

# Change 2: Add feasible False in primary candidate else block
for i, line in enumerate(lines):
    if line.strip() == 'candidate["score"] = -float(\'inf\')':
        # Insert after this line
        lines.insert(i+1, '            candidate["feasible"] = False\\n')
        break

# Change 3: Add route["feasible"] = feasible in fallback route generation before route["fallback"] = True
for i, line in enumerate(lines):
    if line.strip() == 'route["fallback"] = True':
        # Insert before this line
        lines.insert(i, '            route["feasible"] = feasible\\n')
        break

# Change 4: In build_success_response, set feasible based on best route's feasible flag
for i, line in enumerate(lines):
    if '"feasible": True,' in line:
        # Replace with the new line
        lines[i] = '        "feasible": final_candidates[0].get("feasible", True),\\n'
        break

with open(filename, 'w') as f:
    f.writelines(lines)
