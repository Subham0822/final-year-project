import React from 'react';
import { NavLink } from 'react-router-dom';
import { 
  Navigation, 
  Map as MapIcon, 
  BarChart3,
  Zap,
  HelpCircle,
  ShieldCheck
} from 'lucide-react';

export const Sidebar = () => {
  return (
    <aside className="fixed top-0 left-0 bottom-0 w-72 bg-slate-900 text-white flex flex-col z-50 border-r border-slate-800/80">
      {/* Brand Header */}
      <div className="p-6 pb-8 flex items-center gap-3 border-b border-slate-800/60">
        <div className="p-2.5 bg-blue-600 rounded-xl text-white shadow-md shadow-blue-500/20">
          <Zap size={20} fill="currentColor" />
        </div>
        <div className="flex flex-col">
          <span className="text-xl font-display font-bold tracking-tight text-white">VoltWay</span>
          <span className="text-[11px] text-slate-400 font-medium">EV Route Planner</span>
        </div>
      </div>

      {/* Navigation Links */}
      <div className="flex-1 px-4 py-6 space-y-1.5 overflow-y-auto">
        <div className="px-3 pb-2">
          <span className="text-[11px] font-semibold text-slate-400 uppercase tracking-wider">Navigation</span>
        </div>
        <SidebarItem to="/" icon={<Navigation size={18} />} label="Trip Planner" />
        <SidebarItem to="/results" icon={<MapIcon size={18} />} label="Route Options" />
        <SidebarItem to="/analysis" icon={<BarChart3 size={18} />} label="Trip Insights" />
      </div>

      {/* Info Card */}
      <div className="p-4 mt-auto">
        <div className="rounded-2xl p-4 bg-slate-800/60 border border-slate-700/50 space-y-2.5">
          <div className="flex items-center gap-2 text-blue-400">
            <ShieldCheck size={16} />
            <span className="text-xs font-semibold text-slate-200">Trip Optimization</span>
          </div>
          <p className="text-[11px] text-slate-400 leading-relaxed">
            Optimized for fast-charging speeds, battery safety margins, and minimal wait times.
          </p>
        </div>
      </div>

      {/* Footer Support */}
      <div className="px-4 pb-6 pt-2 border-t border-slate-800/60">
        <SidebarItem to="/help" icon={<HelpCircle size={18} />} label="Help & Support" />
      </div>
    </aside>
  );
};

const SidebarItem = ({ to, icon, label }: { to: string; icon: React.ReactNode; label: string }) => (
  <NavLink
    to={to}
    className={({ isActive }) => `
      flex items-center gap-3.5 px-3.5 py-2.5 rounded-xl font-medium text-sm transition-colors
      ${isActive
        ? 'bg-blue-600 text-white font-semibold shadow-sm' 
        : 'text-slate-300 hover:text-white hover:bg-slate-800/70'}
    `}
  >
    <span className="shrink-0">{icon}</span>
    <span>{label}</span>
  </NavLink>
);

