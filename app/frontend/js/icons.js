// Small line icons, one stroke weight, coloured by the surrounding text.
const PATHS = {
  check: '<path d="M3 8.5 6.5 12 13 4.5"/>',
  wait: '<circle cx="8" cy="8" r="5.5"/><path d="M8 5v3l2 1.5"/>',
  edit: '<path d="M3 13l.7-3L10.5 3.2l2.3 2.3L6 12.3z"/>',
  close: '<path d="M4 4l8 8M12 4l-8 8"/>',
  play: '<path d="M5 3.5v9l7-4.5z" fill="currentColor"/>',
  stop: '<path d="M4.5 4.5h7v7h-7z" fill="currentColor"/>',
  up: '<path d="M8 13V3.5M4 7.5l4-4 4 4"/>',
  down: '<path d="M8 3v9.5M4 8.5l4 4 4-4"/>',
};

export function icon(name) {
  return `<svg class="icon" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${PATHS[name]}</svg>`;
}
