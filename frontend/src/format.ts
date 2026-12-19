export const celsius = (value: number) => `${value.toFixed(1).replace("-", "−")} °C`;

export const hour = (time: string) => time.slice(11, 16);

const dateFormat = (options: Intl.DateTimeFormatOptions) => (isoDate: string) =>
  new Date(`${isoDate}T12:00`).toLocaleDateString("en-IN", options);

export const longDate = dateFormat({ day: "numeric", month: "long", year: "numeric" });

export const dayMonth = dateFormat({ day: "numeric", month: "long" });
