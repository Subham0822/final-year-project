import React from 'react';
import { useNavigate } from 'react-router-dom';
import { ArrowRight, ArrowDownUp, LoaderCircle } from 'lucide-react';
import { useTrip } from '../context/TripContext';
import { CitySearchInput } from '../components/CitySearchInput';
import { getGeocodedLocation, CITY_LABELS } from '../lib/cities';
import { validatePlanner, plannerFailure, planningOptions } from '../lib/plannerForm';
import { makePlanningRequest } from '../lib/planningRequest';
import { deepCorridorFor } from '../lib/deepCorridors';

export const Home = () => {
  const navigate=useNavigate();
  const {origin,setOrigin,destination,setDestination,swapLocations,departure,setDeparture,vehicle,setVehicle,planTrip,setRoutes,setSelectedRouteId,isLoading,error,setError}=useTrip();
  const submitting=React.useRef(false);
  const errorRef=React.useRef<HTMLDivElement>(null);
  React.useEffect(()=>{if(error)errorRef.current?.focus();},[error]);
  const submit=async()=>{
    if(submitting.current||isLoading)return;
    const problem=validatePlanner(getGeocodedLocation(origin),getGeocodedLocation(destination),vehicle,'','');
    if(problem){setError(problem);return;}
    submitting.current=true;
    setError(null);
    try{
      const start=getGeocodedLocation(origin);
      const end=getGeocodedLocation(destination);
      const deepCorridor = start && end ? deepCorridorFor(start,end) : undefined;
      if (deepCorridor) {
        if (vehicle.currentSoC < 65) throw new Error('The deep route model supports a starting battery of 65–100% on this corridor.');
        const trip=makePlanningRequest(start,end,departure,vehicle,planningOptions(false,'',''));
        setRoutes([]);
        setSelectedRouteId(null);
        navigate(`/deep-routes?${new URLSearchParams({departureTime:trip.departureTime,startingSoc:String(trip.startingSoc),
          ...(deepCorridor.id === 'bengaluru-bhubaneswar' ? {} : {corridorId:deepCorridor.id})})}`);
        return;
      }
      const result=await planTrip(planningOptions(false,'',''));
      if(result.routes.length&&result.selectedRouteId)navigate('/results');
    }
    catch(e){setError(plannerFailure(e));}
    finally{submitting.current=false;}
  };
  return <div className="vp-planner">
    <div className="vp-page-heading"><h1>Plan your EV trip</h1><p>Choose your route, departure time and starting battery.</p></div>
    <div className="vp-planner-grid">
      <form className="vp-panel vp-form" noValidate onSubmit={e=>{e.preventDefault();void submit();}}>
        <h2>Trip details</h2>
        <fieldset disabled={isLoading} aria-busy={isLoading} className="vp-fields">
          {!CITY_LABELS.length && <div role="alert" className="vp-error">The city list is unavailable. Reload it to continue. <button type="button" onClick={()=>location.reload()}>Retry city list</button></div>}
          <div className="vp-city-row">
            <div><label htmlFor="trip-origin">Starting location</label><CitySearchInput id="trip-origin" label="Starting location" value={origin} onChange={setOrigin} disabled={isLoading} placeholder="Search starting city…" /></div>
            <button className="vp-swap" type="button" aria-label="Swap starting location and destination" onClick={swapLocations}><ArrowDownUp size={18}/></button>
            <div><label htmlFor="trip-destination">Destination</label><CitySearchInput id="trip-destination" label="Destination" value={destination} onChange={setDestination} disabled={isLoading} placeholder="Search destination…" /></div>
          </div>
          <div className="vp-two-cols">
            <div><label htmlFor="trip-departure">Departure (India time)</label><input id="trip-departure" type="datetime-local" value={departure} onChange={e=>setDeparture(e.target.value)} aria-describedby="departure-hint"/><p className="vp-caption" id="departure-hint">Leave blank to use the current time.</p></div>
            <div><label htmlFor="trip-charge">Battery level <output htmlFor="trip-charge">{vehicle.currentSoC}%</output></label><div className="vp-range" style={{'--charge':`${Math.max(0,Math.min(100,(vehicle.currentSoC-5)/95*100))}%`} as React.CSSProperties}><span className="vp-range-fill"/><input id="trip-charge" type="range" min="5" max="100" value={vehicle.currentSoC} onChange={e=>setVehicle({...vehicle,currentSoC:Number(e.target.value)})}/></div><div className="vp-range-labels"><span>5%</span><span>100%</span></div></div>
          </div>
        </fieldset>
        {error&&!isLoading&&<div className="vp-error" role="alert" ref={errorRef} tabIndex={-1}>{error}</div>}
        <div className="vp-actions"><button type="submit" className="vp-primary" disabled={isLoading||!CITY_LABELS.length}>{isLoading?<><LoaderCircle className="vp-spinner" size={18} aria-hidden="true"/>Finding routes…</>:<>Find Routes <ArrowRight size={18} aria-hidden="true"/></>}</button></div>
        <div className="vp-plan-status">
          <p role="status" aria-live="polite" aria-atomic="true">{isLoading?'Finding routes and charging options. Please wait.':''}</p>
        </div>
      </form>
      <aside className="vp-panel vp-overview"><h2>Trip Overview</h2><dl><div><dt>Route</dt><dd>{origin||'Choose starting city'}<span className="vp-route-arrow">→</span>{destination||'Choose destination'}</dd></div><div><dt>Starting battery</dt><dd>{vehicle.currentSoC}%</dd></div></dl></aside>
    </div>
  </div>;
};
