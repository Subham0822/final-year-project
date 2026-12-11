import runtime from '../../../reports/deep-routes-multi-v1/runtime-evaluation.json';
import original from '../../../reports/deep-routes-v1/report.json';

const test = 'chennai-coimbatore';
const result = runtime.results[test];

const percent = (value: number) => `${(value * 100).toFixed(2)}%`;
const decimal = (value: number, unit: string) => `${value.toFixed(2)} ${unit}`;

export function OutcomeAnalytics() {
  return <section className="vp-planner vp-evidence" aria-labelledby="outcomes-title">
    <div className="vp-page-heading">
      <span className="vp-evidence-eyebrow">MODEL PERFORMANCE</span>
      <h1 id="outcomes-title">How well do the current models work?</h1>
      <p>Held-out synthetic evaluation of the callable GNN + LSTM models. Performance on entered trips across India has not been measured.</p>
    </div>

    <section className="vp-panel" aria-labelledby="route-accuracy-title">
      <h2 id="route-accuracy-title">Choosing the best route</h2>
      <p className="vp-evidence-verdict"><strong>{percent(result.lstmTop1Accuracy)} simulated best-plan matches.</strong> On {result.scenarios} fresh, held-out Chennai → Coimbatore scenarios, the LSTM selected the simulator’s best feasible plan.</p>
      <div className="vp-evidence-facts">
        <span><strong>{percent(result.lstmTop1Accuracy)}</strong> LSTM</span>
        <span><strong>{percent(result.weightedBaselineTop1Accuracy)}</strong> simple scoring rule</span>
      </div>
      <p>The callable models accept new road pairs, but this evaluation covers one unseen corridor. The LSTM tied the simple rule here; it did not outperform it.</p>
      <p className="vp-evidence-note">“Correct” means matching the best of up to six generated charging plans according to the simulator’s time, wait and cost score. It does not mean a completed trip proved the choice best.</p>
    </section>

    <section className="vp-panel" aria-labelledby="gnn-errors-title">
      <h2 id="gnn-errors-title">Predicting driving time and battery use</h2>
      <p>The GNN predicts each road leg before the LSTM compares full route plans. These are average errors on the same fresh, unseen simulated corridor. Smaller errors are better.</p>
      <div className="vp-evidence-scroll" tabIndex={0} role="region" aria-label="Driving prediction errors">
        <table><thead><tr><th scope="col">Prediction</th><th scope="col">GNN average error</th><th scope="col">Simple comparison error</th></tr></thead>
          <tbody>
            <tr><th scope="row">Driving time</th><td>{decimal(result.gnnMaeMinutes, 'minutes')}</td><td>{decimal(result.providerMaeMinutes, 'minutes')} from map provider time</td></tr>
            <tr><th scope="row">Battery energy</th><td>{decimal(result.gnnMaeKwh, 'kWh')}</td><td>{decimal(result.nominalMaeKwh, 'kWh')} from fixed energy rate</td></tr>
          </tbody>
        </table>
      </div>
      <p className="vp-evidence-note">Example: a {decimal(result.gnnMaeMinutes, 'minute')} average error describes distance from simulated road-leg time, not accuracy on a completed trip. GNN time and energy are continuous values, so a single “accuracy percentage” would be misleading.</p>
    </section>

    <section className="vp-panel" aria-labelledby="scope-title">
      <h2 id="scope-title">What these numbers cover</h2>
      <p>Road routes and charger locations came from public sources. Driving outcomes, charger queues, charging prices and “best route” labels were generated for training and evaluation. Normal planning labels missing wait and price values as scenario assumptions; posted tariffs take priority.</p>
      <p><strong>Measured trip accuracy: not available yet.</strong> No completed Indian EV trip was used to calculate these percentages. The planned driver pilot was cancelled.</p>
      <p>The archived Bengaluru → Bhubaneswar experiment used a separate GNN + GRU model. Normal Trip Planner routes now require GNN + LSTM inference. Its GRU chose the simulated best plan in {percent(original.stage2.scores.gru.test.top1Accuracy)} of its own {original.stage2.scores.gru.test.candidatePools} test scenarios. That test is different and should not be combined with the South India result.</p>
      <div className="vp-evidence-links"><a href="/evidence/deep-route-model-results.md" download>Download detailed model results</a></div>
    </section>
  </section>;
}
