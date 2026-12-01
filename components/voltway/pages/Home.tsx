import React from 'react';
import { useNavigate } from 'react-router-dom';
import { ArrowRight, ArrowDownUp, Info, LoaderCircle } from 'lucide-react';
import { useTrip } from '../context/TripContext';
import { CitySearchInput } from '../components/CitySearchInput';
import { getGeocodedLocation, CITY_LABELS } from '../lib/cities';
import { GENERIC_VEHICLE, validatePlanner, plannerFailure, planningOptions } from '../lib/plannerForm';
import profiles from '../../../data/vehicle-profiles.india.json';

type Field = 'batteryCapacityKwh'|'efficiencyKmPerKwh'|'maxChargingPowerKw';
export const Home = () => {
  const navigate=useNavigate();
  const {origin,setOrigin,destination,setDestination,swapLocations,departure,setDeparture,vehicle,setVehicle,planTrip,isLoading,error,setError}=useTrip();
  const [profile,setProfile]=React.useState(()=>sessionStorage.getItem('vp_profile')||'generic');
  const [assumed,setAssumed]=React.useState<Record<Field,boolean>>(()=>{try{return JSON.parse(sessionStorage.getItem('vp_assumed')||'null')||{batteryCapacityKwh:true,efficiencyKmPerKwh:true,maxChargingPowerKw:true};}catch{return {batteryCapacityKwh:true,efficiencyKmPerKwh:true,maxChargingPowerKw:true};}});
  const [pendingAction,setPendingAction]=React.useState<'routes'|'simulation'|null>(null);
  const submitting=React.useRef(false);
  const [wait,setWait]=React.useState(''); const [price,setPrice]=React.useState('');
  const [open,setOpen]=React.useState(false); const errorRef=React.useRef<HTMLDivElement>(null);
  React.useEffect(()=>{sessionStorage.setItem('vp_profile',profile);sessionStorage.setItem('vp_assumed',JSON.stringify(assumed));},[profile,assumed]);
  React.useEffect(()=>{if(error)errorRef.current?.focus();},[error]);
  const missingSpecs=![vehicle.batteryCapacityKwh,vehicle.efficiencyKmPerKwh,vehicle.maxChargingPowerKw].every(v=>Number.isFinite(v)&&v>0);
  const choose=(id:string)=>{
    setProfile(id);setError(null);
    setAssumed({batteryCapacityKwh:true,efficiencyKmPerKwh:true,maxChargingPowerKw:true});
    setVehicle({...vehicle,...GENERIC_VEHICLE,...(id==='generic'?{}:{batteryCapacityKwh:0,maxChargingPowerKw:0})});
    if(id!=='generic')setOpen(true);
  };
  const update=(key:Field,value:string)=>{setVehicle({...vehicle,[key]:Number(value)});setAssumed({...assumed,[key]:false});};
  const submit=async(demo=false)=>{
    if(submitting.current||isLoading)return;
    const problem=validatePlanner(getGeocodedLocation(origin),getGeocodedLocation(destination),vehicle,wait,price);
    if(problem){setError(problem);return;}
    submitting.current=true;setPendingAction(demo?'simulation':'routes');
    setError(null);
    try{const result=await planTrip(planningOptions(demo,wait,price));if(result.routes.length&&result.selectedRouteId)navigate('/results');}
    catch(e){setError(plannerFailure(e));}
    finally{submitting.current=false;setPendingAction(null);}
  };
  const tag=(key:Field)=> <span className="vp-chip" title={assumed[key]?'Generic planning assumption, not a published vehicle specification.':'Value supplied by you for this plan.'}>{assumed[key]?'assumed':'user supplied'}</span>;
  return <div className="vp-planner">
    <div className="vp-page-heading"><h1>Plan your EV trip</h1><p>Set your journey and charging assumptions.</p></div>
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
          <fieldset className="vp-vehicle-choice"><legend>Vehicle</legend><div className="vp-vehicle-grid">
            <label className={`vp-vehicle-card ${profile==='generic'?'selected':''}`}><input type="radio" name="vehicle" value="generic" checked={profile==='generic'} onChange={()=>choose('generic')}/><span>Generic CCS2 vehicle</span><small>75 kWh · 6.5 km/kWh<br/>200 kW limit</small><span className="vp-chip">generic assumptions</span></label>
            {profiles.profiles.map(p=><label className={`vp-vehicle-card ${profile===p.id?'selected':''}`} key={p.id}><input type="radio" name="vehicle" value={p.id} checked={profile===p.id} onChange={()=>choose(p.id)}/><span>{p.model}</span><small>Usable battery: Unknown<br/>Max DC charging: Unknown<br/>Published efficiency: Unknown</small></label>)}
          </div></fieldset>
          <details open={open} onToggle={e=>setOpen(e.currentTarget.open)} className="vp-settings"><summary>Vehicle &amp; optional settings</summary><div className="vp-settings-body">
            {profile!=='generic'&&<><p>Usable battery and maximum DC charging are not published for this model. Enter your values to continue.</p><button type="button" className="vp-secondary" onClick={()=>{setVehicle({...vehicle,batteryCapacityKwh:75,maxChargingPowerKw:200});setAssumed({...assumed,batteryCapacityKwh:true,maxChargingPowerKw:true});}}>Use generic assumptions (75 kWh, 200 kW)</button></>}
            <div className="vp-spec-grid">{([
              ['batteryCapacityKwh','Usable battery (kWh)'],['efficiencyKmPerKwh','Efficiency (km/kWh)'],['maxChargingPowerKw','Max DC charging (kW)']
            ] as const).map(([key,label])=><label key={key}>{label}{profile!=='generic'&&key!=='efficiencyKmPerKwh'&&<span className="vp-caption">Not published; enter your value</span>}<input type="number" step="any" min="0" value={vehicle[key]||''} onChange={e=>update(key,e.target.value)} aria-required="true" placeholder="Enter value"/>{vehicle[key]>0?tag(key):<span className="vp-caption">Unknown — required</span>}</label>)}</div>
            {profile!=='generic'&&<p className="vp-caption">Efficiency uses the generic 6.5 km/kWh assumption until edited; it is not a Tata specification.</p>}
            <div className="vp-two-cols"><label>Wait buffer per stop (min)<input type="number" min="0" max="1440" step="any" value={wait} onChange={e=>setWait(e.target.value)} placeholder="Unknown"/></label><label>Assumed charging rate (₹/kWh)<input type="number" min="0" step="any" value={price} onChange={e=>setPrice(e.target.value)} placeholder="Unknown"/></label></div>
            <p className="vp-caption">Wait buffer applies when a model estimate is unavailable. Your rate applies when a complete posted quote is unavailable. Blank values remain Unknown.</p>
          </div></details>
        </fieldset>
        {missingSpecs&&<p className="vp-caution">Enter the missing positive vehicle values above, or explicitly use generic assumptions, to enable Find Routes.</p>}
        {error&&!isLoading&&<div className="vp-error" role="alert" ref={errorRef} tabIndex={-1}>{error}</div>}
        <div className="vp-actions"><button type="submit" className="vp-primary" disabled={isLoading||missingSpecs||!CITY_LABELS.length}>{isLoading&&pendingAction!=='simulation'?<><LoaderCircle className="vp-spinner" size={18} aria-hidden="true"/>Finding routes…</>:<>Find Routes <ArrowRight size={18} aria-hidden="true"/></>}</button><button type="button" className="vp-secondary" disabled={isLoading||missingSpecs||!CITY_LABELS.length} onClick={()=>void submit(true)}>{isLoading&&pendingAction==='simulation'?<><LoaderCircle className="vp-spinner" size={18} aria-hidden="true"/>Running simulation…</>:'Run simulation'}</button></div>
        <div className="vp-plan-status">
          <p role="status" aria-live="polite" aria-atomic="true">{isLoading?(pendingAction==='simulation'?'Running a simulation for your trip. Please wait.':'Finding routes and charging options. Please wait.'):''}</p>
          {!isLoading&&<p className="vp-caption">Demo routes use simulated charging price and wait estimates for your selected trip.</p>}
        </div>
      </form>
      <aside className="vp-panel vp-overview"><h2>Trip Overview</h2><dl><div><dt>Route</dt><dd>{origin||'Choose starting city'}<span className="vp-route-arrow">→</span>{destination||'Choose destination'}</dd></div><div><dt>Starting battery</dt><dd>{vehicle.currentSoC}%</dd></div><div><dt>Max charger speed</dt><dd>{vehicle.maxChargingPowerKw>0?<>{vehicle.maxChargingPowerKw} kW {tag('maxChargingPowerKw')}</>:'Unknown'}</dd></div><div><dt>Usable battery</dt><dd>{vehicle.batteryCapacityKwh>0?<>{vehicle.batteryCapacityKwh} kWh {tag('batteryCapacityKwh')}</>:'Unknown'}</dd></div></dl><div className="vp-overview-notes"><p><Info size={16}/>Considers charging stops along highway corridors.</p><p><Info size={16}/>Estimates driving and charging time using your assumptions.</p></div></aside>
    </div>
  </div>;
};
