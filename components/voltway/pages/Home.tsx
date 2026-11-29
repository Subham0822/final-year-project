import React from 'react';
import { useNavigate } from 'react-router-dom';
import { motion } from 'motion/react';
import { 
  MapPin, 
  Battery, 
  CalendarClock,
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
  const [wait, setWait] = React.useState("");
  const [price, setPrice] = React.useState("");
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
    setError(null);
    if ([vehicle.batteryCapacityKwh, vehicle.efficiencyKmPerKwh, vehicle.maxChargingPowerKw]
      .some(value => !Number.isFinite(value) || value <= 0)) {
      setError("Enter a positive battery capacity, efficiency and charging limit.");
      return;
    }

    const assumedWaitMinutesPerStop = wait === "" ? null : Number(wait);
    const assumedPriceInrPerKwh = price === "" ? null : Number(price);
    if ((assumedWaitMinutesPerStop != null && (!Number.isFinite(assumedWaitMinutesPerStop)
        || assumedWaitMinutesPerStop < 0 || assumedWaitMinutesPerStop > 1440))
        || (assumedPriceInrPerKwh != null && (!Number.isFinite(assumedPriceInrPerKwh) || assumedPriceInrPerKwh < 0))) {
      setError("Enter a wait buffer between 0 and 1440 minutes and a nonnegative charging rate.");
      return;
    }

    try {
      const result = await planTrip({ mode: "normal", assumedWaitMinutesPerStop, assumedPriceInrPerKwh });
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
              <InputGroup label="Starting Location" icon={<MapPin size={16} />}>
                <CitySearchInput
                  value={origin}
                  onChange={setOrigin}
                  disabled={isLoading}
                  placeholder="Search starting city…"
                  exclude={[destination]}
                />
              </InputGroup>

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
              <InputGroup label="Current Battery Level" icon={<Battery size={16} />} htmlFor="trip-charge">
                <div className="space-y-3 bg-slate-50 p-4 rounded-xl border border-slate-200/70">
                  <div className="flex justify-between items-center text-xs">
                    <span className="text-slate-600 font-medium">Battery Charge</span>
                    <span className="text-base font-bold text-blue-600">{vehicle.currentSoC}%</span>
                  </div>
                  <input 
                    type="range"
                    id="trip-charge"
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

            </div>

            <div className="rounded-xl border border-slate-200 bg-slate-50 px-4 py-3 space-y-1" aria-label="Active planning settings">
              <p className="text-sm font-semibold text-slate-800">
                Generic CCS2 vehicle
                <span className="font-normal text-slate-600"> · {vehicle.batteryCapacityKwh} kWh</span>
              </p>
              <p className="text-xs text-slate-600">
                {vehicle.efficiencyKmPerKwh} km/kWh · {vehicle.maxChargingPowerKw} kW charging limit.
                Edit these assumptions to match your EV.
              </p>
            </div>

            <details className="group rounded-xl border border-slate-200 bg-slate-50/50">
              <summary className="cursor-pointer rounded-xl px-4 py-3 text-sm font-semibold text-slate-700 focus-visible:outline focus-visible:outline-2 focus-visible:outline-blue-600">
                Vehicle &amp; optional settings
                <span className="mt-1 block text-xs font-normal text-slate-500">
                  Vehicle specifications and charging assumptions
                </span>
              </summary>
              <div className="space-y-5 border-t border-slate-200 px-4 py-4">
                <fieldset className="space-y-3 border-t border-slate-100 pt-3">
                  <legend className="px-1 text-sm font-bold text-slate-900">Vehicle assumptions</legend>
                  <p className="text-xs text-slate-500">These editable values describe a generic CCS2 vehicle. Enter your usable battery capacity, efficiency and charging limit.</p>
                  <div className="grid md:grid-cols-3 gap-3">
                    {([
                      ["batteryCapacityKwh", "Usable capacity (kWh)"],
                      ["efficiencyKmPerKwh", "Efficiency (km/kWh)"],
                      ["maxChargingPowerKw", "Charge limit (kW)"],
                    ] as const).map(([key, label]) => (
                      <PlanningInput key={key} label={label} value={vehicle[key] || ""} disabled={isLoading}
                        onChange={(value) => setVehicle({ ...vehicle, [key]: Number(value) })} />
                    ))}
                  </div>
                </fieldset>

                <fieldset className="space-y-3 border-t border-slate-100 pt-3">
                  <legend className="px-1 text-sm font-bold text-slate-900">Charging assumptions</legend>
                  <p className="text-xs text-slate-500">Enter a wait buffer for stops where a model estimate is unavailable. Your rate applies where a complete posted quote is unavailable.</p>
                  <div className="grid md:grid-cols-2 gap-3">
                    <PlanningInput label="Wait buffer per stop (min)" value={wait} disabled={isLoading} onChange={setWait} />
                    <PlanningInput label="Assumed charging rate (₹/kWh)" value={price} disabled={isLoading} onChange={setPrice} />
                  </div>
                </fieldset>
              </div>
            </details>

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
                <span>Estimates driving and charging time using your assumptions</span>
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



const PlanningInput = ({ label, value, onChange, disabled, min = 0, max }: {
  label: string;
  value: string | number;
  onChange: (value: string) => void;
  disabled: boolean;
  min?: number;
  max?: number;
}) => (
  <label className="space-y-1 text-xs font-medium text-slate-700">
    <span>{label}</span>
    <input className="w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-2.5 text-sm"
      type="number" min={min} max={max} step="any" value={value} disabled={disabled}
      onChange={(event) => onChange(event.target.value)} />
  </label>
);
