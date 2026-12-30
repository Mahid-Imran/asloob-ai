import { useEffect, useRef } from "react";

/** Decorative depth only: controls work without motion, a mouse, or this effect. */
export default function DepthSurface({ children, className = "", ...props }) {
  const surface = useRef(null);
  const frame = useRef(null);
  const enabled = useRef(false);

  function reset() {
    if (frame.current !== null) cancelAnimationFrame(frame.current);
    frame.current = null;
    const node = surface.current;
    if (!node) return;
    node.style.setProperty("--depth-rx", "0deg");
    node.style.setProperty("--depth-ry", "0deg");
    node.style.setProperty("--surface-x", "50%");
    node.style.setProperty("--surface-y", "50%");
  }

  useEffect(() => {
    const pointer = window.matchMedia?.("(hover: hover) and (pointer: fine)");
    const reduced = window.matchMedia?.("(prefers-reduced-motion: reduce)");
    function update() {
      enabled.current = Boolean(pointer?.matches && !reduced?.matches);
      if (!enabled.current) reset();
    }
    update();
    pointer?.addEventListener?.("change", update);
    reduced?.addEventListener?.("change", update);
    return () => {
      pointer?.removeEventListener?.("change", update);
      reduced?.removeEventListener?.("change", update);
      if (frame.current !== null) cancelAnimationFrame(frame.current);
    };
  }, []);

  function move(event) {
    if (!enabled.current || event.pointerType === "touch") return;
    const { clientX, clientY } = event;
    if (frame.current !== null) cancelAnimationFrame(frame.current);
    frame.current = requestAnimationFrame(() => {
      frame.current = null;
      const node = surface.current;
      if (!node) return;
      const bounds = node.getBoundingClientRect();
      if (!bounds.width || !bounds.height) return;
      const x = Math.max(0, Math.min(1, (clientX - bounds.left) / bounds.width));
      const y = Math.max(0, Math.min(1, (clientY - bounds.top) / bounds.height));
      node.style.setProperty("--depth-rx", `${((0.5 - y) * 7).toFixed(2)}deg`);
      node.style.setProperty("--depth-ry", `${((x - 0.5) * 7).toFixed(2)}deg`);
      node.style.setProperty("--surface-x", `${(x * 100).toFixed(1)}%`);
      node.style.setProperty("--surface-y", `${(y * 100).toFixed(1)}%`);
    });
  }

  return (
    <div
      {...props}
      ref={surface}
      className={`depth-surface ${className}`}
      onPointerMove={move}
      onPointerLeave={reset}
      onPointerCancel={reset}
    >
      {children}
    </div>
  );
}
