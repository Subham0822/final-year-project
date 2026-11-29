# Comparison against published road tests

All source numbers below are **published figures (not our measurements)**. The 20-trip pilot was canceled before participant trips; its protocol is designed, not executed.

Scenario defaults fixed before the first run: 80 km/h average speed; 75 kg per reported passenger, otherwise 150 kg payload; 30°C ambient; 0.8 kW HVAC; 10:00 IST weekday; dry road. Reported AC setpoints and drive modes are recorded but cannot be mapped to measured HVAC load or a model mode coefficient. These defaults are not claims about the tests.

| Published road test and source | Published figures (not our measurements) | Model | Estimate (kWh) | Published (kWh) | Absolute difference (kWh) | Difference (%) |
|---|---|---|---:|---:|---:|---:|
| [harrier-mumbai-pune-mumbai-2025](https://www.autocarindia.com/auto-features/tata-harrier-ev-mumbai-pune-mumbai-on-one-charge-437585) | 409 km; 93% battery used; 167 Wh/km; 5.89 km/kWh | physics | 70.76 | 68.30 | 2.45 | 3.6% |
| [harrier-mumbai-pune-mumbai-2025](https://www.autocarindia.com/auto-features/tata-harrier-ev-mumbai-pune-mumbai-on-one-charge-437585) | 409 km; 93% battery used; 167 Wh/km; 5.89 km/kWh | regional ridge | 72.58 | 68.30 | 4.28 | 6.3% |
| [harrier-mumbai-pune-mumbai-2025](https://www.autocarindia.com/auto-features/tata-harrier-ev-mumbai-pune-mumbai-on-one-charge-437585) | 409 km; 93% battery used; 167 Wh/km; 5.89 km/kWh | hybrid residual | 72.81 | 68.30 | 4.51 | 6.6% |
| [sierra-teambhp-first-drive-2026](https://www.team-bhp.com/news/2026-tata-sierraev-review-observations-after-day-driving) | 175 km; 43% battery used | skipped: usable battery kWh and direct energy figure unpublished | — | — | — | — |

## Conditions and limits

- [harrier-mumbai-pune-mumbai-2025](https://www.autocarindia.com/auto-features/tata-harrier-ev-mumbai-pune-mumbai-on-one-charge-437585), published 2025-10-04: route mumbai-pune-mumbai; passengers 2; AC setpoint 24°C; drive setting normal; regen 1|3|2. Source conditions: Two occupants and light luggage; Normal mode; AC 24 C Econ; 100 km/h expressway cruise; varying traffic and regen levels; no charging. Missing: No published usable battery capacity, actual payload mass, full speed profile, ambient temperature or HVAC power; 167 Wh/km and 5.89 km/kWh disagree after conversion. Speed profile, ambient temperature, actual payload and HVAC draw are partially or wholly unknown.
- [sierra-teambhp-first-drive-2026](https://www.team-bhp.com/news/2026-tata-sierraev-review-observations-after-day-driving), published 2026-07-12: route not specified; passengers not specified; AC setpoint not specified; drive setting not specified; regen not specified. Source conditions: Approximate drive; hard acceleration and braking, fast driving and extended idling; not a controlled range test. Missing: Route, energy kWh, direct Wh/km, usable battery capacity, actual load, speed profile, temperature and HVAC power unpublished. Comparison skipped: usable battery kWh and direct energy figure unpublished. Speed profile, ambient temperature, actual payload and HVAC draw are partially or wholly unknown.

For the Harrier, Autocar's 167 Wh/km and 5.89 km/kWh figures do not convert to exactly the same energy per km (5.89 km/kWh is about 169.8 Wh/km). The table uses the directly reported 167 Wh/km; the difference may reflect rounding or separate calculations and is not resolved here.

The ridge and hybrid releases were trained on synthetic scenarios. The regional ridge is run through the generic custom-CCS2 path using the sourced vehicle consumption proxy; it is not trained on either Tata variant. The physics figure is a scenario calculation. Battery percentage is not converted to kWh without manufacturer usable capacity. Autocar's Sierra city and highway article reports extrapolated ranges, with no published distance and energy or battery use per loop, so those loops have no CSV rows. Two source trips and partial test conditions cannot support general claims. No pooled average is calculated; no models were retrained or tuned for this comparison.
