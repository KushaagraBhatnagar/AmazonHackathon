// Corridor stretches, Greater Noida (km 0) to Agra (km 165). Same list as CONTRACT.md section 1.
// Order matters: neighbours in the list are adjacent stretches.
export const STRETCHES = [
  { id: "GN", name: "Greater Noida", name_hi: "ग्रेटर नोएडा", km_from: 0, km_to: 35, station: "VIDP", fallback: null },
  { id: "JW", name: "Jewar", name_hi: "जेवर", km_from: 35, km_to: 70, station: "VIDP", fallback: null },
  { id: "NJ", name: "Naujheel", name_hi: "नौझील", km_from: 70, km_to: 110, station: "VIDP", fallback: "VIAG" },
  { id: "MT", name: "Mathura", name_hi: "मथुरा", km_from: 110, km_to: 140, station: "VIAG", fallback: "VIDP" },
  { id: "AG", name: "Agra", name_hi: "आगरा", km_from: 140, km_to: 165, station: "VIAG", fallback: "VIDP" },
];

export const CORRIDOR_KM = 165;

export function stretchById(id) {
  return STRETCHES.find((s) => s.id === id) || { id, name: id, name_hi: id, km_from: 0, km_to: 0 };
}

export function corridorIndex(id) {
  const i = STRETCHES.findIndex((s) => s.id === id);
  return i < 0 ? 99 : i;
}
