let snapshot = { pending: 0, mutations: 0 };
const listeners = new Set();

function update(deltaPending, deltaMutations) {
  snapshot = { pending: snapshot.pending + deltaPending, mutations: snapshot.mutations + deltaMutations };
  for (const fn of listeners) fn();
}

export function trackRequest(method) {
  const mutation = method !== "GET" ? 1 : 0;
  update(1, mutation);
  let done = false;
  return () => {
    if (done) return;
    done = true;
    update(-1, -mutation);
  };
}

export function networkSnapshot() {
  return snapshot;
}

export function subscribeNetwork(fn) {
  listeners.add(fn);
  return () => listeners.delete(fn);
}
