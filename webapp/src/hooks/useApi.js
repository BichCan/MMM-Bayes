import { useCallback, useEffect, useRef, useState } from "react";

export function useRefreshGroup() {
  const [group] = useState(() => {
    const pending = new Set();
    let commits = [];
    return {
      add: (token) => pending.add(token),
      settle: (token, commit) => {
        pending.delete(token);
        if (commit) commits.push(commit);
        if (pending.size > 0) return;
        const run = commits;
        commits = [];
        run.forEach((fn) => fn());
      },
    };
  });
  return group;
}

export function useApi(fetcher, deps = [], { isEmpty = defaultIsEmpty, enabled = true, initialData, group, background = false } = {}) {
  const urlRef = useRef(undefined);
  const loadedRef = useRef(false);
  const [state, setState] = useState(() => {
    const known = initialData ?? (enabled ? peek(fetcher)?.data : undefined);
    if (known != null) return { status: isEmpty(known) ? "empty" : "ready", data: known, error: null, refreshing: false };
    return { status: enabled ? "loading" : "idle", data: null, error: null, refreshing: false };
  });
  const fetcherRef = useRef(fetcher);
  fetcherRef.current = fetcher;
  const optsRef = useRef({ isEmpty, group, background });
  optsRef.current = { isEmpty, group, background };

  const load = useCallback(() => {
    const controller = new AbortController();
    const { isEmpty: empty, group: grp } = optsRef.current;
    const quiet = optsRef.current.background || !loadedRef.current;
    const token = {};
    const hit = peek(fetcherRef.current);
    const switched = hit && urlRef.current !== undefined && hit.url !== urlRef.current;
    urlRef.current = hit?.url;
    const known = switched ? hit.data : undefined;
    setState((s) => {
      if (known != null) return { status: empty(known) ? "empty" : "ready", data: known, error: null, refreshing: !quiet };
      if (s.status === "ready" || s.status === "empty") return { ...s, refreshing: !quiet, error: null };
      return { ...s, status: "loading", error: null };
    });
    grp?.add(token);
    const finish = (next) => {
      const commit = next && !controller.signal.aborted ? () => { loadedRef.current = true; setState(next); } : null;
      if (grp) grp.settle(token, commit);
      else commit?.();
    };
    fetcherRef
      .current({ signal: controller.signal, background: optsRef.current.background })
      .then((data) => finish({ status: empty(data) ? "empty" : "ready", data, error: null, refreshing: false }))
      .catch((error) => finish(error?.name === "AbortError" ? null : { status: "error", data: null, error, refreshing: false }));
    return controller;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);

  useEffect(() => {
    if (!enabled) return undefined;
    const controller = load();
    return () => controller.abort();
  }, [load, enabled]);

  return { ...state, reload: load, setData: (data) => setState({ status: "ready", data, error: null, refreshing: false }) };
}

function peek(fetcher) {
  try {
    const value = fetcher({ peek: true });
    if (value && typeof value.then === "function") {
      value.catch(() => {});
      return undefined;
    }
    return value && typeof value.url === "string" ? value : undefined;
  } catch {
    return undefined;
  }
}

function defaultIsEmpty(data) {
  if (data == null) return true;
  if (Array.isArray(data)) return data.length === 0;
  return false;
}
