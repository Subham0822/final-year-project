export const ROUTE_METRICS = {
  distance: {
    label: 'Total Distance',
    hint: 'Door-to-door driving distance.',
    tooltip: 'Sum of road segments from your origin to destination.',
  },
  travelTime: {
    label: 'Travel Time',
    hint: 'Estimated including charging.',
    tooltip: 'Driving time plus charging stops—not driving time alone.',
  },
  chargingStops: {
    label: 'Charging Stops',
    hint: 'Planned sessions on this route.',
    tooltip: 'Stations where charging is recommended to complete the trip safely.',
  },
  estimatedCost: {
    label: 'Estimated Cost',
    hint: 'Projected charging spend.',
    tooltip: 'Approximate cost based on energy delivered at each stop.',
  },
  confidence: {
    label: 'Heuristic score',
    hint: 'Route reliability score.',
    tooltip: 'Rule-based estimate from planned battery margins and charger characteristics.',
  },
  chargingDependency: {
    label: 'Charging Dependency',
    hint: 'How dependent the route is on stations.',
    tooltip: 'How much of the trip relies on charging vs driving on existing charge.',
  },
  efficiency: {
    label: 'Efficiency Index',
    hint: 'Time vs cost balance.',
    tooltip: 'How this option compares to other routes for the same trip.',
  },
  risk: {
    label: 'Risk Level',
    hint: 'Low-battery exposure along the route.',
    tooltip: 'Based on arrival charge levels at each stop.',
  },
} as const;
