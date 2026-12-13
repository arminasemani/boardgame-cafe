/** @type {import('tailwindcss').Config} */
module.exports = {
  darkMode: 'class',
  content: [
    "./src/pages/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/components/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/app/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/lib/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        // ── Claude design tokens ───────────────────────────────────────────
        // Warm cream canvas + coral primary + dark navy product surfaces.
        claude: {
          canvas: '#faf9f5',
          'surface-soft': '#f5f0e8',
          card: '#efe9de',
          'cream-strong': '#e8e0d2',
          ink: '#141413',
          body: '#3d3d3a',
          'body-strong': '#252523',
          muted: '#6c6a64',
          'muted-soft': '#8e8b82',
          hairline: '#e6dfd8',
          'hairline-soft': '#ebe6df',
          coral: '#cc785c',
          'coral-active': '#a9583e',
          'coral-tint': '#f7ece7',
          dark: '#181715',
          'dark-soft': '#1f1e1b',
          'dark-elevated': '#252320',
          'on-dark': '#faf9f5',
          'on-dark-soft': '#a09d96',
          teal: '#5db8a6',
          amber: '#e8a55a',
          success: '#5db872',
          warning: '#d4a017',
          error: '#c64545',
        },
        // The app's brand accent was "amber"; remap the whole amber ramp to the
        // Claude coral ramp so every existing `bg-amber-*` / `text-amber-*` /
        // `border-amber-*` / gradient automatically becomes coral.
        amber: {
          50: '#faf1ec',
          100: '#f5e2d9',
          200: '#ecc8b8',
          300: '#e0a98f',
          400: '#d68f70',
          500: '#cc785c',
          600: '#c06a4e',
          700: '#a9583e',
          800: '#8f4a35',
          900: '#743c2c',
          950: '#42211a',
        },
        // Companion warm ramp (used in a few `orange-*` gradient stops).
        orange: {
          50: '#fbf2ec',
          100: '#f6e3d6',
          200: '#eecab4',
          300: '#e3ab8d',
          400: '#d98f6c',
          500: '#cf7d59',
          600: '#bd6a47',
          700: '#9e5537',
          800: '#81452e',
          900: '#6a3a28',
          950: '#3c1f16',
        },
        cafe: {
          50: '#fdf8f6',
          100: '#f2e8e5',
          200: '#eaddd7',
          300: '#e0cec7',
          400: '#d2bab0',
          500: '#bfa094',
          600: '#a18072',
          700: '#846358',
          800: '#694a40',
          900: '#4d332a',
          950: '#2b1b15',
        },
        brand: {
          primary: '#cc785c',
          secondary: '#3d3d3a',
          accent: '#5db8a6',
          yellow: '#e8a55a',
          dark: '#181715',
        }
      },
      boxShadow: {
        '2xs': '0 1px 2px 0 rgba(15, 23, 42, 0.04)',
        'xs': '0 1px 3px 0 rgba(15, 23, 42, 0.06), 0 1px 2px -1px rgba(15, 23, 42, 0.04)',
        'soft': '0 4px 20px -2px rgba(15, 23, 42, 0.06), 0 2px 6px -1px rgba(15, 23, 42, 0.04)',
        'elevated': '0 12px 32px -4px rgba(15, 23, 42, 0.10), 0 4px 12px -2px rgba(15, 23, 42, 0.05)',
      },
      backdropBlur: {
        'xs': '2px',
      },
      zIndex: {
        '60': '60',
        '70': '70',
        '80': '80',
        '90': '90',
        '100': '100',
      },
      fontFamily: {
        vazir: ['var(--font-vazirmatn)', 'Vazirmatn', 'Tahoma', 'sans-serif'],
        mono: ['var(--font-vazirmatn)', 'Vazirmatn', 'ui-monospace', 'SFMono-Regular', 'Menlo', 'Monaco', 'Consolas', 'monospace'],
        // Editorial serif display stack (Copernicus / Tiempos / Garamond). Latin
        // glyphs render serif; Persian glyphs fall through to Vazirmatn.
        display: [
          'Copernicus',
          'Tiempos Headline',
          'Cormorant Garamond',
          'EB Garamond',
          'Georgia',
          'Times New Roman',
          'var(--font-vazirmatn)',
          'serif',
        ],
      },
      keyframes: {
        'bounce-short': {
          '0%, 100%': { transform: 'translateY(0)' },
          '50%': { transform: 'translateY(-3px)' },
        },
      },
      animation: {
        'bounce-short': 'bounce-short 0.4s ease-in-out 1',
      },
    },
  },
  plugins: [],
}
