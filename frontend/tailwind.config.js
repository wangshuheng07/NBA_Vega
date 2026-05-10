/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,jsx}"],
  theme: {
    extend: {
      fontFamily: {
        display: ['"Fraunces"', 'Georgia', 'serif'],
        body: ['"Inter"', 'system-ui', 'sans-serif'],
        mono: ['"JetBrains Mono"', 'ui-monospace', 'monospace'],
      },
      colors: {
        ink: '#0a0908',
        paper: '#f4f1ea',
        'paper-warm': '#ebe5d6',
        accent: '#c14820',     // 暗红/赭石
        gold: '#b8945c',
        forest: '#2d4a3e',
        rule: '#3a3530',
      },
    },
  },
  plugins: [],
}
