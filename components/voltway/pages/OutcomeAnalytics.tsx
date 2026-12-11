import { Link } from 'react-router-dom';
import multi from '../../../reports/deep-routes-multi-v1/report.json';
import original from '../../../reports/deep-routes-v1/report.json';

const test = 'chennai-coimbatore';
const edge = multi.edgeScores[test];
const lstm = multi.selectorScores.lstm[test];
const gru = multi.selectorScores.gru[test];
const rule = multi.expectedUtilityBaseline[test];

const percent = (value: number) => `${(value * 100).toFixed(2)}%`;
const decimal = (value: number, unit: string) => `${value.toFixed(2)} ${unit}`;

export function OutcomeAnalytics() {
  return <section className="vp-planner vp-evidence" aria-labelledby="outcomes-title">
    <div className="vp-page-heading">
      <span className="vp-evidence-eyebrow">MODEL PERFORMANCE</span>
      <h1 id="outcomes-title">How well do the current models work?</h1>
      <p>Results from the latest GNN + LSTM route system, explained in simple terms.</p>
    </div>

    <section className="vp-panel" aria-labelledby="route-accuracy-title">
      <h2 id="route-accuracy-title">Choosing the best route</h2>
      <p className="vp-evidence-verdict"><strong>{percent(lstm.top1Accuracy)} correct choices.</strong> On {lstm.pools} unseen, simulated Chennai → Coimbatore trip scenarios, the LSTM selected the same best plan as the simulator in about 93 out of 100 cases.</p>
      <div className="vp-evidence-facts">
        <span><strong>{percent(lstm.top1Accuracy)}</strong> LSTM</span>
        <span><strong>{percent(gru.top1Accuracy)}</strong> GRU comparison</span>
        <span><strong>{percent(rule.top1Accuracy)}</strong> simple scoring rule</span>
      </div>
      <p>The LSTM is the route selector used for the seven supported South India city pairs. It tied the simple rule on this test; it did not outperform it. The GRU made more wrong choices on the unseen corridor.</p>
      <p className="vp-evidence-note">“Correct” means matching the best of up to six generated charging plans according to the simulator’s time, wait and cost score. It does not mean a completed trip proved the choice best.</p>
    </section>

    <section className="vp-panel" aria-labelledby="gnn-errors-title">
      <h2 id="gnn-errors-title">Predicting driving time and battery use</h2>
      <p>The GNN predicts each road leg before the LSTM compares full route plans. These are average errors on the same unseen, simulated test corridor. Smaller errors are better.</p>
      <div className="vp-evidence-scroll" tabIndex={0} role="region" aria-label="Driving prediction errors">
        <table><thead><tr><th scope="col">Prediction</th><th scope="col">GNN average error</th><th scope="col">Simple comparison error</th></tr></thead>
          <tbody>
            <tr><th scope="row">Driving time</th><td>{decimal(edge.gnnMaeMinutes, 'minutes')}</td><td>{decimal(edge.providerMaeMinutes, 'minutes')} from map provider time</td></tr>
            <tr><th scope="row">Battery energy</th><td>{decimal(edge.gnnMaeKwh, 'kWh')}</td><td>{decimal(edge.nominalMaeKwh, 'kWh')} from fixed energy rate</td></tr>
          </tbody>
        </table>
      </div>
      <p className="vp-evidence-note">Example: a {decimal(edge.gnnMaeMinutes, 'minute')} time error means a road leg predicted at 60 minutes was, on average, about 5 minutes away from its simulated outcome. GNN time and energy are continuous values, so a single “accuracy percentage” would be misleading.</p>
    </section>

    <section className="vp-panel" aria-labelledby="scope-title">
      <h2 id="scope-title">What these numbers cover</h2>
      <p>Road routes and charger locations came from public sources. Driving outcomes, charger queues, charging prices and the “best route” labels were generated for training and evaluation. Charger wait and price shown in the app are synthetic estimates when a real value is unavailable.</p>
      <p><strong>Measured trip accuracy: not available yet.</strong> No completed Indian EV trip was used to calculate these percentages. The planned driver pilot was cancelled.</p>
      <p>The older Bengaluru → Bhubaneswar route uses a separate GNN + GRU model. Its GRU chose the simulated best plan in {percent(original.stage2.scores.gru.test.top1Accuracy)} of its own {original.stage2.scores.gru.test.candidatePools} test scenarios. That test is different and should not be combined with the South India result.</p>
      <div className="vp-evidence-links"><Link to="/deep-routes?corridorId=chennai-coimbatore">See route predictions and the explanation →</Link><a href="/evidence/deep-route-model-results.md" download>Download detailed model results</a></div>
    </section>
  </section>;
}
