import React from 'react';
import { useNavigate } from 'react-router-dom';
import { motion } from 'motion/react';
import { 
  MapPin, 
  Battery, 
  CalendarClock,
  Zap, 
  ChevronRight, 
  Navigation,
  ArrowRight,
  Info,
  CheckCircle2
} from 'lucide-react';
import { useTrip } from '../context/TripContext';
import { CitySearchInput } from '../components/CitySearchInput';
import { LoadingIndicator } from '../components/LoadingIndicator';
import { LOADING_MESSAGES } from '../lib/loadingMessages';

export const Home = () => {
  const navigate = useNavigate();
  const { 
    origin, setOrigin, 
    destination, setDestination, 
    departure, setDeparture,
    vehicle, setVehicle,
    planTrip, 
    isLoading,
    loadingMessage,
    error,
    setError,
  } = useTrip();



  const handlePlan = async () => {
    // Clear any previous error
    setError(null);

    // Validate origin and destination
    if (!origin || !destination) {
      setError("Please select both a starting location and destination.");
      return;
    }
    if (origin === destination) {
      setError("Origin and destination must be different.");
      return;
    }

    // Validate vehicle fields
    if (vehicle.batteryCapacityKwh <= 0) {
      setError("Battery capacity must be greater than 0.");
      return;
    }
    if (vehicle.efficiencyKmPerKwh <= 0) {
      setError("Efficiency must be greater than 0.");
      return;
    }
    if (vehicle.maxChargingPowerKw <= 0) {
      setError("Charging power must be greater than 0.");
      return;
    }

    // Validate starting SOC vs reserve SOC (reserveSoc is hardcoded to 10 in planTrip)
    if (vehicle.currentSoC <= 10) {
      setError("Starting battery level must be greater than the reserve level (10%).");
      return;
    }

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
    <div className="min-h-full pb-16 px-6 md:px-10 max-w-6xl mx-auto space-y-8 pt-8">
      {/* Main Heading */}
      <div className="space-y-2">
        <h1 className="text-3xl md:text-4xl font-display font-bold text-slate-900 tracking-tight">
          Plan Your EV Trip
        </h1>
        <p className="text-base text-slate-600 font-normal">
          Find an efficient route based on your battery and charging preferences.
        </p>
      </div>

      {/* Main Grid: Primary Planning Form + Compact Summary */}
      <div className="grid lg:grid-cols-3 gap-8 items-start">
        {/* Planner Form */}
        <div className="lg:col-span-2">
          <motion.div 
            initial={{ opacity: 0, y: 12 }}
            animate={{ opacity: isLoading ? 0.9 : 1, y: 0 }}
            transition={{ duration: 0.2 }}
            className={`p-6 md:p-8 rounded-2xl bg-white border border-slate-200 shadow-sm space-y-6 ${isLoading ? 'pointer-events-none' : ''}`}
          >
            <div className="pb-3 border-b border-slate-100">
              <h2 className="text-lg font-bold text-slate-900">Trip Details</h2>
            </div>

            <div className="grid md:grid-cols-2 gap-5">
              {/* Origin Selection */}
              <InputGroup label="Starting Location" icon={<MapPin size={16} />}>
                <CitySearchInput
                  value={origin}
                  onChange={setOrigin}
                  disabled={isLoading}
                  placeholder="Search starting city…"
                  exclude={[destination]}
                />
              </InputGroup>

              {/* Destination Selection */}
              <InputGroup label="Destination" icon={<Navigation size={16} />}>
                <CitySearchInput
                  value={destination}
                  onChange={setDestination}
                  disabled={isLoading}
                  placeholder="Search destination…"
                  exclude={[origin]}
                />
              </InputGroup>

              <InputGroup label="Departure (India time)" icon={<CalendarClock size={16} />} htmlFor="trip-departure">
                <input
                  id="trip-departure"
                  type="datetime-local"
                  value={departure}
                  disabled={isLoading}
                  onChange={(event) => setDeparture(event.target.value)}
                  aria-describedby="trip-departure-hint"
                  className="w-full min-w-0 rounded-xl border border-slate-200 bg-slate-50 px-3 py-2.5 text-sm text-slate-900"
                />
                <p id="trip-departure-hint" className="text-xs text-slate-500">Leave blank to use the current time.</p>
              </InputGroup>

              {/* Current Battery Level */}
              <InputGroup label="Current Battery Level" icon={<Battery size={16} />}>
                <div className="space-y-3 bg-slate-50 p-4 rounded-xl border border-slate-200/70">
                  <div className="flex justify-between items-center text-xs">
                    <span className="text-slate-600 font-medium">Battery Charge</span>
                    <span className="text-base font-bold text-blue-600">{vehicle.currentSoC}%</span>
                  </div>
                  <input 
                    type="range"
                    min="5" 
                    max="100"
                    disabled={isLoading}
                    value={vehicle.currentSoC}
                    onChange={(e) => setVehicle({...vehicle, currentSoC: parseInt(e.target.value)})}
                    className="w-full h-2 bg-slate-200 rounded-lg appearance-none cursor-pointer accent-blue-600 hover:accent-blue-700 transition-all disabled:opacity-50"
                  />
                  <div className="flex justify-between text-[11px] text-slate-400">
                    <span>5% (Low)</span>
                    <span>50%</span>
                    <span>100% (Full)</span>
                  </div>
                </div>
              </InputGroup>

              {/* Charging Power Preference */}
              <InputGroup label="Maximum Charging Speed" icon={<Zap size={16} />}>
                <div className="grid grid-cols-2 gap-2">
                  {[150, 200, 250, 350].map((power) => (
                    <button 
                      key={power}
                      type="button"
                      disabled={isLoading}
                      onClick={() => setVehicle({...vehicle, maxChargingPowerKw: power})}
                      className={`py-2.5 px-3 rounded-xl text-xs font-semibold border transition-all disabled:opacity-50 disabled:cursor-not-allowed ${
                        vehicle.maxChargingPowerKw === power 
                          ? 'bg-slate-900 text-white border-slate-900 shadow-xs' 
                          : 'bg-white text-slate-600 border-slate-200 hover:border-slate-300 hover:bg-slate-50'
                      }`}
                    >
                      {power} kW
                    </button>
                  ))}
                </div>
              </InputGroup>
            </div>

            {/* Find Routes Button */}
            <div className="pt-4 border-t border-slate-100">
              <button 
                type="button"
                disabled={isLoading}
                onClick={handlePlan}
                className="w-full h-14 bg-blue-600 hover:bg-blue-700 active:bg-blue-800 text-white font-bold text-base rounded-xl flex items-center justify-center gap-2.5 transition-all shadow-md hover:shadow-lg hover:shadow-blue-500/20 disabled:opacity-70 disabled:cursor-not-allowed cursor-pointer"
              >
                {isLoading ? (
                  <LoadingIndicator
                    message={loadingMessage || LOADING_MESSAGES.ROUTE}
                    size="md"
                    variant="inverse"
                  />
                ) : (
                  <>
                    <span className="tracking-wide">Find Routes</span>
                    <ArrowRight size={18} />
                  </>
                )}
              </button>
              {error && !isLoading && (
                <motion.div
                  initial={{ opacity: 0, y: 6 }}
                  animate={{ opacity: 1, y: 0 }}
                  className="mt-3 rounded-xl border border-red-100 bg-red-50 p-3"
                  role="alert"
                >
                  <p className="text-xs font-medium text-red-700">
                    {error}
                  </p>
                </motion.div>
              )}
            </div>
          </motion.div>
        </div>

        {/* Compact Right-Side Summary */}
        <div className="space-y-4">
          <div className="p-5 rounded-2xl bg-white border border-slate-200 shadow-sm space-y-4">
            <h3 className="text-sm font-bold text-slate-900 pb-2 border-b border-slate-100">
              Trip Overview
            </h3>

            <div className="space-y-3 text-xs">
              <div className="flex justify-between items-center text-slate-600">
                <span className="text-slate-500">Route</span>
                <span className="font-semibold text-slate-900">{origin} → {destination}</span>
              </div>
              <div className="flex justify-between items-center text-slate-600">
                <span className="text-slate-500">Starting Battery</span>
                <span className="font-semibold text-blue-600">{vehicle.currentSoC}%</span>
              </div>
              <div className="flex justify-between items-center text-slate-600">
                <span className="text-slate-500">Max Charger Speed</span>
                <span className="font-semibold text-slate-900">{vehicle.maxChargingPowerKw} kW</span>
              </div>
            </div>

            <div className="pt-2 border-t border-slate-100 text-[11px] text-slate-500 space-y-1.5 leading-relaxed">
              <div className="flex items-center gap-1.5 text-emerald-700">
                <CheckCircle2 size={13} className="text-emerald-600 shrink-0" />
                <span>Considers charging stops along highway corridors</span>
              </div>
              <div className="flex items-center gap-1.5 text-slate-600">
                <Info size={13} className="text-slate-400 shrink-0" />
                <span>Provides driving time, charging duration, and cost estimates</span>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};

const InputGroup = ({ label, icon, htmlFor, children }: { label: string; icon: React.ReactNode; htmlFor?: string; children: React.ReactNode }) => (
  <div className="space-y-1.5">
    <div className="flex items-center gap-1.5 text-slate-600">
      <span className="text-slate-400">{icon}</span>
      <label htmlFor={htmlFor} className="text-xs font-semibold text-slate-700">{label}</label>
    </div>
    {children}
  </div>
);


