import React from 'react';
import { NavLink } from 'react-router-dom';
import { Navigation, Home, Map as MapIcon, BarChart3, Settings } from 'lucide-react';

export const Navbar = () => {
  return (
    <nav className="fixed top-0 left-0 right-0 h-20 bg-white/80 backdrop-blur-xl border-b border-slate-100 z-50 flex items-center justify-between px-8 md:px-12">
      <div className="flex items-center gap-3">
        <div className="p-2.5 bg-blue-600 rounded-2xl text-white shadow-lg shadow-blue-200">
          <Navigation size={22} strokeWidth={2.5} />
        </div>
        <h1 className="text-xl font-black tracking-tight text-slate-900 uppercase">VoltPath AI</h1>
      </div>

      <div className="hidden md:flex items-center gap-2">
        <NavItem to="/" icon={<Home size={18} />} label="Planner" />
        <NavItem to="/results" icon={<MapIcon size={18} />} label="Map" />
        <NavItem to="/analysis" icon={<BarChart3 size={18} />} label="Analysis" />
      </div>

      <div className="flex items-center gap-3">
        <button className="p-3 hover:bg-slate-50 rounded-2xl transition-colors text-slate-400 hover:text-slate-900">
          <Settings size={20} />
        </button>
        <div className="w-10 h-10 rounded-2xl bg-slate-100 flex items-center justify-center text-slate-500 font-bold border border-slate-200">
          JD
        </div>
      </div>
    </nav>
  );
};

const NavItem = ({ to, icon, label }: { to: string; icon: React.ReactNode; label: string }) => (
  <NavLink
    to={to}
    className={({ isActive }) => `
      flex items-center gap-2 px-5 py-2.5 rounded-2xl font-bold text-sm transition-all
      ${isActive ? 'bg-slate-900 text-white shadow-xl shadow-slate-200' : 'text-slate-400 hover:text-slate-900 hover:bg-slate-50'}
    `}
  >
    {icon}
    <span>{label}</span>
  </NavLink>
);
