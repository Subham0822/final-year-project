'use client';

import React from 'react';
import { BrowserRouter as Router, Routes, Route, useLocation } from 'react-router-dom';
import { AnimatePresence, motion } from 'motion/react';
import { Zap } from 'lucide-react';
import { TripProvider } from './context/TripContext';
import { Sidebar } from './components/Sidebar';
import { Home } from './pages/Home';
import { Results } from './pages/Results';
import { RouteDetails } from './pages/RouteDetails';
import { Analysis } from './pages/Analysis';

const Header = () => {
  const location = useLocation();
  const getPageTitle = () => {
    const path = location.pathname;
    if (path === '/') return 'Mission Planner';
    if (path === '/results') return 'Optimized Trajectories';
    if (path.startsWith('/route/')) return 'Technical Route Profile';
    if (path === '/analysis') return 'Strategic Intelligence';
    return 'Dashboard';
  };

  return (
    <div className="fixed top-0 right-0 left-72 h-20 bg-white/70 backdrop-blur-xl border-b border-slate-100 z-40 flex items-center justify-between px-10">
      <div className="flex items-center gap-6">
        <h2 className="text-sm font-display font-black uppercase tracking-[0.2em] text-slate-900 border-r border-slate-100 pr-6 mr-6 hidden md:block">
          {getPageTitle()}
        </h2>
        <div className="flex items-center gap-3">
          <div className="w-2 h-2 rounded-full bg-emerald-500 animate-pulse-soft" />
          <span className="text-[10px] font-black text-slate-400 uppercase tracking-widest">Neural Link Operational</span>
        </div>
      </div>
      <div className="flex items-center gap-8">
        <div className="hidden lg:flex flex-col items-end">
          <span className="text-[10px] font-black text-slate-900 uppercase tracking-widest leading-none mb-1">Fleet Commander Mode</span>
          <span className="text-[9px] font-bold text-slate-400 uppercase tracking-widest">Precision Tier v4.12</span>
        </div>
        <div className="w-12 h-12 rounded-[1.25rem] bg-blue-600 text-white flex items-center justify-center font-black text-sm shadow-xl shadow-blue-500/20 hover:scale-110 active:scale-95 transition-all cursor-pointer">
          <Zap size={20} fill="currentColor" />
        </div>
      </div>
    </div>
  );
};

const AnimatedRoutes = () => {
  const location = useLocation();

  return (
    <AnimatePresence mode="wait">
      <motion.div
        key={location.pathname}
        initial={{ opacity: 0 }}
        animate={{ opacity: 1 }}
        exit={{ opacity: 0 }}
        transition={{ duration: 0.22, ease: 'easeOut' }}
        className="min-h-[calc(100vh-5rem)]"
      >
        <Routes location={location}>
          <Route path="/" element={<Home />} />
          <Route path="/results" element={<Results />} />
          <Route path="/route/:id" element={<RouteDetails />} />
          <Route path="/analysis" element={<Analysis />} />
        </Routes>
      </motion.div>
    </AnimatePresence>
  );
};

export default function App() {
  return (
    <TripProvider>
      <Router>
        <div className="flex min-h-screen bg-slate-50 font-sans text-slate-900 selection:bg-blue-100 selection:text-blue-900">
          <Sidebar />
          <main className="flex-1 ml-72">
            <Header />
            <div className="relative pt-20 h-full overflow-y-auto">
              <AnimatedRoutes />
            </div>
          </main>
        </div>
      </Router>
    </TripProvider>
  );
}
