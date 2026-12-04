// Shared Tailwind class strings, so buttons, inputs and cards look the same on every screen.
export const card = "rounded-lg border border-border bg-card shadow-card";

const btn =
  "inline-flex items-center justify-center gap-2 rounded-lg font-semibold transition-colors " +
  "disabled:cursor-not-allowed disabled:opacity-50";
export const btnPrimary = `${btn} bg-primary px-5 py-3 text-white hover:bg-primary-hover`;
export const btnSecondary = `${btn} border border-primary bg-card px-4 py-2.5 text-primary hover:bg-soft`;
export const btnQuiet = `${btn} border border-border bg-card px-3.5 py-2 text-text hover:border-primary hover:text-primary`;
export const btnDanger = `${btn} border border-red bg-card px-4 py-2.5 text-red hover:bg-red-wash`;
export const btnOnDark = `${btn} border border-soft/40 px-4 py-2 text-soft hover:border-soft hover:bg-soft/10`;

export const input =
  "mt-1 block w-full rounded-lg border border-border bg-white px-3 py-2 text-base text-text " +
  "focus:border-link focus:outline-none focus:ring-2 focus:ring-link/30 disabled:bg-bg";

export const link = "font-medium text-link underline underline-offset-2 hover:text-primary-hover";

export const h1 = "text-3xl font-semibold tracking-tight text-text sm:text-4xl xl:text-[2.75rem] xl:leading-tight";
export const h2 = "text-lg font-semibold sm:text-xl";
