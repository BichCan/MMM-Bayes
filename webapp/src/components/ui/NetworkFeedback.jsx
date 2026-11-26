import { useEffect, useRef, useState, useSyncExternalStore } from "react";
import { networkSnapshot, subscribeNetwork } from "../../lib/network.js";

const SHOW_AFTER_MS = 300;
const CLICK_WINDOW_MS = 1000;

export default function NetworkFeedback() {
  const { pending, mutations } = useSyncExternalStore(subscribeNetwork, networkSnapshot);
  const [visible, setVisible] = useState(false);
  const lastClick = useRef({ el: null, at: 0 });
  const busyEl = useRef(null);

  useEffect(() => {
    const onClick = (e) => {
      const el = e.target instanceof Element ? e.target.closest(".btn") : null;
      if (el) lastClick.current = { el, at: performance.now() };
    };
    document.addEventListener("click", onClick, true);
    return () => document.removeEventListener("click", onClick, true);
  }, []);

  useEffect(() => {
    if (pending === 0) {
      setVisible(false);
      return undefined;
    }
    const t = setTimeout(() => setVisible(true), SHOW_AFTER_MS);
    return () => clearTimeout(t);
  }, [pending > 0]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (mutations > 0 && !busyEl.current) {
      const { el, at } = lastClick.current;
      if (el && el.isConnected && performance.now() - at < CLICK_WINDOW_MS) {
        el.setAttribute("aria-busy", "true");
        busyEl.current = el;
      }
    }
    if (mutations === 0 && busyEl.current) {
      busyEl.current.removeAttribute("aria-busy");
      busyEl.current = null;
    }
  }, [mutations]);

  if (!visible) return null;
  return (
    <div className="top-progress" role="progressbar" aria-label="Đang tải">
      <span />
    </div>
  );
}
