import React, { useState, useEffect, useMemo } from 'react';
import { Navigate, useNavigate } from 'react-router-dom';
import { MapContainer, TileLayer, Marker, Polyline, useMap, Popup } from 'react-leaflet';
import { motion, AnimatePresence } from 'motion/react';
import { 
  Navigation,
  Clock, 
  Zap, 
  Battery, 
  Sliders, 
  ChevronRight, 
  CornerRightUp, 
  Info,
  ExternalLink
} from 'lucide-react';
import L from 'leaflet';
import { useTrip } from '../context/TripContext';
import { Route } from '../types';
import { api } from '../lib/api';
import { analyzeRoutes } from '../lib/analysisEngine';
import { LoadingOverlay } from '../components/LoadingIndicator';
import { TripErrorState } from '../components/TripErrorState';
import { LOADING_MESSAGES } from '../lib/loadingMessages';
import { ROUTE_METRICS } from '../lib/routeMetricHints';
import { RouteSummaryCard } from '../components/RouteSummaryCard';

// --- Leaflet Icons ---
const startIcon = L.divIcon({
    className: 'start-marker',
    html: `<div style="background: #2563eb; width: 16px; height: 16px; border-radius: 50%; border: 4px solid white; box-shadow: 0 0 20px rgba(37,99,235,0.6);"></div>`,
    iconSize: [16, 16],
    iconAnchor: [8, 8]
});

const endIcon = L.divIcon({
    className: 'end-marker',
    html: `<div style="background: #ef4444; width: 16px; height: 16px; border-radius: 50%; border: 4px solid white; box-shadow: 0 0 20px rgba(239,68,68,0.6);"></div>`,
    iconSize: [16, 16],
    iconAnchor: [8, 8]
});

function MapController({ route }: { route: Route | null }) {
  const map = useMap();
  useEffect(() => {
    if (!route || !route.path || route.path.length === 0) return;
    const bounds = L.latLngBounds(route.path.map(p => [p.lat, p.lng]));
    map.fitBounds(bounds, { padding: [120, 120], animate: true, duration: 1.5 });
  }, [route, map]);
  return null;
}

export const Results = () => {
  const {
    routes,
    selectedRouteId,
    setSelectedRouteId,
    selectedRoute,
    recommendationId,
    isLoading,
    loadingMessage,
    tripReady,
    hasSearched,
    error,
  } = useTrip();
  const navigate = useNavigate();
  const [isRendered, setIsRendered] = useState(false);
  const [isMapReady, setIsMapReady] = useState(false);

  useEffect(() => {
    const timer = setTimeout(() => setIsRendered(true), 100);
    return () => clearTimeout(timer);
  }, []);

  useEffect(() => {
    setIsMapReady(false);
  }, [selectedRouteId]);

  const selectedAnalysis = useMemo(
    () => (selectedRoute ? analyzeRoutes(selectedRoute, routes) : null),
    [selectedRoute, routes]
  );

  if (isLoading) {
    return (
      <div className="relative min-h-[calc(100vh-5rem)]">
        <LoadingOverlay message={loadingMessage || LOADING_MESSAGES.ROUTE} />
      </div>
    );
  }

  if (!tripReady) {
    if (hasSearched && error) {
      return (
        <TripErrorState
          message={error}
          onAction={() => navigate('/')}
        />
      );
    }
    return <Navigate to="/" replace />;
  }

  const handleSelectRoute = (id: string) => {
    setSelectedRouteId(id);
    api.submitSelectionFeedback(recommendationId || routes.find((route) => route.id === id)?.recommendationId, id);
  };

  const getConfidenceColor = (score: number) => {
    if (score >= 85) return "text-emerald-500 bg-emerald-50 ring-emerald-100";
    if (score >= 60) return "text-amber-500 bg-amber-50 ring-amber-100";
    return "text-red-500 bg-red-50 ring-red-100";
  };

  const showMapLoading = !isMapReady || isLoading;

  return (
    <motion.div
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      transition={{ duration: 0.25 }}
      className="flex h-full overflow-hidden"
    >
      {/* List Area */}
      <aside className={`w-[520px] h-full bg-white border-r border-slate-100 flex flex-col z-20 shadow-[-20px_0_40px_rgba(0,0,0,0.05)] overflow-y-auto custom-scrollbar transition-opacity duration-300 ${showMapLoading ? 'opacity-95' : 'opacity-100'}`}>
        <div className="p-10 space-y-12">
          <div className="space-y-4">
             <div className="flex items-center justify-between">
                <div>
                   <h2 className="text-3xl font-display font-black text-slate-900 tracking-tighter uppercase leading-none">Trajectories</h2>
                   <p className="text-[10px] font-black text-slate-400 uppercase tracking-[0.2em] mt-2">Optimal Fleet Solutions</p>
                </div>
                <div className="bg-blue-50 px-4 py-2 rounded-xl ring-1 ring-blue-100 flex items-center gap-2">
                   <div className="w-1.5 h-1.5 rounded-full bg-blue-500 animate-pulse-soft" />
                   <span className="text-[9px] font-black text-blue-600 uppercase tracking-widest">Network Live</span>
                </div>
             </div>
             <div className="h-px bg-slate-100 w-full" />
          </div>

          {selectedRoute && selectedAnalysis && (
            <RouteSummaryCard
              route={selectedRoute}
              confidenceScore={selectedAnalysis.confidenceScore}
            />
          )}

          <div className="space-y-8 pb-32">
            {routes.map((r, idx) => {
              const analysis = analyzeRoutes(r, routes);
              return (
                <motion.div
                  key={r.id}
                  initial={{ opacity: 0, x: -20 }}
                  animate={{ opacity: 1, x: 0 }}
                  transition={{ delay: idx * 0.1 }}
                >
                  <div
                    onClick={() => handleSelectRoute(r.id)}
                    className={`w-full group cursor-pointer text-left p-10 rounded-[3.5rem] border-2 transition-all relative overflow-hidden ${
                      selectedRouteId === r.id 
                        ? "bg-white border-blue-600 shadow-[0_20px_40px_-15px_rgba(37,99,235,0.15)] scale-[1.02]" 
                        : "bg-white border-slate-100 hover:border-slate-300 opacity-60 hover:opacity-100"
                    }`}
                  >
                    <div className="flex justify-between items-start mb-8">
                      <div className="space-y-2">
                        <h4 className={`text-2xl font-display font-black tracking-tight transition-colors ${selectedRouteId === r.id ? "text-blue-600" : "text-slate-900"}`}>{r.name}</h4>
                        <div className="flex flex-wrap items-center gap-2">
                           {r.fallback && (
                             <span className="rounded-md bg-amber-50 px-2 py-0.5 text-[8px] font-black uppercase tracking-widest text-amber-700 ring-1 ring-amber-100">
                               Fallback
                             </span>
                           )}
                           <div className={`flex items-center gap-1.5 px-2 py-0.5 rounded-md ring-1 ${getConfidenceColor(analysis.confidenceScore)}`}>
                              <Sliders size={8} />
                              <span className="text-[8px] font-black uppercase tracking-widest leading-none">
                                {analysis.confidenceScore}%
                              </span>
                           </div>
                        </div>
                      </div>
                      <div className={`px-5 py-2.5 rounded-2xl text-sm font-black font-mono shadow-lg transition-colors ${selectedRouteId === r.id ? "bg-slate-900 text-white" : "bg-slate-100 text-slate-500"}`}>
                        {r.cost}
                      </div>
                    </div>

                  <div className="grid grid-cols-2 gap-4 mb-10">
                    <MetricMini icon={<Clock size={16} />} label={ROUTE_METRICS.travelTime.label} value={r.time} />
                    <MetricMini icon={<Navigation size={16} />} label={ROUTE_METRICS.distance.label} value={r.distance} />
                  </div>

                  <div className="flex items-center justify-between pt-10 border-t border-slate-100">
                     <div className="flex flex-col gap-3">
                        <span className="text-[9px] font-black text-slate-400 uppercase tracking-[0.2em] leading-none">
                           {r.chargingStops.length} {ROUTE_METRICS.chargingStops.label}
                        </span>
                        <div className="flex -space-x-3">
                           {r.chargingStops.map((_, i) => (
                             <div key={i} className={`w-11 h-11 rounded-full border-[3px] border-white flex items-center justify-center text-white shadow-xl transition-all group-hover:scale-110 ${selectedRouteId === r.id ? "bg-blue-600" : "bg-slate-400"}`}>
                                <Zap size={14} fill="currentColor" />
                             </div>
                           ))}
                        </div>
                     </div>
                     
                     <motion.button 
                       whileHover={{ scale: 1.05 }}
                       whileTap={{ scale: 0.95 }}
                       onClick={(e) => {
                         e.stopPropagation();
                         navigate(`/route/${r.id}`);
                       }}
                       className={`px-8 py-4 rounded-2.5xl text-[10px] font-black uppercase tracking-widest transition-all flex items-center gap-2 shadow-xl ${
                         selectedRouteId === r.id 
                           ? "bg-blue-600 text-white shadow-blue-500/30" 
                           : "bg-slate-900 text-white"
                       }`}
                     >
                       Inspect Profile <ChevronRight size={14} strokeWidth={3} />
                     </motion.button>
                  </div>

                  {selectedRouteId === r.id && (
                     <motion.div 
                      layoutId="active-indicator"
                      className="absolute top-0 right-0 w-2 h-full bg-blue-600"
                     />
                  )}
                </div>
              </motion.div>
            );
          })}
          </div>
        </div>
      </aside>

      {/* Map Area */}
      <main className="flex-1 relative">
        <AnimatePresence>
          {showMapLoading && (
            <LoadingOverlay
              message={isLoading ? LOADING_MESSAGES.ROUTE : LOADING_MESSAGES.MAP}
            />
          )}
        </AnimatePresence>
        <MapContainer 
          center={[28.6139, 77.2090]} 
          zoom={6} 
          className="w-full h-full"
          zoomControl={false}
          whenReady={() => setIsMapReady(true)}
        >
          <TileLayer
            attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
            url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
          />
          
          <AnimatePresence>
            {isRendered && routes.map(r => (
               <React.Fragment key={r.id}>
                  {r.id !== selectedRouteId && (
                     <Polyline 
                        positions={r.path.map(p => [p.lat, p.lng])} 
                        color="#94a3b8"
                        weight={4}
                        opacity={0.3}
                        lineJoin="round"
                        lineCap="round"
                        eventHandlers={{
                           click: () => handleSelectRoute(r.id)
                        }}
                     />
                  )}
               </React.Fragment>
            ))}

            {selectedRoute && selectedRoute.path && (
              <>
                <Marker position={[selectedRoute.path[0].lat, selectedRoute.path[0].lng]} icon={startIcon} />
                <Marker position={[selectedRoute.path[selectedRoute.path.length - 1].lat, selectedRoute.path[selectedRoute.path.length - 1].lng]} icon={endIcon} />
                
                <Polyline 
                  key={`glow-${selectedRoute.id}`}
                  positions={selectedRoute.path.map(p => [p.lat, p.lng])} 
                  color="#2563eb"
                  weight={12}
                  opacity={0.2}
                  lineJoin="round"
                  lineCap="round"
                  className="route-glow"
                />
                <Polyline 
                  key={`route-${selectedRoute.id}`}
                  positions={selectedRoute.path.map(p => [p.lat, p.lng])} 
                  color="#2563eb"
                  weight={8}
                  opacity={0.9}
                  lineJoin="round"
                  lineCap="round"
                  className="route-animated"
                />
                
                {selectedRoute.chargingStops.map((s, idx) => (
                   <Marker 
                     key={s.id} 
                     position={[s.location.lat, s.location.lng]}
                     icon={L.divIcon({
                        className: 'stop-marker',
                        html: `<div style="background: white; border: 4px solid #2563eb; width: 34px; height: 34px; border-radius: 50%; box-shadow: 0 10px 20px rgba(0,0,0,0.3); display: flex; align-items: center; justify-content: center; position: relative;">
                          <div style="position: absolute; -top: 10px; -right: 10px; background: #2563eb; color: white; width: 18px; height: 18px; border-radius: 50%; display: flex; align-items: center; justify-content: center; font-size: 10px; font-weight: 900; border: 2px solid white;">${idx + 1}</div>
                          <svg viewBox="0 0 24 24" width="16" height="16" fill="#2563eb"><path d="M13 2 3 14h9l-1 8 10-12h-9l1-8z"/></svg>
                        </div>`,
                        iconSize: [34, 34],
                        iconAnchor: [17, 17]
                     })}
                   >
                     <Popup className="station-popup">
                        <div className="p-4 space-y-4 min-w-[240px]">
                           <div className="flex items-center gap-3 pb-3 border-b border-slate-100">
                              <div className="p-2 bg-blue-50 text-blue-600 rounded-lg">
                                 <Zap size={16} fill="currentColor" />
                              </div>
                              <div className="flex flex-col">
                                 <h5 className="text-sm font-black text-slate-900 leading-none">{s.name}</h5>
                                 <span className="text-[10px] font-bold text-slate-400 mt-1 uppercase tracking-widest">Stop #${idx + 1} • Network Node</span>
                              </div>
                           </div>
                           <div className="grid grid-cols-2 gap-y-4">
                              <div className="space-y-1">
                                 <span className="text-[9px] font-black text-slate-400 uppercase tracking-widest leading-none">Power Output</span>
                                 <span className="block text-xs font-black text-slate-900">{s.speedKW || 250} kW</span>
                              </div>
                              <div className="space-y-1">
                                 <span className="text-[9px] font-black text-slate-400 uppercase tracking-widest leading-none">Wait Time</span>
                                 <span className="block text-xs font-black text-amber-500">~6m</span>
                              </div>
                              <div className="space-y-1">
                                 <span className="text-[9px] font-black text-slate-400 uppercase tracking-widest leading-none">Status</span>
                                 <span className={`block text-xs font-black ${s.status === 'available' ? 'text-emerald-500' : 'text-amber-500'}`}>
                                    {s.status === 'available' ? 'Available' : 'Limited'}
                                 </span>
                              </div>
                              <div className="space-y-1">
                                 <span className="text-[9px] font-black text-slate-400 uppercase tracking-widest leading-none">Compatibility</span>
                                 <span className="block text-xs font-black text-slate-900">CCS-2 Gen 3</span>
                              </div>
                           </div>
                           <button 
                             onClick={() => navigate(`/route/${selectedRouteId}`)}
                             className="w-full py-3 bg-slate-900 text-white rounded-xl text-[10px] font-black uppercase tracking-widest flex items-center justify-center gap-2 hover:bg-black transition-colors"
                           >
                              Inspect Detailed Metrics <ExternalLink size={12} />
                           </button>
                        </div>
                     </Popup>
                   </Marker>
                ))}

                <MapController route={selectedRoute} />
              </>
            )}
          </AnimatePresence>
        </MapContainer>

        <div className="absolute top-10 right-10 z-20 flex flex-col gap-4">
           <button className="bg-white/80 backdrop-blur-xl p-4 rounded-[1.5rem] shadow-2xl border border-white/50 text-slate-900 hover:scale-110 transition-all group">
              <CornerRightUp size={24} className="group-hover:text-blue-600" />
           </button>
           <button className="bg-white/80 backdrop-blur-xl p-4 rounded-[1.5rem] shadow-2xl border border-white/50 text-slate-900 hover:scale-110 transition-all group">
              <Info size={24} className="group-hover:text-blue-600" />
           </button>
        </div>
      </main>
    </motion.div>
  );
};

const MetricMini = ({ icon, label, value }: { icon: React.ReactNode; label: string; value: string }) => (
  <div className="flex items-center gap-4 bg-slate-50/50 p-5 rounded-[1.5rem] border border-slate-100 group-hover:bg-white transition-all">
     <div className="p-3 bg-white rounded-xl shadow-sm text-slate-400 group-hover:text-blue-600 group-hover:scale-110 transition-all">
        {icon}
     </div>
     <div className="flex flex-col">
        <span className="text-[9px] font-black text-slate-400 uppercase tracking-[0.2em] leading-none mb-1">{label}</span>
        <span className="text-sm font-mono font-black text-slate-800 leading-none">{value}</span>
     </div>
  </div>
);
