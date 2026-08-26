import React, { useState, useEffect, useCallback } from 'react';
import { motion, AnimatePresence } from 'motion/react';
import {
  Server,
  Activity,
  RefreshCw,
  CheckCircle2,
  AlertCircle,
  Loader2,
  Cpu,
  Database,
  Network,
  Zap,
  Clock,
  Terminal,
  ShieldCheck,
  Radio,
  Play
} from 'lucide-react';

interface ServiceCheck {
  id: string;
  name: string;
  port: number;
  description: string;
  status: 'online' | 'offline' | 'starting' | 'degraded';
  latencyMs: number | null;
  error?: string | null;
  details?: any;
}

interface HealthApiResponse {
  overallStatus: 'all-online' | 'partial' | 'all-offline';
  timestamp: string;
  services: ServiceCheck[];
}

const SERVICE_ICONS: Record<string, React.ReactNode> = {
  'api-gateway': <Network className="w-6 h-6 text-blue-500" />,
  'data-service': <Database className="w-6 h-6 text-indigo-500" />,
  'forecasting-service': <Cpu className="w-6 h-6 text-purple-500" />,
  'routing-service': <Zap className="w-6 h-6 text-amber-500" />,
};

const SERVICE_COMMANDS: Record<string, string> = {
  'api-gateway': 'uvicorn services.api_gateway.main:app --port 8000',
  'data-service': 'uvicorn services.data_service.main:app --port 8001',
  'forecasting-service': 'uvicorn services.forecasting_service.main:app --port 8002',
  'routing-service': 'uvicorn services.routing_service.main:app --port 8003',
};

export const ServiceStatus = () => {
  const [data, setData] = useState<HealthApiResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [autoRefresh, setAutoRefresh] = useState(true);
  const [lastChecked, setLastChecked] = useState<Date | null>(null);
  const [refreshCountdown, setRefreshCountdown] = useState(3);

  const fetchHealth = useCallback(async () => {
    try {
      const res = await fetch('/api/health', { cache: 'no-store' });
      const json = await res.json();
      if (json && json.success) {
        setData(json.data);
      }
    } catch (err) {
      console.error('Failed to fetch health status:', err);
    } finally {
      setLoading(false);
      setLastChecked(new Date());
      setRefreshCountdown(3);
    }
  }, []);

  useEffect(() => {
    fetchHealth();
  }, [fetchHealth]);

  // Auto-refresh countdown & polling
  useEffect(() => {
    if (!autoRefresh) return;

    const interval = setInterval(() => {
      setRefreshCountdown((prev) => {
        if (prev <= 1) {
          fetchHealth();
          return 3;
        }
        return prev - 1;
      });
    }, 1000);

    return () => clearInterval(interval);
  }, [autoRefresh, fetchHealth]);

  const onlineCount = data?.services.filter((s) => s.status === 'online').length || 0;
  const totalServices = data?.services.length || 4;
  const isFullyReady = onlineCount === totalServices;

  return (
    <div className="max-w-6xl mx-auto px-6 py-8 space-y-8">
      {/* Header Banner */}
      <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-4 bg-white p-6 rounded-2xl border border-slate-200 shadow-xs">
        <div className="space-y-1">
          <div className="flex items-center gap-3">
            <div className="p-2.5 bg-blue-50 text-blue-600 rounded-xl">
              <Server className="w-6 h-6" />
            </div>
            <div>
              <h1 className="text-2xl font-bold text-slate-900 tracking-tight">Microservices Live Monitor</h1>
              <p className="text-sm text-slate-500">Real-time startup status & connection health across all 4 backend servers</p>
            </div>
          </div>
        </div>

        <div className="flex items-center gap-3 self-start md:self-auto">
          {/* Auto Refresh Toggle */}
          <button
            onClick={() => setAutoRefresh(!autoRefresh)}
            className={`flex items-center gap-2 px-3.5 py-2 rounded-xl text-xs font-semibold transition-all ${
              autoRefresh
                ? 'bg-emerald-50 text-emerald-700 border border-emerald-200 hover:bg-emerald-100'
                : 'bg-slate-100 text-slate-600 border border-slate-200 hover:bg-slate-200'
            }`}
          >
            <Radio className={`w-3.5 h-3.5 ${autoRefresh ? 'text-emerald-500 animate-pulse' : 'text-slate-400'}`} />
            {autoRefresh ? `Auto-Polling (${refreshCountdown}s)` : 'Polling Paused'}
          </button>

          {/* Manual Refresh Button */}
          <button
            onClick={() => {
              setLoading(true);
              fetchHealth();
            }}
            disabled={loading}
            className="flex items-center gap-2 px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white rounded-xl text-xs font-semibold shadow-xs transition-colors disabled:opacity-50"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
            <span>Check Now</span>
          </button>
        </div>
      </div>

      {/* Global Readiness State Card */}
      <motion.div
        initial={{ opacity: 0, y: 10 }}
        animate={{ opacity: 1, y: 0 }}
        className={`p-6 rounded-2xl border transition-all ${
          isFullyReady
            ? 'bg-gradient-to-r from-emerald-500/10 via-emerald-500/5 to-transparent border-emerald-200'
            : onlineCount > 0
            ? 'bg-gradient-to-r from-amber-500/10 via-amber-500/5 to-transparent border-amber-200'
            : 'bg-gradient-to-r from-rose-500/10 via-rose-500/5 to-transparent border-rose-200'
        }`}
      >
        <div className="flex flex-col md:flex-row items-start md:items-center justify-between gap-4">
          <div className="flex items-center gap-4">
            <div
              className={`w-12 h-12 rounded-2xl flex items-center justify-center ${
                isFullyReady
                  ? 'bg-emerald-500 text-white shadow-lg shadow-emerald-500/20'
                  : onlineCount > 0
                  ? 'bg-amber-500 text-white shadow-lg shadow-amber-500/20'
                  : 'bg-rose-500 text-white shadow-lg shadow-rose-500/20'
              }`}
            >
              {isFullyReady ? (
                <ShieldCheck className="w-6 h-6" />
              ) : onlineCount > 0 ? (
                <Loader2 className="w-6 h-6 animate-spin" />
              ) : (
                <AlertCircle className="w-6 h-6" />
              )}
            </div>

            <div>
              <div className="flex items-center gap-2">
                <h3 className="text-lg font-bold text-slate-900">
                  {isFullyReady
                    ? 'All Services Online & Ready'
                    : onlineCount > 0
                    ? `Starting Up (${onlineCount}/${totalServices} Services Ready)`
                    : 'All Services Offline / Starting'}
                </h3>
                <span
                  className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-semibold ${
                    isFullyReady
                      ? 'bg-emerald-100 text-emerald-800'
                      : onlineCount > 0
                      ? 'bg-amber-100 text-amber-800'
                      : 'bg-rose-100 text-rose-800'
                  }`}
                >
                  {isFullyReady ? 'READY FOR ROUTING' : 'WAITING FOR SERVICES'}
                </span>
              </div>
              <p className="text-sm text-slate-600 mt-1">
                {isFullyReady
                  ? 'The backend is fully operational. Route calculations and ML forecasts will respond instantly.'
                  : 'Please wait a few moments while uvicorn finishes loading ML models, datasets, and network graphs.'}
              </p>
            </div>
          </div>

          <div className="text-xs text-slate-500 flex items-center gap-2 bg-white/80 px-3 py-1.5 rounded-lg border border-slate-200/60">
            <Clock className="w-3.5 h-3.5 text-slate-400" />
            <span>Last checked: {lastChecked ? lastChecked.toLocaleTimeString() : 'Checking...'}</span>
          </div>
        </div>
      </motion.div>

      {/* Grid of 4 Microservices */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        {(data?.services || [
          { id: 'api-gateway', name: 'API Gateway', port: 8000, description: 'Main reverse proxy & microservices coordinator', status: 'starting', latencyMs: null },
          { id: 'data-service', name: 'Data Service', port: 8001, description: 'Station catalog, geospatial queries & connector database', status: 'starting', latencyMs: null },
          { id: 'forecasting-service', name: 'Forecasting Service', port: 8002, description: 'ML queue, wait time & charging demand forecasting', status: 'starting', latencyMs: null },
          { id: 'routing-service', name: 'Routing Service', port: 8003, description: 'Multi-criteria Dijkstra, OSRM & battery consumption engine', status: 'starting', latencyMs: null },
        ]).map((service, index) => {
          const isOnline = service.status === 'online';
          const isDegraded = service.status === 'degraded';
          const isStarting = service.status === 'starting';

          return (
            <motion.div
              key={service.id}
              initial={{ opacity: 0, y: 15 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: index * 0.08 }}
              className={`bg-white rounded-2xl border p-6 flex flex-col justify-between transition-all duration-300 ${
                isOnline
                  ? 'border-slate-200/80 shadow-xs hover:border-emerald-300'
                  : isDegraded
                  ? 'border-amber-200 shadow-xs bg-amber-50/20'
                  : 'border-slate-200 shadow-xs bg-slate-50/40'
              }`}
            >
              {/* Top Row: Icon, Title, Status Badge */}
              <div className="space-y-4">
                <div className="flex items-start justify-between">
                  <div className="flex items-center gap-3">
                    <div className="p-3 bg-slate-50 rounded-xl border border-slate-100">
                      {SERVICE_ICONS[service.id] || <Activity className="w-6 h-6 text-slate-500" />}
                    </div>
                    <div>
                      <div className="flex items-center gap-2">
                        <h4 className="font-bold text-slate-900">{service.name}</h4>
                        <span className="font-mono text-xs px-2 py-0.5 rounded bg-slate-100 text-slate-600 font-semibold border border-slate-200">
                          Port {service.port}
                        </span>
                      </div>
                      <p className="text-xs text-slate-500 mt-0.5">{service.description}</p>
                    </div>
                  </div>

                  {/* Status Indicator */}
                  <div>
                    {isOnline ? (
                      <div className="flex items-center gap-1.5 px-3 py-1 bg-emerald-50 border border-emerald-200 rounded-full text-xs font-semibold text-emerald-700">
                        <span className="relative flex h-2 w-2">
                          <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-emerald-400 opacity-75"></span>
                          <span className="relative inline-flex rounded-full h-2 w-2 bg-emerald-500"></span>
                        </span>
                        <span>Online</span>
                      </div>
                    ) : isDegraded ? (
                      <div className="flex items-center gap-1.5 px-3 py-1 bg-amber-50 border border-amber-200 rounded-full text-xs font-semibold text-amber-700">
                        <span className="h-2 w-2 rounded-full bg-amber-500"></span>
                        <span>Degraded</span>
                      </div>
                    ) : (
                      <div className="flex items-center gap-1.5 px-3 py-1 bg-blue-50 border border-blue-200 rounded-full text-xs font-semibold text-blue-700">
                        <Loader2 className="w-3.5 h-3.5 animate-spin text-blue-600" />
                        <span>Starting...</span>
                      </div>
                    )}
                  </div>
                </div>

                {/* Technical details box */}
                <div className="bg-slate-50 rounded-xl p-3 border border-slate-100 text-xs space-y-1.5 font-mono">
                  <div className="flex items-center justify-between text-slate-600">
                    <span className="text-slate-400">Endpoint:</span>
                    <span>http://localhost:{service.port}/health</span>
                  </div>
                  <div className="flex items-center justify-between text-slate-600">
                    <span className="text-slate-400">Response Latency:</span>
                    <span className={service.latencyMs !== null ? 'text-emerald-600 font-semibold' : 'text-slate-400'}>
                      {service.latencyMs !== null ? `${service.latencyMs} ms` : 'Waiting...'}
                    </span>
                  </div>
                  {service.details?.dependencies && (
                    <div className="pt-1 border-t border-slate-200/60 flex items-center justify-between">
                      <span className="text-slate-400">Dependencies:</span>
                      <div className="flex gap-1.5">
                        {Object.entries(service.details.dependencies).map(([dep, status]) => (
                          <span
                            key={dep}
                            className={`px-1.5 py-0.5 rounded text-[10px] uppercase font-bold ${
                              status === 'ok'
                                ? 'bg-emerald-100 text-emerald-700'
                                : 'bg-rose-100 text-rose-700'
                            }`}
                          >
                            {dep.replace('-service', '')}: {String(status)}
                          </span>
                        ))}
                      </div>
                    </div>
                  )}
                  {service.error && (
                    <div className="text-rose-600 pt-1 border-t border-rose-100 text-[11px]">
                      {service.error}
                    </div>
                  )}
                </div>
              </div>

              {/* Bottom command reminder */}
              <div className="mt-4 pt-3 border-t border-slate-100 flex items-center justify-between text-[11px] text-slate-400">
                <span className="truncate">CLI: <code className="text-slate-600">{SERVICE_COMMANDS[service.id]}</code></span>
              </div>
            </motion.div>
          );
        })}
      </div>

      {/* Troubleshooting & Guide Footer */}
      <div className="bg-slate-900 text-slate-200 rounded-2xl p-6 shadow-md space-y-4">
        <div className="flex items-center gap-3">
          <Terminal className="w-5 h-5 text-blue-400" />
          <h4 className="font-bold text-white text-sm">How Service Startup Works</h4>
        </div>
        <p className="text-xs text-slate-300 leading-relaxed">
          When you execute <code className="text-blue-300 font-mono bg-slate-800 px-1.5 py-0.5 rounded">npm run dev:all</code>, all 4 Python uvicorn servers and the Next.js server start together. Keep this monitor page open if you are testing or experiencing route loading issues: as soon as all 4 cards show green <span className="text-emerald-400 font-semibold">Online</span>, your trip planner is 100% ready to compute instant routes and forecasts.
        </p>
      </div>
    </div>
  );
};
