import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { motion } from 'motion/react';
import { 
  Navigation, 
  MapPin, 
  Battery, 
  Zap, 
  ChevronRight, 
  History,
  Target,
  Route as RouteIcon,
  CircleCheck,
  TrendingUp
} from 'lucide-react';
import { useTrip } from '../context/TripContext';
import { CITY_LABELS } from '../lib/cities';
import { LoadingIndicator } from '../components/LoadingIndicator';
import { TripErrorState } from '../components/TripErrorState';
import { LOADING_MESSAGES } from '../lib/loadingMessages';

export const Home = () => {
  const navigate = useNavigate();
  const { 
    origin, setOrigin, 
    destination, setDestination, 
    vehicle, setVehicle,
    planTrip, 
    isLoading,
    loadingMessage,
    error,
    setError,
  } = useTrip();

  const destinationOptions = CITY_LABELS.filter((city) => city !== origin);

  const handlePlan = async () => {
    setError(null);
    try {
      const result = await planTrip();
      if (result.routes.length > 0 && result.selectedRouteId) {
        navigate('/results');
      }
    } catch {
      // Error message stored in TripContext
    }
  };

  return (
    <div className="min-h-full pb-20 px-10 max-w-7xl mx-auto space-y-16 pt-10">
      {/* Hero Section */}
      <div className="flex flex-col md:flex-row md:items-end justify-between gap-10">
        <div className="space-y-6 max-w-2xl">
          <div className="flex items-center gap-3">
            <div className="p-3 bg-blue-600 rounded-2xl text-white shadow-2xl shadow-blue-500/20">
               <RouteIcon size={24} />
            </div>
            <h1 className="text-[10px] font-black uppercase tracking-[0.4em] text-blue-600">Enterprise Mobility Planner</h1>
          </div>
          <h2 className="text-6xl font-display font-black text-slate-900 tracking-tighter leading-[0.95]">
            Strategic Route <br />
            <span className="text-slate-300">Optimization.</span>
          </h2>
          <p className="text-lg font-medium text-slate-500 leading-relaxed italic border-l-4 border-slate-100 pl-6">
            "Leveraging high-fidelity infrastructure telemetry to architect the perfect trajectory for your EV fleet."
          </p>
        </div>

        <div className="hidden lg:flex flex-col items-end gap-2 text-right">
           <span className="text-[10px] font-black text-slate-400 uppercase tracking-widest">System Load</span>
           <div className="flex items-center gap-4">
              <div className="flex flex-col">
                 <span className="text-2xl font-display font-black text-slate-900">4.1s</span>
                 <span className="text-[8px] font-black text-slate-400 uppercase tracking-widest">Avg Compute</span>
              </div>
              <div className="w-px h-8 bg-slate-100" />
              <div className="flex flex-col">
                 <span className="text-2xl font-display font-black text-slate-900">99.9<span className="text-xs ml-0.5">%</span></span>
                 <span className="text-[8px] font-black text-slate-400 uppercase tracking-widest">Uptime</span>
              </div>
           </div>
        </div>
      </div>

      {/* Main Grid */}
      <div className="grid lg:grid-cols-3 gap-12">
        {/* Planner Sidebar */}
        <div className="lg:col-span-2 space-y-8">
           <motion.div 
             initial={{ opacity: 0, y: 20 }}
             animate={{ opacity: isLoading ? 0.92 : 1, y: 0 }}
             transition={{ duration: 0.25 }}
             className={`p-12 rounded-[3.5rem] bg-white border border-slate-100 shadow-2xl shadow-slate-200/40 space-y-12 relative overflow-hidden group transition-opacity duration-300 ${isLoading ? 'pointer-events-none' : ''}`}
           >
              <div className="absolute top-0 right-0 p-8">
                 <div className="flex items-center gap-2">
                    <div className="w-2 h-2 rounded-full bg-emerald-500 animate-pulse-soft" />
                    <span className="text-[9px] font-black text-slate-400 uppercase tracking-widest leading-none">Simulation Engine Online</span>
                 </div>
              </div>

              <div className="space-y-2">
                 <h3 className="text-2xl font-display font-black tracking-tight text-slate-900 uppercase italic">Mission Parameters</h3>
                 <p className="text-xs font-bold text-slate-400 uppercase tracking-widest">Phase 1: Environment Initialization</p>
              </div>

              <div className="grid md:grid-cols-2 gap-16">
                 {/* Destination Selection */}
                 <div className="space-y-10">
                    <InputGroup label="Origin Point" icon={<MapPin size={18} />}>
                       <div className="relative group/select">
                          <select 
                            value={origin}
                            disabled={isLoading}
                            onChange={(e) => setOrigin(e.target.value)}
                            className="w-full bg-slate-50 border-2 border-slate-50 p-6 rounded-[2rem] text-sm font-black text-slate-900 outline-none focus:bg-white focus:border-blue-600 focus:ring-8 focus:ring-blue-100 transition-all appearance-none cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed"
                          >
                             {CITY_LABELS.map((city) => (
                               <option key={city} value={city}>{city}</option>
                             ))}
                          </select>
                          <div className="absolute right-6 top-1/2 -translate-y-1/2 pointer-events-none text-slate-300 group-hover/select:text-blue-600 transition-colors">
                             <ChevronRight size={20} className="rotate-90" />
                          </div>
                       </div>
                    </InputGroup>

                    <InputGroup label="Arrival Target" icon={<Target size={18} />}>
                       <div className="relative group/select">
                          <select 
                            value={destination}
                            disabled={isLoading}
                            onChange={(e) => setDestination(e.target.value)}
                            className="w-full bg-slate-50 border-2 border-slate-50 p-6 rounded-[2rem] text-sm font-black text-slate-900 outline-none focus:bg-white focus:border-blue-600 focus:ring-8 focus:ring-blue-100 transition-all appearance-none cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed"
                          >
                             {destinationOptions.map((city) => (
                               <option key={city} value={city}>{city}</option>
                             ))}
                          </select>
                          <div className="absolute right-6 top-1/2 -translate-y-1/2 pointer-events-none text-slate-300 group-hover/select:text-blue-600 transition-colors">
                             <ChevronRight size={20} className="rotate-90" />
                          </div>
                       </div>
                    </InputGroup>
                 </div>

                 {/* Configuration */}
                 <div className="space-y-10">
                    <InputGroup label="Current SoC State" icon={<Battery size={18} />}>
                       <div className="space-y-6 bg-slate-50/50 p-8 rounded-[2rem] border border-slate-100">
                          <input 
                            type="range"
                            min="5" max="100"
                            disabled={isLoading}
                            value={vehicle.currentSoC}
                            onChange={(e) => setVehicle({...vehicle, currentSoC: parseInt(e.target.value)})}
                            className="w-full h-2 bg-slate-200 rounded-full appearance-none cursor-pointer accent-blue-600 hover:accent-slate-900 transition-all disabled:opacity-50"
                          />
                          <div className="flex justify-between items-end">
                             <span className="text-[9px] font-black text-slate-400 uppercase tracking-widest">Available Reserve</span>
                             <div className="flex items-baseline gap-1">
                                <span className="text-3xl font-display font-black text-blue-600">{vehicle.currentSoC}</span>
                                <span className="text-xs font-black text-slate-400">%</span>
                             </div>
                          </div>
                       </div>
                    </InputGroup>

                    <InputGroup label="Node Compatibility" icon={<Zap size={18} />}>
                        <div className="grid grid-cols-2 gap-4">
                           {[150, 200, 250, 350].map(p => (
                             <button 
                              key={p}
                              type="button"
                              disabled={isLoading}
                              onClick={() => setVehicle({...vehicle, maxChargingPowerKw: p})}
                              className={`p-5 rounded-2xl text-[10px] font-black uppercase tracking-widest border-2 transition-all disabled:opacity-50 disabled:cursor-not-allowed ${
                                vehicle.maxChargingPowerKw === p 
                                  ? 'bg-slate-900 text-white border-slate-900 shadow-2xl shadow-slate-200 scale-[1.05]' 
                                  : 'bg-white text-slate-400 border-slate-100 hover:border-slate-300'
                              }`}
                             >
                                {p} kW Peak
                             </button>
                           ))}
                        </div>
                    </InputGroup>
                 </div>
              </div>

              <div className="pt-10 border-t border-slate-100">
                 <button 
                  type="button"
                  disabled={isLoading}
                  onClick={handlePlan}
                  className="w-full h-28 bg-blue-600 hover:bg-slate-900 text-white rounded-[2.5rem] flex items-center justify-center gap-6 transition-all shadow-[0_20px_50px_-20px_rgba(37,99,235,0.6)] group relative overflow-hidden disabled:opacity-70 disabled:cursor-not-allowed disabled:hover:bg-blue-600"
                 >
                    {isLoading ? (
                      <LoadingIndicator
                        message={loadingMessage || LOADING_MESSAGES.ROUTE}
                        size="md"
                        variant="inverse"
                      />
                    ) : (
                      <>
                        <span className="text-2xl font-display font-black uppercase tracking-[0.2em] leading-none">Compute Optimal Paths</span>
                        <div className="p-3 bg-white/10 rounded-xl group-hover:bg-white group-hover:text-slate-900 transition-all">
                           <ChevronRight size={28} strokeWidth={3} />
                        </div>
                      </>
                    )}
                 </button>
                 {error && !isLoading && (
                   <motion.div
                     initial={{ opacity: 0, y: 6 }}
                     animate={{ opacity: 1, y: 0 }}
                     className="mt-6 rounded-2xl border border-red-100 bg-red-50 px-6 py-4"
                     role="alert"
                   >
                     <p className="text-[11px] font-bold uppercase tracking-widest text-red-600">
                       {error}
                     </p>
                   </motion.div>
                 )}
              </div>
           </motion.div>
        </div>

        {/* Feature Highlights */}
        <div className="space-y-8">
           <HighlightCard 
            icon={<Target size={22} />}
            title="Precision Telemetry"
            desc="Every stop is validated against 5-min update cycles for maximum reliability."
            color="emerald"
           />
           <HighlightCard 
            icon={<TrendingUp size={22} />}
            title="AI Routing"
            desc="Our algorithms prioritize health of battery segments alongside travel speed."
            color="amber"
           />
           <div className="p-10 rounded-[3rem] bg-slate-900 text-white space-y-6">
              <div className="flex items-center gap-3">
                 <CircleCheck size={18} className="text-blue-400" />
                 <span className="text-[10px] font-black uppercase tracking-widest">Network Health</span>
              </div>
              <p className="text-xs font-bold text-slate-400 leading-relaxed italic">
                "System is currently tracking 14,000 active charging sessions across the India-North corridor."
              </p>
              <div className="flex -space-x-3 overflow-hidden">
                 {[1,2,3,4].map(i => (
                   <div key={i} className="inline-block h-8 w-8 rounded-full ring-2 ring-slate-900 bg-slate-800 flex items-center justify-center text-[10px] font-black text-slate-500 uppercase">
                      {i}
                   </div>
                 ))}
                 <div className="flex items-center justify-center h-8 px-3 rounded-full ring-2 ring-slate-900 bg-blue-600 text-[10px] font-black text-white">
                    +1.2K
                 </div>
              </div>
           </div>
        </div>
      </div>
    </div>
  );
};

const InputGroup = ({ label, icon, children }: { label: string; icon: React.ReactNode; children: React.ReactNode }) => (
  <div className="space-y-4">
    <div className="flex items-center gap-3 text-slate-400">
      {icon}
      <label className="text-[10px] font-black uppercase tracking-widest">{label}</label>
    </div>
    {children}
  </div>
);

const HighlightCard = ({ icon, title, desc, color }: { icon: React.ReactNode; title: string; desc: string; color: string }) => (
  <div className="p-10 rounded-[3rem] bg-white border border-slate-50 shadow-2xl shadow-slate-100 space-y-6 hover:shadow-blue-500/5 transition-all">
    <div className={`w-14 h-14 rounded-2xl bg-slate-50 flex items-center justify-center ${color === 'emerald' ? 'text-emerald-500' : 'text-amber-500'}`}>
      {icon}
    </div>
    <div className="space-y-2">
      <h4 className="text-xl font-black tracking-tight text-slate-900 uppercase">{title}</h4>
      <p className="text-sm font-medium text-slate-400 leading-relaxed">{desc}</p>
    </div>
  </div>
);
