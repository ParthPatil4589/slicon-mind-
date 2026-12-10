/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        background: '#121416',
        card: '#1C1F23',
        border: '#292D32',
        accent: '#a3e635',
      },
    },
  },
  plugins: [],
}