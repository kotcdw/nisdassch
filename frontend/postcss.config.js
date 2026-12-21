// Point Tailwind at the CommonJS config explicitly (reliable hot-reload of palette changes).
export default {
  plugins: {
    tailwindcss: { config: './tailwind.config.cjs' },
    autoprefixer: {},
  },
}
