# Harrier Sensitivity Sweep

Vehicle: Tata Harrier.ev 75 QWD (Mumbai–Pune–Mumbai, 409 km)

Scenario: 150 kg payload, 0.8 kW HVAC, 10:00 IST weekday, dry road. Speeds 70–100 km/h; ambient temperatures 25–35°C. All estimates use the **upper energy bound** (max of physics and model) for feasibility.

| Speed (km/h) | Ambient (°C) | Physics (kWh) | Ridge (kWh) | Hybrid (kWh) |
|---:|---:|---:|---:|---:|
| 70 | 25 | 71.34 | 71.34 | 71.34 |
| 70 | 27 | 71.34 | 71.34 | 71.34 |
| 70 | 29 | 71.34 | 71.34 | 71.34 |
| 70 | 31 | 71.34 | 71.34 | 71.34 |
| 70 | 33 | 71.34 | 71.34 | 71.34 |
| 70 | 35 | 71.34 | 71.34 | 71.34 |
| 75 | 25 | 71.03 | 71.58 | 71.03 |
| 75 | 27 | 71.03 | 71.58 | 71.03 |
| 75 | 29 | 71.03 | 71.58 | 71.03 |
| 75 | 31 | 71.03 | 71.58 | 71.03 |
| 75 | 33 | 71.03 | 71.58 | 71.03 |
| 75 | 35 | 71.03 | 71.58 | 71.03 |
| 80 | 25 | 70.76 | 72.58 | 72.81 |
| 80 | 27 | 70.76 | 72.58 | 72.81 |
| 80 | 29 | 70.76 | 72.58 | 72.81 |
| 80 | 31 | 70.76 | 72.58 | 72.81 |
| 80 | 33 | 70.76 | 72.58 | 72.81 |
| 80 | 35 | 70.76 | 72.58 | 72.81 |
| 85 | 25 | 70.52 | 73.71 | 73.68 |
| 85 | 27 | 70.52 | 73.71 | 73.68 |
| 85 | 29 | 70.52 | 73.71 | 73.68 |
| 85 | 31 | 70.52 | 73.71 | 73.68 |
| 85 | 33 | 70.52 | 73.71 | 73.68 |
| 85 | 35 | 70.52 | 73.71 | 73.68 |
| 90 | 25 | 70.30 | 74.94 | 74.20 |
| 90 | 27 | 70.30 | 74.94 | 74.20 |
| 90 | 29 | 70.30 | 74.94 | 74.20 |
| 90 | 31 | 70.30 | 74.94 | 74.20 |
| 90 | 33 | 70.30 | 74.94 | 74.20 |
| 90 | 35 | 70.30 | 74.94 | 74.20 |
| 95 | 25 | 70.11 | 76.27 | 78.43 |
| 95 | 27 | 70.11 | 76.27 | 78.43 |
| 95 | 29 | 70.11 | 76.27 | 78.43 |
| 95 | 31 | 70.11 | 76.27 | 78.43 |
| 95 | 33 | 70.11 | 76.27 | 78.43 |
| 95 | 35 | 70.11 | 76.27 | 78.43 |
| 100 | 25 | 69.94 | 77.71 | 79.26 |
| 100 | 27 | 69.94 | 77.71 | 79.26 |
| 100 | 29 | 69.94 | 77.71 | 79.26 |
| 100 | 31 | 69.94 | 77.71 | 79.26 |
| 100 | 33 | 69.94 | 77.71 | 79.26 |
| 100 | 35 | 69.94 | 77.71 | 79.26 |

## Range at 10% reserve (published usable capacity unknown)

Using manufacturer advertised pack (75 kWh) as upper bound only:
Range (km) = min(pack, estimated_energy / 0.9) × 409 / estimated_energy → this is shown as kWh for direct comparison.

| Speed (km/h) | Ambient (°C) | Physics (kWh) | Ridge (kWh) | Hybrid (kWh) |
|---:|---:|---:|---:|---:|
| 70 | 25 | 71.34 | 71.34 | 71.34 |
| 70 | 27 | 71.34 | 71.34 | 71.34 |
| 70 | 29 | 71.34 | 71.34 | 71.34 |
| 70 | 31 | 71.34 | 71.34 | 71.34 |
| 70 | 33 | 71.34 | 71.34 | 71.34 |
| 70 | 35 | 71.34 | 71.34 | 71.34 |
| 75 | 25 | 71.03 | 71.58 | 71.03 |
| 75 | 27 | 71.03 | 71.58 | 71.03 |
| 75 | 29 | 71.03 | 71.58 | 71.03 |
| 75 | 31 | 71.03 | 71.58 | 71.03 |
| 75 | 33 | 71.03 | 71.58 | 71.03 |
| 75 | 35 | 71.03 | 71.58 | 71.03 |
| 80 | 25 | 70.76 | 72.58 | 72.81 |
| 80 | 27 | 70.76 | 72.58 | 72.81 |
| 80 | 29 | 70.76 | 72.58 | 72.81 |
| 80 | 31 | 70.76 | 72.58 | 72.81 |
| 80 | 33 | 70.76 | 72.58 | 72.81 |
| 80 | 35 | 70.76 | 72.58 | 72.81 |
| 85 | 25 | 70.52 | 73.71 | 73.68 |
| 85 | 27 | 70.52 | 73.71 | 73.68 |
| 85 | 29 | 70.52 | 73.71 | 73.68 |
| 85 | 31 | 70.52 | 73.71 | 73.68 |
| 85 | 33 | 70.52 | 73.71 | 73.68 |
| 85 | 35 | 70.52 | 73.71 | 73.68 |
| 90 | 25 | 70.30 | 74.94 | 74.20 |
| 90 | 27 | 70.30 | 74.94 | 74.20 |
| 90 | 29 | 70.30 | 74.94 | 74.20 |
| 90 | 31 | 70.30 | 74.94 | 74.20 |
| 90 | 33 | 70.30 | 74.94 | 74.20 |
| 90 | 35 | 70.30 | 74.94 | 74.20 |
| 95 | 25 | 70.11 | 76.27 | 78.43 |
| 95 | 27 | 70.11 | 76.27 | 78.43 |
| 95 | 29 | 70.11 | 76.27 | 78.43 |
| 95 | 31 | 70.11 | 76.27 | 78.43 |
| 95 | 33 | 70.11 | 76.27 | 78.43 |
| 95 | 35 | 70.11 | 76.27 | 78.43 |
| 100 | 25 | 69.94 | 77.71 | 79.26 |
| 100 | 27 | 69.94 | 77.71 | 79.26 |
| 100 | 29 | 69.94 | 77.71 | 79.26 |
| 100 | 31 | 69.94 | 77.71 | 79.26 |
| 100 | 33 | 69.94 | 77.71 | 79.26 |
| 100 | 35 | 69.94 | 77.71 | 79.26 |

## Notes

- The regional ridge and hybrid models are trained on synthetic scenarios only. They are run through the generic custom-CCS2 path with the Harrier's net-consumption proxy (163 Wh/km). They are not trained on Tata vehicles or measured Indian trips.
- Physics is a scenario calculation using nominal consumption and HVAC load.
- The 10% reserve rule uses the upper energy estimate for feasibility checks.
- No model parameters were fitted to the Autocar road-test figures.
- Two source conditions (Autocar and Team-BHP) cannot support general claims.
- Across every tested condition (70 to 100 km/h, 25 to 35°C), all three models estimate more energy than the published figure of 68.30 kWh. That is about 2 to 4% over for physics, 4 to 14% over for ridge, and 4 to 16% over for hybrid. On a trip planner this is the cautious direction.