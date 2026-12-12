import type { Route } from "../types";
import { useLocale } from '../context/LocaleContext';

const indiaDateTime = new Intl.DateTimeFormat("en-IN", {
  dateStyle: "medium",
  timeStyle: "short",
  timeZone: "Asia/Kolkata",
});

const fallbackReasons: Record<string, string> = {
  disabled: "The routing service has trained inference disabled.",
  bundle_unavailable: "The configured model bundle could not be loaded.",
  reference_unavailable: "The frozen road or station references could not be loaded.",
  unsupported_frozen_trip: "Default local Simulation supports the eastbound Tirupati–Kavali preset. Load the preset to use frozen roads.",
  frozen_station_unavailable: "The preset charging stop is unavailable in the configured station catalog.",
  no_feasible_candidates: "The baseline planner found no candidate that meets the trip constraints.",
  unsupported_road_leg: "At least one candidate road leg is outside the model’s supported road inputs.",
  unsupported_station: "At least one candidate charging stop is outside the model’s station support.",
  unsupported_vehicle_or_assumptions: "The vehicle or scenario assumptions are outside model support.",
  unsupported_scenario_features: "The weather or trip scenario is outside model support.",
  unsupported_charge_window: "A charging stop falls outside the modeled battery window.",
  deadline: "Inference exceeded its time budget. Trying again may help after the model loads.",
  simulation_reserve: "A modeled candidate fell below the required battery reserve.",
  nonconvergence: "The modeled timeline did not stabilize.",
  invalid_timeline: "The model could not produce a valid timeline.",
  prediction_unavailable: "A model estimate could not be generated.",
  invalid_prediction: "A model estimate was outside its valid range.",
};

const rankingLabels = { balanced: "Balanced", fastest: "Fastest", cheapest: "Lowest charging cost" };
const categoryLabels = { recommended: "Recommended", fastest: "Fastest", cheapest: "Lowest charging cost" };

export function IndiaTime({ value }: { value: string }) {
  return <time dateTime={value}>{indiaDateTime.format(new Date(value))} IST</time>;
}

export function usesFrozenRoads(route: Route): boolean {
  return route.frozenRoadScenario?.status === "available" ||
    route.roadProvenance?.etaBasis === "historical_provider_estimate";
}

export function FrozenRoadNotice({ route }: { route: Route }) {
  if (!usesFrozenRoads(route)) return null;
  const scenario = route.frozenRoadScenario?.status === "available" ? route.frozenRoadScenario : null;

  return (
    <section className="space-y-1 rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs text-slate-800">
      <h3 className="font-bold">Frozen historical roads</h3>
      <p>Road distances and baseline drive times come from archived OSRM receipts.</p>
      {scenario?.candidatePool === "preset_corridor_only" && (
        <p>Ranking covers only the preset’s road legs and charging stop.</p>
      )}
      <p>Approximate map lines connect recorded waypoints. Current road conditions and access may differ.</p>
      {scenario && <p>Receipt {scenario.sourceReceipt} · Recorded <IndiaTime value={scenario.acquiredAt} /></p>}
    </section>
  );
}

export function SimulationResult({ route }: { route: Route }) {
  const { locale } = useLocale();
  const { prediction, plan, frozenRoadScenario } = route;
  if (!prediction && !plan?.simulationInference && !frozenRoadScenario) return null;

  if (prediction?.basis === "gnn_lstm") {
    const assumptions = prediction.assumptions;
    return <section className="space-y-1 rounded-lg border border-slate-200 p-3 text-xs">
      <h3 className="font-bold">GNN predictions · LSTM route selection</h3>
      <p>{assumptions
        ? locale === 'hi'
          ? `परिदृश्य इनपुट, मौसम पूर्वानुमान नहीं: ${assumptions.ambientC} °C, ${assumptions.rain ? 'बारिश' : 'बारिश नहीं'}, हवा ${assumptions.windKmh} किमी/घंटा, भार ${assumptions.payloadKg} किलो। कतार और दर की जानकारी न होने पर प्रति स्टॉप ${assumptions.missingWaitMinutesPerStop} मिनट और ₹${assumptions.missingPriceInrPerKwh}/kWh मानते हैं; प्रकाशित शुल्क को प्राथमिकता मिलती है।`
          : locale === 'bn'
          ? `পরিস্থিতির ইনপুট, আবহাওয়ার পূর্বাভাস নয়: ${assumptions.ambientC} °C, ${assumptions.rain ? 'বৃষ্টি' : 'বৃষ্টি নেই'}, বাতাস ${assumptions.windKmh} কিমি/ঘণ্টা, বোঝা ${assumptions.payloadKg} কেজি। সারি ও দামের তথ্য না থাকলে প্রতি স্টপে ${assumptions.missingWaitMinutesPerStop} মিনিট ও ₹${assumptions.missingPriceInrPerKwh}/kWh ধরা হয়; প্রকাশিত দাম অগ্রাধিকার পায়।`
          : `Scenario inputs, not a weather forecast: ${assumptions.ambientC} °C, ${assumptions.rain ? "rain" : "no rain"}, ${assumptions.windKmh} km/h wind, ${assumptions.payloadKg} kg payload. Missing queue and rate inputs use ${assumptions.missingWaitMinutesPerStop} minutes per stop and ₹${assumptions.missingPriceInrPerKwh}/kWh; posted tariffs take priority.`
        : "Scenario input details are unavailable. Weather, queues and prices are not live observations."}</p>
      <p>Time and energy come from models trained on synthetic outcomes. Battery reserve and connector checks remain required. Predictions are not measured trip results.</p>
    </section>;
  }
  if (!prediction || prediction.basis === "deterministic_demo") {
    const unavailable = frozenRoadScenario?.status === "unavailable" ? frozenRoadScenario : null;
    const reason = unavailable?.reason ?? prediction?.reason;
    const title = unavailable ? "Frozen road preset unavailable"
      : prediction ? "Trained model unavailable · deterministic planning" : "Trained model unavailable";
    return (
      <section className="space-y-1 rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-950">
        <h3 className="font-bold">{title}</h3>
        <p>{reason ? fallbackReasons[reason] ?? `The service reported: ${reason}.`
          : "The routing service returned no trained model provenance."}</p>
        {route.planningMode === "demo" && !unavailable && <p>Charging availability, wait and cost are demo estimates.</p>}
      </section>
    );
  }

  const { ambientC, payloadKg, rain, hvacKw } = prediction.requestedInputs;
  return (
    <section className="space-y-1.5 rounded-lg border border-blue-200 bg-blue-50 p-3 text-xs text-slate-800">
      <h3 className="font-bold text-blue-950">Simulated model estimate</h3>
      <p>Models trained on synthetic trips estimate driving and charging.
        {route.planningMode === "demo" ? " Station values are simulated." : " Live charger availability is unknown."}
      </p>
      {plan && <p>{plan.vehicle.batteryCapacityKwh} kWh usable · {plan.vehicle.efficiencyKmPerKwh} km/kWh · {ambientC} °C · {payloadKg} kg · {rain ? "Rain" : "Dry"} · {hvacKw.toFixed(2)} kW HVAC</p>}
      {plan && <p>Ranking · {rankingLabels[plan.mode]}{plan.mode === "balanced" && " · travel time, charging cost, energy and wait when comparable"}</p>}
      <p>Each leg must meet the battery reserve at the upper energy estimate. Hybrid energy keeps at least a 10% margin; synthetic calibration does not establish real-trip coverage.</p>
      <details>
        <summary className="cursor-pointer font-semibold">Model provenance</summary>
        <p className="mt-1">Version {prediction.modelVersion} · Schema {prediction.modelSchema} · {prediction.source.replaceAll("_", " ")}</p>
        {prediction.energyModel && <p>Energy predictor · {prediction.energyModel === "hybrid_simulated"
          ? "Experimental simulated hybrid" : prediction.energyModel.replaceAll("_", " ")}</p>}
        {prediction.energyModelCard && <p>Energy model SHA-256 · {prediction.energyModelCard.modelSha256} · Synthetic validation only</p>}
        <p>Bundle created <IndiaTime value={prediction.bundleCreatedAt} /></p>
        <p className="break-all">Bundle metadata SHA-256 · {prediction.bundleSha256}</p>
        {route.simulationTimelinePasses != null && <p>Timeline passes · {route.simulationTimelinePasses}</p>}
      </details>
    </section>
  );
}

export function SimulationRouteMetrics({ route }: { route: Route }) {
  const trained = route.prediction?.basis === "simulation_bundle";
  const energy = route.energyEstimateKwh;
  const baselineDriveLabel = usesFrozenRoads(route) ? "Historical OSRM drive time" : "Raw provider ETA";

  return (
    <div className="mb-3 space-y-1 text-xs text-slate-700">
      {route.routeCategory && <p className="font-semibold">{categoryLabels[route.routeCategory]}</p>}
      {route.plan?.mode === "balanced" && route.weightedScore != null && <p>Balanced rank score · {route.weightedScore}/100</p>}
      {route.expectedArrivalAt && <p>Destination arrival · <IndiaTime value={route.expectedArrivalAt} /></p>}
      {route.totalDriveMinutes != null && <p>{trained ? "Modeled driving" : "Planned driving"} · {Math.round(route.totalDriveMinutes)} min
        {route.providerDriveMinutes != null && ` · ${baselineDriveLabel} ${Math.round(route.providerDriveMinutes)} min`}</p>}
      {energy?.value != null && energy.low != null && energy.high != null && (
        <p>Estimated drive energy · {energy.value.toFixed(1)} kWh ({energy.low.toFixed(1)}–{energy.high.toFixed(1)} kWh)</p>
      )}
      {trained && <p className="font-semibold">Simulated model · driving and energy</p>}
      {route.chargingStops?.some(stop => stop.waitBasis === "simulated" || stop.costBasis === "simulated") &&
        <p className="font-semibold">Simulated charger wait and price · not live observations</p>}
      {route.costRankingNote && <p>{route.costRankingNote}</p>}
      {route.minimumArrivalSoc != null && <p>Conservative minimum arrival charge · {route.minimumArrivalSoc.toFixed(1)}%
        {route.plan && ` · Reserve ${route.plan.reserveSoc}%`}</p>}
    </div>
  );
}
