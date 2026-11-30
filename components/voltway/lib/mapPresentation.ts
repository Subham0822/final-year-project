import type { Route } from '../types';

export const selectedLine = { color: '#0F766E', weight: 5, opacity: 1 };
export const alternativeLine = { color: '#4B5A58', weight: 3, opacity: .65, dashArray: '6 8' };

// Preserve returned geometry and planner order; draw the selected line last.
export function mapLines(route: Route, routes: Route[]) {
  return [...routes.filter(r => r.id !== route.id).map(r => ({
    id: r.id, name: r.name, path: r.path, selected: false, style: alternativeLine,
  })), { id: route.id, name: route.name, path: route.path, selected: true, style: selectedLine }];
}

export function endpointLabels(route: Route) {
  return { start: route.plan?.origin.label || 'Starting location Unknown',
    end: route.plan?.destination.label || 'Destination Unknown' };
}
