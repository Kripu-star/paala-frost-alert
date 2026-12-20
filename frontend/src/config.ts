// The Paala phone line: a missed call here starts the sign-up call-back.
// Override with VITE_PAALA_NUMBER (E.164) when the line changes.
export const PAALA_NUMBER: string = import.meta.env.VITE_PAALA_NUMBER || "+17372212163";

/** "+17372508034" -> "+1 737 250 8034"; other numbers are shown as given. */
export function displayNumber(e164: string): string {
  const us = /^\+1(\d{3})(\d{3})(\d{4})$/.exec(e164);
  if (us) return `+1 ${us[1]} ${us[2]} ${us[3]}`;
  const india = /^\+91(\d{5})(\d{5})$/.exec(e164);
  if (india) return `+91 ${india[1]} ${india[2]}`;
  return e164;
}
