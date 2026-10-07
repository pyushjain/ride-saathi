import test from 'node:test';
import assert from 'node:assert/strict';
import { TurnStore } from '../scripts/voice_test/state.mjs';
const base = {version: 1, session_id: 's', turn_id: 't', sequence: 1};
test('reassembles UTF-8 chunks out of order, only once complete', () => {
  const store = new TurnStore('s');
  assert.equal(store.accept({...base, type: 'transcript.final', revision: 2, chunk_index: 1, chunk_count: 2, text: ' హైదరాబాద్'}), null);
  assert.equal(store.accept({...base, type: 'transcript.final', revision: 2, chunk_index: 0, chunk_count: 2, text: 'Hello'}).text, 'Hello హైదరాబాద్');
  assert.equal(store.list()[0].text, 'Hello హైదరాబాద్');
  assert.equal(store.accept({...base, type: 'transcript.partial', revision: 1, text: 'old'}), null);
});
test('database and live revisions are independent; pending history cannot erase a final', () => {
  const store = new TurnStore('s');
  store.accept({...base, type:'transcript.final', revision:10, text:'home'});
  store.accept({...base, type:'turn.persistence', revision:11, audio_status:'UPLOADED'});
  store.history({id:'t', session_id:'s', sequence:1, revision:2, state:'CAPTURING', transcript:null, audio_status:'PENDING'});
  assert.equal(store.list()[0].text, 'home'); assert.equal(store.list()[0].audio, 'UPLOADED');
  store.history({id:'t', session_id:'s', sequence:1, revision:3, state:'FINALIZED', transcript:'home', audio_status:'UPLOADED'});
  assert.equal(store.list()[0].saved, 'SAVED');
});
test('late final cannot reopen a failed turn; foreign sessions and malformed chunks are ignored', () => {
  const store = new TurnStore('s');
  store.accept({...base, type:'turn.failed', revision:5, code:'STT_TIMEOUT'});
  assert.equal(store.accept({...base, type:'transcript.final', revision:4, text:'late'}), null);
  assert.equal(store.accept({...base, session_id:'other', type:'turn.started', revision:6}), null);
  assert.equal(store.accept({...base, type:'transcript.final', revision:6, chunk_count:100000, chunk_index:0, text:'no'}), null);
  assert.equal(store.list()[0].state, 'FAILED');
});
