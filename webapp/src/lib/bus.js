const listeners = new Map();

export function emit(topic) {
  for (const fn of listeners.get(topic) ?? []) fn();
}

export function subscribe(topic, fn) {
  if (!listeners.has(topic)) listeners.set(topic, new Set());
  listeners.get(topic).add(fn);
  return () => listeners.get(topic).delete(fn);
}
