// The moving background. Decoration only: it shows no data.
// The waves are drawn once as SVG. After that only CSS transforms move them, which is cheap.
(function () {
  const box = document.querySelector("[data-waves]"), root = document.documentElement;
  const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const SIZE = 1600, HEIGHT = 320;  // one tile repeats twice, so the loop has no seam

  // One smooth line: three sine waves added together, all with whole periods per tile.
  function line(phase, lift) {
    let d = "";
    for (let x = 0; x <= SIZE * 2; x += 16) {
      const t = (x / SIZE) * 2 * Math.PI;
      const swell = 0.55 + 0.45 * Math.sin(t + phase);
      const y = HEIGHT / 2 + swell * (lift * Math.sin(3 * t + phase) + 0.45 * lift * Math.sin(7 * t - phase * 1.7));
      d += `${x ? "L" : "M"}${x} ${y.toFixed(1)}`;
    }
    return d;
  }
  box.innerHTML = [1, 2, 3].map((layer) => `<div class="wave-layer l${layer}"><svg viewBox="0 0 ${SIZE * 2} ${HEIGHT}" preserveAspectRatio="none">${
    [0, 1, 2, 3, 4, 5, 6].map((n) => `<path d="${line(layer * 2 + n * 0.16, 100 - n * 11)}" opacity="${(1 - n * 0.12).toFixed(2)}"/>`).join("")}</svg></div>`).join("");
  if (calm) return;

  // Follow the pointer and the scroll position softly, and stop as soon as everything is still.
  const goal = { x: 0, y: 0, s: 0, p: 0 }, now = { x: 0, y: 0, s: 0, p: 0 };
  let running = false;
  function step() {
    let moving = false;
    for (const key in goal) {
      const gap = goal[key] - now[key];
      now[key] += gap * (key === "p" ? 0.12 : 0.06);
      if (Math.abs(gap) > 0.002) moving = true;
    }
    goal.p *= 0.94;
    box.style.setProperty("--x", now.x.toFixed(3));
    box.style.setProperty("--y", now.y.toFixed(3));
    box.style.setProperty("--s", now.s.toFixed(3));
    box.style.setProperty("--p", now.p.toFixed(3));
    running = moving;
    if (moving) requestAnimationFrame(step);
  }
  const wake = () => { if (!running) { running = true; requestAnimationFrame(step); } };
  addEventListener("pointermove", (event) => {
    goal.x = event.clientX / innerWidth - 0.5;
    goal.y = event.clientY / innerHeight - 0.5;
    wake();
    // A soft light follows the pointer across the card under it.
    const card = event.target.closest?.(".panel, .kpis, .checks, .drop");
    if (card) {
      const area = card.getBoundingClientRect();
      card.style.setProperty("--mx", `${event.clientX - area.left}px`);
      card.style.setProperty("--my", `${event.clientY - area.top}px`);
    }
  }, { passive: true });
  addEventListener("scroll", () => { goal.s = Math.min(scrollY / 1000, 3); wake(); }, { passive: true });
  addEventListener("signal", (event) => { goal.p = Math.min(goal.p + event.detail, 2); wake(); });
  document.addEventListener("visibilitychange", () => root.classList.toggle("asleep", document.hidden));
})();
