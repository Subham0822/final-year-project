export const ROUTE_METRICS = {
  distance: {
    label: 'Total Distance',
    hint: 'Door-to-door driving distance.',
    tooltip: 'Sum of road segments from your origin to destination.',
  },
  travelTime: {
    label: 'Planned Time',
    hint: 'Estimated including charging.',
    tooltip: 'Estimated driving and charging time. The estimate includes wait only when a buffer is available.',
  },
  chargingStops: {
    label: 'Charging Stops',
    hint: 'Planned sessions on this route.',
    tooltip: 'Stations where charging is recommended to stay within the modeled reserve.',
  },
  estimatedCost: {
    label: 'Estimated Cost',
    hint: 'Projected charging spend.',
    tooltip: 'Estimate from a complete posted quote or the entered rate and modeled billed energy.',
  },
  confidence: {
    label: 'Heuristic score',
    hint: 'Modeled route score.',
    tooltip: 'Rule-based score from modeled battery margins, stops and geometry.',
  },
  chargingDependency: {
    label: 'Charging Dependency',
    hint: 'How dependent the route is on stations.',
    tooltip: 'How much of the trip relies on charging vs driving on existing charge.',
  },
  efficiency: {
    label: 'Efficiency Index',
    hint: 'Relative time and comparable cost.',
    tooltip: 'How this option compares to other routes for the same trip.',
  },
  risk: {
    label: 'Risk Level',
    hint: 'Low-battery exposure along the route.',
    tooltip: 'Based on arrival charge levels at each stop.',
  },
} as const;
