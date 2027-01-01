// Runs before the page is drawn, so the saved theme and menu state never flash.
(function () {
  const root = document.documentElement;
  root.classList.add("js");
  const saved = localStorage.getItem("theme");
  const dark = saved ? saved === "dark" : !matchMedia("(prefers-color-scheme: light)").matches;
  root.dataset.theme = dark ? "dark" : "light";
  if (localStorage.getItem("menu") === "small") root.classList.add("menu-small");
})();
