import runtime from '../../../reports/deep-routes-multi-v1/runtime-evaluation.json';

const result = runtime.results['chennai-coimbatore'];
const percent = (value: number) => `${(value * 100).toFixed(1)}%`;
const decimal = (value: number, unit: string) => `${value.toFixed(2)} ${unit}`;

export function OutcomeAnalytics() {
  return <section className="vp-planner vp-evidence" aria-labelledby="outcomes-title">
    <div className="vp-page-heading">
      <span className="vp-evidence-eyebrow">TRIP OUTCOMES</span>
      <h1 id="outcomes-title">How well did the models do in testing?</h1>
      <p>These results come from {result.scenarios} new simulated test cases on the Chennai → Coimbatore route. They show how the models performed in that test, not on completed journeys.</p>
    </div>

    <section className="vp-panel" aria-labelledby="route-accuracy-title">
      <h2 id="route-accuracy-title">Picking a route</h2>
      <p className="vp-evidence-verdict"><strong>{percent(result.lstmTop1Accuracy)} matched the simulated best route.</strong> The LSTM picked the same plan as the test simulator in about {Math.round(result.lstmTop1Accuracy * result.scenarios)} of {result.scenarios} cases.</p>
      <p>A simpler scoring rule got the same {percent(result.weightedBaselineTop1Accuracy)} result in this test. The LSTM did not beat it here.</p>
    </section>

    <section className="vp-panel" aria-labelledby="gnn-errors-title">
      <h2 id="gnn-errors-title">Predicting time and battery use</h2>
      <p>The GNN estimates each stretch of road. On these simulated tests, its predictions were off by this much on average:</p>
      <div className="vp-evidence-facts">
        <span><strong>{decimal(result.gnnMaeMinutes, 'min')}</strong> driving time</span>
        <span><strong>{decimal(result.gnnMaeKwh, 'kWh')}</strong> battery energy</span>
      </div>
      <p className="vp-evidence-note">Smaller errors are better. An average error does not mean every trip will be this close.</p>
      <details className="vp-evidence-disclosure"><summary>See the simple method comparison</summary>
        <div className="vp-evidence-scroll" tabIndex={0} role="region" aria-label="Model and simple method errors">
          <table><thead><tr><th scope="col">Prediction</th><th scope="col">GNN error</th><th scope="col">Simple method error</th></tr></thead>
            <tbody>
              <tr><th scope="row">Driving time</th><td>{decimal(result.gnnMaeMinutes, 'min')}</td><td>{decimal(result.providerMaeMinutes, 'min')} using map time</td></tr>
              <tr><th scope="row">Battery energy</th><td>{decimal(result.gnnMaeKwh, 'kWh')}</td><td>{decimal(result.nominalMaeKwh, 'kWh')} using a fixed energy rate</td></tr>
            </tbody>
          </table>
        </div>
      </details>
    </section>

    <section className="vp-panel" aria-labelledby="scope-title">
      <h2 id="scope-title">What can we conclude?</h2>
      <p><strong>The models worked on this simulated test.</strong> We have not measured their accuracy on completed Indian EV trips, or proved they work equally well for every city pair.</p>
      <p>Roads and charger locations came from public listings. Driving results, waiting times, missing prices and the test’s “best route” answers were simulated.</p>
      <div className="vp-evidence-links"><a href="/evidence/deep-route-model-results.md" download>Download the detailed test results</a></div>
    </section>
  </section>;
}
