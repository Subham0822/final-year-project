import React, { useEffect } from 'react';
import { AnimatePresence, motion } from 'motion/react';
import { 
  ShieldCheck, 
  Zap, 
  Clock, 
  AlertTriangle, 
  Shield, 
  Gauge, 
  Lightbulb,
  CheckCircle2,
  Navigation,
  DollarSign
} from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import { RouteFeasibilityNotice } from '../components/RouteFeasibilityNotice';
import { FrozenRoadNotice, SimulationResult, usesFrozenRoads } from '../components/SimulationResult';
import { useTrip } from '../context/TripContext';
import { useAnalysisGeneration } from '../hooks/useAnalysisGeneration';
import { LoadingOverlay } from '../components/LoadingIndicator';
import { TripErrorState } from '../components/TripErrorState';
import { NoRouteSelected } from '../components/NoRouteSelected';
import { MetricTooltip } from '../components/MetricTooltip';
import { ROUTE_METRICS } from '../lib/routeMetricHints';
import { LOADING_MESSAGES } from '../lib/loadingMessages';

export const Analysis = () => {
  const navigate = useNavigate();
  const {
    routes,
    selectedRoute,
    activeRoute,
    selectedRouteId,
    setSelectedRouteId,
    tripReady,
    hasSearched,
    error,
    isLoading,
    loadingMessage,
  } = useTrip();

  const routeForAnalysis = activeRoute ?? selectedRoute;
  const { loading: analysisLoading, message, analysis } = useAnalysisGeneration(
    routeForAnalysis?.feasible === true ? routeForAnalysis : null,
    routes
  );

  useEffect(() => {
    if (!routeForAnalysis || selectedRouteId === routeForAnalysis.id) return;
    setSelectedRouteId(routeForAnalysis.id);
  }, [routeForAnalysis, selectedRouteId, setSelectedRouteId]);

  if (isLoading) {
    return (
      <div className="relative min-h-[calc(100vh-4rem)]">
        <LoadingOverlay message={loadingMessage || LOADING_MESSAGES.ROUTE} />
      </div>
    );
  }

  if (hasSearched && error && routes.length === 0) {
    return <TripErrorState message={error} onAction={() => navigate('/')} />;
  }

  if (!routeForAnalysis || routes.length === 0) {
    return <NoRouteSelected onReturn={() => navigate('/results')} />;
  }

  if (routeForAnalysis.feasible !== true) return <RouteFeasibilityNotice route={routeForAnalysis} />;

  if (analysisLoading || !analysis) {
    return (
      <div className="relative min-h-[calc(100vh-4rem)]">
        <AnimatePresence>
          <LoadingOverlay
            message={message || LOADING_MESSAGES.CHARGING_ANALYSIS}
          />
        </AnimatePresence>
      </div>
    );
  }

  const {
    efficiencyScore,
    confidenceScore,
    confidenceReason,
    riskLevel,
    summary,
    insights,
  } = analysis;

  const stopsCount = routeForAnalysis.chargingStops.length;

  return (
    <motion.div
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      transition={{ duration: 0.2 }}
      className="min-h-screen pb-16 px-6 md:px-10 max-w-5xl mx-auto space-y-8 pt-8"
    >
      {/* Header */}
      <div className="space-y-2 pb-2 border-b border-slate-200">
        <h1 className="text-3xl md:text-4xl font-display font-bold text-slate-900 tracking-tight">
          Route Insights
        </h1>
        <p className="text-base text-slate-600 font-normal">
          {summary}
        </p>
        {!tripReady && (
          <p className="text-xs font-medium text-amber-700 bg-amber-50 px-3 py-1 rounded-lg border border-amber-200 inline-block mt-2">
            Showing calculated metrics analysis.
          </p>
        )}
      </div>

      {usesFrozenRoads(routeForAnalysis) && (
        <div className="space-y-3">
          <FrozenRoadNotice route={routeForAnalysis} />
          <SimulationResult route={routeForAnalysis} />
        </div>
      )}

      {/* 2-Column Main Layout */}
      <div className="grid lg:grid-cols-3 gap-6">
        {/* Left Column: Route Summary & Insights */}
        <div className="lg:col-span-2 space-y-6">
          {/* Trip Summary Card */}
          <div className="p-6 rounded-2xl bg-white border border-slate-200 shadow-sm space-y-4">
            <div className="flex justify-between items-center pb-3 border-b border-slate-100">
              <div>
                <span className="text-xs text-slate-400 block font-medium">Selected Route</span>
                <h2 className="text-lg font-bold text-slate-900">{routeForAnalysis.name}</h2>
              </div>
              <button 
                onClick={() => navigate(`/route/${routeForAnalysis.id}`)}
                className="text-xs font-semibold text-blue-600 hover:text-blue-700 transition-colors"
              >
                View Full Timeline →
              </button>
            </div>

            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
              <div className="p-3 bg-slate-50 rounded-xl border border-slate-100 space-y-1">
                <div className="flex items-center gap-1.5 text-slate-400">
                  <Clock size={14} />
                  <span className="text-[11px] font-medium text-slate-500">{routeForAnalysis.totalTravelMinutes === null ? "Drive + Charge" : "Planned Time"}</span>
                </div>
                <p className="text-sm font-bold text-slate-900">{routeForAnalysis.time}</p>
              </div>

              <div className="p-3 bg-slate-50 rounded-xl border border-slate-100 space-y-1">
                <div className="flex items-center gap-1.5 text-slate-400">
                  <Navigation size={14} />
                  <span className="text-[11px] font-medium text-slate-500">Distance</span>
                </div>
                <p className="text-sm font-bold text-slate-900">{routeForAnalysis.distance}</p>
              </div>

              <div className="p-3 bg-slate-50 rounded-xl border border-slate-100 space-y-1">
                <div className="flex items-center gap-1.5 text-amber-500">
                  <Zap size={14} />
                  <span className="text-[11px] font-medium text-slate-500">Charging Stops</span>
                </div>
                <p className="text-sm font-bold text-slate-900">
                  {stopsCount === 0 ? 'Direct (0)' : `${stopsCount} stop${stopsCount > 1 ? 's' : ''}`}
                </p>
              </div>

              <div className="p-3 bg-slate-50 rounded-xl border border-slate-100 space-y-1">
                <div className="flex items-center gap-1.5 text-emerald-600">
                  <DollarSign size={14} />
                  <span className="text-[11px] font-medium text-slate-500">Est. Cost</span>
                </div>
                <p className="text-sm font-bold text-slate-900">{routeForAnalysis.cost}</p>
              </div>
            </div>
          </div>

          {/* Battery & Charging Insights */}
          <div className="p-6 rounded-2xl bg-white border border-slate-200 shadow-sm space-y-4">
            <div className="pb-3 border-b border-slate-100">
              <h3 className="text-base font-bold text-slate-900">Charging & Battery Recommendations</h3>
              <p className="text-xs text-slate-500 font-normal">Evaluated from your route distance and charging stations</p>
            </div>

            <div className="space-y-3">
              {insights.map((insight, idx) => (
                <InsightItem 
                  key={idx}
                  type={insight.type}
                  title={insight.title} 
                  desc={insight.description} 
                />
              ))}

              {insights.length === 0 && (
                <div className="p-6 bg-slate-50 rounded-xl border border-slate-100 text-center space-y-1">
                  <CheckCircle2 className="text-emerald-600 mx-auto" size={24} />
                  <p className="text-sm font-semibold text-slate-800">Route Is Optimal</p>
                  <p className="text-xs text-slate-500">No special battery or charging risks identified.</p>
                </div>
              )}
            </div>
          </div>
        </div>

        {/* Right Column: Key Scores & Tips */}
        <div className="space-y-6">
          {/* Key Metrics Card */}
          <div className="p-5 rounded-2xl bg-white border border-slate-200 shadow-sm space-y-4">
            <h3 className="text-sm font-bold text-slate-900 pb-2 border-b border-slate-100">
              Route Performance
            </h3>

            <div className="space-y-3">
              {/* Efficiency Score */}
              <div className="flex items-center justify-between p-3 rounded-xl bg-slate-50 border border-slate-100">
                <div className="flex items-center gap-2">
                  <Gauge size={16} className="text-blue-600" />
                  <div>
                    <span className="text-xs font-semibold text-slate-800 block">Efficiency Score</span>
                    <span className="text-[10px] text-slate-500">Cost included when comparable</span>
                  </div>
                </div>
                <span className="text-base font-bold text-slate-900">{efficiencyScore} / 100</span>
              </div>

              {/* Confidence Score */}
              <div className="flex items-center justify-between p-3 rounded-xl bg-slate-50 border border-slate-100">
                <div className="flex items-center gap-2">
                  <Shield size={16} className="text-emerald-600" />
                  <div>
                    <span className="text-xs font-semibold text-slate-800 block">Heuristic route score</span>
                    <span className="text-[10px] text-slate-500">Reliability factor</span>
                  </div>
                </div>
                <span className="text-base font-bold text-emerald-700">{confidenceScore}/100</span>
              </div>

              {/* Risk Level */}
              <div className="flex items-center justify-between p-3 rounded-xl bg-slate-50 border border-slate-100">
                <div className="flex items-center gap-2">
                  <AlertTriangle size={16} className={riskLevel === 'Low' ? 'text-emerald-600' : riskLevel === 'Medium' ? 'text-amber-500' : 'text-red-500'} />
                  <div>
                    <span className="text-xs font-semibold text-slate-800 block">Battery Risk Level</span>
                    <span className="text-[10px] text-slate-500">Arrival buffer safety</span>
                  </div>
                </div>
                <span className={`text-xs font-bold px-2.5 py-1 rounded-md border ${
                  riskLevel === 'Low' 
                    ? 'text-emerald-700 bg-emerald-50 border-emerald-200' 
                    : riskLevel === 'Medium' 
                    ? 'text-amber-700 bg-amber-50 border-amber-200' 
                    : 'text-red-700 bg-red-50 border-red-200'
                }`}>
                  {riskLevel}
                </span>
              </div>
            </div>
          </div>

          {/* Score factors */}
          <div className="p-5 rounded-2xl bg-white border border-slate-200 shadow-sm space-y-2">
            <div className="flex items-center gap-2 text-slate-900">
              <ShieldCheck size={16} className="text-emerald-600" />
              <h4 className="text-xs font-bold uppercase tracking-wide text-slate-700">Score factors</h4>
            </div>
            <p className="text-xs text-slate-600 leading-relaxed font-normal">
              {confidenceReason}
            </p>
          </div>

          {/* Driving Recommendation */}
          <div className="p-5 rounded-2xl bg-white border border-slate-200 shadow-sm space-y-2">
            <div className="flex items-center gap-2 text-slate-900">
              <Lightbulb size={16} className="text-blue-600" />
              <h4 className="text-xs font-bold uppercase tracking-wide text-slate-700">Recommendation</h4>
            </div>
            <p className="text-xs text-slate-600 leading-relaxed font-normal">
              Maintaining a cruising speed of 90–95 km/h on expressways yields the best balance between travel speed and battery range.
            </p>
          </div>
        </div>
      </div>
    </motion.div>
  );
};

const InsightItem: React.FC<{ type: string; title: string; desc: string }> = ({ type, title, desc }) => {
  const getIcon = () => {
    switch (type) {
      case 'efficiency': return <Clock className="text-emerald-600" size={16} />;
      case 'tradeoff': return <Zap className="text-amber-600" size={16} />;
      case 'optimization': return <ShieldCheck className="text-blue-600" size={16} />;
      case 'risk': return <AlertTriangle className="text-red-600" size={16} />;
      default: return <Shield className="text-slate-500" size={16} />;
    }
  };

  return (
    <div className="p-4 rounded-xl bg-slate-50 border border-slate-200/70 space-y-1.5">
      <div className="flex items-center gap-2">
        <div className="p-1.5 bg-white rounded-lg border border-slate-100">
          {getIcon()}
        </div>
        <h4 className="text-sm font-bold text-slate-900 leading-tight">{title}</h4>
      </div>
      <p className="text-xs text-slate-600 leading-relaxed pl-8">{desc}</p>
    </div>
  );
};


