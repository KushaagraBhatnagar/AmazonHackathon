// Text-size control shared by all pages. The choice is kept in this browser.
const KEY = "kohra.textsize";
const buttons = document.querySelectorAll("[data-textsize]");

function apply(size) {
  document.documentElement.dataset.text = size;
  buttons.forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.textsize === size)));
}

let saved = "normal";
try {
  saved = localStorage.getItem(KEY) || "normal";
} catch {
  /* storage unavailable */
}
apply(saved);
buttons.forEach((b) =>
  b.addEventListener("click", () => {
    apply(b.dataset.textsize);
    try {
      localStorage.setItem(KEY, b.dataset.textsize);
    } catch {
      /* ignore */
    }
  })
);
