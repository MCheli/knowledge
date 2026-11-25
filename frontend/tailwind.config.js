/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{vue,js}'],
  darkMode: 'class',
  theme: {
    // `md` is the switch from the phone layout (top bar + bottom tabs) to the desktop sidebar.
    // It also needs some height, so a phone turned sideways (844x390, 932x430) keeps the phone
    // layout instead of a sidebar that is cut off at the bottom.
    screens: {
      sm: '640px',
      md: { raw: '(min-width: 768px) and (min-height: 540px)' },
      lg: '1024px',
      xl: '1280px',
      '2xl': '1536px',
    },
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
