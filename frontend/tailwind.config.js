/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        'forest-green': '#0f3e17',
        'cream-canvas': '#fffefc',
        'mint-glaze': '#b1dbb8',
        'slate-mist': '#b6ced5',
        'keylime-wash': '#e1f4df',
        'mint-kiss': '#cfe7d3',
        'border-grey': '#e5e7eb',
        'ink-text': '#222222',
        'dark-charcoal': '#333333',
      },
      fontFamily: {
        sans: ['Inter', 'ui-sans-serif', 'system-ui', '-apple-system', 'sans-serif'],
        display: ['Playfair Display', 'serif'],
      },
      borderRadius: {
        'card': '14px',
        'nav': '7px',
      }
    },
  },
  plugins: [],
}
