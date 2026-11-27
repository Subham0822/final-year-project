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
import { ServiceStatus } from './pages/ServiceStatus';

import { OutcomeAnalytics } from './pages/OutcomeAnalytics';

const Header = () => {
  const location = useLocation();
  const getPageTitle = () => {
    const path = location.pathname;
    if (path === '/') return 'Trip Planner';
    if (path === '/results') return 'Route Options';
    if (path.startsWith('/route/')) return 'Route Details';
    if (path === '/outcomes') return 'Trip Outcomes';
    if (path === '/analysis') return 'Trip Insights';
    if (path === '/status' || path === '/services' || path === '/health') return 'Service Health & Startup Monitor';
    return 'Dashboard';
  };

  return (
    <header className="fixed top-0 right-0 left-72 h-16 bg-white/90 backdrop-blur-sm border-b border-slate-200 z-40 flex items-center justify-between px-8">
      <div className="flex items-center gap-3">
        <h2 className="text-lg font-display font-bold text-slate-900">
          {getPageTitle()}
        </h2>
      </div>
      <div className="flex items-center gap-3">
        <div className="flex items-center gap-2 px-3 py-1 bg-slate-50 border border-slate-200 rounded-lg text-xs font-medium text-slate-600">
          <div className="w-2 h-2 rounded-full bg-emerald-500" />
          <span>Connected</span>
        </div>
      </div>
    </header>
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
        className="min-h-[calc(100vh-4rem)]"
      >
        <Routes location={location}>
          <Route path="/" element={<Home />} />
          <Route path="/results" element={<Results />} />
          <Route path="/route/:id" element={<RouteDetails />} />
          <Route path="/outcomes" element={<OutcomeAnalytics />} />
          <Route path="/analysis" element={<Analysis />} />
          <Route path="/status" element={<ServiceStatus />} />
          <Route path="/services" element={<ServiceStatus />} />
          <Route path="/health" element={<ServiceStatus />} />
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
            <div className="relative pt-16 h-full overflow-y-auto">
              <AnimatedRoutes />
            </div>
          </main>
        </div>
      </Router>
    </TripProvider>
  );
}
