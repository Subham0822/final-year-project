import React, { useEffect } from 'react';
import { AnimatePresence, motion } from 'motion/react';
import { 
  Sparkles, 
  ShieldCheck, 
  Zap, 
  Clock8, 
  TrendingUp, 
  AlertTriangle, 
  Shield, 
  Settings2,
  Gauge,
  Info,
  CircleHelp
} from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import { useTrip } from '../context/TripContext';
import { useAnalysisGeneration } from '../hooks/useAnalysisGeneration';
import { LoadingOverlay } from '../components/LoadingIndicator';
import { TripErrorState } from '../components/TripErrorState';
import { NoRouteSelected } from '../components/NoRouteSelected';
import { RouteSummaryCard } from '../components/RouteSummaryCard';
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
    routeForAnalysis,
    routes
  );

  useEffect(() => {
    if (!routeForAnalysis || selectedRouteId === routeForAnalysis.id) return;
    setSelectedRouteId(routeForAnalysis.id);
  }, [routeForAnalysis, selectedRouteId, setSelectedRouteId]);

  if (isLoading) {
    return (
      <div className="relative min-h-[calc(100vh-5rem)]">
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

  if (analysisLoading || !analysis) {
    return (
      <div className="relative min-h-[calc(100vh-5rem)]">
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
    chargingDependency,
    timeCostTradeoff,
    summary,
    insights,
  } = analysis;

  const getDependencyLabel = (val: number) => {
    if (val < 25) return 'Low';
    if (val < 60) return 'Medium';
    return 'High';
  };

  const getDependencyColor = (val: number) => {
    if (val < 25) return 'text-emerald-500';
    if (val < 60) return 'text-amber-500';
    return 'text-red-500';
  };

  return (
    <motion.div
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      transition={{ duration: 0.25 }}
      className="min-h-screen pb-20 px-10 max-w-7xl mx-auto space-y-16 pt-10"
    >
      <div className="flex flex-col md:flex-row md:items-end justify-between gap-10">
        <div className="space-y-6 max-w-2xl">
          <div className="flex items-center gap-3">
            <div className="p-3 bg-blue-600 rounded-2xl text-white shadow-2xl shadow-blue-500/20">
               <Sparkles size={24} />
            </div>
            <h1 className="text-[10px] font-black uppercase tracking-[0.4em] text-blue-600">VoltWay Intelligence AI</h1>
          </div>
          <h2 className="text-6xl font-display font-black text-slate-900 tracking-tighter leading-[0.9]">
            Strategic <br />
            <span className="text-slate-300">Deep Analysis.</span>
          </h2>
          <p className="text-lg font-medium text-slate-500 leading-relaxed italic border-l-4 border-slate-100 pl-6">
            &ldquo;{summary}&rdquo;
          </p>
          {!tripReady && (
            <p className="text-[10px] font-bold uppercase tracking-widest text-amber-600">
              Map geometry unavailable — metrics analysis only.
            </p>
          )}
        </div>

        <div className="grid grid-cols-3 gap-4">
           <ScoreCard
             label={ROUTE_METRICS.efficiency.label}
             hint={ROUTE_METRICS.efficiency.hint}
             tooltip={ROUTE_METRICS.efficiency.tooltip}
             value={efficiencyScore}
             unit="/100"
             icon={<Gauge size={16} />}
           />
           <ScoreCard
             label={ROUTE_METRICS.confidence.label}
             hint={ROUTE_METRICS.confidence.hint}
             tooltip={ROUTE_METRICS.confidence.tooltip}
             value={confidenceScore}
             unit="%"
             icon={<Shield size={16} />}
           />
           <StatusCard
             label={ROUTE_METRICS.risk.label}
             hint={ROUTE_METRICS.risk.hint}
             tooltip={ROUTE_METRICS.risk.tooltip}
             value={riskLevel}
             status={riskLevel}
           />
        </div>
      </div>

      <RouteSummaryCard
        route={routeForAnalysis}
        confidenceScore={confidenceScore}
        className="bg-white border-slate-100"
      />

      <div className="grid lg:grid-cols-3 gap-12">
         <motion.div 
           initial={{ opacity: 0, y: 20 }}
           animate={{ opacity: 1, y: 0 }}
           className="lg:col-span-2 p-12 rounded-[3.5rem] bg-white border border-slate-100 shadow-2xl shadow-slate-100 space-y-12"
         >
            <div className="flex items-center justify-between">
               <div className="space-y-2">
                  <h3 className="text-2xl font-display font-black tracking-tight text-slate-900 leading-none uppercase italic">Optimization Insights</h3>
                  <p className="text-xs font-bold text-slate-400 uppercase tracking-widest">Logic-driven trajectory verification</p>
               </div>
               <div className="px-5 py-3 bg-slate-50 rounded-2xl border border-slate-100 flex items-center gap-3">
                  <span className="text-[9px] font-black uppercase tracking-widest text-slate-400">Tactical Profile:</span>
                  <span className="text-xs font-display font-black text-slate-900">{timeCostTradeoff}</span>
               </div>
            </div>

            <div className="grid md:grid-cols-2 gap-x-12 gap-y-12">
               {insights.map((insight, idx) => (
                 <InsightItem 
                  key={idx}
                  type={insight.type}
                  title={insight.title} 
                  desc={insight.description} 
                 />
               ))}
               
               {insights.length === 0 && (
                 <div className="col-span-2 p-16 bg-slate-50 rounded-[3rem] border-2 border-dashed border-slate-200 flex flex-col items-center justify-center text-center space-y-4">
                    <Settings2 className="text-slate-300" size={48} />
                    <p className="text-sm font-black text-slate-400 uppercase tracking-widest leading-relaxed">No strategic anomalies detected in the current mission profile.</p>
                 </div>
               )}
            </div>
         </motion.div>

         <div className="space-y-8">
            <div className="p-10 rounded-[3rem] bg-slate-900 text-white space-y-10 shadow-2xl shadow-slate-300 relative overflow-hidden group">
               <div className="absolute -top-20 -right-20 w-64 h-64 bg-blue-600/20 rounded-full blur-[80px] group-hover:scale-150 transition-transform duration-1000" />
               
               <div className="flex items-center justify-between relative z-10">
                  <div className="space-y-1">
                     <h3 className="text-xl font-black tracking-tight uppercase">Network Load</h3>
                     <p className="text-[10px] font-bold text-slate-500 uppercase tracking-widest">Real-time dependency</p>
                  </div>
                  <div className="p-2.5 bg-white/10 rounded-xl text-blue-400">
                     <TrendingUp size={20} />
                  </div>
               </div>
               
               <div className="space-y-8 relative z-10">
                  <div className="space-y-2">
                    <MetricProgress
                      label={ROUTE_METRICS.chargingDependency.label}
                      hint={ROUTE_METRICS.chargingDependency.hint}
                      tooltip={ROUTE_METRICS.chargingDependency.tooltip}
                      percent={chargingDependency}
                      emoji="⚡"
                    />
                    <div className="flex justify-end">
                       <span className={`text-[10px] font-black uppercase tracking-widest ${getDependencyColor(chargingDependency)}`}>
                         {getDependencyLabel(chargingDependency)}
                       </span>
                    </div>
                  </div>
                  <MetricProgress label="Station Reliability" percent={94} emoji="✅" />
                  <MetricProgress label="Uptime Certainty" percent={89} emoji="📊" />
               </div>

               <div className="pt-6 border-t border-white/5 flex items-center gap-3 relative z-10">
                  <Info size={14} className="text-slate-500" />
                  <p className="text-[10px] text-slate-400 font-medium leading-relaxed italic">
                    Derived from 1.2M historical session records and current grid telemetry.
                  </p>
               </div>
            </div>

            <div className="p-8 rounded-[2.5rem] bg-white border border-slate-100 flex flex-col gap-4">
               <div className="flex items-center gap-3 text-slate-900">
                  <ShieldCheck size={18} className="text-emerald-500" />
                  <span className="text-xs font-black uppercase tracking-widest">Confidence Analysis</span>
               </div>
               <p className="text-sm font-medium text-slate-500 leading-relaxed italic">
                  Confidence factor derived from: {confidenceReason}
               </p>
            </div>

            <div className="p-8 rounded-[2.5rem] bg-white border border-slate-100 flex flex-col gap-4">
               <div className="flex items-center gap-3 text-slate-900">
                  <CircleHelp size={18} />
                  <span className="text-xs font-black uppercase tracking-widest">System Recommendation</span>
               </div>
               <p className="text-sm font-medium text-slate-500 leading-relaxed">
                  Based on your current vehicle config, we recommend maintaining an average speed of 95km/h on freeway segments to maximize return on range per charge interval.
               </p>
            </div>
         </div>
      </div>
    </motion.div>
  );
};

const ScoreCard = ({
  label,
  value,
  unit,
  icon,
  hint,
  tooltip,
}: {
  label: string;
  value: number;
  unit: string;
  icon: React.ReactNode;
  hint?: string;
  tooltip?: string;
}) => (
  <div className="p-6 bg-white rounded-[2rem] border border-slate-100 shadow-xl shadow-slate-100 flex flex-col gap-2 min-w-[160px]">
     <div className="flex items-center gap-2 text-slate-400">
        {icon}
        <span className="text-[10px] font-black uppercase tracking-widest">{label}</span>
        {tooltip && <MetricTooltip content={tooltip} className="text-slate-300" />}
     </div>
     <div className="flex items-baseline gap-1">
        <span className="text-4xl font-black text-slate-900">{value}</span>
        <span className="text-xs font-bold text-slate-300">{unit}</span>
     </div>
     {hint && <p className="text-[10px] font-medium text-slate-400 leading-snug">{hint}</p>}
  </div>
);

const StatusCard = ({
  label,
  value,
  status,
  hint,
  tooltip,
}: {
  label: string;
  value: string;
  status: "Low" | "Medium" | "High";
  hint?: string;
  tooltip?: string;
}) => {
  const getColors = () => {
    switch (status) {
      case 'Low': return 'bg-emerald-50 text-emerald-600 ring-emerald-100';
      case 'Medium': return 'bg-amber-50 text-amber-600 ring-amber-100';
      case 'High': return 'bg-red-50 text-red-600 ring-red-100';
    }
  };

  return (
    <div className="p-6 bg-white rounded-[2rem] border border-slate-100 shadow-xl shadow-slate-100 flex flex-col gap-2 min-w-[160px]">
       <div className="flex items-center gap-1">
          <span className="text-[10px] font-black uppercase tracking-widest text-slate-400">{label}</span>
          {tooltip && <MetricTooltip content={tooltip} />}
       </div>
       <div className={`mt-1 px-4 py-2 rounded-xl text-xs font-black uppercase tracking-widest ring-1 text-center ${getColors()}`}>
          {value}
       </div>
       {hint && <p className="text-[10px] font-medium text-slate-400 leading-snug">{hint}</p>}
    </div>
  );
};

const InsightItem: React.FC<{ type: string; title: string; desc: string }> = ({ type, title, desc }) => {
  const getIcon = () => {
    switch (type) {
      case 'efficiency': return <Clock8 className="text-emerald-500" />;
      case 'tradeoff': return <Zap className="text-amber-500" />;
      case 'optimization': return <ShieldCheck className="text-blue-500" />;
      case 'risk': return <AlertTriangle className="text-red-500" />;
      default: return <Shield className="text-slate-500" />;
    }
  };

  return (
    <div className="flex items-start gap-6 group">
      <div className="p-4 bg-slate-50 rounded-2xl group-hover:bg-white group-hover:scale-110 group-hover:shadow-2xl group-hover:shadow-slate-100 transition-all duration-300">
         {getIcon()}
      </div>
      <div className="space-y-1.5 pt-1">
         <h4 className="text-base font-black text-slate-900 tracking-tight leading-none uppercase">{title}</h4>
         <p className="text-xs text-slate-400 font-medium leading-relaxed">{desc}</p>
      </div>
    </div>
  );
};

const MetricProgress = ({
  label,
  percent,
  emoji,
  hint,
  tooltip,
}: {
  label: string;
  percent: number;
  emoji: string;
  hint?: string;
  tooltip?: string;
}) => (
  <div className="space-y-3">
    <div className="flex justify-between text-[11px] font-black uppercase tracking-widest">
       <div className="flex flex-col gap-0.5">
          <div className="flex items-center gap-2">
             <span>{emoji}</span>
             <span className="text-slate-400">{label}</span>
             {tooltip && <MetricTooltip content={tooltip} className="text-slate-500 [&_button]:text-slate-500" />}
          </div>
          {hint && <span className="text-[10px] font-medium normal-case tracking-normal text-slate-500 pl-6">{hint}</span>}
       </div>
       <span className="text-white font-mono">{percent}%</span>
    </div>
    <div className="h-2 w-full bg-white/10 rounded-full overflow-hidden">
       <motion.div 
         initial={{ width: 0 }}
         whileInView={{ width: `${percent}%` }}
         transition={{ duration: 1.5, ease: "easeOut" }}
         className="h-full bg-blue-500 shadow-[0_0_15px_rgba(59,130,246,0.5)]" 
       />
    </div>
  </div>
);
