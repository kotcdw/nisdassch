/** @type {import('tailwindcss').Config}
 *  CommonJS on purpose: Tailwind reloads .cjs configs reliably in dev; the ESM loader caches stale copies.
 */
module.exports = {
  content: ['./index.html', './src/**/*.{vue,js,ts}'],
  theme: {
    extend: {
      fontFamily: {
        serif: ['"Times New Roman"', 'Times', 'serif'],   // nisdas.com
        sans:  ['Inter', 'system-ui', 'sans-serif'],
      },
      colors: {
        // NISDAS navy — exact tokens from nisdas.com, plus a full shade scale
        // so existing utilities like bg-brand-600 / text-brand-700 keep working (now navy, not indigo).
        brand: {
          DEFAULT: '#1b2f86',
          50:  '#eef2ff',
          100: '#eaeefb',
          200: '#c7d2fe',
          300: '#a5b4fc',
          400: '#6b7fd6',
          500: '#3b52c0',
          600: '#2340b0',   // --royal
          700: '#1b2f86',   // --brand
          800: '#162670',
          900: '#121f5c',   // --brand-dark
          950: '#0b1640',   // --nav-2
          dark: '#121f5c',
          soft: '#eaeefb',
        },
        nav:     { DEFAULT: '#0f1d4c', 2: '#0b1640' },
        royal:   '#2340b0',
        accent:  '#f0782a',
        good:    { DEFAULT: '#1f7a4d', soft: '#e6f4ec' },
        leaf:    '#3a9b3a',
        gold:    '#e3b341',
        ink:     { DEFAULT: '#1a2233', 2: '#3a4459' },
        muted:   '#5b6478',
        line:    { sub: '#e3e7ee', strong: '#cfd6e1' },
        cream:   '#f8f4dc',
        bodybg:  '#f3f5f9',
      },
      boxShadow: {
        'nis-sm':   '0 1px 2px rgba(16, 24, 40, .05)',
        'nis-md':   '0 10px 28px rgba(16, 24, 40, .14), 0 2px 6px rgba(16, 24, 40, .06)',
        'nis-card': '0 6px 20px rgba(18, 31, 92, 0.05)',
      },
      borderRadius: { 'nis': '10px', 'nis-lg': '12px', 'nis-xl': '16px' },
      letterSpacing: { 'eyebrow': '0.12em', 'nishero': '-0.02em' },
    },
  },
  plugins: [],
}
