import React, { useState, useEffect } from 'react';
import { Link } from 'react-router-dom';
import { useTrip } from '../context/TripContext';
import type { Route } from '../types';
import { api } from '../lib/api';
import { getObservation, legMeasurements } from '../lib/observation';
import { MeasuredTripForm } from '../components/MeasuredTripForm';
import '../research.css';
const emptyFeedback = { actualTravelMinutes: '', actualChargingCost: '', actualWaitMinutes: '',
    actualDistanceKm: '', actualChargingStops: '', notes: '', satisfactionScore: '', completed: false };
function LegMeasurements({ route, disabled }: {
    route: Route;
    disabled: boolean;
}) {
    const [consent, setConsent] = useState(false);
    const endpoints = ['Origin', ...route.chargingStops.map(stop => stop.name), 'Destination'];
    return (<fieldset disabled={disabled} className="mb-4 space-y-2 text-sm">
      <label className="flex items-center gap-2">
        <input type="checkbox" name="legConsent" checked={consent} onChange={event => setConsent(event.target.checked)}/>
        I agree to share per-leg measurements for route evaluation
      </label>
      <fieldset hidden={!consent} disabled={!consent} className="space-y-2">
        <label className="block">
          Observation type
          <select name="legSource" required defaultValue="" className="ml-2 rounded border p-1">
            <option value="" disabled>Choose observation type</option>
            <option value="measured">Self-reported measurements</option>
            <option value="synthetic">Test or simulated trip</option>
          </select>
        </label>
        <label className="block">
          Journey ID
          <input type="text" name="journeyId" maxLength={128} pattern="[A-Za-z0-9_\-]+" className="block w-full rounded border p-1"/>
        </label>
        <p>Use the same study ID for every report of this drive and a new ID for each separate drive.
          Use letters, numbers, underscores or hyphens. Leave it blank if unknown.</p>
        <p>Use India time for trip timestamps. Leave unknown values blank.</p>
        {(route.roadLegs ?? []).map((_, index) => (<details key={index} className="rounded border p-2">
            <summary>{endpoints[index]} → {endpoints[index + 1]}</summary>
            <div className="mt-2 grid grid-cols-2 gap-2">
              {([['departedAt', 'Departed (IST)'], ['arrivedAt', 'Arrived (IST)']] as const).map(([key, label]) => (<label key={key}>{label}
                  <input type="datetime-local" name={`leg-${index}-${key}`} className="block w-full rounded border p-1"/>
                </label>))}
              {legMeasurements.slice(0, index < route.chargingStops.length ? undefined : 3).map(([key, label, max]) => (<label key={key}>{label}
                  <input type="number" min="0" max={max} step="any" name={`leg-${index}-${key}`} className="block w-full rounded border p-1"/>
                </label>))}
            </div>
          </details>))}
      </fieldset>
    </fieldset>);
}
export const Research = () => {
    const { selectedRoute, selectedRouteId, recommendationId, routes } = useTrip();
    const [feedback, setFeedback] = useState(emptyFeedback);
    const [feedbackSubmitting, setFeedbackSubmitting] = useState(false);
    const [feedbackSuccess, setFeedbackSuccess] = useState(false);
    const [feedbackError, setFeedbackError] = useState<string | null>(null);
    useEffect(() => { setFeedback(emptyFeedback); setFeedbackSuccess(false); setFeedbackError(null); }, [recommendationId, selectedRouteId]);
    const handleFeedbackSubmit = async (e: React.FormEvent<HTMLFormElement>) => {
        e.preventDefault();
        if (!selectedRouteId)
            return;
        setFeedbackSubmitting(true);
        setFeedbackError(null);
        setFeedbackSuccess(false);
        try {
            await api.submitOutcomeFeedback({
                recommendationId: selectedRoute?.recommendationId || recommendationId || routes.find((r) => r.id === selectedRouteId)?.recommendationId || '',
                routeId: selectedRouteId,
                completed: feedback.completed,
                satisfactionScore: feedback.satisfactionScore ? Number(feedback.satisfactionScore) : undefined,
                actualTravelMinutes: feedback.actualTravelMinutes ? Number(feedback.actualTravelMinutes) : undefined,
                actualWaitMinutes: feedback.actualWaitMinutes === '' ? undefined : Number(feedback.actualWaitMinutes),
                actualDistanceKm: feedback.actualDistanceKm === '' ? undefined : Number(feedback.actualDistanceKm),
                actualChargingStops: feedback.actualChargingStops === '' ? undefined : Number(feedback.actualChargingStops),
                notes: feedback.notes.trim() || undefined,
                actualChargingCost: feedback.actualChargingCost ? Number(feedback.actualChargingCost) : undefined,
                observation: getObservation(new FormData(e.currentTarget), selectedRoute?.roadLegs?.length ?? 0),
            });
            setFeedbackSuccess(true);
        }
        catch (err: any) {
            setFeedbackError(err?.message || 'Failed to submit feedback. Please try again.');
        }
        finally {
            setFeedbackSubmitting(false);
        }
    };
    return <div className="vp-options vp-research">
    <header className="vr-heading"><p className="vr-eyebrow">OPTIONAL RESEARCH</p><h1>Research tools</h1>
      <p>Share trip feedback or record observations against a saved plan.</p>
      <Link to="/results">← Back to Route Options</Link></header>
    <aside className="vr-pilot" aria-label="Pilot status"><h2>Pilot cancelled · not executed</h2>
      <p>The planned 20-trip pilot was cancelled before any participant trips. These forms remain available for future research.</p>
      <p>Saving a record does not establish measured model performance. Only real observations with their provenance, eligibility checks and review can support a comparison.</p></aside>
    {selectedRoute?.feasible === true && selectedRoute.planningMode !== "demo" && <nav className="vr-jump" aria-label="Research forms"><a href="#trip-feedback">Trip feedback</a><a href="#pilot-form">Log a trip (pilot form)</a></nav>}
    {(!selectedRoute || selectedRoute.feasible !== true || selectedRoute.planningMode === 'demo') && <p>Plan and select a feasible normal-mode trip to use these forms. <Link to="/">Open Trip Planner</Link></p>}
          {selectedRoute?.feasible === true && selectedRoute.planningMode !== "demo" && <section id="trip-feedback" className="vr-card" aria-labelledby="feedback-title">
            <h2 id="feedback-title">Trip feedback</h2><p>All readings are optional. Leave unknown values blank; enter zero only when observed. Do not include personal details in notes.</p>
            <form onSubmit={handleFeedbackSubmit} aria-busy={feedbackSubmitting}>
              <div className="mb-4">
                <label htmlFor="research-travel-minutes" className="block text-sm font-medium text-slate-700 mb-2">Actual Travel Time (minutes)</label>
                <input id="research-travel-minutes" type="number" min="0" step="any" value={feedback.actualTravelMinutes} onChange={(e) => setFeedback(prev => ({ ...prev, actualTravelMinutes: e.target.value }))} className="w-full px-3 py-2 border border-slate-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-blue-500" disabled={feedbackSubmitting}/>
              </div>
              <div className="mb-4">
                <label htmlFor="research-charging-cost" className="block text-sm font-medium text-slate-700 mb-2">Actual Charging Cost (₹)</label>
                <input id="research-charging-cost" type="number" min="0" step="any" value={feedback.actualChargingCost} onChange={(e) => setFeedback(prev => ({ ...prev, actualChargingCost: e.target.value }))} className="w-full px-3 py-2 border border-slate-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-blue-500" disabled={feedbackSubmitting}/>
              </div>
              {([['actualWaitMinutes', 'Queue time (minutes)'], ['actualDistanceKm', 'Distance driven (km)'],
                ['actualChargingStops', 'Charging stops used']] as const).map(([key, label]) => (<label key={key} className="block mb-4 text-sm font-medium">{label}
                  <input type="number" min="0" step={key === 'actualChargingStops' ? 1 : 'any'} className="block w-full p-2 border rounded-md" disabled={feedbackSubmitting} value={feedback[key]} onChange={e => setFeedback(prev => ({ ...prev, [key]: e.target.value }))}/>
                </label>))}
              <label className="block mb-4 text-sm font-medium">Trip notes (optional)
                <textarea className="block w-full p-2 border rounded-md" disabled={feedbackSubmitting} value={feedback.notes} onChange={e => setFeedback(prev => ({ ...prev, notes: e.target.value }))}/>
              </label>
              <div className="mb-4">
                <label htmlFor="research-satisfaction" className="block text-sm font-medium text-slate-700 mb-2">Satisfaction (1-5)</label>
                <input id="research-satisfaction" type="number" min="1" max="5" value={feedback.satisfactionScore} onChange={(e) => setFeedback(prev => ({ ...prev, satisfactionScore: e.target.value }))} className="w-full px-3 py-2 border border-slate-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-blue-500" disabled={feedbackSubmitting}/>
              </div>
              <div className="mb-4">
                <label htmlFor="trip-completed" className="block text-sm font-medium text-slate-700 mb-2">Completed the selected trip?</label>
                <div className="flex items-center">
                  <input id="trip-completed" type="checkbox" checked={feedback.completed} onChange={(e) => setFeedback(prev => ({ ...prev, completed: e.target.checked }))} className="h-4 w-4 text-blue-600 focus:ring-blue-500" disabled={feedbackSubmitting}/>
                  <span className="ml-2 text-slate-700">Yes</span>
                </div>
              </div>
              {!!selectedRoute.roadLegs?.length &&
                <LegMeasurements key={`${recommendationId}:${selectedRoute.id}`} route={selectedRoute} disabled={feedbackSubmitting}/>}
              {feedbackSubmitting && (<div className="flex items-center justify-center">
                  <p role="status">Submitting feedback…</p>
                </div>)}
              {!feedbackSubmitting && feedbackSuccess && (<div role="status" className="vr-success">
                  Feedback submitted successfully! Thank you for helping us improve.
                </div>)}
              {!feedbackSubmitting && feedbackError && (<div role="alert" className="vr-error">
                  {feedbackError}
                </div>)}
              <div className="mt-4">
                <button type="submit" disabled={feedbackSubmitting} className="w-full px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white font-medium rounded-md transition-colors disabled:opacity-50">
                  {feedbackSubmitting ? "Submitting..." : "Submit Feedback"}
                </button>
              </div>
            </form>
          </section>}
          {selectedRoute?.feasible === true && selectedRoute.planningMode !== "demo" && (<>
              <MeasuredTripForm key={`${selectedRoute.recommendationId || recommendationId}:${selectedRoute.id}`} route={selectedRoute} recommendationId={selectedRoute.recommendationId || recommendationId || undefined}/>
            </>)}</div>;
};
