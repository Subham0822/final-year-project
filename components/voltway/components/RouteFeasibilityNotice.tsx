import { Link } from 'react-router-dom';
import { Route } from '../types';
import { FallbackRouteBanner } from './FallbackRouteBanner';

export function routeStatus(route: Route) {
  if (route.blockingGap) return route.blockingGap.code === 'provider_unavailable' ? 'Road data unavailable' : 'Charging plan unverified';
  return route.feasible === false ? 'Route infeasible' : 'Feasibility unverified';
}

export function RouteFeasibilityNotice({ route }: { route: Route }) {
  return (
    <section className="space-y-3 rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-950" aria-label="Route feasibility">
      <h2 className="font-semibold">{routeStatus(route)}</h2>
      <p>{route.blockingGap?.detail ?? (route.feasible === false
        ? 'The planner could not reach the destination while maintaining the required battery reserve. Try a higher starting charge or a different destination.'
        : 'Run the planner again to check whether this trip can maintain the required battery reserve.')}</p>
      {route.approximateGeometry && <p>Map geometry is approximate.</p>}
      {route.fallback && <FallbackRouteBanner />}
      <Link className="inline-block font-semibold underline" to="/">Edit trip</Link>
    </section>
  );
}
