/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{vue,js}'],
  darkMode: 'class',
  theme: {
    extend: {
      colors: {
        // Calm paper/ink palette; note-type colours live in src/lib/noteTypes.js.
        paper: {
          50: '#fbfaf7',
          100: '#f4f2ec',
          200: '#e8e4da',
          300: '#d6d0c2',
        },
        ink: {
          900: '#15171c',
          800: '#1e2128',
          700: '#2a2e37',
          600: '#3b4049',
          400: '#7c828d',
          300: '#a9aeb7',
        },
        accent: {
          400: '#5eb3a6',
          500: '#3f9b8e',
          600: '#2f7f74',
          700: '#26665d',
        },
      },
      fontFamily: {
        sans: [
          '-apple-system',
          'BlinkMacSystemFont',
          '"Segoe UI"',
          'Roboto',
          'system-ui',
          'sans-serif',
        ],
        serif: ['"Iowan Old Style"', '"Palatino Linotype"', 'Palatino', 'Georgia', 'serif'],
      },
      maxWidth: {
        prose: '42rem',
      },
    },
  },
  plugins: [],
}
