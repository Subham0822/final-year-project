import { useEffect, useMemo, useState } from 'react';
import { analyzeRoutes, RouteAnalysis } from '../lib/analysisEngine';
import { LOADING_MESSAGES } from '../lib/loadingMessages';
import { Route } from '../types';

const MIN_ANALYSIS_MS = 550;

/**
 * Runs existing frontend analysis when a route is selected.
 * Computes immediately via useMemo; UI loading state gates display only.
 */
export function useAnalysisGeneration(
  selectedRoute: Route | null,
  routes: Route[]
): { loading: boolean; message: string; analysis: RouteAnalysis | null } {
  const routeId = selectedRoute?.id ?? '';

  const computed = useMemo(() => {
    if (!selectedRoute || routes.length === 0) return null;
    return analyzeRoutes(selectedRoute, routes);
  }, [selectedRoute, routes, routeId]);

  const [displayReady, setDisplayReady] = useState(false);
  const [message, setMessage] = useState('');

  useEffect(() => {
    if (!computed) {
      setDisplayReady(false);
      setMessage('');
      return;
    }

    setDisplayReady(false);
    setMessage(LOADING_MESSAGES.CHARGING_ANALYSIS);

    const intelligenceTimer = window.setTimeout(() => {
      setMessage(LOADING_MESSAGES.INTELLIGENCE);
    }, 280);

    const finishTimer = window.setTimeout(() => {
      setDisplayReady(true);
      setMessage('');
    }, MIN_ANALYSIS_MS);

    return () => {
      window.clearTimeout(intelligenceTimer);
      window.clearTimeout(finishTimer);
    };
  }, [computed, routeId]);

  const loading = Boolean(computed) && !displayReady;
  const analysis = displayReady && computed ? computed : null;

  return { loading, message, analysis };
}
