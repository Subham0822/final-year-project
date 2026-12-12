'use client';

import React from 'react';
import { MotionConfig } from 'motion/react';
import { LaunchDrive } from './components/LaunchDrive';
import { BrowserRouter as Router, Routes, Route, Navigate, useLocation } from 'react-router-dom';
import { TripProvider } from './context/TripContext';
import { Sidebar } from './components/Sidebar';
import { Home } from './pages/Home';
import { Results } from './pages/Results';
import { RouteDetails } from './pages/RouteDetails';
import { Analysis } from './pages/Analysis';
import { ServiceStatus } from './pages/ServiceStatus';

import { OutcomeAnalytics } from './pages/OutcomeAnalytics';
import { LocaleProvider, LanguageSelect } from './context/LocaleContext';
import { Login } from './pages/Login';

const Header = ({ onSignOut }: { onSignOut: () => void }) => {
  const headerRef = React.useRef<HTMLElement>(null);
  React.useEffect(() => {
    const header=headerRef.current;
    if(!header) return;
    const observer=new ResizeObserver(()=>document.documentElement.style.setProperty('--vp-header-height',`${header.getBoundingClientRect().height}px`));
    observer.observe(header);
    return ()=>observer.disconnect();
  }, []);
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
    <header ref={headerRef} className="vp-header">
      <span>{getPageTitle()}</span>
      <div className="vp-header-actions"><LanguageSelect /><button type="button" className="vp-sign-out" onClick={onSignOut}>Sign out</button></div>
    </header>
  );
};

const AnimatedRoutes = () => {
  const location = useLocation();
  const pageRef = React.useRef<HTMLDivElement>(null);
  const previousPath = React.useRef(location.pathname);
  React.useEffect(() => {
    if (previousPath.current === location.pathname) return;
    previousPath.current = location.pathname;
    const heading = pageRef.current?.querySelector('h1');
    if (heading) {
      heading.tabIndex = -1;
      heading.focus({ preventScroll: true });
    }
    window.scrollTo({ top: 0, behavior: 'instant' });
  }, [location.pathname]);

  return (
    <div
      ref={pageRef}
      key={location.pathname}
      className="vp-page-transition min-h-[calc(100vh-4rem)]"
    >
      <Routes location={location}>
        <Route path="/" element={<Home />} />
        <Route path="/results" element={<Results />} />
        <Route path="/research" element={<Navigate to="/" replace />} />
        <Route path="/deep-routes" element={<Navigate to="/" replace />} />
        <Route path="/route/:id" element={<RouteDetails />} />
        <Route path="/outcomes" element={<OutcomeAnalytics />} />
        <Route path="/analysis" element={<Analysis />} />
        <Route path="/status" element={<ServiceStatus />} />
        <Route path="/services" element={<ServiceStatus />} />
        <Route path="/health" element={<ServiceStatus />} />
      </Routes>
    </div>
  );
};

export default function App() {
  const [entered, setEntered] = React.useState(() => {
    try { return sessionStorage.getItem('voltpath-entered') === 'yes'; } catch { return false; }
  });
  const enter = () => {
    try { sessionStorage.setItem('voltpath-entered', 'yes'); } catch { /* Session storage may be disabled. */ }
    setEntered(true);
  };
  const signOut = () => {
    try { sessionStorage.removeItem('voltpath-entered'); } catch { /* Storage may be disabled. */ }
    setEntered(false);
  };
  return (
    <MotionConfig reducedMotion="user">
    <LocaleProvider>
      <LaunchDrive />
      {entered ? <TripProvider>
        <Router>
          <div className="vp-shell">
            <Sidebar />
            <main className="vp-main">
              <Header onSignOut={signOut} />
              <div className="vp-content">
                <AnimatedRoutes />
              </div>
            </main>
          </div>
        </Router>
      </TripProvider> : <Login onSuccess={enter} />}
    </LocaleProvider>
    </MotionConfig>
  );
}
