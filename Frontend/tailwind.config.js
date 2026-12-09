/** @type {import('tailwindcss').Config} */
// A worksheet on paper: print-black for what the machine read, ballpoint blue for what the person writes,
// a highlighter for evidence, seal red for a violation. Every status is also said in words.
module.exports = {
  content: ['./app/**/*.{ts,tsx}', './components/**/*.{ts,tsx}'],
  theme: {
    extend: {
      fontFamily: {
        sans: ['var(--font-sans)', 'system-ui', 'sans-serif'],
        serif: ['var(--font-serif)', 'Georgia', 'serif'],
      },
      colors: {
        paper: '#F6F7F4',
        sheet: '#FFFFFF',
        ink: { DEFAULT: '#1C2420', soft: '#4F5B55' },
        rule: { DEFAULT: '#D3D9D4', strong: '#9AA59F' },
        pen: { DEFAULT: '#1F4E9C', wash: '#E8EEF8' },
        marker: { DEFAULT: '#FDF0A6', strong: '#F5D547' },
        seal: { DEFAULT: '#A1261D', wash: '#FBECEA' },
        pass: { DEFAULT: '#2E6A3B', wash: '#E9F3EB' },
        caution: { DEFAULT: '#7A5100', wash: '#FBF1DD' },
        idle: { DEFAULT: '#5A6470', wash: '#EEF0F2' },
      },
      fontSize: {
        xs: ['0.8125rem', '1.25rem'],
        sm: ['0.9375rem', '1.5rem'],
        base: ['1.0625rem', '1.7rem'],
        lg: ['1.3125rem', '1.8rem'],
        xl: ['1.75rem', '2.2rem'],
      },
      maxWidth: { prose: '68ch' },
    },
  },
  plugins: [],
}
