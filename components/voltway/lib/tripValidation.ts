import type { Route } from '../types';

export interface ValidatedTrip {
  routes: Route[];
  selectedRouteId: string;
  selectedRoute: Route;
}

export function isValidRoute(route: Route | undefined | null): route is Route {
  return Boolean(
    route?.id &&
      Array.isArray(route.path) &&
      route.path.length >= 2 &&
      route.path.every(
        (point) =>
          typeof point.lat === 'number' &&
          typeof point.lng === 'number' &&
          Number.isFinite(point.lat) &&
          Number.isFinite(point.lng)
      )
  );
}

export function validateTripRoutes(routes: Route[]): ValidatedTrip {
  const validRoutes = routes.filter(isValidRoute);

  if (validRoutes.length === 0) {
    throw new Error(
      'No valid routes were returned for this trip. Try different cities or adjust your charge level.'
    );
  }

  const selectedRoute = validRoutes.find(route => route.feasible === true) ?? validRoutes[0];

  return {
    routes: validRoutes,
    selectedRouteId: selectedRoute.id,
    selectedRoute,
  };
}

export function hasValidTrip(routes: Route[], selectedRouteId: string | null): boolean {
  if (!selectedRouteId || routes.length === 0) return false;
  const selected = routes.find((route) => route.id === selectedRouteId);
  return isValidRoute(selected);
}
