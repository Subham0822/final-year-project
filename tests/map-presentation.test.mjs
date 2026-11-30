import assert from 'node:assert/strict';
import { test } from 'node:test';
import { mapLines, endpointLabels } from '../components/voltway/lib/mapPresentation.ts';

test('map keeps returned geometry and planner order, drawing selection last', () => {
  const first={id:'first',name:'First',path:[{lat:23,lng:77},{lat:24,lng:76}]};
  const second={id:'second',name:'Second',path:[{lat:23,lng:77},{lat:25,lng:76}]};
  const third={id:'third',name:'Third',path:[]};
  const routes=[first,second,third];
  const lines=mapLines(second,routes);
  assert.deepEqual(lines.map(l=>l.id),['first','third','second']);
  assert.equal(lines[0].path,first.path);
  assert.equal(lines[2].path,second.path);
  assert.equal(lines[2].selected,true);
  assert.equal(lines[2].style.color,'#0F766E');
  assert.equal(lines[0].selected,false);
  assert.equal(lines[0].style.color,'#4B5A58');
  assert.ok(lines[0].style.dashArray);
  assert.deepEqual(routes,[first,second,third]);
  const switched=mapLines(first,routes);
  assert.equal(switched.at(-1).id,'first');
  assert.equal(switched.find(l=>l.id==='second').selected,false);
});

test('endpoint labels use saved names and explicitly disclose missing names',()=>{
  assert.deepEqual(endpointLabels({plan:{origin:{label:'Bhopal'},destination:{label:'Jaipur'}}}),{start:'Bhopal',end:'Jaipur'});
  assert.deepEqual(endpointLabels({}),{start:'Starting location Unknown',end:'Destination Unknown'});
});
