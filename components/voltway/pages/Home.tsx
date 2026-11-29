import React from 'react';
import { useNavigate } from 'react-router-dom';
import { motion } from 'motion/react';
import { 
  MapPin, 
  Battery, 
  CalendarClock,
  Zap, 
  Navigation,
  ArrowRight,
  Info,
  CheckCircle2
} from 'lucide-react';
import { useTrip } from '../context/TripContext';
import { CitySearchInput } from '../components/CitySearchInput';
import { LoadingIndicator } from '../components/LoadingIndicator';
import { LOADING_MESSAGES } from '../lib/loadingMessages';
import {
  SIMULATION_CAPACITIES, SIMULATION_PRESET, simulationHvacKw,
  type PlanningOptions,
} from '../lib/planningRequest';

export const Home = () => {
  const navigate = useNavigate();
  const [wait, setWait] = React.useState("");
  const [price, setPrice] = React.useState("");
  const { 
    origin, setOrigin, 
    destination, setDestination, 
    departure, setDeparture,
    vehicle, setVehicle,
    planTrip, routes,
    isLoading,
    loadingMessage,
    error,
    setError,
  } = useTrip();



  const lastPlan = routes[0]?.plan;
  const previousSimulation = lastPlan?.simulationInference;
  const [mode, setMode] = React.useState<PlanningOptions["mode"]>(() =>
    previousSimulation ? "simulation" : lastPlan?.planningMode ?? "normal");
  const [usePreset, setUsePreset] = React.useState(() => previousSimulation
    ? lastPlan?.origin.label === SIMULATION_PRESET.origin.label
    : false);
  const [capacity, setCapacity] = React.useState(() =>
    SIMULATION_CAPACITIES.find(value => previousSimulation && value === lastPlan?.vehicle.batteryCapacityKwh) ?? 42);
  const [rain, setRain] = React.useState(previousSimulation?.rain ?? false);
  const [ambient, setAmbient] = React.useState(String(previousSimulation?.ambientC ?? 30));
  const [payload, setPayload] = React.useState(String(previousSimulation?.payloadKg ?? 100));
  const [ranking, setRanking] = React.useState(lastPlan?.mode ?? "balanced");

  const simulation = mode === "simulation";
  const preset = simulation && usePreset;
  const ambientC = Number(ambient);
  const ambientSupported = ambientC >= 21 && ambientC <= 40;

  const loadPreset = () => {
    setUsePreset(true);
    setCapacity(42);
    setVehicle({ ...vehicle, currentSoC: SIMULATION_PRESET.startingSoc });
    setDeparture(SIMULATION_PRESET.departure);
    setRain(false);
    setAmbient("30");
    setPayload("100");
    setRanking("cheapest");
    setError(null);
  };

  const handlePlan = async () => {
    setError(null);
    if (!simulation && [vehicle.batteryCapacityKwh, vehicle.efficiencyKmPerKwh, vehicle.maxChargingPowerKw]
      .some(value => !Number.isFinite(value) || value <= 0)) {
      setError("Enter a positive battery capacity, efficiency and charging limit.");
      return;
    }

    const assumedWaitMinutesPerStop = wait === "" ? null : Number(wait);
    const assumedPriceInrPerKwh = price === "" ? null : Number(price);
    if (mode === "normal" && ((assumedWaitMinutesPerStop != null && (!Number.isFinite(assumedWaitMinutesPerStop)
        || assumedWaitMinutesPerStop < 0 || assumedWaitMinutesPerStop > 1440))
        || (assumedPriceInrPerKwh != null && (!Number.isFinite(assumedPriceInrPerKwh) || assumedPriceInrPerKwh < 0)))) {
      setError("Enter a wait buffer between 0 and 1440 minutes and a nonnegative charging rate.");
      return;
    }

    const options: PlanningOptions = simulation
      ? { mode, usePreset, capacity, rain, ranking, ambientC, payloadKg: Number(payload) }
      : mode === "demo" ? { mode } : { mode, assumedWaitMinutesPerStop, assumedPriceInrPerKwh };
    try {
      const result = await planTrip(options);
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

            <fieldset className="space-y-3" disabled={isLoading}>
              <legend className="text-sm font-bold text-slate-900">Planning mode</legend>
              <div className="flex flex-wrap gap-x-5 gap-y-2">
                {([
                  ["normal", "Standard"],
                  ["demo", "Baseline demo"],
                  ["simulation", "Simulation (trained model)"],
                ] as const).map(([value, label]) => (
                  <label key={value} className="flex items-center gap-2 text-sm text-slate-700">
                    <input type="radio" name="planning-mode" checked={mode === value}
                      onChange={() => { setMode(value); setError(null); }} />
                    {label}
                  </label>
                ))}
              </div>
              {mode === "demo" && <p className="text-xs text-slate-600">Uses baseline simulated availability, waits and charging rates.</p>}
              {simulation && (
                <>
                  <p className="text-xs text-slate-600">
                    Uses models trained on synthetic trips to estimate driving and charging for supported road legs and stops.
                  </p>
                  <p className="text-xs text-slate-600">
                    The default local Simulation startup supports the Tirupati–Kavali preset only. It uses frozen historical road evidence, a restricted charging-stop pool and approximate map geometry. Standard planning uses the configured road provider.
                  </p>
                  <button type="button" onClick={preset ? () => setUsePreset(false) : loadPreset}
                    className="rounded-lg border border-blue-200 px-3 py-2 text-xs font-semibold text-blue-800 hover:bg-blue-50">
                    {preset ? "Choose cities instead" : "Load Tirupati–Kavali preset"}
                  </button>
                </>
              )}
            </fieldset>

            <div className="grid md:grid-cols-2 gap-5">
              {preset ? (
                <>
                  <InputGroup label="Starting Location" icon={<MapPin size={16} />}>
                    <p className="text-sm font-semibold text-slate-800">{SIMULATION_PRESET.origin.label}</p>
                  </InputGroup>
                  <InputGroup label="Destination" icon={<Navigation size={16} />}>
                    <p className="text-sm font-semibold text-slate-800">{SIMULATION_PRESET.destination.label}</p>
                  </InputGroup>
                </>
              ) : (
                <>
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

                </>
              )}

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

            {simulation ? (
              <fieldset className="space-y-3 border-t border-slate-100 pt-3" disabled={isLoading}>
                <legend className="px-1 text-sm font-bold text-slate-900">Simulation inputs</legend>
                <p className="text-xs text-slate-600">
                  Tata Nexon.ev 45 · CCS2 · 60 kW charging limit · 150 Wh/km · 15% battery reserve
                </p>
                <div className="grid md:grid-cols-2 gap-3">
                  <label className="space-y-1 text-xs font-medium text-slate-700">
                    <span>Usable battery capacity</span>
                    <select value={capacity}
                      onChange={event => setCapacity(SIMULATION_CAPACITIES.find(value => value === Number(event.target.value)) ?? 42)}
                      className="w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-2.5 text-sm">
                      {SIMULATION_CAPACITIES.map(value => <option key={value} value={value}>{value} kWh</option>)}
                    </select>
                  </label>
                  <label className="space-y-1 text-xs font-medium text-slate-700">
                    <span>Route ranking</span>
                    <select value={ranking} onChange={event => setRanking(event.target.value as typeof ranking)}
                      className="w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-2.5 text-sm">
                      <option value="balanced">Balanced</option>
                      <option value="fastest">Fastest</option>
                      <option value="cheapest">Lowest charging cost</option>
                    </select>
                  </label>
                  <PlanningInput label="Ambient temperature (21–40 °C)" value={ambient} disabled={isLoading}
                    min={21} max={40} onChange={setAmbient} />
                  <PlanningInput label="Payload (70–330 kg)" value={payload} disabled={isLoading}
                    min={70} max={330} onChange={setPayload} />
                </div>
                <label className="flex items-center gap-2 text-sm text-slate-700">
                  <input type="checkbox" checked={rain} onChange={event => setRain(event.target.checked)} />
                  Simulate rain
                </label>
                {ambientSupported && <p className="text-xs text-slate-600">Modeled HVAC load · {simulationHvacKw(ambientC, rain).toFixed(2)} kW</p>}
              </fieldset>
            ) : (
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
            )}

            {mode === "normal" && (
              <fieldset className="space-y-3 border-t border-slate-100 pt-3">
                <legend className="px-1 text-sm font-bold text-slate-900">Charging assumptions</legend>
                <p className="text-xs text-slate-500">Leave the wait blank if unknown. Your rate applies where a complete posted quote is unavailable.</p>
                <div className="grid md:grid-cols-2 gap-3">
                  <PlanningInput label="Wait buffer per stop (min)" value={wait} disabled={isLoading} onChange={setWait} />
                  <PlanningInput label="Assumed charging rate (₹/kWh)" value={price} disabled={isLoading} onChange={setPrice} />
                </div>
              </fieldset>
            )}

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
                    <span className="tracking-wide">{simulation ? "Run Simulation" : "Find Routes"}</span>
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
                <span className="font-semibold text-slate-900">{preset ? "Tirupati–Kavali preset" : `${origin} → ${destination}`}</span>
              </div>
              <div className="flex justify-between items-center text-slate-600">
                <span className="text-slate-500">Starting Battery</span>
                <span className="font-semibold text-blue-600">{vehicle.currentSoC}%</span>
              </div>
              <div className="flex justify-between items-center text-slate-600">
                <span className="text-slate-500">Max Charger Speed</span>
                <span className="font-semibold text-slate-900">{simulation ? 60 : vehicle.maxChargingPowerKw} kW</span>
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
