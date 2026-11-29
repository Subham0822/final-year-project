import React from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { motion } from 'motion/react';
import { 
  ChevronLeft, 
  Clock, 
  Battery, 
  Navigation, 
  Zap, 
  ShieldCheck, 
  Sliders,
  RefreshCw,
  AlertTriangle,
  Send
} from 'lucide-react';
import { 
  AreaChart, 
  Area, 
  XAxis, 
  YAxis, 
  CartesianGrid, 
  Tooltip, 
  ResponsiveContainer,
  PieChart,
  Pie,
  Cell
} from 'recharts';
import { RouteFeasibilityNotice } from '../components/RouteFeasibilityNotice';
import { useTrip } from '../context/TripContext';
import { analyzeRoutes } from '../lib/analysisEngine';
import { simulateRoute } from '../lib/simulator';
import { RouteSummaryCard } from '../components/RouteSummaryCard';
import { ROUTE_METRICS } from '../lib/routeMetricHints';
import { MetricTooltip } from '../components/MetricTooltip';
import { FrozenRoadNotice, IndiaTime, SimulationResult, SimulationRouteMetrics, usesFrozenRoads } from '../components/SimulationResult';

export const RouteDetails = () => {
  const { id } = useParams();
  const navigate = useNavigate();
  const { routes } = useTrip();

  const route = routes.find(r => r.id === id);

  const [simSOC, setSimSOC] = React.useState(route?.plan?.startingSoc ?? 0);
  const [simEfficiency, setSimEfficiency] = React.useState(1.0); // 1.0 = baseline

  React.useEffect(() => { setSimSOC(route?.plan?.startingSoc ?? 0); setSimEfficiency(1); }, [route]);

  const simulation = React.useMemo(() => {
    if (route?.feasible !== true) return null;
    return simulateRoute(route, simSOC, simEfficiency);
  }, [route, simSOC, simEfficiency]);

  const analysis = React.useMemo(() => {
    if (route?.feasible !== true) return null;
    return analyzeRoutes(route, routes);
  }, [route, routes]);

  if (route && route.feasible !== true) return <RouteFeasibilityNotice route={route} />;

  if (!route || !analysis) {
    return (
      <div className="pt-24 flex flex-col items-center justify-center p-8 h-full min-h-[calc(100vh-4rem)] space-y-4">
        <h2 className="text-xl font-bold text-slate-900">Route Profile Not Found</h2>
        <p className="text-sm text-slate-500 max-w-sm text-center">The selected route is no longer active or your session was reset.</p>
        <button 
          onClick={() => navigate('/results')} 
          className="px-6 py-2.5 bg-slate-900 text-white rounded-xl font-semibold text-sm hover:bg-slate-800 transition-colors shadow-sm"
        >
          Return to Route Options
        </button>
      </div>
    );
  }

  const frozenRoads = usesFrozenRoads(route);
  const chartData = [{ distance: 0, soc: route.roadLegs ? route.plan?.startingSoc : undefined, name: 'Origin' }];
  const timelineSegments: { type: string; duration: number; label: string }[] = [];
  let distance = 0;
  for (const [i, leg] of (route.roadLegs ?? []).entries()) {
    distance += leg.distanceKm;
    timelineSegments.push({ type: 'drive', duration: leg.durationMinutes, label: 'Driving' });
    const stop = route.chargingStops[i];
    if (stop) {
      chartData.push({ distance, soc: stop.arrivalSoc, name: stop.name + ' arrival' },
        { distance, soc: stop.departureSoc, name: stop.name + ' departure' });
      if (stop.waitMinutes != null) timelineSegments.push({ type: 'wait', duration: stop.waitMinutes, label: 'Wait buffer' });
      if (stop.chargingMinutes != null) timelineSegments.push({ type: 'charge', duration: stop.chargingMinutes, label: stop.name });
    }
  }
  chartData.push({ distance, soc: route.finalSoc ?? undefined, name: 'Destination' });
  const totalMinutes = timelineSegments.reduce((sum, seg) => sum + seg.duration, 0);
  const timeBreakdown = [
    { name: 'Driving', type: 'drive', color: '#2563eb' },
    { name: 'Charging', type: 'charge', color: '#f59e0b' },
    { name: route.planningMode === 'demo' ? 'Simulated wait' : 'Wait buffer', type: 'wait', color: '#64748b' },
  ].filter(item => item.type !== 'wait' || route.waitMinutes !== null).map(item => ({ ...item, value: timelineSegments.filter(seg => seg.type === item.type)
    .reduce((sum, seg) => sum + seg.duration, 0) }));

  return (
    <div className="min-h-screen pb-16 px-6 md:px-10 max-w-6xl mx-auto space-y-8 pt-6">
      {route.approximateGeometry && !frozenRoads && <p>Offline estimate uses approximate distances. Road access and detours are unverified.</p>}
      {route.planningMode === "demo" && !route.prediction && !route.plan?.simulationInference &&
        <p>Demo route with simulated availability, waits and rates.</p>}
      {/* Top Bar */}
      <div className="flex items-center justify-between">
        <button 
          onClick={() => navigate('/results')}
          className="inline-flex items-center gap-1.5 text-slate-500 hover:text-slate-900 transition-colors font-semibold text-xs"
        >
          <ChevronLeft size={16} /> 
          <span>Back to Route Options</span>
        </button>
        <div className="flex items-center gap-1.5 px-3 py-1 bg-blue-50 border border-blue-100 rounded-full text-xs font-semibold text-blue-700">
          <Zap size={13} fill="currentColor" />
          <span>Selected Route</span>
        </div>
      </div>

      <div className="grid lg:grid-cols-3 gap-8">
        {/* Main Content Area */}
        <div className="lg:col-span-2 space-y-8">
          {/* Header */}
          <div className="space-y-4">
            <h1 className="text-3xl md:text-4xl font-display font-bold text-slate-900 tracking-tight">{route.name}</h1>
            <div className="flex flex-wrap items-center gap-6 text-xs">
              <div className="space-y-0.5">
                <span className="text-slate-400 font-medium">Road source</span>
                <p className="font-semibold text-slate-700">{frozenRoads ? "Historical OSRM" : route.roadProvenance?.dataVersion === "approximate-fixture-v1" ? "Saved approximate geometry" : route.roadProvenance?.source ?? route.roadSource ?? "Unknown"}</p>
              </div>
              <div className="h-6 w-px bg-slate-200" />
              <div className="space-y-0.5">
                <div className="flex items-center gap-1">
                  <span className="text-slate-400 font-medium">
                    {ROUTE_METRICS.confidence.label}
                  </span>
                  <MetricTooltip content={ROUTE_METRICS.confidence.tooltip} />
                </div>
                <div className="flex items-center gap-1.5 font-bold text-emerald-700">
                  <ShieldCheck size={14} className="text-emerald-600" />
                  <span>{analysis.confidenceScore}/100</span>
                </div>
              </div>
              <div className="h-6 w-px bg-slate-200" />
              <div className="space-y-0.5">
                <span className="text-slate-400 font-medium">Charger Network</span>
                <p className="font-semibold text-slate-700">{route.chargingStops.length === 0 ? "No planned stops" : route.planningMode === "demo" ? "Simulated availability" : "Availability unknown"}</p>
              </div>
            </div>
          </div>

          <FrozenRoadNotice route={route} />
          <SimulationResult route={route} />
          {route.prediction?.basis !== "simulation_bundle" && <SimulationRouteMetrics route={route} />}
          {route.prediction?.basis === "simulation_bundle" && (
            <section className="space-y-3 rounded-2xl border border-slate-200 bg-white p-5">
              <h2 className="font-semibold text-slate-900">Modeled road legs</h2>
              <SimulationRouteMetrics route={route} />
              <ol className="space-y-3 text-xs text-slate-700">
                {route.roadLegs?.map((leg, index) => (
                  <li key={index} className="space-y-1 border-t border-slate-100 pt-2">
                    <h3 className="font-semibold">{route.chargingStops[index]?.name ?? "Destination"}</h3>
                    {leg.expectedDepartureAt && <p>Depart · <IndiaTime value={leg.expectedDepartureAt} /></p>}
                    {leg.expectedArrivalAt && <p>Arrive · <IndiaTime value={leg.expectedArrivalAt} /></p>}
                    {leg.provenance?.etaBasis === "historical_provider_estimate" && leg.provenance.sourceReceipt && (
                      <p>Historical OSRM receipt · {leg.provenance.sourceReceipt}</p>
                    )}
                    <p>Estimated energy · {leg.energyKwh.toFixed(2)} kWh
                      {leg.energyEstimateKwh?.high != null &&
                        ` · Upper estimate ${leg.energyEstimateKwh.high.toFixed(2)} kWh`}
                      {leg.modelEnergyKwh != null && ` · Model ${leg.modelEnergyKwh.toFixed(2)} kWh`}
                      {leg.physicsEnergyFloorKwh != null && ` · Physics floor ${leg.physicsEnergyFloorKwh.toFixed(2)} kWh`}
                    </p>
                  </li>
                ))}
              </ol>
            </section>
          )}

          {/* Trip Timeline Visualization */}
          <div className="p-6 rounded-2xl bg-white border border-slate-200 shadow-sm space-y-6">
             <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-3 border-b border-slate-100">
                <div>
                   <h3 className="text-lg font-display font-bold text-slate-900">Trip Timeline</h3>
                   <p className="text-xs text-slate-500 font-normal">{route.waitMinutes === null ? "Estimated driving and charging. Wait is unknown." : "Estimated driving, charging and planned waits."}</p>
                </div>
                <div className="flex items-center gap-4 text-xs font-medium">
                  {timeBreakdown.map(item => <span key={item.type} className="text-slate-600">
                    {item.name} ({Math.round(item.value)}m)
                  </span>)}
                </div>
             </div>

             <div className="relative h-14 w-full bg-slate-100 rounded-xl overflow-hidden flex border border-slate-200">
                {timelineSegments.map((seg, i) => (
                   <motion.div 
                    key={i}
                    initial={{ width: 0 }}
                    animate={{ width: `${totalMinutes > 0 ? (seg.duration / totalMinutes) * 100 : 0}%` }}
                    transition={{ duration: 0.8, delay: i * 0.05, ease: "easeOut" }}
                    className={`h-full relative group cursor-help transition-all border-r border-white/20 ${seg.type === 'drive' ? 'bg-blue-600' : seg.type === 'wait' ? 'bg-slate-500' : 'bg-amber-500'}`}
                   >
                      <div className="absolute inset-0 flex items-center justify-center opacity-0 group-hover:opacity-100 transition-opacity bg-black/20 backdrop-blur-[1px]">
                         <span className="text-xs font-semibold text-white whitespace-nowrap bg-slate-900 px-2.5 py-1 rounded-md shadow-md">
                            {seg.label} • {Math.round(seg.duration)}m
                         </span>
                      </div>
                   </motion.div>
                ))}
             </div>
          </div>

          {/* SoC Chart */}
          <div className="p-6 rounded-2xl bg-white border border-slate-200 shadow-sm space-y-6">
             <div className="flex items-center justify-between pb-3 border-b border-slate-100">
                <div>
                   <h3 className="text-lg font-display font-bold text-slate-900">Conservative Battery Level vs. Distance</h3>
                   <p className="text-xs text-slate-500 font-normal">State of Charge profile including fast-charging recoveries</p>
                </div>
                <div className="flex items-center gap-1.5">
                   <div className="w-2.5 h-2.5 rounded-sm bg-blue-600" />
                   <span className="text-xs font-semibold text-slate-700">Battery %</span>
                </div>
             </div>

             <div className="h-[260px] w-full">
                <ResponsiveContainer width="100%" height="100%">
                   <AreaChart data={route.roadLegs ? chartData : []}>
                      <defs>
                         <linearGradient id="colorSoc" x1="0" y1="0" x2="0" y2="1">
                            <stop offset="5%" stopColor="#2563eb" stopOpacity={0.25}/>
                            <stop offset="95%" stopColor="#2563eb" stopOpacity={0}/>
                         </linearGradient>
                      </defs>
                      <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#f1f5f9" />
                      <XAxis 
                        dataKey="distance" type="number" domain={[0, "dataMax"]}
                        axisLine={false} 
                        tickLine={false} 
                        tick={{fontSize: 11, fontWeight: 500, fill: '#64748b'}} 
                        unit=" km"
                        padding={{ left: 10, right: 10 }}
                      />
                      <YAxis 
                        domain={[0, 100]} 
                        axisLine={false} 
                        tickLine={false} 
                        tick={{fontSize: 11, fontWeight: 500, fill: '#64748b'}} 
                        unit="%" 
                      />
                      <Tooltip 
                        content={({ active, payload }) => {
                           if (active && payload && payload.length) {
                              return (
                                 <div className="bg-slate-900 px-3.5 py-2.5 rounded-xl shadow-lg border border-slate-800 text-white space-y-0.5 text-xs">
                                    <p className="font-semibold text-slate-300">{payload[0].payload.name}</p>
                                    <div className="flex items-center gap-2">
                                       <span className="text-base font-bold text-blue-400">{payload[0].value}% SoC</span>
                                       <span className="text-slate-400">at {payload[0].payload.distance} km</span>
                                    </div>
                                 </div>
                              );
                           }
                           return null;
                        }}
                      />
                      <Area 
                        type="monotone" 
                        dataKey="soc" 
                        stroke="#2563eb" 
                        strokeWidth={2.5} 
                        fillOpacity={1} 
                        fill="url(#colorSoc)" 
                        animationDuration={1200}
                      />
                   </AreaChart>
                </ResponsiveContainer>
             </div>
          </div>

          {/* Stops List */}
          <div className="space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-base font-display font-bold text-slate-900">Planned Charging Stops</h3>
              <span className="text-xs text-slate-500 font-medium">{route.chargingStops.length} stop{route.chargingStops.length > 1 ? 's' : ''} planned</span>
            </div>
            <div className="space-y-3">
              {route.chargingStops.map((stop, idx) => (
                <div 
                  key={stop.id}
                  className="p-5 rounded-2xl bg-white border border-slate-200 shadow-sm flex flex-col md:flex-row gap-5 items-start md:items-center justify-between"
                >
                  <div className="flex items-center gap-3.5">
                    <div className="w-10 h-10 rounded-xl bg-blue-50 text-blue-600 border border-blue-100 flex items-center justify-center font-bold text-sm shrink-0">
                       {idx + 1}
                    </div>
                    <div className="space-y-0.5">
                      <h4 className="text-base font-bold text-slate-900 leading-tight">{stop.name}</h4>
                      <span className="text-xs text-slate-500 font-medium">
                        {stop.connectorType}{stop.isSynthetic && " · Synthetic station"}
                      </span>
                      {stop.expectedArrivalAt && <p className="text-xs text-slate-600">Arrival · <IndiaTime value={stop.expectedArrivalAt} /></p>}
                      {stop.expectedDepartureAt && <p className="text-xs text-slate-600">Departure · <IndiaTime value={stop.expectedDepartureAt} /></p>}
                    </div>
                  </div>
                  <div className="grid grid-cols-3 gap-6 text-xs w-full md:w-auto pt-3 md:pt-0 border-t md:border-t-0 border-slate-100">
                    <Metric label="Estimated charging time" value={stop.chargingMinutes == null ? "Unknown" : `${stop.chargingMinutes} min`} icon={<Clock size={14} />} />
                    <Metric label="Battery Level" value={stop.arrivalSoc == null || stop.departureSoc == null ? "Unknown" : `${stop.arrivalSoc.toFixed(1)}% → ${stop.departureSoc.toFixed(1)}%`} icon={<Battery size={14} />} />
                    <Metric label="Listed peak power" value={stop.listedPowerKW ? `${stop.listedPowerKW} kW` : "Unknown"} icon={<Zap size={14} />} />
                  </div>
                </div>
              ))}
              {route.chargingStops.length === 0 && (
                <div className="p-8 bg-white rounded-2xl border border-slate-200 text-center space-y-1">
                  <p className="text-sm font-semibold text-slate-800">Direct Journey</p>
                  <p className="text-xs text-slate-500">No charging stops required for this route.</p>
                </div>
              )}
            </div>
          </div>
        </div>

        {/* Sidebar Info & Simulator */}
        <div className="space-y-6">
          <RouteSummaryCard route={route} confidenceScore={analysis.confidenceScore} />

          {/* Time Breakdown Chart */}
          <div className="p-6 rounded-2xl bg-slate-900 text-white space-y-6 shadow-sm">
            <div className="space-y-0.5 pb-3 border-b border-slate-800">
              <h3 className="text-base font-display font-bold text-white">Time Breakdown</h3>
              <p className="text-xs text-slate-400 font-normal">Driving, charging and queue time</p>
            </div>
            
            <div className="h-[180px] w-full">
               <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                     <Pie
                        data={timeBreakdown}
                        cx="50%"
                        cy="50%"
                        innerRadius={50}
                        outerRadius={70}
                        paddingAngle={4}
                        dataKey="value"
                        animationDuration={1000}
                     >
                        {timeBreakdown.map((entry, index) => (
                           <Cell key={`cell-${index}`} fill={entry.color} stroke="none" />
                        ))}
                     </Pie>
                     <Tooltip 
                        contentStyle={{ backgroundColor: '#1e293b', border: '1px solid #334155', borderRadius: '12px', color: 'white', fontSize: '12px' }}
                        itemStyle={{ color: 'white' }}
                     />
                  </PieChart>
               </ResponsiveContainer>
            </div>

            <div className="grid grid-cols-2 gap-3 pt-2 border-t border-slate-800">
               {timeBreakdown.map((item) => (
                  <div key={item.name} className="space-y-0.5 text-center bg-slate-800/50 p-2.5 rounded-xl">
                     <span className={`text-xs font-semibold ${item.name === 'Driving' ? 'text-blue-400' : 'text-amber-400'}`}>
                        {item.name}
                     </span>
                     <p className="text-base font-bold text-white">{Math.round(item.value)} mins</p>
                  </div>
               ))}
            </div>

            <div className="space-y-2 pt-2 border-t border-slate-800">
               <div className="flex items-center justify-between text-xs font-semibold">
                  <span className="text-slate-400">Route Efficiency Score</span>
                  <span className={analysis.efficiencyScore >= 80 ? "text-emerald-400" : "text-amber-400"}>
                    {analysis.efficiencyScore} / 100
                  </span>
               </div>
               <p className="text-xs text-slate-400 font-normal leading-relaxed">
                 {analysis.summary}
               </p>
            </div>
          </div>

          <button 
            type="button"
            className="w-full h-12 bg-blue-600 hover:bg-blue-700 text-white rounded-xl font-semibold text-sm shadow-sm transition-colors flex items-center justify-center gap-2"
          >
            <span>Start Navigation</span>
            <Send size={16} />
          </button>

          {!simulation ? <p>Replan this trip to load its simulation inputs.</p> : (
          <div className="p-6 rounded-2xl bg-white border border-slate-200 space-y-6 shadow-sm">
             <div className="space-y-0.5 pb-3 border-b border-slate-100">
                <div className="flex items-center gap-2">
                   <Sliders size={16} className="text-blue-600" />
                   <h3 className="text-base font-display font-bold text-slate-900">Trip Simulator</h3>
                </div>
                <p className="text-xs text-slate-500 font-normal">Vary starting charge and energy use using the same stops and prices. Changes in wait and quote validity are outside this scenario.</p>
             </div>

             <div className="space-y-5">
                <div className="space-y-2">
                   <div className="flex justify-between items-center text-xs">
                      <span className="font-semibold text-slate-700">Starting Battery Level</span>
                      <span className="font-bold text-blue-600">{simSOC}%</span>
                   </div>
                   <input 
                    type="range"
                    min="0"
                    max="100"
                    value={simSOC}
                    onChange={(e) => setSimSOC(parseInt(e.target.value))}
                    className="w-full h-1.5 bg-slate-100 rounded-lg appearance-none cursor-pointer accent-blue-600"
                   />
                </div>

                <div className="space-y-2">
                   <div className="flex justify-between items-center text-xs">
                      <span className="font-semibold text-slate-700">Energy consumption multiplier</span>
                      <span className="font-bold text-slate-900">{simEfficiency.toFixed(1)}x</span>
                   </div>
                   <input 
                    type="range"
                    min="0.8" 
                    max="1.5" 
                    step="0.1"
                    value={simEfficiency}
                    onChange={(e) => setSimEfficiency(parseFloat(e.target.value))}
                    className="w-full h-1.5 bg-slate-100 rounded-lg appearance-none cursor-pointer accent-slate-900"
                   />
                   <div className="flex justify-between text-xs text-slate-400 font-medium">
                      <span>Eco / Mild (0.8x)</span>
                      <span>Heavy / Highway (1.5x)</span>
                   </div>
                </div>
             </div>

             <div className="pt-4 border-t border-slate-100 space-y-4">
                <div className="grid grid-cols-2 gap-3">
                   <div className="p-3 rounded-xl bg-slate-50 border border-slate-100">
                      <span className="text-xs text-slate-500 font-medium block mb-1">Time Delta</span>
                      <span className={`text-base font-bold ${simulation?.timeDelta && simulation.timeDelta > 0 ? 'text-amber-600' : 'text-emerald-600'}`}>
                         {simulation?.timeDelta && simulation.timeDelta > 0 ? '+' : ''}{simulation?.timeDelta}m
                      </span>
                   </div>
                   <div className="p-3 rounded-xl bg-slate-50 border border-slate-100">
                      <span className="text-xs text-slate-500 font-medium block mb-1">Cost Delta</span>
                      <span className={`text-base font-bold ${simulation?.costDelta && simulation.costDelta > 0 ? 'text-amber-600' : 'text-emerald-600'}`}>
                         {simulation.costDelta == null ? "Unknown"
                           : `${simulation.costDelta < 0 ? '−₹' : simulation.costDelta > 0 ? '+₹' : '₹'}${Math.abs(simulation.costDelta).toFixed(2)}`}
                      </span>
                   </div>
                </div>

                <div className={`p-3.5 rounded-xl border flex items-start gap-2.5 text-xs ${simulation?.isFeasible ? 'bg-emerald-50 border-emerald-200 text-emerald-800' : 'bg-red-50 border-red-200 text-red-800'}`}>
                   {simulation?.isFeasible ? <ShieldCheck size={18} className="text-emerald-600 shrink-0 mt-0.5" /> : <AlertTriangle size={18} className="text-red-600 shrink-0 mt-0.5" />}
                   <div className="space-y-0.5">
                      <span className="font-bold block">Feasibility Status</span>
                      <p className="font-normal text-xs leading-relaxed">
                         {simulation?.isFeasible 
                           ? `Modeled minimum charge is ${simulation.lowestSOC}%. This meets the entered reserve.`
                           : `Caution: Battery may drop below safety margins with higher consumption.`}
                      </p>
                   </div>
                </div>
             </div>
          </div>)}
        </div>
      </div>
    </div>
  );
};

const Metric = ({ label, value, icon }: { label: string; value: string; icon: React.ReactNode }) => (
  <div className="space-y-0.5">
     <div className="flex items-center gap-1 text-slate-400">
        <span>{icon}</span>
        <span className="text-xs font-medium text-slate-500">{label}</span>
     </div>
     <span className="text-xs font-bold text-slate-900 font-mono block">{value}</span>
  </div>
);


