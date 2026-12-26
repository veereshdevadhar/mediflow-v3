/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  // Button variants are composed at runtime (`btn-${variant}`), so Tailwind can't see them.
  safelist: ['btn-primary', 'btn-secondary', 'btn-ghost', 'btn-danger', 'btn-sm'],
  darkMode: ['selector', '[data-theme="dark"]'],
  theme: {
    extend: {
      colors: {
        ink: 'rgb(var(--ink) / <alpha-value>)',
        bg: 'rgb(var(--bg) / <alpha-value>)',
        surface: 'rgb(var(--surface) / <alpha-value>)',
        sunken: 'rgb(var(--sunken) / <alpha-value>)',
        line: 'rgb(var(--line) / <alpha-value>)',
        text: 'rgb(var(--text) / <alpha-value>)',
        sub: 'rgb(var(--sub) / <alpha-value>)',
        faint: 'rgb(var(--faint) / <alpha-value>)',
        brand: 'rgb(var(--brand) / <alpha-value>)',
        signal: 'rgb(var(--signal) / <alpha-value>)',
        plum: 'rgb(var(--plum) / <alpha-value>)',
        alert: 'rgb(var(--alert) / <alpha-value>)',
        warn: 'rgb(var(--warn) / <alpha-value>)',
        ok: 'rgb(var(--ok) / <alpha-value>)',
      },
      fontFamily: {
        sans: ['"Public Sans"', 'system-ui', 'sans-serif'],
        display: ['"Bricolage Grotesque"', '"Public Sans"', 'sans-serif'],
      },
      boxShadow: {
        lift: '0 1px 2px rgb(60 10 30 / .05), 0 10px 28px -14px rgb(90 15 45 / .20)',
        pop: '0 28px 70px -22px rgb(60 8 30 / .55)',
      },
    },
  },
  plugins: [],
};
