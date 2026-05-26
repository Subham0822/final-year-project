import React from 'react';
import { NavLink } from 'react-router-dom';
import { motion } from 'motion/react';
import { 
  Home, 
  Map as MapIcon, 
  LayoutDashboard,
  Zap,
  HelpCircle
} from 'lucide-react';

export const Sidebar = () => {
  return (
    <aside className="fixed top-0 left-0 bottom-0 w-72 bg-slate-900 text-white flex flex-col z-50 border-r border-white/5">
      <div className="p-8 pb-10 flex items-center gap-3">
        <div className="p-2.5 bg-blue-600 rounded-xl shadow-xl shadow-blue-500/30 text-white">
          <Zap size={22} fill="currentColor" />
        </div>
        <span className="text-2xl font-display font-black tracking-tighter uppercase italic">VoltWay</span>
      </div>

      <div className="flex-1 px-4 space-y-2">
        <div className="px-5 mb-4">
           <span className="text-[10px] font-black text-slate-500 uppercase tracking-[0.2em]">Core Systems</span>
        </div>
        <SidebarItem to="/" icon={<Home size={20} />} label="Planner" />
        <SidebarItem to="/results" icon={<MapIcon size={20} />} label="Optimizer" />
        <SidebarItem to="/analysis" icon={<LayoutDashboard size={20} />} label="Intelligence" />
      </div>

      <div className="p-6 mt-auto">
        <div className="bg-gradient-to-br from-white/5 to-white/[0.02] rounded-[2.5rem] p-6 border border-white/5 space-y-4 shadow-2xl">
           <div className="flex items-center gap-3">
              <div className="p-2 bg-blue-500/20 rounded-lg text-blue-400">
                 <Zap size={14} fill="currentColor" />
              </div>
              <span className="text-[10px] font-black text-slate-400 uppercase tracking-widest leading-none">Global Efficiency</span>
           </div>
           <div className="space-y-3">
              <div className="flex justify-between items-end">
                 <div className="flex flex-col">
                    <span className="text-2xl font-display font-black text-white">98.2<span className="text-xs text-slate-500 ml-1">%</span></span>
                 </div>
                 <span className="text-[9px] font-black text-emerald-400 uppercase tracking-widest bg-emerald-500/10 px-2 py-1 rounded-md">+2.4%</span>
              </div>
              <div className="h-1.5 w-full bg-white/5 rounded-full overflow-hidden">
                 <motion.div 
                  initial={{ width: 0 }}
                  animate={{ width: "98%" }}
                  transition={{ duration: 1.5, ease: "easeOut" }}
                  className="h-full bg-blue-500" 
                 />
              </div>
           </div>
        </div>
      </div>

      <div className="px-4 pb-8">
        <SidebarItem to="/help" icon={<HelpCircle size={20} />} label="Support Center" />
      </div>
    </aside>
  );
};

const SidebarItem = ({ to, icon, label }: { to: string; icon: React.ReactNode; label: string }) => (
  <NavLink
    to={to}
    className={({ isActive }) => `
      flex items-center gap-4 px-5 py-4 rounded-2xl font-bold text-sm transition-all
      ${isActive
        ? 'bg-blue-600 text-white shadow-xl shadow-blue-500/20' 
        : 'text-slate-400 hover:text-white hover:bg-white/5'}
    `}
  >
    {icon}
    <span>{label}</span>
  </NavLink>
);
