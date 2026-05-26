import React from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { motion } from 'motion/react';
import { 
  ChevronLeft, 
  Clock, 
  Battery, 
  Navigation, 
  TrendingDown, 
  Activity,
  Zap,
  Calendar,
  Layers,
  Target,
  ShieldCheck,
  Settings2,
  RefreshCcw,
  ZapOff,
  AlertTriangle
} from 'lucide-react';
import { 
  AreaChart, 
  Area, 
  XAxis, 
  YAxis, 
  CartesianGrid, 
  Tooltip, 
  ResponsiveContainer,
  BarChart,
  Bar,
  Cell,
  PieChart,
  Pie
} from 'recharts';
import { useTrip } from '../context/TripContext';
import { analyzeRoutes } from '../lib/analysisEngine';
import { simulateRoute } from '../lib/simulator';
import { RouteSummaryCard } from '../components/RouteSummaryCard';
import { ROUTE_METRICS } from '../lib/routeMetricHints';
import { MetricTooltip } from '../components/MetricTooltip';

export const RouteDetails = () => {
  const { id } = useParams();
  const navigate = useNavigate();
  const { routes } = useTrip();

  const route = routes.find(r => r.id === id);

  const [simSOC, setSimSOC] = React.useState(80);
  const [simEfficiency, setSimEfficiency] = React.useState(1.0); // 1.0 = baseline

  const simulation = React.useMemo(() => {
    if (!route) return null;
    return simulateRoute(route, simSOC, simEfficiency);
  }, [route, simSOC, simEfficiency]);

  const analysis = React.useMemo(() => {
    if (!route) return null;
    return analyzeRoutes(route, routes);
  }, [route, routes]);

  if (!route || !analysis) {
    return (
      <div className="pt-32 flex flex-col items-center justify-center p-10 h-screen">
        <h2 className="text-2xl font-black">Segment Analysis Overload</h2>
        <p className="text-slate-500 mb-8 mt-2">The selected route trajectory is no longer valid or has expired.</p>
        <button onClick={() => navigate('/results')} className="px-10 py-5 bg-slate-900 text-white rounded-[2rem] font-black uppercase tracking-widest leading-none shadow-2xl shadow-slate-200">Return to Feed</button>
      </div>
    );
  }

  // Generate chart data for SOC over distance
  const totalDist = parseFloat(route.distance.replace(/[^0-9.]/g, "")) || 400;
  const chartData = [
    { distance: 0, soc: 80, name: 'Origin' },
  ];

  // Distribute stops across distance roughly
  route.chargingStops.forEach((stop, i) => {
    const stopDist = Math.round((totalDist / (route.chargingStops.length + 1)) * (i + 1));
    chartData.push({ distance: stopDist - 5, soc: parseInt(stop.SoCAtArrival || "20"), name: stop.name + ' (Arrival)' });
    chartData.push({ distance: stopDist, soc: parseInt(stop.SoCAtDeparture || "80"), name: stop.name + ' (Departure)' });
  });
  chartData.push({ distance: totalDist, soc: 15, name: 'Destination' });

  // Time breakdown data
  const driveMinutes = (parseInt(route.time.match(/(\d+)h/)?.[1] || "0") * 60) + parseInt(route.time.match(/(\d+)m/)?.[1] || "30");
  const chargeMinutes = route.chargingStops.reduce((acc, stop) => acc + (parseInt(stop.stopDuration?.match(/(\d+)/)?.[0] || "0")), 0);
  const totalMinutes = driveMinutes + chargeMinutes;

  const timeBreakdown = [
    { name: 'Driving', value: driveMinutes, color: '#2563eb' },
    { name: 'Charging', value: chargeMinutes, color: '#f59e0b' }
  ];

  // Logic for the timeline
  const timelineSegments = [];
  let currentPos = 0;
  const segmentCount = route.chargingStops.length + 1;
  const driveSegmentMinutes = driveMinutes / segmentCount;

  for (let i = 0; i < segmentCount; i++) {
     timelineSegments.push({ type: 'drive', duration: Math.round(driveSegmentMinutes), label: 'Driving' });
     if (i < route.chargingStops.length) {
        timelineSegments.push({ 
           type: 'charge', 
           duration: parseInt(route.chargingStops[i].stopDuration?.match(/(\d+)/)?.[0] || '20'), 
           label: route.chargingStops[i].name 
        });
     }
  }

  return (
    <div className="min-h-screen pb-20 px-10 max-w-7xl mx-auto space-y-12 pt-10">
      <div className="flex items-center justify-between">
        <motion.button 
          initial={{ opacity: 0, x: -20 }}
          animate={{ opacity: 1, x: 0 }}
          style={{ cursor: 'pointer' }}
          onClick={() => navigate('/results')}
          className="flex items-center gap-3 text-slate-400 hover:text-slate-900 transition-colors font-black uppercase tracking-[0.2em] text-[10px]"
        >
          <ChevronLeft size={16} strokeWidth={3} /> Back to Results
        </motion.button>
        <div className="flex items-center gap-3">
           <div className="flex items-center gap-2 bg-white px-4 py-2 rounded-xl border border-slate-100 shadow-sm text-slate-500">
              <Calendar size={14} className="text-slate-400" />
              <span className="text-xs font-bold">May 12, 2026</span>
           </div>
           <div className="flex items-center gap-2 bg-blue-600 px-4 py-2 rounded-xl text-white shadow-lg shadow-blue-500/20">
              <Activity size={14} />
              <span className="text-xs font-black uppercase tracking-widest">Active Tracking</span>
           </div>
        </div>
      </div>

      <div className="grid lg:grid-cols-3 gap-12">
        <div className="lg:col-span-2 space-y-12">
          {/* Header */}
          <div className="space-y-6">
            <h1 className="text-6xl font-display font-black text-slate-900 tracking-tighter leading-tight uppercase italic">{route.name}</h1>
            <div className="flex items-center gap-8">
              <div className="flex flex-col">
                 <span className="text-[10px] font-black text-slate-400 uppercase tracking-widest leading-none mb-1">Status</span>
                 <p className="text-sm font-medium text-slate-600">Full Mission Trajectory Verification</p>
              </div>
              <div className="h-10 w-px bg-slate-100" />
              <div className="flex flex-col">
                 <div className="flex items-center gap-1 mb-1">
                    <span className="text-[10px] font-black text-slate-400 uppercase tracking-widest leading-none">
                      {ROUTE_METRICS.confidence.label}
                    </span>
                    <MetricTooltip content={ROUTE_METRICS.confidence.tooltip} />
                 </div>
                 <div className="flex items-center gap-2">
                    <ShieldCheck size={14} className={analysis.confidenceScore >= 85 ? "text-emerald-500" : analysis.confidenceScore >= 60 ? "text-amber-500" : "text-red-500"} fill="currentColor" />
                    <span className={`text-xs font-black uppercase tracking-widest ${analysis.confidenceScore >= 85 ? "text-emerald-600" : analysis.confidenceScore >= 60 ? "text-amber-600" : "text-red-600"}`}>{analysis.confidenceScore}%</span>
                 </div>
                 <p className="text-[10px] font-medium text-slate-400 mt-1">{ROUTE_METRICS.confidence.hint}</p>
              </div>
              <div className="h-10 w-px bg-slate-100" />
              <div className="flex flex-col">
                 <span className="text-[10px] font-black text-slate-400 uppercase tracking-widest leading-none mb-1">Infrastructure</span>
                 <div className="flex items-center gap-2">
                    <Zap size={14} className="text-blue-500" fill="currentColor" />
                    <span className="text-xs font-black text-slate-900 uppercase tracking-widest">Neural Cluster Verified</span>
                 </div>
              </div>
            </div>
          </div>

          {/* Mission Timeline Visualization */}
          <div className="p-12 rounded-[3.5rem] bg-white border border-slate-100 shadow-2xl shadow-slate-100/40 space-y-10">
             <div className="flex items-center justify-between">
                <div className="space-y-2">
                   <h3 className="text-2xl font-display font-black text-slate-900 tracking-tight leading-none uppercase">Mission Timeline</h3>
                   <span className="text-[10px] font-black text-slate-400 uppercase tracking-[0.2em]">Strategic Operational Sequence</span>
                </div>
                <div className="flex items-center gap-6 text-[10px] font-black uppercase tracking-widest">
                   <div className="flex items-center gap-2 bg-slate-50 px-3 py-1.5 rounded-lg">
                      <div className="w-2 h-2 rounded-full bg-blue-600 shadow-[0_0_8px_rgba(37,99,235,0.5)]" />
                      <span className="text-slate-500">Autonomous Drive</span>
                   </div>
                   <div className="flex items-center gap-2 bg-slate-50 px-3 py-1.5 rounded-lg">
                      <div className="w-2 h-2 rounded-full bg-amber-500 shadow-[0_0_8px_rgba(245,158,11,0.5)]" />
                      <span className="text-slate-500">Node Intercept</span>
                   </div>
                </div>
             </div>

             <div className="relative h-24 w-full bg-slate-50/50 rounded-[2rem] overflow-hidden flex shadow-inner border-2 border-slate-50">
                {timelineSegments.map((seg, i) => (
                   <motion.div 
                    key={i}
                    initial={{ width: 0 }}
                    animate={{ width: `${(seg.duration / totalMinutes) * 100}%` }}
                    transition={{ duration: 1.2, delay: i * 0.1, ease: "circOut" }}
                    className={`h-full relative group cursor-help transition-all duration-500 border-r-2 border-white/10 ${seg.type === 'drive' ? 'bg-gradient-to-b from-blue-500 to-blue-700' : 'bg-gradient-to-b from-amber-400 to-amber-600'}`}
                   >
                      <div className="absolute inset-0 flex items-center justify-center opacity-0 group-hover:opacity-100 transition-opacity bg-black/10 backdrop-blur-[2px]">
                         <span className="text-[10px] font-black text-white uppercase whitespace-nowrap bg-slate-900 px-4 py-2 rounded-xl shadow-2xl ring-4 ring-white/10">
                            {seg.label} • {seg.duration}m
                         </span>
                      </div>
                   </motion.div>
                ))}
             </div>
          </div>

          {/* SOC Chart */}
          <div className="p-10 rounded-[3rem] bg-white border border-slate-100 shadow-2xl shadow-slate-100/50 space-y-8">
             <div className="flex items-center justify-between">
                <div className="space-y-1">
                   <h3 className="text-xl font-black text-slate-900 tracking-tight">Energy Consumption Curve</h3>
                   <span className="text-[10px] font-black text-slate-400 uppercase tracking-[0.2em]">Predicted State of Charge (SoC) vs Distance</span>
                </div>
                <div className="flex items-center gap-4">
                   <div className="flex items-center gap-2">
                      <div className="w-3 h-3 rounded-sm bg-blue-500" />
                      <span className="text-[10px] font-bold text-slate-500 uppercase tracking-widest">Battery Level</span>
                   </div>
                </div>
             </div>

             <div className="h-[300px] w-full">
                <ResponsiveContainer width="100%" height="100%">
                   <AreaChart data={chartData}>
                      <defs>
                         <linearGradient id="colorSoc" x1="0" y1="0" x2="0" y2="1">
                            <stop offset="5%" stopColor="#3b82f6" stopOpacity={0.3}/>
                            <stop offset="95%" stopColor="#3b82f6" stopOpacity={0}/>
                         </linearGradient>
                      </defs>
                      <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#f1f5f9" />
                      <XAxis 
                        dataKey="distance" 
                        axisLine={false} 
                        tickLine={false} 
                        tick={{fontSize: 10, fontWeight: 800, fill: '#94a3b8'}} 
                        unit="km"
                        padding={{ left: 20, right: 20 }}
                      />
                      <YAxis 
                        domain={[0, 100]} 
                        axisLine={false} 
                        tickLine={false} 
                        tick={{fontSize: 10, fontWeight: 800, fill: '#94a3b8'}} 
                        unit="%" 
                      />
                      <Tooltip 
                        content={({ active, payload }) => {
                           if (active && payload && payload.length) {
                              return (
                                 <div className="bg-slate-900 p-4 rounded-2xl shadow-2xl border border-slate-800 text-white space-y-1">
                                    <p className="text-[10px] font-black uppercase tracking-widest text-slate-400">{payload[0].payload.name}</p>
                                    <div className="flex items-center gap-3">
                                       <span className="text-2xl font-black">{payload[0].value}%</span>
                                       <span className="text-xs font-bold text-slate-500">at {payload[0].payload.distance}km</span>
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
                        strokeWidth={4} 
                        fillOpacity={1} 
                        fill="url(#colorSoc)" 
                        animationDuration={2000}
                      />
                   </AreaChart>
                </ResponsiveContainer>
             </div>
          </div>

          {/* Stops List */}
          <div className="space-y-8">
            <h3 className="text-xs font-black uppercase tracking-[0.3em] text-slate-400">Technical Segment Logistics</h3>
            <div className="space-y-6">
              {route.chargingStops.map((stop, idx) => (
                <motion.div 
                  key={stop.id}
                  initial={{ opacity: 0, y: 20 }}
                  whileInView={{ opacity: 1, y: 0 }}
                  viewport={{ once: true }}
                  transition={{ delay: idx * 0.1 }}
                  className="p-10 rounded-[3rem] bg-white border border-slate-50 shadow-2xl shadow-slate-100 flex flex-col md:flex-row gap-10 items-center group cursor-default"
                >
                  <div className="w-16 h-16 rounded-2xl bg-slate-900 group-hover:bg-blue-600 transition-colors flex items-center justify-center text-white text-xl font-black shrink-0 shadow-xl shadow-slate-200">
                     {idx + 1}
                  </div>
                  <div className="flex-1 space-y-1 text-center md:text-left">
                    <h4 className="text-2xl font-black text-slate-900 tracking-tight leading-none uppercase">{stop.name}</h4>
                    <span className="text-[10px] font-black text-slate-300 uppercase tracking-widest leading-none">High-Cap Charging Node • Verified</span>
                  </div>
                  <div className="grid grid-cols-2 lg:grid-cols-3 gap-12">
                    <Metric label="Duration" value={stop.stopDuration || "20m"} icon={<Clock size={16} />} />
                    <Metric label="SoC Delta" value={`${stop.SoCAtArrival}% ➔ ${stop.SoCAtDeparture}%`} icon={<Battery size={16} />} />
                    <Metric label="Est. Wait" value="0m" icon={<TrendingDown size={16} />} />
                  </div>
                </motion.div>
              ))}
            </div>
          </div>
        </div>

        <div className="space-y-10">
          <RouteSummaryCard route={route} confidenceScore={analysis.confidenceScore} />

          {/* Time Breakdown Chart */}
          <div className="p-10 rounded-[3rem] bg-slate-900 text-white space-y-8 shadow-2xl shadow-slate-300">
            <div className="space-y-1">
              <h3 className="text-xl font-black tracking-tight leading-none uppercase">Time Dynamics</h3>
              <p className="text-slate-400 text-xs font-bold uppercase tracking-widest">Active vs Passive Duration</p>
            </div>
            
            <div className="h-[250px] w-full">
               <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                     <Pie
                        data={timeBreakdown}
                        cx="50%"
                        cy="50%"
                        innerRadius={60}
                        outerRadius={80}
                        paddingAngle={5}
                        dataKey="value"
                        animationBegin={500}
                        animationDuration={1500}
                     >
                        {timeBreakdown.map((entry, index) => (
                           <Cell key={`cell-${index}`} fill={entry.color} stroke="none" />
                        ))}
                     </Pie>
                     <Tooltip 
                        contentStyle={{ backgroundColor: '#1e293b', border: 'none', borderRadius: '15px', color: 'white' }}
                        itemStyle={{ color: 'white' }}
                     />
                  </PieChart>
               </ResponsiveContainer>
            </div>

            <div className="grid grid-cols-2 gap-4">
               {timeBreakdown.map((item) => (
                  <div key={item.name} className="space-y-1 text-center">
                     <span className={`text-[10px] font-black uppercase tracking-widest ${item.name === 'Driving' ? 'text-blue-400' : 'text-amber-400'}`}>
                        {item.name}
                     </span>
                     <p className="text-lg font-black">{item.value}m</p>
                  </div>
               ))}
            </div>

            <div className="space-y-4 pt-4 border-t border-white/10">
               <div className="flex items-center justify-between text-xs font-black uppercase tracking-widest">
                  <span className="text-slate-400">Total Efficiency</span>
                  <span className={analysis.efficiencyScore >= 80 ? "text-emerald-400" : "text-amber-400"}>
                    {analysis.efficiencyScore}/100
                  </span>
               </div>
               <p className="text-xs text-slate-400 font-medium leading-relaxed italic">
                 "{analysis.summary}"
               </p>
            </div>
          </div>

          <button className="w-full h-20 bg-blue-600 hover:bg-black text-white rounded-[2rem] font-black uppercase tracking-[0.2em] shadow-2xl shadow-blue-500/20 transition-all flex items-center justify-center gap-4 group">
            Push to Vehicle <Navigation size={20} className="group-hover:translate-x-1 group-hover:-translate-y-1 transition-transform" />
          </button>

          {/* What-if Analysis Panel */}
          <div className="p-10 rounded-[3rem] bg-white border border-slate-100 space-y-10 shadow-2xl shadow-slate-200/50 relative overflow-hidden">
             <div className="absolute top-0 right-0 p-8">
                <Settings2 className="text-slate-100 rotate-90" size={80} />
             </div>
             
             <div className="space-y-2 relative">
                <div className="flex items-center gap-3">
                   <div className="p-2 bg-slate-900 rounded-lg text-white">
                      <RefreshCcw size={16} />
                   </div>
                   <h3 className="text-xl font-display font-black text-slate-900 tracking-tight leading-none uppercase italic">What-if Analysis</h3>
                </div>
                <p className="text-[10px] font-black text-slate-400 uppercase tracking-widest">Live Mission Permutation Engine</p>
             </div>

             <div className="space-y-8 relative">
                <div className="space-y-4">
                   <div className="flex justify-between items-end">
                      <span className="text-[10px] font-black text-slate-500 uppercase tracking-widest">Initial SoC Charge</span>
                      <span className="text-lg font-display font-black text-slate-900">{simSOC}%</span>
                   </div>
                   <input 
                    type="range"
                    min="20" max="100"
                    value={simSOC}
                    onChange={(e) => setSimSOC(parseInt(e.target.value))}
                    className="w-full h-1.5 bg-slate-100 rounded-full appearance-none cursor-pointer accent-blue-600"
                   />
                </div>

                <div className="space-y-4">
                   <div className="flex justify-between items-end">
                      <span className="text-[10px] font-black text-slate-500 uppercase tracking-widest">Environment Drain Factor</span>
                      <span className="text-lg font-display font-black text-slate-900">{simEfficiency.toFixed(1)}x</span>
                   </div>
                   <input 
                    type="range"
                    min="0.8" max="1.5" step="0.1"
                    value={simEfficiency}
                    onChange={(e) => setSimEfficiency(parseFloat(e.target.value))}
                    className="w-full h-1.5 bg-slate-100 rounded-full appearance-none cursor-pointer accent-slate-900"
                   />
                   <div className="flex justify-between text-[8px] font-black text-slate-400 uppercase tracking-widest">
                      <span>Low Consump.</span>
                      <span>High Consump.</span>
                   </div>
                </div>
             </div>

             <div className="pt-10 border-t border-slate-50 space-y-6">
                <div className="grid grid-cols-2 gap-4">
                   <div className="p-5 rounded-2xl bg-slate-50 border border-slate-100">
                      <span className="text-[9px] font-black text-slate-400 uppercase tracking-widest block mb-2">Time Impact</span>
                      <div className="flex items-baseline gap-1">
                         <span className={`text-xl font-display font-black ${simulation?.timeDelta && simulation.timeDelta > 0 ? 'text-amber-500' : 'text-emerald-500'}`}>
                            {simulation?.timeDelta && simulation.timeDelta > 0 ? '+' : ''}{simulation?.timeDelta}m
                         </span>
                      </div>
                   </div>
                   <div className="p-5 rounded-2xl bg-slate-50 border border-slate-100">
                      <span className="text-[9px] font-black text-slate-400 uppercase tracking-widest block mb-2">Cost Delta</span>
                      <div className="flex items-baseline gap-1">
                         <span className={`text-xl font-display font-black ${simulation?.costDelta && simulation.costDelta > 0 ? 'text-amber-500' : 'text-emerald-500'}`}>
                            {simulation?.costDelta && simulation.costDelta > 0 ? '+$' : '-$'}{Math.abs(simulation?.costDelta || 0).toFixed(2)}
                         </span>
                      </div>
                   </div>
                </div>

                <div className={`p-6 rounded-2xl border flex items-center gap-4 transition-colors ${simulation?.isFeasible ? 'bg-emerald-50 border-emerald-100 text-emerald-700' : 'bg-red-50 border-red-100 text-red-700'}`}>
                   {simulation?.isFeasible ? <ShieldCheck size={24} /> : <AlertTriangle size={24} />}
                   <div className="flex flex-col">
                      <span className="text-[10px] font-black uppercase tracking-widest leading-none mb-1">Impact Analysis</span>
                      <p className="text-xs font-bold">
                         {simulation?.isFeasible 
                           ? `Journey remains feasible with a ${simulation.lowestSOC}% SoC floor.`
                           : `Critical: Energy depletion predicted before next intercept.`}
                      </p>
                   </div>
                </div>
             </div>
          </div>
        </div>
      </div>
    </div>
  );
};

const Metric = ({ label, value, icon }: { label: string; value: string; icon: React.ReactNode }) => (
  <div className="flex flex-col gap-2 min-w-[80px]">
     <div className="flex items-center gap-2">
        <div className="text-slate-300">{icon}</div>
        <span className="text-[10px] font-black text-slate-400 uppercase tracking-widest leading-none">{label}</span>
     </div>
     <span className="text-sm font-black text-slate-800 font-mono tracking-tight">{value}</span>
  </div>
);
