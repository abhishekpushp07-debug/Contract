import { test } from 'node:test';
import assert from 'node:assert/strict';
import { coverageOf, directory, directoryCounts } from '../lib/scope.ts';
import { findTender } from '../lib/search.ts';

test('district denominator retains unverified rows and respects the inclusive last day', () => {
  const state = directory.regions.find(r => r.kind === 'state')!;
  const example = directory.regions.find(r => r.kind === 'district')!;
  const districts = Array.from({length:5}, (_,n) => ({
    ...example, key:'D' + n, parent:state.key, state_code:state.key, verified:n < 2, end:directory.snapshot,
  }));
  const data = {...directory, regions:[state,...districts]};
  assert.deepEqual(directoryCounts(data), {namedDistricts:5, verifiedDistricts:2});
  assert.deepEqual(directoryCounts({...data,regions:[{...state,verified:false}, ...districts]}),
    {namedDistricts:5, verifiedDistricts:0});
  assert.deepEqual(directoryCounts({...data,snapshot:'2099-01-01'}),{namedDistricts:0,verifiedDistricts:0});
});

test('one record can have many district matches, and still counts once per state', () => {
  const t = findTender('bsbccl-nit04-2026')!;
  const many = {...t.lots[0],district:undefined,city:undefined,workDistricts:['Patna','Banka']};
  const alone = {...many, workDistricts:undefined};
  const summary = coverageOf([{...t,lots:[many,...t.lots]}, {...t,id:'other',lots:[alone]}], '2026-12-11');
  assert.equal(summary.jurisdictions.find(s=>s.name==='Bihar')?.recordsWithKnownWorksite, 2);
  assert.equal(summary.recordsWithoutAssignedWorksiteState, 0);
  assert.equal(summary.recordsWithoutAssignedDistrict, 1);
  assert.equal(summary.nationalRecall, null);
});
